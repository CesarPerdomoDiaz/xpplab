"""Follow-up section experiments on unresolved planar basin cells."""

from __future__ import annotations

import csv
from dataclasses import dataclass
import json
from pathlib import Path

from . import _basin, _returns
from .basins import BasinStudy, read_basins
from .studies import _unique_fields


def _check(study):
    expected = _returns.validate(study.record)
    if (study.counts != expected or any(type(n) is not int for n in study.counts.values())
            or study.stop != study.record["stop"]):
        raise ValueError("The return study view was edited after opening")


def _finish(path):
    study = read_returns(path)
    study.to_csv(study.path.with_suffix(".csv"))
    return study


@dataclass
class ReturnStudy:
    r"""Finite-time evidence from repeat visits to an oriented section.

    The embedded original basin record is immutable input. Its labels
    never change. The new counts distinguish repeatable returns,
    unresolved evidence, failures, eligible cells still unrun and
    cells excluded from the follow-up. A repeated return does not
    establish stability or prove existence of a periodic orbit.

    Examples:
        >>> from xpplab.basins import run_basins
        >>> from xpplab.recurrence import run_returns
        >>> b = run_basins("x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n",
        ...                {"x": [0, 1], "y": [0, 1]}, starts=1, radii=[.03, .03], dwell=1)
        >>> result = run_returns(b, "x", min_speed=.1, min_excursion=.1, max_cells=1,
        ...                      state_tolerance={"x": .01, "y": .01}, time_tolerance=.01)
        >>> result.stop, result.counts["unrun"]
        ('budget', 2)

    See also:
        [run_returns][xpplab.recurrence.run_returns].
    """

    path: Path
    record: dict
    counts: dict
    stop: str

    def _restart(self, workdir, *, replay=False, max_cells=None):
        _check(self)
        saved = read_returns(self.path)
        if saved.record != self.record:
            raise ValueError("The return study has changed since it was opened")
        if not replay and self.stop not in ("budget", "checkpoint"):
            raise ValueError("Only a paused return study can resume")
        record = saved.record
        folder = self.path.parent if workdir is None else workdir
        return _finish(_returns.execute(record["basins"], record["request"], folder,
                                        max_cells=max_cells, previous=record, replay=replay))

    def resume(self, *, workdir=None, max_cells=None):
        r"""Continue a trusted interrupted study in a new file.

        Args:
            workdir: Destination directory, defaulting to the archive's folder.
            max_cells: Optional positive limit on additional complete cell checks.

        Returns:
            A new ReturnStudy retaining the original measurements.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> from xpplab.recurrence import run_returns
            >>> b = run_basins("x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n",
            ...                {"x": [0, 1], "y": [0, 1]}, starts=1, radii=[.03, .03], dwell=1)
            >>> result = run_returns(b, "x", min_speed=.1, min_excursion=.1, max_cells=1,
            ...                      state_tolerance={"x": .01, "y": .01}, time_tolerance=.01)
            >>> result.resume().counts["unrun"]
            0

        See also:
            [read_returns][xpplab.recurrence.read_returns].
        """
        return self._restart(workdir, max_cells=max_cells)

    def replay(self, *, workdir=None):
        r"""Repeat the checked cells of a trusted study and verify the evidence.

        Args:
            workdir: Destination directory, defaulting to the archive's folder.

        Returns:
            A new ReturnStudy covering the same cells.

        Raises:
            ValueError: Repeated measurements differ. The new JSON remains available.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> from xpplab.recurrence import run_returns
            >>> b = run_basins("x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n",
            ...                {"x": [0, 1], "y": [0, 1]}, starts=1, radii=[.03, .03], dwell=1)
            >>> result = run_returns(b, "x", min_speed=.1, min_excursion=.1, max_cells=1,
            ...                      state_tolerance={"x": .01, "y": .01}, time_tolerance=.01)
            >>> result.replay().counts == result.counts
            True

        See also:
            [read_returns][xpplab.recurrence.read_returns].
        """
        return self._restart(workdir, replay=True)

    def compare(self, other):
        r"""Compare two section experiments without running the solver.

        Args:
            other: Another ReturnStudy or its JSON path.

        Returns:
            Source, protocol, software and result agreement, including coverage.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> from xpplab.recurrence import run_returns
            >>> b = run_basins("x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n",
            ...                {"x": [0, 1], "y": [0, 1]}, starts=1, radii=[.03, .03], dwell=1)
            >>> result = run_returns(b, "x", min_speed=.1, min_excursion=.1, max_cells=1,
            ...                      state_tolerance={"x": .01, "y": .01}, time_tolerance=.01)
            >>> result.compare(result.path)["same_results"]
            True

        See also:
            [read_returns][xpplab.recurrence.read_returns].
        """
        if not isinstance(other, ReturnStudy):
            other = read_returns(other)
        _check(self)
        _check(other)
        left, right = self.record, other.record
        same_parent = left["basins"]["record_sha256"] == right["basins"]["record_sha256"]
        same_request = left["request"] == right["request"]
        same_software = all(left[k] == right[k] for k in ("xpplab", "numpy", "settings"))
        return dict(same_basins=same_parent, same_request=same_request, same_software=same_software,
                    same_results=(same_parent and same_request and left["cells"] == right["cells"]
                                  and self.stop == other.stop),
                    coverage=[dict(self.counts), dict(other.counts)], stop=[self.stop, other.stop])

    def to_csv(self, path):
        r"""Export every original cell with its basin status and separate section evidence.

        Args:
            path: New CSV file. An existing file is preserved.

        Returns:
            The output path.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> from xpplab.recurrence import run_returns
            >>> b = run_basins("x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n",
            ...                {"x": [0, 1], "y": [0, 1]}, starts=1, radii=[.03, .03], dwell=1)
            >>> result = run_returns(b, "x", min_speed=.1, min_excursion=.1, max_cells=1,
            ...                      state_tolerance={"x": .01, "y": .01}, time_tolerance=.01)
            >>> result.to_csv("visits.csv").name
            'visits.csv'

        See also:
            [export](../reference/export.md) and [run_returns][xpplab.recurrence.run_returns].
        """
        _check(self)
        basins = self.record["basins"]
        statuses, _ = _returns.assignment(basins)
        cells = {c["index"]: c for c in self.record["cells"]}
        dest = Path(path).resolve()
        with dest.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            columns = [f"initial_{n}" for n in _returns._names(basins)]
            columns += ["basin_status", "return_status", "mean_return_time", "disagreement"]
            for name in _basin.STAGES:
                columns.extend([name + "_reason", name + "_sampled_crossings",
                                name + "_section_crossings"])
            writer.writerow(columns)
            for i, status in enumerate(statuses.flat):
                row = [*_returns.position(basins, i).values(), status]
                if i not in cells:
                    row.append("unrun" if status == "unresolved" else "excluded")
                    row += [None] * (len(columns) - len(row))
                else:
                    summary = cells[i]["summary"]
                    row += [summary["status"], summary["mean_return_time"], summary["disagreement"]]
                    for reason, stage in zip(summary["reasons"], cells[i]["stages"]):
                        event = stage["section"]
                        row.extend([reason, stage["sampled_count"], event["samples"] if event else None])
                writer.writerow(row)
        return dest


def read_returns(path):
    r"""Validate a section follow-up without executing the archived model.

    Args:
        path: The JSON file written by a return study.

    Returns:
        A ReturnStudy with verified inputs, diagnostics and recorded evidence.

    Examples:
        >>> from xpplab.basins import run_basins
        >>> from xpplab.recurrence import run_returns
        >>> b = run_basins("x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n",
        ...                {"x": [0, 1], "y": [0, 1]}, starts=1, radii=[.03, .03], dwell=1)
        >>> result = run_returns(b, "x", min_speed=.1, min_excursion=.1, max_cells=1,
        ...                      state_tolerance={"x": .01, "y": .01}, time_tolerance=.01)
        >>> from xpplab.recurrence import read_returns
        >>> read_returns(result.path).counts["excluded"]
        1

    See also:
        [run_returns][xpplab.recurrence.run_returns].
    """
    path = Path(path).resolve()
    try:
        record = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
        counts = _returns.validate(record)
        return ReturnStudy(path, record, counts, record["stop"])
    except (AttributeError, IndexError, KeyError, TypeError, OverflowError, RecursionError) as error:
        raise ValueError("Malformed return study") from error


def run_returns(basins, axis, *, min_speed, min_excursion, state_tolerance, time_tolerance,
                level=0., direction="rising", intervals=4, max_cells=None, workdir="."):
    r"""Check repeated finite-time returns on unresolved planar basin trajectories.

    Each eligible starting state receives independent ordinary and XPPAUT
    section runs at the basin study's three step and duration settings.
    Each run uses every integration step. All checked returns must agree
    in time interval and both state coordinates across all three runs.
    This endpoint and section check cannot establish a periodic attractor.

    Args:
        basins: A trusted BasinStudy or its JSON path.
        axis: State defining the section.
        min_speed: Minimum directed derivative of that state at each crossing.
        min_excursion: Minimum observed distance on both sides of the plane
            in each interval, in section state units.
        state_tolerance: Positive absolute tolerances keyed by both state names.
        time_tolerance: Positive absolute tolerance for return interval spread.
        level: Section coordinate.
        direction: "rising" or "falling".
        intervals: At least three successive intervals in each final half.
        max_cells: Optional positive limit on the number of cells checked.
        workdir: Destination directory for a new JSON checkpoint and CSV.

    Returns:
        A ReturnStudy with separate finite-time classifications.

    Examples:
        >>> from xpplab.basins import run_basins
        >>> from xpplab.recurrence import run_returns
        >>> b = run_basins("x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n",
        ...                {"x": [0, 1], "y": [0, 1]}, starts=1, radii=[.03, .03], dwell=1)
        >>> result = run_returns(b, "x", min_speed=.1, min_excursion=.1, max_cells=1,
        ...                      state_tolerance={"x": .01, "y": .01}, time_tolerance=.01)
        >>> result.record["cells"][0]["summary"]["status"]
        'unresolved'

    See also:
        [run_basins][xpplab.basins.run_basins] and
        [read_returns][xpplab.recurrence.read_returns].
    """
    if isinstance(basins, BasinStudy):
        _basin.check_views(basins)
        saved = read_basins(basins.path)
        if basins.record != saved.record:
            raise ValueError("The source basin study has changed since opening")
    else:
        saved = read_basins(basins)
    request = _returns.protocol(saved.record, axis, level, direction, intervals, min_speed,
                                min_excursion, state_tolerance, time_tolerance)
    return _finish(_returns.execute(saved.record, request, workdir, max_cells=max_cells))
