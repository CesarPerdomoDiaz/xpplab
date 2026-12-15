"""Independent, windowless exercise of the desktop archive reader and echo."""
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "examples" / "classics" / "oscillator.ode"
SOURCE = ROOT / "python" / "src"


def fixture(path, message="test stop", *, later=False):
    """Deliberately nonsensical source. Opening a study must never load it."""
    sys.path.insert(0, str(SOURCE))
    try:
        from xpplab.studies import _write_grid
    finally:
        sys.path.pop(0)
    settings = dict(model="archived.ode", parameters={"drive": 1.}, initial_conditions={"X": 1.},
                    backend="c", engine="test", api=30, options={"DT": .1},
                    parameter_set=None, overrides={})
    axes = [dict(name="drive", values=[3., math.nextafter(1., 2.), -4.25]),
            dict(name="X", values=[0., .125])]
    failure = dict(index=4, values={"drive": 3., "X": .125}, message=message)
    values = [.5, 1.25, math.pi] if later else [0., None, math.pi]
    _write_grid(path, "This is intentionally not an ODE file", settings, axes,
                "X", "period", .125, values, [{}] * 3, failure)


def check_comparison(path):
    with path.open(newline="", encoding="utf-8") as file:
        header, *rows = csv.reader(file)
    assert header == ["row", "column", "x(drive)", "y(X)", "status_a", "status_b",
                      "period(X)_a", "period(X)_b", "relation", "b_minus_a"]
    assert [r[8] for r in rows] == ["value_changed", "status_changed", "same"] + ["no_pair"] * 3
    assert [r[9] for r in rows] == ["0.5", "", "0", "", "", ""]
    assert [r[4:8] for r in rows[:2]] == [["measured", "measured", "0", "0.5"],
                                          ["unresolved", "measured", "", "1.25"]]
    assert float(rows[1][2]) == math.nextafter(1., 2.)
    assert rows[-1][4:8] == ["unrun", "unrun", "", ""]


def basin_fixture(path, engine, *, stages=None):
    """Use actual native runs, including cells whose dwell test depends on time."""
    before = os.environ.get("XPPLAB_ENGINE")
    if engine:
        os.environ["XPPLAB_ENGINE"] = str(engine)
    sys.path.insert(0, str(SOURCE))
    try:
        from xpplab.basins import run_basins
        with tempfile.TemporaryDirectory() as work:
            result = run_basins(
                ROOT / "examples/studies/curved-basins/curved.ode",
                {"x": [i / 8 for i in range(-8, 9)], "y": [i / 4 for i in range(-4, 5)]},
                guesses=[{"x": -1, "y": 0}, {"x": 1, "y": 0}],
                radii=[.02, .02], dwell=1, max_stages=stages, workdir=work)
            path.write_bytes(result.path.read_bytes())
            return result.to_csv().encode("utf-8")
    finally:
        sys.path.pop(0)
        if before is None:
            os.environ.pop("XPPLAB_ENGINE", None)
        else:
            os.environ["XPPLAB_ENGINE"] = before


def check_basins(path):
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 153
    assert sum(r["status"] == "consistent" for r in rows) == 140
    assert sum(r["status"] == "unresolved" for r in rows) == 13
    assert sum(r["horizon_changed"] == "1" for r in rows) == 8
    for row in rows:
        u = float(row["start_X"]) - float(row["start_Y"])**2
        if row["status"] == "consistent":
            assert u != 0 and row["label"] == ("1" if u < 0 else "2")
        else:
            assert row["label"] == "0"
        assert row["step_changed"] == "0"
        for stage in ("baseline", "half_step", "longer"):
            assert row[f"{stage}_dwell_samples"] == "17"
    assert rows[4*17 + 8]["status"] == "unresolved"


def check_table(path):
    with path.open(newline="", encoding="utf-8") as file:
        header, *rows = csv.reader(file)
    assert header == ["row", "column", "x(drive)", "y(X)", "status", "period(X)", "transient"]
    assert [r[4] for r in rows] == ["measured", "unresolved", "measured", "failed", "unrun", "unrun"]
    assert [float(r[2]) for r in rows] == [3., math.nextafter(1., 2.), -4.25] * 2
    assert [float(r[3]) for r in rows] == [0.] * 3 + [.125] * 3
    assert [float(r[6]) for r in rows] == [.125] * 6
    assert [(int(r[0]), int(r[1])) for r in rows] == [(r, c) for r in (1, 2) for c in (1, 2, 3)]
    assert [float(r[5]) if r[5] else None for r in rows] == [0., None, math.pi, None, None, None]


def main(batch):
    env = dict(os.environ, XPPLAB_PYTHON=sys.executable, PYTHONPATH=str(SOURCE),
               PYTHONUTF8="1", MPLBACKEND="Agg")
    env["XPPLAB_ENGINE"] = str(next(
        p for folder in (batch.parent, batch.parent.parent / "Resources", batch.parent.parent / "Frameworks")
        for p in folder.glob("libxppe.*") if p.suffix in (".dll", ".so", ".dylib")))
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        path, out, script = root / "estudio á.json", root / "all cells.csv", root / "session.py"
        fixture(path)
        # A local Python file beside the working archive is not the package.
        (root / "xpplab.py").write_text("raise RuntimeError('wrong package')", encoding="utf-8")
        env["XPPLAB_DOCUMENTS"] = str(root)

        def run(*cmds, ok=True):
            result = subprocess.run(cmds, cwd=root, env=env, encoding="utf-8",
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    errors="replace", timeout=90)
            assert (result.returncode == 0) == ok, result.stdout
            return result.stdout

        command = (str(batch), str(MODEL), "-c", f"study open {path}")
        output = run(*command, "-c", "study cell 2 1", "-c", f"study export {out}",
                     "-c", "study close", "--script", str(script))
        assert "2 measured, 1 unresolved, 1 failed, 2 unrun" in output, output
        assert "Study [2,1] drive=3 X=0.125 failed" in output, output
        check_table(out)
        original = out.read_bytes()
        run(*command, "-c", f"study export {out}", ok=False)
        assert out.read_bytes() == original
        # The viewer has already proved that it ignored the shadow module.
        (root / "xpplab.py").unlink()
        out.unlink()
        run(sys.executable, str(script))
        assert out.read_bytes() == original
        out.unlink()
        fixture(path, "different valid checkpoint")
        assert "grid study changed" in run(sys.executable, "-O", str(script), ok=False)
        assert not out.exists()
        record = json.loads(path.read_text(encoding="utf-8"))
        record["values"][0] = 100
        path.write_text(json.dumps(record), encoding="utf-8")
        assert "hash mismatch" in run(*command, ok=False)
        # Exercise both paths, changed inputs on replay and navigation back
        # to A. An invalid B must leave the verified A available for export.
        bad = root / "bad.json"
        bad.write_bytes(path.read_bytes())
        later, changes = root / "más tarde.json", root / "changes.csv"
        fixture(path)
        fixture(later, later=True)
        output = run(*command, "--keep-going", "-c", f"study compare {bad}",
                     "-c", f"study compare {later}", "-c", "study cell 1 1",
                     "-c", f"study export {changes}", "-c", "study back",
                     "-c", f"study export {out}", "--script", str(script), ok=False)
        assert "hash mismatch" in output and "1 equal pairs, 1 changed values" in output, output
        assert "B minus A: 0.5" in output and "Returned to the original study" in output
        assert out.read_bytes() == original
        check_comparison(changes)
        table = changes.read_bytes()
        changes.unlink()
        out.unlink()
        run(sys.executable, "-O", str(script))
        assert changes.read_bytes() == table and out.read_bytes() == original
        changes.unlink()
        out.unlink()
        for changed in (later, path):
            snapshot = changed.read_bytes()
            fixture(changed, "new diagnostic", later=changed == later)
            assert "grid study changed" in run(sys.executable, "-O", str(script), ok=False)
            assert not changes.exists() and not out.exists()
            changed.write_bytes(snapshot)
        # A failed open must retain the previous verified object. Direct
        # replay should preserve every dwell window and use only read_basins.
        expected = basin_fixture(path, env["XPPLAB_ENGINE"])
        later.write_bytes(path.read_bytes())
        output = run(*command, "--keep-going", "-c", f"study open {bad}",
                     "-c", "study cell 5 1", "-c", "study cell 5 9",
                     "-c", f"study export {out}", "--script", str(script), ok=False)
        assert "hash mismatch" in output and "140 consistent, 13 unresolved" in output, output
        assert "Study [5,9] X=0 Y=0 unresolved" in output, output
        assert "Baseline: sink 1 at t=5, 17 samples from t=4" in output
        assert "Longer: no match at t=10, 17 samples from t=9" in output
        assert out.read_bytes() == expected
        check_basins(out)
        out.unlink()
        run(sys.executable, "-O", str(script))
        assert out.read_bytes() == expected
        out.unlink()
        basin_fixture(path, env["XPPLAB_ENGINE"], stages=1)
        assert "basin study changed" in run(sys.executable, "-O", str(script), ok=False)
        assert not out.exists()
        output = run(*command, "-c", "study cell 5 1")
        assert "153 pending" in output and "Study [5,1] X=-1 Y=0 pending" in output
        output = run(*command, "-c", f"study compare {later}", "-c", f"study export {changes}",
                     "--script", str(script))
        assert "153 changed statuses" in output, output
        with changes.open(newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        assert len(rows) == 153 and all(r["status_a"] == "pending" for r in rows)
        assert sum(r["label_b"] != "" for r in rows) == 140
        assert all(r["relation"] == "status_changed" and r["b_minus_a"] == "" for r in rows)
        table = changes.read_bytes()
        changes.unlink()
        run(sys.executable, "-O", str(script))
        assert changes.read_bytes() == table
    print("study: grids, basins, aligned comparisons, byte-identical replay and changed-file refusals")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
