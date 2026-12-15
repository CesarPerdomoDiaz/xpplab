"""Data-only interchange between a verified grid and the desktop.

A subprocess handles file parsing so a slow local drive or malformed file
cannot block an interactive frame. The viewer receives no model source.
"""
import csv
import io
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


def snapshot(path):
    from .studies import read_grid

    path = Path(path)
    if not path.is_file() or path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Select an XPP Lab grid JSON file of at most 16 MiB.")
    study = read_grid(path)
    height, width = study.values.shape
    header = ("XPPLAB-STUDY/1", study.fingerprint, study.stop,
              str(width), str(height), *_metadata(study))
    failure = study.record["failed_trial"]
    reason = _message(failure["message"]) if failure else ""
    return "\t".join(header) + "\n" + reason + "\n" + study.to_csv()


def main():
    try:
        if len(sys.argv) != 2:
            raise ValueError("Expected one study path")
        result = snapshot(sys.argv[1])
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        print(_message(exc), file=sys.stderr)
        return 1
    # The CSV is the exact byte stream saved by the viewer on all platforms.
    sys.stdout.buffer.write(result.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
