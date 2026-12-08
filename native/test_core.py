"""Headless tests for the native shell's non-UI pieces.

Run with the venv313 interpreter:
    backend\\venv313\\Scripts\\python.exe native\\test_core.py
"""

from __future__ import annotations

import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np

import audio_out
import embed
import focus_guard
import ipc
import keys
import library

try:
    import plugin_host
except Exception:  # noqa: BLE001 - dawdreamer is optional for the other tests
    plugin_host = None


class KeysTest(unittest.TestCase):
    def test_computer_keyboard_maps_to_midi(self):
        self.assertEqual(keys.key_to_note('z'), 60)
        self.assertEqual(keys.key_to_note('m'), 71)
        self.assertEqual(keys.key_to_note('q'), 72)
        self.assertEqual(keys.key_to_note(']'), 91)
        self.assertIsNone(keys.key_to_note('!'))

    def test_note_names(self):
        self.assertEqual(keys.note_name(60), 'C4')
        self.assertEqual(keys.note_name(61), 'C#4')


class AudioDeviceTest(unittest.TestCase):
    """The engine must avoid MME's ~90-180 ms latency for playable keyboards."""

    def test_prefers_wasapi_default(self):
        apis = [{'name': 'MME', 'default_output_device': 1},
                {'name': 'Windows WASAPI', 'default_output_device': 8}]
        self.assertEqual(audio_out.pick_low_latency_device(apis), 8)

    def test_none_without_wasapi(self):
        apis = [{'name': 'MME', 'default_output_device': 1}]
        self.assertIsNone(audio_out.pick_low_latency_device(apis))

    def test_none_when_wasapi_has_no_output(self):
        apis = [{'name': 'Windows WASAPI', 'default_output_device': -1}]
        self.assertIsNone(audio_out.pick_low_latency_device(apis))


class FocusGuardTest(unittest.TestCase):
    """The DAW must reclaim keyboard focus stolen by an embedded editor."""

    def test_restores_when_foreign_editor_holds_focus(self):
        self.assertTrue(focus_guard.should_restore(
            fg_pid=100, focus_pid=200, our_pid=100))

    def test_ignores_plugin_popup_menu(self):
        # A preset dropdown is its own foreground window; leave it alone.
        self.assertFalse(focus_guard.should_restore(
            fg_pid=200, focus_pid=200, our_pid=100))

    def test_ignores_normal_daw_focus(self):
        self.assertFalse(focus_guard.should_restore(
            fg_pid=100, focus_pid=100, our_pid=100))

    def test_ignores_missing_focus(self):
        self.assertFalse(focus_guard.should_restore(
            fg_pid=100, focus_pid=0, our_pid=100))


class LibraryTest(unittest.TestCase):
    def test_bundled_plugins_are_discovered(self):
        plugins = library.scan()
        names = {plugin.name for plugin in plugins}
        self.assertIn('Dexed', names)
        dexed = next(plugin for plugin in plugins if plugin.name == 'Dexed')
        self.assertEqual(dexed.category, 'instrument')
        self.assertTrue(os.path.exists(dexed.path))
        self.assertTrue(any(plugin.category == 'effect' for plugin in plugins))


@unittest.skipUnless(embed.IS_WINDOWS, 'Windows-only Win32 behaviour')
class EmbedFocusTest(unittest.TestCase):
    """The embedded editor must never take keyboard focus from the DAW.

    Otherwise, after using the plugin's own preset dropdown the computer
    keyboard sends notes to the plugin instead of the DAW.
    """

    def test_container_is_created_non_activating(self):
        window = embed.ContainerWindow()
        try:
            self.assertTrue(window.hwnd)
            ex_style = int(embed._user32.GetWindowLongPtrW(
                window.hwnd, embed.GWL_EXSTYLE))
            self.assertTrue(ex_style & embed.WS_EX_NOACTIVATE)
        finally:
            window.close()

    def test_adopted_editor_is_made_non_activating(self):
        container = embed.ContainerWindow()
        editor = embed.ContainerWindow('stand-in editor')
        try:
            self.assertTrue(container.adopt(editor.hwnd))
            ex_style = int(embed._user32.GetWindowLongPtrW(
                editor.hwnd, embed.GWL_EXSTYLE))
            self.assertTrue(ex_style & embed.WS_EX_NOACTIVATE)
        finally:
            editor.close()
            container.close()


class AudioRingTest(unittest.TestCase):
    def test_blocks_are_drained_in_order(self):
        output = audio_out.AudioOutput(48000, 2, 4)
        output.push(np.full((4, 2), 0.5, dtype=np.float32))
        out = np.zeros((8, 2), dtype=np.float32)
        output._callback(out, 8, None, None)
        self.assertTrue(np.allclose(out[:4], 0.5))
        self.assertTrue(np.allclose(out[4:], 0.0))
        self.assertEqual(output.underruns, 1)

    def test_partial_block_is_carried_over(self):
        output = audio_out.AudioOutput(48000, 2, 4)
        output.push(np.ones((4, 2), dtype=np.float32))
        first = np.zeros((2, 2), dtype=np.float32)
        output._callback(first, 2, None, None)
        second = np.zeros((4, 2), dtype=np.float32)
        output._callback(second, 4, None, None)
        self.assertTrue(np.allclose(second[:2], 1.0))
        self.assertTrue(np.allclose(second[2:], 0.0))


class IpcTest(unittest.TestCase):
    def test_commands_reach_the_host(self):
        received: list[dict] = []
        done = threading.Event()

        def handler(message):
            received.append(message)
            done.set()

        server = ipc.CommandServer(handler)
        port = server.start()
        try:
            client = ipc.HostConnection(port)
            client.note_on(64, 110, 0.5)
            self.assertTrue(done.wait(5.0))
            self.assertEqual(received[0]['type'], 'note_on')
            self.assertEqual(received[0]['note'], 64)
            client.close()
        finally:
            server.close()


class _FakePlugin:
    """Minimal stand-in for a dawdreamer PluginProcessor."""

    def __init__(self):
        self.notes: list[tuple[int, float, float]] = []

    def add_midi_note(self, note, velocity, start, duration):
        self.notes.append((note, float(start), float(duration)))

    def clear_midi(self):
        self.notes.clear()


class _FakeEngine:
    """Emulates dawdreamer 0.9: render() always restarts at time 0 and
    get_audio() returns the whole render for the requested duration."""

    def __init__(self, plugin, sr=44100):
        self.plugin = plugin
        self.sr = sr
        self._audio = np.zeros((1, 0), dtype=np.float32)
        self.render_calls = 0
        self.fail_next = 0

    def render(self, duration):
        self.assert_positive(duration)
        self.render_calls += 1
        if self.fail_next:
            self.fail_next -= 1
            raise RuntimeError('simulated preset-load race')
        n = max(0, int(round(duration * self.sr)))
        audio = np.zeros((1, n), dtype=np.float32)
        for note, start, dur in self.plugin.notes:
            begin = max(0, int(round(start * self.sr)))
            end = min(n, int(round((start + dur) * self.sr)))
            if end > begin:
                audio[0, begin:end] = (note % 12 + 1) / 12.0
        self._audio = audio

    @staticmethod
    def assert_positive(duration):
        if duration <= 0:
            raise ValueError('duration must be positive')

    def get_audio(self):
        return self._audio


@unittest.skipIf(plugin_host is None, 'dawdreamer is not installed')
class PluginHostRenderTest(unittest.TestCase):
    def _state(self):
        plugin = _FakePlugin()
        engine = _FakeEngine(plugin)
        state = plugin_host.HostState(engine, plugin, None, 'instrument')
        return state, plugin, engine

    def test_note_at_playhead_is_included_in_next_chunk(self):
        # Regression: render() must cover the whole timeline up to the playhead,
        # otherwise notes scheduled after the first block never sound.
        state, plugin, engine = self._state()
        state.render_time = 0.25
        state._active_until = 1.0
        state._previous = int(round(0.25 * engine.sr))
        plugin.add_midi_note(60, 100, 0.25, 0.5)

        block = state._render_pass()

        self.assertIsNotNone(block)
        self.assertGreater(len(block), 0)
        self.assertTrue(np.all(block > 0))

    def test_idle_note_rewinds_timeline(self):
        state, plugin, _engine = self._state()
        state.render_time = 0.3
        state._active_until = 0.2
        state._previous = 12345

        state.handle({'type': 'note_on', 'note': 64, 'velocity': 100,
                      'duration': 0.5})

        self.assertEqual(state.render_time, 0.0)
        self.assertEqual(state._previous, 0)
        self.assertEqual(plugin.notes, [(64, 0.0, 0.5)])
        self.assertAlmostEqual(state._active_until, 0.5)

    def test_overlapping_note_uses_current_playhead(self):
        state, plugin, _engine = self._state()
        state.render_time = 0.1
        state._active_until = 0.5
        state._previous = 4410

        state.handle({'type': 'note_on', 'note': 67, 'velocity': 100,
                      'duration': 0.5})

        self.assertAlmostEqual(state.render_time, 0.1)
        self.assertEqual(plugin.notes, [(67, 0.1, 0.5)])
        self.assertAlmostEqual(state._active_until, 0.6)

    def test_render_fault_recovers_instead_of_stopping(self):
        # Loading a preset in the embedded editor can make the next render
        # throw. The host must keep running so the next note still plays.
        state, _plugin, engine = self._state()
        state.handle({'type': 'note_on', 'note': 60, 'velocity': 100,
                      'duration': 1.0})
        engine.fail_next = 1

        self.assertIsNone(state._render_pass())
        self.assertTrue(state.running)
        self.assertEqual(state.render_time, 0.0)
        self.assertEqual(state._previous, 0)
        self.assertEqual(state._active_until, 0.0)

        state.handle({'type': 'note_on', 'note': 64, 'velocity': 100,
                      'duration': 1.0})
        block = state._render_pass()
        self.assertIsNotNone(block)
        self.assertGreater(len(block), 0)
        self.assertTrue(np.all(block > 0))

    def test_render_is_batched_not_per_block(self):
        # Regression: rendering the whole timeline for every 256-sample block
        # made playback slower the longer it ran. A 2s note should need only a
        # handful of renders, not one per block (~344).
        state, _plugin, engine = self._state()
        state.handle({'type': 'note_on', 'note': 60, 'velocity': 100,
                      'duration': 2.0})

        blocks = 0
        while state.render_time < 2.0 and blocks < 2000:
            state._render_pass()
            blocks += 1

        self.assertGreater(blocks, 100)
        self.assertLessEqual(engine.render_calls, 10)

    def test_clear_midi_ends_active_window(self):
        state, plugin, _engine = self._state()
        state.render_time = 0.2
        state._active_until = 1.0
        plugin.add_midi_note(60, 100, 0.2, 0.8)

        state.handle({'type': 'clear_midi'})

        self.assertEqual(plugin.notes, [])
        self.assertEqual(state._active_until, state.render_time)


if __name__ == '__main__':
    unittest.main(verbosity=2)
