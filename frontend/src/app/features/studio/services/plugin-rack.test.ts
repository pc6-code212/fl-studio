import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const store = readFileSync(new URL('./studio.store.ts', import.meta.url), 'utf8');
const engine = readFileSync(
  new URL('../../../core/services/audio-engine.service.ts', import.meta.url),
  'utf8'
);
const page = readFileSync(
  new URL('../pages/studio.page.html', import.meta.url),
  'utf8'
);
const pageTs = readFileSync(
  new URL('../pages/studio.page.ts', import.meta.url),
  'utf8'
);

function method(source: string, name: string): string {
  return (
    new RegExp(
      `\\n  (?:private\\s+)?${name}\\([^)]*\\)[^{]*\\{([\\s\\S]*?)\\n  \\}`
    ).exec(source)?.[1] ?? ''
  );
}

test('instruments from the browser become plugin channels', () => {
  const body = method(store, 'addPluginToRack');
  assert.match(body, /isPluginNode\(node\)/);
  assert.match(body, /pluginCategory\(node\) === 'effect'/);
  assert.match(body, /kind:\s*'plugin'/);
  assert.match(body, /pluginPath/);
  assert.match(body, /channels:\s*\[\.\.\.item\.channels,\s*channel\]/);
  assert.match(body, /openPanel\('channelRack'\)/);
});

test('effects are routed to the mixer, never to the channel rack', () => {
  const add = method(store, 'addPlugin');
  assert.match(add, /pluginCategory\(node\) === 'effect'/);
  assert.match(add, /this\.addEffectToMixer\(node\)/);
  assert.match(add, /this\.addPluginToRack\(node\)/);

  const effect = method(store, 'addEffectToMixer');
  assert.match(effect, /pluginCategory\(node\) !== 'effect'/);
  assert.match(effect, /effects:\s*\[\.\.\.\(channel\.effects \?\? \[\]\),\s*name\]/);
  assert.match(effect, /openPanel\('mixer'\)/);
  assert.doesNotMatch(effect, /channels:\s*\[\.\.\./);
});

test('the new plugin channel reuses the plugin binary path', () => {
  const body = method(store, 'addPluginToRack');
  assert.match(body, /firstPluginFile\(node\)/);
  assert.match(body, /pluginFile\?\.path \?\? node\.path/);
});

test('plugin channels stream the backend-rendered sound', () => {
  const body = method(store, 'playChannelNote');
  assert.match(body, /channel\.kind === 'plugin' && channel\.pluginPath/);
  assert.match(body, /this\.pluginAudio\.play/);
  assert.match(body, /this\.engine\.playChannelNote/);
});

test('keyboard notes voice the open live plugin instead of a slow render', () => {
  const body = method(store, 'playChannelNote');
  assert.match(body, /this\.isLivePlugin\(path\)/);
  assert.match(body, /this\.live\.noteOn\(noteToMidi\(label\),\s*100,\s*1\.2\)/);

  const live = method(store, 'isLivePlugin');
  assert.match(live, /this\.live\.status\(\)\.state !== 'live'/);
  assert.match(live, /this\.activePlugin\(\)/);
  assert.match(live, /firstPluginFile\(node\)/);
  assert.match(live, /=== path/);
});

test('opening the plugin webview is guarded to plugin nodes', () => {
  const body = method(store, 'openPluginWindow');
  assert.match(body, /isPluginNode\(node\)/);
  assert.match(body, /activePlugin\.set\(node\)/);

  const close = method(store, 'closePluginWindow');
  assert.match(close, /activePlugin\.set\(null\)/);
});

test('the audio engine still holds a synth fallback voice path', () => {
  assert.match(engine, /kind\?:\s*'synth'\s*\|\s*'plugin'/);
  assert.match(engine, /if \(kind === 'plugin'\)/);
  assert.match(engine, /this\.playPluginVoice\(ctx, t, vol, freq, voice\)/);
  assert.match(engine, /playBuffer\(buffer: AudioBuffer, volume: number\)/);
});

test('the page wires plugins to the store and renders the webview', () => {
  assert.match(page, /\(openPlugin\)="store\.openPluginWindow\(\$event\)"/);
  assert.match(page, /\(addPlugin\)="store\.addPlugin\(\$event\)"/);
  assert.match(page, /<app-plugin-window/);
  assert.match(page, /\(add\)="store\.addPlugin\(\$event\)"/);
  assert.match(page, /\(preview\)="store\.previewPlugin\(\$event\)"/);
  assert.match(page, /\(close\)="store\.closePluginWindow\(\)"/);
  assert.match(pageTs, /PluginWindowComponent/);
});

test('mixer strips expose their effect inserts', () => {
  assert.match(page, /removeEffect\)="store\.removeEffectFromMixer\(\$event\.id, \$event\.index\)"/);
  assert.match(store, /removeEffectFromMixer\(channelId: number, index: number\)/);
});
