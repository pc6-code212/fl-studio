"""Host 32-bit VST2 plugins in a separate 32-bit process.

``dawdreamer`` (and the rest of the backend) is 64-bit, so it can never load a
32-bit Windows plugin into its own address space. This script runs under the
32-bit CPython that :func:`vst_host.ensure_python32` provisions and bridges the
plugin's audio (and editor) back to the 64-bit backend:

* ``--probe`` - print plugin metadata as JSON.
* ``--render --out FILE`` - render one MIDI note to a WAV file.
* ``--bridge --port N`` - live mode: render audio continuously, stream it (and
  GDI captures of the plugin editor) over TCP, and forward note/parameter/mouse
  commands, mirroring the protocol ``vst_live.py`` speaks to the browser.

The VST2 interface is declared with ``ctypes``; no SDK headers or compiler are
needed. Only VST2 ``.dll`` plugins are supported here.
"""

import argparse
import ctypes
import ctypes.wintypes as wt
import io
import json
import os
import socket
import struct
import sys
import threading
import time
import wave
import zlib

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

SAMPLE_RATE = 44100
BLOCK_SIZE = 512
LIVE_BLOCK = 512
AUDIO_LEAD = 0.10
CAPTURE_INTERVAL = 0.05

# --- VST2 constants ---------------------------------------------------------

kEffectMagic = 0x56737450  # 'VstP'

effOpen = 0
effClose = 1
effSetProgram = 2
effGetProgram = 3
effSetProgramName = 4
effGetProgramName = 5
effGetParamLabel = 6
effGetParamDisplay = 7
effGetParamName = 8
effSetSampleRate = 10
effSetBlockSize = 11
effMainsChanged = 12
effEditGetRect = 13
effEditOpen = 14
effEditClose = 15
effEditIdle = 19
effProcessEvents = 25
effGetEffectName = 45
effGetVendorString = 47
effGetProductString = 48
effGetVendorVersion = 49
effGetVstVersion = 58

effFlagsHasEditor = 1 << 0
effFlagsCanReplacing = 1 << 4
effFlagsIsSynth = 1 << 8

kVstMidiType = 1

audioMasterAutomate = 0
audioMasterVersion = 1
audioMasterIdle = 3
audioMasterGetTime = 7
audioMasterProcessEvents = 8
audioMasterIOChanged = 12
audioMasterSizeWindow = 15
audioMasterGetSampleRate = 16
audioMasterGetBlockSize = 17
audioMasterGetCurrentProcessLevel = 23
audioMasterGetAutomationState = 24
audioMasterGetVendorString = 32
audioMasterGetProductString = 33
audioMasterGetVendorVersion = 34
audioMasterVendorSpecific = 35
audioMasterCanDo = 37
audioMasterGetLanguage = 42
audioMasterGetDirectory = 43
audioMasterUpdateDisplay = 44

kVstTransportPlaying = 1 << 1
kVstPpqPosValid = 1 << 4
kVstBarsValid = 1 << 6
kVstTempoValid = 1 << 10
kVstTimeSigValid = 1 << 11
kVstSampleRateValid = 1 << 12


class AEffect(ctypes.Structure):
    _fields_ = [
        ('magic', ctypes.c_int32),
        ('dispatcher', ctypes.c_void_p),
        ('process', ctypes.c_void_p),
        ('setParameter', ctypes.c_void_p),
        ('getParameter', ctypes.c_void_p),
        ('numPrograms', ctypes.c_int32),
        ('numParams', ctypes.c_int32),
        ('numInputs', ctypes.c_int32),
        ('numOutputs', ctypes.c_int32),
        ('flags', ctypes.c_int32),
        ('reserved1', ctypes.c_void_p),
        ('reserved2', ctypes.c_void_p),
        ('initialDelay', ctypes.c_int32),
        ('realQualities', ctypes.c_int32),
        ('offQualities', ctypes.c_int32),
        ('ioRatio', ctypes.c_float),
        ('object', ctypes.c_void_p),
        ('user', ctypes.c_void_p),
        ('uniqueID', ctypes.c_int32),
        ('version', ctypes.c_int32),
        ('processReplacing', ctypes.c_void_p),
        ('processDoubleReplacing', ctypes.c_void_p),
        ('future', ctypes.c_char * 56),
    ]


AEffectPtr = ctypes.POINTER(AEffect)
DispatcherProc = ctypes.CFUNCTYPE(
    ctypes.c_ssize_t, AEffectPtr, ctypes.c_int32, ctypes.c_int32,
    ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_float,
)
ProcessProc = ctypes.CFUNCTYPE(
    None, AEffectPtr,
    ctypes.POINTER(ctypes.POINTER(ctypes.c_float)),
    ctypes.POINTER(ctypes.POINTER(ctypes.c_float)),
    ctypes.c_int32,
)
SetParameterProc = ctypes.CFUNCTYPE(None, AEffectPtr, ctypes.c_int32, ctypes.c_float)
GetParameterProc = ctypes.CFUNCTYPE(ctypes.c_float, AEffectPtr, ctypes.c_int32)
AudioMasterProc = ctypes.CFUNCTYPE(
    ctypes.c_ssize_t, AEffectPtr, ctypes.c_int32, ctypes.c_int32,
    ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_float,
)


class ERect(ctypes.Structure):
    _fields_ = [
        ('top', ctypes.c_int16), ('left', ctypes.c_int16),
        ('bottom', ctypes.c_int16), ('right', ctypes.c_int16),
    ]


class VstMidiEvent(ctypes.Structure):
    _fields_ = [
        ('type', ctypes.c_int32),
        ('byteSize', ctypes.c_int32),
        ('deltaFrames', ctypes.c_int32),
        ('flags', ctypes.c_int32),
        ('noteLength', ctypes.c_int32),
        ('noteOffset', ctypes.c_int32),
        ('midiData', ctypes.c_ubyte * 4),
        ('detune', ctypes.c_ubyte),
        ('noteOffVelocity', ctypes.c_ubyte),
        ('reserved1', ctypes.c_ubyte),
        ('reserved2', ctypes.c_ubyte),
        ('reserved', ctypes.c_ssize_t),
    ]


MAX_EVENTS = 16


class VstEvents(ctypes.Structure):
    _fields_ = [
        ('numEvents', ctypes.c_int32),
        ('reserved', ctypes.c_ssize_t),
        ('events', ctypes.c_void_p * MAX_EVENTS),
    ]


class VstTimeInfo(ctypes.Structure):
    _fields_ = [
        ('samplePos', ctypes.c_double),
        ('sampleRate', ctypes.c_double),
        ('nanoSeconds', ctypes.c_double),
        ('ppqPos', ctypes.c_double),
        ('tempo', ctypes.c_double),
        ('barStartPos', ctypes.c_double),
        ('cycleStartPos', ctypes.c_double),
        ('cycleEndPos', ctypes.c_double),
        ('timeSigNumerator', ctypes.c_int32),
        ('timeSigDenominator', ctypes.c_int32),
        ('sampleOffset', ctypes.c_int32),
        ('flags', ctypes.c_int32),
    ]


_time_info = VstTimeInfo()
_time_info.sampleRate = float(SAMPLE_RATE)
_time_info.tempo = 120.0
_time_info.timeSigNumerator = 4
_time_info.timeSigDenominator = 4
_time_info.flags = (
    kVstTransportPlaying | kVstPpqPosValid | kVstBarsValid
    | kVstTempoValid | kVstTimeSigValid | kVstSampleRateValid
)
_render_frame = 0                 # shared with the audio thread for host time
_sample_rate = SAMPLE_RATE
_block_size = BLOCK_SIZE
_base_dir = BASE_DIR


def _write_c_string(ptr, text):
    if not ptr:
        return 0
    data = text.encode('utf-8') + b'\x00'
    ctypes.memmove(ptr, data, len(data))
    return 1


def _read_c_string(ptr):
    if not ptr:
        return ''
    return ctypes.string_at(ptr).decode('utf-8', 'replace')


@AudioMasterProc
def _audio_master(effect, opcode, index, value, ptr, opt):
    """Minimal host callback; enough for instruments that ask the host things."""
    if opcode == audioMasterVersion:
        return 2400
    if opcode == audioMasterGetSampleRate:
        return _sample_rate
    if opcode == audioMasterGetBlockSize:
        return _block_size
    if opcode == audioMasterGetCurrentProcessLevel:
        return 2  # kVstProcessLevelUser (GUI thread aware)
    if opcode == audioMasterGetAutomationState:
        return 1  # kVstAutomationRead
    if opcode == audioMasterGetTime:
        return ctypes.addressof(_time_info)
    if opcode == audioMasterGetVendorString:
        return _write_c_string(ptr, 'Codebuff')
    if opcode == audioMasterGetProductString:
        return _write_c_string(ptr, 'Codebuff VST Bridge')
    if opcode == audioMasterGetVendorVersion:
        return 1
    if opcode == audioMasterGetLanguage:
        return 1  # kVstLangEnglish
    if opcode == audioMasterGetDirectory:
        return _write_c_string(ptr, _base_dir)
    if opcode == audioMasterCanDo:
        return 1 if _read_c_string(ptr) in (
            'send_vst_events', 'receive_vst_events', 'send_midi_event',
            'supply_idle', 'report_delay', 'bypass', 'shellCategory',
            '1.0', '2.0', '2.1', '2.2', '2.3', '2.4',
        ) else 0
    return 0


def _midi_event(status, data1, data2=0, delta=0):
    event = VstMidiEvent()
    event.type = kVstMidiType
    event.byteSize = ctypes.sizeof(VstMidiEvent)
    event.deltaFrames = int(delta)
    event.midiData[0] = status
    event.midiData[1] = data1 & 0x7F
    event.midiData[2] = data2 & 0x7F
    event.midiData[3] = 0
    return event


class VstPlugin:
    """A loaded VST2 plugin, driven through its AEffect vtable."""

    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.dll = ctypes.WinDLL(self.path)
        try:
            entry = self.dll.VSTPluginMain
        except AttributeError:
            entry = self.dll.main
        entry.restype = AEffectPtr
        entry.argtypes = [ctypes.c_void_p]
        self.effect_ptr = entry(ctypes.cast(_audio_master, ctypes.c_void_p))
        if not self.effect_ptr:
            raise RuntimeError('VSTPluginMain returned no effect (not a VST2 plugin)')
        self.effect = self.effect_ptr.contents
        if self.effect.magic != kEffectMagic:
            raise RuntimeError('Invalid AEffect magic (not a VST2 plugin)')

        self.dispatcher = DispatcherProc(self.effect.dispatcher)
        self._set_parameter = SetParameterProc(self.effect.setParameter)
        self._get_parameter = GetParameterProc(self.effect.getParameter)

        self._process_replacing = (
            ProcessProc(self.effect.processReplacing)
            if self.effect.processReplacing and self.effect.flags & effFlagsCanReplacing
            else None
        )
        self._process = ProcessProc(self.effect.process) if self.effect.process else None
        if not self._process_replacing and not self._process:
            raise RuntimeError('Plugin exposes no audio processing callback')

        self.num_inputs = max(1, self.effect.numInputs)
        self.num_outputs = max(1, self.effect.numOutputs)
        self.opened = False
        self.sample_rate = SAMPLE_RATE
        self.block_size = BLOCK_SIZE

    # -- lifecycle -----------------------------------------------------------
    def dispatch(self, opcode, index=0, value=0, ptr=None, opt=0.0):
        return self.dispatcher(
            self.effect_ptr, opcode, index, value, ptr, opt
        )

    def open(self, sample_rate=SAMPLE_RATE, block_size=BLOCK_SIZE):
        self.sample_rate = int(sample_rate)
        self.block_size = int(block_size)
        self.dispatch(effOpen)
        self.dispatch(effSetSampleRate, 0, 0, None, float(self.sample_rate))
        self.dispatch(effSetBlockSize, 0, self.block_size, None, 0.0)
        self.dispatch(effMainsChanged, 0, 1, None, 0.0)
        self.opened = True

    def close(self):
        if not self.opened:
            return
        self.dispatch(effMainsChanged, 0, 0, None, 0.0)
        self.dispatch(effClose)
        self.opened = False

    # -- metadata ------------------------------------------------------------
    def _string(self, opcode):
        buffer = ctypes.create_string_buffer(256)
        self.dispatch(opcode, 0, 0, buffer, 0.0)
        return buffer.value.decode('utf-8', 'replace')

    def name(self):
        return self._string(effGetEffectName) or os.path.splitext(
            os.path.basename(self.path)
        )[0]

    def parameters(self):
        out = []
        for index in range(min(self.effect.numParams, 1024)):
            name = ctypes.create_string_buffer(256)
            display = ctypes.create_string_buffer(256)
            label = ctypes.create_string_buffer(256)
            self.dispatch(effGetParamName, index, 0, name, 0.0)
            self.dispatch(effGetParamDisplay, index, 0, display, 0.0)
            self.dispatch(effGetParamLabel, index, 0, label, 0.0)
            out.append({
                'index': index,
                'name': name.value.decode('utf-8', 'replace'),
                'display': display.value.decode('utf-8', 'replace'),
                'label': label.value.decode('utf-8', 'replace'),
                'value': float(self._get_parameter(self.effect_ptr, index)),
            })
        return out

    def editor_rect(self):
        if not self.effect.flags & effFlagsHasEditor:
            return None
        rect_ptr = ctypes.POINTER(ERect)()
        self.dispatch(
            effEditGetRect, 0, 0, ctypes.cast(ctypes.byref(rect_ptr), ctypes.c_void_p), 0.0
        )
        if not rect_ptr:
            return None
        rect = rect_ptr.contents
        width = rect.right - rect.left
        height = rect.bottom - rect.top
        if width <= 0 or height <= 0:
            return None
        return width, height

    # -- audio ---------------------------------------------------------------
    def set_parameter(self, index, value):
        if 0 <= index < self.effect.numParams:
            self._set_parameter(self.effect_ptr, index, float(value))

    def process(self, frames, events=(), audio_input=None):
        """Process ``frames`` samples and return per-channel float lists."""
        input_count = max(2, self.num_inputs)
        output_count = max(2, self.num_outputs)
        in_buffers = []
        for channel in range(input_count):
            source = audio_input[channel] if audio_input and channel < len(audio_input) else None
            buffer = (ctypes.c_float * frames)()
            if source:
                buffer[:len(source)] = source[:frames]
            in_buffers.append(buffer)
        out_buffers = [(ctypes.c_float * frames)() for _ in range(output_count)]

        in_ptrs = (ctypes.POINTER(ctypes.c_float) * input_count)(
            *[ctypes.cast(b, ctypes.POINTER(ctypes.c_float)) for b in in_buffers]
        )
        out_ptrs = (ctypes.POINTER(ctypes.c_float) * output_count)(
            *[ctypes.cast(b, ctypes.POINTER(ctypes.c_float)) for b in out_buffers]
        )

        if events:
            event_ptr = self._build_events(events)
            self.dispatch(effProcessEvents, 0, 0, event_ptr, 0.0)

        callback = self._process_replacing or self._process
        callback(self.effect_ptr, in_ptrs, out_ptrs, frames)
        return [list(buffer) for buffer in out_buffers]

    def _build_events(self, events):
        container = VstEvents()
        count = min(len(events), MAX_EVENTS)
        container.numEvents = count
        # Keep the container and events alive for the dispatcher call.
        self._event_keepalive = events[:count]
        self._events_container = container
        for index in range(count):
            container.events[index] = ctypes.cast(
                ctypes.byref(events[index]), ctypes.c_void_p
            )
        return ctypes.cast(ctypes.byref(container), ctypes.c_void_p)


# --- offline rendering ------------------------------------------------------

def _write_wav(path, channels, sample_rate, chunks):
    peak = 0.0
    for channel in chunks:
        for sample in channel:
            magnitude = -sample if sample < 0 else sample
            if magnitude > peak:
                peak = magnitude
    gain = 0.99 / peak if peak > 0.99 else 1.0

    frames = len(chunks[0]) if chunks else 0
    pcm = bytearray()
    for frame in range(frames):
        for channel in chunks:
            value = channel[frame] * gain if frame < len(channel) else 0.0
            value = 1.0 if value > 1.0 else (-1.0 if value < -1.0 else value)
            pcm += struct.pack('<h', int(value * 32767.0))

    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(pcm))
    with open(path, 'wb') as handle:
        handle.write(buffer.getvalue())


def render_note(plugin_path, note, velocity, duration, out_path,
                sample_rate=SAMPLE_RATE, tail=1.5):
    global _render_frame, _sample_rate, _block_size
    _sample_rate = int(sample_rate)
    _block_size = BLOCK_SIZE

    plugin = VstPlugin(plugin_path)
    try:
        plugin.open(_sample_rate, _block_size)
        note_on = 0
        note_off = max(1, int(duration * _sample_rate))
        total = int((duration + tail) * _sample_rate)
        channels = [[], []]
        position = 0
        while position < total:
            frames = min(_block_size, total - position)
            events = []
            if position <= note_on < position + frames:
                events.append(_midi_event(0x90, int(note), int(velocity),
                                          note_on - position))
            if position <= note_off < position + frames:
                events.append(_midi_event(0x80, int(note), 0, note_off - position))
            outputs = plugin.process(frames, events)
            for channel in range(2):
                source = outputs[channel] if channel < len(outputs) else outputs[0]
                channels[channel].extend(source)
            position += frames
            _render_frame = position
        if plugin.num_outputs == 1:
            channels[1] = list(channels[0])
        _write_wav(out_path, 2, _sample_rate, channels)
    finally:
        plugin.close()


# --- live bridge ------------------------------------------------------------

FRAME_AUDIO = 0x01
FRAME_VIDEO = 0x02
FRAME_JSON = 0x03
FRAME_COMMAND = 0x10


def _send_frame(sock, lock, kind, payload):
    header = struct.pack('<BI', kind, len(payload))
    with lock:
        sock.sendall(header + payload)


class BridgeHost:
    def __init__(self, plugin_path, role, port):
        self.plugin_path = plugin_path
        self.role = role
        self.port = port
        self.running = True
        self.sock = None
        self.send_lock = threading.Lock()
        self.lock = threading.Lock()
        self.frame = 0
        self.notes = []
        self.hwnd = None
        self.client_size = (0, 0)
        self.osc_phase = 0.0

        self.plugin = VstPlugin(plugin_path)
        self.plugin.open(SAMPLE_RATE, LIVE_BLOCK)
        self.parameters = self.plugin.parameters()

    # -- plumbing ------------------------------------------------------------
    def send_json(self, message):
        if not self.sock:
            return
        try:
            _send_frame(self.sock, self.send_lock, FRAME_JSON,
                        json.dumps(message).encode('utf-8'))
        except OSError:
            self.running = False

    def _connect(self):
        self.sock = socket.create_connection(('127.0.0.1', self.port), timeout=10)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        threading.Thread(target=self.command_loop, daemon=True).start()

    def command_loop(self):
        buffer = bytearray()
        header_size = struct.calcsize('<BI')
        try:
            while self.running:
                chunk = self.sock.recv(65536)
                if not chunk:
                    break
                buffer.extend(chunk)
                while len(buffer) >= header_size:
                    kind, length = struct.unpack_from('<BI', buffer)
                    total = header_size + length
                    if len(buffer) < total:
                        break
                    payload = bytes(buffer[header_size:total])
                    del buffer[:total]
                    if kind == FRAME_COMMAND:
                        try:
                            self.handle_command(json.loads(payload.decode('utf-8')))
                        except Exception:
                            pass
        except OSError:
            pass
        self.running = False

    def handle_command(self, command):
        kind = command.get('type')
        if kind == 'note_on':
            note = int(command.get('note', 60)) & 0x7F
            velocity = max(1, min(127, int(command.get('velocity', 100))))
            duration = max(0.05, min(8.0, float(command.get('duration', 0.6))))
            with self.lock:
                start = self.frame
                self.notes.append({
                    'note': note,
                    'velocity': velocity,
                    'on': int(start) + 16,
                    'off': int(start + duration * SAMPLE_RATE),
                })
        elif kind == 'note_off':
            note = int(command.get('note', 60)) & 0x7F
            with self.lock:
                for entry in self.notes:
                    if entry['note'] == note and entry['off'] > self.frame:
                        entry['off'] = int(self.frame)
        elif kind == 'param':
            index = int(command.get('index', -1))
            value = float(command.get('value', 0.0))
            with self.lock:
                try:
                    self.plugin.set_parameter(index, value)
                except Exception:
                    pass
        elif kind == 'mouse' and self.hwnd:
            try:
                from vst_live import forward_mouse
                forward_mouse(self.hwnd, self.client_size, command)
            except Exception:
                pass

    # -- audio ---------------------------------------------------------------
    def _events_for_block(self, start, frames):
        events = []
        remaining = []
        for entry in self.notes:
            emitted = False
            if start <= entry['on'] < start + frames:
                events.append(_midi_event(
                    0x90, entry['note'], entry['velocity'], entry['on'] - start
                ))
                emitted = True
            if start <= entry['off'] < start + frames:
                events.append(_midi_event(0x80, entry['note'], 0, entry['off'] - start))
                emitted = True
            if entry['off'] >= start + frames:
                remaining.append(entry)
            elif not emitted and entry['off'] < start:
                continue
        self.notes = remaining
        return events

    def _oscillator(self, frames):
        import math
        increment = 2.0 * math.pi * 220.0 / SAMPLE_RATE
        samples = []
        phase = self.osc_phase
        for _ in range(frames):
            samples.append(math.sin(phase) * 0.25)
            phase += increment
        self.osc_phase = phase % (2.0 * math.pi)
        return samples

    def audio_loop(self):
        global _render_frame
        started = time.monotonic()
        while self.running:
            elapsed = time.monotonic() - started
            if self.frame < int(elapsed * SAMPLE_RATE) + int(AUDIO_LEAD * SAMPLE_RATE):
                with self.lock:
                    events = self._events_for_block(self.frame, LIVE_BLOCK)
                    audio_in = None
                    if self.role == 'effect':
                        tone = self._oscillator(LIVE_BLOCK)
                        audio_in = [tone, tone]
                    try:
                        outputs = self.plugin.process(LIVE_BLOCK, events, audio_in)
                    except Exception as exc:
                        self.send_json({'type': 'error', 'message': f'audio: {exc}'})
                        self.running = False
                        return
                    # Advance the clock under the lock so a note arriving
                    # mid-block is scheduled ahead of processed audio, not
                    # behind it (which would drop the note).
                    self.frame += LIVE_BLOCK
                    _render_frame = self.frame
                    _time_info.samplePos = float(self.frame)
                left = outputs[0] if outputs else []
                right = outputs[1] if len(outputs) > 1 else left
                pcm = bytearray(LIVE_BLOCK * 4)
                for index in range(LIVE_BLOCK):
                    l_value = left[index] if index < len(left) else 0.0
                    r_value = right[index] if index < len(right) else 0.0
                    l_value = 1.0 if l_value > 1.0 else (-1.0 if l_value < -1.0 else l_value)
                    r_value = 1.0 if r_value > 1.0 else (-1.0 if r_value < -1.0 else r_value)
                    struct.pack_into('<hh', pcm, index * 4,
                                     int(l_value * 32767.0), int(r_value * 32767.0))
                try:
                    _send_frame(self.sock, self.send_lock, FRAME_AUDIO, bytes(pcm))
                except OSError:
                    self.running = False
                    return
            else:
                time.sleep(0.004)

    # -- editor --------------------------------------------------------------
    def _editor_rect(self):
        rect = self.plugin.editor_rect()
        return rect or (640, 480)

    def open_editor(self):
        has_editor = bool(self.plugin.effect.flags & effFlagsHasEditor)
        if has_editor:
            from vst_live import create_host_window, show_window
            self.hwnd, self.client_size = create_host_window(
                self.plugin.name(), *self._editor_rect()
            )
            self.plugin.dispatch(effEditOpen, 0, 0, self.hwnd, 0.0)
            show_window(self.hwnd)
        self.send_json({
            'type': 'info',
            'name': self.plugin.name(),
            'parameters': self.parameters,
            'size': {'w': self.client_size[0], 'h': self.client_size[1]},
        })

    def capture_loop(self):
        from vst_live import capture_client_bgra
        while self.running and self.hwnd:
            try:
                result = capture_client_bgra(self.hwnd)
            except Exception:
                result = None
            if result:
                raw, width, height = result
                if (width, height) != self.client_size:
                    self.client_size = (width, height)
                    self.send_json({'type': 'size', 'w': width, 'h': height})
                payload = struct.pack('<II', width, height) + zlib.compress(raw, 3)
                try:
                    _send_frame(self.sock, self.send_lock, FRAME_VIDEO, payload)
                except OSError:
                    self.running = False
                    return
            time.sleep(CAPTURE_INTERVAL)

    def message_loop(self):
        import vst_live
        while self.running:
            for _ in range(32):
                if not vst_live.user32.PeekMessageW(
                    ctypes.byref(vst_live.msg_buffer), None, 0, 0, 1
                ):
                    break
                if vst_live.msg_buffer.message == 0x0012:  # WM_QUIT
                    self.running = False
                    break
                vst_live.user32.TranslateMessage(ctypes.byref(vst_live.msg_buffer))
                vst_live.user32.DispatchMessageW(ctypes.byref(vst_live.msg_buffer))
            if not self.running:
                break
            try:
                self.plugin.dispatch(effEditIdle, 0, 0, None, 0.0)
            except Exception:
                pass
            time.sleep(0.005)

    # -- lifecycle -----------------------------------------------------------
    def serve(self):
        try:
            self._connect()
        except OSError as exc:
            print(f'ERROR: could not reach the backend bridge: {exc}',
                  file=sys.stderr, flush=True)
            return 3
        threading.Thread(target=self.audio_loop, daemon=True).start()
        try:
            self.open_editor()
        except Exception as exc:
            self.send_json({'type': 'error', 'message': f'editor: {exc}'})
            print(f'ERROR: could not open plugin editor: {exc}',
                  file=sys.stderr, flush=True)
            self.running = False
            return 3
        if self.hwnd:
            threading.Thread(target=self.capture_loop, daemon=True).start()
            self.message_loop()
            try:
                self.plugin.dispatch(effEditClose, 0, 0, None, 0.0)
            except Exception:
                pass
        else:
            while self.running:
                time.sleep(0.2)
        self.plugin.close()
        return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plugin', required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--probe', action='store_true')
    mode.add_argument('--render', action='store_true')
    mode.add_argument('--bridge', action='store_true')
    parser.add_argument('--note', type=int, default=60)
    parser.add_argument('--velocity', type=int, default=100)
    parser.add_argument('--duration', type=float, default=1.0)
    parser.add_argument('--sample-rate', type=int, default=SAMPLE_RATE)
    parser.add_argument('--out')
    parser.add_argument('--role', choices=['instrument', 'effect'], default='instrument')
    parser.add_argument('--port', type=int, default=0)
    args = parser.parse_args()

    if not os.path.isfile(args.plugin):
        print(f'ERROR: plugin not found: {args.plugin}', file=sys.stderr, flush=True)
        return 2

    try:
        if args.probe:
            plugin = VstPlugin(args.plugin)
            try:
                plugin.open()
                info = {
                    'name': plugin.name(),
                    'path': plugin.path,
                    'params': plugin.effect.numParams,
                    'inputs': plugin.effect.numInputs,
                    'outputs': plugin.effect.numOutputs,
                    'isSynth': bool(plugin.effect.flags & effFlagsIsSynth),
                    'hasEditor': bool(plugin.effect.flags & effFlagsHasEditor),
                    'editorRect': plugin.editor_rect(),
                    'parameters': plugin.parameters(),
                }
            finally:
                plugin.close()
            print(json.dumps(info))
            return 0

        if args.render:
            if not args.out:
                print('ERROR: --out is required with --render',
                      file=sys.stderr, flush=True)
                return 2
            render_note(
                args.plugin, args.note, args.velocity, args.duration, args.out,
                sample_rate=args.sample_rate,
            )
            return 0

        host = BridgeHost(args.plugin, args.role, args.port)
        return host.serve()
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr, flush=True)
        return 3


if __name__ == '__main__':
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
    sys.exit(main())
