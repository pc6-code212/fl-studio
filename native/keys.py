"""Computer-keyboard note mapping (same layout as the old web frontend)."""

from __future__ import annotations

KEY_NOTES: dict[str, int] = {
    'z': 60, 's': 61, 'x': 62, 'd': 63, 'c': 64, 'v': 65, 'g': 66,
    'b': 67, 'h': 68, 'n': 69, 'j': 70, 'm': 71, ',': 72, 'l': 73,
    '.': 74, ';': 75, '/': 76,
    'q': 72, '2': 73, 'w': 74, '3': 75, 'e': 76, 'r': 77, '5': 78,
    't': 79, '6': 80, 'y': 81, '7': 82, 'u': 83, 'i': 84, '9': 85,
    'o': 86, '0': 87, 'p': 88, '[': 89, '=': 90, ']': 91,
}

KEY_LABELS: dict[int, str] = {
    60: 'Z', 61: 'S', 62: 'X', 63: 'D', 64: 'C', 65: 'V', 66: 'G',
    67: 'B', 68: 'H', 69: 'N', 70: 'J', 71: 'M', 72: ',',
}


def note_name(midi: int) -> str:
    names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    return f'{names[int(midi) % 12]}{int(midi) // 12 - 1}'


def key_to_note(key: str) -> int | None:
    return KEY_NOTES.get(key.lower())
