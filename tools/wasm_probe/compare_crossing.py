"""Verify the original browser spectra and the separate API 37 crossing check."""

import argparse
import csv
from dataclasses import asdict
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
import xpplab

ROOT = Path(__file__).resolve().parents[2]
SHEARED = ROOT / "examples/studies/sheared-floquet"


def read_rows(file):
    with file.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def compare_rows(rows, native):
    assert len(rows) == len(native)
    for row, point in zip(rows, native):
        raw = int(row["point"])
        assert (abs(raw), row["type"], int(row["label"])) == (abs(point.point), point.type, point.label)
        assert int(row["stable"]) == (raw < 0) and point.stable == (point.point < 0)
        assert row["termination"] == (point.termination or "")
        if point.type != "HB":
            assert raw == point.point and row["native_stability"] == point.stability_description
        assert abs(float(row[point.parameter]) - point.value) < 2e-9
        if not point.index:
            continue
        modes = [complex(float(row[f"spectrum_real_{i}"]), float(row[f"spectrum_imag_{i}"]))
                 for i in range(1, len(point.multipliers) + 1)]
        if point.type == "HB":
            # Roundoff can put the labelled pair on opposite sides in two
            # builds. Test each raw flag and both near-unit spectra here.
            assert row["native_stability"] == ("stable" if raw < 0 else "unstable")
            assert point.stability_description == ("stable" if point.point < 0 else "unstable")
            assert row["stability"] == "marginal"
            assert max(abs(abs(z) - 1) for z in [*modes, *point.multipliers]) < 2e-9
        # Keep the original order in each CSV. Match eigenvalues across
        # builds by mode rather than assuming an ordering for conjugate pairs.
        for value in point.multipliers:
            best = min(modes, key=lambda mode: abs(value - mode))
            assert abs(best - value) < 2e-8
            modes.remove(best)


def compare_evidence(crossing, native):
    """Compare every field, including missing estimates and empirical scales."""
    assert crossing["reason"] == native["reason"]
    for part in ("bracket", "estimate"):
        mine, reference = crossing[part], native[part]
        if reference is None:
            assert mine is None
            continue
        if part == "estimate":
            reference = dict(reference)
            assert reference.pop("bracket") == native["bracket"]
        assert mine.keys() == reference.keys()
        for key, value in reference.items():
            if value is None or isinstance(value, (str, int)):
                assert mine[key] == value, key
            elif key == "state":
                assert mine[key].keys() == value.keys()
                for state, x in value.items():
                    assert abs(mine[key][state] - x) < 1e-9
            else:
                tol = 1e-6 if key in ("slope", "coarse_slope") else 2e-9 if part == "bracket" else 1e-9
                np.testing.assert_allclose(mine[key], value, atol=tol, rtol=0, err_msg=key)


def wilson(prefix):
    source = Path(prefix + "wilson_cowan.ode")
    assert source.read_text(encoding="ascii") == (ROOT / "examples/classics/wilson_cowan.ode").read_text(encoding="ascii")
    saved = json.loads(Path(prefix + "analysis.json").read_text(encoding="utf-8"))
    rows = read_rows(Path(prefix + "steady.csv"))
    with xpplab.load(source) as model:
        model.set(drive=-.08)
        options = dict(ds=.002, dsmax=.012, parmax=.084, npr=500, iad=0,
                       ntst=60, ncol=7, epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12)
        d = model.auto.equilibria("drive", nmax=100, **options)
        compare_rows(rows, d)
        b, = d.hopf_brackets()
        h = model.auto.refine_hopf(b)
        assert b.label == d.first("HB").label and abs(h.value) < 1e-9
        assert abs(h.frequency - np.sqrt(11) / 4) < 1e-9 and h.unstable_others == 0
        assert max(abs(rate - 39 / 44) for rate in (h.slope, h.coarse_slope, h.local_slope)) < 1e-6
        compare_evidence(saved["crossing"], dict(bracket=asdict(b), estimate=asdict(h), reason=None))
        model.auto.reset()
        model.set(drive=-.08)
        assert not model.auto.equilibria("drive", nmax=8, **options).hopf_brackets()
        short = json.loads(Path(prefix + "short.json").read_text(encoding="utf-8"))
        assert short["crossing"] is None and short["terminations"][0]["points"] == 8
    return saved["crossing"]["estimate"]


def check_script(prefix, source, sense, rows):
    # Only an exact match to the trusted, fixed teaching workflow can run.
    command = "crossing = m.auto.refine_hopf(steady.hopf_brackets()[0])"
    sequence = [command, "print(crossing)"] if sense else [
        "try:", "    " + command, "    print(crossing)", "except xs.EngineError as error:", "    print(error)"]
    expected = "\n".join(["import xpplab as xs", 'm = xs.load("sheared.ode")', f"m.set(sense={sense})",
        'steady = m.auto.equilibria("a", nmax=17, ds=0.013, dsmax=0.013, iads=0, npr=6, parmin=-0.3, '
        'parmax=0.3, epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12)',
        *sequence, 'm.auto.diagram.to_csv("diagram.csv")', ""])
    script = Path(prefix + "replay.py").read_text(encoding="ascii")
    if sense not in (0, -.03) or script != expected or source != (SHEARED / "sheared.ode").read_text(encoding="ascii"):
        raise ValueError("Unexpected sheared oscillator replay")
    with TemporaryDirectory() as work:
        Path(work, "sheared.ode").write_text(source, encoding="ascii")
        Path(work, "replay.py").write_text(script, encoding="ascii")
        ran = subprocess.run([sys.executable, "replay.py"], cwd=work, capture_output=True, check=True, text=True)
        assert ("HopfRefinement(" if sense else "another mode is too close") in ran.stdout
        observed = read_rows(Path(work, "diagram.csv"))
    assert len(observed) == len(rows) == 17
    for actual, exported in zip(observed, rows):
        assert all(actual[k] == exported[k] for k in ("point", "type", "label", "stable"))
        assert abs(float(actual["value"]) - float(exported["a"])) < 1e-10


def sheared(prefix):
    study = runpy.run_path(str(SHEARED / "hopf.py"))
    raw = Path(prefix + "sheared.ode").read_text(encoding="ascii")
    assert raw == (SHEARED / "sheared.ode").read_text(encoding="ascii")
    for which, sense in (("isolated", -.03), ("neutral", 0)):
        base = prefix + which + "-"
        rows = read_rows(Path(base + "diagram.csv"))
        saved = json.loads(Path(base + "analysis.json").read_text(encoding="utf-8"))
        assert saved["parameters"]["sense"] == sense
        with xpplab.load(SHEARED / "sheared.ode") as model:
            model.set(sense=sense)
            d = model.auto.equilibria("a", ds=.013, dsmax=.013, nmax=17, parmin=-.3, parmax=.3, **study["AUTO"])
            assert not d.special("HB")
            compare_rows(rows, d)
            for p in d:
                study["measure"](p, sense)
            native = study["check_pair"](model, d, sense)
            compare_evidence(saved["crossing"], native)
        check_script(base, raw, sense, rows)


def compare_crossings(directory, browser):
    h = wilson(str(directory / (browser + "-wilson-")))
    sheared(str(directory / (browser + "-sheared-")))
    print(f"{browser}: Wilson–Cowan angular frequency {h['frequency']:.10g}, local slope {h['local_slope']:.10g}. "
          "The short branch, unlabelled crossing and neutral companion refusal matched native checks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    args = parser.parse_args()
    for name in ("chrome", "firefox"):
        compare_crossings(args.artifacts, name)
