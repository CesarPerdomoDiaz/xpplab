"""List installed toolboxes or run a versioned analysis from the command line."""

import argparse
import csv
import json
from pathlib import Path
import struct
import sys

import numpy as np

from . import Model, Trajectory, __version__
from ._toolboxes import discover


class _StoredRun:
    def __init__(self, trajectory):
        self.trajectory = trajectory

    def last_run(self):
        return self.trajectory


def _select(identifier, distribution=None, version=None):
    candidates = [tool for tool in discover() if tool.identifier == identifier]
    if len(candidates) != 1:
        raise ValueError(f"expected one installed toolbox {identifier!r}, found {len(candidates)}")
    tool = candidates[0]
    if tool.diagnostic:
        raise ValueError(tool.diagnostic)
    if distribution is not None and (tool.distribution, tool.version) != (distribution, version):
        raise ValueError(f"requires {distribution}=={version}, found {tool.distribution}=={tool.version}")
    return tool


def _values(tool, arguments):
    declared = dict(tool.inputs)
    values = {}
    for argument in arguments:
        name, sep, text = argument.partition("=")
        if not sep or name not in declared or name in values:
            raise ValueError(f"unknown or duplicate toolbox argument {argument!r}")
        if declared[name] == "column":
            values[name] = text
        else:
            try:
                values[name] = json.loads(text)
            except ValueError as error:
                raise ValueError(f"{name} requires a {declared[name]}") from error
    return values


def apply(model, *, identifier, distribution, version, xpplab_version, arguments):
    """Reproduce a desktop or CLI analysis with the recorded package versions."""
    if xpplab_version != __version__:
        raise ValueError(f"requires XPP Lab {xpplab_version}, found {__version__}")
    tool = _select(identifier, distribution, version)
    data = _StoredRun(model.last_run()) if tool.trajectory_only else model
    return tool.run(data, **_values(tool, arguments))


def load_trajectory(path):
    """Load an exported trajectory for a trajectory-only toolbox."""
    path = Path(path)
    with path.open(encoding="utf-8", newline="") as stream:
        names = next(csv.reader(stream))
        data = np.loadtxt(stream, delimiter=",", ndmin=2)
    if data.shape[1] != len(names) or not len(data):
        raise ValueError("invalid or empty stored trajectory")
    return _StoredRun(Trajectory(dict(zip(names, data.T))))


def _native_table(table, path):
    # Private, same-machine format. Column-major binary64 keeps every bit
    # of the table while the desktop checks its shape and all read lengths.
    names = [name.encode("utf-8") for name in table.columns]
    if not 2 <= len(names) <= 256 or any(len(name) >= 64 for name in names):
        raise ValueError("desktop charts take 2–256 columns with names under 64 bytes")
    if len(table) == 0:
        raise ValueError("the toolbox returned an empty table")
    with path.open("wb") as stream:
        stream.write(struct.pack("=II", len(table), len(names)))
        for name in names:
            stream.write(name.ljust(64, b"\0"))
        for name in table.columns:
            stream.write(np.asarray(table[name], dtype="=f8").tobytes())


def _catalog(native):
    for tool in discover():
        fields = ", ".join(f"{n}: {t}" for n, t in tool.inputs)
        if native:
            reason = tool.diagnostic or ("" if tool.trajectory_only else "Use the CLI with a full model")
            row = (tool.identifier, tool.distribution, tool.version, tool.project_url, reason,
                   " ".join(f"{n}={t}" for n, t in tool.inputs))
            print("\t".join(" ".join(field.split()) for field in row))
        else:
            print(f"{tool.identifier}  {tool.distribution}=={tool.version}  "
                  f"{tool.diagnostic or fields or 'no arguments'}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    catalog = commands.add_parser("list", help="read installed manifests without activating a toolbox")
    catalog.add_argument("--native", action="store_true", help=argparse.SUPPRESS)
    run = commands.add_parser("run", help="explicitly activate and run one installed toolbox")
    run.add_argument("identifier")
    source = run.add_mutually_exclusive_group(required=True)
    source.add_argument("--model", type=Path, help="integrate this model with its saved settings")
    source.add_argument("--trajectory", type=Path, help="use a stored trajectory CSV")
    run.add_argument("--expect", nargs=2, metavar=("DISTRIBUTION", "VERSION"))
    run.add_argument("--arg", action="append", default=[], metavar="NAME=VALUE")
    dest = run.add_mutually_exclusive_group(required=True)
    dest.add_argument("--csv", type=Path)
    dest.add_argument("--native-table", type=Path, help=argparse.SUPPRESS)
    run.add_argument("--plot", type=Path, help="save a plot of the resulting table")
    run.add_argument("--replay", type=Path, help="save a version-checked Python script")
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            _catalog(args.native)
            return 0
        tool = _select(args.identifier, *(args.expect or ()))
        values = _values(tool, args.arg)
        source_path = (args.model or args.trajectory).resolve()
        outputs = [p.resolve() for p in (args.csv, args.native_table, args.plot, args.replay) if p]
        if len(set([source_path, *outputs])) != len(outputs) + 1:
            raise ValueError("model, data, CSV, plot and replay need distinct paths")
        if args.model:
            with Model(source_path) as m:
                trajectory = m.run()
                table = tool.run(_StoredRun(trajectory) if tool.trajectory_only else m, **values)
            setup = f"import xpplab as xs\nm = xs.Model({str(source_path)!r})\nm.run()"
        else:
            if not tool.trajectory_only:
                raise ValueError("this toolbox requires --model")
            table = tool.run(load_trajectory(source_path), **values)
            setup = f"from xpplab.toolbox import load_trajectory\nm = load_trajectory({str(source_path)!r})"
        if args.native_table:
            _native_table(table, args.native_table)
            return 0
        table.to_csv(args.csv)
        if args.plot:
            table.plot().figure.savefig(args.plot)
        if args.replay:
            lines = [setup, "from xpplab.toolbox import apply",
                     f"result = apply(m, identifier={tool.identifier!r}, distribution={tool.distribution!r}, "
                     f"version={tool.version!r}, xpplab_version={__version__!r}, arguments={args.arg!r})",
                     f"result.to_csv({str(args.csv.resolve())!r})"]
            if args.plot:
                lines.append(f"result.plot().figure.savefig({str(args.plot.resolve())!r})")
            args.replay.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"{tool.distribution}=={tool.version}: {len(table)} rows")
        return 0
    except Exception as error:
        print(f"toolbox: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
