"""Portable records for the optional least-squares estimator."""

import csv
import hashlib
import json
from pathlib import Path
from uuid import uuid4

import numpy as np

from ..identification import Observation, estimate_parameters
from ..studies import _save_grid


def _records(rows):
    if not isinstance(rows, list):
        raise ValueError("supply a list of observation records")
    records = []
    for row in rows:
        if (not isinstance(row, dict)
                or not {"times", "values"} <= row.keys() <= {"times", "values", "initial", "sigma"}
                or not isinstance(row["times"], list)
                or not all(isinstance(row.get(k, {}), dict) for k in ("values", "initial", "sigma"))):
            raise ValueError("each observation needs times and values, with optional initial and sigma")
        records.append(Observation(**row))
    return records


def _write_rows(path, fit, observations, held_out):
    """Write all measurements and the exact training Jacobian column order."""
    names = fit.identifiability["parameter_order"]
    summary = {}
    with path.open("x", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["set", "record", "state", "time", "measured", "sigma",
                         "prediction", "standardized_residual"] + ["weighted_d_" + p for p in names])
        for group, records, predictions in (("training", observations, fit.predictions),
                                            ("held_out", held_out, fit.held_out)):
            errors = []
            offset = 0
            for index, (record, predicted) in enumerate(zip(records, predictions)):
                for name, measured in record.values.items():
                    curve = predicted[name]
                    sigma = np.broadcast_to(np.asarray(record.sigma.get(name, 1.), dtype=float), curve.shape)
                    err = (curve - np.asarray(measured, dtype=float)) / sigma
                    errors.append(err)
                    for i, t in enumerate(record.times):
                        jac = (fit.weighted_jacobian[offset + i].tolist()
                               if group == "training" else [""] * len(names))
                        writer.writerow([group, index, name, t, measured[i], sigma[i],
                                         curve[i], err[i], *jac])
                    offset += len(curve)
            rms = None
            if errors:
                vector = np.concatenate(errors)
                scale = float(np.max(np.abs(vector)))
                rms = scale * float(np.sqrt(np.mean((vector / scale)**2))) if scale else 0.
            summary[group] = dict(records=len(records), measurements=offset, standardized_rms=rms)
    return summary


def _code(location, digest):
    return f'''# Requires xpplab and scipy. Only replay model files you trust.
import hashlib
import json
from pathlib import Path
import tempfile
from xpplab.identification import Observation, estimate_parameters

payload = {location}.read_bytes()
if hashlib.sha256(payload).hexdigest() != {digest!r}:
    raise ValueError("Estimation record has changed.")
record = json.loads(payload)
with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "model.ode"
    path.write_bytes(record["source_latin1"].encode("latin-1"))
    fit = estimate_parameters(
        path, [Observation(**row) for row in record["observations"]],
        held_out=[Observation(**row) for row in record["held_out"]],
        **record["options"])
saved = record["result"]
comparison = {{
    "same_provenance": fit.provenance == saved["provenance"],
    "same_start_outcomes": ([row["success"] for row in fit.attempts] ==
                            [row["success"] for row in saved["attempts"]]),
    "parameter_change": {{k: v - saved["parameters"][k] for k, v in fit.parameters.items()}},
    "resolved_rank": [saved["identifiability"]["resolved_rank"],
                      fit.identifiability["resolved_rank"]],
}}
if "uncertainty" in saved:
    earlier, current = saved["uncertainty"], fit.uncertainty
    comparison["covariance_withheld"] = [earlier["withheld"], current["withheld"]]
    if earlier["standard_errors"] is not None and current["standard_errors"] is not None:
        comparison["standard_error_change"] = {{
            k: v - earlier["standard_errors"][k] for k, v in current["standard_errors"].items()
        }}
'''


def publish(workdir, path, observations, held_out, **options):
    """Evaluate JSON inputs and publish lossless CSV, JSON and a paired Python file."""
    if (not isinstance(options["bounds"], dict) or not isinstance(options["starts"], list)
            or not all(isinstance(start, dict) for start in options["starts"])
            or not isinstance(options["settings"], dict)):
        raise ValueError("supply bounds and settings as objects and starts as a list of objects")
    if options.get("known_noise") is False:
        del options["known_noise"]
    rows = _records(observations)
    checks = _records(held_out)
    payload = path.read_bytes()
    record = dict(format="xpplab-estimate-v1", source_latin1=payload.decode("latin-1"),
                  observations=observations, held_out=held_out, options=options)
    json.dumps(record, allow_nan=False)
    fit = estimate_parameters(path, rows, held_out=checks, **options)
    if fit.provenance["source_sha256"] != hashlib.sha256(payload).hexdigest():
        raise ValueError("the model changed during estimation")
    folder = Path(workdir)
    stem = "estimate-" + uuid4().hex
    archive = folder / (stem + ".json")
    table = archive.with_suffix(".csv")
    script = archive.with_suffix(".py")
    result = dict(
        parameters=fit.parameters, attempts=fit.attempts, identifiability=fit.identifiability,
        correlation=None if fit.correlation is None else fit.correlation.tolist(),
        provenance=fit.provenance, **_write_rows(table, fit, rows, checks),
    )
    if fit.uncertainty is not None:
        result["uncertainty"] = fit.uncertainty
    record.update(result=result, csv_sha256=hashlib.sha256(table.read_bytes()).hexdigest())
    _save_grid(archive, record)
    # Pin the *bytes*, including parameter and state order, in both scripts.
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    code = _code(f"Path(__file__).with_name({archive.name!r})", digest)
    script.write_text(code + "print(json.dumps(comparison, indent=2))\n", encoding="utf-8")
    return dict(result, model=path.name, csv=str(table), study=str(archive), script=str(script),
                python=_code(f"Path({archive.as_posix()!r})", digest),
                note="Local ranks depend on the experiment, weights and parameter ranges. "
                     "Check alternative starts and step refinement before interpreting a fit.")
