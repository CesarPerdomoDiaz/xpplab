"""Measure visible plot data, scaled controls and native replay on an isolated display."""
import csv
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

from replay import engine_of


app, out = (Path(arg).resolve() for arg in sys.argv[1:])
out.mkdir(parents=True, exist_ok=True)


def screenshot(model, name, commands, *, scale=200, after=(), plot=None, min_height=0, draft_line=None):
    log = out / (name + ".log")
    report = out / (name + ".json")
    png = out / (name + ".png")
    args = [str(app), str(model), "--size", "1024x768", "--reset-layout"]
    for command in [f"palette run {scale}%", *commands]:
        args += ["--cmd", command]
    for command in after:
        args += ["--then", command]
    subprocess.run([*args, "--screenshot", str(png), "--frames", "24", "--log", str(log),
                    "--layout-report", str(report)],
                   cwd=out, check=True, timeout=90)
    with png.open("rb") as stream:
        header = stream.read(24)
    assert header[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", header[16:]) == (1024, 768)
    layout = json.loads(report.read_text(encoding="utf-8"))
    assert layout["size"] == [1024, 768] and layout["text_scale"] == scale / 100, layout
    if plot:
        # Measure the data region inside the axes, clipped to the actual
        # window. Hidden tabs and oversized plots must not satisfy this test.
        assert set(layout["plots"]) == {plot}, layout
        area = layout["plots"][plot]
        assert all(math.isfinite(x) for x in area["visible"] + area["data"]), layout
        x0, y0, x1, y1 = area["visible"]
        assert 0 <= x0 < x1 <= 1024 and 0 <= y0 < y1 <= 768, layout
        assert x1 - x0 >= 1024 * .60 and y1 - y0 >= min_height, layout
        assert max(abs(u - v) for u, v in zip(area["data"], area["visible"])) <= 1, layout
        print(f"{scale}% {plot} interior {x1 - x0:g} x {y1 - y0:g}")
    text = log.read_text(encoding="utf-8")
    if draft_line is None:
        assert "error:" not in text.lower(), text
    else:
        errors = [line for line in text.splitlines() if line.lower().startswith("error:")]
        assert len(errors) == 1 and errors[0].startswith(f"error: draft rejected near line {draft_line}:"), text
        assert layout["editor"] == {"error_line": draft_line, "line_visible": True,
                                    "active_model": True, "dirty": True}, layout
    return text


table = out / "lecar.csv"
study = out / "large-text-study.py"
text = screenshot(app.parent / "examples/lecar.ode", "large-text-time",
                  ["show workspace", "set iapp=-0.123456", "get iapp", "run", "show time",
                   f"export {table.as_posix()}", f"script {study.as_posix()}"],
                  plot="time-series", min_height=300)
assert "Loaded lecar.ode: 2 variables, 12 parameters" in text, text
assert "iapp = -0.123456" in text and "Exported 601 rows" in text, text
with table.open() as stream:
    rows = list(csv.reader(stream))
assert len(rows) == 602 and all(len(row) == 7 for row in rows)
table.replace(out / "lecar-native.csv")
engine = engine_of(app)
assert engine, app
src = Path(__file__).resolve().parents[1] / "python/src"
env = dict(os.environ, XPPLAB_ENGINE=str(engine))
env["PYTHONPATH"] = os.pathsep.join([str(src), env.get("PYTHONPATH", "")])
subprocess.run([sys.executable, str(study)], cwd=out, env=env, check=True, timeout=90)
with table.open() as stream:
    replayed = list(csv.reader(stream))
assert replayed[0] == rows[0]
assert [[float(v).hex() for v in row] for row in rows[1:]] == [
    [float(v).hex() for v in row] for row in replayed[1:]]

# Vary the font before first layout and use delayed tab changes to
# exercise both startup focus and a tab hidden behind the active view.
screenshot(app.parent / "examples/lecar.ode", "large-text-phase",
           ["run", "nullclines", "show workspace"], after=["show phase"],
           plot="phase-plane", min_height=220)
screenshot(app.parent / "examples/classics/oscillator.ode", "large-text-auto",
           ["auto set ds=.02 dsmax=.04 parmin=-2 parmax=3 nmax=6", "auto steady k",
            "auto steady c", "show time"], after=["auto view 2 only", "show auto"],
           plot="bifurcation", min_height=195)
screenshot(app.parent / "examples/classics/wilson_cowan.ode", "medium-text-hopf",
           ["set drive=-0.08", "auto set epsu=1e-9 epsl=1e-9 epss=1e-9 npr=500",
            "auto steady drive", "auto set ds=-0.02 dsmax=0.08 nmax=160 parmin=-1.05 parmax=1",
            "auto from 2 two bias", "show time"], after=["auto doublezero 4", "show auto"],
           scale=150, plot="two-parameter", min_height=180)

rotation = out / "rotating-equilibrium.ode"
rotation.write_text("par a=.3\nx'=a*x-y\ny'=x+a*y\ndone\n", encoding="ascii")
text = screenshot(rotation, "large-text-range", ["range a -.1 .1 3 eq x", "show time"],
                  after=["range inspect 2", "show range"], plot="range", min_height=180)
assert "Range row 2, a=0: unresolved." in text, text
grid = out / "range-grid.ode"
grid.write_text("par k=1\nx'=k\n@ total=2,dt=.125,bound=5\ndone\n", encoding="ascii")
text = screenshot(grid, "large-text-map", ["range k 2 1 3 x 1 0 2 X", "show time"],
                  after=["range inspect 5", "show range"], plot="range", min_height=180)
assert "Range row 5, k=1.5, X=0: measured." in text and "X max=3 min=1.5" in text, text

# A check that only mentions the line in the log is insufficient. Verify
# the marker itself is visible below 80 lines of comments at double scale.
source = out / "long-draft.ode"
original = b"# model with x in this comment\n" * 80 + b"par k=1\nx'=-k*x\ninit x=1\ndone\n"
source.write_bytes(original)
text = screenshot(source, "large-text-editor", ["set k=2", "run"],
                  after=["builder expression 82 -k*x+unknownk", "builder check"], draft_line=82)
assert "UNKNOWNK" in text.upper() and source.read_bytes() == original
print("200% editor brought the rejected expression at line 82 into view and kept the loaded model")

oscillator = out / "returns.ode"
oscillator.write_text("x'=y\ny'=-x\ninit x=0,y=1\n"
                      "@ total=21,dt=.01,poivar=x,poipln=0,poisgn=1,poimap=period\ndone\n")
periods = out / "periods.csv"
text = screenshot(oscillator, "period-diagnostics",
                  ["run", f"export {periods.as_posix()}", "show diagnostics"])
fields = dict(re.findall(r"^([^:\n]+): ([^\n]+)$", text, re.MULTILINE))
assert fields["Termination"] == "completed" and fields["Method"] == "rungekutta", text
assert fields["Backend"] == "native" and fields["Stored samples"] == "2", text
assert float(fields["Requested end"]) == 21 and abs(float(fields["Solver stopping time"]) - 21) < 1e-7
assert abs(float(fields["Last stored sample time"]) - 6 * math.pi) < 1e-4
with periods.open() as stream:
    stored = list(csv.reader(stream))
assert len(stored) == 3
interval = float(fields["Last stored return interval"])
assert abs(interval - float(stored[-1][0])) < 1e-7
assert abs(interval - 2 * math.pi) < float(fields["Configured step (DT)"])
print("200% native plot and period diagnostics rendered at 1024 x 768; all 601 x 7 values replayed exactly")
