"""Data-only representation of C Newton and Monte Carlo equilibrium searches."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
import re
from uuid import uuid4

import numpy as np

from . import __version__, _equilibrium_validation
from ._engine import EngineError
from ._equilibrium import EquilibriumEvidence, evidence_record
from .model import Equilibrium, EquilibriumList
from .studies import _digest, _name, _number, _save_grid, _scalar, _settings_valid


FORMAT = "xpplab.equilibria/1"
COVERAGE = {"equilibria": "all_attempts", "find_equilibria": "distinct_roots_only"}


def capture(entry, values, parameter_set, method, **request):
    """Snapshot effective settings before the search and before Session restores defaults."""
    from ._grid import settings_for
    overrides = {name: _scalar(value) for name, value in (values or {}).items()}
    settings = settings_for(entry.model, overrides, parameter_set or None)
    settings["model"] = entry.name
    return dict(format=FORMAT, xpplab=__version__, numpy=np.__version__, settings=settings,
                source_sha256=entry.digest, source_latin1=entry.text, variables=list(entry.model.variables),
                request=dict(method=method, override_order=list(overrides), **request),
                coverage=COVERAGE[method], roots=[], attempts=None)


def root(eq):
    """Keep the original point and entire spectrum, including values omitted from previews."""
    return dict(state=[float(x) for x in eq.values.values()],
                eigenvalues=[[float(z.real), float(z.imag)] for z in eq.eigenvalues],
                stable=eq.stable, kind=eq.kind, evidence=evidence_record(eq))


def same_candidate(vec, eq, other, previous):
    """Group only like outcomes within the measured local correction scale."""
    if eq.kind != previous.kind or eq.discrete != previous.discrete:
        return False
    if np.array_equal(vec, other):
        return True
    if eq.stable is None:
        return False
    checks = (eq.evidence, previous.evidence)
    if all(c and c.scaled_correction is not None for c in checks):
        vec, other = (np.asarray(c.point) for c in checks)
        radius = 128 * np.finfo(float).eps + 4 * sum(c.scaled_correction for c in checks)
    else:
        radius = 1e-10
    scale = np.maximum(1., np.maximum(np.abs(vec), np.abs(other)))
    return bool(np.all(np.abs(vec - other) <= radius * scale))


def named(record, starts, found, attempts, grouped):
    # Ordered pairs retain the order of field assignments even if a JSON
    # transport sorts every dictionary by key.
    record["request"]["guesses"] = [None if g is None else [[k, v] for k, v in g.items()]
                                      for g in starts]
    record["roots"] = [root(eq) for _, eq, _ in found]
    rows = []
    for i, row in enumerate(attempts):
        if "error" in row:
            rows.append(dict(status="failed", code=row.get("code"), message=row["error"]))
        elif "grouped" in row:
            rows.append(dict(status="grouped", index=row["index"], candidate=root(grouped[i])))
        else:
            rows.append(dict(status="found", index=row["index"]))
    record["attempts"] = rows


def replay_issue(record):
    """Check only at creation and on an explicit trusted replay, never while inspecting JSON."""
    from ._grid import _check_source
    try:
        _check_source(record)
    except (ValueError, KeyError, TypeError, ArithmeticError, RecursionError, EngineError) as error:
        return str(error).replace("Grid recovery requires", "Equilibrium replay requires").replace(
            "grid recovery requires", "equilibrium replay requires") or "Unsupported model"
    return None


def candidate_note(record):
    """Distinguish retained numerical candidates from established mathematical roots."""
    rows = record["roots"]
    if not rows:
        return "No numerical candidates were retained. This search cannot rule out equilibria."
    note = ("Counts refer to Newton candidates after grouping attempts." if record["attempts"] is not None
            else "Counts refer to Monte Carlo candidates after applying the merge tolerance.")
    uncertain = sum(row["stable"] is None for row in rows)
    if uncertain:
        return (f"{note} Stability is unresolved for {uncertain} of {len(rows)}. "
                "Check residuals, corrections and warnings. Newton can return a candidate "
                "even when no real equilibrium exists.")
    return note + " The search cannot prove existence, uniqueness or completeness."


def publish(folder, record, result, *, csv=None):
    """Create a fresh sidecar from the exact entry snapshot used for the search."""
    record["replay_issue"] = replay_issue(record)
    record["csv_sha256"] = None if csv is None else hashlib.sha256(csv.read_bytes()).hexdigest()
    path = Path(folder) / f"equilibria-{uuid4().hex}.json"
    # Reserve the new name exclusively before the shared atomic writer
    # publishes the JSON. Even a name collision cannot replace old work.
    path.touch(exist_ok=False)
    try:
        _save_grid(path, record, validate=validate)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    result.update(study=str(path), source_sha256=record["source_sha256"],
                  record_sha256=record["record_sha256"], coverage=record["coverage"],
                  replay_issue=record["replay_issue"], candidate_note=candidate_note(record))
    return result


def _complex(values):
    return tuple(complex(re, im) for re, im in values)


def unpack(row, variables, discrete):
    """Rebuild the public equilibrium object without opening any model."""
    check = row["evidence"]
    if check is not None:
        data = dict(check)
        data.pop("raw_eigenvalues")
        data["issues"] = tuple(check["issues"])
        data["point"] = tuple(check["point"])
        if check["eigenvalues"] is not None:
            data["eigenvalues"] = _complex(check["eigenvalues"])
        check = EquilibriumEvidence(**data)
    return Equilibrium(dict(zip(variables, row["state"])), np.array(_complex(row["eigenvalues"])),
                       discrete, check)


def roots(record):
    variables = record["variables"]
    discrete = record["settings"]["options"]["METH"] == "discrete"
    return EquilibriumList(variables, [unpack(r, variables, discrete) for r in record["roots"]])


def _check_root(row, variables, discrete, api, random_search):
    state, spectrum, check = row["state"], row["eigenvalues"], row["evidence"]
    fields = {"state", "eigenvalues", "stable", "kind", "evidence"}
    residual = None
    if random_search:
        fields.add("residual_inf_at_t0")
        residual = row["residual_inf_at_t0"]
        if residual is not None and (not _number(residual) or residual < 0):
            raise ValueError("Invalid equilibrium residual")
    if (set(row) != fields or not isinstance(state, list) or len(state) != len(variables)
            or not all(map(_number, state)) or not _equilibrium_validation.spectrum(spectrum, len(variables))
            or (api >= 33) != (check is not None)):
        raise ValueError("Invalid stored equilibrium or missing native evidence")
    if check is not None:
        _equilibrium_validation.validate(check, state, discrete=discrete, residual=residual)
        if check["raw_eigenvalues"] != spectrum:
            raise ValueError("The equilibrium spectrum differs from the original Newton check")
    eq = unpack(row, variables, discrete)
    if row["stable"] is not eq.stable or row["kind"] != eq.kind:
        raise ValueError("Stored equilibrium classification differs from the numerical evidence")


def _explicit(record, variables, discrete, api):
    starts = record["request"]["guesses"]
    attempts = record["attempts"]
    if (set(record["request"]) != {"method", "override_order", "guesses"}
            or not isinstance(starts, list) or not starts or starts[0] is not None
            or not isinstance(attempts, list) or len(starts) != len(attempts)
            or record["csv_sha256"] is not None):
        raise ValueError("A named Newton search needs one outcome per starting point")
    names = {name.casefold() for name in variables}
    found = grouped = failed = 0
    for start, row in zip(starts, attempts):
        if start is not None and (not isinstance(start, list) or any(
                not isinstance(pair, list) or len(pair) != 2 or not _name(pair[0])
                or pair[0].strip().casefold() not in names or not _number(pair[1]) for pair in start)
                or len(dict(start)) != len(start)):
            raise ValueError("Invalid named Newton guess")
        if row["status"] == "failed":
            if (set(row) != {"status", "code", "message"} or not _name(row["message"])
                    or row["code"] is not None and type(row["code"]) is not int):
                raise ValueError("Invalid failed Newton outcome")
            failed += 1
        elif (row["status"] == "found" and set(row) == {"status", "index"}
              and type(row["index"]) is int and row["index"] == found):
            found += 1
        elif (row["status"] == "grouped" and set(row) == {"status", "index", "candidate"}
              and type(row["index"]) is int and 0 <= row["index"] < found):
            _check_root(row["candidate"], variables, discrete, api, False)
            candidate = row["candidate"]
            retained = record["roots"][row["index"]]
            if not same_candidate(np.asarray(candidate["state"]), unpack(candidate, variables, discrete),
                                  np.asarray(retained["state"]), unpack(retained, variables, discrete)):
                raise ValueError("Grouped Newton outcome differs from the retained root")
            grouped += 1
        else:
            raise ValueError("Missing or inconsistent ordered Newton outcome")
    if found != len(record["roots"]):
        raise ValueError("Newton outcomes do not cover the recorded equilibria")
    return dict(requested_starts=len(starts), recorded_attempts=len(starts), failed=failed, grouped=grouped)


def _random(record, variables):
    request = record["request"]
    guesses, seed, tol, box = (request[key] for key in ("guesses", "seed", "tol", "box"))
    if (set(request) != {"method", "override_order", "guesses", "seed", "tol", "box"}
            or type(guesses) is not int or not 1 <= guesses <= 400 or len(record["roots"]) > guesses
            or seed is not None and (type(seed) is not int or not 0 <= seed < 2147483647)
            or not _number(tol) or tol <= 0 or not isinstance(box, dict) or set(box) != set(variables)
            or any(not isinstance(pair, list) or len(pair) != 2 or not all(map(_number, pair))
                   or pair[1] < pair[0] or not math.isfinite(pair[1] - pair[0]) for pair in box.values())
            or record["attempts"] is not None or not isinstance(record["csv_sha256"], str)
            or not re.fullmatch(r"[a-f0-9]{64}", record["csv_sha256"])):
        raise ValueError("Invalid Monte Carlo inputs or per-attempt claims")
    return dict(requested_starts=guesses, recorded_attempts=None, failed=None, grouped=None)


def validate(record):
    if not isinstance(record, dict) or record.get("format") != FORMAT:
        raise ValueError("Unsupported equilibrium study format")
    if record["record_sha256"] != _digest(record):
        raise ValueError("Equilibrium study record hash mismatch")
    if (set(record) != {"format", "xpplab", "numpy", "settings", "variables", "request", "coverage",
                       "roots", "attempts", "source_latin1", "source_sha256", "record_sha256",
                       "csv_sha256", "replay_issue"}
            or not _name(record["xpplab"]) or not _name(record["numpy"])
            or not record["source_latin1"] or hashlib.sha256(
                record["source_latin1"].encode("latin-1")).hexdigest() != record["source_sha256"]
            or record["replay_issue"] is not None and not _name(record["replay_issue"])):
        raise ValueError("Invalid equilibrium study or changed source")
    settings, variables, request = record["settings"], record["variables"], record["request"]
    method, order = request["method"], request["override_order"]
    if (not _settings_valid(settings) or "engine_sha256" not in settings or settings["backend"] != "c"
            or not isinstance(variables, list) or not variables or set(variables) != set(settings["initial_conditions"])
            or len(variables) != len(set(variables)) or not isinstance(order, list)
            or len(order) != len(set(order)) or set(order) != set(settings["overrides"])
            or method not in COVERAGE or record["coverage"] != COVERAGE[method]
            or not isinstance(record["roots"], list)):
        raise ValueError("Invalid equilibrium inputs, method or search coverage")
    discrete, api = settings["options"]["METH"] == "discrete", settings["api"]
    random_search = method == "find_equilibria"
    for row in record["roots"]:
        _check_root(row, variables, discrete, api, random_search)
    counts = (_random(record, variables) if random_search
              else _explicit(record, variables, discrete, api))
    states = [row["stable"] for row in record["roots"]]
    return dict(counts, roots=len(states), stable=states.count(True),
                unstable=states.count(False), unresolved=states.count(None))


def summarize(study, *, write_csv=True):
    """Use only the validated record to report classifications and coverage."""
    record, settings = study.record, study.record["settings"]
    names = record["variables"][:16]
    preview = []
    for index, row in enumerate(record["roots"][:30]):
        check = row["evidence"]
        preview.append(dict(index=index, values=dict(zip(names, row["state"])),
                            stable=row["stable"], kind=row["kind"],
                            issues=check["issues"] if check else None,
                            residual_inf=check["residual_inf"] if check else None,
                            scaled_correction=check["scaled_correction"] if check else None,
                            margin=check["margin"] if check else None,
                            neutral_band=check["neutral_band"] if check else None))
    attempts = None
    if record["attempts"] is not None:
        attempts = []
        for row in record["attempts"][:30]:
            if row["status"] == "failed":
                attempts.append(dict(status="failed", code=row["code"], message=row["message"][:200]))
            else:
                attempts.append(dict(status=row["status"], index=row["index"]))
    result = dict(study=str(study.path), model=settings["model"], method=record["request"]["method"],
                  variables=names, variables_truncated=len(names) < len(record["variables"]),
                  coverage=record["coverage"], counts=study.counts, attempts=attempts,
                  candidate_note=candidate_note(record),
                  attempts_truncated=attempts is not None and len(record["attempts"]) > len(attempts),
                  software=dict(xpplab=record["xpplab"], numpy=record["numpy"], api=settings["api"],
                                engine=settings["engine"], engine_sha256=settings["engine_sha256"]),
                  record_sha256=study.fingerprint, source_sha256=record["source_sha256"],
                  replay_issue=record["replay_issue"], roots=preview, truncated=len(record["roots"]) > 30)
    if write_csv and study.csv is not None:
        result["csv"] = str(study.csv)
    return result
