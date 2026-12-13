"""Reopen and plot two-axis Range studies without loading an engine or executing a replay."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from .analysis import sweep_observables

FORMAT = "xpplab.sweep-grid/1"
MEASURES = ("min", "max", "peak_to_peak", "period", "final")
MAX_GRID_RUNS = 400


def grid_measure(run, variable, measure, transient=0.):
    """Measure stored data in integration order, using physical time for a period.

    An unresolved period is NaN in Python and null in the study file. It
    does not terminate the sweep. Solver failures still raise SweepError
    through Model.sweep_grid, preserving the completed prefix.
    """
    if measure not in MEASURES or not math.isfinite(transient) or transient < 0:
        raise ValueError("Invalid grid measure or transient")
    row = sweep_observables(run, [variable], transient=transient)
    if measure == "period":
        return row["period"]
    if measure == "peak_to_peak":
        return row[f"{variable}_max"] - row[f"{variable}_min"]
    if measure == "final":
        return float(run[variable][-1])
    return row[f"{variable}_{measure}"]


def _write_grid(path, source, settings, axes, variable, measure, transient, values, diagnostics, failure):
    """The source is the lossless Latin-1 view of the C loader's original bytes."""
    from . import __version__

    record = {
        "format": FORMAT, "xpplab": __version__, "numpy": np.__version__,
        "source_latin1": source,
        "source_sha256": hashlib.sha256(source.encode("latin-1")).hexdigest(),
        "settings": settings, "axes": axes, "variable": variable,
        "measure": measure, "transient": transient, "values": values,
        "diagnostics": diagnostics, "failed_trial": failure,
    }
    Path(path).write_text(json.dumps(record, allow_nan=False, indent=2) + "\n", encoding="utf-8")


@dataclass
class GridStudy:
    """A row-major measurement grid, a status per cell and the original experiment."""

    values: np.ndarray
    status: np.ndarray
    record: dict

    @property
    def source(self):
        """Return the original .ode file as bytes. External resources remain separate."""
        return self.record["source_latin1"].encode("latin-1")

    def plot(self, ax=None):
        """Draw samples at their grid indices. Missing measurements are never interpolated."""
        import matplotlib.pyplot as plt
        from matplotlib.patches import Patch

        if ax is None:
            _, ax = plt.subplots()
        data = np.ma.masked_invalid(self.values)
        if data.count():
            image = ax.imshow(data, origin="lower", aspect="auto", interpolation="none")
            ax.figure.colorbar(image, ax=ax, label=self.record["measure"])
        patches = []
        for state, hatch in [("unresolved", "//"), ("failed", "xx"), ("unrun", "..")]:
            rows, cols = np.where(self.status == state)
            if not len(rows):
                continue
            style = dict(facecolor="white", edgecolor="black", hatch=hatch)
            patches.append(Patch(label=state, **style))
            for row, col in zip(rows, cols):
                ax.add_patch(plt.Rectangle((col - .5, row - .5), 1, 1, **style))
        if patches:
            ax.legend(handles=patches, loc="lower left", bbox_to_anchor=(0, 1.02), ncol=len(patches))
        for axis, spec in zip((ax.xaxis, ax.yaxis), self.record["axes"]):
            coordinates = spec["values"]
            ticks = np.linspace(0, len(coordinates)-1, min(6, len(coordinates)), dtype=int)
            axis.set_ticks(ticks, [f"{coordinates[i]:.6g}" for i in ticks])
            axis.set_label_text(spec["name"])
        height, width = self.values.shape
        ax.set(xlim=(-.5, width-.5), ylim=(-.5, height-.5))
        ax.set_title(f'{self.record["variable"]} · {self.record["measure"]}', pad=40 if patches else 6)
        return ax


def read_grid(path):
    """Validate a saved sweep and reconstruct the full rectangle without running code."""
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(record, dict) or record.get("format") != FORMAT:
        raise ValueError("Unsupported grid study format")
    try:
        source = record["source_latin1"].encode("latin-1")
        if hashlib.sha256(source).hexdigest() != record["source_sha256"]:
            raise ValueError("Grid study model hash mismatch")
        x, y = record["axes"]
        width, height = len(x["values"]), len(y["values"])
        if min(width, height) < 2 or width * height > MAX_GRID_RUNS:
            raise ValueError("Invalid grid dimensions")
        if x["name"].casefold() == y["name"].casefold():
            raise ValueError("Repeated grid axis")
        for axis in (x, y):
            if not isinstance(axis["values"], list) or not all(map(math.isfinite, axis["values"])):
                raise ValueError("Invalid grid coordinates")
        values = record["values"]
        n = len(values)
        failure = record["failed_trial"]
        if (record["measure"] not in MEASURES or not isinstance(record["variable"], str)
                or not record["variable"] or not record["xpplab"] or not record["numpy"]
                or not math.isfinite(record["transient"]) or record["transient"] < 0
                or not {"model", "backend", "engine", "api", "parameters", "initial_conditions",
                        "options", "parameter_set", "overrides"}.issubset(record["settings"])
                or not isinstance(record["diagnostics"], list)
                or n > width * height or len(record["diagnostics"]) != n
                or (n < width * height) != (failure is not None)):
            raise ValueError("Inconsistent grid study")
        if failure is not None:
            coords = {x["name"]: x["values"][n % width], y["name"]: y["values"][n // width]}
            if failure["index"] != n + 1 or failure["values"] != coords:
                raise ValueError("Failed trial does not follow the completed grid prefix")
        if not isinstance(values, list) or any(v is not None and not math.isfinite(v) for v in values):
            raise ValueError("Invalid grid values")
    except (AttributeError, KeyError, TypeError, OverflowError) as error:
        raise ValueError("Malformed grid study") from error
    grid = np.full((height, width), np.nan)
    grid.flat[:n] = values
    status = np.full(grid.shape, "unrun", dtype="U10")
    status.flat[:n] = "unresolved"
    status[np.isfinite(grid)] = "measured"
    if failure is not None:
        status.flat[n] = "failed"
    return GridStudy(grid, status, record)


def run_grid(model, x, y, variable, *, measure="max", transient=0., values=None,
             parameter_set=None, workdir=None):
    """Run a bounded study from Python. Each axis is (name, start, stop, count).

    The same local session as the tool server writes the CSV and JSON study
    in workdir. No MCP SDK, server process or assistant is needed.
    """
    from .mcp.session import Session

    a, start, stop, columns = x
    b, start2, stop2, rows = y
    session = Session(workdir=workdir)
    try:
        result = session.sweep_grid(str(model), a, start, stop, b, start2, stop2, variable,
                                    steps=columns, steps2=rows, measure=measure, transient=transient,
                                    values=values, parameter_set=parameter_set)
        return read_grid(result["study"])
    finally:
        session.close()
