"""Versioned periodic continuation checkpoints for the native shooting solver."""
import copy
import hashlib
import json
from pathlib import Path


def _encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


class RustSessionMixin:
    def periodic_session(self, branch, *, path=None):
        """Freeze a corrected single-shooting branch and its next arclength predictor."""
        if (branch.get("analysis") != "periodic_branch" or branch.get("source_sha256") != self.source_sha256
                or branch.get("dependencies") != self.dependencies or branch.get("backend") != "rust"
                or branch.get("method") != "pseudo_arclength_single_shooting_rk4"):
            raise ValueError("the periodic branch must belong to this Rust model and its current resources")
        if not 1 <= len(branch["points"]) <= 4096 or not branch["points"][-1].get("tangent"):
            raise ValueError("cannot restart a branch without a resolved terminal tangent")
        payload = copy.deepcopy(branch)
        envelope = dict(format="xpplab-periodic-session", version=1, branch=payload,
                        sha256=hashlib.sha256(_encoded(payload)).hexdigest())
        if path is not None:
            Path(path).write_bytes(_encoded(envelope) + b"\n")
        return envelope

    def resume_periodic_session(self, session, additional_points):
        """Resume from the saved point, phase section, tangent and next predictor step.

        Supply the saved JSON path or its decoded envelope. The returned branch
        includes the previous points. Source, resources and parameters must match.
        """
        if isinstance(session, (str, Path)):
            with Path(session).open("rb") as stream:
                raw = stream.read(8 * 1024**2 + 1)
            if len(raw) > 8 * 1024**2:
                raise ValueError("periodic session exceeds 8 MiB")
            session = json.loads(raw)
        if session.get("format") != "xpplab-periodic-session" or session.get("version") != 1:
            raise ValueError("unsupported periodic continuation session")
        b = session["branch"]
        if hashlib.sha256(_encoded(b)).hexdigest() != session.get("sha256"):
            raise ValueError("periodic continuation session checksum mismatch")
        if type(additional_points) is not int or not 1 <= additional_points <= 511:
            raise ValueError("request 1..511 additional periodic points at a time")
        if len(b["points"]) + additional_points > 4096:
            raise ValueError("periodic session exceeds 4096 stored points")
        with self._lock:
            self._require_open()
            if (self.source_sha256 != b["source_sha256"] or self.dependencies != b["dependencies"]
                    or list(self._parameters.values()) != b["parameter_values"]
                    or [k.casefold() for k in self._parameters] != [k.casefold() for k in b["parameters"]]
                    or [k.casefold() for k in self._initial] != [k.casefold() for k in b["states"]]
                    or b.get("method") != "pseudo_arclength_single_shooting_rk4"):
                raise ValueError("periodic restart source, parameters, resources or state order changed")
            last = b["points"][-1]
            def vector(values):
                return ",".join(repr(float(v)) for v in values)
            suffix = self._science("periodic-restart", [
                "--vary", b["parameter"], "--ds", repr(b["ds"]), "--grid", str(b["grid"]),
                "--tol", repr(b["tolerance"]), "--steps", str(additional_points + 1),
                "--period", repr(last["period"]), "--entry", vector(last["state"]),
                "--value", repr(last["parameter"]), "--anchor", vector(b["phase_anchor"]),
                "--normal", vector(b["phase_normal"]), "--next-step", repr(last["next_step"]),
                "--tangent", vector(last["tangent"])], dict(zip(b["states"], b["initial"], strict=True)))
        if not suffix["points"] or any(suffix["points"][0][k] != last[k]
                                       for k in ("state", "period", "parameter", "tangent", "next_step")):
            raise ValueError("periodic solver did not verify the saved terminal point")
        result = copy.deepcopy(b)
        offset = len(result["points"]) - 1
        result["points"].extend(suffix["points"][1:])
        for pair in suffix["fold_brackets"]:
            result["fold_brackets"].append([i + offset for i in pair])
        for kind in ("special_points", "localized_folds"):
            for record in suffix[kind]:
                result[kind].append({**record, "bracket": [i + offset for i in record["bracket"]]})
        result.update(termination=suffix["termination"], message=suffix["message"],
                      requested_points=offset+1+additional_points, transport=self.transport)
        return result

    def periodic_mesh_branch(self, parameter, period, ds, points, *, method="collocation",
                             segments=16, redistributions=0, grid=256, tol=1e-9, at=None):
        """Continue all collocation or multiple-shooting states through a parameter reversal."""
        from .rust import _finite
        return self._science("mesh-branch", [
            "--redistributions", str(redistributions), "--method", method, "--vary", parameter, "--period", repr(_finite(period)),
            "--ds", repr(_finite(ds)), "--steps", str(points), "--segments", str(segments),
            "--grid", str(grid), "--tol", repr(_finite(tol))], at)
