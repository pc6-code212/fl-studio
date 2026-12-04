"""Scan the native app's plugin folders for hostable VST binaries."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

NATIVE_ROOT = os.path.dirname(os.path.abspath(__file__))
PLUGIN_ROOT = os.path.join(NATIVE_ROOT, 'plugins')
SAMPLE_ROOT = os.path.join(NATIVE_ROOT, 'samples')

_PLUGIN_EXTS = ('.dll', '.vst', '.vst3')
_NAME_SUFFIX = re.compile(r'[\s_-]+(win64|win32|x64)$', re.IGNORECASE)


@dataclass(frozen=True)
class PluginInfo:
    name: str
    path: str
    category: str  # 'instrument' | 'effect'

    @property
    def role(self) -> str:
        return 'effect' if self.category == 'effect' else 'instrument'


def _display_name(name: str) -> str:
    base = name
    for ext in _PLUGIN_EXTS:
        if base.lower().endswith(ext):
            base = base[:-len(ext)]
            break
    base = _NAME_SUFFIX.sub('', base).strip()
    return base or name


def _category_for(path: str, root: str) -> str:
    rel = os.path.relpath(path, root).replace('\\', '/').lower()
    segments = rel.split('/')
    if any(segment.startswith('effect') for segment in segments):
        return 'effect'
    return 'instrument'


def _is_plugin_binary(name: str) -> bool:
    return name.lower().endswith(_PLUGIN_EXTS)


def plugin_roots() -> list[str]:
    """Bundled folder plus user/standard VST locations.

    ``FLSTUDIO_PLUGIN_DIRS`` may contain extra roots separated by ``;`` on
    Windows (``os.pathsep`` elsewhere). Standard VST3 folders are included so
    the native app behaves like a normal DAW without knowing about the legacy
    backend.
    """
    roots = [PLUGIN_ROOT]
    extra = os.environ.get('FLSTUDIO_PLUGIN_DIRS', '')
    for root in extra.split(os.pathsep):
        root = root.strip().strip('"')
        if root:
            roots.append(os.path.expandvars(root))
    program_files = os.environ.get('PROGRAMFILES', r'C:\Program Files')
    roots.append(os.path.join(program_files, 'Common Files', 'VST3'))
    roots.append(os.path.join(program_files, 'VSTPlugins'))
    roots.append(os.path.join(program_files, 'Steinberg', 'VSTPlugins'))
    seen: set[str] = set()
    unique: list[str] = []
    for root in roots:
        normalised = os.path.normcase(os.path.abspath(root))
        if normalised in seen:
            continue
        seen.add(normalised)
        unique.append(root)
    return unique


def scan(root: str | None = None) -> list[PluginInfo]:
    roots = [root] if root else plugin_roots()
    found: list[PluginInfo] = []
    seen_paths: set[str] = set()
    for base in roots:
        if not os.path.isdir(base):
            continue
        for item in _scan_root(base):
            key = os.path.normcase(os.path.abspath(item.path))
            if key in seen_paths:
                continue
            seen_paths.add(key)
            found.append(item)
    found.sort(key=lambda item: (item.category, item.name.lower()))
    return found


def _scan_root(root: str) -> list[PluginInfo]:
    found: list[PluginInfo] = []
    for dirpath, dirnames, filenames in os.walk(root):
        # A .vst3 bundle is a directory that is itself the plugin. Do not walk
        # into it; dawdreamer loads the bundle directory.
        bundles = [d for d in dirnames if d.lower().endswith('.vst3')]
        for bundle in bundles:
            path = os.path.join(dirpath, bundle)
            found.append(PluginInfo(
                name=_display_name(bundle),
                path=path,
                category=_category_for(path, root),
            ))
            dirnames.remove(bundle)
        for filename in filenames:
            if not _is_plugin_binary(filename):
                continue
            path = os.path.join(dirpath, filename)
            found.append(PluginInfo(
                name=_display_name(filename),
                path=path,
                category=_category_for(path, root),
            ))
    return found
