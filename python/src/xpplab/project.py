"""Portable single-run XPP Lab projects.

Use save_run and check_run only on trusted local models. Both replay a
private copy against the supplied trajectory. Reading or exporting a project
never loads its model. Hashes detect corruption and do not authenticate the
source of a model. Only replay projects you would run as ordinary ODE files.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
import platform
import re
import tempfile

import numpy as np

from . import __version__, _project_archive as archive
from ._engine import API_VERSION
from .model import Model, Trajectory, METHODS, OPTIONS, _METHOD_BY_INDEX, _option_key
from .studies import _number, _successful_trial
from .verification import sampled_difference

__all__ = ["Project", "save_run", "check_run", "read_project"]

_GROUPS = ("parameters", "initial_conditions", "options")
_METHODS = ("euler", "modeuler", "rungekutta")
_NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9]{0,62}")
_SHA = re.compile(r"[a-f0-9]{64}")


def _names(names):
    if (not all(isinstance(n, str) and _NAME.fullmatch(n) for n in names)
            or len(set(n.upper() for n in names)) != len(names)):
        raise ValueError("Expected distinct, plain model identifiers")


def _settings(model):
    return {k: dict(getattr(model, k)) for k in _GROUPS}


def _overrides(model, settings):
    if not isinstance(settings, dict) or not all(isinstance(k, str) for k in settings):
        raise ValueError("Expected a mapping of model settings")
    numbers = {k: {name.upper(): name for name in getattr(model, k)} for k in _GROUPS[:2]}
    result = {k: {} for k in _GROUPS}
    if set(settings).issubset(_GROUPS) and all(isinstance(v, dict) for v in settings.values()):
        groups = settings
    else:
        groups = {k: {} for k in _GROUPS}
        for key, value in settings.items():
            name = key.strip().upper()
            group = next((k for k in numbers if name in numbers[k]), "options")
            groups[group][key] = value

    for group, values in groups.items():
        for key, value in values.items():
            if not isinstance(key, str):
                raise ValueError("Expected a model setting name")
            name = key.strip().upper()
            if group == "options":
                name = _option_key(name)
                if name not in OPTIONS:
                    raise ValueError(f"Unknown option {name!r}")
            else:
                name = numbers[group].get(name)
                if name is None:
                    raise ValueError(f"Unknown {group} entry {key!r}")
            if name in result[group]:
                raise ValueError(f"Duplicate {group} entry {name!r}")
            if group == "options" and name == "METH":
                if _number(value) and value in (1, 2, 3):
                    value = _METHOD_BY_INDEX[int(value)]
                if isinstance(value, str):
                    value = next((m for m in _METHODS if METHODS[m] == METHODS.get(value.lower())), None)
                if value not in _METHODS:
                    raise ValueError("Use Euler, modified Euler or RK4")
            elif not _number(value):
                raise ValueError(f"Expected a finite value for {name}")
            result[group][name] = value
    return result


def _profile(settings, columns):
    if not isinstance(settings, dict) or set(settings) != set(_GROUPS):
        raise ValueError("Invalid project settings")
    for group in _GROUPS:
        values = settings[group]
        if not isinstance(values, dict):
            raise ValueError("Malformed project settings")
        _names(values)
        if any(not _number(v) for n, v in values.items() if not (group == "options" and n == "METH")):
            raise ValueError("Invalid numeric setting")
    opts = settings["options"]
    if (set(opts) != set(OPTIONS) or opts["METH"] not in _METHODS or opts["TOTAL"] <= 0
            or opts["DT"] <= 0 or opts["POIMAP"] or opts["DELAY"] or opts["DDEHIST"]
            or not 1 <= opts["NOUT"] <= 2_000_000 or int(opts["NOUT"]) != opts["NOUT"]):
        raise ValueError("Use a forward ordinary ODE with Euler, modified Euler or RK4 and time output")
    states = settings["initial_conditions"]
    if not isinstance(columns, list) or not 2 <= len(columns) <= 4096:
        raise ValueError("Expected time and state columns")
    _names(columns)
    if columns[0] != "T" or not states or set(columns[1:1 + len(states)]) != set(states):
        raise ValueError("Trajectory columns do not match model states")
    steps = opts["TOTAL"] / opts["DT"]
    if steps > 2_000_000 or (int(steps / opts["NOUT"]) + 1) * len(columns) > archive.MAX_CELLS:
        raise ValueError("Project limit is 2 million steps and 1 million stored values")


def _completed(run, settings):
    d = run.diagnostics
    if (not isinstance(d, dict) or d.get("status") != "completed" or len(run.segment_diagnostics) != 1
            or d.get("backend") != "native" or d.get("error_control") != "none"
            or d.get("history_required") is not False or d.get("samples") != len(run)
            or not isinstance(d.get("engine_version"), str) or not d["engine_version"]):
        raise ValueError("Expected one completed, deterministic native run with full diagnostics")
    _successful_trial(d, dict(settings, api=API_VERSION))
    # XPPAUT stores its output in binary32 before copying it into Python.
    with np.errstate(over="ignore"):
        end = float(np.float32(d["requested_end_time"]))
        if (len(run) < 2 or not np.isfinite(run.to_numpy()).all() or np.any(np.diff(run.t) <= 0)
                or d["last_sample_time"] != run.t[-1] or run.t[-1] != end
                or float(np.float32(d["solver_time"])) != end):
            raise ValueError("Require finite increasing samples through the requested endpoint. "
                             "Choose TOTAL divisible by DT times NOUT.")


def _exact(run, expected, settings):
    _completed(expected, settings)
    if (run.columns != expected.columns or run.diagnostics != expected.diagnostics
            or not np.array_equal(run.to_numpy(), expected.to_numpy())
            or expected.params is not None and expected.params != settings["parameters"]):
        raise ValueError("Replay differs from the original trajectory or diagnostics. "
                         "Check model inputs and settings, then run again.")


def _simulate(directory, settings, engine_library=None):
    with Model(directory / archive.MODEL, engine_library=engine_library) as model:
        if model.flags:
            raise ValueError("Models with events cannot be checked as ordinary ODEs")
        requested = _overrides(model, settings)
        for group in _GROUPS[:2]:
            getattr(model, group).update(requested[group])
        # Check the requested run budget first. Re-read all controls after
        # applying them because a method change can reset DT and NOUT.
        planned = _settings(model)
        planned["options"].update(requested["options"])
        _profile(planned, model.columns)
        model.set_options(**requested["options"])
        used = _settings(model)
        _profile(used, model.columns)
        for group in _GROUPS:
            if any(used[group][k] != v for k, v in requested[group].items()):
                raise ValueError(f"Some {group} settings did not take effect")
        run = model.run()
        _completed(run, used)
        versions = {"xpplab": __version__, "python": platform.python_version(),
                    "system": platform.system(), "api": model._engine.api_version,
                    "engine_sha256": archive.digest(model._engine._path.read_bytes())}
        return run, used, versions


def _prepare(model, settings, trajectory, sha256):
    if not isinstance(trajectory, Trajectory) or len(trajectory) * len(trajectory.columns) > archive.MAX_CELLS:
        raise ValueError("Expected one trajectory of at most 1 million values")
    if isinstance(model, Model):
        if model._options:
            raise ValueError("Open the model without external startup options")
        path, directory, library = model.path, model._engine.cwd, model._engine_library
        if settings is None:
            settings = _settings(model)
    else:
        path = Path(model).absolute()
        directory, library = path.parent, None
    files = archive.collect(path, directory, sha256)
    with tempfile.TemporaryDirectory() as work:
        archive.write_files(Path(work), files)
        run, used, versions = _simulate(Path(work), settings, library)
        _exact(run, trajectory, used)
    return files, run, used, versions, library


def save_run(path, model, settings, trajectory, *, sha256=None):
    """Check a trusted local run and create a new .xpplab archive.

    Pass an ODE file and a dict of overrides as for Model.set, or a dict
    grouped into parameters, initial_conditions and options. For a live Model
    pass None for settings to capture its current controls. Supplying the
    SHA-256 of the original model bytes also detects source edits at save.
    The returned Project contains no absolute source paths.
    """
    path = Path(path)
    if path.suffix.lower() != ".xpplab":
        raise ValueError("Choose a filename ending in .xpplab")
    if path.exists():
        raise FileExistsError("Choose a new project filename")
    files, run, used, versions, _ = _prepare(model, settings, trajectory, sha256)
    with tempfile.TemporaryDirectory() as work:
        csv = Path(work) / archive.CSV
        run.to_csv(csv)
        files[archive.CSV] = csv.read_bytes()
    record = dict(settings=used, columns=run.columns, diagnostics=run.diagnostics, versions=versions)
    archive.pack(path, record, files)
    return read_project(path)


def check_run(model, settings, trajectory, *, sha256=None):
    """Replay trusted inputs, halve DT and double NOUT on the same output grid.

    Report the largest absolute change over every state at every stored
    time. This is a sensitivity check, not an error bound or convergence test.
    The supplied model and trajectory are left untouched.
    """
    files, run, used, _, library = _prepare(model, settings, trajectory, sha256)
    opts = used["options"]
    refined = dict(used, options=dict(opts, DT=opts["DT"] / 2, NOUT=opts["NOUT"] * 2))
    with tempfile.TemporaryDirectory() as work:
        archive.write_files(Path(work), files)
        fine, settings2, _ = _simulate(Path(work), refined, library)
    if (settings2 != refined or run.columns != fine.columns or not np.array_equal(run.t, fine.t)):
        raise ValueError("Half-step run did not reproduce the full output grid and controls")
    result = dict(samples=len(run), states=len(used["initial_conditions"]), max_abs=-1.0,
                  dt=opts["DT"], half_dt=opts["DT"] / 2, nout=int(opts["NOUT"]))
    for name in run.columns[1:1 + result["states"]]:
        change = np.abs(sampled_difference(run, fine, name, run.t))
        i = int(change.argmax())
        if change[i] > result["max_abs"]:
            result.update(column=name, time=float(run.t[i]), max_abs=float(change[i]))
    return result


def _decode_run(record, csv):
    columns, d = record["columns"], record["diagnostics"]
    rows = d.get("samples") if isinstance(d, dict) else None
    data = BytesIO(csv)
    header = (",".join(columns) + "\n").encode("ascii")
    if (type(rows) is not int or rows < 2 or rows * len(columns) > archive.MAX_CELLS
            or data.readline(len(header) + 1) != header):
        raise ValueError("Invalid project CSV header or sample count")
    matrix = np.empty((rows, len(columns)))
    for row in matrix:
        line = data.readline(28 * len(columns))
        cells = line.rstrip(b"\n").split(b",")
        if (not line.endswith(b"\n") or len(cells) != len(columns)
                or not all(re.fullmatch(rb"-?\d+(?:\.\d+)?(?:e[+-]?\d+)?", cell) for cell in cells)):
            raise ValueError("Expected a rectangular numeric trajectory")
        row[:] = cells
    if data.read(1):
        raise ValueError("Unexpected extra trajectory samples")
    run = Trajectory(dict(zip(columns, matrix.T)), diagnostics=d)
    run.params = dict(record["settings"]["parameters"])
    _completed(run, record["settings"])
    return run


@dataclass(frozen=True)
class Project:
    """Validated project returned by read_project. Data views are independent."""

    _metadata: bytes = field(repr=False)
    _members: tuple = field(repr=False)

    @property
    def manifest(self):
        return archive.decode(self._metadata)

    @property
    def csv(self):
        return dict(self._members)[archive.CSV]

    @property
    def trajectory(self):
        """Read a fresh copy of the archived samples without running a model."""
        return _decode_run(self.manifest, self.csv)

    def export(self, directory):
        """Export the checked files to a new directory without executing them."""
        directory = Path(directory)
        directory.mkdir(mode=0o700)
        archive.write_files(directory, {**dict(self._members), archive.MANIFEST: self._metadata})
        return directory

    def verify(self, model, settings, trajectory, *, sha256=None):
        """Check a trusted local run against this project without executing archive inputs."""
        files, run, used, _, _ = _prepare(model, settings, trajectory, sha256)
        if (used != self.manifest["settings"]
                or {**files, archive.CSV: self.csv} != dict(self._members)):
            raise ValueError("Archived model inputs or settings differ from the local run")
        _exact(run, self.trajectory, used)
        return self

    def replay(self, *, trusted=False):
        """Execute trusted inputs. Require identical settings, samples and diagnostics."""
        if trusted is not True:
            raise ValueError("Replay executes model code. Use trusted=True only for trusted projects.")
        expected = self.trajectory
        settings = self.manifest["settings"]
        sources = dict(self._members)
        del sources[archive.CSV]
        with tempfile.TemporaryDirectory() as work:
            archive.write_files(Path(work), sources)
            run, used, _ = _simulate(Path(work), settings)
        if settings != used:
            raise ValueError("Replay settings differ from the project")
        _exact(run, expected, settings)
        return run


def read_project(path):
    """Validate a project and all its checksums without executing its model."""
    record, files = archive.unpack(path)
    try:
        if set(record) != {"format", "sha256", "fingerprint", "columns", "diagnostics", "settings", "versions"}:
            raise ValueError("Unknown or missing project fields")
        versions = record["versions"]
        if (not isinstance(versions, dict)
                or set(versions) != {"xpplab", "python", "api", "system", "engine_sha256"}
                or type(versions["api"]) is not int or versions["api"] < 36
                or not _SHA.fullmatch(versions["engine_sha256"])
                or not all(re.fullmatch(r"[a-zA-Z0-9._+()-]{1,63}", versions[k])
                           for k in ("xpplab", "python", "system"))):
            raise ValueError("Invalid project versions")
        _profile(record["settings"], record["columns"])
        _decode_run(record, files[archive.CSV])
    except (TypeError, KeyError, OverflowError) as exc:
        raise ValueError("Invalid project metadata") from exc
    return Project(archive.canonical(record), tuple(files.items()))


def _request(path):
    """Only trusted, local desktop commands may supply a model to execute."""
    data = archive.decode(archive.read_bytes(Path(path)))
    if set(data) != {"model", "sha256", "settings", "diagnostics", "names", "columns"}:
        raise ValueError("Incomplete desktop run")
    model, sha = Path(data["model"]), data["sha256"]
    if not model.is_absolute() or not _SHA.fullmatch(sha):
        raise ValueError("Expected the original model path and SHA-256")
    names, columns = data["names"], data["columns"]
    if (not isinstance(names, list) or not 2 <= len(names) <= 4096 or names[0] != "T"
            or not isinstance(columns, list) or len(columns) != len(names)):
        raise ValueError("Expected time and state columns")
    _names(names)
    if (not all(isinstance(c, list) and len(c) == len(columns[0]) for c in columns)
            or len(columns[0]) * len(names) > archive.MAX_CELLS
            or not all(_number(v) for c in columns for v in c)):
        raise ValueError("Expected equal-length finite numeric columns, up to 1 million values")
    run = Trajectory({k: np.asarray(c, dtype=float) for k, c in zip(names, columns)},
                     diagnostics=data["diagnostics"])
    return model, data["settings"], run, sha


def _summary(project):
    manifest = project.manifest
    d, hashes = manifest["diagnostics"], manifest["sha256"]
    versions, settings = manifest["versions"], manifest["settings"]

    def values(group):
        return "  ".join(f"{k}={v:.10g}" for k, v in settings[group].items()) or "(none)"

    return (f"{manifest['format']} | {len(hashes) - 1} model file(s) | checksums verified\n"
            f"{d['method']}  DT={d['dt']:g}  NOUT={d['nout']}  samples={d['samples']}  "
            f"start={d['start_time']:g}  end={d['last_sample_time']:g}\n"
            f"Model SHA-256 {hashes[archive.MODEL]}\nProject SHA-256 {manifest['fingerprint']}\n"
            f"XPP Lab {versions['xpplab']} | engine API {versions['api']}\n"
            f"Parameters: {values('parameters')}\nInitial conditions: {values('initial_conditions')}\n"
            f"Columns: {', '.join(manifest['columns'])}")


def _message(args):
    if args.command.startswith("desktop-"):
        model, settings, run, sha = _request(args.request)
        if args.command == "desktop-save":
            saved = save_run(args.project, model, settings, run, sha256=sha)
            return "Saved. Exact replay of the trusted local run.\n" + _summary(saved)
        result = check_run(model, settings, run, sha256=sha)
        count = result["states"] * result["samples"]
        return ("Exact replay. Half-step DT={half_dt:g} (original DT={dt:g}), "
                "doubled NOUT.\nCompared {count} values ({states} states at {samples} identical stored times).\n"
                "Largest absolute difference {max_abs:.10g} in {column} at t={time:.10g}.\n"
                "This checks step sensitivity. It cannot certify accuracy.").format(count=count, **result)
    project = read_project(args.project)
    if args.command == "export":
        project.export(args.directory)
        label = "Exported to a new directory. No model executed."
    elif args.command == "replay":
        project.replay(trusted=args.trusted)
        label = "Exact replay of the trusted project."
    else:
        label = "Read-only inspection. No model executed. Checksums do not prove trust."
    return label + "\n" + _summary(project)


def main(argv=None):
    """Command line for project inspection, export, trusted replay and the desktop."""
    parser = argparse.ArgumentParser(prog="python -m xpplab.project", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("inspect", "export", "replay", "desktop-check", "desktop-save"):
        sub = commands.add_parser(command)
        if command.startswith("desktop-"):
            sub.add_argument("request", help="trusted local desktop request, executes its model")
        if command != "desktop-check":
            sub.add_argument("project")
        if command == "export":
            sub.add_argument("directory")
        elif command == "replay":
            sub.add_argument("--trusted", action="store_true", help="execute a project you trust")
    args = parser.parse_args(argv)
    try:
        message = _message(args)
        code = 0
    except Exception as exc:
        message, code = f"Project error: {exc}", 1
    print(re.sub(r"[^\x20-\x7e\n]", "?", message)[:2980])
    return code


if __name__ == "__main__":
    raise SystemExit(main())
