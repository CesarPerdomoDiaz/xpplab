"""Inspect local XPP Lab checkpoints or explicitly extend or replay one trusted study."""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

import numpy as np

from . import __version__, _basin, _calibration, _equilibria, _returns, studies, sweeps
from .basins import read_basins
from .calibration import read_calibration
from .equilibria import read_equilibria
from .recurrence import read_returns


READERS = {studies.FORMAT: studies.read_grid, sweeps._FORMAT: sweeps.read_sweep,
           _basin.FORMAT: read_basins, _returns.FORMAT: read_returns, _calibration.FORMAT: read_calibration,
           _equilibria.FORMAT: read_equilibria}
PATTERNS = ("*-sweep_grid-*.json", "sweep-path-*.json", "basins-*.json", "basin-returns-*.json",
            "calibration-*.json", "equilibria-*.json")
MAX_FILE = 16 * 1024**2
MAX_TOTAL = 64 * 1024**2
MAX_ENTRIES = 2048
MAX_FILES = 128
CODES = {"ok": 0, "unrecoverable": 1, "usage": 2, "unsupported": 3, "unavailable": 3,
         "invalid": 3, "read_limit": 3, "changed": 4, "execution_error": 4, "interrupted": 130}


class _Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Problem("usage", message)


def _arguments(argv):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("path", type=Path, help="Local JSON file or a directory of generated checkpoints")
    mode = parser.add_mutually_exclusive_group()
    for name in ("resume", "replay"):
        mode.add_argument("--" + name, action="store_const", const=name, dest="action",
                          help=f"{name.capitalize()} one trusted study in a new directory")
    parser.add_argument("--trust-model", action="store_true", help="Allow execution of the selected model")
    parser.add_argument("--expect", help="Require this previously inspected study fingerprint")
    parser.add_argument("--output", type=Path, help="Parent for a new output directory")
    parser.add_argument("--limit", type=int,
                        help="Additional trials, basin stages, return cells or optimizer starts on resume")
    parser.add_argument("--observed", type=int,
                        help="Last completed trial index from this interrupted grid or path's progress log")
    args = parser.parse_args(argv)
    if args.action is None:
        if args.trust_model or any(x is not None for x in (args.limit, args.expect, args.output)):
            parser.error("Inspection accepts only a file or directory path")
    elif not args.trust_model:
        parser.error("Execution requires --trust-model and one explicit JSON file")
    if args.expect is not None and not re.fullmatch(r"[a-fA-F0-9]{64}", args.expect):
        parser.error("--expect requires the 64 hexadecimal digits printed as fingerprint")
    if args.limit is not None and (args.action != "resume" or not 1 <= args.limit <= studies.MAX_GRID_RUNS):
        parser.error("--limit requires --resume and an integer from 1 to 400")
    if args.observed is not None and not 0 <= args.observed <= studies.MAX_GRID_RUNS:
        parser.error("--observed requires a completed trial count from 0 to 400")
    args.path = args.path.expanduser().absolute()
    return args


def _plain(path):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise _Problem("unsupported", "Select a regular local file or directory directly, without a link")
    return info


def _read(path, budget):
    if path.suffix.lower() != ".json":
        raise _Problem("unsupported", "A JSON study archive is required")
    info = _plain(path)
    if not stat.S_ISREG(info.st_mode):
        raise _Problem("unsupported", "A regular JSON file is required")
    limit = min(MAX_FILE, budget)
    if info.st_size > limit:
        raise _Problem("read_limit", "The file exceeds the per-file or remaining directory byte limit")
    # Reject a replacement between stat and open. Do not follow symlinks
    # or block on special files on platforms supporting these flags.
    def opener(name, flags):
        return os.open(name, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))

    with open(path, "rb", opener=opener) as stream:
        active = os.fstat(stream.fileno())
        if not stat.S_ISREG(active.st_mode) or not os.path.samestat(info, active):
            raise _Problem("changed", "The checkpoint changed while it was being opened")
        if active.st_size > limit:
            raise _Problem("read_limit", "The file grew beyond the read limit")
        data = stream.read(active.st_size)
        after = os.fstat(stream.fileno())
    return data, len(data) == active.st_size == after.st_size and active.st_mtime_ns == after.st_mtime_ns


def _actions(record, stop):
    """Check only the archive. Model syntax and the actual engine require a trusted action."""
    settings = record["settings"]
    options = settings["options"]
    if record.get("format") == _equilibria.FORMAT and record["replay_issue"]:
        return dict(resume="terminal", replay="unsupported_model")
    if (settings["backend"] != "c" or options.get("DELAY", 0) != 0
            or options.get("METH") == "volterra"):
        return dict(resume="unsupported_model", replay="unsupported_model")
    if stop not in ("budget", "cancelled", "checkpoint"):
        resume = "terminal"
    elif "record_sha256" not in record or "engine_sha256" not in settings:
        resume = "missing_digest"
    elif record["xpplab"] != __version__ or record["numpy"] != np.__version__:
        resume = "different_software"
    else:
        resume = "candidate"
    return dict(resume=resume, replay="candidate")


def _summary(path, record):
    """Reuse the study validators on the exact bytes that passed the read limit."""
    kind = record.get("format") if isinstance(record, dict) else None
    if not isinstance(kind, str) or kind not in READERS:
        raise _Problem("unsupported", "Unknown XPP Lab study format or schema version")
    extra = {}
    restored = None
    if kind == studies.FORMAT:
        s = studies._checked_grid(record, path)
        counts = {key: int((s.status == key).sum()) for key in ("measured", "unresolved", "failed", "unrun")}
        unit, done, total, stop = "trial", s.completed, int(s.values.size), s.stop
        if "execution" in record:
            execution = record["execution"]
            restored = execution["restored"]
            extra["submitted_without_outcome"] = execution["submitted"] - execution["accepted"]
    elif kind == sweeps._FORMAT:
        sweeps._check(record)
        s = sweeps.SweepStudy(record, path)
        counts = s.counts
        unit, done, total, stop = "trial", s.completed, len(s.coordinates), s.stop
        restored = record["restored"]
        extra.update(continue_runs=record["continue_runs"], round_trip=record["round_trip"],
                     verified=record["verified"])
    elif kind == _basin.FORMAT:
        s = _basin.checked_basin(record, path)
        counts = s.counts
        stop = record["stop"]
        unit, done = "stage", len(record["stages"])
        total = 0 if stop == "no_targets" else len(_basin.STAGES)
        extra.update(newton_starts=len(record["search"]), cells_per_stage=s.status.size,
                     equilibrium_evidence=s.equilibrium_evidence, dwell_evidence=s.dwell_evidence)
    elif kind == _equilibria.FORMAT:
        counts = _equilibria.validate(record)
        unit, done = (("root", counts["roots"]) if record["attempts"] is None
                      else ("start", counts["recorded_attempts"]))
        total, stop = done, "completed"
        extra.update(coverage=record["coverage"], method=record["request"]["method"],
                     candidate_note=_equilibria.candidate_note(record),
                     replay_issue=(record["replay_issue"] or "")[:300] or None)
    elif kind == _calibration.FORMAT:
        counts = _calibration.validate(record)
        recipe, result = record["recipe"], record["result"]
        unit, done, stop = "start", len(record["attempts"]), record["stop"]
        total, restored = len(recipe["starts"]), record["restored"]
        extra.update(training_records=len(recipe["observations"]), held_out_records=len(recipe["held_out"]),
                     parameters=len(recipe["parameter_order"]), fit_available=result is not None,
                     resolved_rank=result["identifiability"]["resolved_rank"] if result else None)
        if result and result["uncertainty"] is not None:
            extra["uncertainty_withheld"] = result["uncertainty"]["withheld"]
        if record["failure"]:
            extra["failure_stage"] = record["failure"]["stage"]
    else:
        counts = _returns.validate(record)
        unit, done, stop = "cell", len(record["cells"]), record["stop"]
        total = done + counts["unrun"]
        extra["parent_fingerprint"] = record["basins"]["record_sha256"]

    if kind in (studies.FORMAT, sweeps._FORMAT) and record["failed_trial"]:
        extra["failed_trial"] = record["failed_trial"]["index"]
    settings = record["settings"]
    checked = "record_sha256" in record
    source = record["basins"] if kind == _returns.FORMAT else record
    software = dict(xpplab=record["xpplab"][:80], numpy=record["numpy"][:80],
                    api=settings["api"], engine_sha256=settings.get("engine_sha256"))
    if kind == _calibration.FORMAT:
        software["scipy"] = record["scipy"][:80]
    # Stage counts differ from the basin cell assessments. A failed trial
    # is attempted, whereas a failed return check is already a stored cell.
    unrun = counts.get("unrun", total - done)
    return dict(status="unrecoverable" if stop in ("failed", "no_targets") else "ok",
                path=str(path), format=kind, stop=stop, counts=counts,
                stored=dict(unit=unit, completed=done, total=total, unrun=unrun, restored=restored,
                            unrecorded=None if stop == "checkpoint" else 0),
                actions=_actions(record, stop), source_sha256=source["source_sha256"],
                fingerprint=record["record_sha256"] if checked else studies._digest(record),
                integrity="checked" if checked else "legacy_source_only",
                software=software, **extra)


def _inspect(path, budget):
    data = b""
    try:
        data, stable = _read(path, budget)
        if not stable:
            raise _Problem("changed", "The checkpoint changed while it was being read")
        record = json.loads(data.decode("utf-8"), object_pairs_hook=studies._unique_fields)
        return _summary(path, record), data
    except _Problem as error:
        status, message = error.status, str(error)
    except OSError as error:
        status, message = "unavailable", str(error)
    except (ValueError, AttributeError, LookupError, TypeError, ArithmeticError, RecursionError) as error:
        status, message = "invalid", f"Cannot validate the archive. {error}"
    return dict(status=status, path=str(path), message=message[:300]), data


def _directory(folder):
    """One explicit directory only. Ignore unrelated filenames and temporary files."""
    names, truncated = [], False
    with os.scandir(folder) as entries:
        for index, item in enumerate(entries):
            if index >= MAX_ENTRIES:
                truncated = True
                break
            if any(fnmatch.fnmatchcase(item.name.lower(), pattern) for pattern in PATTERNS):
                if len(names) >= MAX_FILES:
                    truncated = True
                    break
                names.append(item.name)
    results, used = [], 0
    for name in sorted(names):
        summary, data = _inspect(folder / name, MAX_TOTAL - used)
        used += len(data)
        results.append(summary)
        truncated |= summary["status"] == "read_limit"
    status = max((item["status"] for item in results), key=CODES.get, default="ok")
    if truncated:
        status = "read_limit"
    return dict(status=status, path=str(folder), records=results, truncated=truncated, bytes_read=used)


def _observed(summary, observed):
    """Count reported outcomes absent from the file, never treat them as saved evidence."""
    stored = summary["stored"]
    if (stored["unit"] != "trial" or summary["stop"] != "checkpoint"
            or not stored["completed"] <= observed <= stored["total"]):
        raise _Problem("usage", "--observed must be between completed and total on a grid or path checkpoint")
    stored.update(observed=observed, observed_not_saved=observed - stored["completed"])


def _execute(args, summary, data):
    if args.expect is not None and args.expect.lower() != summary["fingerprint"]:
        raise _Problem("changed", "The selected archive differs from the expected fingerprint")
    kind = summary["format"]
    eligibility = summary["actions"][args.action]
    if eligibility != "candidate":
        return dict(status="unsupported" if eligibility == "unsupported_model" else "unrecoverable",
                    original=summary, reason=eligibility,
                    message="This action is unavailable for the selected study")
    controls = {}
    if args.limit is not None:
        if kind == _basin.FORMAT and args.limit > len(_basin.STAGES):
            raise _Problem("usage", "Basin --limit counts additional stages, from 1 to 3")
        option = {_basin.FORMAT: "max_stages", _returns.FORMAT: "max_cells",
                  _calibration.FORMAT: "max_starts"}.get(kind, "max_trials")
        controls[option] = args.limit

    base = args.path.parent if args.output is None else args.output.expanduser().absolute()
    base.mkdir(parents=True, exist_ok=True)
    if not stat.S_ISDIR(_plain(base).st_mode):
        raise _Problem("unavailable", "Select an output directory")
    # A private copy ensures the public resume/replay APIs re-read the
    # checked bytes even if a live job has already advanced the original.
    with tempfile.TemporaryDirectory(prefix="xpplab-source-") as directory:
        snapshot = Path(directory) / "study.json"
        with snapshot.open("xb") as stream:
            stream.write(data)
        original = READERS[kind](snapshot)
        output = Path(tempfile.mkdtemp(prefix=f"xpplab-{args.action}-", dir=base))
        event = dict(event="started", action=args.action, output=str(output),
                     fingerprint=summary["fingerprint"])
        print(json.dumps(event), file=sys.stderr, flush=True)
        try:
            if args.action == "resume":
                result = original.resume(workdir=output, **controls)
            else:
                result = original.replay(workdir=output)
            saved = _summary(result.path, result.record)
            restored = summary["stored"]["completed"] if args.action == "resume" else 0
            return dict(status=saved["status"], original=summary, result=saved, output=str(output),
                        restored=restored, comparison=original.compare(result))
        except KeyboardInterrupt:
            return dict(status="interrupted", original=summary, output=str(output),
                        message="Inspect the output directory for the latest durable checkpoint")
        except Exception as error:
            status = ("unrecoverable" if isinstance(error, ValueError)
                      else "unsupported" if isinstance(error, ImportError) else "execution_error")
            return dict(status=status, original=summary, output=str(output),
                        error=type(error).__name__, message=str(error)[:500])


def main(argv=None):
    """Print a JSON report. Model execution always needs an explicit action and trust flag."""
    action = "inspect"
    try:
        args = _arguments(argv)
        action = args.action or action
        if stat.S_ISDIR(_plain(args.path).st_mode):
            if args.action is not None:
                raise _Problem("usage", "Select a single trusted study file to execute")
            if args.observed is not None:
                raise _Problem("usage", "--observed requires one interrupted study file")
            report = _directory(args.path)
        else:
            report, data = _inspect(args.path, MAX_FILE)
            if "format" in report:
                if args.observed is not None:
                    _observed(report, args.observed)
                if args.action is not None:
                    report = _execute(args, report, data)
    except _Problem as error:
        report = dict(status=error.status, message=str(error))
    except (OSError, RuntimeError) as error:
        report = dict(status="unavailable", message=str(error))
    except KeyboardInterrupt:
        report = dict(status="interrupted")
    report.update(action=action)
    print(json.dumps(report, allow_nan=False, sort_keys=True))
    return CODES[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
