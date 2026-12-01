import test from 'node:test';
import assert from 'node:assert/strict';
import { noteToFrequency, noteToMidi } from './notes.ts';

test('note labels map to MIDI note numbers', () => {
  assert.equal(noteToMidi('C4'), 60);
  assert.equal(noteToMidi('A4'), 69);
  assert.equal(noteToMidi('C5'), 72);
  assert.equal(noteToMidi('C#4'), 61);
  assert.equal(noteToMidi('not-a-note'), 69);
});

test('frequency still follows equal temperament', () => {
  assert.equal(noteToFrequency('A4'), 440);
  assert.ok(Math.abs(noteToFrequency('C5') - 523.25) < 0.1);
});
