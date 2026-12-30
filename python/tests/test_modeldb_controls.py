"""Exact counterexamples for the ModelDB comparator, without network access."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

HERE = Path(__file__).resolve().parents[2] / "tests"
spec = importlib.util.spec_from_file_location("modeldb_check", HERE / "modeldb_check.py")
check = importlib.util.module_from_spec(spec)
paths = sys.path.copy()
try:
    spec.loader.exec_module(check)
finally:
    sys.path[:] = paths


def trace(digest, **kwargs):
    return dict(status="ok", sha256=digest, rows=2, cols=2, first_time=0,
                last_time=1, finite=True) | kwargs


def test_swap_changes_only_active_cvode_options():
    model = ("# @tol=0.1\r\nx'=tol*x\r\n@meth=cvode,TOLER=1.23e-8,atol=2e-6,"
             "rtol=0.2,newt_tol=1e-5\r\ndone\r\n")
    assert check.swap_cvode(model) == model.replace("TOLER=1.23e-8,atol=2e-6", "TOLER=2e-6,atol=1.23e-8")
    assert check.swap_cvode("@ tol=1e-7,rtol=1e-7") == "@ tol=0.001,atol=1e-7,rtol=1e-7"
    assert check.swap_cvode("@ atoler=2e-6") == "@ atoler=0.001,tol=2e-6"
    for text in ("@ tol=0", "@ tol=nan", "@ tol=0.001", "@ tol=variable",
                 "@ tol=1e-6,atol=1e-6", "@ tol=.1,tol=.01", "x'=atol"):
        assert check.swap_cvode(text) is None


@pytest.mark.parametrize("damage", ["none", "legacy", "swapped", "stop", "mode", "nonfinite", "unstable", "short", "wrong-order"])
def test_both_cvode_directions_must_match_exactly(tmp_path, damage):
    model = tmp_path / "simple.ode"
    model.write_bytes(b"@ meth=cvode,total=1,tol=1e-6,atol=1e-8\r\ndone\r\n")
    current = trace("a", cvode="CVODE corrected tolerances: relative=1e-06 absolute=1e-08 (CVODEOLD=0)")
    old = trace("b", cvode="CVODE historical tolerances: relative=1e-08 absolute=1e-06 (CVODEOLD=1)")
    stock = trace("b")
    swapped = trace("a")
    raw = dict(id=1, ours=current, ref=stock, detail="different", ours_varies=damage == "unstable")
    raw["class"] = "differs"
    if damage == "short":
        stock["last_time"] = current["last_time"] = 0.5
    if damage == "wrong-order":
        old["cvode"] = old["cvode"].replace("1e-08", "1e-07")
    if damage == "legacy":
        old["sha256"] = "other"
    if damage == "swapped":
        swapped["sha256"] = "other"
    if damage == "stop":
        old["status"] = "timeout"
    if damage == "mode":
        old["cvode"] = current["cvode"]
    if damage == "nonfinite":
        stock["finite"] = False

    def replay(side, data=None, *, historical=False):
        if side == "ours":
            assert historical and data is None
            return old
        assert side == "ref" and not historical
        assert data == b"@ meth=cvode,total=1,tol=1e-8,atol=1e-6\r\ndone\r\n"
        return swapped

    check.verify_controls(raw, model, replay)
    assert raw["class"] == ("historical" if damage == "none" else "differs")
    assert raw["detail"] == "different"
    assert raw["ours"]["sha256"] == "a" and raw["ref"]["sha256"] == "b"


def test_failed_prefix_cannot_be_a_success(tmp_path, monkeypatch):
    diagnostic = b"Integration incomplete at t=0.01: V_E is NaN\n"
    proc = SimpleNamespace(returncode=3, stdout=diagnostic + b"x"*600, stderr=b"")
    monkeypatch.setattr(check.subprocess, "run", lambda *args, **kwargs: proc)
    path = tmp_path / "out.dat"

    def run():
        return check.run_xpp("exe", tmp_path, tmp_path / "test.ode", path.name, 1)[0]

    assert "prefix" not in run()
    path.write_text("0 " * 46 + "nan\n")
    failed = run()
    assert failed["status"] == "exit" and failed["code"] == 3
    assert failed["prefix"]["finite"] is False
    assert not check.same(failed, failed["prefix"])
    for identifier, digest, expected in [(267047, failed["prefix"]["sha256"], "partial"),
                                         (267157, "mismatch", "ours-fails"),
                                         (1, failed["prefix"]["sha256"], "ours-fails")]:
        result = dict(id=identifier, ours=failed, ref=dict(failed["prefix"], sha256=digest))
        result["class"] = "ours-fails"
        check.verify_controls(result, path, None)
        assert result["class"] == expected
        assert result["ours"]["status"] == "exit"
    proc.returncode = 2
    assert "prefix" not in run()
    proc.returncode, proc.stdout = 3, b"parse error"
    assert "prefix" not in run()


def test_windows_indeterminate_output_keeps_exact_text(tmp_path):
    path = tmp_path / "out.dat"
    path.write_bytes(b"0 -nan(ind)\n")
    one = check.read_output([path])[0]
    assert one["finite"] is False and one["nonnumeric"] and one["cols"] == 2
    path.write_bytes(b"0  nan(ind)\n")
    two = check.read_output([path])[0]
    assert two["finite"] is False and not check.same(one, two)


def test_overflow_refusal_cannot_explain_an_unverified_model(tmp_path):
    p = tmp_path / "other.ode"
    p.write_bytes(b"x'=x\n@ maxstore=10e15\ndone\n")
    failure = dict(status="exit", code=255, why="MAXSTOR must be a positive integer in the C int range")
    result = dict(id=152113, ours=failure, ref=trace("a", rows=260001, cols=19, last_time=13))
    result["class"] = "ours-fails"
    check.verify_controls(result, p, None)
    assert result["class"] == "ours-fails"
