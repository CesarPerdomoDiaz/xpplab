import math

import pytest

import xpplab as xs


def test_source_edit_history_and_simulation(tmp_path):
    raw = "# café\r\nparam rate = .5, carrying=3\ninit x=1\r\nx'=rate*x*(1-x/carrying)\r\n@ dt=.01,total=2\ndone\r\nlegacy trailer".encode()
    path = tmp_path / "logistic.ode"
    path.write_bytes(raw)
    with xs.ModelBuilder.from_file(path) as draft:
        assert draft.source_bytes == raw
        declaration = draft.items[1]
        assert (declaration.kind, declaration.first_line) == ("par", 2)
        name, value = declaration.fields[0]
        assert raw[slice(*name)] == b"rate"
        assert raw[slice(*value)] == b".5"

        assert draft.par(RATE="1.25e+0")
        edited = raw.replace(b".5", b"1.25e+0")
        assert draft.source_bytes == edited
        assert draft.init(x=2)
        assert draft.source_bytes == edited.replace(b"x=1", b"x=2")
        assert draft.undo()
        assert draft.source_bytes == edited
        assert draft.undo()
        assert draft.source_bytes == raw
        assert not draft.undo()
        assert draft.redo() and draft.redo()
        assert draft.undo()
        assert not draft.init(x=1)
        assert draft.redo()
        assert draft.undo()
        assert draft.init(x=0.75)
        assert not draft.redo()

        with draft.model("edited.ode") as model:
            assert model.path.read_bytes() == draft.source_bytes
            expected = 3 / (1 + 3 * math.exp(-2.5))
            assert model.run()["X"][-1] == pytest.approx(expected, abs=2e-5)
        assert path.read_bytes() == raw


def test_ambiguous_or_opaque_draft_remains_unchanged():
    raw = b"par k=1\nparameter K=2\ninit x=1\ndone\n"
    with xs.ModelBuilder(raw) as draft:
        with pytest.raises(xs.EngineError, match="duplicate or opaque"):
            draft.par(k=3)
        assert not draft.undo()
        assert draft.source_bytes == raw
    raw = b"par k=1\0\xff\n"
    with xs.ModelBuilder(raw) as draft:
        assert draft.source_bytes == raw
        assert draft.items[0].kind == "other"
        with pytest.raises(UnicodeDecodeError):
            _ = draft.text


def test_expression_edits_preserve_source_and_replay_history():
    raw = (b"# oscillator\r\ndx/dt = y  \r\ny'= -x\n"
           b"energy = x*x+y*y\r\naux rad = sqrt(energy)\n"
           b"init x=1,y=0\n@ dt=.01,total=2\ndone\nlegacy trailer")
    with xs.ModelBuilder(raw) as draft:
        assert not draft.expression(3, "-x")
        assert draft.expression(2, "2*y")
        assert draft.expression(3, "-2*x")
        edited = raw.replace(b"= y  ", b"= 2*y  ").replace(b"= -x", b"= -2*x")
        assert draft.source_bytes == edited
        assert draft.expression(4, "x^2 + y^2")
        assert draft.expression(5, "energy - 1")
        assert draft.undo() and draft.undo()
        assert draft.source_bytes == edited
        assert draft.redo() and draft.redo()
        revised = edited.replace(b"x*x+y*y", b"x^2 + y^2").replace(b"sqrt(energy)", b"energy - 1")
        assert draft.source_bytes == revised
        with draft.model() as model:
            run = model.run()
            assert run["X"][-1] == pytest.approx(math.cos(4), abs=2e-5)
            assert run["Y"][-1] == pytest.approx(-math.sin(4), abs=2e-5)
            assert run["RAD"][-1] == pytest.approx(0, abs=2e-5)
        for expression in ("", " y", "y ", "y\npar k=2", "y [1]", "y;done", "y\\", "x" * 1100):
            with pytest.raises(xs.EngineError, match="single, bounded expression"):
                draft.expression(2, expression)
        for line in (1, 6, 9, 10, 99):
            with pytest.raises(xs.EngineError, match="no editable expression"):
                draft.expression(line, "y")
        assert draft.source_bytes == revised


def test_edit_map_expression_and_reject_unsupported_source():
    raw = b"x(t+1)=x/2\ninit x=1\n@ meth=discrete,dt=1,total=4\ndone\nx'=0\n"
    with xs.ModelBuilder(raw) as draft:
        with pytest.raises(xs.EngineError, match="no editable expression"):
            draft.expression(5, "1")
        assert draft.expression(1, "x/4")
        with draft.model() as model:
            run = model.run()
            assert run["X"][-1] == pytest.approx(4.0 ** -run["T"][-1])
