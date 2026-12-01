import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const ts = readFileSync(
  new URL('./plugin-window.component.ts', import.meta.url),
  'utf8'
);
const html = readFileSync(
  new URL('./plugin-window.component.html', import.meta.url),
  'utf8'
);
const css = readFileSync(
  new URL('./plugin-window.component.css', import.meta.url),
  'utf8'
);

test('the plugin window takes a library node and exposes editor actions', () => {
  assert.match(ts, /readonly node = input<LibraryNode \| null>\(null\);/);
  for (const event of ['add', 'preview', 'close']) {
    assert.match(ts, new RegExp(`readonly ${event} = output<[^>]*>\\(\\);`));
  }
});

test('the plugin editor shows the plugin name and its sound family', () => {
  assert.match(ts, /pluginDisplayName\(node\)/);
  assert.match(ts, /pluginFamily\(node\)/);
  assert.match(html, /\{\{ name\(\) \}\}/);
  assert.match(html, /\{\{ familyLabel\(\) \}\}/);
});

test('the plugin editor can audition and add the plugin to the rack', () => {
  assert.match(html, /\(click\)="onPreview\(\)"/);
  assert.match(html, /\(click\)="onAdd\(\)"/);
  assert.match(html, /Add to Channel Rack/);

  const add = /onAdd\(\): void \{([\s\S]*?)\n  \}/.exec(ts)?.[1] ?? '';
  assert.match(add, /this\.add\.emit\(node\)/);

  const preview = /onPreview\(\): void \{([\s\S]*?)\n  \}/.exec(ts)?.[1] ?? '';
  assert.match(preview, /this\.preview\.emit\(node\)/);
});

test('effect plugins are added to the mixer, not the channel rack', () => {
  assert.match(ts, /pluginCategory\(node\)/);
  assert.match(ts, /readonly isEffect = computed\(\(\) => this\.category\(\) === 'effect'\)/);
  assert.match(html, /@if \(!isEffect\(\)\)/);
  assert.match(html, /Add to Mixer/);
  assert.match(html, /Add to Channel Rack/);
});

test('the webview floats above the workspace with a dismiss backdrop', () => {
  assert.match(css, /:host\s*\{[^}]*position:\s*fixed/);
  assert.match(css, /:host\s*\{[^}]*z-index:\s*5000/);
  assert.match(html, /class="plugin-backdrop" \(click\)="close\.emit\(\)"/);
});
