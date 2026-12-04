"""Application state: patterns, channels, playlist and transport clock."""

from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Qt, Signal

import library
import models
import project
from models import (
    Channel, PanelState, Pattern, PianoRow, PlaylistClip, PlaylistTrack,
    PLAYLIST_PALETTE, STEPS, STEPS_PER_BAR, STEPS_PER_CHANNEL_STEP,
    PIANO_ROLL_STEPS, PLAYLIST_STEPS,
)

PANEL_IDS = ('channelRack', 'pianoRoll', 'playlist', 'mixer')


def _default_panels() -> dict[str, PanelState]:
    return {
        'channelRack': PanelState(open=False, x=280, y=190, width=780, height=320),
        'pianoRoll': PanelState(open=False, x=340, y=250, width=820, height=420),
        'playlist': PanelState(open=True, maximized=True, x=320, y=280, width=900, height=360),
        'mixer': PanelState(open=False, x=880, y=170, width=560, height=520),
    }


class StudioStore(QObject):
    changed = Signal()
    selection_changed = Signal(int)
    playhead_changed = Signal(int, int)
    transport_changed = Signal()
    notes_changed = Signal()
    panel_changed = Signal()
    channel_note = Signal(object, str)
    scheduled_note = Signal(object, str, float, float)
    open_plugin = Signal(object)
    status_message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bpm = 140
        self.swing = 0
        self.master_volume = 82
        self.is_playing = False
        self.is_recording = False
        self.song_mode = False
        self.current_step = -1
        self.playlist_step = -1
        self.selected_channel = 0
        self.pattern_number = 1
        self.keyboard_piano = True
        self.automation_playback = True
        self.active_notes: set[str] = set()
        self.piano_roll_bars = models.PIANO_ROLL_BARS
        self.playlist_bars = models.PLAYLIST_BARS

        self._undo_stack: list[dict] = []
        self._redo_stack: list[dict] = []
        self._restoring = False
        self._applying_automation = False

        self.patterns = models.create_patterns()
        self.playlist_tracks = models.create_playlist_tracks(self.channels)
        self.playlist_clips = models.create_playlist_clips(
            self.patterns, self.playlist_tracks)

        self.panels = _default_panels()
        self.panel_order = ['channelRack', 'pianoRoll', 'mixer', 'playlist']
        self.center_panel = 'playlist'
        self.rack_height = 320
        self.playlist_height = 240
        self.mixer_width = 316

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._advance)
        self._absolute_step = -1
        self._next_clip_id = 1000
        self._next_pattern_id = 100

    # -- derived ------------------------------------------------------------
    @property
    def active_pattern(self) -> Pattern | None:
        if 1 <= self.pattern_number <= len(self.patterns):
            return self.patterns[self.pattern_number - 1]
        return None

    @property
    def channels(self) -> list[Channel]:
        pattern = self.active_pattern
        return pattern.channels if pattern else []

    @property
    def selected(self) -> Channel | None:
        channels = self.channels
        if not channels:
            return None
        index = min(max(self.selected_channel, 0), len(channels) - 1)
        return channels[index]

    @property
    def piano_rows(self) -> list[PianoRow]:
        channel = self.selected
        return channel.notes if channel else []

    @property
    def pattern_name(self) -> str:
        pattern = self.active_pattern
        return pattern.name if pattern else 'Pattern'

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def _push_undo(self) -> None:
        if self._restoring:
            return
        self._undo_stack.append(project.to_dict(self))
        if len(self._undo_stack) > 100:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def clear_history(self) -> None:
        self._undo_stack.clear()
        self._redo_stack.clear()

    def undo(self) -> None:
        if not self._undo_stack:
            return
        self._redo_stack.append(project.to_dict(self))
        snapshot = self._undo_stack.pop()
        self._restoring = True
        try:
            project.restore(self, snapshot, preserve_hosts=True)
        finally:
            self._restoring = False
        self._emit_changed()
        self.notes_changed.emit()
        self.panel_changed.emit()
        self.selection_changed.emit(self.selected_channel)
        self.status_message.emit('Undo')

    def redo(self) -> None:
        if not self._redo_stack:
            return
        self._undo_stack.append(project.to_dict(self))
        snapshot = self._redo_stack.pop()
        self._restoring = True
        try:
            project.restore(self, snapshot, preserve_hosts=True)
        finally:
            self._restoring = False
        self._emit_changed()
        self.notes_changed.emit()
        self.panel_changed.emit()
        self.selection_changed.emit(self.selected_channel)
        self.status_message.emit('Redo')

    def reset(self) -> None:
        self.stop()
        self.bpm = 140
        self.swing = 0
        self.master_volume = 82
        self.song_mode = False
        self.selected_channel = 0
        self.pattern_number = 1
        self.keyboard_piano = True
        self.automation_playback = True
        self.active_notes.clear()
        self.piano_roll_bars = models.PIANO_ROLL_BARS
        self.playlist_bars = models.PLAYLIST_BARS
        self.patterns = models.create_patterns()
        self.playlist_tracks = models.create_playlist_tracks(self.channels)
        self.playlist_clips = models.create_playlist_clips(
            self.patterns, self.playlist_tracks)
        self.panels = _default_panels()
        self.panel_order = ['channelRack', 'pianoRoll', 'mixer', 'playlist']
        self.center_panel = 'playlist'
        self.rack_height = 320
        self.playlist_height = 240
        self.mixer_width = 316
        self._next_clip_id = 1000
        self._next_pattern_id = 100
        self.clear_history()
        self._emit_changed()
        self.notes_changed.emit()
        self.panel_changed.emit()
        self.transport_changed.emit()
        self.selection_changed.emit(0)

    def pattern_list(self) -> list[tuple[int, str]]:
        return [(index + 1, pattern.name) for index, pattern in enumerate(self.patterns)]

    def channel_step(self) -> int:
        if self.current_step < 0:
            return -1
        return (self.current_step // STEPS_PER_CHANNEL_STEP) % STEPS

    # -- notifications ------------------------------------------------------
    def _emit_changed(self) -> None:
        self.changed.emit()

    # -- selection / pattern ------------------------------------------------
    def select_channel(self, index: int) -> None:
        if 0 <= index < len(self.channels):
            self.selected_channel = index
            self.selection_changed.emit(index)
            self.status_message.emit(f'Selected {self.channels[index].name}')

    def set_pattern(self, number: int) -> None:
        if 1 <= number <= len(self.patterns):
            self.pattern_number = number
            self.selected_channel = min(self.selected_channel, len(self.channels) - 1)
            self._emit_changed()
            self.selection_changed.emit(self.selected_channel)

    def add_pattern(self) -> None:
        self._push_undo()
        pattern = Pattern(
            id=self._next_pattern_id,
            name=f'Pattern {len(self.patterns) + 1}',
            channels=models.create_channels(empty=True),
        )
        self._next_pattern_id += 1
        self.patterns.append(pattern)
        self.pattern_number = len(self.patterns)
        self.selected_channel = 0
        self._emit_changed()
        self.selection_changed.emit(0)

    # -- channel edits ------------------------------------------------------
    def set_step(self, channel_id: int, step: int, active: bool) -> None:
        channel = next((c for c in self.channels if c.id == channel_id), None)
        if channel is None:
            return
        self._push_undo()
        start = step * STEPS_PER_CHANNEL_STEP
        span = STEPS_PER_CHANNEL_STEP
        if not active:
            for row in channel.notes:
                for i in range(start, start + span):
                    row.notes.pop(i, None)
        else:
            c5 = next((r for r in channel.notes if r.label == 'C5'), None)
            if c5 is None:
                return
            c5.notes[start] = float(span)
            self.channel_note.emit(channel, 'C5')
        self._emit_changed()
        self.notes_changed.emit()

    def set_note(self, row_index: int, step: int, active: bool, length: int = 1) -> None:
        channel = self.selected
        if channel is None or not (0 <= row_index < len(channel.notes)):
            return
        self._push_undo()
        row = channel.notes[row_index]
        if active:
            row.notes[int(step)] = float(max(1, length))
            self.channel_note.emit(channel, row.label)
        else:
            row.notes.pop(int(step), None)
        self._emit_changed()
        self.notes_changed.emit()

    def remove_note(self, row_index: int, step: int) -> None:
        channel = self.selected
        if channel is None or not (0 <= row_index < len(channel.notes)):
            return
        self._push_undo()
        channel.notes[row_index].notes.pop(int(step), None)
        self._emit_changed()
        self.notes_changed.emit()

    def toggle_mute(self, channel_id: int) -> None:
        channel = next((c for c in self.channels if c.id == channel_id), None)
        if channel:
            self._push_undo()
            channel.muted = not channel.muted
            self._emit_changed()

    def toggle_solo(self, channel_id: int) -> None:
        channel = next((c for c in self.channels if c.id == channel_id), None)
        if channel:
            self._push_undo()
            channel.solo = not channel.solo
            self._emit_changed()

    def set_channel_volume(self, channel_id: int, volume: int) -> None:
        channel = next((c for c in self.channels if c.id == channel_id), None)
        if channel:
            value = max(0, min(100, int(volume)))
            if channel.volume == value:
                return
            channel.volume = value
            if self.is_playing and self.is_recording and not self._applying_automation:
                self._record_automation(channel, 'volume', value)
            self._emit_changed()

    def set_channel_pan(self, channel_id: int, pan: int) -> None:
        channel = next((c for c in self.channels if c.id == channel_id), None)
        if channel:
            value = max(0, min(100, int(pan)))
            if channel.pan == value:
                return
            channel.pan = value
            if self.is_playing and self.is_recording and not self._applying_automation:
                self._record_automation(channel, 'pan', value)
            self._emit_changed()

    def set_channel_mixer(self, channel_id: int, value: int) -> None:
        channel = next((c for c in self.channels if c.id == channel_id), None)
        if channel:
            self._push_undo()
            channel.mixer_channel = max(1, min(99, int(value)))
            self._emit_changed()

    # -- automation ---------------------------------------------------------
    def _record_automation(self, channel: Channel, param: str, value: int) -> None:
        tick = max(0, self._absolute_step)
        points = (channel.automation_volume if param == 'volume'
                  else channel.automation_pan)
        points[:] = [point for point in points if point[0] != tick]
        points.append((tick, int(value)))
        points.sort(key=lambda point: point[0])
        self.status_message.emit(
            f'{channel.name} {param} automation @ {tick}')

    def _apply_automation(self, step: int) -> None:
        changed = False
        self._applying_automation = True
        try:
            for channel in self.channels:
                for param, points in (('volume', channel.automation_volume),
                                      ('pan', channel.automation_pan)):
                    if not points:
                        continue
                    latest = None
                    for tick, value in points:
                        if tick <= step:
                            latest = value
                        else:
                            break
                    if latest is None:
                        continue
                    if param == 'volume' and channel.volume != latest:
                        channel.volume = latest
                        changed = True
                    elif param == 'pan' and channel.pan != latest:
                        channel.pan = latest
                        changed = True
        finally:
            self._applying_automation = False
        if changed:
            self._emit_changed()

    def clear_automation(self, channel_id: int | None = None) -> None:
        self._push_undo()
        for channel in self.channels:
            if channel_id is None or channel.id == channel_id:
                channel.automation_volume.clear()
                channel.automation_pan.clear()
        self._emit_changed()
        self.status_message.emit('Automation cleared')

    def toggle_automation_playback(self) -> None:
        self.automation_playback = not self.automation_playback
        self.status_message.emit(
            'Automation playback ' + ('on' if self.automation_playback else 'off'))

    # -- transport ----------------------------------------------------------
    def toggle_play(self) -> None:
        if self.is_playing:
            self.stop()
            return
        self.is_playing = True
        self._absolute_step = -1
        self.current_step = -1
        self.playlist_step = -1
        self._start_clock()
        self._advance()
        self.transport_changed.emit()

    def stop(self) -> None:
        self.is_playing = False
        self.is_recording = False
        self.current_step = -1
        self.playlist_step = -1
        self._absolute_step = -1
        self._timer.stop()
        self.transport_changed.emit()
        self.playhead_changed.emit(-1, -1)

    def toggle_record(self) -> None:
        self.is_recording = not self.is_recording
        if self.is_recording and not self.is_playing:
            self.toggle_play()
        self.transport_changed.emit()

    def set_bpm(self, value: int) -> None:
        self.bpm = max(20, min(300, int(value)))
        if self.is_playing:
            self._start_clock()

    def set_swing(self, value: int) -> None:
        self.swing = max(0, min(100, int(value)))

    def set_master_volume(self, value: int) -> None:
        self.master_volume = max(0, min(100, int(value)))
        self._emit_changed()

    def set_song_mode(self, song: bool) -> None:
        self.song_mode = bool(song)
        self._emit_changed()

    def _start_clock(self) -> None:
        step_ms = 60000.0 / self.bpm / (STEPS_PER_BAR / 4)
        self._timer.start(max(5, int(round(step_ms))))

    def _advance(self) -> None:
        if self.song_mode:
            self._absolute_step = (self._absolute_step + 1) % PLAYLIST_STEPS
            self.playlist_step = self._absolute_step
            self.current_step = self._absolute_step % PIANO_ROLL_STEPS
            self.trigger_playlist_step(self._absolute_step)
        else:
            self._absolute_step = (self._absolute_step + 1) % PIANO_ROLL_STEPS
            self.current_step = self._absolute_step
            self.playlist_step = -1
            self.trigger_pattern_step(self.active_pattern, self._absolute_step)
        if self.automation_playback and not self.is_recording:
            self._apply_automation(self._absolute_step)
        self.playhead_changed.emit(self.current_step, self.playlist_step)

    def _swing_delay(self, step: int) -> float:
        if self.swing <= 0:
            return 0.0
        step_seconds = 60.0 / (self.bpm * (STEPS_PER_BAR / 4))
        if (step // STEPS_PER_CHANNEL_STEP) % 2 == 1:
            return (self.swing / 100.0) * 0.5 * (
                STEPS_PER_CHANNEL_STEP * step_seconds)
        return 0.0

    def trigger_pattern_step(self, pattern: Pattern | None, step: int) -> None:
        if pattern is None:
            return
        any_solo = any(channel.solo for channel in pattern.channels)
        for channel in pattern.channels:
            if channel.muted or (any_solo and not channel.solo):
                continue
            self._trigger_channel_step(channel, step)

    def trigger_playlist_step(self, song_step: int) -> None:
        any_solo = any(track.solo for track in self.playlist_tracks)
        for clip in self.playlist_clips:
            if not (clip.start <= song_step < clip.start + clip.length):
                continue
            track = next((t for t in self.playlist_tracks if t.id == clip.track), None)
            if track is None or track.muted or (any_solo and not track.solo):
                continue
            channel = self.resolve_clip_channel(clip)
            if channel is None or channel.muted:
                continue
            local = (song_step - clip.start) % PIANO_ROLL_STEPS
            self._trigger_channel_step(channel, local)

    def _trigger_channel_step(self, channel: Channel, step: int) -> None:
        delay = self._swing_delay(step)
        step_seconds = 60.0 / (self.bpm * (STEPS_PER_BAR / 4))
        for row in channel.notes:
            length = row.notes.get(step)
            if length is not None:
                self.scheduled_note.emit(
                    channel, row.label, float(length) * step_seconds, delay)

    # -- notes / keyboard ---------------------------------------------------
    def press_label(self, label: str) -> None:
        self.active_notes.add(label)
        channel = self.selected
        if channel is not None:
            if self.is_recording:
                self._record_label(channel, label)
            self.channel_note.emit(channel, label)
        self.notes_changed.emit()

    def _record_label(self, channel: Channel, label: str) -> None:
        tick = self.current_step if self.current_step >= 0 else 0
        grid = STEPS_PER_CHANNEL_STEP
        quantized = max(0, min(PIANO_ROLL_STEPS - 1,
                               int(round(tick / grid)) * grid))
        row = next((item for item in channel.notes if item.label == label), None)
        if row is None:
            return
        if quantized in row.notes:
            return
        self._push_undo()
        row.notes[quantized] = float(grid)
        self._emit_changed()
        self.notes_changed.emit()
        self.status_message.emit(
            f'Recorded {label} on {channel.name} @ {quantized}')

    def release_label(self, label: str) -> None:
        if label in self.active_notes:
            self.active_notes.discard(label)
            self.notes_changed.emit()

    def release_all(self) -> None:
        if self.active_notes:
            self.active_notes.clear()
            self.notes_changed.emit()

    def preview_channel(self, channel: Channel) -> None:
        if channel.kind == 'plugin' and channel.plugin_path:
            self.open_plugin.emit(channel)
            return
        self.channel_note.emit(channel, 'C5')

    # -- panels -------------------------------------------------------------
    def panel(self, panel_id: str) -> PanelState:
        return self.panels[panel_id]

    def bring_to_front(self, panel_id: str) -> None:
        if panel_id in self.panel_order:
            self.panel_order.remove(panel_id)
            self.panel_order.append(panel_id)

    def toggle_panel(self, panel_id: str) -> None:
        state = self.panels[panel_id]
        visible = state.open and not state.collapsed
        if not visible:
            self.open_panel(panel_id)
        elif self.panel_order[-1] != panel_id:
            self.bring_to_front(panel_id)
            self.panel_changed.emit()
        else:
            self.close_panel(panel_id)

    def open_panel(self, panel_id: str) -> None:
        state = self.panels[panel_id]
        if state.open and not state.collapsed:
            self.bring_to_front(panel_id)
            self.panel_changed.emit()
            return
        for other_id, other in self.panels.items():
            if other_id != panel_id and other.maximized:
                other.maximized = False
        self.center_panel = panel_id
        state.open = True
        state.collapsed = False
        state.maximized = False
        self.bring_to_front(panel_id)
        self.panel_changed.emit()

    def close_panel(self, panel_id: str) -> None:
        state = self.panels[panel_id]
        state.open = False
        state.maximized = False
        if self.panel_order and self.panel_order[-1] == panel_id:
            self.panel_order.remove(panel_id)
            self.panel_order.insert(0, panel_id)
        self.panel_changed.emit()

    def toggle_panel_collapsed(self, panel_id: str) -> None:
        state = self.panels[panel_id]
        state.open = True
        state.collapsed = not state.collapsed
        if state.collapsed:
            state.maximized = False
        self.panel_changed.emit()

    def toggle_panel_maximized(self, panel_id: str) -> None:
        state = self.panels[panel_id]
        if not state.maximized:
            for other_id, other in self.panels.items():
                if other_id != panel_id:
                    other.maximized = False
            self.center_panel = panel_id
        state.open = True
        state.collapsed = False
        state.maximized = not state.maximized
        self.bring_to_front(panel_id)
        self.panel_changed.emit()

    def toggle_panel_floating(self, panel_id: str) -> None:
        state = self.panels[panel_id]
        state.floating = not state.floating
        state.open = True
        state.collapsed = False
        state.maximized = False
        if not state.floating:
            self.center_panel = panel_id
        self.bring_to_front(panel_id)
        self.panel_changed.emit()

    def any_center_maximized(self) -> str | None:
        for panel_id in ('channelRack', 'pianoRoll', 'playlist'):
            if self.panels[panel_id].maximized:
                return panel_id
        return None

    def set_rack_height(self, height: int) -> None:
        self.rack_height = max(120, min(620, int(height)))
        self.panel_changed.emit()

    def set_playlist_height(self, height: int) -> None:
        self.playlist_height = max(120, min(620, int(height)))
        self.panel_changed.emit()

    # -- plugins ------------------------------------------------------------
    def add_plugin(self, node: library.PluginInfo) -> None:
        if node.category == 'effect':
            self.add_effect_to_mixer(node)
        else:
            self.add_plugin_to_rack(node)

    def add_plugin_to_rack(self, node: library.PluginInfo) -> None:
        pattern = self.active_pattern
        if pattern is None or node.category == 'effect':
            return
        self._push_undo()
        new_id = max((channel.id for channel in pattern.channels), default=-1) + 1
        color = PLAYLIST_PALETTE[len(pattern.channels) % len(PLAYLIST_PALETTE)]
        channel = Channel(
            id=new_id,
            name=node.name,
            color=color,
            notes=models.create_channel_notes([]),
            volume=78,
            pan=50,
            mixer_channel=(new_id % 99) + 1,
            kind='plugin',
            plugin_path=node.path,
        )
        pattern.channels.append(channel)
        self.selected_channel = len(pattern.channels) - 1
        self.open_panel('channelRack')
        self._emit_changed()
        self.selection_changed.emit(self.selected_channel)
        self.status_message.emit(f'Added {node.name} to the channel rack')

    def add_effect_to_mixer(self, node: library.PluginInfo) -> None:
        channel = self.selected
        if channel is None or node.category != 'effect':
            return
        self._push_undo()
        channel.effects.append(node.name)
        self.open_panel('mixer')
        self._emit_changed()
        self.status_message.emit(
            f'Added {node.name} to mixer channel {channel.mixer_channel}')

    def remove_effect(self, channel_id: int, index: int) -> None:
        channel = next((c for c in self.channels if c.id == channel_id), None)
        if channel and 0 <= index < len(channel.effects):
            self._push_undo()
            channel.effects.pop(index)
            self._emit_changed()

    # -- playlist -----------------------------------------------------------
    def resolve_clip_channel(self, clip: PlaylistClip) -> Channel | None:
        if not (1 <= clip.pattern <= len(self.patterns)):
            return None
        pattern = self.patterns[clip.pattern - 1]
        for channel in pattern.channels:
            if channel.id == clip.channel_id:
                return channel
        return pattern.channels[0] if pattern.channels else None

    def toggle_playlist_clip(self, track_id: int, start: int) -> None:
        bar_start = (start // STEPS_PER_BAR) * STEPS_PER_BAR
        existing = next((clip for clip in self.playlist_clips
                         if clip.track == track_id and clip.start == bar_start), None)
        if existing is not None:
            return
        self._push_undo()
        track = next((t for t in self.playlist_tracks if t.id == track_id), None)
        pattern_number = self.pattern_number
        channel = self.channels[track_id] if track_id < len(self.channels) else self.selected
        self.playlist_clips.append(PlaylistClip(
            id=self._next_clip_id,
            track=track_id,
            start=bar_start,
            length=STEPS_PER_BAR,
            pattern=pattern_number,
            channel_id=channel.id if channel else 0,
            name=self.pattern_name,
            color=channel.color if channel else (track.color if track else '#f5a623'),
        ))
        self._next_clip_id += 1
        self._emit_changed()

    def remove_playlist_clip(self, clip_id: int) -> None:
        self._push_undo()
        self.playlist_clips = [clip for clip in self.playlist_clips if clip.id != clip_id]
        self._emit_changed()

    def toggle_playlist_mute(self, track_id: int) -> None:
        track = next((t for t in self.playlist_tracks if t.id == track_id), None)
        if track:
            self._push_undo()
            track.muted = not track.muted
            self._emit_changed()

    def toggle_playlist_solo(self, track_id: int) -> None:
        track = next((t for t in self.playlist_tracks if t.id == track_id), None)
        if track:
            self._push_undo()
            track.solo = not track.solo
            self._emit_changed()

    def open_clip(self, clip: PlaylistClip) -> None:
        if 1 <= clip.pattern <= len(self.patterns):
            self.pattern_number = clip.pattern
            channels = self.channels
            index = next((i for i, c in enumerate(channels)
                          if c.id == clip.channel_id), 0)
            self.selected_channel = index
            self.open_panel('pianoRoll')
            self._emit_changed()
            self.selection_changed.emit(index)

    def clip_notes(self, clip: PlaylistClip) -> list[tuple[int, int, float]]:
        channel = self.resolve_clip_channel(clip)
        if channel is None:
            return []
        result: list[tuple[int, int, float]] = []
        for row_index, row in enumerate(channel.notes):
            for step, length in row.notes.items():
                result.append((row_index, int(step), float(length)))
        return result

    # -- effects/meters -----------------------------------------------------
    def meter_level(self, index: int) -> int:
        if not self.is_playing:
            return 0
        return 20 + ((self.current_step * 7 + index * 23) % 70)
