"""Independent analytic checks for the bounded Rust equilibrium switch.

Run with a release Rust CLI. Add --auto with XPPLAB_ENGINE and its matching
Python package for an independent C AUTO run per case and parent direction.
The analytic relations provide the accuracy checks for both implementations.
"""
import argparse
import cmath
from dataclasses import dataclass
import hashlib
from itertools import permutations
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile


@dataclass(frozen=True)
class Case:
    name: str
    rhs: str
    order: int
    factor: float = 1.
    slope: float = 0.
    alpha: float = 1.

    def source(self, direction):
        a = -.4 * direction
        return f"par a={a}\nx'={self.rhs}\ninit x={self.slope * a}\ndone\n"

    def expected(self, parameter, state):
        """On the non-parent branch, evaluate exact a(x), y(x), and eigenvalues."""
        u = state[0] - self.slope * parameter
        a = self.factor * u**self.order
        if self.name == "sine":
            a = math.sin(u)**2
            modes = [-u*math.sin(2*u)]
        elif self.name == "range":
            root = cmath.sqrt(1 - 8*a)
            modes = [(-1 + root) / 2, (-1 - root) / 2]
        else:
            modes = [-self.order * self.alpha * a]
            if self.name == "shear":
                modes.append(-1.)
        y = a if self.name == "range" else 0.
        state_error = abs(state[1] - y) if len(state) > 1 else 0.
        return u, abs(parameter - a), state_error, modes


SIMPLE = (
    Case("super", "x*(a-x*x)", 2),
    Case("sub", "x*(a+x*x)", 2, -1.),
    Case("reverse", "x*(-a-x*x)", 2, -1., alpha=-1.),
    Case("trans", "x*(a-x)", 1),
    Case("mirror", "x*(a+x)", 1, -1.),
    Case("slanted", "(x-2*a)*(a-(x-2*a)^2)", 2, slope=2.),
    Case("diagonal", "x*(a-x)", 1, -1., slope=1., alpha=-1.),
    Case("shear", "x*(a-x*x)+y\ny'=-y", 2),
    Case("range", "x*(a-y)\ny'=-y+x*x", 2),
    Case("sine", "x*(a-sin(x)^2)", 2),
)

REFUSALS = (
    Case("quintic", "x*(a-x*x*x*x)", 4),
    Case("touch", "x*(a*a-x*x)", 0),
    Case("weak", "x*(a*a*a-x*x)", 0),
    Case("double", "x*(a-x*x)\ny'=y*(a-y*y)", 0),
)

AMPLITUDES = (.02, .04, .08)
POINTS = 18
STEP = .025
TOLERANCE = 1e-12
AUTO = dict(ds=.031, dsmax=.05, parmin=-.6, parmax=.6, nmax=140)
TIGHT = dict(epss=1e-9, epsu=1e-9, epsl=1e-9, itmx=20, itnw=12)
TIGHT_CASES = {"super", "trans", "slanted", "range", "sine"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(cli, path, operation, *args):
    process = subprocess.run([cli, operation, path, "--vary", "a", *map(str, args)],
                             capture_output=True, timeout=30, check=False)
    if not process.stdout:
        raise RuntimeError(f"{operation} failed for {path.name}: {process.stderr!r}")
    result = json.loads(process.stdout)
    assert result["source_sha256"] == digest(path.read_bytes())
    if result.get("termination", "completed") == "completed":
        assert process.returncode == 0
    return result


def compare(case, points):
    """Match spectra by minimum worst-pair distance, independent of ordering."""
    peak = dict(parameter=0., state=0., eigenvalue=0.)
    counts = dict(negative=0, positive=0, unknown=0, unstable=0, stable=0, stability_errors=0)
    for parameter, state, modes, stability in points:
        u, param_error, state_error, exact = case.expected(parameter, state)
        # AUTO repeats the branch point at the beginning of each daughter.
        if abs(u) < 1e-5:
            continue
        counts["positive" if u > 0 else "negative"] += 1
        peak["parameter"] = max(peak["parameter"], param_error)
        peak["state"] = max(peak["state"], state_error)
        if modes is None:
            counts["unknown"] += 1
            continue
        numeric = [complex(*z) for z in modes]
        assert len(numeric) == len(exact)
        error = min(max(abs(z-w) for z, w in zip(sequence, exact))
                    for sequence in permutations(numeric))
        peak["eigenvalue"] = max(peak["eigenvalue"], error)
        expected = "stable" if all(z.real < 0 for z in exact) else "unstable"
        counts[expected] += 1
        counts["stability_errors"] += int(stability != expected)
    if counts["negative"] + counts["positive"] == 0:
        peak["parameter"] = peak["state"] = None
    if counts["stable"] + counts["unstable"] == 0:
        peak["eigenvalue"] = None
    return dict(counts=counts, maximum_error=peak)


def rust_switch(cli, path, case, amplitude, candidate):
    slope = [case.slope] + [0.] * case.rhs.count("\n")
    result = run(cli, path, "switch-equilibrium", "--candidate", candidate, "--amplitude", amplitude,
                 "--steps", POINTS, "--ds", STEP, "--tol", TOLERANCE,
                 "--parent-slope", ",".join(map(str, slope)))
    receipt = dict(termination=result["termination"], stage=result["stage"], message=result["message"],
                   work_units=result["work_units"])
    if case.order not in (1, 2):
        assert result["termination"] == "unresolved", case.name
        assert result["family"] is None and not result["arms"]
        return receipt
    assert result["termination"] == "completed", (case.name, receipt)
    assert result["family"] == ("pitchfork_like" if case.order == 2 else "transcritical_like")
    assert result["parent"]["slope"] == slope
    assert len(result["parent"]["samples"]) == 7 and len(result["probes"]) == 6
    critical = result["critical"]
    assert abs(critical["point"]["parameter"]) < 1e-13
    assert abs(critical["alpha"] - case.alpha) < 1e-9
    assert len(result["arms"]) == 2
    for arm, sign in zip(result["arms"], [-1, 1]):
        assert arm["sign"] == sign and len(arm["points"]) == POINTS
        assert arm["parameter_direction"] == case.factor * sign**case.order
        previous = 0.
        for point in arm["points"]:
            u = point["state"][0] - case.slope * point["parameter"]
            assert sign * u > previous
            previous = sign * u
            assert point["residual"] <= TOLERANCE
    checks = compare(case, ((p["parameter"], p["state"], p["eigenvalues"], p["stability"])
                            for arm in result["arms"] for p in arm["points"]))
    assert all(checks["counts"][key] == POINTS for key in ("positive", "negative"))
    assert not checks["counts"]["unknown"] and not checks["counts"]["stability_errors"]
    peak = checks["maximum_error"]
    assert peak["parameter"] < 1e-9 and peak["state"] < 1e-10 and peak["eigenvalue"] < 1e-8, (case.name, peak)
    coefficient = "quadratic" if case.order == 1 else "cubic"
    return dict(**receipt, **checks, family=result["family"], alpha=critical["alpha"],
                coefficients=[row[coefficient] for row in result["coefficients"]],
                probe_ratio_error=max(abs(p["parameter_ratio"] - 1.) for p in result["probes"]),
                mode_ratio_error=max(abs(p["mode_ratio"] - 1.) for p in result["probes"]))


def auto_child(path, direction, step_divisor):
    """One AUTO session per process so restart state cannot cross cases."""
    import xpplab as xs
    with xs.Model.from_text(path.read_text(encoding="utf-8")) as m:
        settings = dict(AUTO, ds=direction * AUTO["ds"])
        if step_divisor:
            settings.update(TIGHT)
            settings["ds"] /= step_divisor
            settings["dsmax"] /= step_divisor
            settings["nmax"] *= step_divisor
        diagram = m.auto.equilibria("a", **settings)
        labels = [[p.branch, p.type, p.value] for p in diagram if p.label and p.type != "EP"]
        points, segments = [], []
        previous = None
        for p in diagram:
            if p.branch == 1:
                continue
            modes = [[float(z.real), float(z.imag)] for z in p.eigenvalues]
            if not all(math.isfinite(x) for pair in modes for x in pair):
                modes = None
            state = [p.u0[k] for k in m.variables]
            # One numerical branch ID can contain both signed arms.
            if (previous is None or previous.branch != p.branch
                    or (abs(p.point) == 1 and abs(previous.point) > 1)):
                gap = None if previous is None else math.dist(
                    [previous.value, *[previous.u0[k] for k in m.variables]], [p.value, *state])
                segments.append(dict(branch=p.branch, start_index=p.index, preceding_gap=gap,
                                     missing_spectra=[], count=0))
            segment = segments[-1]
            segment.update(last_index=p.index, last_point=p.point, last_label=p.label,
                           count=segment["count"] + 1)
            if modes is None:
                segment["missing_spectra"].append([p.index, p.point, p.value, state[0]])
            previous = p
            points.append((p.value, state, modes, p.stability_description))
        print(json.dumps(dict(api=m._engine.api_version, labels=labels, termination=diagram.termination,
                              points=len(diagram), daughter=points, segments=segments), allow_nan=False))


def auto_run(path, case, direction, step_divisor=0):
    cmd = [sys.executable, Path(__file__).resolve(), "--auto-child", path, str(direction), str(step_divisor)]
    process = subprocess.run(cmd, check=True, capture_output=True, timeout=45, cwd=path.parent)
    record = json.loads(process.stdout.strip().splitlines()[-1])
    points = record.pop("daughter")
    record["daughter_records_including_anchor"] = len(points)
    if case.order:
        record.update(compare(case, points))
    return record


def study(cli, auto):
    evidence = dict(schema=1, cli_sha256=digest(cli.read_bytes()), amplitudes=AMPLITUDES,
                    points_per_arm=POINTS, ds=STEP, tolerance=TOLERANCE, cases=[])
    if auto:
        engine = Path(os.environ["XPPLAB_ENGINE"])
        evidence.update(auto=dict(settings=AUTO, tight=TIGHT, engine_sha256=digest(engine.read_bytes())))
    with tempfile.TemporaryDirectory() as temp:
        for case in (*SIMPLE, *REFUSALS):
            for direction in (1, -1):
                source = case.source(direction)
                path = Path(temp, f"{case.name}.ode")
                path.write_bytes(source.encode())
                row = dict(name=case.name, direction=direction, source=source,
                           source_sha256=digest(path.read_bytes()))
                branch = run(cli, path, "branch-report", "--steps", 24, "--ds", direction * AUTO["ds"])
                row["original_special"] = [[p["kind"], p["point"]["parameter"]] for p in branch["special"]]
                zero = [p for kind, p in row["original_special"] if kind == "real_zero_candidate"]
                if case.order in (1, 2):
                    assert len(zero) == 1
                row["candidate"] = zero[0] if zero else 0.
                row["switches"] = [rust_switch(cli, path, case, a, row["candidate"]) for a in AMPLITUDES]
                if auto:
                    row["auto"] = auto_run(path, case, direction)
                    if case.name in TIGHT_CASES:
                        row["auto_tight"] = auto_run(path, case, direction, 1)
                    if case.name == "slanted":
                        row["auto_tight_reduced_steps"] = [
                            dict(step_divisor=k, **auto_run(path, case, direction, k)) for k in (2, 4)
                        ]
                evidence["cases"].append(row)
                print(case.name, direction, row["switches"][0]["termination"], flush=True)
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--auto", action="store_true", help="compare C AUTO using XPPLAB_ENGINE")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    evidence = study(args.cli, args.auto)
    args.out.write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--auto-child":
        auto_child(Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
    else:
        main()
