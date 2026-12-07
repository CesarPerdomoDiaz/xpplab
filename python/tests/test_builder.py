import math
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


LEARN = Path(__file__).resolve().parents[2] / "docs/learn"


def lesson_code(page):
    source = (LEARN / page).read_text(encoding="utf-8")
    blocks = re.findall(r"^( *)```(ode|python|text)\n(.*?)^\1```", source, re.M | re.S)
    return {language: textwrap.dedent(block) for _, language, block in blocks}


def test_numerical_setting_source_spans_and_effective_grid():
    raw = (b"# preserve \xc3\xa9\r\nx'=1\r\n@  DT=.25, total=1\r\n"
           b"@ njmp=2, toler=1e-5, xp=t\r\ndone\r\ntrailer")
    with xs.ModelBuilder(raw) as draft:
        assert draft.option(dt=".125")
        assert draft.option(NOUT=4)
        assert draft.option(tol="2e-6")
        expected = raw.replace(b".25", b".125").replace(b"njmp=2", b"njmp=4")
        assert draft.source_bytes == expected.replace(b"1e-5", b"2e-6")
        assert not draft.option(dt=".125")
        with draft.model() as m:
            assert (m.get("DT"), m.get("NOUT"), m.get("TOL")) == (.125, 4, 2e-6)
            run = m.run()
            np.testing.assert_array_equal(run.t, [0, .5, 1])
            np.testing.assert_array_equal(run["X"], run.t)
        assert all(draft.undo() for _ in range(3))
        assert draft.source_bytes == raw
        assert draft.redo() and draft.source_bytes == raw.replace(b".25", b".125")

    with xs.ModelBuilder("@ dt=typo\ndone\n") as draft:
        assert draft.option(dt=".1")
        assert draft.undo() and draft.text == "@ dt=typo\ndone\n"


@pytest.mark.parametrize("line,name,value", [
    ("@ nout=1,njmp=1", "nout", 3), ("@ dt=.1,dtlegacy=.2", "dt", .05),
    ("@ tol=1e-4,toler=1e-4", "toler", .001), ("@ dt=.1\n@ step[x]=1", "dt", .05),
    ("@ dt=.1", "dt", 0), ("@ dtmin=.1", "dtmin", -.1), ("@ tol=.1", "tol", "inf"),
    ("@ nout=1", "nout", "1e2"), ("@ njmp=1", "nout", "1.5"), ("@ nout=1", "nout", 2**40),
    ("@ xp=t", "xp", 2), ("@ total=2", "dt", .01),
])
def test_invalid_or_ambiguous_numerical_setting_is_a_no_op(line, name, value):
    source = f"x'=-x\n{line}\ndone\n".encode()
    with xs.ModelBuilder(source) as draft:
        with pytest.raises(xs.EngineError):
            draft.option(**{name: value})
        assert draft.source_bytes == source and not draft.undo()



def test_first_model_lesson_download(tmp_path, monkeypatch):
    source = LEARN / "files/logistic.ode"
    code = lesson_code("es/primer-modelo.md")
    assert code == lesson_code("first-model.md")
    assert set(code) == {"ode", "python", "text"}
    assert code["ode"].strip() == '--8<-- "logistic.ode"'
    (tmp_path / "logistic.ode").write_bytes(source.read_bytes())
    monkeypatch.chdir(tmp_path)
    exec(code["python"], {})
    with xs.ModelBuilder.from_file(source) as draft:
        with draft.model() as model:
            original = model.run()
        draft.par(rate=1.25)
        draft.init(x=0.75)
        with draft.model() as model:
            edited = model.run()
    for run, rate, initial in [(original, 0.5, 1), (edited, 1.25, 0.75)]:
        assert list(run["T"]) == pytest.approx([i / 100 for i in range(201)], abs=1e-6)
        exact = [3 / (1 + (3 / initial - 1) * math.exp(-rate * t)) for t in run["T"]]
        assert list(run["X"]) == pytest.approx(exact, abs=2e-5)


def test_first_model_lesson_commands(tmp_path):
    app_dir = LEARN.parents[1] / "build/app"
    if sys.platform == "darwin":
        app_dir = app_dir / "xpplab.app/Contents/MacOS"
    app = Path(os.environ.get("XPPLAB_APP") or app_dir / "xpplab").resolve()
    exe = app.with_name("xpplab-batch.exe" if os.name == "nt" else "xpplab-batch")
    if not exe.is_file():
        pytest.skip("the desktop batch executable is unavailable")
    model = tmp_path / "logistic.ode"
    model.write_bytes((LEARN / "files/logistic.ode").read_bytes())
    args = [str(exe), str(model)]
    for line in lesson_code("es/primer-modelo.md")["text"].splitlines():
        args.extend(("-c", line))
    result = subprocess.run(args, cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    t, x = np.loadtxt(tmp_path / "logistic-edited.csv", delimiter=",", skiprows=1).T
    assert len(t) == 201
    np.testing.assert_allclose(x, 3 / (1 + 3 * np.exp(-1.25 * t)), rtol=0, atol=2e-5)


def test_insertion_from_blank_and_engine_validation():
    with xs.ModelBuilder() as draft:
        for line in ("x'=-k*x", "par k=1", "init x=2", "aux square=x^2", "@ total=2",
                     "@ dt=.025", "@ meth=rungekutta"):
            assert draft.insert(line)
        with draft.model() as model:
            out = model.run()
            assert out["X"][-1] == pytest.approx(2 * math.exp(-2), rel=1e-6)
            assert out["SQUARE"][-1] == pytest.approx(4 * math.exp(-4), rel=1e-6)


def test_insertion_preserves_bytes_and_refuses_ambiguous_source():
    original = b"# mixed endings\nx'=-x\r\nDoNe\ntrailing opaque text"
    with xs.ModelBuilder(original) as draft:
        assert draft.insert("init x=1")
        inserted = original.replace(b"DoNe", b"init x=1\r\nDoNe")
        assert draft.source_bytes == inserted
        for invalid in ("init X=2", "par x=2", "y'=0\npar injected=1", "@ total=1, dt=.02",
                        "par bad=1e999"):
            with pytest.raises(xs.EngineError):
                draft.insert(invalid)
            assert draft.source_bytes == inserted
        assert draft.undo() and draft.source_bytes == original
        assert draft.redo() and draft.source_bytes == inserted

    with xs.ModelBuilder("x'=-x") as draft:
        assert draft.insert("init x=1")
        assert draft.source_bytes == b"x'=-x\ninit x=1\n"
        assert draft.undo() and draft.source_bytes == b"x'=-x"

    with xs.ModelBuilder("#include external.ode\nx'=-x\ndone\n") as draft:
        with pytest.raises(xs.EngineError, match="opaque statement"):
            draft.insert("par k=1")


def test_removal_preserves_grouped_fields_and_unrelated_source():
    original = b"# example\r\npar spare=3, used=.5\ninit y=2, x=1\r\nx'=-used*x\ny'=-y\nDoNe\narchive"
    with xs.ModelBuilder(original) as draft:
        assert draft.remove("ode", "Y")
        changed = original.replace(b"y'=-y\n", b"").replace(b"y=2, ", b"")
        assert draft.source_bytes == changed
        assert draft.undo() and draft.source_bytes == original
        assert draft.redo() and draft.source_bytes == changed
        assert draft.remove("par", "spare")
        assert draft.source_bytes == changed.replace(b"spare=3, ", b"")
        with draft.model() as model:
            out = model.run(total=1, dt=0.01)
            assert out["X"][-1] == pytest.approx(math.exp(-0.5), rel=3e-3)


def test_removal_checks_references_without_reading_numeric_exponents_as_symbols():
    original = b"par e=2, a=1\nx'=a*x+1e-2\n@ yp=x\ndone\n"
    with xs.ModelBuilder(original) as draft:
        for kind, name in (("par", "A"), ("ode", "X")):
            with pytest.raises(xs.EngineError, match="another formula or setting"):
                draft.remove(kind, name)
            assert draft.source_bytes == original
        assert draft.remove("par", "e")
        assert b"+1e-2" in draft.source_bytes
        assert draft.remove("option", "YP")
        assert draft.remove("ode", "X")

    with xs.ModelBuilder(b"#include part.ode\npar spare=1\ndone\n") as draft:
        with pytest.raises(xs.EngineError, match="opaque"):
            draft.remove("par", "spare")

    with xs.ModelBuilder(b"par start=1\nx'=-x\nx(0)=start\ndone\n") as draft:
        with pytest.raises(xs.EngineError, match="another formula or setting"):
            draft.remove("par", "start")


def test_remove_reports_each_dependent_line_and_distinguishes_local_arguments():
    original = (b"# rate\nparam RATE=-2.5e-1, spare=1\r\n"
                b"local(rate)=rate+1\nf(y)=y+ra te\nx'=RATE*rate+f(x)\n"
                b"aux output=R a T E\n@ xp=t,yp=output\ndone\nrate in trailer")
    with xs.ModelBuilder(original) as draft:
        with pytest.raises(xs.EngineError) as error:
            draft.remove("par", "rate")
        assert "line 3 " not in str(error.value)
        assert [int(n) for n in re.findall(r"line (\d+)", str(error.value))] == [4, 5, 6]
        assert draft.source_bytes == original and not draft.undo()
        with pytest.raises(xs.EngineError, match=r"line 7 "):
            draft.remove("aux", "output")
        with pytest.raises(xs.EngineError, match=r"line 5 "):
            draft.remove("function", "f")

    lines = ["par k=3"] + [f"aux y{i}=k*k" for i in range(160)] + ["done"]
    with xs.ModelBuilder("\n".join(lines)) as draft:
        with pytest.raises(xs.EngineError) as error:
            draft.remove("par", "k")
        assert [int(n) for n in re.findall(r"line (\d+)", str(error.value))] == list(range(2, 162))


@pytest.mark.parametrize("literal", ["-2.5e-1", "+.25E+0"])
def test_inline_parameter_uses_declared_literal_and_preserves_equations(literal):
    original = ("# RATE stays here\r\nparam spare=1, RaTe = " + literal + "\r\n"
                "local(rate)=rate^2\nforce(y)=rA tE^2+y\n"
                "x'=force(x)-rate*x+local(2)\naux result=rate^2+rate2\n"
                "par rate2=3\ninit x=1\n@ total=.25,dt=.01\nDoNe\n# rate archive").encode()
    grouped = b"param spare=1, RaTe = " + literal.encode()
    value = "(" + literal.lstrip("+") + ")"
    expected = original.replace(grouped, b"param spare=1").replace(
        b"rA tE^2", (value + "^2").encode()).replace(
        b"-rate*x", ("-" + value + "*x").encode()).replace(
        b"=rate^2+rate2", ("=" + value + "^2+rate2").encode())
    with xs.ModelBuilder(original) as draft:
        with draft.model() as model:
            before = model.run()
        assert draft.inline_parameter("rAtE")
        assert draft.source_bytes == expected
        with draft.model() as model:
            after = model.run()
        for col in ("T", "X", "RESULT"):
            np.testing.assert_array_equal(before[col], after[col])
        assert draft.undo() and draft.source_bytes == original
        assert not draft.undo()
        assert draft.redo() and draft.source_bytes == expected


def test_inline_unterminated_last_declaration_and_refused_edit_preserve_history():
    original = b"x'=k*x\npar k=3"
    with xs.ModelBuilder(original) as draft:
        assert draft.inline_parameter("k")
        assert draft.source_bytes == b"x'=(3)*x\n"
        assert draft.undo() and draft.source_bytes == original
        with pytest.raises(xs.EngineError, match="line 1 "):
            draft.remove("par", "k")
        assert draft.redo() and draft.source_bytes == b"x'=(3)*x\n"


def test_inline_refuses_unsafe_contexts_and_leaves_existing_history_intact():
    for source, name, reason in [
        ("par k=1\nx'=k\n#include other.ode\ndone", "k", r"line 3 .*opaque"),
        ("par k=1\nx'=k\n@ meth=k\ndone", "k", r"line 3 .*requires a name"),
        ("par k=1\nx'=k(x)\ndone", "k", r"line 2 .*requires a name"),
        ("par k=1, b=2\nx'=shift(b,-1)\ndone", "k", r"line 2 .*addressed"),
        ("par k=1\nx'=set(k,2,1)\ndone", "k", r"line 2 .*addressed|line 2 .*uncertain"),
        ("par t=1\nx'=t\ndone", "T", "non-reserved"),
        ("par k=1e309\nx'=k\ndone", "k", "finite"),
        ("par k=1,k=2\nx'=k\ndone", "k", "duplicate"),
        ("par k=-2\nx'=" + "+".join(["k"] * 270) + "\ndone", "k", "line limit"),
    ]:
        with xs.ModelBuilder(source) as draft:
            with pytest.raises(xs.EngineError, match=reason):
                draft.inline_parameter(name)
            assert draft.source_bytes == source.encode()
            assert not draft.undo()

    with xs.ModelBuilder("par k=1\nx'=k\n#include external.ode\naux y=k\ndone") as draft:
        with pytest.raises(xs.EngineError) as error:
            draft.remove("par", "k")
        assert [int(n) for n in re.findall(r"line (\d+)", str(error.value))] == [2, 3, 4]


def test_rename_changes_only_definition_and_matching_references():
    original = b"# x stays in this comment\r\nx'=-gain*x+1e-2\ninit X=1\r\npar gain=2\naux x2=x*x\n@ xp=t,yp=x\nDoNe\nx trailer"
    with xs.ModelBuilder(original) as draft:
        with draft.model() as model:
            baseline = model.run(total=1, dt=0.01)["X"].tolist()
        assert draft.rename("ode", "X", "val")
        expected = b"# x stays in this comment\r\nval'=-gain*val+1e-2\ninit val=1\r\npar gain=2\naux x2=val*val\n@ xp=t,yp=val\nDoNe\nx trailer"
        assert draft.source_bytes == expected
        with draft.model() as model:
            assert model.run(total=1, dt=0.01)["VAL"].tolist() == baseline
        assert draft.undo() and draft.source_bytes == original
        assert draft.redo() and draft.source_bytes == expected


def test_rename_refuses_collisions_and_opaque_or_ambiguous_statements():
    fixtures = (
        (b"x'=-x\npar X2=1\ndone\n", "x2"),
        (b"x'=-x+Y\ndone\n", "y"),
        (b"x'=-x(t-1)\ndone\n", "val"),
        (b"x'=-x\n#include part.ode\ndone\n", "val"),
        (b"x'=-x\n@ meth=x\ndone\n", "val"),
    )
    for original, new_name in fixtures:
        with xs.ModelBuilder(original) as draft:
            with pytest.raises(xs.EngineError, match="collision, ambiguous reference or opaque"):
                draft.rename("ode", "x", new_name)
            assert draft.source_bytes == original
            assert not draft.undo()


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


def test_functions_constants_and_residuals_are_lossless():
    with xs.ModelBuilder(b"# original\r\ndone\r\n") as draft:
        for declaration in ("number k=1", "rate(q) = -k*q", "x'=rate(x)",
                            "init x=1", "@ total=1", "@ dt=.01"):
            assert draft.insert(declaration)
        assert [item.kind for item in draft.items] == [
            "comment", "number", "function", "ode", "init", "option", "option", "done",
        ]
        original = draft.source_bytes
        assert draft.number(k="2.0")
        assert draft.expression(3, "-2*k*q")
        assert draft.rename("number", "k", "gain")
        assert b"rate(q) = -2*gain*q\r\n" in draft.source_bytes
        for _ in range(3):
            assert draft.undo()
        assert draft.source_bytes == original
        for _ in range(3):
            assert draft.redo()
        with draft.model() as model:
            assert model.run()["X"][-1] == pytest.approx(0.01831564, abs=2e-6)
        with pytest.raises(xs.EngineError, match="refers"):
            draft.remove("number", "gain")

    with xs.ModelBuilder("x'=y\nsolv y=1\n0=y-x\ndone\n") as draft:
        assert draft.expression(3, "y-2*x")
        assert draft.text == "x'=y\nsolv y=1\n0=y-2*x\ndone\n"
        assert draft.undo()
        assert draft.text == "x'=y\nsolv y=1\n0=y-x\ndone\n"


def test_function_management_preserves_calls_and_rejects_ambiguous_names():
    raw = b"# keep\r\nrate(q) = -2*q\r\nx'=RATE(x)\r\ninit x=1\r\ndone\r\n"
    with xs.ModelBuilder(raw) as draft:
        for operation, diagnostic in (
                (lambda: draft.remove("function", "rate"), "refers"),
                (lambda: draft.rename("function", "rate", "q"), "ambiguous"),
                (lambda: draft.rename("function", "rate", "x"), "ambiguous")):
            with pytest.raises(xs.EngineError, match=diagnostic):
                operation()
            assert draft.source_bytes == raw
        assert draft.rename("function", "rate", "decay")
        expected = raw.replace(b"rate(q)", b"decay(q)").replace(b"RATE(x)", b"decay(x)")
        assert draft.source_bytes == expected
        with draft.model() as renamed, xs.Model.from_text(raw.decode()) as original:
            np.testing.assert_array_equal(renamed.run()["X"], original.run()["X"])
        assert draft.undo() and draft.source_bytes == raw
        assert draft.redo() and draft.source_bytes == expected
        assert draft.expression(3, "-x")
        assert draft.remove("function", "decay")
        assert b"decay" not in draft.source_bytes
        assert draft.undo() and draft.undo() and draft.source_bytes == expected
    with xs.ModelBuilder("f(q)=q\nx'=f\ndone\n") as draft:
        with pytest.raises(xs.EngineError, match="ambiguous"):
            draft.rename("function", "f", "g")


def test_guarded_edits_follow_xppaut_whitespace_and_preserve_unrelated_source():
    raw = (b"# rate stays here\r\nrate(q)=-q\r\nnumber e=2\r\n"
           b"x'=R \tA te (r a\tt e(x)) + 1 e - 3\r\ninit x=1\r\ndone\r\n")
    with xs.ModelBuilder(raw) as draft:
        revision = draft._engine.call("xppe_model_revision", draft._source)
        with pytest.raises(xs.EngineError, match="refers"):
            draft.remove("function", "rate")
        assert draft.source_bytes == raw
        assert draft._engine.call("xppe_model_revision", draft._source) == revision
        assert draft.rename("function", "rate", "f")
        expected = raw.replace(b"rate(q)", b"f(q)").replace(b"R \tA te ", b"f ").replace(b"r a\tt e(", b"f(")
        assert draft.source_bytes == expected
        with draft.model() as renamed, xs.Model.from_text(raw.decode()) as original:
            np.testing.assert_array_equal(renamed.run()["X"], original.run()["X"])
        assert draft.undo() and draft.source_bytes == raw
        assert draft.redo() and draft.source_bytes == expected
        assert draft.remove("number", "e")  # the split scientific exponent is numeric
        assert b"1 e - 3" in draft.source_bytes


def test_function_builder_refuses_shadowing_and_invalid_signatures():
    raw = b"par gain=2\nx'=-gain*x\nrate(gain)=-gain\ndone\n"
    with xs.ModelBuilder(raw) as draft:
        for name, replacement in (("gain", "rate2"), ("x", "gain")):
            kind = "par" if name == "gain" else "ode"
            with pytest.raises(xs.EngineError, match="ambiguous"):
                draft.rename(kind, name, replacement)
        assert draft.source_bytes == raw
    with xs.ModelBuilder() as draft:
        for declaration in ("f(q,Q)=q", "f(a,b,c,d,e,f,g,h,i,j)=a",
                            "g(q,)=q", "number rate=1/3", "number rate=1e999"):
            with pytest.raises(xs.EngineError, match="supported declaration"):
                draft.insert(declaration)
        assert draft.source_bytes == b"done\n"


@pytest.mark.parametrize("name", ["sIn", "cos", "EXP", "pi", "IF", "Normal", "ran", "min",
                                  "arg1", "Arg20", "t", "mouse_vy", "BESSELIS"])
def test_builtin_rename_or_insert_preserves_draft_and_undo(name):
    with xs.ModelBuilder("rate(q)=q*q\nx'=RATE(x)\ninit x=.1\ndone\n") as draft:
        assert draft.rename("function", "rate", "time")
        before = draft.source_bytes
        revision = draft._engine.call("xppe_model_revision", draft._source)
        with pytest.raises(xs.EngineError):
            draft.rename("function", "time", name)
        with pytest.raises(xs.EngineError):
            draft.insert(f"{name}(q)=q")
        assert draft.source_bytes == before
        assert draft._engine.call("xppe_model_revision", draft._source) == revision
        assert draft.undo() and draft.text.startswith("rate(q)=q*q\n")


@pytest.mark.parametrize(
    "declarations, handwritten",
    [
        (
            ("x'=-a*x", "par a=.5", "init x=2", "@ total=4", "@ dt=.01"),
            "par a=.5\ninit x=2\nx'= -a*x\n@ total=4,dt=.01\n",
        ),
        (
            ("x'=r*x*(1-x/k)", "par r=1", "par k=10", "init x=1",
             "aux half=x/2", "@ total=5", "@ dt=.01"),
            "par r=1,k=10\ninit x=1\nx'= r*x*(1-x/k)\naux half=x/2\n@ total=5,dt=.01\n",
        ),
        (
            ("x(t+1)=r*x*(1-x)", "par r=2", "init x=.25",
             "@ meth=discrete", "@ dt=1", "@ total=10"),
            "par r=2\ninit x=.25\nx(t+1)= r*x*(1-x)\n@ meth=discrete,dt=1,total=10\n",
        ),
        (
            ("v'=v-v^3/3-w+i", "w'=eps*(v+a-b*w)", "par i=.5", "par a=.7",
             "par b=.8", "par eps=.08", "init v=-1", "init w=1",
             "@ total=40", "@ dt=.05"),
            "v'=v-v^3/3-w+i\nw'=eps*(v+a-b*w)\npar i=.5,a=.7,b=.8,eps=.08\n"
            "init v=-1,w=1\n@ total=40,dt=.05\n",
        ),
        (
            ("x'=-y", "init x=3", "solv y=1", "solve z=0", "0=y+z-2", "0=y-z",
             "aux yout=y", "aux zout=z", "@ total=2", "@ dt=.01", "@ newt_tol=1e-9"),
            "init x=3\nx'= -y\nsolv y=1\nsolve z=0\n0=y+z-2\n0=y-z\n"
            "aux yout=y\naux zout=z\n@ total=2,dt=.01,newt_tol=1e-9\n",
        ),
        (
            ("x'=y", "y'=-spring(x)", "number strength=1", "spring(q)=strength*q",
             "init x=1", "init y=0", "@ total=5", "@ dt=.01"),
            "number strength=1\nspring(q) = strength*q\nx'=y\ny'=-spring(x)\n"
            "init x=1,y=0\n@ total=5,dt=.01\n",
        ),
    ],
    ids=["decay", "logistic", "map", "fitzhugh-nagumo", "algebraic", "harmonic"],
)
def test_structural_edits_preserve_model_family_dynamics(declarations, handwritten):
    with xs.ModelBuilder(b"# source\r\ndone\r\n") as draft:
        for declaration in declarations:
            assert draft.insert(declaration)
        expected = ("\r\n".join(("# source", *declarations, "done")) + "\r\n").encode()
        assert draft.source_bytes == expected
        assert draft.insert("number proberate=3")
        assert draft.insert("aux probeaux=proberate")
        with pytest.raises(xs.EngineError, match="refers"):
            draft.remove("number", "proberate")
        assert draft.rename("number", "proberate", "probeunit")
        assert draft.undo() and draft.redo()
        assert draft.remove("aux", "probeaux")
        assert draft.remove("number", "probeunit")
        assert draft.source_bytes == expected
        with draft.model() as edited, xs.Model.from_text(handwritten + "done\n") as original:
            left, right = edited.run(), original.run()
            assert left.columns == right.columns
            for column in left.columns:
                np.testing.assert_array_equal(left[column], right[column])


def test_opaque_model_family_keeps_scalar_edits_and_rejects_structural_edits():
    source = xs.example("lecar.ode")
    with xs.ModelBuilder.from_file(source) as draft:
        expected = draft.source_bytes
        with pytest.raises(xs.EngineError, match="opaque"):
            draft.insert("number probeunit=3")
        with pytest.raises(xs.EngineError, match="opaque"):
            draft.rename("par", "iapp", "drive")
        assert draft.source_bytes == expected
        assert draft.par(iapp=.12)
        with draft.model() as edited, xs.load(source) as original:
            left, right = edited.run(), original.run(iapp=.12)
            assert left.columns == right.columns
            for column in left.columns:
                np.testing.assert_array_equal(left[column], right[column])
        assert draft.undo()
        assert draft.source_bytes == expected
