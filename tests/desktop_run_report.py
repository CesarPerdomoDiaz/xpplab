"""Exercise the native run report and a compact 200% plot on the same display."""
import csv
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


def screenshot(model, name, commands):
    log = out / (name + ".log")
    png = out / (name + ".png")
    args = [str(app), str(model), "--size", "1024x768", "--reset-layout"]
    for command in ["palette run 200%", *commands]:
        args += ["--cmd", command]
    subprocess.run([*args, "--screenshot", str(png), "--frames", "24", "--log", str(log)],
                   cwd=out, check=True, timeout=90)
    with png.open("rb") as stream:
        header = stream.read(24)
    assert header[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", header[16:]) == (1024, 768)
    text = log.read_text(encoding="utf-8")
    assert "error:" not in text.lower(), text
    return text


table = out / "lecar.csv"
study = out / "large-text-study.py"
text = screenshot(app.parent / "examples/lecar.ode", "large-text-time",
                  ["show workspace", "set iapp=-0.123456", "get iapp", "run", "show time",
                   f"export {table.as_posix()}", f"script {study.as_posix()}"])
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
