"""AUTO continuation and bifurcation diagrams.

The continuation is XPPAUT's own AUTO, run exactly as XPPAUT's AUTO window
runs it, without the window:

```python
m = xpplab.load("lecar.ode")
m.apply_set("hopf")
d = m.auto.equilibria("iapp")            # steady states vs. iapp
d.special()                              # labelled points: HB, LP, ...
hb = d.first("HB")
orbits = m.auto.continue_from(hb, "periodic")
m.auto.diagram.plot()                    # the whole diagram
```
"""

from __future__ import annotations

import ctypes
import math
import os
from pathlib import Path
from dataclasses import dataclass, field

import numpy as np

from . import _engine as E
from .model import Values

__all__ = ["Auto", "Diagram", "Point", "CycleSeed", "FloquetEvidence", "VariationalCheck", "HopfBracket", "HopfRefinement", "DoubleZeroEstimate", "SETTINGS", "TYPE_NAMES"]

# AUTO numerical settings (XPPAUT's AutoNum dialog), with what they mean.
SETTINGS = {
    "ntst": "mesh intervals for periodic orbits and BVPs",
    "nmax": "maximum number of steps along a branch",
    "npr": "save a labelled point every NPR steps",
    "ds": "initial step size (its sign sets the direction)",
    "dsmin": "minimum step size",
    "dsmax": "maximum step size",
    "parmin": "stop when the main parameter falls below this",
    "parmax": "stop when the main parameter rises above this",
    "normmin": "stop when the norm falls below this",
    "normmax": "stop when the norm rises above this",
    "ncol": "collocation points per mesh interval",
    "epsl": "Newton tolerance for parameters",
    "epsu": "Newton tolerance for the solution",
    "epss": "tolerance for locating special points",
    "iad": "mesh adaptation every IAD steps (0 = never)",
    "mxbf": "maximum number of branch switches (automatic branching)",
    "iid": "amount of diagnostic output",
    "itmx": "maximum iterations to locate special points",
    "itnw": "maximum Newton iterations",
    "nwtn": "steps after which the Jacobian is frozen",
    "iads": "adapt the step size every IADS steps (0 = fixed)",
    "suppbp": "1 to skip branch point detection",
}

TYPE_NAMES = {
    "BP": "branch point",
    "LP": "limit point (fold)",
    "HB": "Hopf bifurcation",
    "PD": "period doubling",
    "TR": "torus (Neimark-Sacker) bifurcation",
    "EP": "end point",
    "UZ": "user-defined point",
    "MX": "failed to converge",
    "": "regular point",
}

# What you can do from each kind of point, with the key XPPAUT's menu uses.
_ACTIONS = {
    "start": {"steady": "s", "periodic": "p", "bvp": "b",
              "homoclinic": "h", "heteroclinic": "e"},
    "HB": {"periodic": "p", "extend": "e", "new": "n", "two-parameter": "t"},
    "PD": {"doubling": "d", "two-parameter": "t", "fixed-period": "f",
           "extend": "e"},
    "TR": {"two-parameter": "t", "fixed-period": "f", "extend": "e"},
    "BP": {"switch": "s", "extend": "e", "new": "n", "two-parameter": "t"},
    "LP": {"two-parameter": ""},
    "periodic": {"extend": "e", "fixed-period": "f"},
    "steady": {"extend": ""},
}


def _continuation_actions(point):
    if point.type == "MX":
        return {}
    if point.two_parameter:
        return {"resume": "resume"} if point.curve_restart else {}
    return _ACTIONS.get(point.type, _ACTIONS["periodic" if point.periodic else "steady"])


def _curve_choice(point, action, parameter, second):
    if not point.curve_restart:
        raise ValueError(
            "choose a labelled regular point or endpoint on a supported two-parameter curve")
    equivalent = "fixed-period" if point.curve_restart == "fixed-period" else "two-parameter"
    if action not in (None, "resume", "extend", equivalent):
        raise ValueError(f"use resume for the {point.curve_restart} at label {point.label}")
    for requested, recorded in ((parameter, point.parameter), (second, point.parameter2)):
        if requested is not None and requested.casefold() != recorded.casefold():
            raise ValueError(f"resume requires the recorded axes {point.parameter}, "
                             f"{point.parameter2} in their original order")
    return "resume"


@dataclass(frozen=True)
class CycleSeed:
    r"""Measured properties of one initial guess for periodic continuation.

    A nearly closed trajectory can make several turns or drift slowly.
    Check the orbit and its period after AUTO correction and refinement.

    Attributes:
        samples (int): stored samples, including both endpoints.
        period (float): final stored time, measured from zero.
        time_error (float): largest deviation from uniform time divided by the period.
        closure (float): largest endpoint gap divided by the same state's range.
        variable (str): moving state with that largest relative gap.
        moving (int): states with excursion resolved in the stored table.
        imported (bool): whether the data came from an imported AUTO orbit.

    Examples:
        >>> import math
        >>> m = xs.Model.from_text("par w=1\nx'=-w*y\ny'=w*x\ninit x=1\ndone\n")
        >>> orbit = m.run(dt=math.tau/256, total=math.tau)
        >>> seed = m.auto.cycle_seed()
        >>> seed.samples, seed.moving, seed.closure < 1e-6
        (257, 2, True)
        >>> m.close()

    See also:
        [auto cycle](../reference/auto-cycle.md) and
        [`cycle_seed`][xpplab.auto.Auto.cycle_seed].
    """

    samples: int
    period: float
    time_error: float
    closure: float
    variable: str
    moving: int
    imported: bool


@dataclass(frozen=True)
class VariationalCheck:
    r"""Two independent integrations along a higher-dimensional AUTO cycle.

    XPPAUT's DOP853 advances the state and a fundamental matrix. At each
    mesh knot the state is reset to the stored orbit to limit accumulated
    drift. The second integration changes both tolerance and starting knot.
    The two spectra and AUTO's spectrum are matched one to one in the
    complex plane. This is a check, never a replacement for a multiplier.

    Attributes:
        difference (float): larger of the two maximum matched distances
            to AUTO. Each distance is divided by max(1, reference modulus).
        repeat (float): normalized distance between the two integrations.
        closure (float): largest scaled state mismatch at a mesh knot.
        determinant (float): relative discrepancy between AUTO's product
            of moduli and the exponential of the integrated Jacobian trace.
        clearance (float): minimum normalized transverse gap to the unit circle.
        band (float): normalized warning band for that gap.
        radius (float): largest nonphase modulus in the second integration.
        outside (int): count of nonphase moduli above one in that integration.
        phase (float): larger phase error across both integrations.
        evaluations (int): total right-hand side evaluations for the checks.

    Examples:
        >>> import math
        >>> m = xs.Model.from_text("par r=.1\ng=1-x*x-y*y\nx'=g*x-y\ny'=x+g*y\nz'=-r*z\ninit x=1\ndone\n")
        >>> seed = m.run(dt=math.tau / 256, total=math.tau)
        >>> d = m.auto.start("periodic", "r", ntst=32, nmax=4, ds=.01, dsmax=.01)
        >>> v = d[-1].floquet.variation
        >>> v.outside, v.clearance > v.band
        (0, True)
        >>> abs(v.radius - math.exp(-math.tau*d[-1].value)) < 1e-6
        True
        >>> m.close()

    See also:
        [auto view](../reference/auto-view.md) and
        [`FloquetEvidence`][xpplab.FloquetEvidence].
    """

    difference: float
    repeat: float
    closure: float
    determinant: float
    clearance: float
    band: float
    radius: float
    outside: int
    phase: float
    evaluations: int


@dataclass(frozen=True)
class FloquetEvidence:
    r"""Resolution checks on AUTO's measured cycle multipliers.

    A nonzero flag withholds a stability verdict. The band compares the
    transverse distance from the unit circle with the phase error and a
    roundoff floor. A clear result still needs a mesh convergence check.

    Attributes:
        flags (int): diagnostic bit mask, zero if no issue was detected.
        issues (tuple): reasons for withholding the sign.
        phase_error (float | None): distance of the phase estimate from +1.
        band (float | None): warning band around the unit circle.
        nearest (int | None): zero-based index of the closest transverse mode.
        gap (float | None): distance of that mode from the unit circle.
        radius (float | None): largest transverse modulus.
        outside (int | None): raw number of transverse moduli greater than one.
        variation (VariationalCheck | None): independent integrations
            for smooth cycles in three to eight states, when available.
            Planar flows have a separate trace calculation. A stable
            label with excessive phase error also gets the two checks.
        phase_eligible (bool): the numerical evidence supports trying a
            fresh uniform-time integration for phase analysis. A planar
            label with only a phase warning can qualify through the two
            independent checks while its diagram status stays unknown.

    Examples:
        >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
        >>> hb = m.auto.equilibria("iapp").first("HB")
        >>> d = m.auto.continue_from(hb, "periodic", nmax=50, npr=10)
        >>> f = d.label(8).floquet
        >>> f.phase_eligible, f.nearest, f.gap > f.band
        (True, 1, True)
        >>> f.issues
        ('phase_error',)
        >>> f.variation.phase < 1e-4 and f.phase_error > 1e-4
        True
        >>> m.close()

    See also:
        [auto view](../reference/auto-view.md), [`Point`][xpplab.Point] and
        [`stability_description`][xpplab.Point.stability_description].
    """

    flags: int
    issues: tuple[str, ...]
    phase_error: float | None
    band: float | None
    nearest: int | None
    gap: float | None
    radius: float | None
    outside: int | None
    variation: VariationalCheck | None = None
    phase_eligible: bool = False

    @classmethod
    def _read(cls, data, check=(), phase_eligible=False):
        flags = int(data[0])
        names = ("unsupported_cycle", "missing_spectrum", "phase_error",
                 "near_unit_circle", "sign_disagreement", "critical_point", "no_excursion",
                 "unchecked_variation", "disputed_variation")
        issues = tuple(name for j, name in enumerate(names) if flags & (1 << j))
        fields = [v if math.isfinite(v) else None for v in data[1:]]
        for k in (2, 5):
            if fields[k] is not None:
                fields[k] = int(fields[k])
        variation = None
        if check:
            variation = VariationalCheck(*check[:7], int(check[7]), check[8], int(check[9]))
        return cls(flags, issues, *fields, variation, phase_eligible)


@dataclass(frozen=True)
class HopfBracket:
    """One sign change of oscillatory growth on a steady traversal.

    The zero-based indices ``first`` and ``last`` refer to the full diagram.
    ``values``, ``rates`` and ``phases`` give endpoint pairs in traversal
    order. AUTO stores exp(lambda), so phases can be folded. If ``pairs``
    exceeds one, the endpoint data describe the first changing pair.
    ``label`` and ``native_value`` identify an HB inside the interval,
    when present. ``companion_gap`` is the smallest absolute growth rate
    of another mode at the sampled rows, or None in two dimensions.

    Examples:
        >>> m = xs.load(xs.example("classics/wilson_cowan")).set(drive=-.08)
        >>> d = m.auto.equilibria("drive", epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12)
        >>> b, = d.hopf_brackets()
        >>> b.parameter, b.values[0] < 0 < b.values[1], b.pairs
        ('drive', True, 1)
        >>> m.close()

    See also:
        [auto crossing](../reference/auto-crossing.md) and
        [refine_hopf][xpplab.auto.Auto.refine_hopf].
    """

    parameter: str
    first: int
    last: int
    values: tuple[float, float]
    rates: tuple[float, float]
    phases: tuple[float, float]
    pairs: int
    label: int | None
    native_value: float | None
    companion_gap: float | None

    @classmethod
    def _read(cls, parameter, row):
        return cls(parameter, int(row[0]), int(row[1]),
                   tuple(row[2:4]), tuple(row[4:6]), tuple(row[6:8]),
                   int(row[8]), int(row[9]) or None,
                   row[10] if math.isfinite(row[10]) else None,
                   row[11] if math.isfinite(row[11]) else None)


@dataclass(frozen=True)
class HopfRefinement:
    """A local linear crossing estimate, separate from AUTO's labels.

    ``value`` is the parameter at the corrected equilibrium ``state``.
    ``frequency`` is angular frequency. ``rate`` is the real part of that
    pair, compared with ``band`` from the repeated spectral checks. The
    derivative of the rate with respect to the parameter is ``slope`` at
    ``spacing`` and ``coarse_slope`` at twice that spacing. ``scale`` converts
    the warning band into parameter units. It is an empirical resolution
    scale. ``residual`` is the scaled equilibrium residual and ``rcond`` the
    estimated reciprocal condition number of the equilibrium Jacobian.
    ``companion_gap`` and ``unstable_others`` summarize the remaining modes
    at the estimated crossing. ``evaluations`` counts equilibrium solves.
    ``local_slope`` uses the mixed equation derivatives along the branch.
    ``scales`` counts resolved centered spacings, ending at ``spacing``.

    Examples:
        >>> m = xs.load(xs.example("classics/wilson_cowan")).set(drive=-.08)
        >>> d = m.auto.equilibria("drive", epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12)
        >>> h = m.auto.refine_hopf(d.hopf_brackets()[0])
        >>> round(h.frequency, 5), round(h.slope, 5), h.unstable_others
        (0.82916, 0.88636, 0)
        >>> m.close()

    See also:
        [auto crossing](../reference/auto-crossing.md) and
        [HopfBracket][xpplab.HopfBracket].
    """

    bracket: HopfBracket
    value: float
    frequency: float
    rate: float
    band: float
    slope: float
    coarse_slope: float
    spacing: float
    scale: float
    residual: float
    rcond: float
    companion_gap: float | None
    unstable_others: int
    evaluations: int
    local_slope: float
    scales: int
    state: dict[str, float]


@dataclass
class Point:
    """One computed point of a bifurcation diagram: a steady state or a
    periodic orbit, at one value of the continuation parameter (two values
    on a two-parameter curve).

    Attributes:
        index (int): the point's place in the whole diagram, from 0.
        branch (int): AUTO's branch number; negative for periodic orbits.
        point (int): AUTO's point number on its branch.
        type_code (int): AUTO's type code (``ITP``).
        type (str): ``"HB"``, ``"LP"``, ``"BP"``, ``"PD"``, ``"TR"``,
            ``"EP"``, ``"UZ"``, ``"MX"``, or ``""`` for a regular point.
        label (int): AUTO's label, 0 for a point without one. Labels count
            on across runs and identify a point to continue from.
        termination (str or None): the native reason this branch stopped
            at this row, if recorded. A starting EP has no reason unless
            the branch also stopped there.
        stable (bool): AUTO's signed point flag. At a start or branch switch
            AUTO can set this flag before calculating a spectrum. Use
            `stability_description` to distinguish these points.
        periodic (bool): a periodic orbit rather than a steady state.
        two_parameter (bool): a point of a two-parameter curve.
        hopf_curve (bool): specifically the two-parameter Hopf curve.
        curve_restart (str or None): the supported two-parameter problem
            for this label, or None. Engine API 35 can resume a Hopf curve,
            a fold of equilibria or cycles, or a fixed-period curve.
        parameter (str): the continuation parameter.
        value (float): its value.
        parameter2 (str | None): the second parameter, on a two-parameter
            curve.
        value2 (float | None): its value.
        norm (float): AUTO's L2 norm of the solution.
        period (float): the period of an orbit.
        parameters (Values): the parameters in AUTO's slots, by name.
        fixed_parameters (Values or None): model parameters outside those
            slots, recorded per run in API 35. None if unknown. Restore
            these with the model's set method before continuing a point
            from an earlier run with different fixed parameters.
        u0 (Values): the state: the steady state, or the orbit's point at
            the start of its period.
        umax (Values): each variable's largest value over the orbit.
        umin (Values): each variable's smallest value over the orbit.
        umean (Values): each variable's mean over the orbit.
        floquet (FloquetEvidence | None): API 36 cycle diagnostics. None
            on a steady state or when the engine lacks the checks.
        hopf_bracket (HopfBracket | None): API 37 candidate if a
            measured oscillatory crossing interval ends at this point.
        multipliers (numpy.ndarray): what XPPAUT's AUTO stores, on the unit
            circle's terms: $e^{\\lambda}$ for steady states and the
            Floquet multipliers for orbits. A point is stable when all of
            them are inside the unit circle (for orbits, apart from the
            trivial multiplier 1). Components are NaN when AUTO did not
            calculate a spectrum for this point, including a periodic restart.

    Examples:
        >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
        >>> d = m.auto.equilibria("iapp")
        >>> hb = d.first("HB")
        >>> hb
        <HB #2: unstable steady state, iapp=0.262464, norm=0.289108>
        >>> hb.label, round(hb.value, 6), round(hb.u0["V"], 6)
        (2, 0.262464, -0.198944)

    See also:
        [auto steady](../reference/auto-steady.md) in the command window,
        whose page explains the columns.
    """

    index: int
    branch: int
    point: int
    type_code: int
    type: str
    label: int
    stable: bool
    periodic: bool
    two_parameter: bool
    parameter: str
    value: float
    parameter2: str | None
    value2: float | None
    norm: float
    period: float
    parameters: dict[str, float] = field(repr=False)
    u0: dict[str, float] = field(repr=False)
    umax: dict[str, float] = field(repr=False)
    umin: dict[str, float] = field(repr=False)
    umean: dict[str, float] = field(repr=False)
    #: What XPPAUT's AUTO stores, on the unit circle's terms: exp(lambda) for
    #: steady states and the Floquet multipliers for periodic orbits. A
    #: point is stable when all of them lie inside the unit circle (for
    #: orbits, apart from the trivial multiplier 1).
    multipliers: np.ndarray = field(repr=False)
    termination: str | None = None
    _native_stability: str | None = field(default=None, repr=False)
    hopf_curve: bool = False
    curve_restart: str | None = None
    fixed_parameters: dict[str, float] | None = field(default=None, repr=False)
    floquet: FloquetEvidence | None = field(default=None, repr=False)
    hopf_bracket: HopfBracket | None = field(default=None, repr=False)

    @property
    def eigenvalues(self) -> np.ndarray | None:
        """The eigenvalues of the Jacobian at a steady state, recovered
        from ``multipliers``, which are $e^{\\lambda}$.

        The real parts are exact; the imaginary parts are known only modulo
        $2\\pi$, as XPPAUT stores them. ``None`` for a periodic orbit,
        whose ``multipliers`` are its Floquet multipliers.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> np.round(d.first("HB").eigenvalues, 4)
            array([0.0001+0.435j, 0.0001-0.435j])

        See also:
            [`Model.equilibrium`][xpplab.Model.equilibrium].
        """
        if self.periodic:
            return None
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.log(self.multipliers.astype(complex))

    @property
    def description(self) -> str:
        """The point's type in words, such as ``"Hopf bifurcation"``.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> [p.description for p in d.labelled()]
            ['end point', 'Hopf bifurcation', 'Hopf bifurcation', 'end point']

        See also:
            [`type`][xpplab.Point] (an attribute).
        """
        return TYPE_NAMES.get(self.type, self.type)

    @property
    def stability_description(self) -> str:
        r"""AUTO's sign, or 'unknown' when unavailable or unresolved.

        On periodic orbits, API 36 also checks transverse separation and
        phase accuracy. Inspect ``p.floquet.issues`` for the reason and
        ``p.stable`` for the original signed point flag.

        Examples:
            >>> m = xs.Model.from_text("par a=-1\nx'=x*(a-x)\ninit x=0\ndone\n")
            >>> d = m.auto.equilibria("a", ds=.03, nmax=30)
            >>> d[0].stability_description
            'unknown'
            >>> m.close()

        See also:
            [Steady-state continuation](../reference/auto-steady.md) and
            [`Point.eigenvalues`][xpplab.Point.eigenvalues].
        """
        if self.floquet is not None and self.floquet.flags:
            return "unknown"
        if self._native_stability is not None:
            return self._native_stability
        if (self.type == "MX" or self.two_parameter or not len(self.multipliers)
                or not np.isfinite(self.multipliers).all()):
            return "unknown"
        return "stable" if self.stable else "unstable"

    def _follows(self, previous: "Point") -> bool:
        """Check original row order and axes, even after slicing or filtering."""
        return (previous.index + 1 == self.index
                and previous.branch == self.branch
                and previous.periodic == self.periodic
                and previous.two_parameter == self.two_parameter
                and previous.parameter == self.parameter
                and (not self.two_parameter or (previous.parameter2 == self.parameter2
                                                and previous.hopf_curve == self.hopf_curve))
                and not previous.termination
                and abs(previous.point) + 1 == abs(self.point))

    def __repr__(self) -> str:
        what = self.type or "point"
        kind = "periodic" if self.periodic else "steady state"
        stab = self.stability_description
        lab = f" #{self.label}" if self.label else ""
        extra = f", period={self.period:.6g}" if self.periodic else ""
        two = (f", {self.parameter2}={self.value2:.6g}"
               if self.two_parameter and self.parameter2 else "")
        return (f"<{what}{lab}: {stab} {kind}, {self.parameter}={self.value:.6g}"
                f"{two}, norm={self.norm:.6g}{extra}>")

    def _repr_html_(self) -> str:
        from . import _html as H
        rows = [["type", f"{self.type or 'point'} ({self.description})"],
                ["label", self.label],
                ["stability", self.stability_description],
                ["kind", "periodic orbit" if self.periodic else "steady state"],
                [self.parameter, H.fmt(self.value)]]
        if self.two_parameter and self.parameter2:
            rows.append([self.parameter2, H.fmt(self.value2)])
        rows.append(["norm", H.fmt(self.norm)])
        if self.termination:
            rows.append(["stop", self.termination])
        if self.periodic:
            rows.append(["period", H.fmt(self.period)])
            if self.floquet is not None:
                f = self.floquet
                if f.gap is not None:
                    rows.extend([["phase error", H.fmt(f.phase_error)], ["unit-circle gap", H.fmt(f.gap)],
                                 ["warning band", H.fmt(f.band)]])
                if f.variation is not None:
                    v = f.variation
                    rows.extend([["matched spectrum error", H.fmt(v.difference)],
                                 ["normalized gap", H.fmt(v.clearance)],
                                 ["variational band", H.fmt(v.band)]])
                if f.issues:
                    rows.append(["Floquet checks", ", ".join(f.issues).replace("_", " ")])
                    if f.phase_eligible:
                        rows.append(["phase preparation", "independent checks support a new integration"])
        return H.block("Diagram point", H.table(None, rows))


class Diagram:
    """Points of a bifurcation diagram, in the order AUTO computed them.

    [`Auto.equilibria`][xpplab.auto.Auto.equilibria],
    [`Auto.continue_from`][xpplab.auto.Auto.continue_from] and the others
    return the points of their run; [`Auto.diagram`][xpplab.auto.Auto.diagram]
    is the whole diagram. A diagram is a sequence of
    [`Point`][xpplab.Point]: ``d[0]``, ``len(d)``, ``for p in d``, and
    slices, which are diagrams.

    Attributes:
        points (list[Point]): the points.
        variables (list[str]): the model's variables.
        termination (str or None): the native stop reason for a single run
            with engine API 31 or later. Combined diagrams, slices and older
            engines have no run-specific reason.

    Examples:
        >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
        >>> d = m.auto.equilibria("iapp")
        >>> d
        <Diagram: 49 points; special: HB#2, HB#3>
        >>> d[0]
        <EP #1: unknown steady state, iapp=0.05, norm=0.444483>

    See also:
        [auto steady](../reference/auto-steady.md) in the command window.
    """

    def __init__(self, points: list[Point], variables: list[str]):
        self.points = points
        self.variables = variables
        self.termination: str | None = None

    def __len__(self) -> int:
        return len(self.points)

    def __iter__(self):
        return iter(self.points)

    def __getitem__(self, i):
        if isinstance(i, slice):
            return Diagram(self.points[i], self.variables)
        return self.points[i]

    @property
    def endpoints(self) -> list[Point]:
        """Rows with a recorded native stop, in diagram order (engine API 32).

        Inspect each point's ``termination``, ``branch``, ``label`` and ``value``.
        An MX marks a failed corrector. A guarded abort may leave no new
        endpoint, so also inspect the run's ``termination``. An older engine
        or a file without endpoint metadata returns no recorded stops.

        Examples:
            >>> with xs.load(xs.example("lecar.ode")) as m:
            ...     d = m.apply_set("hopf").auto.equilibria("iapp", nmax=5)
            ...     print([p.termination for p in d.endpoints])
            ['step_limit']

        See also:
            [AUTO steady states](../reference/auto-steady.md) and `special`.
        """
        return [p for p in self.points if p.termination is not None]

    def special(self, type: str | None = None) -> list[Point]:
        """The special points: the bifurcations AUTO found (HB, LP, BP, PD,
        TR, ...), without the end points and the regular labelled ones.

        Args:
            type: only the points of this type, such as ``"HB"``.

        Returns:
            The points, in the diagram's order.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> d.special()
            [<HB #2: unstable steady state, iapp=0.262464, norm=0.289108>, <HB #3: unstable steady state, iapp=0.456949, norm=0.6087>]
            >>> d.special("LP")
            []

        See also:
            [`labelled`][xpplab.Diagram.labelled],
            [`first`][xpplab.Diagram.first].
        """
        out = [p for p in self.points if p.label and p.type not in ("", "EP")]
        if type:
            out = [p for p in out if p.type == type.upper()]
        return out

    def labelled(self) -> list[Point]:
        """Every labelled point, the end points and the regular ones saved
        every NPR steps included.

        Returns:
            The points, in the diagram's order.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> [(p.type, p.label) for p in d.labelled()]
            [('EP', 1), ('HB', 2), ('HB', 3), ('EP', 4)]

        See also:
            [`special`][xpplab.Diagram.special].
        """
        return [p for p in self.points if p.label]

    def first(self, type: str) -> Point:
        """The first special point of a type.

        Args:
            type: the type, such as ``"HB"``.

        Returns:
            The point.

        Raises:
            LookupError: the diagram has no point of that type.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> d.first("HB")
            <HB #2: unstable steady state, iapp=0.262464, norm=0.289108>

        See also:
            [`special`][xpplab.Diagram.special],
            [`label`][xpplab.Diagram.label].
        """
        pts = self.special(type)
        if not pts:
            raise LookupError(f"no {type} point in this diagram")
        return pts[0]

    def label(self, label: int) -> Point:
        """The point with a label.

        Args:
            label: the label.

        Returns:
            The point.

        Raises:
            LookupError: no point has that label.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> d.label(3)
            <HB #3: unstable steady state, iapp=0.456949, norm=0.6087>

        See also:
            [`first`][xpplab.Diagram.first].
        """
        if isinstance(label, bool) or not isinstance(label, (int, np.integer)) or label <= 0:
            raise LookupError(f"no point with label {label}")
        for p in self.points:
            if p.label == label:
                return p
        raise LookupError(f"no point with label {label}")

    def branches(self) -> dict[int, "Diagram"]:
        """The diagram split by AUTO's branch number.

        A switched branch can include two separate traversals. Use
        [`traversals()`][xpplab.Diagram.traversals] for continuous runs.

        Returns:
            A dictionary from the branch number (negative for periodic
            orbits) to a [`Diagram`][xpplab.Diagram] of its points.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> orbits = m.auto.continue_from(d.first("HB"), "periodic", nmax=50)
            >>> {b: len(part) for b, part in m.auto.diagram.branches().items()}
            {1: 49, -2: 50}

        See also:
            [`Point`][xpplab.Point] (its ``branch``).
        """
        out: dict[int, list[Point]] = {}
        for p in self.points:
            out.setdefault(p.branch, []).append(p)
        return {b: Diagram(ps, self.variables) for b, ps in out.items()}

    def hopf_brackets(self) -> list[HopfBracket]:
        """Find measured growth sign changes in oscillatory pairs.

        API 37 screens steady traversals of up to 32 variables. It can
        find a pair even when both endpoints are unstable. A gap in a
        slice breaks a bracket. An empty list cannot rule out a crossing
        between samples, a frequency collision, a map or an older engine.

        Returns:
            Candidate intervals in traversal order. The original points
            and the special labels are unchanged.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp", epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12)
            >>> [b.label for b in d.hopf_brackets()]
            [2, 3]
            >>> m.close()

        See also:
            [auto crossing](../reference/auto-crossing.md) and
            [refine_hopf][xpplab.auto.Auto.refine_hopf].
        """
        found = []
        start = 0
        for i, point in enumerate(self.points):
            if i and not point._follows(self.points[i - 1]):
                start = i
            bracket = point.hopf_bracket
            if (bracket is not None and bracket.last == point.index
                    and self.points[start].index <= bracket.first):
                found.append(bracket)
        return found

    def traversals(self) -> list["Diagram"]:
        r"""Split a diagram at restarts, stops and gaps in the saved sequence.

        One AUTO branch number can cover both arms leaving a branch point.
        The diagrams here keep the order of the rows. A change in the sign
        of the point counter alone does not break the traversal.

        Returns:
            One [`Diagram`][xpplab.Diagram] per contiguous traversal.
            Only a recorded stop on its last point gives it a termination.

        Examples:
            >>> m = xs.Model.from_text("par a=-1\nx'=x*(a-x)\ninit x=0\ndone\n")
            >>> d = m.auto.equilibria("a", ds=.03, dsmax=.08, parmin=-1.05, parmax=1., nmax=100)
            >>> len(d.branches()), len(d.traversals())
            (2, 3)
            >>> m.close()

        See also:
            [`branches()`][xpplab.Diagram.branches] and
            [`endpoints`][xpplab.Diagram.endpoints].
        """
        runs = []
        for p in self.points:
            if not runs or not p._follows(runs[-1].points[-1]):
                runs.append(Diagram([], self.variables))
            runs[-1].points.append(p)
            runs[-1].termination = p.termination
        return runs

    def planes(self) -> dict[tuple[str, str | None], "Diagram"]:
        """Group rows whose coordinates can share a pair of plot axes.

        Returns:
            A dictionary in order of appearance. Keys are the horizontal
            parameter and the second parameter, or None for a diagram
            of a state, norm or period against the first parameter.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> list(d.planes())
            [('iapp', None)]
            >>> m.close()

        See also:
            [`plot()`][xpplab.Diagram.plot] and
            [`traversals()`][xpplab.Diagram.traversals].
        """
        groups = {}
        for p in self.points:
            key = p.parameter, p.parameter2 if p.two_parameter else None
            if key not in groups:
                groups[key] = Diagram([], self.variables)
            groups[key].points.append(p)
        return groups

    def to_pandas(self):
        """The points as a pandas DataFrame, one row per point. Needs
        pandas.

        The columns are ``branch``, ``point``, ``type``, ``label``,
        ``stable``, ``periodic``, the parameters, ``norm``, ``period``, and
        the largest and smallest value of every variable (``V_max``,
        ``V_min``, ...).

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> df = d.to_pandas()
            >>> df[df.type == "HB"][["label", "iapp", "V_max"]].round(4)
                label    iapp   V_max
            18      2  0.2625 -0.1989
            45      3  0.4569  0.0641

        See also:
            [`to_csv`][xpplab.Diagram.to_csv].
        """
        import pandas as pd
        rows = []
        for p in self.points:
            r = {"branch": p.branch, "point": p.point, "type": p.type,
                 "label": p.label, "stable": p.stable, "periodic": p.periodic,
                 "auto_stability": p.stability_description,
                 "auto_termination": p.termination,
                 p.parameter: p.value, "norm": p.norm, "period": p.period}
            if p.two_parameter and p.parameter2:
                r[p.parameter2] = p.value2
            for v in self.variables:
                r[f"{v}_max"] = p.umax[v]
                r[f"{v}_min"] = p.umin[v]
            rows.append(r)
        return pd.DataFrame(rows)

    def to_csv(self, path, *, evidence: bool = False) -> None:
        """Write the points as a CSV file, every number exact.

        The desktop app's ``export FILE.csv auto`` writes the same file.
        Use ``export FILE.csv auto-evidence`` for the extended columns.

        Args:
            path: the file to write.
            evidence: append one-based original row, one-based traversal in
                this diagram, measured stability (including ``unknown``) and
                the recorded stop reason, blank where none was recorded.
                The legacy ``stable`` column retains XPPAUT's raw flag.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> d.to_csv("diagram.csv")
            >>> print(open("diagram.csv").readline().strip())
            branch,point,type,label,stable,periodic,two_parameter,parameter,value,parameter2,value2,norm,period,V_max,W_max,V_min,W_min

        See also:
            [export](../reference/export.md) in the command window;
            [`to_mat`][xpplab.Diagram.to_mat].
        """
        from .analysis import write_csv
        cols = ["branch", "point", "type", "label", "stable", "periodic",
                "two_parameter", "parameter", "value", "parameter2", "value2",
                "norm", "period"]
        cols += [f"{v}_max" for v in self.variables]
        cols += [f"{v}_min" for v in self.variables]
        if evidence:
            cols += ["auto_row", "auto_traversal", "auto_stability", "auto_termination"]
        rows = []
        traversal = 0
        for i, p in enumerate(self.points):
            two = p.two_parameter and p.parameter2
            rows.append([p.branch, p.point, p.type, p.label, p.stable, p.periodic,
                         p.two_parameter, p.parameter, p.value,
                         p.parameter2 if two else "", p.value2 if two else None,
                         p.norm, p.period]
                        + [p.umax[v] for v in self.variables]
                        + [p.umin[v] for v in self.variables])
            if evidence:
                if i == 0 or not p._follows(self.points[i - 1]):
                    traversal += 1
                rows[-1].extend([p.index + 1, traversal, p.stability_description, p.termination or ""])
        write_csv(path, cols, rows)

    def to_mat(self, path) -> None:
        """Write the points as a MATLAB .mat file.

        The numeric columns of [`to_csv`][xpplab.Diagram.to_csv] become
        column vectors: ``branch``, ``point``, ``label``, ``stable``,
        ``periodic``, ``two_parameter``, ``value``, ``value2`` (NaN for a
        one-parameter point), ``norm``, ``period``, then ``V_max`` and
        ``V_min`` of every variable. The text columns (``type``,
        ``parameter``, ``parameter2``) are left out. The desktop app's
        ``export FILE.mat auto`` writes the same file.

        Args:
            path: the file to write.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> d.to_mat("diagram.mat")

        See also:
            [export](../reference/export.md) in the command window;
            [`to_csv`][xpplab.Diagram.to_csv].
        """
        from .analysis import write_mat
        pts = self.points
        two = [p.two_parameter and p.parameter2 for p in pts]
        cols = {
            "branch": [p.branch for p in pts], "point": [p.point for p in pts],
            "label": [p.label for p in pts], "stable": [p.stable for p in pts],
            "periodic": [p.periodic for p in pts],
            "two_parameter": [p.two_parameter for p in pts],
            "value": [p.value for p in pts],
            "value2": [p.value2 if t else np.nan for p, t in zip(pts, two)],
            "norm": [p.norm for p in pts], "period": [p.period for p in pts]}
        for v in self.variables:
            cols[f"{v}_max"] = [p.umax[v] for p in pts]
        for v in self.variables:
            cols[f"{v}_min"] = [p.umin[v] for p in pts]
        write_mat(path, list(cols), [np.array(c, dtype=float) for c in cols.values()])

    def plot(self, y: str | None = None, *, ax=None, labels: bool = True, **kw):
        """Plot the diagram, as XPPAUT's AUTO window draws it. Needs
        matplotlib.

        Stable branches are solid and unstable ones dashed; periodic orbits
        show their largest and smallest value; the special points are
        labelled. Two-parameter curves are drawn in the plane of the two
        parameters. Mixed diagrams get one panel per pair of axes. To
        supply your own axes for a mixed diagram, select a plane with
        [`planes()`][xpplab.Diagram.planes] first.

        Args:
            y: what to plot against the parameter: a variable (by default
                the first), ``"norm"`` or ``"period"``.
            ax: the matplotlib axes to draw in; by default new ones.
            labels: label the special points.
            **kw: passed on to matplotlib.

        Returns:
            The first matplotlib axes. For multiple panels use
            ``ax.figure.axes`` to access them all.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> orbits = m.auto.continue_from(d.first("HB"), "periodic", nmax=50)
            >>> ax = m.auto.diagram.plot()
            >>> ax.get_xlabel(), ax.get_ylabel()
            ('iapp', 'V (max/min)')

        See also:
            [auto steady](../reference/auto-steady.md) in the command
            window, whose page shows such a diagram.
        """
        from .plotting import plot_diagram
        return plot_diagram(self, y=y, ax=ax, labels=labels, **kw)

    def __repr__(self) -> str:
        sp = ", ".join(f"{p.type}#{p.label}" for p in self.special()[:12])
        more = " ..." if len(self.special()) > 12 else ""
        return f"<Diagram: {len(self)} points; special: {sp or 'none'}{more}>"

    def _repr_html_(self) -> str:
        from . import _html as H
        special = self.special()
        rows = [[p.type, p.label, p.stability_description,
                 p.parameter, H.fmt(p.value), H.fmt(p.norm)]
                for p in special[:H.MAX_ROWS]]
        return H.block(
            f"Diagram: {len(self)} points, {len(special)} special",
            H.table(["type", "label", "stability", "parameter", "value", "norm"],
                    rows, len(special)))


@dataclass(frozen=True)
class HopfCriticality:
    """Local planar Hopf projection, with vectors in the model's variable order."""

    omega: float
    l1: float
    resolution: float
    coefficients: tuple[float, float, float]
    fine_step: float
    equilibrium_residual: float
    real_part: float
    q: np.ndarray
    p: np.ndarray
    classification: str


@dataclass(frozen=True)
class DoubleZeroEstimate:
    """A local planar double-zero calculation, separate from the AUTO diagram.

    The predicted tuple contains the two states followed by the two active
    parameters in AUTO order. Distances use the larger of one and the absolute
    anchor value in each coordinate. The reciprocal condition estimate refers
    to the scaled equilibrium, trace and determinant equations. Resolutions
    are numerical sensitivity indicators, without confidence levels.
    """

    classification: str
    state: dict[str, float]
    parameters: dict[str, float]
    predicted: tuple[float, float, float, float]
    source_omega: float
    source_rows: int
    prediction_spread: float
    correction: float
    step_spread: float
    equilibrium_residual: float
    trace: float
    determinant: float
    jacobian_norm: float
    reciprocal_condition: float
    null_vector: tuple[float, float]
    a: float
    b: float
    a_resolution: float
    b_resolution: float
    regularity_resolution: float


class Auto:
    """AUTO's continuation of a model: ``m.auto``.

    The continuation is XPPAUT's own AUTO, run as XPPAUT's AUTO window runs
    it. The diagram is kept from run to run, as in XPPAUT: each run adds its
    points, its labels count on from the last, and any labelled point can
    be continued from.

    Examples:
        >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
        >>> d = m.auto.equilibria("iapp")
        >>> orbits = m.auto.continue_from(d.first("HB"), "periodic", nmax=50)
        >>> m.auto.diagram
        <Diagram: 99 points; special: HB#2, HB#3, LP#5, LP#6>

    See also:
        [auto steady](../reference/auto-steady.md),
        [auto from](../reference/auto-from.md) and the other ``auto``
        commands; the guide [Bifurcations with AUTO](auto.md).
    """

    def __init__(self, model):
        self._model = model
        self._eng = model._engine

    # -- settings -------------------------------------------------------------

    def get(self, name: str) -> float:
        """The value of one of AUTO's settings.

        Args:
            name: the setting, in any case: ``"ds"``, ``"nmax"``, ... (see
                [`set`][xpplab.auto.Auto.set]).

        Returns:
            The value.

        Raises:
            EngineError: there is no such setting.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> m.auto.get("ds"), m.auto.get("parmax"), m.auto.get("nmax")
            (0.02, 0.5, 2000.0)

        See also:
            [auto set](../reference/auto-set.md) in the command window;
            [`settings`][xpplab.auto.Auto.settings].
        """
        v = ctypes.c_double()
        self._eng.call("xppe_auto_get", name.upper().encode(), ctypes.byref(v))
        return v.value

    def set(self, **settings) -> "Auto":
        """Set AUTO's numerical settings, as XPPAUT's AUTO *Numerics*
        dialog does. They stay for the later runs.

        Each continuation method also takes them as keyword arguments, for
        its run and the later ones.

        Args:
            **settings: settings and values, in any case: ``ntst``,
                ``nmax``, ``npr``, ``ds`` (whose sign sets the direction),
                ``dsmin``, ``dsmax``, ``parmin``, ``parmax``, ``normmin``,
                ``normmax``, ``ncol``, ``epsl``, ``epsu``, ``epss``,
                ``iad``, ``mxbf``, ``iid``, ``itmx``, ``itnw``, ``nwtn``,
                ``iads``, ``suppbp``.

        Returns:
            ``m.auto``, so that calls chain.

        Raises:
            KeyError: no setting has one of the names.
            ValueError: a value is nonfinite, has the wrong type or lies
                outside AUTO's supported range. A rejected group leaves
                all earlier settings in place.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.set(nmax=200, ds=0.01).equilibria("iapp")
            >>> m.auto.get("nmax")
            200.0

        See also:
            [auto set](../reference/auto-set.md) in the command window,
            whose page says what each setting does;
            [`get`][xpplab.auto.Auto.get].
        """
        pending = self._validated_settings(settings)
        for k, v in pending.items():
            self._eng.call("xppe_auto_set", k.upper().encode(), v)
        return self

    @staticmethod
    def _validated_settings(settings: dict) -> dict:
        # Validate the full group before calling even an older API (28–31),
        # where invalid counts were cast directly to int and NCOL > 7 could
        # stop AUTO. Keep the same rules as engine/api/xppe_auto_rules.h.
        counts = {"ntst", "nmax", "npr", "ncol", "iad", "mxbf", "iid",
                  "itmx", "itnw", "nwtn", "iads", "suppbp"}
        positive = {"ntst", "nmax", "itmx", "itnw", "epsl", "epsu", "epss"}
        pending = {}
        for name, value in settings.items():
            k = name.lower()
            if k not in SETTINGS:
                raise KeyError(f"unknown AUTO setting {name!r}; choose from "
                               f"{', '.join(SETTINGS)}")
            try:
                v = float(value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"AUTO {k} needs a finite number") from exc
            if not math.isfinite(v):
                raise ValueError(f"AUTO {k} must be finite")
            if k in counts and (not v.is_integer() or not -(2**31) <= v < 2**31):
                raise ValueError(f"AUTO {k} must be a signed 32-bit integer")
            if k == "ncol" and not 2 <= v <= 7:
                raise ValueError("AUTO ncol must be between 2 and 7")
            if k in positive and v <= 0:
                raise ValueError(f"AUTO {k} must be positive")
            if k == "mxbf" and v == -(2**31):
                raise ValueError("AUTO mxbf must have a representable magnitude")
            if k == "npr" and v < 0:
                raise ValueError("AUTO npr must be zero or positive")
            if k == "dsmax" and v == 0:
                raise ValueError("AUTO dsmax must be nonzero")
            pending[k] = v
        return pending

    @property
    def settings(self) -> dict[str, float]:
        """Every one of AUTO's settings, as a snapshot.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> s = m.auto.settings
            >>> s["ntst"], s["npr"], s["parmin"], s["parmax"]
            (15.0, 500.0, -0.2, 0.5)

        See also:
            [auto set](../reference/auto-set.md) in the command window;
            [`set`][xpplab.auto.Auto.set].
        """
        return {k: self.get(k) for k in SETTINGS}

    def parameters(self, main: str, second: str | None = None) -> "Auto":
        """Choose the continuation parameter, and the second one for
        two-parameter curves.

        The continuation methods normally choose these from their arguments.
        Each saved point stores values for at most eight model parameters.
        Before starting a diagram, select any parameters outside the
        initial slots together. While rows exist you can switch between
        these slots. To add a different parameter, save the diagram, call
        ``m.auto.reset()`` and choose the new parameters.

        Args:
            main: the continuation parameter.
            second: the second parameter of a two-parameter curve.

        Returns:
            ``m.auto``, so that calls chain.

        Raises:
            EngineError: the model has no such parameter.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> m.auto.parameters("iapp", "gca")
            <xpplab.auto.Auto object at ...>

        See also:
            [`continue_from`][xpplab.auto.Auto.continue_from], whose
            ``second=`` does the same.
        """
        if self._eng.api_version < 33:
            # Older libraries can change the first slot even on a failed
            # second lookup. Prevent that mutation for existing clients.
            requested = {name.casefold() for name in (main, second) if name}
            known = {name.casefold() for name in self._model.parameters}
            if not main or not requested <= known:
                raise E.EngineError("unknown continuation parameter", E.ERR_NAME)
            if self._eng.call("xppe_auto_count", check=False):
                n = self._eng.call("xppe_auto_parameter_count", check=False)
                slots = {self._eng.call("xppe_auto_parameter_name", i).decode().casefold()
                         for i in range(n)}
                if not requested <= slots:
                    raise E.EngineError("Save and reset the diagram before assigning a "
                                        "different AUTO parameter slot.", E.ERR_STATE)
        self._eng.call("xppe_auto_parameters", main.encode(),
                       second.encode() if second else None)
        return self

    # -- running --------------------------------------------------------------

    def reset(self) -> "Auto":
        """Forget the whole bifurcation diagram; the next run's labels
        start at 1 again.

        Returns:
            ``m.auto``, so that calls chain.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> m.auto.reset().diagram
            <Diagram: 0 points; special: none>

        See also:
            [auto reset](../reference/auto-reset.md) in the command window.
        """
        self._eng.call("xppe_auto_reset")
        return self

    # -- files ----------------------------------------------------------------

    def save(self, path) -> None:
        """Save the diagram as an .auto file, as XPPAUT's *AUTO > File >
        Save diagram* does.

        The file holds AUTO's settings, every point and AUTO's restart data,
        so that [`load`][xpplab.auto.Auto.load] brings back a diagram that
        can be continued from its labelled points. Its last line names the
        model's variables and AUTO's parameters. XPPAUT opens these files
        too. API 35 adds source and restart fingerprints, axis order,
        problem type, collocation order, tolerances and branch-point
        suppression to new diagrams. Keep the model and tables too.

        Args:
            path: the file to write.

        Raises:
            EngineError: there is no diagram, or the file cannot be written.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> m.auto.save("lecar.auto")
            >>> open("lecar.auto").read().splitlines()[-1]
            '# XPP Lab model: variables V W; parameters iapp phi v1 v2 v3 v4 gca vk'

        See also:
            [auto save](../reference/auto-save.md) in the command window;
            [`load`][xpplab.auto.Auto.load].
        """
        self._eng.call("xppe_auto_save", os.fsencode(Path(path).resolve()))

    def load(self, path) -> Diagram:
        """Replace the diagram with one saved by
        [`save`][xpplab.auto.Auto.save] or by XPPAUT's *AUTO > File > Save
        diagram*.

        Its settings and restart data come with it, so
        [`continue_from`][xpplab.auto.Auto.continue_from] works on its
        labels. API 35 checks new files against the model source, including
        parsed includes, and checks restart data before replacing the
        diagram. It also checks the variable and parameter names in older
        XPP Lab files. Inspect the model log for legacy files. A legacy
        diagram missing parameter slots or restart data can only be
        viewed. The checks do not cover external tables or establish
        provenance. Use trusted files with the original parameter set.
        When the model has more than eight parameters, each run can use
        different values outside AUTO's eight slots. Check the selected
        point's fixed_parameters before continuing. The engine identifies
        the first mismatch.

        Args:
            path: the .auto file.

        Returns:
            The loaded diagram.

        Raises:
            EngineError: the file cannot be read, or it was saved from
                another model.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> m.auto.save("lecar.auto")
            >>> m.auto.reset().load("lecar.auto")
            <Diagram: 49 points; special: HB#2, HB#3>

        See also:
            [auto load](../reference/auto-load.md) in the command window;
            [`save`][xpplab.auto.Auto.save].
        """
        self._eng.call("xppe_auto_load", os.fsencode(Path(path).resolve()))
        return self.diagram

    def _current(self, point: Point | int, operation: str) -> Point:
        """Resolve a positive label or check the original row before a grab."""
        label = point.label if isinstance(point, Point) else point
        if isinstance(label, bool) or not isinstance(label, (int, np.integer)) or label <= 0:
            raise ValueError(f"{operation} requires a labelled point")
        if not isinstance(point, Point):
            return self.diagram.label(int(label))
        return self._current_row(point)

    def _current_row(self, point: Point) -> Point:
        # Compare with the recorded row. Resetting and recomputing can
        # recycle a label, even on a different equilibrium or parameter.
        index = point.index
        if isinstance(index, (int, np.integer)) and 0 <= index < 2**31:
            rows = self._points(int(index), int(index) + 1)
            if rows:
                current = rows[0]
                fields = ("label", "index", "type", "type_code", "branch", "point",
                          "periodic", "two_parameter", "hopf_curve", "curve_restart",
                          "u0", "parameters", "fixed_parameters",
                          "parameter", "parameter2", "value", "value2", "period", "norm")
                if all(getattr(point, k) == getattr(current, k) for k in fields):
                    return current
        raise ValueError("the supplied point differs from the current diagram")

    def refine_hopf(self, crossing: HopfBracket | Point) -> HopfRefinement:
        """Check an isolated oscillatory crossing with fresh equilibria.

        The engine follows one pair on a smooth autonomous flow. The
        compiled equation tangent, repeated differences and centered
        parameter slopes must agree. Raw AUTO labels remain available.
        This checks a local linear crossing. To classify a nonlinear
        Hopf bifurcation, also check the nonlinear coefficients.

        Args:
            crossing: A current bracket or the point at its final row.
                No AUTO label is needed.

        Returns:
            The equilibrium, frequency, rate slope and diagnostic scales.
            Raises EngineError when independent checks leave it unresolved.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp", epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12)
            >>> [round(m.auto.refine_hopf(b).value, 6) for b in d.hopf_brackets()]
            [0.262453, 0.456839]
            >>> m.close()

        See also:
            [auto crossing](../reference/auto-crossing.md) and
            [hopf_criticality][xpplab.auto.Auto.hopf_criticality].
        """
        if self._eng.api_version < 37:
            raise E.EngineError("crossing refinement requires engine API 37")
        if isinstance(crossing, Point):
            point = self._current_row(crossing)
            bracket = point.hopf_bracket
            if bracket is None or bracket != crossing.hopf_bracket:
                raise ValueError("select the ending row of a current oscillatory crossing interval")
        elif isinstance(crossing, HopfBracket):
            index = crossing.last
            if not isinstance(index, int) or not 0 <= index < 2**31:
                raise ValueError("invalid crossing row")
            current = self._points(index, index + 1)
            if not current or current[0].hopf_bracket != crossing:
                raise ValueError("the supplied bracket differs from the current diagram")
            bracket = crossing
        else:
            raise TypeError("supply a HopfBracket or its ending Point")
        names = self._model.variables
        raw = (ctypes.c_double * (E.HC_POINT + len(names)))()
        size = self._eng.call("xppe_auto_point_data", bracket.last, E.AUTO_HB_CHECK, raw, len(raw))
        if (size != len(raw) or not all(math.isfinite(v) for i, v in enumerate(raw)
                                       if i != 10 or len(names) > 2)):
            raise E.EngineError("incomplete crossing estimate")
        return HopfRefinement(bracket, *raw[:10], raw[10] if len(names) > 2 else None,
                              int(raw[11]), int(raw[12]), raw[13], int(raw[14]),
                              dict(zip(names, raw[E.HC_POINT:])))

    def double_zero(self, point: Point | int) -> DoubleZeroEstimate:
        """Refine a possible double-zero limit of a planar AUTO Hopf curve.

        The preceding rows must show decreasing frequency. XPPAUT solves
        the equilibrium, trace and determinant equations at three difference
        scales. The resulting estimate has no AUTO label. A BT candidate
        still needs independent verification of the model and unfolding.

        Args:
            point: labelled point or label on a two-parameter Hopf curve.

        Returns:
            A local estimate with state, parameter values, two quadratic
            coefficients, a regularity diagnostic and residuals. The
            classification is "BT candidate" or "unresolved". An insufficient
            approach or failed correction raises an engine error.

        Examples:
            >>> m = xs.load(xs.example("classics/wilson_cowan"))
            >>> _ = m.set(drive=-.08)
            >>> d = m.auto.equilibria("drive", epsl=1e-9, epsu=1e-9, epss=1e-9)
            >>> c = m.auto.continue_from(d.first("HB"), "two-parameter", second="bias",
            ...                          ds=-.02, dsmax=.08, nmax=160, parmin=-1.05, parmax=1)
            >>> result = m.auto.double_zero(c[-1])
            >>> result.classification, round(result.parameters["drive"], 5)
            ('BT candidate', -0.82725)

        See also:
            [auto doublezero](../reference/auto-doublezero.md) for the derivation
            and limits of this local estimate.
        """
        if self._eng.api_version < 32:
            raise E.EngineError("double-zero refinement requires engine API 32")
        current = self._current(point, "the double-zero estimate")
        raw = (ctypes.c_double * 26)()
        count = self._eng.call("xppe_auto_point_data", current.index, E.AUTO_DOUBLE_ZERO, raw, len(raw))
        if count != len(raw) or not current.parameter2 or not np.isfinite(raw).all():
            raise E.EngineError("incomplete double-zero estimate")
        return DoubleZeroEstimate(
            classification="BT candidate" if raw[24] else "unresolved",
            state=dict(zip(current.u0, raw[:2])),
            parameters={current.parameter: raw[2], current.parameter2: raw[3]},
            predicted=tuple(raw[4:8]), source_omega=raw[8], source_rows=int(raw[9]),
            prediction_spread=raw[10], correction=raw[11], step_spread=raw[12],
            equilibrium_residual=raw[13], trace=raw[14], determinant=raw[15],
            jacobian_norm=raw[16], reciprocal_condition=raw[17], null_vector=tuple(raw[18:20]),
            a=raw[20], b=raw[21], a_resolution=raw[22], b_resolution=raw[23],
            regularity_resolution=raw[25],
        )

    def hopf_criticality(self, point: Point | int) -> HopfCriticality:
        """Inspect a labelled HB or a labelled point on a planar Hopf curve.

        The projection uses all of the point's saved parameters. The right
        vector has unit Euclidean norm and the left vector has Hermitian
        pairing one with the right. Frequency is in radians per model time.
        The numerical resolution includes step sensitivity and an estimate
        of third-difference roundoff. An unresolved sign on its own cannot
        establish a generalized Hopf bifurcation.

        Args:
            point: a Hopf point or its label in the current AUTO diagram.

        Returns:
            The coefficient, frequency, coarse-to-fine coefficient estimates,
            sign classification, residuals and left/right eigenvectors.

        Examples:
            >>> m = xs.Model.from_text('''par a=-.1
            ... g=a-x*x-y*y
            ... x'=g*x-2*y
            ... y'=2*x+g*y
            ... done''')
            >>> d = m.auto.equilibria("a", ds=.02, dsmax=.025, nmax=18,
            ...                       parmin=-.2, parmax=.2)
            >>> hb = d.first("HB")
            >>> m.auto.hopf_criticality(hb).classification
            'supercritical'

        See also:
            [auto criticality](../reference/auto-criticality.md) for the model
            and the independent periodic-branch calculation.
        """
        current = self._current(point, "the Hopf projection")
        raw = np.empty(17, dtype=np.float64)
        ptr = raw.ctypes.data_as(ctypes.POINTER(ctypes.c_double))
        count = self._eng.call("xppe_auto_point_data", current.index, E.AUTO_HOPF, ptr, len(raw))
        if count != len(raw):
            raise E.EngineError("incomplete Hopf projection")
        return HopfCriticality(
            omega=raw[0], l1=raw[1], resolution=raw[2],
            coefficients=(raw[3], raw[4], raw[1]), fine_step=raw[5],
            equilibrium_residual=raw[6], real_part=raw[7],
            q=raw[8:10] + 1j * raw[10:12], p=raw[12:14] + 1j * raw[14:16],
            classification={-1: "supercritical", 0: "unresolved", 1: "subcritical"}[int(raw[16])],
        )

    def orbit(self, point: Point | int):
        """The periodic orbit at a labelled point, one period long, from
        AUTO's own solution, as XPPAUT's *AUTO > File > Import orbit* does.

        It becomes the model's last run, so the analysis methods see it.

        Args:
            point: a labelled [`Point`][xpplab.Point] of a periodic orbit,
                or its label.

        Returns:
            The orbit, as a [`Trajectory`][xpplab.Trajectory].

        Raises:
            EngineError: no complete orbit has that label or the orbit
                exceeds ``MAXSTOR``. Set the reported capacity with
                ``m.set(maxstor=...)`` and try again.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> orbits = m.auto.continue_from(d.first("HB"), "periodic", nmax=50)
            >>> m.auto.orbit(orbits.first("LP"))
            <Trajectory: 61 points, t=0..25.7585, columns T, V, W, CUR, ICA, IK, RATE>

        See also:
            [auto orbit](../reference/auto-orbit.md) in the command window;
            [`along`][xpplab.auto.Auto.along].
        """
        label = self._current(point, "orbit retrieval").label
        self._eng.call("xppe_auto_orbit", label)
        return self._model._collect()

    def prepare_cycle(self, point: Point | int, *, intervals: int = 400):
        """Prepare one uniformly sampled period of a stable labelled orbit.

        The engine uses AUTO's period and initial point for a new run.
        The branch parameters, DT and NOUT remain active for phase analysis.
        Initial conditions, TOTAL, T0 and TRANS are restored.

        Args:
            point: a stable, labelled periodic point or its integer label.
            intervals: number of output intervals in the closed period.

        Returns:
            A [`Trajectory`][xpplab.Trajectory] including both endpoints.

        Raises:
            EngineError: the point is unsuitable, the run failed or the cycle did not close.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> branch = m.auto.continue_from(d.first("HB"), "periodic", nmax=50, npr=10)
            >>> len(m.auto.prepare_cycle(branch.label(8)))
            401

        See also:
            [auto prepare](../reference/auto-prepare.md) in the command window;
            [`Model.adjoint`][xpplab.Model.adjoint].
        """
        from operator import index
        label = self._current(point, "cycle preparation").label
        steps = index(intervals)
        if not 8 <= steps <= 20000:
            raise ValueError("use 8 to 20000 output intervals")
        self._eng.call("xppe_auto_prepare_cycle", label, steps)
        return self._model._collect()

    def along(self, column: str, points=None):
        """An output column along the diagram: at each steady state its
        value there, and over each periodic orbit its smallest and largest
        value.

        The column can be an auxiliary quantity, which AUTO does not
        follow. AUTO keeps a whole orbit only at labelled points (every NPR
        steps, and the special points), so orbits elsewhere give NaN: lower
        NPR before the continuation to sample more of them. Each orbit is
        imported as by [`orbit`][xpplab.auto.Auto.orbit], so it becomes the
        last run. The parameters are restored afterwards.

        Args:
            column: an output column: a variable or an auxiliary quantity.
            points: a [`Diagram`][xpplab.Diagram] or a list of points; by
                default the whole diagram. Two-parameter points give NaN.

        Returns:
            A [`Table`][xpplab.Table], one row per point: the continuation
            parameter, ``min``, ``max``, ``stable``, ``periodic``,
            ``branch`` and ``label``.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> orbits = m.auto.continue_from(d.first("HB"), "periodic", nmax=50)
            >>> t = m.auto.along("IK", orbits.special())
            >>> t
            <Table IK along the diagram: 2 rows, columns iapp, min, max, stable, periodic, branch, label>

        See also:
            [`orbit`][xpplab.auto.Auto.orbit],
            [`Model.evaluate`][xpplab.Model.evaluate].
        """
        from .analysis import Table
        m = self._model
        pts = list(self.diagram if points is None else points)
        model_pars = {p.upper(): p for p in m._parameter_names}
        saved = {p: float(m.get(p)) for p in m._parameter_names}
        lo, hi = np.full(len(pts), np.nan), np.full(len(pts), np.nan)
        try:
            for i, p in enumerate(pts):
                if p.two_parameter or (p.periodic and not p.label):
                    continue
                m.set(**{model_pars[k.upper()]: v for k, v in p.parameters.items()
                         if k and k.upper() in model_pars})
                if p.periodic:
                    sol = self.orbit(p)
                    lo[i], hi[i] = float(np.min(sol[column])), float(np.max(sol[column]))
                else:
                    lo[i] = hi[i] = m.evaluate(p.u0)[column]
        finally:
            m.set(**saved)
        name = pts[0].parameter if pts else "parameter"
        data = {name: np.array([p.value for p in pts]), "min": lo, "max": hi,
                "stable": np.array([p.stable for p in pts]),
                "periodic": np.array([p.periodic for p in pts]),
                "branch": np.array([p.branch for p in pts]),
                "label": np.array([p.label for p in pts])}
        return Table(data, title=f"{column} along the diagram")

    def _run(self, key: str, settings: dict, form: str | None = None) -> Diagram:
        if settings:
            self.set(**settings)
        before = self._eng.call("xppe_auto_count", check=False)
        if form is None:
            self._eng.call("xppe_auto_run", key.encode())
        else:
            self._eng.call("xppe_auto_run_form", key.encode(), form.encode())
        diagram = self._points(before)
        if self._eng.api_version >= 31:
            diagram.termination = self._eng.call("xppe_auto_termination").decode("ascii")
        return diagram

    def equilibria(self, parameter: str, *, from_equilibrium: bool = True,
                   **settings) -> Diagram:
        """Follow a branch of steady states as a parameter changes, as
        XPPAUT's *AUTO > Run > Steady state* does.

        AUTO starts from the initial conditions, which should be an
        equilibrium: by default Newton's method first moves them onto the
        nearest one. It goes from the parameter's current value, in the
        direction of the sign of ``ds``, until ``parmin``, ``parmax`` or
        ``nmax`` steps, and labels the folds (LP), Hopf points (HB) and
        branch points (BP) it meets.

        Args:
            parameter: the continuation parameter.
            from_equilibrium: move the initial conditions onto an
                equilibrium first, with [`Model.equilibrium`][xpplab.Model.equilibrium].
            **settings: AUTO settings, as for
                [`set`][xpplab.auto.Auto.set]: ``ds=-0.01``, ``nmax=300``.

        Returns:
            The points of this run, as a [`Diagram`][xpplab.Diagram]; the
            whole diagram is in [`diagram`][xpplab.auto.Auto.diagram].

        Raises:
            EngineError: AUTO computed no points; the message says why.
            KeyError: an unknown setting.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> d.special()
            [<HB #2: unstable steady state, iapp=0.262464, norm=0.289108>, <HB #3: unstable steady state, iapp=0.456949, norm=0.6087>]

        See also:
            [auto steady](../reference/auto-steady.md) in the command
            window; [`continue_from`][xpplab.auto.Auto.continue_from].
        """
        settings = self._validated_settings(settings)
        self.parameters(parameter)
        if from_equilibrium:
            try:
                self._model.equilibrium(set_initial=True)
            except E.EngineError:
                pass  # let AUTO try from the initial condition as given
        self._eng.call("xppe_auto_ungrab")
        return self._run("s", settings)

    def cycle_seed(self) -> CycleSeed:
        r"""Check the current trajectory before starting periodic continuation.

        This read-only check needs engine API 37. The trajectory must cover
        a nearly closed excursion on an increasing uniform grid from time
        zero. The relative endpoint gap may be at most 0.1 in each moving
        state. This is a starting guess. A multiple period can pass.

        Returns:
            A [`CycleSeed`][xpplab.CycleSeed] with the observed period and gaps.

        Raises:
            EngineError: missing, interrupted, stationary, nonuniform or
                insufficiently closed data, or a library predating the check.

        Examples:
            >>> import math
            >>> m = xs.Model.from_text("par a=1\ng=a-x*x-y*y\nx'=g*x-y\ny'=x+g*y\ninit x=1\ndone\n")
            >>> orbit = m.run(dt=math.tau/512, total=math.tau)
            >>> candidate = m.auto.cycle_seed()
            >>> abs(candidate.period - math.tau) < 1e-6 and candidate.time_error < 1e-6
            True
            >>> m.close()

        See also:
            [auto cycle](../reference/auto-cycle.md),
            [`start`][xpplab.auto.Auto.start] and
            [`limit_cycle`][xpplab.Model.limit_cycle].
        """
        raw = (ctypes.c_double * 7)()
        self._eng.call("xppe_auto_seed", raw, len(raw))
        return CycleSeed(int(raw[0]), raw[1], raw[2], raw[3],
                         self._model.variables[int(raw[4]) - 1], int(raw[5]), bool(raw[6]))

    def start(self, kind: str, parameter: str, *, second: str | None = None,
              left=None, right=None, unstable: int | None = None,
              stable: int | None = None, **settings) -> Diagram:
        """Start a new branch from the model's current state or last run,
        as XPPAUT's *AUTO > Run* menu does.

        A ``"steady"`` start continues the steady state at the initial
        conditions, as [`equilibria`][xpplab.auto.Auto.equilibria] does
        without moving them. A ``"periodic"`` start continues the last run,
        which must be one period of an orbit. From API 37 the trajectory
        is checked by [`cycle_seed`][xpplab.auto.Auto.cycle_seed] before
        changing the current selection. A ``"bvp"`` start continues
        the boundary-value problem of the model's ``b`` lines from the last
        run. A ``"homoclinic"`` or ``"heteroclinic"`` start continues the
        last run, a long periodic orbit (see [`orbit`][xpplab.auto.Auto.orbit]),
        in ``parameter`` and ``second``.

        Args:
            kind: ``"steady"``, ``"periodic"``, ``"bvp"``,
                ``"homoclinic"`` or ``"heteroclinic"``.
            parameter: the continuation parameter.
            second: the second parameter; needed for a homoclinic or
                heteroclinic orbit.
            left: the saddle the orbit leaves (and for a homoclinic one,
                returns to), as a dictionary by variable or a sequence.
            right: the saddle a heteroclinic orbit reaches.
            unstable: the dimension of the saddle's unstable manifold (the
                *Homoclinic info* box).
            stable: the dimension of its stable manifold.
            **settings: AUTO settings, as for
                [`set`][xpplab.auto.Auto.set].

        Returns:
            The points of this run, as a [`Diagram`][xpplab.Diagram].

        Raises:
            ValueError: an unknown kind, or a homoclinic or heteroclinic
                start without ``second`` or the saddles.
            EngineError: AUTO computed no points; the message says why.

        Examples:
            A periodic orbit of ``lecar.ode``, found by integrating, then
            followed in ``iapp``:

            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> period, orbit = m.set(iapp=0.3).limit_cycle()
            >>> orbits = m.auto.start("periodic", "iapp", nmax=30)
            >>> orbits
            <Diagram: 30 points; special: LP#2>
            >>> orbits[0].periodic, round(orbits[0].period, 2)
            (True, 15.6)

        See also:
            [auto steady](../reference/auto-steady.md) in the command
            window, whose page covers the other starts too; the
            [AUTO guide](../manual/auto07p.md).
        """
        key = _ACTIONS["start"].get(kind)
        if key is None:
            raise ValueError(f"unknown start {kind!r}; choose from "
                             f"{', '.join(_ACTIONS['start'])}")
        form = None
        if kind in ("homoclinic", "heteroclinic"):
            if second is None:
                raise ValueError(f"a {kind} start needs second=<parameter>")
            if left is None or (kind == "heteroclinic" and right is None):
                raise ValueError(f"a {kind} start needs the equilibria "
                                 "left= (and right= for a heteroclinic)")
            names = list(self._model.variables)

            def values(v):
                v = [v[n] for n in names] if isinstance(v, dict) else list(v)
                if len(v) != len(names):
                    raise ValueError(f"expected {len(names)} values, "
                                     f"got {len(v)}")
                # float() and int(): the repr of a NumPy number is
                # "np.float64(0.14)", which XPPAUT's atof() reads as 0.
                return [float(x) for x in v]

            fields = []
            if unstable is not None:
                fields.append(("dim unstable", int(unstable)))
            if stable is not None:
                fields.append(("dim stable", int(stable)))
            fields += [(f"{n}_L", x) for n, x in zip(names, values(left))]
            if kind == "heteroclinic":
                fields += [(f"{n}_R", x) for n, x in zip(names, values(right))]
            form = ";".join(f"{k}={v!r}" for k, v in fields)
            # The engine keeps 511 characters of a dialog answer.
            if len(form.encode()) >= 512:
                raise ValueError(f"the {kind} form is {len(form.encode())} "
                                 "bytes long; the engine reads at most 511")
        settings = self._validated_settings(settings)
        if kind == "periodic" and self._eng.api_version >= 37:
            self.cycle_seed()
        elif (self._eng.api_version < 37 and kind != "steady"
              and self._eng.call("xppe_rows", check=False) < 2):
            # Legacy libraries read the final time without checking for
            # an empty table. Newer engines validate all four starts.
            raise E.EngineError("AUTO needs a completed trajectory or an imported orbit")
        self.parameters(parameter, second)
        self._eng.call("xppe_auto_ungrab")
        return self._run(key, settings, form)

    def continue_from(self, point: Point | int, action: str | None = None, *,
                      parameter: str | None = None,
                      second: str | None = None, **settings) -> Diagram:
        """Continue from a labelled point, as XPPAUT's AUTO *Grab* then
        *Run* does.

        What can be done depends on the point:

        | Point | ``action`` |
        |---|---|
        | Hopf (HB) | ``"periodic"`` (the default), ``"extend"``, ``"new"``, ``"two-parameter"`` |
        | fold (LP) | ``"two-parameter"`` |
        | branch point (BP) | ``"switch"`` (of orbits or a boundary-value problem), ``"extend"``, ``"new"``, ``"two-parameter"`` |
        | period doubling (PD) | ``"doubling"``, ``"two-parameter"``, ``"fixed-period"``, ``"extend"`` |
        | torus (TR) | ``"two-parameter"``, ``"fixed-period"``, ``"extend"`` |
        | other orbit | ``"extend"``, ``"fixed-period"`` |
        | other steady state | ``"extend"`` |
        | supported two-parameter label | ``"resume"`` |

        For a labelled regular point or endpoint with a
        ``curve_restart``, the default and ``"extend"`` both resume the
        recorded two-parameter problem. Keep both axes in the original
        order. Inspect the first new steps, as the sign of ``ds`` can
        send AUTO back along the arc. Reloading a saved diagram also
        requires the matching model and intact AUTO restart data.

        At a branch point of steady states AUTO has already followed the
        other branch, in the run that found it; ``"switch"`` there raises.

        Args:
            point: a labelled [`Point`][xpplab.Point], or its label.
            action: what to do, from the table; by default its first
                entry.
            parameter: the continuation parameter; by default the point's.
            second: the second parameter, for a two-parameter curve.
            **settings: AUTO settings, as for
                [`set`][xpplab.auto.Auto.set].

        Returns:
            The points of this run, as a [`Diagram`][xpplab.Diagram].

        Raises:
            ValueError: an action the point does not allow, a two-parameter
                curve without ``second``, or a switch at a branch point of
                steady states.
            LookupError: no point has the label.
            EngineError: AUTO computed no points; the message says why.

        A fold of cycles has a neutral transverse multiplier. The stable
        flag describes the numerical sample, which can fall on either
        side of the fold. Inspect neighboring cycles to see the change.
        For periodic stability, use a smooth autonomous ODE. XPPAUT's
        AUTO callback evaluates explicit time at zero and the continuous
        orbit equations omit event resets. Represent periodic forcing
        through an autonomous phase before interpreting stability.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> orbits = m.auto.continue_from(d.first("HB"), "periodic", nmax=50)
            >>> [(p.type, p.label) for p in orbits.special()]
            [('LP', 5), ('LP', 6)]
            >>> curve = m.auto.continue_from(2, "two-parameter", second="gca", nmax=100)
            >>> curve[5]
            <point: unknown steady state, iapp=0.280238, gca=1.01067, norm=0.290812>

        See also:
            [auto from](../reference/auto-from.md) in the command window.
        """
        p = self._current(point, "continuation")
        kind = p.type if p.type in _ACTIONS and p.type != "" else (
            "periodic" if p.periodic else "steady")
        if p.type == "MX":
            raise ValueError("choose a converged, labelled AUTO point before the failed corrector")
        if p.two_parameter:
            if self._eng.api_version < 35:
                raise ValueError("resuming a two-parameter curve requires engine API 35 or later")
            action = _curve_choice(p, action, parameter, second)
            parameter, second = p.parameter, p.parameter2
        choices = _continuation_actions(p)
        if action is None:
            # at a branch point of steady states, extend: see "switch" below
            action = ("extend" if kind == "BP" and p.type_code % 10 == 1
                      else next(iter(choices)))
        if action not in choices:
            raise ValueError(
                f"from a {TYPE_NAMES.get(p.type, kind)} you can: "
                f"{', '.join(choices)} (got {action!r})")
        if action == "switch" and p.type_code % 10 == 1:
            # AUTO's type 1: a branch point of an algebraic problem, whose
            # other branch AUTO follows by itself in the run that finds it.
            raise ValueError(
                f"BP #{p.label} is a branch point of steady states: AUTO "
                "follows the other branch of such a point by itself, in the "
                "run that finds it, and switch would only retrace this one. If "
                "the other branch is missing, the run met more branch points "
                "than AUTO follows (MXBF, 5 a run): m.auto.set(mxbf=10) "
                "follows more.")
        if action == "fixed-period" and second is None:
            second = p.parameter2
        if action in ("two-parameter", "fixed-period") and not second:
            raise ValueError("two-parameter continuation needs second=<parameter>")
        primary = p.parameter if parameter is None else parameter
        if action in ("two-parameter", "fixed-period") and primary.casefold() == second.casefold():
            raise ValueError("two-parameter continuation needs two distinct parameters")
        settings = self._validated_settings(settings)
        self.parameters(primary, second)
        self._eng.call("xppe_auto_grab", p.label)
        return self._run(choices[action], settings)

    # -- results --------------------------------------------------------------

    @property
    def diagram(self) -> Diagram:
        """Every point computed so far, from every run since the model was
        loaded or the diagram reset.

        Examples:
            >>> m = xs.load(xs.example("lecar.ode")).apply_set("hopf")
            >>> d = m.auto.equilibria("iapp")
            >>> orbits = m.auto.continue_from(d.first("HB"), "periodic", nmax=50)
            >>> m.auto.diagram
            <Diagram: 99 points; special: HB#2, HB#3, LP#5, LP#6>

        See also:
            [`reset`][xpplab.auto.Auto.reset], [`save`][xpplab.auto.Auto.save].
        """
        return self._points(0)

    def _points(self, start: int, stop: int | None = None) -> Diagram:
        eng = self._eng
        n = eng.call("xppe_auto_count", check=False)
        if stop is not None:
            n = min(n, stop)
        nvar = len(self._model.variables)
        npar = eng.call("xppe_auto_parameter_count", check=False)
        slots = [E._text(eng._lib.xppe_auto_parameter_name(i))
                 for i in range(npar)]
        info = E.AutoPointInfo()
        names = self._model._parameter_names
        extras = [(k, name) for k, name in enumerate(names) if name not in slots]
        buf = (ctypes.c_double * max(nvar, npar, len(names), E.FL_COUNT, E.VAR_COUNT, E.HW_FIELDS))()

        def data(i, what, count):
            eng.call("xppe_auto_point_data", i, what, buf, count)
            return list(buf[:count])

        pts = []
        # One change of directory for the whole diagram, not two per call.
        with eng.batch():
            for i in range(start, n):
                eng.call("xppe_auto_point", i, ctypes.byref(info))
                var = self._model.variables
                pars = dict(zip(slots, data(i, E.AUTO_PARAMS, npar)))
                ev = (np.array(data(i, E.AUTO_EIG_RE, nvar))
                      + 1j * np.array(data(i, E.AUTO_EIG_IM, nvar)))
                p2 = slots[info.par2_slot] if 0 <= info.par2_slot < npar else None
                reason = status = restart = None
                if eng.api_version >= 32:
                    reason = eng.call("xppe_auto_point_termination", i).decode("ascii") or None
                    status = eng.call("xppe_auto_point_stability", i).decode("ascii")
                bracket = None
                if not info.periodic and not info.two_parameter and eng.api_version >= 37:
                    size = eng.call("xppe_auto_point_data", i, E.AUTO_HB_WINDOW, buf, E.HW_FIELDS)
                    if size == E.HW_FIELDS:
                        bracket = HopfBracket._read(slots[info.par1_slot], buf[:size])
                    elif size:
                        raise E.EngineError("incomplete oscillatory crossing interval")
                floquet = None
                if info.periodic and eng.api_version >= 36:
                    size = eng.call("xppe_auto_point_data", i, E.AUTO_FLOQUET, buf, E.FL_COUNT)
                    if size != E.FL_COUNT:
                        raise E.EngineError("missing Floquet diagnostics on a periodic row")
                    measures = buf[:size]
                    size = eng.call("xppe_auto_point_data", i, E.AUTO_VARIATIONAL, buf, E.VAR_COUNT)
                    if size not in (0, E.VAR_COUNT):
                        raise E.EngineError("incomplete variational check on a periodic row")
                    variation = buf[:size]
                    eligible = info.label > 0 and bool(data(i, E.AUTO_PHASE_READY, 1)[0])
                    floquet = FloquetEvidence._read(measures, variation, eligible)
                if eng.api_version >= 35 and info.label and info.two_parameter:
                    restart = eng.call("xppe_auto_point_restart", i).decode("ascii") or None
                fixed = None if extras else Values()
                if extras and eng.api_version >= 35:
                    size = eng.call("xppe_auto_point_data", i, E.AUTO_MODEL_PARAMS, buf, len(names))
                    if size == len(names):
                        fixed = Values((name, buf[k]) for k, name in extras)
                pts.append(Point(
                    index=i, branch=info.branch, point=info.point,
                    type_code=info.type, type=info.type_name.decode(),
                    label=info.label, stable=bool(info.stable),
                    periodic=bool(info.periodic),
                    two_parameter=bool(info.two_parameter),
                    hopf_curve=info.two_parameter == E.AUTO_HOPF_CURVE,
                    parameter=slots[info.par1_slot], value=info.par1,
                    parameter2=p2, value2=info.par2 if p2 else None,
                    norm=info.norm, period=info.period, parameters=Values(pars),
                    u0=Values(zip(var, data(i, E.AUTO_U0, nvar))),
                    umax=Values(zip(var, data(i, E.AUTO_UMAX, nvar))),
                    umin=Values(zip(var, data(i, E.AUTO_UMIN, nvar))),
                    umean=Values(zip(var, data(i, E.AUTO_UMEAN, nvar))),
                    multipliers=ev, termination=reason, _native_stability=status,
                    curve_restart=restart, fixed_parameters=fixed, floquet=floquet,
                    hopf_bracket=bracket))
        return Diagram(pts, self._model.variables)
