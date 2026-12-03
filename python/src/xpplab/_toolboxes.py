"""Experimental metadata contract for opt-in Python toolboxes."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from importlib import metadata
import json
import math
import os
import re
import sys

import numpy as np

from . import Table, __version__


GROUP = "xpplab.toolbox"
MANIFEST = "extra_metadata/xpplab-toolbox.json"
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
    trajectory_only: bool = False
    project_url: str = ""

    def activate(self):
        """Explicitly import this toolbox's entry point into this process."""
        if self.diagnostic is not None:
            raise ValueError(self.diagnostic)
        action = self._entry.load()
        if not callable(action):
            raise TypeError(f"toolbox {self.identifier!r} did not provide a callable")
        return action


    def run(self, model, **values) -> Table:
        """Validate inputs, explicitly activate the toolbox, and check its table."""
        arguments = self._arguments(model, values)
        table = self.activate()(model, **arguments)
        if not isinstance(table, Table) or tuple(table.columns) != self.columns:
            raise TypeError(f"toolbox {self.identifier!r} returned unexpected result columns")
        columns = [np.asarray(table[name]) for name in self.columns]
        if any(column.ndim != 1 or column.dtype.kind not in "biuf" for column in columns):
            raise TypeError("toolbox results must be one-dimensional numerical columns")
        if len({len(column) for column in columns}) != 1:
            raise ValueError("toolbox result columns have different lengths")
        return table

    def replay_line(self, model, **values) -> str:
        """Render a replay for a model whose preceding session is already saved."""
        arguments = self._arguments(model, values)
        return (
            "from xpplab._toolboxes import replay\n"
            f"result = replay(m, identifier={self.identifier!r}, "
            f"distribution={self.distribution!r}, version={self.version!r}, "
            f"xpplab_version={__version__!r}, values={arguments!r})"
        )

    def _arguments(self, model, values):
        if self.diagnostic is not None:
            raise ValueError(self.diagnostic)
        declared = dict(self.inputs)
        if values.keys() != declared.keys():
            missing = sorted(declared.keys() - values.keys())
            extra = sorted(values.keys() - declared.keys())
            raise ValueError(f"toolbox inputs differ from the manifest ({missing=}, {extra=})")
        trajectory = model.last_run() if "column" in declared.values() else None
        for name, kind in self.inputs:
            value = values[name]
            if kind == "column":
                valid = type(value) is str and value in trajectory
            elif kind == "boolean":
                valid = type(value) is bool
            elif kind == "integer":
                valid = type(value) is int
            else:
                valid = type(value) is int or (type(value) is float and math.isfinite(value))
            if not valid:
                raise ValueError(f"toolbox input {name!r} requires {kind}")
        return {name: values[name] for name in declared}


def replay(model, *, identifier, distribution, version, xpplab_version, values) -> Table:
    """Replay an explicitly selected analysis with the recorded package versions."""
    if xpplab_version != __version__:
        raise ValueError(f"toolbox replay requires XPP Lab {xpplab_version}")
    for tool in discover():
        if tool.identifier == identifier and tool.distribution == distribution and tool.version == version:
            return tool.run(model, **values)
    raise ValueError(f"toolbox replay requires {distribution}=={version} ({identifier})")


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
    if inputs.keys() & {"model", "self"}:
        raise ValueError("toolbox inputs cannot be named 'model' or 'self'")
    if not isinstance(columns, list) or not columns or any(
        not isinstance(name, str) or not name.isidentifier() for name in columns
    ) or len(set(columns)) != len(columns):
        raise ValueError("expected unique result column names")
    trajectory_only = doc.get("trajectory_only", False)
    if type(trajectory_only) is not bool:
        raise ValueError("trajectory_only must be a boolean")
    return tuple(inputs.items()), tuple(columns), trajectory_only


def discover(*, distributions=None, installed_version=__version__):
    """Inspect installed distribution metadata without importing the toolboxes."""
    toolboxes = []
    if distributions is None:
        # python -m includes the current directory; PYTHONPATH may include
        # the same directory again. One installed wheel is still one entry.
        paths = dict.fromkeys(os.path.normcase(os.path.realpath(p)) for p in sys.path if isinstance(p, str))
        distributions = metadata.distributions(path=paths)
    for dist in distributions:
        for entry in dist.entry_points:
            if entry.group != GROUP:
                continue
            try:
                inputs, columns, trajectory_only = _load_manifest(dist, entry, installed_version)
                diagnostic = None
            except (OSError, ValueError) as error:
                inputs, columns, trajectory_only, diagnostic = (), (), False, str(error)
            links = dist.metadata.get_all("Project-URL") or []
            project_url = next((link.partition(",")[2].strip() for link in links if "," in link),
                               dist.metadata.get("Home-page", ""))
            toolboxes.append(InstalledToolbox(entry.name, dist.metadata.get("Name", ""),
                                              dist.version, inputs, columns, diagnostic, entry,
                                              trajectory_only, project_url))
    counts = Counter(tool.identifier for tool in toolboxes)
    return tuple(sorted((replace(tool, diagnostic=f"duplicate toolbox identifier {tool.identifier!r}")
                         if counts[tool.identifier] > 1 else tool for tool in toolboxes),
                        key=lambda tool: (tool.identifier, tool.distribution.casefold())))
