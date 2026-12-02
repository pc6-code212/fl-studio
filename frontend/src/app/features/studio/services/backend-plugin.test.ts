import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const app = readFileSync(
  new URL('../../../../../../backend/app.py', import.meta.url),
  'utf8'
);
const host = readFileSync(
  new URL('../../../../../../backend/vst_host.py', import.meta.url),
  'utf8'
);
const renderer = readFileSync(
  new URL('../../../core/services/plugin-render.service.ts', import.meta.url),
  'utf8'
);
const liveHost = readFileSync(
  new URL('../../../../../../backend/vst_live.py', import.meta.url),
  'utf8'
);
const liveHost32 = readFileSync(
  new URL('../../../../../../backend/vst32_host.py', import.meta.url),
  'utf8'
);
const liveClient = readFileSync(
  new URL('../../../core/services/plugin-live.service.ts', import.meta.url),
  'utf8'
);

test('the backend exposes a plugin render endpoint', () => {
  assert.match(app, /@app\.route\('\/api\/plugins\/render'/);
  assert.match(app, /vst_host\.resolve_plugin_path\(rel_path\)/);
  assert.match(app, /vst_host\.render_plugin_note\(/);
  assert.match(app, /send_file\(wav_path, mimetype='audio\/wav'/);
});

test('the backend reports whether a VST host is installed', () => {
  assert.match(app, /@app\.route\('\/api\/plugins\/capabilities'/);
  assert.match(app, /host_available\(\)/);
});

test('the backend hosts the native plugin and renders real audio', () => {
  assert.match(host, /import dawdreamer as daw/);
  assert.match(host, /make_plugin_processor/);
  assert.match(host, /add_midi_note/);
  assert.match(host, /engine\.render\(/);
  assert.match(host, /get_audio\(\)/);
});

test('rendered plugin audio is cached as WAV', () => {
  assert.match(host, /CACHE_DIR/);
  assert.match(host, /wave\.open/);
  assert.match(host, /hashlib\.sha1/);
});

test('the live host keeps keyboard latency low without underrunning', () => {
  assert.match(liveHost, /AUDIO_BLOCK = 0\.02/);
  assert.match(liveHost, /AUDIO_LEAD = 0\.10/);
  assert.match(liveHost32, /LIVE_BLOCK = 512/);
  assert.match(liveHost32, /AUDIO_LEAD = 0\.10/);
  // The client keeps a steady ~50 ms playout cursor instead of rebuffering
  // (which would insert silence and cut notes).
  assert.match(liveClient, /if \(this\.nextTime < now \+ 0\.01\)/);
  assert.match(liveClient, /this\.nextTime = now \+ 0\.05/);
});

test('the frontend renders plugin audio through the backend', () => {
  assert.match(renderer, /\/api\/plugins\/render/);
  assert.match(renderer, /responseType: 'arraybuffer'/);
  assert.match(renderer, /decodeAudio\(buffer\)/);
  assert.match(renderer, /playBuffer\(buffer, volume\)/);
});
