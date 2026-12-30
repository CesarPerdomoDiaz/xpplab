"""Portable records for the optional least-squares estimator."""

import hashlib
import json
from pathlib import Path
from uuid import uuid4

from .._calibration import PAUSED, _measurements, _write_rows, arguments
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


def _inputs(observations, held_out, options):
    if (not isinstance(options["bounds"], dict) or not isinstance(options["starts"], list)
            or not all(isinstance(start, dict) for start in options["starts"])
            or not isinstance(options["settings"], dict)):
        raise ValueError("supply bounds and settings as objects and starts as a list of objects")
    return _records(observations), _records(held_out)


def checkpoint(workdir, path, observations, held_out, **options):
    """Run the same optimizer with a durable record after every start."""
    from ..calibration import run_calibration

    rows, checks = _inputs(observations, held_out, options)
    return run_calibration(path, rows, held_out=checks, workdir=workdir, **options)


def calibration_result(study, *, write_csv=True):
    """Summarize an archive. Inspect and compare need no original model or CSV."""
    record = study.record
    recipe = record["recipe"]
    attempts = record["attempts"]
    indices = list(range(len(attempts)))
    preview = indices if len(indices) <= 30 else indices[:15] + indices[-15:]
    report = dict(
        model=record["settings"]["model"], study=str(study.path),
        source_sha256=record["source_sha256"], record_sha256=study.fingerprint,
        requested_starts=len(recipe["starts"]), restored=record["restored"],
        counts=study.counts, complete=study.stop == "completed", stop=study.stop,
        can_resume=study.stop in PAUSED, loss=recipe["loss"], known_noise=recipe["known_noise"],
        parameter_order=recipe["parameter_order"],
        attempts=[dict(index=i, **attempts[i]) for i in preview],
        attempts_truncated=len(preview) < len(attempts),
        failed_start_indices=[i for i in indices if not attempts[i]["success"]],
    )
    if record["failure"] is not None:
        report["failure"] = record["failure"]
    fit = study.estimate
    if fit is not None:
        inputs = arguments(recipe)
        report.update(parameters=fit.parameters, identifiability=fit.identifiability,
                      correlation=record["result"]["correlation"], provenance=fit.provenance,
                      **_measurements(fit, inputs["observations"], inputs["held_out"]))
        if fit.uncertainty is not None:
            report["uncertainty"] = fit.uncertainty
        # The public runner has already exported completed predictions.
        if write_csv:
            report["csv"] = str(study.path.with_suffix(".csv"))
    return report


def publish(workdir, path, observations, held_out, **options):
    """Evaluate JSON inputs and publish lossless CSV, JSON and a paired Python file."""
    rows, checks = _inputs(observations, held_out, options)
    if options.get("known_noise") is False:
        del options["known_noise"]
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
