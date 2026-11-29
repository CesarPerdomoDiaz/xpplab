"""Experimental metadata contract for opt-in Python toolboxes."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from importlib import metadata
import json
import re

from . import __version__


GROUP = "xpplab.toolbox"
MANIFEST = "xpplab-toolbox.json"
API_VERSION = 1
ID = re.compile(r"[a-z][a-z0-9-]{0,63}")
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
INPUT_TYPES = {"number", "integer", "boolean", "column"}


@dataclass(frozen=True)
class InstalledToolbox:
    identifier: str
    distribution: str
    version: str
    inputs: tuple[tuple[str, str], ...]
    columns: tuple[str, ...]
    diagnostic: str | None
    _entry: metadata.EntryPoint = field(repr=False)

    def activate(self):
        """Explicitly import this toolbox's entry point into this process."""
        if self.diagnostic is not None:
            raise ValueError(self.diagnostic)
        action = self._entry.load()
        if not callable(action):
            raise TypeError(f"toolbox {self.identifier!r} did not provide a callable")
        return action


def _version(text):
    match = VERSION.fullmatch(text) if isinstance(text, str) else None
    if not match:
        raise ValueError("expected a stable major.minor.patch version")
    return tuple(int(part) for part in match.groups())


def _load_manifest(dist, entry, installed_version):
    contents = dist.read_text(MANIFEST)
    if not contents or len(contents) > 32_768:
        raise ValueError(f"missing or oversized {MANIFEST}")
    doc = json.loads(contents)
    if not isinstance(doc, dict) or type(doc.get("api")) is not int or doc["api"] != API_VERSION:
        raise ValueError("incompatible toolbox API")
    if doc.get("id") != entry.name or not ID.fullmatch(entry.name):
        raise ValueError("manifest identifier does not match its entry point")
    version = _version(installed_version)
    if not _version(doc.get("xpplab_min")) <= version < _version(doc.get("xpplab_before")):
        raise ValueError(f"toolbox is incompatible with XPP Lab {installed_version}")
    inputs, columns = doc.get("inputs"), doc.get("columns")
    if not isinstance(inputs, dict) or any(
        not name.isidentifier() or not isinstance(kind, str) or kind not in INPUT_TYPES
        for name, kind in inputs.items()
    ):
        raise ValueError("invalid toolbox input definitions")
    if not isinstance(columns, list) or not columns or any(
        not isinstance(name, str) or not name.isidentifier() for name in columns
    ) or len(set(columns)) != len(columns):
        raise ValueError("expected unique result column names")
    return tuple(inputs.items()), tuple(columns)


def discover(*, distributions=None, installed_version=__version__):
    """Inspect installed distribution metadata without importing the toolboxes."""
    toolboxes = []
    for dist in metadata.distributions() if distributions is None else distributions:
        for entry in dist.entry_points:
            if entry.group != GROUP:
                continue
            try:
                inputs, columns = _load_manifest(dist, entry, installed_version)
                diagnostic = None
            except (OSError, ValueError) as error:
                inputs, columns, diagnostic = (), (), str(error)
            toolboxes.append(InstalledToolbox(entry.name, dist.metadata.get("Name", ""),
                                              dist.version, inputs, columns, diagnostic, entry))
    counts = Counter(tool.identifier for tool in toolboxes)
    return tuple(sorted((replace(tool, diagnostic=f"duplicate toolbox identifier {tool.identifier!r}")
                         if counts[tool.identifier] > 1 else tool for tool in toolboxes),
                        key=lambda tool: (tool.identifier, tool.distribution.casefold())))
