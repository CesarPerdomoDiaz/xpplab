"""Draft compilation is independent of the live model and the named destination."""
from pathlib import Path

import pytest

import xpplab as xs


def test_compile_draft_with_local_dependencies_and_repair(tmp_path):
    folder = tmp_path / "estudio ó"
    folder.mkdir()
    target = folder / "compartido.ode"
    initial = b"par k=3\nx'=-k*x\ninit x=1\ndone\n"
    target.write_bytes(initial)
    (folder / "rates.inc").write_bytes(b"par r=2\n#done\n")
    draft = b"# model\n#include rates.inc\nx'=r*x\ninit x=1\ndone\n"
    cwd = Path.cwd()
    with xs.load(target) as live, xs.ModelBuilder(draft) as b:
        live.set(k=4)
        assert b.check(target) == {"variables": ["X"], "parameters": ["r"]}
        assert b.expression(3, "r*x+wrong")
        with pytest.raises(xs.EngineError) as error:
            b.check(target)
        assert "WRONG" in error.value.log
        assert b.undo()
        assert b.source_bytes == draft
        assert b.check(target)["variables"] == ["X"]
        assert b.check(folder / "future.ode")["parameters"] == ["r"]
        with pytest.raises(FileNotFoundError):
            b.check(folder / "absent" / "new.ode")
        assert live.get("k") == 4
        assert live.run(dt=.01, total=1)["X"][-1] == pytest.approx(.01831563889, abs=1.e-7)
        assert Path.cwd() == cwd
        assert target.read_bytes() == initial
        assert sorted(p.name for p in folder.iterdir()) == ["compartido.ode", "rates.inc"]


def test_an_unused_missing_include_is_not_a_successful_check(tmp_path):
    with xs.ModelBuilder("# unused\n#include absent.inc\nx'=-x\ndone\n") as draft:
        with pytest.raises(xs.EngineError, match="Cant open include file <absent.inc>"):
            draft.check(tmp_path / "future.ode")
    assert list(tmp_path.iterdir()) == []
