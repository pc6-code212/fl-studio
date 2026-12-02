"""Scan the bundled plugin folders for hostable VST binaries."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_ROOT = os.path.join(PROJECT_ROOT, 'backend', 'plugins')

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


def scan(root: str = PLUGIN_ROOT) -> list[PluginInfo]:
    found: list[PluginInfo] = []
    if not os.path.isdir(root):
        return found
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
    found.sort(key=lambda item: (item.category, item.name.lower()))
    return found
