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

test('plugins from the browser are added as plugin channels', () => {
  const body = method(store, 'addPluginToRack');
  assert.match(body, /isPluginNode\(node\)/);
  assert.match(body, /kind:\s*'plugin'/);
  assert.match(body, /pluginPath:\s*/);
  assert.match(body, /channels:\s*\[\.\.\.item\.channels,\s*channel\]/);
  assert.match(body, /openPanel\('channelRack'\)/);
});

test('the new plugin channel reuses the plugin binary path', () => {
  const body = method(store, 'addPluginToRack');
  assert.match(body, /firstPluginFile\(node\)/);
  assert.match(body, /pluginFile\?\.path \?\? node\.path/);
});

test('opening the plugin webview is guarded to plugin nodes', () => {
  const body = method(store, 'openPluginWindow');
  assert.match(body, /isPluginNode\(node\)/);
  assert.match(body, /activePlugin\.set\(node\)/);

  const close = method(store, 'closePluginWindow');
  assert.match(close, /activePlugin\.set\(null\)/);
});

test('channel playback forwards the plugin kind to the engine', () => {
  const body = method(store, 'playChannelNote');
  assert.match(body, /channel\.kind/);
});

test('the audio engine holds a dedicated plugin voice path', () => {
  assert.match(engine, /kind\?:\s*'synth'\s*\|\s*'plugin'/);
  assert.match(engine, /if \(kind === 'plugin'\)/);
  assert.match(engine, /this\.playPluginVoice\(ctx, t, vol, freq, voice\)/);
  for (const family of ['playGuitar', 'playSax', 'playPluginSynth']) {
    assert.match(engine, new RegExp(`${family}\\(`), family);
  }
});

test('the page wires the browser plugins to the store and renders the webview', () => {
  assert.match(page, /\(openPlugin\)="store\.openPluginWindow\(\$event\)"/);
  assert.match(page, /\(addPlugin\)="store\.addPluginToRack\(\$event\)"/);
  assert.match(page, /<app-plugin-window/);
  assert.match(page, /\(add\)="store\.addPluginToRack\(\$event\)"/);
  assert.match(page, /\(preview\)="store\.previewPlugin\(\$event\)"/);
  assert.match(page, /\(close\)="store\.closePluginWindow\(\)"/);
  assert.match(pageTs, /PluginWindowComponent/);
});
