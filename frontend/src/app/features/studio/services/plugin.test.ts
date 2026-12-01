import test from 'node:test';
import assert from 'node:assert/strict';
import type { LibraryNode } from '../models/studio.model.ts';
import {
  firstPluginFile,
  isPluginFile,
  isPluginNode,
  pluginCategory,
  pluginDisplayName,
  pluginFamily
} from './plugin.ts';

function file(name: string, path = name): LibraryNode {
  return { name, path, type: 'file' };
}

function folder(name: string, children: LibraryNode[] = []): LibraryNode {
  return { name, path: name, type: 'folder', children };
}

test('plugin binaries are recognised by extension', () => {
  assert.equal(isPluginFile(file('Lead.dll')), true);
  assert.equal(isPluginFile(file('Synth.vst3')), true);
  assert.equal(isPluginFile(file('Legacy.so')), true);
  assert.equal(isPluginFile(file('kick.wav')), false);
  assert.equal(isPluginFile(folder('Bundle', [file('Lead.dll')])), false);
});

test('a channel node without an extension is a plugin via its path', () => {
  const channelNode = file(
    'DSK Guitars Nylon',
    'plugins/instruments/DSK Guitars Nylon/DSK Guitars Nylon.dll'
  );
  assert.equal(isPluginFile(channelNode), true);
  assert.equal(isPluginNode(channelNode), true);
  assert.deepEqual(firstPluginFile(channelNode), channelNode);
});

test('FL presets and DSK sample data are not plugins', () => {
  assert.equal(isPluginFile(file('Soprano Sax.mse')), false);
  assert.equal(isPluginFile(file('Piano.instr')), false);
  const saxBundle = folder('DSK Saxophones - win64', [
    folder('DSK Saxophones.instruments', [
      file('Soprano Sax.mse', 'DSK/Soprano Sax.mse')
    ])
  ]);
  assert.equal(isPluginNode(saxBundle), false);
  assert.equal(firstPluginFile(saxBundle), undefined);
});

test('a folder is a plugin when it bundles a binary', () => {
  const bundle = folder('DSK Guitars', [
    folder('win64', [file('DSK Guitars.dll')])
  ]);
  assert.equal(isPluginNode(bundle), true);
  assert.equal(isPluginNode(folder('Samples', [file('kick.wav')])), false);
  assert.equal(isPluginNode(file('Kick.wav')), false);
});

test('display names drop the extension and win64 suffix', () => {
  assert.equal(pluginDisplayName(file('OTT_x64.dll')), 'OTT');
  assert.equal(
    pluginDisplayName(file('DSK Saxophones - win64.dll')),
    'DSK Saxophones'
  );
  assert.equal(
    pluginDisplayName(folder('DSK Guitars Acoustic')),
    'DSK Guitars Acoustic'
  );
});

test('plugin families keep their own timbre', () => {
  assert.equal(pluginFamily(file('DSK Guitars Acoustic.dll')), 'guitar');
  assert.equal(pluginFamily(file('DSK Saxophones - win64.dll')), 'sax');
  assert.equal(pluginFamily(file('Brass Section.vst3')), 'sax');
  assert.equal(pluginFamily(file('OTT.dll')), 'synth');
});

test('effects route to the mixer, instruments to the rack', () => {
  assert.equal(
    pluginCategory(file('OTT.dll', 'plugins/effects/ott/OTT.dll')),
    'effect'
  );
  assert.equal(
    pluginCategory(file('OTT_x64.dll', 'plugins/effects/ott/OTT_x64.dll')),
    'effect'
  );
  assert.equal(
    pluginCategory(file('DSK Guitars.dll', 'plugins/instruments/DSK Guitars.dll')),
    'instrument'
  );
});

test('firstPluginFile finds the nested binary of a bundle', () => {
  const dll = file('DSK Guitars.dll', 'DSK/win64/DSK Guitars.dll');
  const bundle = folder('DSK', [folder('win64', [dll])]);
  assert.deepEqual(firstPluginFile(bundle), dll);
  assert.equal(firstPluginFile(file('kick.wav')), undefined);
  assert.equal(firstPluginFile(folder('empty')), undefined);
});
