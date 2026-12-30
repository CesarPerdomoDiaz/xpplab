"""Continuation checkpoints and verified equilibrium branch replay."""
import copy
import hashlib
import json
import re
from collections.abc import Mapping, Set
from itertools import islice
from numbers import Real
from pathlib import Path


def _encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _mesh_values(values, count, label, *, numeric=True):
    """Bound even generator input before formatting it for a native or CLI call."""
    error = f"{label} must contain exactly {count} ordered values"
    if isinstance(values, (str, bytes, bytearray, Mapping, Set)):
        raise ValueError(error)
    try:
        row = list(islice(values, count + 1))
    except TypeError as exc:
        raise ValueError(error) from exc
    if len(row) != count:
        raise ValueError(error)
    if numeric and any(isinstance(v, bool) or not isinstance(v, Real) for v in row):
        raise ValueError(f"{label} must contain finite real numbers")
    return row


def _periodic_events(target, segment, offset, count):
    """Shift the brackets of a verified segment, dropping any unoriented last point."""
    for i, j in segment["fold_brackets"]:
        if j < count:
            target["fold_brackets"].append([i + offset, j + offset])
    for key in ("special_points", "localized_folds"):
        for record in segment[key]:
            i, j = record["bracket"]
            if j < count:
                target[key].append({**record, "bracket": [i + offset, j + offset]})


class RustSessionMixin:
    def switch_equilibrium(self, parameter, candidate, *, radius=.01, amplitude=.04, ds=.025,
                           points=10, tol=1e-10, parent_slope=None, at=None):
        """Test one affine equilibrium family and follow both daughter arms.

        The parent passes through the model's initial state (or at) at its
        current parameter. parent_slope contains dx/dp in state order and
        defaults to zero. The candidate must be near a simple real crossing
        inside candidate ± radius. amplitude is a signed state displacement
        magnitude. ds is positive and points includes each corrected seed.

        Inspect termination, stage, message and the nested probes. Each arm's
        sign describes displacement from the parent, while parameter_direction
        reports its initial parameter change. Treat a family label as
        numerical evidence on these scales.
        """
        from .rust import _finite, _numbers
        if not 1 <= len(self.variables) <= 8:
            raise ValueError("equilibrium switching requires one to eight states")
        if not isinstance(parameter, str) or not any(
                parameter.casefold() == name.casefold() for name in self._parameters):
            raise ValueError("supply a model parameter for the equilibrium switch")
        if type(points) is not int or not 1 <= points <= 128:
            raise ValueError("request 1..128 equilibrium points per arm")
        controls = [candidate, radius, amplitude, ds, tol]
        if any(isinstance(v, bool) or not isinstance(v, Real) for v in controls):
            raise ValueError("supply finite real equilibrium switch controls")
        try:
            candidate, radius, amplitude, ds, tol = map(_finite, controls)
        except OverflowError as exc:
            raise ValueError("equilibrium switch control exceeds binary64 range") from exc
        if min(radius, amplitude, ds) <= 0 or not 1e-14 <= tol <= 1e-6:
            raise ValueError("supply a positive radius, amplitude and ds, and tol in 1e-14..1e-6")
        args = ["--vary", parameter, "--candidate", repr(candidate), "--radius", repr(radius),
                "--amplitude", repr(amplitude), "--ds", repr(ds), "--steps", str(points), "--tol", repr(tol)]
        if parent_slope is not None:
            values = _mesh_values(parent_slope, len(self.variables), "parent_slope")
            try:
                args.extend(["--parent-slope", _numbers(values)])
            except OverflowError as exc:
                raise ValueError("parent_slope exceeds binary64 range") from exc
        return self._science("switch-equilibrium", args, at)

    def extend_equilibrium_switch(self, report, additional_points, *, at=None):
        """Recompute a completed switch with additional points on both arms.

        Supply the decoded report and repeat any original at overrides. One
        bounded solve repeats the crossing search and continuation. It must
        reproduce all saved numerical evidence exactly, including each point,
        tangent and the previous work count. No saved state is passed to the
        solver. The returned report can have a partial new suffix.
        """
        if type(additional_points) is not int or not 1 <= additional_points <= 127:
            raise ValueError("request 1..127 additional equilibrium points per arm")
        if (not isinstance(report, dict) or report.get("analysis") != "switch-equilibrium"
                or report.get("termination") != "completed" or report.get("backend") != "rust"
                or report.get("transport", "native") not in ("native", "cli")
                or report.get("source_sha256") != self.source_sha256
                or report.get("dependencies") != self.dependencies
                or report.get("rhs_evaluator") != self.evaluator):
            raise ValueError("supply a completed switch from the same Rust source, resources and evaluator")
        count = report.get("points_per_arm")
        if type(count) is not int or not 1 <= count <= 128 - additional_points:
            raise ValueError("the extended switch must contain at most 128 points per arm")
        try:
            settings = dict(parameter=report["parameter"], candidate=report["candidate"],
                            radius=report["radius"], amplitude=report["amplitude"], ds=report["ds"],
                            tol=report["tolerance"], parent_slope=report["parent"]["slope"])
        except (KeyError, TypeError) as exc:
            raise ValueError("incomplete equilibrium switch settings") from exc
        if not isinstance(settings["parent_slope"], list):
            raise ValueError("expected the saved affine parent slopes")
        result = self.switch_equilibrium(**settings, points=count + additional_points, at=at)
        work = result["paired_work"][:count]
        if len(work) != count:
            raise ValueError(f"saved equilibrium switch could not be reproduced ({result['termination']})")
        arms = [dict(arm, points=arm["points"][:count], termination="completed", message=None)
                for arm in result["arms"]]
        expected = dict(result, arms=arms, paired_work=work, work_units=work[-1],
                        points_per_arm=count, termination="completed", stage="completed", message=None)
        expected.pop("transport")
        saved = {k: v for k, v in report.items() if k != "transport"}
        if saved != expected or _encoded(saved) != _encoded(expected):
            raise ValueError("equilibrium switch provenance or numerical prefix changed")
        return result

    def _periodic_suffix(self, b, offset, count):
        last = b["points"][offset]

        def vector(values):
            return ",".join(repr(float(v)) for v in values)

        suffix = self._science("periodic-restart", [
            "--vary", b["parameter"], "--ds", repr(b["ds"]), "--grid", str(b["grid"]),
            "--tol", repr(b["tolerance"]), "--steps", str(count),
            "--period", repr(last["period"]), "--entry", vector(last["state"]),
            "--value", repr(last["parameter"]), "--anchor", vector(b["phase_anchor"]),
            "--normal", vector(b["phase_normal"]), "--next-step", repr(last["next_step"]),
            "--tangent", vector(last["tangent"])], dict(zip(b["states"], b["initial"], strict=True)))
        if not suffix["points"] or _encoded(suffix["points"][0]) != _encoded(last):
            raise ValueError("periodic solver did not verify the saved terminal point")
        return suffix

    def _verify_periodic_prefix(self, b):
        """Reproduce the evidence before starting from any saved state."""
        self._require_open()
        if (not isinstance(b, dict) or b.get("analysis") != "periodic_branch"
                or b.get("source_sha256") != self.source_sha256 or b.get("dependencies") != self.dependencies
                or b.get("backend") != "rust" or b.get("method") != "pseudo_arclength_single_shooting_rk4"
                or list(self._parameters.values()) != b.get("parameter_values")
                or not isinstance(b.get("parameter"), str)
                or b["parameter"].casefold() not in {k.casefold() for k in self._parameters}):
            raise ValueError("periodic restart source, parameters, resources or method changed")
        points = b.get("points")
        if (not isinstance(points, list) or not 1 <= len(points) <= 4096
                or not isinstance(points[-1], dict) or not points[-1].get("tangent")):
            raise ValueError("cannot restart a branch without a resolved terminal tangent")
        if (not isinstance(b.get("initial"), list) or len(b["initial"]) != len(self._initial)
                or not isinstance(b.get("states"), list) or not all(isinstance(s, str) for s in b["states"])
                or [s.casefold() for s in b["states"]] != [k.casefold() for k in self._initial]
                or any(k not in b for k in ("period_guess", "ds", "grid", "tolerance"))):
            raise ValueError("periodic restart state order or settings changed")
        expected = len(points)
        if b.get("termination") == "completed" and b.get("requested_points") != expected:
            raise ValueError("periodic branch length changed")
        # A checksum covers the supplied JSON. It cannot certify trajectory,
        # tangent orientation, stability or special points. Recreate them
        # from the saved initial experiment, in bounded solver calls.
        segment = self.periodic_branch(b["parameter"], b["period_guess"], b["ds"], min(expected, 512),
                                       at=dict(zip(b["states"], b["initial"], strict=True)),
                                       grid=b["grid"], tol=b["tolerance"])
        events = dict(fold_brackets=[], localized_folds=[], special_points=[])
        ignored = {"points", "transport", "termination", "message", "requested_points", *events}
        for key in segment.keys() - ignored:
            if key not in b or _encoded(b[key]) != _encoded(segment[key]):
                raise ValueError(f"periodic restart {key} changed")
        offset = 0
        while True:
            actual = segment["points"]
            count = len(actual)
            # A large archive may have been collected in several calls
            # with separate work budgets. Only trust oriented progress.
            if count and not actual[-1]["tangent"]:
                count -= 1
            if (not count or _encoded(actual[:count]) != _encoded(points[offset:offset+count])):
                raise ValueError("periodic branch numerical prefix changed")
            _periodic_events(events, segment, offset, count)
            if offset + count == expected:
                break
            if segment["termination"] not in ("completed", "work_limit") or count < 2:
                raise ValueError("could not reproduce the saved periodic branch")
            offset += count - 1
            segment = self._periodic_suffix(b, offset, min(512, expected - offset))
        # A single solve lists folds before spectral crossings. Segmented
        # solves can interleave them. Keep bracket indices and multiplicity.
        for key, entries in events.items():
            saved = b.get(key)
            if not isinstance(saved, list) or sorted(map(_encoded, saved)) != sorted(map(_encoded, entries)):
                raise ValueError(f"periodic restart {key} changed")

    def periodic_session(self, branch, *, path=None):
        """Reproduce and freeze a corrected single-shooting branch and its next predictor."""
        payload = copy.deepcopy(branch)
        with self._lock:
            self._verify_periodic_prefix(payload)
        envelope = dict(format="xpplab-periodic-session", version=1, branch=payload,
                        sha256=hashlib.sha256(_encoded(payload)).hexdigest())
        if path is not None:
            Path(path).write_bytes(_encoded(envelope) + b"\n")
        return envelope

    def resume_periodic_session(self, session, additional_points):
        """Resume from the saved point, phase section, tangent and next predictor step.

        Supply the saved JSON path or its decoded envelope. The returned branch
        includes the previous points. Source, resources and parameters must match.
        Saved points, stability and crossings must replay exactly before extension.
        """
        if isinstance(session, (str, Path)):
            with Path(session).open("rb") as stream:
                raw = stream.read(8 * 1024**2 + 1)
            if len(raw) > 8 * 1024**2:
                raise ValueError("periodic session exceeds 8 MiB")
            session = json.loads(raw)
        if (not isinstance(session, dict) or session.get("format") != "xpplab-periodic-session"
                or session.get("version") != 1):
            raise ValueError("unsupported periodic continuation session")
        b = copy.deepcopy(session.get("branch"))
        if hashlib.sha256(_encoded(b)).hexdigest() != session.get("sha256"):
            raise ValueError("periodic continuation session checksum mismatch")
        if type(additional_points) is not int or not 1 <= additional_points <= 511:
            raise ValueError("request 1..511 additional periodic points at a time")
        if not isinstance(b, dict) or not isinstance(b.get("points"), list):
            raise ValueError("expected a saved periodic branch")
        if len(b["points"]) + additional_points > 4096:
            raise ValueError("periodic session exceeds 4096 stored points")
        offset = len(b["points"]) - 1
        with self._lock:
            self._verify_periodic_prefix(b)
            suffix = self._periodic_suffix(b, offset, additional_points + 1)
        b["points"].extend(suffix["points"][1:])
        _periodic_events(b, suffix, offset, len(suffix["points"]))
        b.update(termination=suffix["termination"], message=suffix["message"],
                 requested_points=offset+1+additional_points, transport=self.transport)
        return b

    def periodic_mesh_branch(self, parameter=None, period=None, ds=None, points=None, *,
                             method=None, segments=None, redistributions=None, grid=None,
                             tol=None, at=None, checkpoint=None, remesh=None, target_defect=None,
                             turn_tol=None, guard_defect=None, stability_grid=None,
                             nodes=None, knots=None, stability_blocks=None,
                             min_half_period_separation=None):
        """Continue collocation or multiple shooting, retaining the oriented full mesh.

        For a new branch supply parameter, period, ds and points. Defaults are
        collocation, 16 intervals, zero redistributions, grid 256 and tol 1e-9.
        Optional nodes supply one state vector per interval in model order.
        Omit the repeated endpoint. For nonuniform collocation also supply
        knots as increasing time fractions including 0 and 1. The phase
        section uses the model's initial state or its explicit at override.
        For fresh collocation with nodes, guard_defect defaults to 1e-3.
        Inspect the corrected mesh and defects before accepting the branch.

        For a restart supply points and the report's hexadecimal checkpoint
        using the original model, parameter values, evaluator and initial state
        (repeat any at overrides). The saved method and settings are reused.

        The returned segment starts at the saved point. For collocation only,
        remesh selects a new interval count or target_defect requests automatic
        resolution at that anchor. This can change the anchor's period and
        parameter. Inspect mesh_checks, normalized_edges and termination.

        For collocation, guard_defect checks each candidate and corrected turn
        in this segment. An under-resolved turn is reported as turn_unresolved.
        A defect_limit stop retains the valid prefix and its checkpoint.
        Inspect defect_guard and repeat the guard on subsequent calls.

        For either method on an even uniform mesh, min_half_period_separation
        sets a positive lower bound on the Euclidean distance between each
        pair of opposite nodes, in model state units. If a candidate falls
        below it, half_period_limit stops before that point. Inspect
        half_period_guard and repeat the bound on restart. A corrected turn
        below the bound remains unresolved. This screen alone cannot prove
        the fundamental period or identify a bifurcation.

        For either call, turn_tol requests corrected geometric parameter
        extrema within that chord width in the arclength metric. Inspect
        turn_localization and termination before using these extrema.
        No Floquet classification is implied by a geometric reversal.

        For a smooth planar autonomous ODE, stability_grid requests two
        independent integration grids on the corrected mesh. Supply the
        finer step count, divisible by twice the interval count, with at
        least four steps per interval. Inspect planar_stability for each
        point and corrected turn, including unresolved classifications.
        For strong contraction on native hosts, stability_blocks can split
        each interval into 2, 4, 8 or 16 transverse projection blocks.
        The fine stability_grid must then be divisible by twice the total
        number of blocks with 4 or more steps per block, up to 16384 total.
        """
        from .rust import _finite, _matrix, _numbers
        if points is None:
            raise ValueError("supply the number of mesh points including the anchor")
        controls = [] if turn_tol is None else ["--turn-tol", repr(_finite(turn_tol))]
        if guard_defect is not None:
            controls.extend(["--guard-defect", repr(_finite(guard_defect))])
        if min_half_period_separation is not None:
            controls.extend(["--min-half-period-separation", repr(_finite(min_half_period_separation))])
        if stability_grid is not None:
            controls.extend(["--stability-grid", str(stability_grid)])
        if stability_blocks is not None:
            if stability_grid is None:
                raise ValueError("stability_blocks requires stability_grid")
            controls.extend(["--stability-blocks", str(stability_blocks)])
        if checkpoint is not None:
            if any(v is not None for v in (parameter, period, ds, method, segments,
                                           redistributions, grid, tol, nodes, knots)):
                raise ValueError("a mesh checkpoint supplies its own continuation settings")
            if (not isinstance(checkpoint, str) or not 272 <= len(checkpoint) <= 2 * 11 * 1024
                    or len(checkpoint) % 2 or not re.fullmatch("[0-9A-Fa-f]+", checkpoint)):
                raise ValueError("expected a bounded hexadecimal mesh checkpoint")
            if remesh is not None and target_defect is not None:
                raise ValueError("choose either remesh or target_defect")
            args = ["--checkpoint", checkpoint, "--steps", str(points), *controls]
            if remesh is not None:
                args.extend(["--remesh", str(remesh)])
            if target_defect is not None:
                args.extend(["--target-defect", repr(_finite(target_defect))])
            return self._science("mesh-branch", args, at)
        if remesh is not None or target_defect is not None:
            raise ValueError("changing the mesh requires a checkpoint")
        if parameter is None or period is None or ds is None:
            raise ValueError("supply parameter, period and ds for a new mesh branch")
        method = "collocation" if method is None else method
        segments = 16 if segments is None else segments
        redistributions = 0 if redistributions is None else redistributions
        grid = 256 if grid is None else grid
        tol = 1e-9 if tol is None else tol
        if knots is not None and (method != "collocation" or nodes is None):
            raise ValueError("knots require collocation with supplied nodes")
        if nodes is not None:
            width = len(self.variables)
            if type(segments) is not int or not 2 <= segments <= 256 or width * segments > 511:
                raise ValueError("supply a valid segment count with at most 511 nodal values")
            rows = _mesh_values(nodes, segments, "nodes", numeric=False)
            controls.extend(["--nodes", _matrix(_mesh_values(row, width, "each node") for row in rows)])
            if knots is not None:
                controls.extend(["--knots", _numbers(_mesh_values(knots, segments + 1, "knots"))])
        return self._science("mesh-branch", [
            "--redistributions", str(redistributions), "--method", method, "--vary", parameter, "--period", repr(_finite(period)),
            "--ds", repr(_finite(ds)), "--steps", str(points), "--segments", str(segments),
            "--grid", str(grid), "--tol", repr(_finite(tol)), *controls], at)
