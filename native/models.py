"""Data model + factory defaults copied from the Angular studio store."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

STEPS = 16
STEPS_PER_BAR = 48
STEPS_PER_CHANNEL_STEP = STEPS_PER_BAR // STEPS
PIANO_ROLL_BARS = 4
PIANO_ROLL_STEPS = PIANO_ROLL_BARS * STEPS_PER_BAR
PLAYLIST_BARS = 64
PLAYLIST_STEPS = PLAYLIST_BARS * STEPS_PER_BAR

NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

PLAYLIST_PALETTE = [
    '#e2574c', '#e08a3c', '#d8c049', '#8bbf4a', '#42a5a0', '#4a7fd0',
    '#8557c9', '#c057a8', '#d06a8c', '#b08a3c', '#7bc44a', '#3ac4a0',
    '#3aa0c4', '#5a7fd0', '#8557c9', '#c057a8', '#d0684a', '#c9a03c',
    '#6abf6a', '#4aa8a0',
]

PATTERN_NAMES = ['Intro', 'Verse', 'Build', 'Drop', 'Break', 'Outro', 'Fill', 'Idea']


def note_to_midi(label: str) -> int:
    match = re.match(r'^([A-G]#?)(-?\d+)$', label)
    if not match:
        return 60
    name, octave = match.group(1), int(match.group(2))
    return (octave + 1) * 12 + NOTE_NAMES.index(name)


@dataclass
class PianoRow:
    label: str
    black: bool
    notes: dict[int, float] = field(default_factory=dict)


@dataclass
class Channel:
    id: int
    name: str
    color: str
    notes: list[PianoRow]
    volume: int = 78
    pan: int = 50
    mixer_channel: int = 1
    muted: bool = False
    solo: bool = False
    kind: str = 'synth'          # 'synth' | 'plugin'
    plugin_path: str = ''
    effects: list[str] = field(default_factory=list)
    automation_volume: list[tuple[int, int]] = field(default_factory=list)
    automation_pan: list[tuple[int, int]] = field(default_factory=list)
    host: Any = None
    status: str = ''

    @property
    def steps(self) -> list[bool]:
        return sync_steps(self.notes)


@dataclass
class Pattern:
    id: int
    name: str
    channels: list[Channel]


@dataclass
class PlaylistTrack:
    id: int
    name: str
    color: str
    muted: bool = False
    solo: bool = False


@dataclass
class PlaylistClip:
    id: int
    track: int
    start: int
    length: int
    pattern: int
    channel_id: int
    name: str
    color: str


@dataclass
class PanelState:
    open: bool = False
    collapsed: bool = False
    maximized: bool = False
    floating: bool = False
    x: int = 280
    y: int = 190
    width: int = 780
    height: int = 320


def create_piano_rows() -> list[PianoRow]:
    labels: list[str] = []
    for octave in range(0, 11):
        for name in NOTE_NAMES:
            labels.append(f'{name}{octave}')
    return [
        PianoRow(label=label, black='#' in label, notes={})
        for label in reversed(labels)
    ]


def create_channel_notes(active_steps: list[int] | None = None) -> list[PianoRow]:
    rows = create_piano_rows()
    c5 = next(row for row in rows if row.label == 'C5')
    for step in active_steps or []:
        index = step * STEPS_PER_CHANNEL_STEP
        c5.notes[index] = float(STEPS_PER_CHANNEL_STEP)
    return rows


def sync_steps(notes: list[PianoRow]) -> list[bool]:
    result: list[bool] = []
    for step in range(STEPS):
        start = step * STEPS_PER_CHANNEL_STEP
        end = start + STEPS_PER_CHANNEL_STEP
        active = False
        for row in notes:
            for index in row.notes:
                if start <= index < end:
                    active = True
                    break
            if active:
                break
        result.append(active)
    return result


def _make_channel(
    channel_id: int,
    name: str,
    color: str,
    active_steps: list[int] | None = None,
    empty: bool = False,
) -> Channel:
    notes = create_channel_notes([] if empty else active_steps)
    return Channel(
        id=channel_id,
        name=name,
        color=color,
        notes=notes,
        volume=78,
        pan=50,
        mixer_channel=channel_id + 1,
    )


def create_channels(empty: bool = False) -> list[Channel]:
    return [
        _make_channel(0, 'Kick', '#e2574c', [0, 4, 8, 12], empty),
        _make_channel(1, 'Clap', '#e08a3c', [4, 12], empty),
        _make_channel(2, 'Hat', '#d8c049', [0, 2, 4, 6, 8, 10, 12, 14], empty),
        _make_channel(3, 'Snare', '#8bbf4a', [7, 15], empty),
        _make_channel(4, '808 Bass', '#42a5a0', [0, 6, 10], empty),
        _make_channel(5, 'Lead', '#4a7fd0', [0, 3, 6, 8, 11, 14], empty),
        _make_channel(6, 'Pad', '#8557c9', [0, 8], empty),
        _make_channel(7, 'FX Riser', '#c057a8', [], empty),
    ]


def create_patterns() -> list[Pattern]:
    return [
        Pattern(id=index, name=name, channels=create_channels())
        for index, name in enumerate(PATTERN_NAMES)
    ]


def create_playlist_tracks(channels: list[Channel]) -> list[PlaylistTrack]:
    tracks: list[PlaylistTrack] = []
    for index in range(50):
        channel = channels[index] if index < len(channels) else None
        tracks.append(PlaylistTrack(
            id=index,
            name=channel.name if channel else f'Track {index + 1}',
            color=channel.color if channel else PLAYLIST_PALETTE[index % len(PLAYLIST_PALETTE)],
        ))
    return tracks


def create_playlist_clips(patterns: list[Pattern],
                          tracks: list[PlaylistTrack]) -> list[PlaylistClip]:
    def make(clip_id: int, track_index: int, start_bar: int, bars: int,
             pattern_number: int) -> PlaylistClip:
        track = tracks[track_index]
        channels = patterns[pattern_number - 1].channels
        channel = next((c for c in channels if c.id == track.id), None)
        if channel is None and channels:
            channel = channels[track.id % len(channels)]
        return PlaylistClip(
            id=clip_id,
            track=track.id,
            start=start_bar * STEPS_PER_BAR,
            length=bars * STEPS_PER_BAR,
            pattern=pattern_number,
            channel_id=channel.id if channel else 0,
            name=PATTERN_NAMES[(pattern_number - 1) % len(PATTERN_NAMES)],
            color=channel.color if channel else track.color,
        )

    specs = [
        (0, 0, 0, 2, 1), (1, 0, 2, 2, 2), (2, 0, 4, 2, 3), (3, 0, 6, 2, 4),
        (4, 1, 2, 2, 2), (5, 1, 6, 2, 4), (6, 2, 1, 1, 1), (7, 2, 3, 2, 2),
        (8, 2, 5, 1, 3), (9, 2, 6, 2, 4), (10, 3, 4, 2, 3), (11, 3, 6, 2, 4),
        (12, 4, 0, 4, 1), (13, 4, 6, 2, 4), (14, 5, 2, 2, 2), (15, 5, 5, 1, 3),
        (16, 5, 6, 2, 4), (17, 6, 0, 2, 1), (18, 6, 4, 4, 3), (19, 7, 4, 1, 3),
        (20, 7, 6, 2, 4),
    ]
    return [make(*spec) for spec in specs]
