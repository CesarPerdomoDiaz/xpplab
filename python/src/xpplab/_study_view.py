"""Data-only interchange between a verified study and the desktop.

A subprocess handles file parsing so a slow local drive or malformed file
cannot block an interactive frame. The viewer receives no model source.
"""
import csv
import io
import json
import re
import sys
from pathlib import Path


def _label(name):
    """Keep control characters and delimiters out of display labels."""
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9'.\[\]]{0,62}", name):
        raise ValueError(f"Unsupported study column name {name[:64]!r}")
    return name


def _metadata(study):
    x, y = study.record["axes"]
    return (_label(x["name"]), _label(y["name"]), study.record["measure"],
            _label(study.record["variable"]), format(study.record["transient"], ".17g"))


def render_csv(study):
    """Write all cells in trial order. Empty numbers always carry a reason."""
    x_name, y_name, measure, variable, transient = _metadata(study)
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(("row", "column", f"x({x_name})", f"y({y_name})",
                     "status", f"{measure}({variable})", "transient"))
    x, y = study.record["axes"]
    for row, y_value in enumerate(y["values"]):
        for col, x_value in enumerate(x["values"]):
            state = study.status[row, col]
            value = format(study.values[row, col], ".17g") if state == "measured" else ""
            writer.writerow((row + 1, col + 1, format(x_value, ".17g"),
                             format(y_value, ".17g"), state, value, transient))
    return output.getvalue()


def _message(message):
    printable = "".join(c if c.isprintable() else " " for c in str(message))
    return " ".join(printable.split())[:300]


def _basin_snapshot(study):
    """Emit bounded display rows, then the original long-form basin CSV."""
    record = study.record
    x, y = record["axes"]
    recipe, stages = record["recipe"], record["stages"]
    sinks = [row for row in record["search"] if row["status"] == "sink"]
    evidence = study.dwell_evidence
    roots = study.equilibrium_evidence
    header = ("XPPLAB-BASIN/1", study.fingerprint, study.stop,
              str(len(x["values"])), str(len(y["values"])), _label(x["name"]), _label(y["name"]),
              str(len(stages)), str(len(sinks)), format(recipe["dwell"], ".17g"))
    summary = (f"Radii {recipe['radii'][0]:.9g}, {recipe['radii'][1]:.9g}. "
               f"Sampled windows checked: {evidence['checked']}. "
               f"Legacy windows without bounds: {evidence['unavailable']}. "
               f"Newton stability checks resolved {roots['search']['resolved']}, "
               f"unresolved {roots['search']['unresolved']}, unavailable {roots['search']['unavailable']}. "
               f"Stage target checks unavailable {roots['stages']['unavailable']}.")
    rows = ["\t".join(header), summary]
    for sink in sinks:
        values = [*sink["state"], max(pair[0] for pair in sink["eigenvalues"])]
        rows.append("\t".join(format(v, ".17g") for v in values))

    def flag(checked, changed, i):
        if not checked.flat[i]:
            return "-"
        return "1" if changed.flat[i] else "0"

    def stage_text(stage, i):
        cell = stage["cells"][i]
        if cell["status"] != "completed":
            return cell["status"]
        label = f"sink {cell['label']}" if cell["label"] else "no match"
        dwell = cell.get("dwell")
        window = (f"{dwell['samples']} samples from t={dwell['first_time']:.9g}" if dwell
                  else "window unavailable")
        return f"{label} at t={cell['time']:.9g}, {window}"

    for i, status in enumerate(study.status.flat):
        r, c = divmod(i, len(x["values"]))
        parts = [format(x["values"][c], ".17g"), format(y["values"][r], ".17g"), status,
                 str(study.labels.flat[i]) if status == "consistent" else "",
                 flag(study.step_checked, study.step_changed, i),
                 flag(study.horizon_checked, study.horizon_changed, i)]
        parts += [stage_text(stage, i) for stage in stages]
        rows.append("\t".join(parts + [""] * (3 - len(stages))))
    return "\n".join(rows) + "\n" + study.to_csv()


def _read(path):
    """Read the selected file once. Parse only bounded, validated data."""
    from . import _basin, studies

    path = Path(path)
    limit = 16 * 1024 * 1024
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError("Select an XPP Lab grid or basin JSON file of at most 16 MiB.")
    with path.open("rb") as stream:
        raw = stream.read(limit+1)
    if len(raw) > limit:
        raise ValueError("The study exceeds 16 MiB.")
    try:
        record = json.loads(raw.decode("utf-8"), object_pairs_hook=studies._unique_fields)
        if isinstance(record, dict) and record.get("format") == _basin.FORMAT:
            return _basin.checked_basin(record, path)
        return studies._checked_grid(record, path)
    except (AttributeError, IndexError, KeyError, TypeError) as error:
        raise ValueError("Malformed study archive") from error


def _comparison_snapshot(first, second):
    from .studies import compare_cells
    from .basins import BasinStudy

    table = compare_cells(first, second)
    basin = isinstance(first, BasinStudy)
    summary = table.summary
    x, y = first.record["axes"]
    value = "sink label" if basin else f"{first.record['measure']}({_label(first.record['variable'])})"
    header = ("XPPLAB-COMPARE/1", second.fingerprint, second.stop,
              str(len(x["values"])), str(len(y["values"])), _label(x["name"]), _label(y["name"]),
              "basin" if basin else "grid", value, first.fingerprint)
    changes = []
    if not summary["same_source"]:
        changes.append("model source")
    if basin:
        if not summary["same_inputs"]:
            changes.append("inputs")
        if not summary["same_software"]:
            changes.append("software")
        if not summary["same_targets"]:
            changes.append("ordered sinks (labels not comparable)")
    else:
        changes += summary["changed_settings"] + summary["changed_software"]
    inputs = ", ".join(changes) if changes else "none"
    results = "match" if summary["same_results"] else "differ"
    message = f"Changed inputs or software: {inputs}. Results including diagnostics: {results}."
    if not basin and summary["max_abs_difference"] is not None:
        message += f" Maximum absolute difference: {summary['max_abs_difference']:.9g}."
    lines = ["\t".join(header), message]

    def show(status, measure):
        if measure is None:
            return status
        return f"sink {measure}" if basin else format(measure, ".17g")

    for _, _, u, v, state_a, state_b, a, b, relation, delta in table.rows:
        lines.append("\t".join((format(u, ".17g"), format(v, ".17g"), relation,
                                show(state_a, a), show(state_b, b),
                                "" if delta is None else format(delta, ".17g"))))
    return "\n".join(lines) + "\n" + table.to_csv()


def snapshot(path, original=None, fingerprint=None):
    """Export a grid, a basin or a comparison without reading a moving reference."""
    from .basins import BasinStudy
    if original is not None:
        first = _read(original)
        if first.fingerprint != fingerprint:
            raise ValueError("The first study changed on disk. Reopen it before comparing.")
        return _comparison_snapshot(first, _read(path))
    study = _read(path)
    if isinstance(study, BasinStudy):
        return _basin_snapshot(study)
    height, width = study.values.shape
    header = ("XPPLAB-STUDY/1", study.fingerprint, study.stop,
              str(width), str(height), *_metadata(study))
    failure = study.record["failed_trial"]
    reason = _message(failure["message"]) if failure else ""
    return "\t".join(header) + "\n" + reason + "\n" + study.to_csv()


def main():
    try:
        if len(sys.argv) not in (2, 4):
            raise ValueError("Expected a study path and optionally a reference path and fingerprint")
        result = snapshot(*sys.argv[1:])
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        print(_message(exc), file=sys.stderr)
        return 1
    # The CSV is the exact byte stream saved by the viewer on all platforms.
    sys.stdout.buffer.write(result.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
