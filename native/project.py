"""Project serialization and in-place state restore for the native app."""

from __future__ import annotations

import json
import os
from typing import Any

import models
from models import Channel, PanelState, Pattern, PlaylistClip, PlaylistTrack

FORMAT = 'flstudio-native'
VERSION = 1


def _channel_to_dict(channel: Channel) -> dict[str, Any]:
    return {
        'id': channel.id,
        'name': channel.name,
        'color': channel.color,
        'volume': channel.volume,
        'pan': channel.pan,
        'mixer_channel': channel.mixer_channel,
        'muted': channel.muted,
        'solo': channel.solo,
        'kind': channel.kind,
        'plugin_path': channel.plugin_path,
        'effects': list(channel.effects),
        'automation_volume': [[int(t), int(v)] for t, v in channel.automation_volume],
        'automation_pan': [[int(t), int(v)] for t, v in channel.automation_pan],
        'notes': {
            row.label: {str(int(step)): float(length)
                        for step, length in row.notes.items()}
            for row in channel.notes
            if row.notes
        },
    }


def _panel_to_dict(state: PanelState) -> dict[str, Any]:
    return {
        'open': state.open,
        'collapsed': state.collapsed,
        'maximized': state.maximized,
        'floating': state.floating,
        'x': state.x,
        'y': state.y,
        'width': state.width,
        'height': state.height,
    }


def to_dict(store) -> dict[str, Any]:
    return {
        'format': FORMAT,
        'version': VERSION,
        'bpm': store.bpm,
        'swing': store.swing,
        'master_volume': store.master_volume,
        'pattern_number': store.pattern_number,
        'selected_channel': store.selected_channel,
        'song_mode': store.song_mode,
        'keyboard_piano': store.keyboard_piano,
        'automation_playback': store.automation_playback,
        'piano_roll_bars': store.piano_roll_bars,
        'playlist_bars': store.playlist_bars,
        'patterns': [
            {
                'id': pattern.id,
                'name': pattern.name,
                'channels': [_channel_to_dict(channel)
                             for channel in pattern.channels],
            }
            for pattern in store.patterns
        ],
        'playlist_tracks': [
            {
                'id': track.id,
                'name': track.name,
                'color': track.color,
                'muted': track.muted,
                'solo': track.solo,
            }
            for track in store.playlist_tracks
        ],
        'playlist_clips': [
            {
                'id': clip.id,
                'track': clip.track,
                'start': clip.start,
                'length': clip.length,
                'pattern': clip.pattern,
                'channel_id': clip.channel_id,
                'name': clip.name,
                'color': clip.color,
            }
            for clip in store.playlist_clips
        ],
        'panels': {panel_id: _panel_to_dict(state)
                   for panel_id, state in store.panels.items()},
        'panel_order': list(store.panel_order),
        'center_panel': store.center_panel,
        'rack_height': store.rack_height,
        'playlist_height': store.playlist_height,
        'mixer_width': store.mixer_width,
    }


def _apply_channel(channel: Channel, data: dict[str, Any]) -> Channel:
    channel.id = int(data.get('id', channel.id))
    channel.name = data.get('name', channel.name)
    channel.color = data.get('color', channel.color)
    channel.volume = int(data.get('volume', channel.volume))
    channel.pan = int(data.get('pan', channel.pan))
    channel.mixer_channel = int(data.get('mixer_channel', channel.mixer_channel))
    channel.muted = bool(data.get('muted', channel.muted))
    channel.solo = bool(data.get('solo', channel.solo))
    channel.kind = data.get('kind', channel.kind)
    channel.plugin_path = data.get('plugin_path', channel.plugin_path)
    channel.effects = list(data.get('effects', []))
    channel.automation_volume = [
        (int(point[0]), int(point[1]))
        for point in data.get('automation_volume', [])
    ]
    channel.automation_pan = [
        (int(point[0]), int(point[1]))
        for point in data.get('automation_pan', [])
    ]
    notes = data.get('notes', {})
    for row in channel.notes:
        stored = notes.get(row.label, {})
        row.notes = {int(step): float(length)
                     for step, length in stored.items()}
    return channel


def restore(store, data: dict[str, Any], preserve_hosts: bool = True) -> None:
    """Apply a serialized project to ``store`` in place.

    Existing channel objects are reused so live plugin hosts and embedded
    editor windows survive undo/redo. Channels that disappear are stopped.
    """
    old_patterns = {pattern.id: pattern for pattern in store.patterns}
    patterns: list[Pattern] = []
    for pattern_index, pattern_data in enumerate(data.get('patterns', [])):
        pattern_id = int(pattern_data.get('id', pattern_index))
        pattern = old_patterns.get(pattern_id)
        if pattern is None:
            pattern = Pattern(
                id=pattern_id,
                name=pattern_data.get('name', f'Pattern {pattern_index + 1}'),
                channels=[],
            )
        pattern.name = pattern_data.get('name', pattern.name)
        old_channels = {channel.id: channel for channel in pattern.channels}
        channels: list[Channel] = []
        for channel_data in pattern_data.get('channels', []):
            channel_id = int(channel_data.get('id', len(channels)))
            channel = old_channels.pop(channel_id, None)
            if channel is None:
                channel = Channel(
                    id=channel_id,
                    name=channel_data.get('name', 'Channel'),
                    color=channel_data.get('color', '#f5a623'),
                    notes=models.create_channel_notes([]),
                )
            channels.append(_apply_channel(channel, channel_data))
        if preserve_hosts:
            for leftover in old_channels.values():
                if leftover.host is not None:
                    leftover.host.stop()
        pattern.channels = channels
        patterns.append(pattern)

    if preserve_hosts:
        used_ids = {pattern.id for pattern in patterns}
        for pattern_id, pattern in old_patterns.items():
            if pattern_id in used_ids:
                continue
            for channel in pattern.channels:
                if channel.host is not None:
                    channel.host.stop()
    store.patterns = patterns or models.create_patterns()

    old_tracks = {track.id: track for track in store.playlist_tracks}
    tracks: list[PlaylistTrack] = []
    for track_data in data.get('playlist_tracks', []):
        track_id = int(track_data.get('id', len(tracks)))
        track = old_tracks.get(track_id)
        if track is None:
            track = PlaylistTrack(
                id=track_id,
                name=track_data.get('name', f'Track {track_id + 1}'),
                color=track_data.get('color', '#f5a623'),
            )
        track.name = track_data.get('name', track.name)
        track.color = track_data.get('color', track.color)
        track.muted = bool(track_data.get('muted', track.muted))
        track.solo = bool(track_data.get('solo', track.solo))
        tracks.append(track)
    store.playlist_tracks = tracks or models.create_playlist_tracks(
        store.channels)

    store.playlist_clips = [
        PlaylistClip(
            id=int(clip_data['id']),
            track=int(clip_data['track']),
            start=int(clip_data['start']),
            length=int(clip_data['length']),
            pattern=int(clip_data['pattern']),
            channel_id=int(clip_data['channel_id']),
            name=str(clip_data.get('name', 'Clip')),
            color=str(clip_data.get('color', '#f5a623')),
        )
        for clip_data in data.get('playlist_clips', [])
    ]

    store.bpm = max(20, min(300, int(data.get('bpm', store.bpm))))
    store.swing = max(0, min(100, int(data.get('swing', store.swing))))
    store.master_volume = max(
        0, min(100, int(data.get('master_volume', store.master_volume))))
    store.song_mode = bool(data.get('song_mode', store.song_mode))
    store.keyboard_piano = bool(data.get('keyboard_piano', store.keyboard_piano))
    store.automation_playback = bool(
        data.get('automation_playback', store.automation_playback))
    store.piano_roll_bars = int(
        data.get('piano_roll_bars', store.piano_roll_bars))
    store.playlist_bars = int(data.get('playlist_bars', store.playlist_bars))
    store.pattern_number = max(
        1, min(len(store.patterns),
               int(data.get('pattern_number', store.pattern_number))))

    for panel_id, panel_data in data.get('panels', {}).items():
        state = store.panels.get(panel_id)
        if state is None:
            store.panels[panel_id] = PanelState()
            state = store.panels[panel_id]
        for key, value in panel_data.items():
            if hasattr(state, key):
                setattr(state, key, value)
    order = [panel_id for panel_id in data.get('panel_order', [])
             if panel_id in store.panels]
    for panel_id in store.panel_order:
        if panel_id not in order:
            order.append(panel_id)
    store.panel_order = order
    center = data.get('center_panel', store.center_panel)
    if center in store.panels:
        store.center_panel = center
    store.rack_height = int(data.get('rack_height', store.rack_height))
    store.playlist_height = int(
        data.get('playlist_height', store.playlist_height))
    store.mixer_width = int(data.get('mixer_width', store.mixer_width))

    store.selected_channel = max(
        0, min(max(0, len(store.channels) - 1),
               int(data.get('selected_channel', store.selected_channel))))
    store._next_pattern_id = max(
        [pattern.id for pattern in store.patterns] + [0]) + 1
    store._next_clip_id = max(
        [clip.id for clip in store.playlist_clips] + [0]) + 1


def write(path: str, store) -> None:
    with open(path, 'w', encoding='utf-8') as handle:
        json.dump(to_dict(store), handle, indent=2)


def read(path: str) -> dict[str, Any]:
    with open(path, 'r', encoding='utf-8') as handle:
        data = json.load(handle)
    if data.get('format') != FORMAT:
        raise ValueError('Not a FL Studio native project file')
    return data


def load(path: str, store, preserve_hosts: bool = False) -> None:
    restore(store, read(path), preserve_hosts=preserve_hosts)


def save(store, path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    write(path, store)
