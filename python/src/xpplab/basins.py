"""Finite-time basin sampling for hyperbolic sinks in planar polynomial ODEs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import _basin_evidence
from ._engine import EngineError
from ._equilibrium import evidence_record
from ._grid import _check_study_overrides, _set_study_options
from .builder import ModelBuilder
from .model import Model
from .sensitivity import _parse


_OPTIONS = {"meth", "dt", "nout", "total", "t0", "bound", "maxstor"}


def _split_inputs(settings):
    """Separate the controls admitted by basin studies from model coefficients."""
    parameters, options = {}, {}
    for key, value in settings.items():
        if not isinstance(key, str):
            raise ValueError("Basin inputs must use model or option names")
        name = key.lower()
        target = options if name in _OPTIONS or name == "newt_tol" else parameters
        if name in target:
            raise ValueError(f"Repeated basin input {key}")
        target[name] = value
    return parameters, options


def _polynomial(node, names):
    kind = node[0]
    if kind == "id":
        return node[1] in names
    if kind == "num":
        return np.isfinite(float(node[1]))
    if kind == "neg":
        return _polynomial(node[1], names)
    if kind != "bin":
        return False
    _, operator, left, right = node
    if operator == "/":
        return (right[0] == "num" and np.isfinite(float(right[1]))
                and float(right[1]) != 0 and _polynomial(left, names))
    if operator == "^":
        return (right[0] == "num" and float(right[1]).is_integer()
                and float(right[1]) >= 0 and _polynomial(left, names))
    return operator in {"+", "-", "*"} and _polynomial(left, names) and _polynomial(right, names)


def _planar_source(path):
    raw = Path(path).read_bytes()
    if b"\x00" in raw:
        raise ValueError("Basin models cannot contain null bytes")
    # The source parser requires UTF-8. Use a one-to-one Latin-1 view for
    # locating fields and keep the original bytes for the C engine.
    source = raw.decode("latin-1").encode("utf-8")
    with ModelBuilder(source) as draft:
        declarations = draft.items
    names, equations = set(), []
    # METHOD and NJMP are model-file aliases for METH and NOUT.
    source_options = _OPTIONS | {"method", "njmp"}
    for item in declarations:
        if item.kind in {"blank", "comment", "done", "trailer"}:
            continue
        if item.kind not in {"ode", "fixed", "par", "number", "init", "option"} or not item.fields:
            raise ValueError(f"line {item.first_line}: expected a planar autonomous polynomial ODE")
        for key, expression in item.fields:
            name = source[slice(*key)].decode().lower()
            value = source[slice(*expression)].decode().strip()
            if item.kind == "option":
                if name not in source_options:
                    raise ValueError(f"line {item.first_line}: unsupported basin model option {name}")
            elif item.kind != "init":
                names.add(name)
            if item.kind in {"fixed", "ode"}:
                equations.append(_parse(value))
            elif item.kind in {"init", "par", "number"} and not np.isfinite(float(value)):
                raise ValueError("use finite numerical parameters and initial conditions")
    if "t" in names or not all(_polynomial(eq, names) for eq in equations):
        raise ValueError("expected autonomous polynomial equations with declared names")
    return raw


@dataclass
class BasinGrid:
    """Arrays are indexed [vertical, horizontal]. Zero denotes unresolved, -1 unsampled."""

    states: list
    axes: list
    equilibria: list
    labels: np.ndarray
    status: np.ndarray
    last_time: np.ndarray
    final_state: np.ndarray
    failures: list
    options: dict
    parameters: dict
    engine_version: str
    diagnostics: np.ndarray | None = None
    dwell: np.ndarray | None = None


def equilibrium_basins(path, axes, guesses, *, radii, dwell, settings=None, refine=False,
                       stability_tol=1e-6, with_diagnostics=False, options=None):
    """Classify sampled initial states by sustained proximity to a verified sink.

    Supply both state axes in plot order, a full initial Newton guess for
    each sink, and positive radii in the same coordinate order. Each run
    starts independently and must store its physical end time. All samples
    bracketing the final dwell interval must lie in one sink's box. Positive
    labels correspond to guesses in input order. Zero is unresolved. The
    real part of every sink eigenvalue must be below -stability_tol in inverse
    model time units. Modes too near zero cannot certify an attracting target.
    With API 33 the native stability check must also resolve a sink. Its
    evidence is saved in each accepted target, in the specified axis order.

    Use settings for model parameters and unambiguous numerical inputs.
    Use options for RK4 controls or newt_tol, including names shared with
    a parameter or state on engine API 36. Declare a same-name coefficient
    on a par line in the model. The two axes specify initial states.

    With refine=True, first simulate every other point on odd-sized axes.
    Simulate the remaining points only in cells with disagreeing or unresolved
    corners. Homogeneous-corner interiors remain explicitly unsampled (-1).
    Set with_diagnostics=True to retain every trial's C integration snapshot
    and the sampled dwell bounds of each completed trajectory.
    """
    source = _planar_source(path)
    names = [name.upper() for name in axes]
    grid = [np.asarray(axis, dtype=float) for axis in axes.values()]
    if (len(set(names)) != 2 or len(names) != 2 or any(
            axis.ndim != 1 or len(axis) < 2 or not np.isfinite(axis).all()
            or np.any(np.diff(axis) <= 0) for axis in grid)):
        raise ValueError("provide two finite, strictly increasing state axes")
    if refine and any(len(axis) % 2 == 0 for axis in grid):
        raise ValueError("coarse-to-fine sampling needs odd-sized axes")
    radii = np.asarray(radii, dtype=float)
    if radii.shape != (2,) or not np.all(np.isfinite(radii) & (radii > 0)):
        raise ValueError("give a positive finite classification radius for each axis")
    if not np.isfinite(dwell) or dwell <= 0:
        raise ValueError("dwell must be positive and finite")
    if not np.isfinite(stability_tol) or stability_tol <= 0:
        raise ValueError("stability tolerance must be positive and finite")
    settings = settings or {}
    with Model._from_source_bytes(source, "basin.ode") as m:
        if set(names) != set(m.variables):
            raise ValueError("axes must name all states of a planar model")
        coefficients, controls = _split_inputs(settings)
        extra, qualified = _split_inputs(options or {})
        if extra or not coefficients.keys() <= {p.lower() for p in m.parameters}:
            raise ValueError("Use model parameters in settings and ordinary integration options in options")
        if controls.keys() & qualified.keys():
            raise ValueError("Specify each basin option once")
        _check_study_overrides(m, settings)
        m.set(**coefficients)
        _set_study_options(m, **controls, **qualified)
        if m.get_option("METH") != "rungekutta" or m.get_option("DT") <= 0 or m.get_option("TOTAL") < dwell:
            raise ValueError("use forward RK4 with a duration covering the dwell interval")
        parameters = dict(m.parameters)
        options = {k: m.get_option(k) for k in sorted(_OPTIONS)}
        newt_tol = m.get_option("newt_tol")
        if "newt_tol" in controls or "newt_tol" in qualified:
            options["newt_tol"] = newt_tol
        roots, centers = [], []
        for guess in guesses:
            if {k.upper() for k in guess} != set(names) or not np.isfinite(list(guess.values())).all():
                raise ValueError("each equilibrium guess must specify both finite state values")
            eq = m.equilibrium(guess)
            center = np.array([eq[n] for n in names])
            residual = np.max(np.abs(m.rhs(eq.values)))
            linear = m.linearize(eq.values)
            if (not np.isfinite(center).all() or not np.isfinite(linear.eigenvalues).all()
                    or not np.all(linear.eigenvalues.real < -stability_tol)
                    or not residual <= newt_tol):
                raise ValueError(f"guess {guess} did not locate a hyperbolic sink")
            check = evidence_record(eq, names)
            problem = _basin_evidence.issue(check, center, radii, stability_tol, sink=True)
            if problem:
                raise ValueError(f"Guess {guess} did not locate a verified sink. {problem}")
            if any(np.all(np.abs(c - center) <= 2 * radii) for c in centers):
                raise ValueError("sink classification boxes overlap")
            centers.append(center)
            roots.append({"state": center.tolist(), "eigenvalues": [[z.real, z.imag] for z in linear.eigenvalues],
                          "rhs_max_abs": float(residual)})
            if check is not None:
                roots[-1]["evidence"] = check
        if not roots:
            raise ValueError("give at least one equilibrium guess")
        width, height = map(len, grid)
        labels = np.full((height, width), -1, dtype=int)
        status = np.full((height, width), "unsampled", dtype=object)
        last = np.full((height, width), np.nan)
        final = np.full((height, width, 2), np.nan)
        failures = []
        snapshots = np.full((height, width), None, dtype=object) if with_diagnostics else None
        windows = np.full((height, width), None, dtype=object) if with_diagnostics else None
        engine_version = m._engine.version

        def sample(row, col):
            initial = {names[0]: grid[0][col], names[1]: grid[1][row]}
            try:
                run = m.run(**initial)
            except EngineError as exc:
                if not exc.diagnostics:
                    raise
                run = m.last_run()
            diag = run.diagnostics
            if snapshots is not None:
                snapshots[row, col] = diag
            labels[row, col] = 0
            status[row, col] = diag["status"]
            values = np.column_stack([run[n] for n in names])
            if len(run):
                last[row, col], final[row, col] = run.t[-1], values[-1]
            if diag["status"] != "completed":
                failures.append({"row": row, "column": col, "diagnostics": diag})
                return
            if (len(run) < 2 or not np.all(np.isfinite(run.t)) or np.any(np.diff(run.t) <= 0)
                    or not np.isfinite(values).all()
                    or run.t[-1] != np.float32(diag["requested_end_time"])):
                status[row, col] = "incomplete_output"
                return
            start = np.searchsorted(run.t, np.float32(diag["requested_end_time"] - dwell), side="right") - 1
            if start < 0 or start >= len(run) - 1:
                status[row, col] = "incomplete_output"
                return
            if windows is not None:
                tail = values[start:]
                windows[row, col] = dict(
                    samples=len(tail), first_time=float(run.t[start]), next_time=float(run.t[start + 1]),
                    minimum=tail.min(axis=0).tolist(), maximum=tail.max(axis=0).tolist(),
                )
            for label, center in enumerate(centers, 1):
                if np.all(np.abs(values[start:] - center) <= radii):
                    labels[row, col] = label
                    return

        stride = 2 if refine else 1
        for row in range(0, height, stride):
            for col in range(0, width, stride):
                sample(row, col)
        if refine:
            for row in range(0, height - 1, 2):
                for col in range(0, width - 1, 2):
                    corners = labels[row:row+3:2, col:col+3:2]
                    if corners.min() == corners.max() and corners.min() > 0:
                        continue
                    for y, x in np.argwhere(labels[row:row+3, col:col+3] == -1):
                        sample(row + y, col + x)
    return BasinGrid(names, grid, roots, labels, status, last, final, failures, options, parameters,
                     engine_version, snapshots, windows)


@dataclass
class BasinStudy:
    r"""A finite-time classification checked at two steps and two durations.

    Arrays have one row per vertical coordinate. A positive label requires the
    same sink at all three stages. Zero indicates an unresolved, incomplete or
    failed sample. Minus one identifies a cell without the required sampling.
    Inspect status and counts when reporting labels. The boolean arrays
    step_changed and horizon_changed flag disagreements between completed
    trials. Use the corresponding step_checked and horizon_checked masks
    to select pairs with both endpoints. The JSON record contains every
    Newton start and every stage.

    Examples:
        >>> from xpplab.basins import run_basins
        >>> result = run_basins("x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n",
        ...                     {"x": [-1, 1], "y": [-1, 1]}, starts=1,
        ...                     radii=[.1, .1], dwell=1)
        >>> result.labels.tolist()
        [[1, 1], [1, 1]]
        >>> result.counts["consistent"]
        4

    See also:
        [study](../reference/study.md),
        [many](../reference/many.md) and [run_basins][xpplab.basins.run_basins].
    """

    path: Path
    record: dict
    labels: np.ndarray
    status: np.ndarray
    step_changed: np.ndarray
    horizon_changed: np.ndarray
    step_checked: np.ndarray
    horizon_checked: np.ndarray
    counts: dict

    @property
    def source(self):
        r"""The exact stored model bytes.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> study = run_basins("x'=-x\ny'=-y\ndone\n", {"x": [0, 1], "y": [0, 1]},
            ...                    starts=1, radii=[.1, .1], dwell=1, max_stages=1)
            >>> study.source.splitlines()[0]
            b"x'=-x"

        See also:
            [read_basins][xpplab.basins.read_basins].
        """
        return self.record["source_latin1"].encode("latin-1")

    @property
    def fingerprint(self):
        r"""SHA-256 of the current experiment and every saved result.

        This identifies the record, including partial stages. It does not
        verify who produced it.

        Examples:
            >>> from xpplab.basins import run_basins, read_basins
            >>> b = run_basins("x'=-x\ny'=-y\ndone\n", {"x": [0, 1], "y": [0, 1]},
            ...                starts=1, radii=[.1, .1], dwell=1, max_stages=1)
            >>> read_basins(b.path).fingerprint == b.fingerprint
            True

        See also:
            [study](../reference/study.md) and [read_basins][xpplab.basins.read_basins].
        """
        from .studies import _digest
        return _digest(self.record)

    @property
    def equilibrium_evidence(self):
        r"""Counts of native equilibrium checks during discovery and integration.

        Search counts include every Newton attempt. The stage totals
        include each target at every completed verification stage.
        Resolved means that the native check established the stability
        counts. The basin screens can still reject the candidate.
        Unavailable includes legacy records and failed Newton searches
        that returned no equilibrium.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> study = run_basins("x'=-x\ny'=-2*y\ndone\n", {"x": [0, 1], "y": [0, 1]},
            ...                    starts=1, radii=[.1, .1], dwell=1, max_stages=1)
            >>> study.equilibrium_evidence["search"]
            {'resolved': 1, 'unresolved': 0, 'unavailable': 0}

        See also:
            [read_basins][xpplab.basins.read_basins].
        """
        def counts(rows):
            result = dict(resolved=0, unresolved=0, unavailable=0)
            for row in rows:
                check = row.get("evidence")
                key = ("unavailable" if check is None else
                       "unresolved" if check["unstable_count"] is None else "resolved")
                result[key] += 1
            return result

        return dict(search=counts(self.record["search"]),
                    stages=counts(row for stage in self.record["stages"] for row in stage["targets"]))

    @property
    def dwell_evidence(self):
        r"""Counts of completed trajectories with and without saved dwell bounds.

        Each completed trajectory in a new stage records the bracket around
        the start of the dwell interval plus each state's sampled extrema.
        An older stage can have labels but no bounds for independent checks.
        Counts include every completed trajectory across all stages.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> study = run_basins("x'=-x\ny'=-y\ndone\n", {"x": [0, 1], "y": [0, 1]},
            ...                    starts=1, radii=[.1, .1], dwell=1, max_stages=1)
            >>> study.dwell_evidence
            {'checked': 4, 'unavailable': 0}

        See also:
            [read_basins][xpplab.basins.read_basins].
        """
        counts = {"checked": 0, "unavailable": 0}
        for stage in self.record["stages"]:
            key = "checked" if "dwell_evidence" in stage else "unavailable"
            counts[key] += sum(cell["status"] == "completed" for cell in stage["cells"])
        return counts

    @property
    def stop(self):
        r"""Why the study ended. A budget or interrupted checkpoint can resume.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> study = run_basins("x'=-x\ny'=-y\ndone\n", {"x": [0, 1], "y": [0, 1]},
            ...                    starts=1, radii=[.1, .1], dwell=1, max_stages=1)
            >>> study.stop
            'budget'

        See also:
            [resume][xpplab.basins.BasinStudy.resume].
        """
        return self.record["stop"]

    @property
    def complete(self):
        r"""All three stages ran without an integration failure or incomplete output.

        Some states can still be unresolved or intentionally unsampled.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> study = run_basins("x'=x\ny'=-y\ndone\n", {"x": [0, 1], "y": [0, 1]},
            ...                    guesses=[{"x": 0, "y": 0}], radii=[.1, .1], dwell=1)
            >>> study.complete, study.stop
            (False, 'no_targets')

        See also:
            [stop][xpplab.basins.BasinStudy.stop].
        """
        return self.stop == "completed"

    def resume(self, *, workdir=None, max_stages=None):
        r"""Continue a trusted study at its next unfinished stage.

        Args:
            workdir: destination, by default the original archive's folder.
            max_stages: stop after this many additional stages, from 1 to 3.

        Returns:
            A new study preserving every previously finished stage.

        Raises:
            ValueError: the study cannot resume or the runtime has changed.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> study = run_basins("x'=-x\ny'=-y\ndone\n", {"x": [0, 1], "y": [0, 1]},
            ...                    starts=1, radii=[.1, .1], dwell=1, max_stages=1)
            >>> len(study.resume().record["stages"])
            3

        See also:
            [read_basins][xpplab.basins.read_basins].
        """
        from ._basin import restart
        return restart(self, workdir, max_stages=max_stages)

    def replay(self, *, workdir=None):
        r"""Repeat the saved search and stages from a trusted archive.

        Args:
            workdir: destination, by default the original archive's folder.

        Returns:
            A new study after exact agreement of the Newton search and all saved cells.

        Raises:
            ValueError: different outcomes, settings or archive contents.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> study = run_basins("x'=-x\ny'=-y\ndone\n", {"x": [0, 1], "y": [0, 1]},
            ...                    starts=1, radii=[.1, .1], dwell=1, max_stages=1)
            >>> study.compare(study.replay())["same_results"]
            True

        See also:
            [compare][xpplab.basins.BasinStudy.compare].
        """
        from ._basin import restart
        return restart(self, workdir, replay=True)

    def compare(self, other):
        r"""Compare two studies on the same initial states.

        Args:
            other: another study or its JSON file.

        Returns:
            A JSON-ready report. Count label differences among pairs that
            have consistent assignments to identical ordered targets. Use
            classified_pairs for the denominator and inspect changed_status
            separately for changes in coverage. The dwell_evidence entries
            show where an older archive lacks sampled extrema. Compare those
            extrema only when both stages retain them. Similarly,
            equilibrium_evidence reports coverage for the native stability
            checks. Compare those checks where both archives retain them.

        Raises:
            ValueError: initial state coordinates differ.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> study = run_basins("x'=-x\ny'=-y\ndone\n", {"x": [0, 1], "y": [0, 1]},
            ...                    starts=1, radii=[.1, .1], dwell=1, max_stages=1)
            >>> study.compare(study.path)["changed_status"]
            0

        See also:
            [replay][xpplab.basins.BasinStudy.replay].
        """
        from ._basin import compare
        return compare(self, other if isinstance(other, BasinStudy) else read_basins(other))

    def to_csv(self, path=None):
        r"""Export every requested cell, including all unresolved and unsampled ones.

        Args:
            path: a new CSV file. Existing files are protected. Omit it
                to get the same CSV as text, without writing any files.

        Returns:
            The output path or, with no path, the CSV text.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> study = run_basins("x'=-x\ny'=-y\ndone\n", {"x": [0, 1], "y": [0, 1]},
            ...                    starts=1, radii=[.1, .1], dwell=1, max_stages=1)
            >>> len(study.to_csv("cells.csv").read_text().splitlines())
            5

        See also:
            [study](../reference/study.md),
            [export](../reference/export.md) and [read_basins][xpplab.basins.read_basins].
        """
        from ._basin import export
        return export(self, Path(path) if path is not None else None)

    def plot(self, ax=None):
        r"""Draw the sampled points in physical coordinates, without interpolation.

        Args:
            ax: Matplotlib axes or a new figure if omitted.

        Returns:
            The axes containing one symbol for each cell.

        Examples:
            >>> from xpplab.basins import run_basins
            >>> study = run_basins("x'=-x\ny'=-y\ndone\n", {"x": [0, 1], "y": [0, 1]},
            ...                    starts=1, radii=[.1, .1], dwell=1)
            >>> study.plot().get_xlabel()
            'X'

        See also:
            [many](../reference/many.md) and [run_basins][xpplab.basins.run_basins].
        """
        from ._basin import check_views
        check_views(self)
        import matplotlib.pyplot as plt

        if ax is None:
            _, ax = plt.subplots()
        a, b = self.record["axes"]
        x, y = np.meshgrid(a["values"], b["values"])
        markers = ("s", "D", "v", "p", "<", ">", "h", "*")
        targets = {row["label"]: row["state"] for row in self.record["search"] if row["status"] == "sink"}
        for index in np.unique(self.labels[self.labels > 0]):
            mask = self.labels == index
            u, v = targets[index]
            ax.scatter(x[mask], y[mask], label=f"Sink {index} ({u:.4g}, {v:.4g})",
                       marker=markers[(index - 1) % len(markers)])
        styles = {"unresolved": ("o", "black"), "failed": ("x", "red"),
                  "incomplete_output": ("^", "red"), "unsampled": (".", "gray"),
                  "pending": ("+", "gray"), "no_targets": ("+", "black")}
        for state, (marker, color) in styles.items():
            mask = self.status == state
            if mask.any():
                ax.scatter(x[mask], y[mask], label=state, marker=marker, c=color)
        ax.set(xlabel=a["name"], ylabel=b["name"])
        ax.legend(loc="center left", bbox_to_anchor=(1, .5))
        return ax


def read_basins(path):
    r"""Validate a finite-time basin archive without loading an engine.

    Args:
        path: a JSON study produced by run_basins or the equilibrium_basins tool.

    Returns:
        A BasinStudy with the original measurements and classification.

    Raises:
        ValueError: invalid archive, digest or inconsistent classification evidence.

    Examples:
        >>> from xpplab.basins import run_basins, read_basins
        >>> study = run_basins("x'=-x\ny'=-y\ndone\n", {"x": [0, 1], "y": [0, 1]},
        ...                    starts=1, radii=[.1, .1], dwell=1, max_stages=1)
        >>> read_basins(study.path).counts["pending"]
        4

    See also:
        [study](../reference/study.md),
        [run_basins][xpplab.basins.run_basins].
    """
    from ._basin import read
    return read(Path(path).resolve())


def run_basins(model, axes, *, radii, dwell, guesses=None, starts=None, seed=1,
               values=None, refine=False, extended_total=None, stability_tol=1e-6,
               max_stages=None, workdir=None):
    r"""Compare finite-time attraction to sinks of a planar polynomial ODE.

    A sink must attract the same cell throughout the stored final dwell
    interval in the baseline, half-step and longer-duration integrations.
    The half step uses twice the output stride to preserve the sampling times.
    The result depends on the targets discovered and the observation windows.
    With API 33, every successful Newton attempt also retains its native
    equilibrium check. A sink must pass both stability screens.

    Args:
        model: path, example name or literal model source.
        axes: both state names mapped to increasing coordinates, horizontal first.
        radii: positive classification radii in axis order or by state name.
        dwell: positive final observation interval in model time.
        guesses: optional list of full Newton starting states.
        starts: extra uniform Newton starts. Defaults to 32 without guesses, zero with guesses.
        seed: SplitMix64 seed for the extra starts.
        values: model parameters or ordinary RK4 integration settings.
            For a shared name, use separate par or init and @ lines in the
            model. The study sets refinement controls independently.
        refine: on odd-sized grids, sample every second coordinate first and
            refine cells with disagreeing or unresolved corners.
        extended_total: duration longer than the baseline, twice as long by default.
        stability_tol: required magnitude of each negative real part in inverse model time.
        max_stages: optional batch size from 1 to 3.
        workdir: output directory for the JSON study and all-cell CSV.

    Returns:
        A BasinStudy with the complete Newton search, stage diagnostics and
        finite-time classifications.

    Raises:
        ValueError: unsupported model, invalid recipe or overlapping sink boxes.

    Examples:
        >>> from xpplab.basins import run_basins
        >>> model = "x'=x-x^3\ny'=-y\n@ total=8,dt=.03125\ndone\n"
        >>> result = run_basins(model, {"x": [-1, 0, 1], "y": [-1, 1]}, radii=[.02, .02],
        ...                     dwell=1, guesses=[{"x": -1, "y": 0}, {"x": 1, "y": 0}])
        >>> result.labels.tolist()
        [[1, 0, 2], [1, 0, 2]]

    See also:
        [study](../reference/study.md),
        [many](../reference/many.md), [eq all](../reference/eq-all.md) and
        [read_basins][xpplab.basins.read_basins].
    """
    from ._basin import begin
    from .mcp.session import Session

    session = Session(workdir=workdir)
    try:
        path, _ = session._resolve(str(model))
        return begin(path, session.workdir, axes, radii, dwell, guesses, starts, seed, values,
                     refine, extended_total, stability_tol, max_stages)
    finally:
        session.close()
