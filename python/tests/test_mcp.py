"""The MCP server for coding agents (xpplab.mcp).

Each tool is called in-process through the Session that the server wraps;
these tests need only NumPy (and matplotlib for the plots). The server
itself, its schemas and resources, and one real round trip over stdio with
the SDK's own client need the ``mcp`` package and are skipped without it.
"""
import asyncio
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs
from xpplab.mcp import Session, ToolError
from xpplab.mcp.diagnose import definition_line, diagnose
from xpplab.studies import read_grid, run_grid

ROOT = Path(__file__).resolve().parents[2]
ODE = ROOT / "engine" / "xppaut" / "ode"

CLOCK = """\
# radial isochron clock: the limit cycle is the unit circle, period 2*pi/w
x'=x-w*y-x*(x^2+y^2)
y'=y+w*x-y*(x^2+y^2)
par w=1
init x=1,y=0
@ total=100,dt=0.01
done
"""

WELL = """\
# a damped particle in a double well: a saddle at 0, stable foci at +-1
x'=y
y'=x-x^3-c*y
par c=0.1
init x=0.2,y=0
@ total=100
done
"""

TOOLS = {"check_model", "describe_model", "find_examples", "import_sbml", "simulate",
         "ensemble", "equilibria", "saddle_manifolds", "find_equilibria", "equilibrium_study", "equilibrium_sweep",
         "delay_spectrum",
         "sweep", "continuation", "spectrum", "lyapunov",
         "lyapunov_spectrum", "scientific_report", "limit_cycle", "phase_response", "asymptotic_phase", "isochrons",
         "phase_model", "phase_locks", "fit", "estimate_parameters", "calibrate",
         "calibration_study", "bvp", "linearize",
         "place_poles", "lqr", "root_locus", "sensitivity", "plot_simulation",
         "plot_phase_plane", "plot_bifurcation", "plot_table", "sweep_path", "sweep_study",
         "sweep_grid", "grid_study",
         "equilibrium_basins", "basin_study", "basin_returns", "app_status", "app_command", "app_run"}


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setenv("XPPLAB_EXAMPLES", str(ODE))
    s = Session(workdir=tmp_path / "out", cwd=tmp_path)
    yield s
    s.close()


def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text)
    return str(p)


# -- checking and describing models ------------------------------------------

def test_check_model_example(session):
    r = session.check_model("lecar.ode")
    assert r["ok"] and r["origin"] == "example"
    assert r["variables"] == ["V", "W"]
    assert "iapp" in r["parameters"] and "hopf" in r["parameter_sets"]
    assert "xs.load(" in r["python"]


@pytest.mark.parametrize("text, line, name, hint", [
    ("x' = -x + sinn(y)\ny' = x\npar a=1\ndone\n", 1, "SINN", "SIN"),
    ("# c\npar a=1\n\nx' = -a*x\ny' = 3*/x\ninit x=1\ndone\n", 5, None, "malformed"),
    ("x' = -x\nx' = y\ny'=1\ndone\n", 2, "X", "twice"),
    ("x' = -x + q\ny' = x\ndone\n", 1, "Q", "declare"),
    ("x' = -x*(1+y\ny' = x\ndone\n", 1, None, None),
])
def test_check_model_errors_have_lines(session, tmp_path, text, line, name, hint):
    r = session.check_model(write(tmp_path, "bad.ode", text))
    assert r["ok"] is False
    err = r["errors"][0]
    assert err["line"] == line
    assert err["source"] == text.splitlines()[line - 1]
    if name:
        assert err["name"] == name
    if hint:
        assert hint.lower() in err["hint"].lower()


def test_check_model_inline_text_and_warnings(session):
    r = session.check_model("x' = ln(x)\npar a=, b=2\ninit x=0\ndone\n")
    assert r["ok"] and r["origin"] == "text"
    assert Path(r["path"]).is_file()
    joined = " ".join(r["warnings"])
    assert "a has no value" in joined
    assert "not finite" in joined


@pytest.mark.parametrize("ending, warned", [
    ("done\n", False), ("d\n", False), ("D\n", False),
    ("dy/dt = -x\n", True), ("", True)])
def test_check_model_accepts_the_ways_xppaut_ends_a_model(session, ending, warned):
    r = session.check_model("x' = -x\ninit x=1\n" + ending)
    assert r["ok"]
    assert any("done" in w for w in r["warnings"]) == warned


def test_other_tools_explain_a_broken_model(session, tmp_path):
    with pytest.raises(ToolError, match="line 1.*Call check_model"):
        session.simulate(write(tmp_path, "bad.ode", "x' = -x + q\ndone\n"))


def test_unknown_model_is_explained(session):
    with pytest.raises(ToolError, match="find_examples"):
        session.simulate("no-such-model.ode")


def test_definition_line_finds_arrays():
    text = "par k=1\nx[1..5]' = -k*x[j]\naux tot=x1+x2\ndone\n"
    assert definition_line(text, "X3") == 2
    assert definition_line(text, "tot") == 3


def test_diagnose_without_a_line():
    r = diagnose("x'=1\ndone\n", "could not load m.ode: something odd", "")
    assert r == {"message": "something odd"}


def test_describe_model(session):
    r = session.describe_model("lecar.ode")
    assert r["parameters"]["iapp"] == pytest.approx(0.05)
    assert r["initial_conditions"]["V"] == pytest.approx(-0.144)
    assert r["options"]["meth"] == "rungekutta"
    assert r["auto_settings"]["parmax"] == pytest.approx(0.5)
    assert "Morris-Lecar" in r["description"]


def test_examples_and_manual_are_found(monkeypatch):
    """From a checkout they come from the repository, from a wheel from the
    package (engine/CMakeLists.txt installs them)."""
    from xpplab.mcp.session import doc_path, examples_dir
    monkeypatch.delenv("XPPLAB_EXAMPLES", raising=False)
    assert (examples_dir() / "lecar.ode").is_file()
    assert doc_path("odefile.md") and doc_path("auto.md")


def test_find_examples(session):
    r = session.find_examples("lorenz")
    assert any(e["name"] == "lorenz.ode" for e in r["examples"])
    assert session.find_examples("", limit=3)["matches"] > 100


# -- simulation -----------------------------------------------------------------

SOLVER_NAMES = (ROOT / "tests" / "models" / "solver_names.ode").read_text()


def test_simulate_distinguishes_options_and_values(session):
    options = dict(dt=.0625, nout=1, maxstor=64, meth="euler")
    result = session.simulate(SOLVER_NAMES, values={"dt": 3}, options=options, points=17)
    assert result["arrays"]["X"] == list(3 * np.arange(17) / 16)
    assert "m.set_options(" in result["python"]
    namespace = {}
    exec(result["python"], namespace)
    np.testing.assert_array_equal(namespace["sol"]["X"], result["arrays"]["X"])
    namespace["m"].close()
    for bad in (dict(dt=.03125, poivar="nope"), dict(dt=True), dict(poimap="typo"),
                dict(dt=.1, DT=.2), dict(dt=None), dict(dt=[1])):
        with pytest.raises(ToolError):
            session.simulate(SOLVER_NAMES, options=bad)
    with pytest.raises(ToolError, match="both values and options"):
        session.simulate(SOLVER_NAMES, values={"total": 2}, options={"TOTAL": .5})
    with pytest.raises(ToolError, match="both values and options"):
        session.simulate(SOLVER_NAMES, values={"njmp": 2}, options={"NOUT": 1})
    with pytest.raises(ToolError, match="repeated numerical"):
        session.simulate(SOLVER_NAMES, options={"toler": .2, "TOL": .1})
    alias = session.simulate(SOLVER_NAMES, values={"nout": .3}, options={"NJMP": 4}, points=17)
    assert alias["arrays"]["X"] == [0, 1, 2]
    again = session.simulate(SOLVER_NAMES, points=17)
    assert again["arrays"]["X"] == [0, .5, 1, 1.5, 2]
    assert session.describe_model(SOLVER_NAMES)["parameters"]["meth"] == .4


def test_simulate_values_apply_to_one_call_only(session):
    r = session.simulate("lecar.ode", values={"iapp": 0.3, "total": 300}, points=5)
    assert r["t"] == [0.0, 300.0]
    assert r["termination"] == "completed"
    assert r["diagnostics"]["requested_end_time"] == r["diagnostics"]["last_sample_time"] == 300
    assert r["behaviour"]["kind"] == "steady state"
    assert len(r["arrays"]["T"]) == 5
    assert r["columns"]["CUR"]["max"] == pytest.approx(0.3)
    assert "m.set(iapp=0.3, total=300)" in r["python"]
    # The values were restored afterwards.
    d = session.describe_model("lecar.ode")
    assert d["parameters"]["iapp"] == pytest.approx(0.05)
    assert d["options"]["total"] == pytest.approx(30)
    # The CSV holds the whole run, identical to the package's.
    data = np.genfromtxt(r["csv"], delimiter=",", names=True)
    with xs.load(ODE / "lecar.ode") as m:
        sol = m.run(iapp=0.3, total=300)
    assert np.array_equal(data["V"], sol["V"])


def test_simulate_recognises_a_limit_cycle(session):
    r = session.simulate(CLOCK)
    assert r["behaviour"]["kind"] == "periodic"
    assert r["behaviour"]["period"] == pytest.approx(2 * np.pi, rel=1e-3)


def test_simulate_exposes_bound_and_solver_failures(session):
    with pytest.warns(RuntimeWarning, match="out of bounds"):
        partial = session.simulate("lecar.ode", values={"bound": .1})
    assert partial["termination"] == "bound" and partial["failure"]
    assert partial["diagnostics"]["message"] == partial["failure"]
    assert "behaviour" not in partial
    with pytest.raises(ToolError, match="Integration incomplete") as failure:
        session.simulate("lecar.ode", values={"meth": "gear", "dt": .1, "dtmin": .2})
    assert failure.value.diagnostics["status"] == "failed"
    assert '"samples": 1' in str(failure.value)


def test_simulate_reports_a_completed_run_without_stored_samples(session):
    result = session.simulate("x'=1\n@ total=2,trans=5\ndone\n", points=5)
    assert result["points"] == 0 and result["t"] == []
    assert result["columns"] == {"X": {}} and result["arrays"] == {"T": [], "X": []}
    assert Path(result["csv"]).read_text().splitlines() == ["T,X"]
    info = result["diagnostics"]
    assert info["status"] == "completed" and info["last_sample_time"] is None
    assert info["samples"] == 0 and info["requested_end_time"] == 2


def test_simulate_reports_bad_names(session):
    with pytest.raises(ToolError, match="not a parameter, variable or option.*iapp"):
        session.simulate("lecar.ode", values={"iap": 1})
    with pytest.raises(ToolError, match="AUTO setting"):
        session.simulate("lecar.ode", values={"parmax": 1})
    # Options and initial conditions are accepted, whatever their case.
    session.simulate("lecar.ode", values={"TOTAL": 5, "v": 0.1, "Meth": "stiff"})
    with pytest.raises(ToolError, match="unknown method"):
        session.simulate("lecar.ode", values={"meth": "magic"})
    with pytest.raises(ToolError, match="no column 'Q'"):
        session.simulate("lecar.ode", columns=["Q"])
    with pytest.raises(ToolError, match="no parameter set"):
        session.simulate("lecar.ode", parameter_set="nope")


def test_edited_file_is_reloaded(session, tmp_path):
    path = write(tmp_path, "m.ode", "x'=-a*x\npar a=1\ninit x=1\ndone\n")
    assert session.describe_model(path)["parameters"]["a"] == 1
    Path(path).write_text("x'=-a*x\npar a=2\ninit x=1\ndone\n")
    assert session.describe_model(path)["parameters"]["a"] == 2


def test_equilibria_with_guesses(session):
    r = session.equilibria(WELL, guesses=[{"x": 1}, {"x": -1}, {"x": 0.9}])
    eqs = sorted(r["equilibria"], key=lambda e: e["values"]["X"])
    assert [round(e["values"]["X"], 6) for e in eqs] == [-1, 0, 1]
    assert [e["kind"] for e in eqs] == ["stable focus", "saddle", "stable focus"]
    saddle = eqs[1]["eigenvalues"]
    assert saddle[0][0] > 0 > saddle[1][0]


def test_saddle_manifold_samples_and_diagnostics_replay(session):
    src = "par a=1\nx'=a*x+4*y\ny'=-2*y\n@ total=2,dt=.125,meth=rungekutta\ndone\n"
    result = session.saddle_manifolds(src, guess={"x": 0.}, values={"a": 1.},
                                      options={"dt": 1/256, "total": .25})
    assert result["status"] == "completed" and result["expected_branches"] == 4
    assert result["equilibrium"]["kind"] == "saddle"
    assert result["equilibrium"]["evidence"]["unstable_count"] == 1
    assert len({b["csv"] for b in result["branches"]}) == 4
    json.dumps(result, allow_nan=False)
    space = {}
    try:
        exec(result["python"], space)
        for rec, (kind, run) in zip(result["branches"], space["branches"], strict=True):
            assert rec["direction"] == kind and rec["diagnostics"] == run.diagnostics
            assert rec["termination"] == "completed" and rec["points"] == 65
            assert rec["diagnostics"]["manifold"] == kind
            samples = np.loadtxt(rec["csv"], delimiter=",", skiprows=1)
            np.testing.assert_array_equal(samples, run.to_numpy())
            rate = 1. if kind == "unstable" else -2.
            np.testing.assert_allclose(samples[:, 1], samples[0, 1]*np.exp(rate*samples[:, 0]), rtol=2e-7)
            ratio = 0. if kind == "unstable" else -.75
            np.testing.assert_allclose(samples[:, 2], ratio*samples[:, 1], atol=1e-10)
    finally:
        space["m"].close()
    digest = result["branches"][2]["samples_sha256"]
    for script, message in [(result["python"].replace(digest, "-"*64), "samples changed"),
                            (result["python"].replace("expected_root = ('saddle'", "expected_root = ('node'"),
                             "uncertainty changed")]:
        space = {}
        try:
            with pytest.raises(ValueError, match=message):
                exec(script, space)
        finally:
            space["m"].close()


def test_saddle_manifolds_distinguish_partial_absent_and_forward_only(session):
    bounded = "x'=x\ny'=-2*y\n@ total=3,dt=.125,bound=.0126\ndone\n"
    prefix = session.saddle_manifolds(bounded)
    assert prefix["status"] == "partial" and len(prefix["branches"]) == 4
    assert all(b["points"] == 1 and b["termination"] == "bound" for b in prefix["branches"])
    neutral = session.saddle_manifolds("x'=-y\ny'=x\ndone\n")
    assert neutral["status"] == "unresolved" and neutral["branches"] == []
    assert session.saddle_manifolds("x'=-x\ny'=-2*y\ndone\n")["status"] == "not_saddle"
    high = session.saddle_manifolds("x'=-x\ny'=-2*y\nu'=u\nv'=2*v\ndone\n")
    assert high["status"] == "no_one_dimensional_side" and not high["branches"]
    mapped = session.saddle_manifolds("x(t+1)=.5*x\ny(t+1)=-2*y\n@ meth=discrete,total=3,dt=1\ndone\n")
    assert mapped["status"] == "forward_only" and mapped["expected_branches"] == 2
    assert all(b["t"] == [0., 3.] and b["direction"] == "unstable" for b in mapped["branches"])
    assert "inverse map" in mapped["warnings"][0]
    for guess in ({"x": 0, "X": 1}, {"z": 0}, {"x": False}, {"y": float("inf")}, [1, 0]):
        with pytest.raises(ToolError):
            session.saddle_manifolds(bounded, guess=guess)


@pytest.mark.parametrize("opts", ["dt=.125,total=.001", "dt=.125,total=.25,t0=1e8",
                                  "dt=.125,total=.25,t0=1e19"])
def test_saddle_without_resolved_sample_times_is_partial(session, opts):
    r = session.saddle_manifolds(f"x'=x\ny'=-2*y\n@ meth=rungekutta,{opts}\ndone\n")
    assert r["status"] == "partial"
    assert any("advancing" in msg for msg in r["warnings"])


def test_saddle_requires_the_output_coordinates(session):
    with pytest.raises(ToolError, match="Include X"):
        session.saddle_manifolds("x'=x\ny'=-2*y\nonly y\ndone\n")


def test_equilibria_match_the_package(session):
    r = session.equilibria("lecar.ode", parameter_set="hopf")
    with xs.load(ODE / "lecar.ode") as m:
        m.apply_set("hopf")
        eq = m.equilibrium()
    (e,) = r["equilibria"]
    assert e["values"]["V"] == pytest.approx(eq["V"], rel=1e-7)
    assert e["stable"] == eq.stable


@pytest.mark.parametrize("meth,measure", [("euler", "min"), ("rungekutta", "max")])
def test_sweep_grid_matches_model_and_replay(session, meth, measure):
    options = {"total": 3, "dt": .03125, "meth": meth}
    result = session.sweep_grid("lecar.ode", "IAPP", .2, .05, "v", -.2, -.1, "v",
                                steps=3, steps2=2, transient=.5, values=options,
                                parameter_set="hopf", measure=measure)
    assert result["complete"] and result["runs"] == result["requested_runs"] == 6
    assert result["shape"] == [2, 3] and not result["table"]["truncated"]
    x, y = np.linspace(.2, .05, 3), np.linspace(-.2, -.1, 2)
    with xs.load(ODE / "lecar.ode") as m:
        m.apply_set("hopf")
        m.set(**options)
        expected = m.sweep_grid("iapp", x, "V", y,
                                measure=lambda s: getattr(s["V"][s.t >= .5], measure)())
    rows = np.column_stack((np.tile(x, 2), np.repeat(y, 3), expected.ravel()))
    study = read_grid(result["study"])
    assert study.source == (ODE / "lecar.ode").read_bytes()
    assert study.record["settings"]["options"]["METH"] == meth
    assert study.record["settings"]["parameter_set"] == "hopf"
    np.testing.assert_array_equal(study.values, expected)
    assert (study.status == "measured").all()
    assert result["table"]["columns"] == ["iapp", "V", "V_" + measure]
    np.testing.assert_array_equal(result["table"]["rows"], rows)
    exported = np.loadtxt(result["csv"], delimiter=",", skiprows=1, usecols=(0, 1, 2))
    np.testing.assert_array_equal(exported, rows)
    replay = {}
    exec(result["python"], replay)
    try:
        np.testing.assert_array_equal(replay["measurements"], expected)
    finally:
        replay["m"].close()
    cached = session._entry("lecar.ode")[0].model
    with xs.load(ODE / "lecar.ode") as clean:
        for name in ("iapp", "V", "phi", "meth", "dt", "total"):
            assert cached.get(name) == clean.get(name)


def test_sweep_grid_preserves_only_completed_cells(session, tmp_path):
    path = write(tmp_path, "range.ode", "par k=1\nx'=k\n@ total=2,dt=.125,bound=3\ndone\n")
    with pytest.warns(RuntimeWarning, match="bounds"):
        result = session.sweep_grid(path, "k", 0, 1, "x", 0, 2, "X", steps=2, steps2=2)
    assert not result["complete"] and result["runs"] == 3 and result["requested_runs"] == 4
    assert result["table"]["rows"] == [[0, 0, 0], [1, 0, 2], [0, 2, 2]]
    assert result["failed_trial"]["values"] == {"k": 1, "X": 2}
    assert result["failed_trial"]["diagnostics"]["status"] == "bound"
    study = read_grid(result["study"])
    assert study.status.tolist() == [["measured", "measured"], ["measured", "failed"]]
    assert np.isnan(study.values[-1, -1])
    assert len(Path(result["csv"]).read_text().splitlines()) == 4
    replay = {}
    with pytest.warns(RuntimeWarning, match="bounds"):
        exec(result["python"], replay)
    try:
        assert replay["measurements"] == (0, 2, 2)
        assert replay["failed_coordinates"] == result["failed_trial"]["values"]
    finally:
        replay["m"].close()
    empty = session.sweep_grid(path, "k", 0, 1, "x", 0, 1, "X", transient=3, steps=2, steps2=2)
    assert empty["runs"] == 0 and not empty["table"]["rows"]
    assert "excludes all stored samples" in empty["failed_trial"]["message"]
    assert read_grid(empty["study"]).status.tolist() == [["failed", "unrun"], ["unrun", "unrun"]]


def test_period_grid_distinguishes_a_rest_state_and_replays(session, tmp_path):
    oscillator = "par w=1\nx'=y\ny'=-w*w*x\ninit x=1,y=0\n@ total=32,dt=.01,meth=rungekutta\ndone\n"
    result = session.sweep_grid(oscillator, "w", 1, 2, "X", 0, 1, "X",
                                steps=2, steps2=2, measure="period")
    json.dumps(result, allow_nan=False)
    study = read_grid(result["study"])
    assert result["complete"] and result["unresolved"] == 2
    assert result["table"]["rows"][0][-1] is None
    assert study.status.tolist() == [["unresolved"] * 2, ["measured"] * 2]
    np.testing.assert_allclose(study.values[1], [2*np.pi, np.pi], atol=2e-5, rtol=0)
    replay = {}
    exec(result["python"], replay)
    try:
        np.testing.assert_array_equal(replay["measurements"], study.values)
    finally:
        replay["m"].close()
    spans = run_grid(oscillator, ("w", 1, 2, 2), ("X", 0, 1, 2), "X",
                     measure="peak_to_peak", workdir=tmp_path)
    np.testing.assert_allclose(spans.values, [[0, 0], [2, 2]], atol=2e-4, rtol=0)


@pytest.mark.parametrize("kwargs,message", [
    ({"steps": 21, "steps2": 20}, "400"), ({"steps": 1}, "at least 2"),
    ({"steps2": 2.5}, "integers"), ({"start": np.nan}, "finite"),
    ({"stop2": np.inf}, "finite"), ({"transient": -1}, "nonnegative"),
    ({"measure": "other"}, "measure"), ({"parameter2": "IAPP"}, "different"),
    ({"parameter": "missing"}, "initial condition"), ({"variable": "missing"}, "output variable"),
])
def test_sweep_grid_rejects_bad_requests(session, kwargs, message):
    args = dict(model="lecar.ode", parameter="iapp", start=0, stop=1, parameter2="gca",
                start2=1, stop2=2, variable="V")
    with pytest.raises(ToolError, match=message):
        session.sweep_grid(**{**args, **kwargs})


def test_sweep_grid(session):
    pytest.importorskip("mcp")
    from xpplab.mcp import create_server
    server = create_server(session)
    request = dict(model="lecar.ode", parameter="iapp", start=0, stop=.2, parameter2="gca",
                   start2=.9, stop2=1, variable="cur", steps=8, steps2=4,
                   values={"total": 1, "meth": "euler"})
    result = json.loads(_text(asyncio.run(server.call_tool("sweep_grid", request))))
    assert result["runs"] == 32 and result["table"]["truncated"]
    assert len(result["table"]["rows"]) == 30
    with xs.load(ODE / "lecar.ode") as m:
        expected = m.sweep_grid("iapp", np.linspace(0, .2, 8), "gca", np.linspace(.9, 1, 4),
                                measure=lambda s: s["CUR"].max(), **request["values"])
    actual = np.loadtxt(result["csv"], delimiter=",", skiprows=1, usecols=2)
    np.testing.assert_array_equal(actual, expected.ravel())


def test_sweep(session):
    r = session.sweep("lecar.ode", "iapp", 0.0, 0.5, steps=6,
                      parameter_set="hopf", values={"total": 300},
                      transient=200, variables=["V"])
    assert r["runs"] == 6 and len(r["table"]["rows"]) == 6
    regimes = [x["regime"] for x in r["regimes"]]
    assert "steady" in regimes and "periodic" in regimes
    with xs.load(ODE / "lecar.ode") as m:
        m.apply_set("hopf")
        vmax = m.sweep("iapp", np.linspace(0, 0.5, 6), total=300,
                       measure=lambda s: s["V"][s.t >= 200].max())
    got = [row[1] for row in r["table"]["rows"]]
    assert got == pytest.approx(vmax, rel=1e-5)


@pytest.mark.parametrize(("values", "kept"), [([1, 2], 1), ([2, 3], 0)])
@pytest.mark.parametrize("explicit_grid", [True, False])
def test_measured_sweep_exports_only_completed_trials(session, tmp_path, values, kept, explicit_grid):
    path = write(tmp_path, "range.ode", "par k=1\nx'=k\n@ total=2,dt=.125,bound=3\ndone\n")
    grid_args = {"at": values} if explicit_grid else {"start": values[0], "stop": values[1], "steps": 2}
    with pytest.warns(RuntimeWarning, match="bounds"):
        result = session.sweep(path, "k", variables=["X"], **grid_args)
    assert not result["complete"] and result["runs"] == kept and result["requested_runs"] == 2
    failed = result["failed_trial"]
    assert failed["values"] == {"k": 2} and failed["index"] == kept + 1
    assert failed["diagnostics"]["status"] == "bound" and failed["diagnostics"]["last_sample_time"] == 1.5
    assert len(result["table"]["rows"]) == len(result["coverage"]) == kept
    if kept:
        assert result["table"]["rows"][0][1] == 2 and result["coverage"][0]["status"] == "completed"
    assert len(Path(result["csv"]).read_text().splitlines()) == kept + 1
    replay = {}
    with pytest.warns(RuntimeWarning, match="bounds"):
        exec(result["python"], replay)
    try:
        assert replay["grid"].tolist() == values and replay["maxmin"].shape == (kept, 2)
        assert replay["failed_coordinates"] == failed["values"]
        assert replay["failed_diagnostics"] == failed["diagnostics"]
        assert replay["failed_trajectory"].t[-1] == 1.5
        assert len(replay["completed_coordinates"]) == kept
    finally:
        replay["m"].close()
    recovered = session.sweep(path, "k", at=[0, 1], variables=["X"])
    assert recovered["complete"] and recovered["runs"] == recovered["requested_runs"] == 2


@pytest.mark.parametrize(("source", "at", "transient", "kept", "samples", "reason"), [
    ("par r=1\nx'=r\n@ total=2,dt=.125,poimap=section,poivar=x,poipln=.9,poisgn=1\ndone",
     [1, .25], 0, 1, 0, "stored no samples"),
    ("par r=1\nx'=r\n@ total=2,dt=.125\ndone",
     [1], 3, 0, 17, "excludes all stored samples"),
    ("par r=1\nx'=r*y\ny'=-r*x\ninit x=0,y=1\n@ total=21,dt=.01,poimap=period,poivar=x,poisgn=1\ndone",
     [1], 0, 0, 2, "return-interval"),
])
def test_sweep_window_refusals_keep_valid_rows_and_replay_physical_coverage(
        session, tmp_path, source, at, transient, kept, samples, reason):
    path = write(tmp_path, "observation.ode", source)
    result = session.sweep(path, "r", at=at, transient=transient, variables=["X"])
    failed = result["failed_trial"]
    assert not result["complete"] and result["runs"] == kept and result["requested_runs"] == len(at)
    assert failed["diagnostics"]["status"] == "completed" and failed["diagnostics"]["samples"] == samples
    assert reason in failed["message"] and len(result["table"]["rows"]) == kept
    if kept:
        assert result["table"]["rows"][0][1] == pytest.approx(.9)
    replay = {}
    exec(result["python"], replay)
    try:
        assert replay["grid"].tolist() == at and replay["maxmin"].shape == (kept, 2)
        assert replay["failed_diagnostics"] == failed["diagnostics"]
        assert replay["failure_reason"] == failed["message"]
        assert len(replay["failed_trajectory"]) == samples
    finally:
        replay["m"].close()


@pytest.mark.parametrize(("values", "complete"), [([0, .1], True), ([0, 1], False)])
@pytest.mark.parametrize("lyapunov", [False, True])
def test_sweep_replay_reproduces_every_multivariable_column(session, tmp_path, values, complete, lyapunov):
    source = ("par k=0\nx'=2*y\ny'=-.5*x\nz'=k\ninit x=-2,y=0,z=0\n"
              "@ total=25,dt=.05,bound=9\ndone")
    path = write(tmp_path, "three_states.ode", source)
    result = session.sweep(path, "k", at=values, variables=["X", "Y"], lyapunov=lyapunov)
    replay = {}
    exec(result["python"], replay)
    try:
        assert result["complete"] == complete and result["coverage"] == replay["coverage"]
        count = len(values) if complete else len(values) - 1
        assert replay["completed_coordinates"] == tuple((v,) for v in values[:count])
        names = ["k", "X_max", "X_min", "Y_max", "Y_min", "period", "cycles"]
        if lyapunov:
            names.append("lyapunov")
            np.testing.assert_array_equal(replay["lyap"], replay["table"]["lyapunov"])
        assert names == list(replay["table"]) == result["table"]["columns"]
        with Path(result["csv"]).open(newline="") as stream:
            records = list(csv.DictReader(stream))
        for col in names:
            np.testing.assert_array_equal(replay["table"][col], [float(row[col]) for row in records])
        np.testing.assert_array_equal(replay["maxmin"], np.column_stack((replay["table"]["X_max"],
                                                                       replay["table"]["X_min"])))
        np.testing.assert_allclose(replay["table"]["period"], 2 * np.pi, atol=1e-4)
        # x=-2*cos(t), y=sin(t), with four rising midrange crossings
        # from pi/2 to pi/2+6*pi inside this 25-unit observation window.
        np.testing.assert_allclose(replay["table"]["X_min"], -2, atol=1e-4)
        np.testing.assert_allclose(replay["table"]["Y_max"], 1, atol=1e-3)
        assert all(replay["table"]["cycles"] == 4)
        if not complete:
            assert replay["failed_coordinates"] == {"k": 1}
            assert replay["failed_diagnostics"] == result["failed_trial"]["diagnostics"]
            prefix = replay["failed_trajectory"]
            np.testing.assert_array_equal(prefix["Z"], prefix.t)  # z'=1 on the failed trial
            assert 0 <= 9 - prefix.t[-1] <= .05 + np.spacing(np.float32(9))
    finally:
        replay["m"].close()


def test_sweep_coordinate_survives_a_measurement_name_collision(session, tmp_path):
    path = write(tmp_path, "named_period.ode", "par period=1\nx'=period\n@ total=2,dt=.125\ndone")
    result = session.sweep(path, "period", at=[1, 2], variables=["X"])
    replay = {}
    exec(result["python"], replay)
    try:
        assert result["table"]["columns"][0] == "period_value"
        assert replay["table"]["period_value"].tolist() == [1, 2]
        assert not np.isfinite(replay["table"]["period"]).any()
    finally:
        replay["m"].close()


def test_backward_sweep_replay_counts_physically_rising_crossings(session, tmp_path):
    # x=-2*cos(t), y=sin(t). On [-21.5,-.25] there are three rising and
    # four falling midrange crossings, so reversing the count is observable.
    source = ("par rate=1\nx'=2*rate*y\ny'=-.5*rate*x\ninit x=-2,y=0\n"
              "@ total=21.5,dt=-.025\ndone")
    path = write(tmp_path, "backward.ode", source)
    result = session.sweep(path, "rate", at=[1], variables=["X", "Y"], transient=.25)
    replay = {}
    exec(result["python"], replay)
    try:
        assert result["complete"] and replay["coverage"] == result["coverage"]
        row = dict(zip(result["table"]["columns"], result["table"]["rows"][0]))
        for column, value in row.items():
            assert replay["table"][column][0] == pytest.approx(value, rel=5e-6)
        assert replay["table"]["cycles"].tolist() == [3]
        assert replay["table"]["period"][0] == pytest.approx(2 * np.pi, abs=1e-5)
        assert replay["coverage"][0]["last_sample_time"] == -21.5
    finally:
        replay["m"].close()


# -- AUTO -------------------------------------------------------------------------

def test_check_missed_hopf_with_full_history_and_no_new_rows(session):
    from dataclasses import asdict

    source = str(ROOT / "examples/studies/sheared-floquet/sheared.ode")
    controls = dict(epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12,
                    ds=.013, dsmax=.013, iads=0, nmax=17, npr=6)
    r = session.continuation(source, parameter="a", values={"sense": -.03}, settings=controls)
    intervals = r["hopf_brackets"]
    assert intervals["count"] == intervals["without_label"] == 1
    b, = intervals["intervals"]
    assert b["row"] == b["last"] + 1 and not b["label"]
    assert any("refine-hopf" in hint and f"row={b['row']}" in hint for hint in r["next"])
    csv_rows = list(csv.DictReader(Path(r["csv"]).read_text().splitlines()))
    assert float(csv_rows[b["last"]]["auto_row"]) == b["row"]
    for kw in (dict(row=True), dict(row=0), dict(row=b["row"]-1), dict(row=b["row"], reset=True),
               dict(row=b["row"], from_label=2), dict(row=1000), dict(row=b["row"], values={"a": 0})):
        with pytest.raises(ToolError, match="row"):
            session.continuation(source, action="refine-hopf", **kw)
    with pytest.raises(ToolError, match="row"):
        session.continuation(source, parameter="a", row=b["row"])
    with pytest.raises(ToolError, match="C engine"):
        session.continuation(source, action="refine-hopf", row=b["row"], backend="rust")
    # Change the companion pair, then return to the earlier unlabelled row.
    second = session.continuation(source, parameter="a", values={"sense": 0}, settings=controls)
    later, = second["hopf_brackets"]["intervals"]
    assert later["row"] > r["branch"]["points"]
    with pytest.raises(ToolError, match="another mode"):
        session.continuation(source, action="refine-hopf", row=later["row"])
    h = session.continuation(source, action="refine-hopf", row=b["row"])
    assert abs(h["value"]) < 1e-10 and h["unstable_others"] == 2
    assert h["source_row"] == b["row"] and h["bracket"]["label"] is None
    json.dumps(h, allow_nan=False)
    ns = {}
    exec(h["python"], ns)
    try:
        assert len(ns["m"].auto.diagram) == 2*controls["nmax"]
        assert asdict(ns["crossing"]) == {k: h[k] for k in asdict(ns["crossing"])}
    finally:
        ns["m"].close()


def test_refine_hopf_restores_fixed_parameter_from_selected_run(session):
    source = "par a=-.1,b=1,c=2,d=3,e=4,f=5,g=6,h=7,bias=.02\nx'=(a-bias)*x-y\ny'=x+(a-bias)*y\ndone\n"
    r = session.continuation(source, parameter="a", values={"bias": .008},
                             settings=dict(ds=.013, dsmax=.013, nmax=17, parmin=-.3, parmax=.3,
                                           epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12))
    h = session.continuation(source, action="refine-hopf", row=r["hopf_brackets"]["intervals"][0]["row"])
    assert h["value"] == pytest.approx(.008, abs=1e-10)
    ns = {}
    exec(h["python"], ns)
    try:
        assert ns["crossing"].value == h["value"]
    finally:
        ns["m"].close()


def test_continuation_from_a_measured_cycle_and_mesh_refinement(session):
    import math
    from dataclasses import asdict

    source = str(ROOT / "examples/studies/floquet-cancellation/pulses.ode")
    steps = dict(dt=math.tau / 512, total=math.tau, nout=1, trans=0, t0=0, poimap="off")
    controls = dict(ncol=4, nmax=4, npr=2, ds=.01, dsmax=.01, iads=0, itmx=20,
                    itnw=12, epsl=1e-9, epsu=1e-9, epss=1e-9)
    reports = []
    for ntst in (32, 128):
        r = session.continuation(source, parameter="gain", action="cycle",
                                 values=dict(angle=.37, twist=1), options=steps,
                                 settings=dict(controls, ntst=ntst))
        reports.append(r)
        assert r["branch"]["kind"] == "periodic orbits"
        assert r["cycle_seed"]["samples"] == 513 and r["cycle_seed"]["closure"] < 1e-8
        assert r["termination"] == "step_limit" and not r["partial"]
        assert "several turns" in r["next"][0]
        with pytest.raises(ToolError, match="endpoints of X"):
            session.continuation(source, parameter="gain", action="cycle", reset=True,
                                 options=dict(steps, total=math.pi))
    assert reports[0]["floquet"]["issue_counts"]["disputed_variation"] == 3
    assert reports[1]["floquet"]["unclassified"] == 1
    ns = {}
    exec(r["python"], ns)
    try:
        # The intervening rejected reset leaves the full script intact.
        for i, out in enumerate(reports, 1):
            assert out["cycle_seed"] == asdict(ns[f"seed{i}"])
            data = ns[f"seed_run{i}"]
            matrix = np.loadtxt(out["seed_csv"], delimiter=",", skiprows=1)
            np.testing.assert_array_equal(matrix, np.column_stack([data[k] for k in data.columns]))
            rows = list(csv.DictReader(Path(out["csv"]).read_text().splitlines()))
            assert len(rows) == 4 == len(ns[f"d{i}"])
            for p, row in zip(ns[f"d{i}"], rows):
                assert float(row["auto_row"]) == p.index + 1
                assert float(row["period"]) == p.period
                assert row["auto_stability"] == p.stability_description
        assert ns["d1"][-1].stability_description == "unknown"
        assert ns["d2"][-1].stability_description == "unstable"
    finally:
        ns["m"].close()


def test_direct_start_resets_the_clock_in_a_multistart_script(session):
    import math

    source = CLOCK.replace("par w=1", "par w=1,dt=.3").replace(
        "total=100,dt=0.01", f"total={math.tau},dt={math.tau/512}")
    opt = dict(nmax=5, ds=.01, parmin=0, parmax=3)
    a = session.continuation(source, parameter="w", action="cycle", settings=opt,
                             values={"dt": 3}, options={"dt": math.tau / 256})
    assert a["cycle_seed"]["samples"] == 257
    for bad in (dict(from_label=1, action="cycle"), dict(action="cycle", second_parameter="dt"),
                dict(options={"dt": .1}), dict(action="cycle", options={"t0": 1}),
                dict(action="cycle", options={"njmp": 2}, values={"nout": 4})):
        with pytest.raises(ToolError):
            session.continuation(source, parameter="w", reset=True, **bad)
    b = session.continuation(source, parameter="w", action="cycle", settings=opt)
    assert b["cycle_seed"]["samples"] == 513
    ns = {}
    exec(b["python"], ns)
    try:
        assert len(ns["seed_run1"]) == 257 and len(ns["seed_run2"]) == 513
        assert ns["m"].get("dt") == .3
        assert ns["m"].get_option("DT") == math.tau / 512
    finally:
        ns["m"].close()


def test_continuation_hopf_to_periodic(session):
    r = session.continuation("lecar.ode", parameter="iapp", parameter_set="hopf")
    assert r["branch"]["kind"] == "steady states"
    hb = [p for p in r["special_points"] if p["type"] == "HB"]
    assert len(hb) == 2
    with xs.load(ODE / "lecar.ode") as m:
        m.apply_set("hopf")
        ref = m.auto.equilibria("iapp").special("HB")
    assert [p["iapp"] for p in hb] == pytest.approx([p.value for p in ref], rel=1e-7)
    assert any("from_label=2" in s for s in r["next"])
    # The values are restored: AUTO and the set changed phi, gca, ...
    assert session.describe_model("lecar.ode")["parameters"]["phi"] == pytest.approx(0.333)

    o = session.continuation("lecar.ode", from_label=hb[0]["label"],
                             action="periodic", settings={"nmax": 150})
    assert o["branch"]["kind"] == "periodic orbits"
    assert {p["type"] for p in o["special_points"]} >= {"LP"}
    assert o["ends"][-1]["reason"] == "reached nmax steps"
    assert o["termination"] == "step_limit" and o["partial"] is False
    # The snippet repeats both steps with the package and gets the same.
    ns = {}
    exec(o["python"], ns)
    lp = [p.value for p in ns["d2"].special("LP")]
    assert lp[0] == pytest.approx(o["special_points"][0]["iapp"], rel=1e-7)
    checked = o["floquet"]
    points = list(ns["d2"])
    assert checked["rows"] == len(points)
    assert checked["unclassified"] == sum(q.stability_description == "unknown" for q in points)
    assert checked["smallest_gap"]["gap"] == min(
        p.floquet.gap for p in points if p.floquet.gap is not None)
    for reason, count in checked["issue_counts"].items():
        affected = [p for p in points if reason in p.floquet.issues]
        assert count == len(affected)
        example = checked["first_by_issue"][reason]
        assert example["index"] == affected[0].index
        assert example["classification"] == "unknown"
        assert example["raw_stable"] == affected[0].stable
    for fold in (p for p in o["special_points"] if p["type"] == "LP"):
        assert fold["stable"] is None
        assert "critical_point" in fold["floquet"]["issues"]
    assert o["ends"][-1]["floquet"]["index"] == points[-1].index
    json.dumps(checked, allow_nan=False)
    ns["m"].close()


def test_continuation_inherits_values_and_settings(session):
    r = session.continuation("lecar.ode", parameter="iapp", parameter_set="hopf",
                             values={"gca": 1.05}, settings={"dsmax": 0.01})
    label = r["special_points"][0]["label"]
    o = session.continuation("lecar.ode", from_label=label, action="periodic",
                             settings={"nmax": 50})
    code = o["python"]
    assert code.count("m.set(gca=1.05)") == 1
    assert "m.auto.set(dsmax=0.01)" in code and "m.auto.set(nmax=50)" in code
    ns = {}
    exec(code, ns)
    assert len(ns["d2"]) == o["branch"]["points"]


def test_continuation_errors(session):
    with pytest.raises(ToolError, match="outside AUTO's range"):
        session.continuation("lecar.ode", parameter="iapp", values={"iapp": 3})
    with pytest.raises(ToolError, match="diagram is empty"):
        session.continuation("lecar.ode", from_label=2, reset=True)
    session.continuation("lecar.ode", parameter="iapp", parameter_set="hopf")
    with pytest.raises(ToolError, match="from it you can: periodic"):
        session.continuation("lecar.ode", from_label=2, action="doubling")
    with pytest.raises(ToolError, match="second_parameter"):
        session.continuation("lecar.ode", from_label=2, action="two-parameter")
    with pytest.raises(ToolError, match="labels are 1, 2, 3, 4"):
        session.continuation("lecar.ode", from_label=99)
    with pytest.raises(ToolError, match="no parameter named 'iap'"):
        session.continuation("lecar.ode", parameter="iap")


# -- analysis ---------------------------------------------------------------------

def test_spectrum_peak(session):
    r = session.spectrum(CLOCK, "X", values={"total": 400, "trans": 50})
    peak = r["peaks"][0]
    assert peak["frequency"] == pytest.approx(1 / (2 * np.pi), abs=2 * r["resolution"])
    with pytest.raises(ToolError, match="kind must be"):
        session.spectrum(CLOCK, "X", kind="bogus")


def test_lyapunov(session):
    r = session.lyapunov("lorenz.ode", values={"total": 200})
    assert r["lyapunov"] > 0.5 and r["reading"].startswith("positive")
    r = session.lyapunov(CLOCK)
    assert r["lyapunov"] < 0.01 and r["reading"].startswith("zero or negative")


def test_lyapunov_spectrum(session):
    result = session.lyapunov_spectrum(CLOCK, duration=12, transient=20, interval=.25)
    np.testing.assert_allclose(result["exponents"], [0, -2], atol=1e-6)
    assert result["mean_divergence"] == pytest.approx(-2, abs=1e-6)
    assert result["units"] == "per model time unit"
    assert Path(result["csv"]).read_text().splitlines()[0] == "elapsed,lambda1,lambda2,mean_divergence"
    assert "m.lyapunov_spectrum(" in result["python"]


def test_limit_cycle_and_prc(session):
    r = session.limit_cycle(CLOCK, transient=20)
    assert r["period"] == pytest.approx(2 * np.pi, rel=1e-3)
    assert r["cycle"]["X"]["max"] == pytest.approx(1, abs=1e-3)
    p = session.phase_response(CLOCK, transient=20)
    assert p["period"] == pytest.approx(2 * np.pi, rel=1e-3)
    assert p["prc"]["X"]["type"].startswith("II")
    with pytest.raises(ToolError, match="limit cycle"):
        session.phase_response(WELL, transient=10)


def test_phase_tools_reproduce_their_results(session):
    options = {"transient": 20, "values": {"w": 1.5}}
    got = session.asymptotic_phase(CLOCK, {"x": 0.7, "y": 0.5}, **options)
    curves = session.isochrons(CLOCK, count=3, length=0.5, **options)
    reduced = session.phase_model(CLOCK, ["x'-x", "y'-y"], **options)
    locks = session.phase_locks(CLOCK, ["x'-x", "y'-y"], strength=0.015,
                                detuning=0.018 / (2 * np.pi), **options)
    assert locks["regime"] == "isolated locks" and locks["phase_units"] == "cycles"
    assert [p["stability"] for p in locks["locked_states"]] == ["stable", "unstable"]
    expected = np.arcsin(0.6) / (2 * np.pi)
    assert [p["phase_difference"] for p in locks["locked_states"]] == pytest.approx(
        [expected, 0.5 - expected], abs=1e-4)
    assert got["period"] == pytest.approx(2 * np.pi / 1.5, rel=1e-4)
    assert got["period"] == curves["period"]
    assert 0 <= got["phase"] < 1 and got["elapsed"] > 0
    assert 0 < curves["floquet_multiplier"] < 1
    assert [p["stable"] for p in reduced["locked_states"]] == [True, False]
    assert reduced["locked_states"][1]["phase_difference"] == pytest.approx(
        np.pi / 1.5, rel=1e-4)
    for outcome, table_name in ((got, None), (curves, "curves"), (reduced, "reduced"), (locks, "locks")):
        scope = {}
        try:
            exec(outcome["python"], scope)
            if table_name:
                saved = np.loadtxt(outcome["csv"], delimiter=",", skiprows=1)
                np.testing.assert_array_equal(scope[table_name].to_numpy(), saved)
            else:
                assert scope["phase"] == pytest.approx(got["phase"], abs=1e-12)
                assert scope["elapsed"] == pytest.approx(got["elapsed"], abs=1e-11)
        finally:
            if "m" in scope:
                scope["m"].close()
    assert session.limit_cycle(CLOCK, transient=20)["period"] == pytest.approx(
        2 * np.pi, rel=1e-4)
    with pytest.raises(ToolError, match="did not come within"):
        session.asymptotic_phase(CLOCK, [0, 0], tmax=0.01, **options)


@pytest.mark.parametrize(("detuning", "regime"), [(0, "all phases neutral"), (0.01, "drifting")])
def test_phase_locks_without_isolated_roots(session, detuning, regime):
    locks = session.phase_locks(CLOCK, ["x'-x", "y'-y"], strength=0, detuning=detuning,
                                transient=20)
    assert locks["regime"] == regime
    assert locks["locked_states"] == []


def test_phase_locks_with_subnormal_strength(session):
    ordinary = session.phase_locks(CLOCK, ["x'-x", "y'-y"], strength=1, transient=20)
    locks = session.phase_locks(CLOCK, ["x'-x", "y'-y"], strength=float.fromhex("0x1p-1074"),
                               transient=20)
    assert locks["regime"] == "isolated locks"
    roots = {s["stability"]: s["phase_difference"] for s in locks["locked_states"]}
    reference = {s["stability"]: s["phase_difference"] for s in ordinary["locked_states"]}
    assert roots.keys() == reference.keys() == {"stable", "unstable"}
    for stability, phase in roots.items():
        assert phase == pytest.approx(reference[stability], abs=1e-12)
    assert min(roots["stable"], 1 - roots["stable"]) < 1e-4
    assert roots["unstable"] == pytest.approx(.5, abs=1e-4)


def test_fit_recovers_a_rate(session, tmp_path):
    t = np.linspace(0, 5, 26)
    data = tmp_path / "decay.dat"
    np.savetxt(data, np.column_stack([t, 2 * np.exp(-0.5 * t)]))
    model = write(tmp_path, "decay.ode", "x'=-k*x\npar k=1\ninit x=2\n@ dt=0.01\ndone\n")
    r = session.fit(model, str(data), ["x"], ["k"])
    assert r["fitted"]["k"] == pytest.approx(0.5, rel=1e-3)
    assert r["rms_error"]["after"] < r["rms_error"]["before"]
    assert session.describe_model(model)["parameters"]["k"] == 1


def test_bvp(session):
    r = session.bvp("cable.ode")
    assert "VX" in r["initial_conditions"]
    assert Path(r["csv"]).is_file()


# -- control design -----------------------------------------------------------------------

OSC = """\
# damped oscillator x'' + c x' + k x = u
par c=0.5, k=4, u=0
x'=v
v'=-k*x-c*v+u
init x=0.1, v=0
@ total=10
done
"""

UNCONTROLLABLE = """\
par u=0
x'=-x+u
y'=-2*y
init x=0, y=0
@ total=10
done
"""


def _pairs(z):
    """[re, im] pairs as complex numbers, sorted for comparison."""
    return sorted((complex(a, b) for a, b in z), key=lambda w: (w.real, w.imag))


def _sorted(z):
    return sorted(np.asarray(z, dtype=complex), key=lambda w: (w.real, w.imag))


def test_linearize_matches_the_package(session):
    r = session.linearize(OSC, inputs=["u"])
    lin = xs.Model.from_text(OSC).linearize(inputs=["u"])
    np.testing.assert_allclose(r["A"], lin.A, rtol=1e-5, atol=1e-8)
    np.testing.assert_allclose(r["B"], lin.B, rtol=1e-5, atol=1e-8)
    np.testing.assert_allclose(_pairs(r["eigenvalues"]), _sorted(lin.eigenvalues),
                               rtol=1e-5, atol=1e-8)
    np.testing.assert_allclose(r["controllability"], lin.controllability,
                               rtol=1e-5, atol=1e-8)
    assert r["rank"] == lin.rank == 2 and r["controllable"] and r["stable"]
    assert r["inputs"] == ["u"] and Path(r["csv"]).is_file()


def test_linearize_without_inputs_and_uncontrollable(session):
    r = session.linearize(OSC)
    assert not r["controllable"] and "inputs" in r["hint"]
    r = session.linearize(UNCONTROLLABLE, inputs=["u"])
    assert r["rank"] == 1 and not r["controllable"] and "uncontrollable" in r["hint"]
    r = session.linearize(OSC, inputs=["u"], at={"x": 1.0})
    assert r["point"]["X"] == 1.0 and r["residual"] > 1


def test_place_poles_matches_the_package(session):
    want = [-2.0, -5.0]
    r = session.place_poles(OSC, ["u"], want)
    lin = xs.Model.from_text(OSC).linearize(inputs=["u"])
    K = lin.place_poles(want)
    np.testing.assert_allclose(r["K"], K, rtol=1e-5)
    np.testing.assert_allclose(_pairs(r["closed_loop_eigenvalues"]),
                               _sorted(want), rtol=1e-5)
    # the .ode that came back loads, and its equilibrium has those poles
    assert Path(r["closed_loop_ode"]).read_text(encoding="latin-1") == r["closed_loop_text"]
    closed = xs.load(r["closed_loop_ode"])
    np.testing.assert_allclose(_sorted(closed.equilibrium().eigenvalues),
                               _sorted(want), atol=1e-2)
    closed.close()
    r = session.place_poles(OSC, ["u"], [[-1, 2], [-1, -2]])
    np.testing.assert_allclose(_pairs(r["closed_loop_eigenvalues"]),
                               [-1 - 2j, -1 + 2j], atol=1e-6)


def test_place_poles_errors(session):
    with pytest.raises(ToolError, match="not controllable"):
        session.place_poles(UNCONTROLLABLE, ["u"], [-1, -2])
    with pytest.raises(ToolError, match="inputs"):
        session.place_poles(OSC, [], [-1, -2])
    with pytest.raises(ToolError, match="need 2 poles"):
        session.place_poles(OSC, ["u"], [-1, -2, -3])
    with pytest.raises(ToolError, match="conjugate"):
        session.place_poles(OSC, ["u"], [[-1, 2], -3])
    with pytest.raises(ToolError, match="no parameter named"):
        session.place_poles(OSC, ["nope"], [-1, -2])


def test_lqr_matches_the_package(session):
    r = session.lqr(OSC, ["u"], q=[10, 1], r=0.5)
    lin = xs.Model.from_text(OSC).linearize(inputs=["u"])
    res = lin.lqr([10, 1], 0.5)
    np.testing.assert_allclose(r["K"], res.K, rtol=1e-5)
    np.testing.assert_allclose(r["P"], res.P, rtol=1e-5)
    np.testing.assert_allclose(_pairs(r["closed_loop_eigenvalues"]),
                               _sorted(res.poles), rtol=1e-5)
    assert all(z[0] < 0 for z in r["closed_loop_eigenvalues"])
    closed = xs.load(r["closed_loop_ode"])
    np.testing.assert_allclose(_sorted(closed.equilibrium().eigenvalues),
                               _sorted(res.poles), atol=1e-2)
    closed.close()
    with pytest.raises(ToolError, match="R"):
        session.lqr(OSC, ["u"], r=[1, 2])


def test_root_locus_over_a_parameter(session):
    r = session.root_locus(OSC, start=-1.0, stop=1.0, steps=21, parameter="c")
    rl = xs.Model.from_text(OSC).root_locus("c", (-1.0, 1.0), 21)
    assert r["over"] == "c" and r["branches"] == rl.poles.shape[1]
    np.testing.assert_allclose(_pairs(r["start"]), _sorted(rl.poles[0]), rtol=1e-5)
    np.testing.assert_allclose(_pairs(r["end"]), _sorted(rl.poles[-1]), rtol=1e-5)
    got = [c["c"] for c in r["crossings"]]
    want = [v for v, _ in rl.crossings()]
    np.testing.assert_allclose(got, want, rtol=1e-5, atol=1e-8)
    assert len(got) == 2 and not r["stable_at_start"] and r["stable_at_end"]
    assert Path(r["csv"]).is_file()


def test_root_locus_over_a_feedback_gain(session):
    lin = xs.Model.from_text(OSC).linearize(inputs=["u"])
    K = lin.place_poles([-2.0, -5.0])
    r = session.root_locus(OSC, start=0.0, stop=1.0, steps=11, inputs=["u"],
                           K=K.tolist())
    rl = lin.root_locus(K, (0.0, 1.0), 11)
    assert r["over"] == "gain"
    np.testing.assert_allclose(_pairs(r["end"]), [-5.0, -2.0], atol=1e-5)
    np.testing.assert_allclose(_pairs(r["start"]), _sorted(rl.poles[0]), rtol=1e-5)
    # feeding back one state through one input, as with K = [[0, 1]]
    a = session.root_locus(OSC, start=0.0, stop=3.0, steps=7, inputs=["u"],
                           state="v", input="u")
    b = lin.root_locus([[0, 1]], (0.0, 3.0), 7)
    np.testing.assert_allclose(_pairs(a["end"]), _sorted(b.poles[-1]), rtol=1e-5)
    with pytest.raises(ToolError, match="start and stop"):
        session.root_locus(OSC, parameter="c")
    with pytest.raises(ToolError, match="needs K"):
        session.root_locus(OSC, start=0, stop=1, inputs=["u"])
    with pytest.raises(ToolError, match="not both"):
        session.root_locus(OSC, parameter="c", start=0, stop=1, input="u")


def test_sensitivity_matches_the_package(session):
    r = session.sensitivity(OSC, ["c"])
    s = xs.Model.from_text(OSC).sensitivity(["c"])
    for j, v in enumerate(s.variables):
        assert r["sensitivity"]["c"][v]["final"] == pytest.approx(
            s["c"][-1, j], rel=1e-5)
        k = int(np.argmax(np.abs(s["c"][:, j])))
        assert r["sensitivity"]["c"][v]["peak"] == pytest.approx(s["c"][k, j], rel=1e-5)
    assert r["points"] == len(s.t) and Path(r["csv"]).is_file()
    assert set(session.sensitivity(OSC)["sensitivity"]) == {"c", "k", "u"}
    with pytest.raises(ToolError, match="no parameter named"):
        session.sensitivity(OSC, ["nope"])
    with pytest.raises(ToolError, match="no parameters"):
        session.sensitivity("x'=-x\ninit x=1\n@ total=1\ndone\n")


# -- plots ------------------------------------------------------------------------------

def is_png(path):
    return Path(path).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_map_plot_reports_interpretation_and_missing_inverse(session):
    pytest.importorskip("matplotlib")
    model = "x(t+1)=.5*x\ny(t+1)=-2*y\n@ meth=discrete,total=3,dt=1\ndone\n"
    r = session.plot_phase_plane(model, xlim=[-2, 2], ylim=[-2, 2])
    assert is_png(r["file"])
    assert any("F(x) - x" in note for note in r["notes"])
    assert any("inverse map" in note for note in r["notes"])


def test_plots(session):
    pytest.importorskip("matplotlib")
    assert is_png(session.plot_simulation("lecar.ode", y=["V"])["file"])
    r = session.plot_phase_plane(WELL, xlim=[-2, 2], ylim=[-1.5, 1.5], format="svg")
    assert Path(r["file"]).read_text().lstrip().startswith("<?xml")
    with pytest.raises(ToolError, match="run continuation first"):
        session.plot_bifurcation("lecar.ode")
    session.continuation("lecar.ode", parameter="iapp", parameter_set="hopf")
    session.continuation("lecar.ode", from_label=2, action="two-parameter",
                         second_parameter="gca", settings={"nmax": 40})
    r = session.plot_bifurcation("lecar.ode", y="V")
    assert is_png(r["file"]) and r["two_parameter_points"] > 0
    s = session.sweep("lecar.ode", "iapp", 0, 0.4, steps=3)
    assert is_png(session.plot_table(s["csv"], y=["V_max", "V_min"])["file"])
    with pytest.raises(ToolError, match="format must be"):
        session.plot_simulation("lecar.ode", format="jpg")


# -- the MCP server ---------------------------------------------------------------------

def _content(result):
    """Content blocks of a tool result: a CallToolResult, or with version 1
    of the SDK called in-process, a list (or a (list, structured) pair)."""
    if isinstance(result, tuple):
        result = result[0]
    return result if isinstance(result, list) else result.content


def _text(result):
    return _content(result)[0].text


def test_ensemble_via_sdk_matches_python_and_restarts_stream(session, tmp_path):
    pytest.importorskip("mcp")
    from xpplab.mcp import create_server

    model = write(tmp_path, "noisy.ode", (
        "par s=.2\nwiener w\nx'=-x+s*w\naux doublex=2*x\n"
        "init x=1\nset loud {s=.7}\n@ seed=41,total=.2,dt=.01\ndone\n"))
    server = create_server(session)

    def run(seed=None):
        args = dict(model=model, trials=7, parameter_set="loud", values={"x": 2})
        if seed is not None:
            args["seed"] = seed
        return json.loads(_text(asyncio.run(server.call_tool("ensemble", args))))

    def contents(result):
        return Path(result["csv"]).read_bytes()

    first = run(17)
    with xs.load(model) as m:
        m.apply_set("loud")
        m.set(x=2, seed=17)
        expected = m.ensemble(7).to_table()
    data = np.loadtxt(first["csv"], delimiter=",", skiprows=1)
    assert first["columns"] == expected.columns
    assert first["points"] == len(expected) and first["trials"] == 7
    for i, name in enumerate(expected.columns):
        assert data[:, i].tobytes() == expected[name].astype(np.float64).tobytes()
    session.simulate(model)
    assert contents(first) != contents(run(18))
    assert contents(first) == contents(run(17))
    assert contents(run()) == contents(run(41))
    scope = {}
    exec(first["python"], scope)
    try:
        for name in expected.columns:
            np.testing.assert_array_equal(scope["table"][name], expected[name])
    finally:
        scope["m"].close()


def test_checked_ensemble_sdk_preserves_sample_uncertainty_and_replay(session, tmp_path):
    pytest.importorskip("mcp")
    from xpplab.mcp import create_server

    source = ("par s=.2\nwiener w\nx'=-x+s*w\naux twice=2*x\n"
              "init x=1\nset loud {s=.7}\n@ meth=euler,total=.3,dt=.1\ndone\n")
    model = write(tmp_path, "three.ode", source)
    server = create_server(session)

    def estimate(seed):
        options = dict(model=model, trials=13, checked=True, seed=seed,
                       parameter_set="loud", values={"x": 2})
        return json.loads(_text(asyncio.run(server.call_tool("ensemble", options))))

    first = estimate(17)
    assert first["checked"] and first["complete"] and first["variance"] == "sample"
    assert first["trials"] == first["requested_trials"] == 13
    assert first["last_diagnostics"]["status"] == "completed"
    assert first["points"] == 4 and first["t"][-1] == pytest.approx(.3)
    assert first["columns"] == ["T", "trials", "requested", "X_mean", "X_sample_var", "X_se",
                                "TWICE_mean", "TWICE_sample_var", "TWICE_se"]
    with xs.load(model) as m:
        m.apply_set("loud")
        expected = m.estimate_ensemble(13, seed=17, x=2).to_table()
    data = np.loadtxt(first["csv"], delimiter=",", skiprows=1)
    replay = {}
    exec(first["python"], replay)
    try:
        for i, name in enumerate(expected.columns):
            np.testing.assert_array_equal(data[:, i], expected[name])
            np.testing.assert_array_equal(replay["table"][name], expected[name])
    finally:
        replay["m"].close()
    original = Path(first["csv"]).read_bytes()
    assert original != Path(estimate(18)["csv"]).read_bytes()
    assert original == Path(estimate(17)["csv"]).read_bytes()


def test_checked_ensemble_failure_has_separate_prefix_and_rejected_run(session):
    src = "x'=ran(1)\n@ meth=discrete,total=1\ndone\n"
    failed = session.ensemble(src, 200, seed=17, checked=True, values={"bound": .99})
    assert not failed["complete"] and failed["csv"] is None
    assert failed["requested_trials"] == 200 and failed["trials"] == 75
    assert failed["failed_trial"] == 76 and failed["kind"] == "bound"
    assert failed["diagnostics"]["status"] == "bound" and "biased" in failed["warnings"][0]
    prefix = np.loadtxt(failed["partial_csv"], delimiter=",", skiprows=1)
    np.testing.assert_array_equal(prefix[:, 1], 75)
    np.testing.assert_array_equal(prefix[:, 2], 200)
    rejected = np.loadtxt(failed["rejected_csv"], delimiter=",", skiprows=1)
    np.testing.assert_array_equal(rejected, [0, 0])
    replay = {}
    exec(failed["python"], replay)
    try:
        assert replay["failure"].trial == 76 and not replay["prefix"].complete
        np.testing.assert_array_equal(replay["prefix"].mean["X"], prefix[:, 3])
        np.testing.assert_array_equal(replay["rejected"]["X"], [0])
    finally:
        replay["m"].close()
    first = session.ensemble(src, 200, seed=17, checked=True, values={"bound": .01})
    assert first["partial_csv"] is None and first["trials"] == 0
    assert first["failed_trial"] == 1 and Path(first["rejected_csv"]).is_file()
    complete = session.ensemble(src, 200, seed=17, checked=True)
    assert complete["complete"] and Path(complete["csv"]).is_file()


def test_native_ensemble_mcp_keeps_raw_variance_and_warnings(session):
    source = "x'=0\ninit x=1000\n@ total=.25,dt=.125,bound=1e30\ndone\n"
    with pytest.warns(RuntimeWarning, match="negative variances"):
        result = session.ensemble(source, 30)
    assert not result["checked"] and result["variance"] == "population"
    assert any("negative variances" in note for note in result["warnings"])
    data = np.loadtxt(result["csv"], delimiter=",", skiprows=1)
    assert np.all(data[:, -1] < 0)


def test_ensemble_rejects_bad_values_and_shadowed_seed(session):
    with pytest.raises(ToolError, match="explicit integer seed"):
        session.ensemble(CLOCK, 5, checked=True)
    with pytest.raises(ToolError, match="checked"):
        session.ensemble(CLOCK, 5, checked=1)
    with pytest.raises(ToolError, match="SEED"):
        session.ensemble("par seed=2\nx'=seed-x\ndone\n", 4, seed=3, checked=True)
    with pytest.raises(ToolError, match="trials"):
        session.ensemble(CLOCK, 1)
    with pytest.raises(ToolError, match="seed"):
        session.ensemble(CLOCK, 4, seed=-1)
    with pytest.raises(ToolError, match="declares SEED"):
        session.ensemble("par seed=2\nx'=seed-x\ndone\n", 4, seed=3)


def test_monte_carlo_matches_python_and_replay(session, tmp_path):
    pytest.importorskip("mcp")
    from xpplab.mcp import create_server

    path = ROOT / "examples/classics/toggle_switch.ode"
    box = {"x": [0., 4.], "y": [0., 4.]}
    args = dict(model=str(path), box=box, seed=17, guesses=100)
    server = create_server(session)
    first = json.loads(_text(asyncio.run(server.call_tool("find_equilibria", args))))
    assert first["roots_found"] == 3
    assert sorted(row["kind"] for row in first["equilibria"]) == [
        "saddle", "stable node", "stable node"]
    assert max(row["residual_inf_at_t0"] for row in first["equilibria"]) < 1e-4
    expected = tmp_path / "direct.csv"
    with xs.load(path) as m:
        m.set(seed=17)
        m.find_equilibria(100, box).to_csv(expected)
    assert Path(first["csv"]).read_bytes() == expected.read_bytes()
    scope = {}
    exec(first["python"], scope)
    try:
        scope["result"].to_csv(tmp_path / "replay.csv")
        assert (tmp_path / "replay.csv").read_bytes() == expected.read_bytes()
    finally:
        scope["m"].close()
    assert session.find_equilibria(**args)["equilibria"] == first["equilibria"]


def test_monte_carlo_seed_and_zero_roots(session):
    source = "x'=x-x^3\n@ seed=17\ndone\n"
    def search(seed=None):
        return session.find_equilibria(source, guesses=1, seed=seed)["equilibria"]
    assert search() == search(17)
    assert len({round(search(seed)[0]["values"]["X"]) for seed in range(2, 10)}) > 1
    result = session.find_equilibria("x'=1\ndone\n", guesses=2)
    assert result["equilibria"] == [] and result["roots_found"] == 0
    assert result["box"] == {"X": [-10., 10.]}
    assert len(Path(result["csv"]).read_text().splitlines()) == 1
    mapped = session.find_equilibria("x(t+1)=.5*x+1\n@ meth=discrete\ndone\n")
    assert mapped["equilibria"][0]["residual_inf_at_t0"] < 1e-6
    assert mapped["equilibria"][0]["values"]["X"] == pytest.approx(2)


@pytest.mark.parametrize("kwargs", [
    {"box": {"x": [1., -1.]}}, {"box": {"x": [0., np.inf]}},
    {"box": {"a": [0., 1.]}}, {"box": {"x": [1.]}},
    {"box": {"x": [0., 1.], "X": [2., 3.]}}, {"guesses": 0},
    {"guesses": 401}, {"tol": np.nan}, {"seed": -2}])
def test_monte_carlo_rejects_invalid_search(session, kwargs):
    with pytest.raises(ToolError):
        session.find_equilibria(WELL, **kwargs)


def test_server_tools_and_schemas(tmp_path):
    pytest.importorskip("mcp")
    from xpplab.mcp import create_server
    server = create_server(Session(workdir=tmp_path))
    tools = asyncio.run(server.list_tools())
    assert {t.name for t in tools} == TOOLS
    for t in tools:
        assert t.description and len(t.description) > 40
        schema = getattr(t, "input_schema", None) or getattr(t, "inputSchema")
        props = schema["properties"]
        if "model" in props:
            assert "example" in props["model"]["description"]
        for name, p in props.items():
            assert p.get("description") or name in ("nullclines", "field",
                                                    "trajectory", "logy", "title")


def test_server_calls_tools_in_process(tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    monkeypatch.setenv("XPPLAB_EXAMPLES", str(ODE))
    from xpplab.mcp import create_server
    server = create_server(Session(workdir=tmp_path))

    async def go():
        r = await server.call_tool("check_model", {"model": "lecar.ode"})
        assert json.loads(_text(r))["ok"] is True
        r = await server.call_tool("plot_simulation", {"model": "lecar.ode"})
        assert [c.type for c in _content(r)] == ["text", "image"]
        with pytest.raises(Exception, match="find_examples"):
            await server.call_tool("simulate", {"model": "nope.ode"})
        text = await server.read_resource("xpplab://docs/ode-format")
        assert "The .ode file format" in list(text)[0].content
        ex = await server.read_resource("xpplab://examples/lecar.ode")
        assert "Morris-Lecar" in list(ex)[0].content
        classic = await server.read_resource("xpplab://examples/classics/wilson_cowan.ode")
        assert "Wilson-Cowan" in list(classic)[0].content
        # FastMCP wraps the handler's ValueError in a template exception.
        import traceback
        with pytest.raises(Exception) as missing:
            await server.read_resource("xpplab://examples/classics/nope.ode")
        exc = missing.value
        chain = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        assert "no classic example named 'nope.ode'" in chain
    asyncio.run(go())


def test_stdio_round_trip(tmp_path):
    """The server as an agent starts it: a subprocess spoken to over stdio by
    the MCP SDK's own client."""
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    src = str(Path(xs.__file__).resolve().parents[1])
    env = dict(os.environ)
    env["PYTHONPATH"] = src + os.pathsep + env.get("PYTHONPATH", "")
    env["XPPLAB_EXAMPLES"] = str(ODE)
    params = StdioServerParameters(
        command=sys.executable, cwd=str(tmp_path), env=env,
        args=["-m", "xpplab.mcp", "--workdir", str(tmp_path / "out")])

    async def go():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                names = {t.name for t in (await client.list_tools()).tools}
                assert names == TOOLS
                modes = await client.call_tool("delay_spectrum", {
                    "instantaneous": [[0., 0.], [1., 0.]], "lags": [1., 1000.],
                    "delayed": [[[-2., 0.], [0., 0.]], [[0., 0.], [0., -.0001]]],
                    "count": 2, "mesh": 40})
                pencil = json.loads(_text(modes))
                assert pencil["coverage"]["positive_roots"] == 2
                assert pencil["signs"]["negative"] == 2
                assert "more_modes_than_candidates" in pencil["coverage"]["issues"]
                assert Path(pencil["csv"]).parent == tmp_path / "out"
                custom = await client.call_tool("simulate", {
                    "model": SOLVER_NAMES, "values": {"dt": 3}, "points": 17,
                    "options": {"dt": .0625, "nout": 1, "maxstor": 64}})
                assert json.loads(_text(custom))["arrays"]["X"] == list(3 * np.arange(17) / 16)
                launch = await client.call_tool("continuation", {
                    "model": CLOCK, "parameter": "w", "action": "cycle",
                    "settings": {"nmax": 4, "ds": .01, "parmin": 0, "parmax": 2},
                    "options": {"dt": float(2 * np.pi / 512), "total": float(2 * np.pi)}})
                cycle = json.loads(_text(launch))
                assert cycle["cycle_seed"]["samples"] == 513
                assert cycle["branch"]["points"] == 4 and "seed_run1 = m.run()" in cycle["python"]
                assert Path(cycle["seed_csv"]).parent == tmp_path / "out"
                shots = await client.call_tool("saddle_manifolds", {
                    "model": "x'=x+4*y\ny'=-2*y\n@ total=.25,dt=.00390625\ndone\n",
                    "guess": {"x": 0, "y": 0}})
                sample = json.loads(_text(shots))
                assert sample["status"] == "completed" and len(sample["branches"]) == 4
                assert sample["branches"][2]["diagnostics"]["dt"] == -1/256
                assert all(Path(b["csv"]).parent == tmp_path / "out" for b in sample["branches"])
                across = await client.call_tool("equilibrium_sweep", {
                    "model": "par a=0\nx'=a*x-y\ny'=x+a*y\ndone\n",
                    "parameter": "a", "at": [-.1, 0., .1]})
                checked = json.loads(_text(across))
                assert [p["status"] for p in checked["preview"]] == ["stable", "unresolved", "unstable"]
                assert checked["preview"][1]["issues"] == ["near_neutral"]
                assert checked["preview"][1]["unstable_count"] is None
                assert Path(checked["csv"]).parent == tmp_path / "out"
                r = await client.call_tool("continuation", {
                    "model": "lecar.ode", "parameter": "iapp",
                    "parameter_set": "hopf"})
                out = json.loads(_text(r))
                assert [p["type"] for p in out["special_points"]] == ["HB", "HB"]
                assert Path(out["csv"]).parent == tmp_path / "out"
                oscillator = "par a=-.1\nx'=a*x-y\ny'=x+a*y\ndone\n"
                steady = await client.call_tool("continuation", {
                    "model": oscillator, "parameter": "a",
                    "settings": {"ds": .013, "dsmax": .013, "nmax": 17, "parmin": -.3, "parmax": .3,
                                 "epsl": 1e-9, "epsu": 1e-9, "epss": 1e-9, "itmx": 20, "itnw": 12}})
                candidate, = json.loads(_text(steady))["hopf_brackets"]["intervals"]
                measured = await client.call_tool("continuation", {
                    "model": oscillator, "action": "refine-hopf", "row": candidate["row"]})
                crossing = json.loads(_text(measured))
                assert abs(crossing["value"]) < 1e-10 and abs(crossing["slope"] - 1) < 1e-9
                assert crossing["companion_gap"] is None and "refine_hopf" in crossing["python"]
                first = await client.call_tool("sweep_grid", {
                    "model": "lecar.ode", "parameter": "iapp", "start": .2, "stop": 0.,
                    "parameter2": "V", "start2": -.2, "stop2": -.1, "variable": "cur",
                    "steps": 3, "steps2": 2, "max_trials": 2, "values": {"total": .5}})
                part = json.loads(_text(first))
                assert part["runs"] == 2 and part["stop"] == "budget"
                resumed = await client.call_tool("grid_study", {
                    "path": part["study"], "action": "resume", "workers": 2})
                assert json.loads(_text(resumed))["execution"]["workers"] == 2
                study = read_grid(json.loads(_text(resumed))["study"])
                assert study.complete and study.completed == 6
                np.testing.assert_array_equal(study.values, np.tile(np.array([.2, .1, 0.], dtype="f4"), (2, 1)))
                basin = await client.call_tool("equilibrium_basins", {
                    "model": "x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n",
                    "axes": {"x": [-1, 1], "y": [-1, 1]}, "radii": {"x": .1, "y": .1},
                    "dwell": 1, "starts": 1, "seed": 17, "max_stages": 1})
                early = json.loads(_text(basin))
                assert early["stop"] == "budget" and early["counts"]["pending"] == 4
                done = await client.call_tool("basin_study", {"path": early["study"], "action": "resume"})
                complete = json.loads(_text(done))
                assert complete["complete"] and complete["counts"]["consistent"] == 4
                r = await client.call_tool("ensemble", {
                    "model": "x'=ran(1)\n@ meth=discrete,total=1\ndone\n",
                    "trials": 4, "checked": True, "seed": 17, "values": {"bound": .9}})
                prefix = json.loads(_text(r))
                assert not prefix["complete"] and prefix["csv"] is None
                assert prefix["failed_trial"] == 2 and prefix["trials"] == 1
                assert Path(prefix["partial_csv"]).read_text().splitlines()[0] == "T,trials,requested,X_mean"
                assert Path(prefix["rejected_csv"]).is_file()
                r = await client.call_tool("simulate", {"model": "nope.ode"})
                assert getattr(r, "is_error", None) or getattr(r, "isError", None)
                assert "find_examples" in _text(r)
                res = await client.read_resource("xpplab://docs/auto")
                assert "AUTO" in res.contents[0].text
    asyncio.run(asyncio.wait_for(go(), 120))


def test_continuation_preflight_preserves_history(session):
    start = session.continuation("lecar.ode", parameter="iapp", parameter_set="hopf")
    cases = [
        dict(from_label=2, reset=True), dict(from_label=0), dict(from_label=True),
        dict(from_label=2.1), dict(action="periodic", parameter="iapp", reset=True),
        dict(from_label=2, action="two-parameter", second_parameter="iapp"),
        dict(parameter="iap", reset=True), dict(parameter="iapp", reset=True, values={"iapp": 3}),
        dict(parameter="iapp", reset=True, settings={"nmax": 7.5}),
    ]
    for bad in cases:
        with pytest.raises(ToolError):
            session.continuation("lecar.ode", **bad)
    cycle = session.continuation("lecar.ode", from_label=2, action="periodic", settings={"nmax": 12})
    assert cycle["branch"]["points"] == 12
    ns = {}
    exec(cycle["python"], ns)
    try:
        assert len(ns["d1"]) == start["branch"]["points"]
        assert len(ns["d2"]) == 12
    finally:
        ns["m"].close()
