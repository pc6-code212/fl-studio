import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const ts = readFileSync(
  new URL('./browser-panel.component.ts', import.meta.url),
  'utf8'
);
const html = readFileSync(
  new URL('./browser-panel.component.html', import.meta.url),
  'utf8'
);

test('the browser exposes plugin open and add events', () => {
  assert.match(ts, /readonly openPlugin = output<LibraryNode>\(\);/);
  assert.match(ts, /readonly addPlugin = output<LibraryNode>\(\);/);
});

test('clicking a plugin opens it and double-click adds it to the rack', () => {
  const open = /onPluginClick\(node: LibraryNode\): void \{([\s\S]*?)\n  \}/.exec(
    ts
  )?.[1] ?? '';
  assert.match(open, /isPluginNode\(node\)/);
  assert.match(open, /this\.openPlugin\.emit\(node\)/);

  const add = /onPluginAdd\(node: LibraryNode\): void \{([\s\S]*?)\n  \}/.exec(
    ts
  )?.[1] ?? '';
  assert.match(add, /isPluginNode\(node\)/);
  assert.match(add, /this\.addPlugin\.emit\(node\)/);
});

test('the plugin tree rows are clickable and offer an add button', () => {
  assert.match(html, /\(click\)="onPluginClick\(item\.node\)"/);
  assert.match(html, /\(dblclick\)="onPluginAdd\(item\.node\)"/);
  assert.match(html, /class="add-btn"/);
  assert.match(html, /\(click\)="onPluginAdd\(item\.node\); \$event\.stopPropagation\(\)"/);
});

test('sample rows still preview while plugin files open the webview', () => {
  const click = /onNodeClick\(node: LibraryNode\): void \{([\s\S]*?)\n  \}/.exec(
    ts
  )?.[1] ?? '';
  assert.match(click, /isPluginFile\(node\)/);
  assert.match(click, /this\.openPlugin\.emit\(node\)/);
  assert.match(click, /this\.previewFile\.emit\(node\)/);
});
