import type { LibraryNode } from '../models/studio.model';

// Only real hostable plugin binaries. FL presets (.instr) and DSK sample data
// (.mse) are not plugins and must never become plugin channels.
const PLUGIN_EXTENSIONS = /\.(dll|vst3?|component|so)$/i;

export type PluginFamily = 'guitar' | 'sax' | 'synth';
export type PluginCategory = 'instrument' | 'effect';

export function isPluginFile(node: LibraryNode): boolean {
  return (
    node.type === 'file' &&
    (PLUGIN_EXTENSIONS.test(node.name) || PLUGIN_EXTENSIONS.test(node.path))
  );
}

function containsPlugin(node: LibraryNode): boolean {
  if (isPluginFile(node)) {
    return true;
  }
  return (node.children ?? []).some(containsPlugin);
}

/** True for a plugin binary or a folder bundle that contains one. */
export function isPluginNode(node: LibraryNode): boolean {
  return node.type === 'file' ? isPluginFile(node) : containsPlugin(node);
}

/** Friendly channel name for a plugin: no extension, no "win64" suffix. */
export function pluginDisplayName(node: LibraryNode): string {
  const base =
    node.type === 'folder'
      ? node.name
      : node.name.replace(PLUGIN_EXTENSIONS, '');
  return (
    base.replace(/[\s_-]+(win64|win32|x64)$/i, '').trim() || node.name
  );
}

/**
 * The sound family a plugin is voiced by. Browsers cannot host a native VST, so
 * the plugin channel is rendered by its family instead of a generic synth.
 */
export function pluginFamily(node: LibraryNode): PluginFamily {
  const name = `${pluginDisplayName(node)} ${node.path}`.toLowerCase();
  if (name.includes('guitar')) {
    return 'guitar';
  }
  if (/sax|horn|brass|trumpet/.test(name)) {
    return 'sax';
  }
  return 'synth';
}

/**
 * Whether a plugin belongs on the channel rack or the mixer. Effects must never
 * become channels; they are inserts on a mixer strip.
 */
export function pluginCategory(node: LibraryNode): PluginCategory {
  const segments = node.path.toLowerCase().replace(/\\/g, '/').split('/');
  if (segments.includes('effects')) {
    return 'effect';
  }
  return 'instrument';
}

/** First plugin binary inside a file or folder bundle. */
export function firstPluginFile(node: LibraryNode): LibraryNode | undefined {
  if (node.type === 'file') {
    return isPluginFile(node) ? node : undefined;
  }
  for (const child of node.children ?? []) {
    const found = firstPluginFile(child);
    if (found) {
      return found;
    }
  }
  return undefined;
}
