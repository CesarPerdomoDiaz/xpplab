import ctypes
import subprocess
from html.parser import HTMLParser
import sys
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs

ROOT = Path(__file__).resolve().parents[2]
ODE = ROOT / "engine" / "xppaut" / "ode"


@pytest.fixture
def lecar():
    with xs.load(ODE / "lecar.ode") as m:
        yield m


def test_names(lecar):
    assert lecar.variables == ["V", "W"]
    assert lecar.columns == ["T", "V", "W", "CUR", "ICA", "IK", "RATE"]
    assert "iapp" in lecar.parameters
    assert lecar.sets == ["vvst", "pp", "snic", "hopf", "hom", "cool"]


def test_finite_prefix_is_not_solver_success():
    with xs.Model.from_text("x'=1\n@ meth=gear,dt=.1,dtmin=.2,total=1\ndone\n") as m:
        with pytest.raises(xs.EngineError, match="Integration incomplete") as failure:
            m.run()
        assert failure.value.kind == "numeric"
        info = failure.value.diagnostics
        assert info["status"] == "failed" and info["samples"] == 1
        assert info["last_sample_time"] == 0 and info["requested_end_time"] == 1
        assert m._engine.call("xppe_rows") == 1
        sol = m.run(meth="rungekutta")
        assert sol.failure is None and sol.t[-1] == pytest.approx(1)


def test_bound_prefix_is_explicit_and_independent_of_later_runs():
    with xs.Model.from_text("x'=1\n@ dt=.1,total=1,bound=.25\ndone\n") as m:
        with pytest.warns(RuntimeWarning, match="out of bounds"):
            sol = m.run()
        np.testing.assert_allclose(sol.t, [0, .1, .2])
        assert "X out of bounds" in sol.failure and sol.event == 0
        assert m.run(bound=10).failure is None
        assert "Integration incomplete" in repr(sol)


def test_diagnostics_distinguish_section_output_from_solver_time():
    source = ("par tol=.12345\nx'=1\n@ total=1,dt=.1,toler=.0002,"
              "poimap=section,poivar=x,poipln=.35,poisgn=1\ndone\n")
    with xs.Model.from_text(source) as m:
        assert m.last_run().diagnostics is None
        sol = m.run()
        info = sol.diagnostics
        assert info["status"] == "completed" and info["samples"] == 1
        assert info["requested_end_time"] == 1 and info["solver_time"] == pytest.approx(1)
        assert info["last_sample_time"] == pytest.approx(.35)
        assert m.get("tol") == .12345 and info["toler"] == .0002
        assert info["method"] == "rungekutta" and info["backend"] == "native"
        assert "XPPAUT" in info["engine_version"]
        m.set(dt=.05)
        assert m.last_run().diagnostics == info
        stopped = m.run(poistop=1)
        assert stopped.diagnostics["status"] == "section"
        assert stopped.diagnostics["solver_time"] < 1 and info["dt"] == .1


def test_diagnostics_empty_output_and_global_event():
    with xs.Model.from_text("x'=1\n@ t0=2,dt=-.1,total=.4,trans=5\ndone\n") as m:
        info = m.run().diagnostics
        assert info["status"] == "completed" and info["last_sample_time"] is None
        assert info["samples"] == 0 and info["requested_end_time"] == pytest.approx(1.6)
    with xs.Model.from_text("x'=1\nglobal 1 x-.37 {arret=1}\n@ dt=.1,total=2\ndone\n") as m:
        sol = m.run()
        assert sol.diagnostics["status"] == "event" and sol.diagnostics["event"] == sol.event == 1
        assert sol.diagnostics["last_sample_time"] == sol.t[-1] < sol.diagnostics["requested_end_time"]


def test_period_map_reports_the_absolute_time_of_its_last_crossing():
    source = ("x'=y\ny'=-x\ninit x=0,y=1\n"
              "@ total=21,dt=.01,poivar=x,poipln=0,poisgn=1\ndone\n")
    with xs.Model.from_text(source) as m:
        section = m.run(poimap="section")
        periods = m.run(poimap="period")
    np.testing.assert_allclose(section.t, 2 * np.pi * np.arange(1, 4), atol=1e-5)
    np.testing.assert_allclose(periods.t, [6.28, 6.28], atol=1e-5)
    assert periods.diagnostics["last_sample_time"] == section.t[-1]
    assert periods.diagnostics["samples"] == 2 and periods.diagnostics["solver_time"] == pytest.approx(21)
    assert section.diagnostics["output_coordinate"] == "time"
    assert periods.diagnostics["output_coordinate"] == "return_interval"


@pytest.mark.parametrize(("method", "control"), [
    ("rungekutta", "none"), ("gear", "toler"), ("qualrk", "toler"), ("stiff", "toler"),
    ("cvode", "toler_atoler"), ("5dp", "toler_atoler"), ("83dp", "toler_atoler"),
    ("2rb", "toler_atoler"),
])
def test_snapshot_identifies_active_step_error_tolerances(method, control):
    with xs.Model.from_text("x'=-x\ninit x=1\n@ total=1,dt=.01\ndone\n") as m:
        run = m.run(meth=method, toler=1e-6, atoler=1e-9)
        assert run.diagnostics["status"] == "completed"
        assert run.diagnostics["error_control"] == control
        assert run.diagnostics["toler"] == 1e-6 and run.diagnostics["atoler"] == 1e-9
        assert run["X"][-1] == pytest.approx(np.exp(-1), abs=5e-5)
        m.set(meth="euler", toler=.001)
        assert m.last_run().diagnostics == run.diagnostics


def test_map_diagnostics_name_the_iteration_coordinate():
    with xs.Model.from_text("x(t+1)=.5*x\ninit x=1\n@ meth=discrete,total=4\ndone\n") as m:
        run = m.run()
        assert run.diagnostics["output_coordinate"] == "iteration"
        np.testing.assert_array_equal(run.t, np.arange(5))


def test_parameters_are_live_and_case_insensitive(lecar):
    assert lecar.parameters["iapp"] == pytest.approx(0.05)
    lecar.parameters["IAPP"] = 0.2
    assert lecar.get("iapp") == pytest.approx(0.2)
    with pytest.raises(KeyError):
        lecar.parameters["nope"]


def test_failed_history_does_not_expose_a_preceding_manifold():
    source = "x'=x\ny'=-y\nx(0)=badfunc(t)\ninit y=0\n@ delay=1,total=.1,dt=.01\ndone\n"
    with xs.Model.from_text(source) as m:
        _, branches = m.manifolds()
        assert branches and len(m.last_run()) == 11
        with pytest.raises(xs.EngineError, match="delay history initialization failed"):
            m.run()
        assert m._engine.call("xppe_rows") == 0
        buf = (ctypes.c_double * 1)(99)
        assert m._engine.call("xppe_column", -1, buf, 1) == 0 and buf[0] == 99
        assert len(m.last_run()) == 0


def test_initial_conditions_and_options(lecar):
    assert lecar.ics["V"] == pytest.approx(-0.144)
    assert lecar.options["TOTAL"] == 30
    lecar.set(total=12.5, meth="cvode")
    assert lecar.get("total") == 12.5
    assert lecar.get("meth") == "cvode"
    with pytest.raises(ValueError):
        lecar.set(meth="no-such-method")


def test_run_matches_batch_mode(lecar, tmp_path):
    """The Python result equals what xppaut -silent writes, digit for digit."""
    sol = lecar.run()
    assert len(sol) == 601
    assert sol.t[0] == 0 and sol.t[-1] == pytest.approx(30)
    out = tmp_path / "mine.dat"
    sol.save(out)
    ref = ROOT / "build" / "cli" / ("xppaut-headless" +
                                    (".exe" if sys.platform == "win32" else ""))
    if not ref.exists():
        pytest.skip("xppaut-headless not built")
    (tmp_path / "lecar.ode").write_bytes((ODE / "lecar.ode").read_bytes())
    subprocess.run([str(ref), "lecar.ode", "-silent", "-outfile", "ref.dat"],
                   cwd=tmp_path, check=True, capture_output=True,
                   stdin=subprocess.DEVNULL)
    mine = [l.split() for l in out.read_text().splitlines()]
    theirs = [l.split() for l in (tmp_path / "ref.dat").read_text().splitlines()]
    assert mine == theirs


def test_run_is_repeatable_and_responds_to_parameters(lecar):
    a = lecar.run()["V"]
    b = lecar.run()["V"]
    np.testing.assert_array_equal(a, b)
    c = lecar.run(iapp=0.2)["V"]
    assert not np.allclose(a, c)


def test_sets(lecar):
    lecar.apply_set("hopf")
    assert lecar.get("phi") == pytest.approx(0.2)
    assert lecar.get("v4") == pytest.approx(0.3)


def test_an_option_needs_a_number(lecar):
    # XPPAUT reads numerical options with atof(): "abc" was 0, silently.
    total = lecar.get("TOTAL")
    with pytest.raises(xs.EngineError, match="the value must be a number"):
        lecar.set(total="abc")
    with pytest.raises(xs.EngineError, match="the value must be a number"):
        lecar.set(dt="1e-3x")
    assert lecar.get("TOTAL") == total
    lecar.set(total="50")                  # a number written as text is fine
    assert lecar.get("TOTAL") == 50


def test_an_unknown_name_raises(lecar):
    # XPPAUT's set_option() printed "!! Option GNA not recognized" and went
    # on, so m.set(gna=1) did nothing without a word.
    with pytest.raises(xs.EngineError, match="unknown name gna") as e:
        lecar.set(iapp=0.2, gna=1)
    assert e.value.kind == "name"
    assert lecar.get("iapp") == 0.2         # the names before it are set
    with pytest.raises(xs.EngineError, match="unknown name gna"):
        lecar.get("gna")
    # the options XPPAUT knows, the plot's ones too, are still taken
    lecar.set(xlo=-1, xplot="V", dfgrid=10, total=10)
    assert lecar.get("TOTAL") == 10


def test_equilibrium(lecar):
    eq = lecar.equilibrium()
    assert set(eq.values) == {"V", "W"}
    assert eq.eigenvalues.shape == (2,)
    assert eq.kind in {"saddle", "stable node", "unstable node",
                       "stable focus", "unstable focus"}
    eq2 = lecar.equilibrium(set_initial=True)
    assert lecar.ics["V"] == pytest.approx(eq2["V"])


def test_two_models_are_independent():
    with xs.load(ODE / "lecar.ode") as a, xs.load(ODE / "lecar.ode") as b:
        a.parameters["iapp"] = 0.3
        assert b.parameters["iapp"] == pytest.approx(0.05)
        assert not np.allclose(a.run()["V"], b.run()["V"])


def test_bad_model_raises_with_message():
    with pytest.raises(xs.EngineError) as err:
        xs.load(ODE / "hedge.ode")
    assert err.value.kind == "load"
    # hedge.ode is "x'=" with nothing on the right, then "y'=eps*x".
    assert "compiling X'" in str(err.value)


def test_from_text():
    m = xs.Model.from_text("x'=-a*x\npar a=2\ninit x=1\n@ total=1, dt=0.01\ndone\n")
    sol = m.run()
    assert sol["X"][-1] == pytest.approx(np.exp(-2), rel=1e-6)
    m.close()


def test_closed_model_refuses_work():
    m = xs.load(ODE / "lecar.ode")
    m.close()
    with pytest.raises(xs.EngineError):
        m.run()


def test_continue_run_appends_and_restores(lecar):
    sol = lecar.run(total=20)
    ics = dict(lecar.ics)
    longer = lecar.continue_run(sol, 15)
    assert len(longer) == len(sol) + len(lecar.last_run()) - 1
    assert longer.t[-1] == pytest.approx(35)
    assert np.array_equal(longer["V"][:len(sol)], sol["V"])
    assert np.all(np.diff(longer.t) > 0)
    # Initial conditions, T0 and the total time are as they were.
    assert dict(lecar.ics) == ics
    assert lecar.get("T0") == 0 and lecar.get("TOTAL") == 20


def test_last_run_is_the_engines_run(lecar):
    sol = lecar.run()
    assert np.array_equal(lecar.last_run()["V"], sol["V"])


def test_csv_is_exact(lecar, tmp_path):
    sol = lecar.run(iapp=0.1, total=50)
    sol.to_csv(tmp_path / "run.csv")
    lines = (tmp_path / "run.csv").read_text().splitlines()
    assert lines[0] == ",".join(sol.columns)
    back = np.array([[float(x) for x in l.split(",")] for l in lines[1:]])
    assert np.array_equal(back, sol.to_numpy())


def test_raising_maxstor_grows_the_storage(lecar):
    # Setting MAXSTOR alone used to leave the storage at its old size, so a
    # long run wrote past its end and crashed the process.
    lecar.set(total=300, maxstor=10000)
    assert len(lecar.run()) == 6001
    lecar.set(maxstor=100)  # less than allocated: runs grow it again
    assert len(lecar.run()) == 6001


def test_equilibrium_sweep_follows_the_branch(lecar):
    t = lecar.equilibrium_sweep("IAPP", np.linspace(0, 0.3, 7))
    assert t.columns == ["iapp", "V", "W", "unstable", "stable"]
    assert len(t) == 7
    # Two Hopf points between 0.05 and 0.25 (see test_auto): unstable there.
    assert list(t["unstable"]) == [1, 1, 2, 2, 2, 0, 0]
    assert lecar.parameters["iapp"] == pytest.approx(0.05)  # restored
    # Each row is an equilibrium at its value.
    lecar.parameters["iapp"] = 0.3
    eq = lecar.equilibrium({"V": t["V"][-1], "W": t["W"][-1]})
    assert eq["V"] == pytest.approx(t["V"][-1])


def test_find_equilibria_finds_all_three(lecar, tmp_path):
    box = {"V": (-0.6, 0.6), "W": (-0.1, 0.8)}
    eqs = lecar.find_equilibria(guesses=200, box=box)
    assert sorted(e.kind for e in eqs) == ["saddle", "stable node", "unstable focus"]
    # XPPAUT's random numbers repeat: a fresh model finds the same list.
    with xs.load(ODE / "lecar.ode") as other:
        again = other.find_equilibria(guesses=200, box=box)
    assert [e.values for e in again] == [e.values for e in eqs]
    eqs.to_csv(tmp_path / "eqs.csv")
    lines = (tmp_path / "eqs.csv").read_text().splitlines()
    assert lines[0] == "V,W,unstable,re1,im1,re2,im2"
    assert len(lines) == 4


def test_two_values_together_and_on_a_grid(lecar):
    peak = lambda s: s["V"][len(s) // 2:].max()   # noqa: E731
    gca = lecar.get("gca")
    line = lecar.sweep(("iapp", "gca"), [(0.1, 0.9), (0.3, 1.2)], measure=peak)
    grid = lecar.sweep_grid("iapp", [0.1, 0.3], "gca", [0.9, 1.0, 1.2], measure=peak)
    assert line.shape == (2,) and grid.shape == (3, 2)
    assert grid[0, 0] == line[0] and grid[2, 1] == line[1]   # the same runs
    assert lecar.get("iapp") == pytest.approx(0.05) and lecar.get("gca") == gca
    lecar.set(iapp=0.3, gca=1.0)
    assert peak(lecar.run()) == grid[1, 1]


def test_shift_lets_the_time_go_on(lecar):
    sol = lecar.run(total=20)
    lecar.ic_last(shift=True)
    assert lecar.get("T0") == pytest.approx(20)
    assert lecar.ics["V"] == pytest.approx(sol["V"][-1], abs=1e-6)
    again = lecar.run()
    assert again.t[0] == pytest.approx(20) and again.t[-1] == pytest.approx(40)
    lecar.ic_last()                       # Last alone leaves T0 alone
    assert lecar.get("T0") == pytest.approx(20)


def test_initial_values_from_a_file(lecar, tmp_path):
    lecar.run(iapp=0.1, total=33)
    lecar.ic_last()
    ics = dict(lecar.ics)
    path = lecar.write_ics(tmp_path / "ics.dat")
    lecar.set(V=0, W=0)
    assert dict(lecar.read_ics(path).ics) == ics          # exactly
    (tmp_path / "comma.txt").write_text("0.25, -0.125  7\n")
    assert dict(lecar.read_ics(tmp_path / "comma.txt").ics) == {"V": 0.25, "W": -0.125}
    (tmp_path / "short.dat").write_text("1.5\n")
    with pytest.raises(xs.EngineError, match="1 number"):
        lecar.read_ics(tmp_path / "short.dat")
    with pytest.raises(xs.EngineError, match="cannot open"):
        lecar.read_ics(tmp_path / "missing.dat")
    assert dict(lecar.ics) == {"V": 0.25, "W": -0.125}    # unchanged


def test_initial_values_from_a_formula(lecar):
    lecar.ic_formula("V", "vk + 0.1*gca")
    assert lecar.ics["V"] == pytest.approx(-0.7 + 0.1 * lecar.get("gca"))
    for target, formula in [("Q", "1"), ("V", "1+"), ("V[1..2", "1"),
                            ("V", "sin([j"), ("u[1..3]", "[j]")]:
        with pytest.raises(xs.EngineError):
            lecar.ic_formula(target, formula)
    assert lecar.ics["V"] == pytest.approx(-0.6)          # unchanged
    with xs.load(ODE / "amari.ode") as m:
        m.ic_formula("u[0..199]", "exp(-([j]-100)^2/50)")
        got = np.array([m.ics["u%d" % j] for j in range(200)])
        np.testing.assert_allclose(got, np.exp(-(np.arange(200) - 100.0) ** 2 / 50),
                                   rtol=1e-15)
        m.ic_formula("u[3..5]", "[j+1]/2")
        assert [m.ics["u%d" % j] for j in (3, 4, 5)] == [2, 2.5, 3]


def test_a_formula_reads_the_initial_values(lecar):
    # Not what XPPAUT's evaluator was left holding by the last run or
    # equilibrium, which the app and a script of its session do not share.
    lecar.set(V=-0.144, W=0.03)
    lecar.run()
    lecar.equilibrium()
    lecar.ic_formula("W", "V/10")
    assert lecar.ics["W"] == pytest.approx(-0.0144, rel=1e-15)
    lecar.ic_formula("V", "2*V + W")
    assert lecar.ics["V"] == pytest.approx(2 * -0.144 - 0.0144, rel=1e-15)
    after = lecar.run()          # and the run is as from those values
    assert after["V"][0] == pytest.approx(-0.3024, abs=1e-7)


def test_a_grid_as_a_table():
    t = xs.Table.from_grid("a", [1, 2], "b", [10, 20, 30], {"z": [[1, 2], [3, 4], [5, 6]]})
    assert list(t["a"]) == [1, 2, 1, 2, 1, 2]
    assert list(t["b"]) == [10, 10, 20, 20, 30, 30]
    assert list(t["z"]) == [1, 2, 3, 4, 5, 6]


class _Balanced(HTMLParser):
    """Fails on mismatched tags: the output must be well-formed."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.text = ""

    def handle_starttag(self, tag, attrs):
        self.stack.append(tag)

    def handle_endtag(self, tag):
        assert self.stack and self.stack.pop() == tag

    def handle_data(self, data):
        self.text += data


def _check_html(html):
    assert html.startswith("<")
    p = _Balanced()
    p.feed(html)
    p.close()
    assert not p.stack
    return p.text


def test_model_html(lecar):
    text = _check_html(lecar._repr_html_())
    assert "lecar.ode" in text and "iapp" in text and "initial value" in text
    assert "-0.144" in text


def test_model_html_escapes_names():
    with xs.Model.from_text("x'=-x\ninit x=1\ndone\n", name="a&b'.ode") as m:
        html = m._repr_html_()
    assert "a&amp;b&#x27;.ode" in html and "a&b'" not in html
    _check_html(html)


def test_trajectory_html(lecar):
    text = _check_html(lecar.run()._repr_html_())
    assert "points" in text and "RATE" in text


def test_trajectory_html_empty_and_escaped():
    assert "empty" in _check_html(xs.Trajectory({"T": np.array([])})._repr_html_())
    tr = xs.Trajectory({"T": np.array([0.0, 1.0]), "<&>": np.array([1.0, 2.0])})
    html = tr._repr_html_()
    assert "&lt;&amp;&gt;" in html and "<&>" not in html
    _check_html(html)


def test_equilibrium_html(lecar):
    eq = lecar.find_equilibria()
    text = _check_html(eq._repr_html_())
    html = eq._repr_html_()
    assert "stability" in text
    # One <td> per label, so "unstable" is not mistaken for "stable".
    assert html.count("<td>stable</td>") == sum(e.stable for e in eq)
    assert html.count("<td>unstable</td>") == sum(not e.stable for e in eq)
    for one in eq:
        title = "stable" if one.stable else "unstable"
        html = one._repr_html_()
        assert f"Equilibrium: {title} ({one.kind})" in html
        assert "eigenvalue" in _check_html(html)


def test_equilibrium_html_empty_and_escaped():
    assert "0 equilibria" in _check_html(xs.EquilibriumList(["V"])._repr_html_())
    e = xs.Equilibrium({"<&>": 1.0}, np.array([-1.0 + 2j, -1.0 - 2j]))
    html = e._repr_html_()
    assert "&lt;&amp;&gt;" in html
    assert "Equilibrium: stable (stable focus)" in html
    unstable = xs.Equilibrium({"x": 0.0}, np.array([0.5]))
    assert "Equilibrium: unstable (unstable node)" in unstable._repr_html_()
    _check_html(html)


def test_ensemble_equals_xppaut_batch(tmp_path):
    """The mean and variance of noisy runs, digit for digit as XPPAUT's
    batch mode writes them with @ stoch=1 and @ stoch=2."""
    ref = ROOT / "build" / "cli" / ("xppaut-headless" +
                                    (".exe" if sys.platform == "win32" else ""))
    with xs.load(ODE / "fhn_noise.ode") as m:
        ens = m.ensemble(20, total=50)
        assert ens.trials == 20 and len(ens.mean) == 1001
        assert ens.mean.columns == ["T", "V", "W"]
        assert np.all(ens.variance["V"][1:] > 0)        # the runs differ
        np.testing.assert_allclose(ens.std["V"] ** 2, ens.variance["V"])
        assert m.get("a") == 0.25                         # put back
        t = ens.to_table()
        assert t.columns == ["T", "V_mean", "V_var", "W_mean", "W_var"]
    with xs.load(ODE / "fhn_noise.ode") as m, pytest.raises(xs.EngineError):
        m.ensemble(1)
    if not ref.exists():
        pytest.skip("xppaut-headless not built")
    text = (ODE / "fhn_noise.ode").read_text()
    for stoch, part in ((1, ens.mean), (2, ens.variance)):
        d = tmp_path / str(stoch)
        d.mkdir()
        (d / "m.ode").write_text(text.replace(
            "done", "@ stoch=%d,rangeover=a,rangestep=19,rangelow=0.25,"
                    "rangehigh=0.25,rangereset=yes,rangeoldic=yes,total=50\ndone" % stoch))
        subprocess.run([str(ref), "m.ode", "-silent"], cwd=d, check=True,
                       capture_output=True, stdin=subprocess.DEVNULL)
        mine = [" ".join("%.8g" % v for v in row) for row in part.to_numpy()]
        theirs = [" ".join(l.split()) for l in (d / "output.dat").read_text().splitlines()]
        assert mine == theirs
