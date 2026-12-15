from pathlib import Path

import numpy as np
import pytest

import xpplab as xs

ROOT = Path(__file__).resolve().parents[2]
ODE = ROOT / "engine" / "xppaut" / "ode"


@pytest.fixture
def lecar_hopf():
    with xs.load(ODE / "lecar.ode") as m:
        m.apply_set("hopf")
        yield m


def test_equilibrium_branch_finds_two_hopf_points(lecar_hopf):
    d = lecar_hopf.auto.equilibria("iapp")
    hb = d.special("HB")
    assert [round(p.value, 4) for p in hb] == [0.2625, 0.4569]
    assert all(not p.periodic for p in d)
    assert hb[0].description == "Hopf bifurcation"


def test_periodic_orbits_from_hopf(lecar_hopf):
    d = lecar_hopf.auto.equilibria("iapp")
    orbits = lecar_hopf.auto.continue_from(d.first("HB"), "periodic", nmax=150)
    assert len(orbits) == 150
    assert orbits.termination == "step_limit"
    assert all(p.periodic for p in orbits)
    folds = orbits.special("LP")
    assert folds and folds[0].value == pytest.approx(0.2484, abs=1e-3)
    assert folds[0].period > 0
    # The whole diagram holds both runs.
    assert len(lecar_hopf.auto.diagram) == len(d) + len(orbits)


def test_periodic_restart_has_no_spectrum_and_roundtrips(lecar_hopf, tmp_path):
    auto = lecar_hopf.auto
    steady = auto.equilibria("iapp")
    periodic = auto.continue_from(steady.first("HB"), "periodic", nmax=5)
    inherited = steady[-1].multipliers
    assert np.isfinite(inherited).all()
    for point in (steady[0], periodic[0]):
        assert np.isnan(point.multipliers.real).all()
        assert np.isnan(point.multipliers.imag).all()
    for point in periodic[1:]:
        assert np.isfinite(point.multipliers).all()
        assert min(abs(point.multipliers - 1)) < .01

    path = tmp_path / "spectrum.auto"
    auto.save(path)
    restored = auto.load(path)
    for expected in [steady[0], steady[-1], *periodic]:
        np.testing.assert_array_equal(restored[expected.index].multipliers, expected.multipliers)

    # Older files saved the final equilibrium's spectrum in the restart.
    # Emulate its two finite pairs, preserving the rest of the diagram.
    rows = path.read_text().splitlines()
    for point in (steady[0], periodic[0]):
        key = [str(point.branch), str(point.point)]
        header = next(i for i, row in enumerate(rows)
                      if len(row.split()) == 12 and row.split()[1:3] == key)
        for i, z in enumerate(inherited):
            fields = rows[header + 2 + i].split()
            assert len(fields) == 6 and all(np.isnan(float(v)) for v in fields[-2:])
            rows[header + 2 + i] = " ".join([*fields[:4], str(z.real), str(z.imag)])
    path.write_text("\n".join(rows) + "\n")
    legacy = auto.load(path)
    for expected in [steady[0], steady[-1], *periodic]:
        np.testing.assert_array_equal(legacy[expected.index].multipliers, expected.multipliers)

    suppressed = auto.continue_from(steady.first("HB"), "periodic", suppbp=1, nmax=4)
    for point in suppressed:
        assert np.isnan(point.multipliers.real).all()
        assert np.isnan(point.multipliers.imag).all()


@pytest.mark.parametrize("key, value", [
    ("npr", -1), ("nmax", 1.5), ("ntst", 2**31), ("itmx", 0), ("itnw", -2),
    ("epss", 0), ("epsl", -1e-8), ("epsu", np.inf), ("dsmax", 0),
    ("ds", np.nan), ("ncol", 1), ("ncol", 8), ("nwtn", 3.125),
])
def test_bad_precision_group_is_atomic_and_engine_also_refuses(lecar_hopf, key, value):
    a = lecar_hopf.auto
    before = a.settings
    with pytest.raises(ValueError, match=key):
        a.set(parmin=-27, **{key: value})
    assert a.settings == before
    with pytest.raises(xs.EngineError, match=key.upper()):
        a._eng.call("xppe_auto_set", key.encode(), float(value))
    assert a.settings == before


def test_recover_after_bad_mesh_order_in_model():
    source = "par p=0\nx'=p-x\n@ ncol=8\ndone\n"
    with xs.Model.from_text(source) as model:
        a = model.auto
        assert a.get("ncol") == 8
        with pytest.raises(xs.EngineError, match="NCOL"):
            a.equilibria("p")
        d = a.equilibria("p", ncol=4, ds=.01, dsmax=.025, npr=0, nmax=15)
        assert len(d) == 15 and d[-1].termination == "step_limit"


def test_settings_roundtrip(lecar_hopf):
    lecar_hopf.auto.set(nmax=123, ds=0.005)
    assert lecar_hopf.auto.get("nmax") == 123
    assert lecar_hopf.auto.settings["ds"] == pytest.approx(0.005)


def test_prepare_stable_cycle_for_phase_analysis(lecar_hopf):
    m = lecar_hopf
    steady = m.auto.equilibria("iapp")
    branch = m.auto.continue_from(steady.first("HB"), "periodic", nmax=50, npr=10)
    old = {key: m.get(key) for key in ("IAPP", "DT", "NOUT", "V", "W", "TOTAL", "T0", "TRANS")}
    with pytest.raises(xs.EngineError, match="stable labelled"):
        m.auto.prepare_cycle(branch.label(5))
    assert all(m.get(key) == value for key, value in old.items())

    point = branch.label(8)
    bound = m.get("BOUND")
    m.set(BOUND=0.01)
    with pytest.raises(xs.EngineError, match="V out of bounds"):
        m.auto.prepare_cycle(point)
    assert all(m.get(key) == value for key, value in old.items())
    m.set(BOUND=bound)
    sol = m.auto.prepare_cycle(point)
    assert len(sol) == 401
    assert sol.t[-1] == pytest.approx(point.period, abs=2e-6)
    assert np.diff(sol.t) == pytest.approx(point.period / 400, abs=2e-6)
    assert m.get("IAPP") == point.value and m.get("NOUT") == 1
    assert m.get("DT") == pytest.approx(point.period / 400)
    assert all(m.get(key) == old[key] for key in ("V", "W", "TOTAL", "T0", "TRANS"))
    m.adjoint()
    phase, _ = m.asymptotic_phase([sol["V"][100], sol["W"][100]])
    assert phase == pytest.approx(0.25, abs=2e-5)
    reduction = m.phase_model({"V": "V'-V"})
    locked = np.isfinite(reduction["locked"])
    assert reduction["locked"][locked] / point.period == pytest.approx([0, 0.5])
    assert list(reduction["stable"][locked]) == [1, 0]
    with pytest.raises(KeyError):
        lecar_hopf.auto.set(bogus=1)


def test_invalid_action_is_explained(lecar_hopf):
    d = lecar_hopf.auto.equilibria("iapp")
    with pytest.raises(ValueError) as err:
        lecar_hopf.auto.continue_from(d.first("HB"), "doubling")
    assert "periodic" in str(err.value)


def test_two_parameter_hopf_curve(lecar_hopf):
    d = lecar_hopf.auto.equilibria("iapp")
    curve = lecar_hopf.auto.continue_from(d.first("HB"), "two-parameter",
                                          second="gca", nmax=60)
    assert len(curve) > 10
    assert all(p.two_parameter for p in curve)
    assert {p.parameter2 for p in curve} == {"gca"}


def test_a_second_run_goes_on_numbering(lecar_hopf):
    """Labels and branches of a second run from scratch do not repeat the
    first's (#131): auto from 2 then continued the wrong Hopf point."""
    m = lecar_hopf
    m.auto.set(parmax=0.6, nmax=200)
    first = m.auto.equilibria("iapp")
    early = first.label(2)
    m.set(gk=2.4)
    m.auto.equilibria("iapp")
    labels = [p.label for p in m.auto.diagram if p.label]
    assert len(labels) == len(set(labels)) == 7
    assert sorted({p.branch for p in m.auto.diagram}) == [1, 2]
    assert m.auto.diagram.label(5).value == pytest.approx(0.05)   # the 2nd start
    late = m.auto.diagram.label(6)
    assert late.type == "HB" and late.value == pytest.approx(0.315, abs=1e-3)
    # each Hopf point is continued from itself
    m.set(gk=2.0)
    orbits = m.auto.continue_from(early, "periodic")
    assert orbits[0].value == pytest.approx(early.value, abs=1e-4)
    m.set(gk=2.4)
    orbits = m.auto.continue_from(late, "periodic")
    assert orbits[0].value == pytest.approx(late.value, abs=1e-4)
    # after a reset, labels start at 1 again
    m.auto.reset()
    assert m.auto.equilibria("iapp").label(1).type == "EP"


def test_a_diagram_of_another_model_is_refused(lecar_hopf, tmp_path):
    """auto load took a diagram of another model, and continuing from it
    failed (#131). fhn.ode has the same variables, V and W."""
    lecar_hopf.auto.equilibria("iapp")
    lecar_hopf.auto.save(tmp_path / "lecar.auto")
    text = (tmp_path / "lecar.auto").read_text()
    assert text.rstrip().splitlines()[-1] == (
        "# XPP Lab model: variables V W; parameters iapp phi v1 v2 v3 v4 gca vk")
    with xs.load(ODE / "fhn.ode") as f:
        f.auto.equilibria("I_0", parmax=1)
        n = len(f.auto.diagram)
        with pytest.raises(xs.EngineError, match="was not loaded: it is a diagram "
                           "of a model with the variables V W and the parameters iapp"):
            f.auto.load(tmp_path / "lecar.auto")
        assert len(f.auto.diagram) == n          # the diagram shown stays
        # a file without the line (XPPAUT's) is not checked, as before
        old = tmp_path / "old.auto"
        old.write_text("".join(ln for ln in text.splitlines(True)
                               if not ln.startswith("# XPP Lab")))
        assert len(f.auto.load(old)) == len(lecar_hopf.auto.diagram)
    # the right model loads, and continues from its labels
    lecar_hopf.auto.reset()
    lecar_hopf.auto.load(tmp_path / "lecar.auto")
    assert len(lecar_hopf.auto.continue_from(2, "periodic", nmax=20)) == 20


def test_reset(lecar_hopf):
    lecar_hopf.auto.equilibria("iapp")
    assert len(lecar_hopf.auto.diagram) > 0
    lecar_hopf.auto.reset()
    assert len(lecar_hopf.auto.diagram) == 0


def test_dataframe_and_plot(lecar_hopf):
    pytest.importorskip("pandas")
    mpl = pytest.importorskip("matplotlib")
    mpl.use("Agg")
    d = lecar_hopf.auto.equilibria("iapp")
    lecar_hopf.auto.continue_from(d.first("HB"), "periodic", nmax=100)
    full = lecar_hopf.auto.diagram
    df = full.to_pandas()
    assert {"branch", "type", "stable", "iapp", "V_max", "V_min"} <= set(df.columns)
    ax = full.plot("V")
    assert ax.get_xlabel() == "iapp"


def test_auto_disambiguates_endpoints_and_clears_the_reason(lecar_hopf):
    a = lecar_hopf.auto
    capped = a.equilibria("iapp", nmax=5)
    assert capped[-1].type == "EP" and capped.termination == "step_limit"
    bounded = a.equilibria("iapp", nmax=200, parmax=.1)
    assert bounded[-1].type == "EP" and bounded.termination == "parameter_max"
    assert bounded[-1].value > .1
    by_norm = a.equilibria("iapp", normmax=.01, parmax=.5)
    assert by_norm.termination == "norm_max"
    assert capped.termination == "step_limit"
    assert a.diagram.termination is None and capped[:2].termination is None
    a.reset()
    assert a._eng.call("xppe_auto_termination") == b"not_run"


def test_a_failed_continuation_leaves_the_parameters_usable(tmp_path):
    # coaster2D's steady states are not isolated (X, Z and L can rest at any
    # value), so AUTO's first Newton steps diverge and it stops with MX. It
    # used to leave the parameter at its last trial value, NaN, which broke
    # every later run of the model.
    with xs.load(ODE / "coaster2D.ode") as m:
        d = m.auto.equilibria("drag")
        assert d.special("MX"), d
        assert d.termination == "corrector_failure"
        path = tmp_path / "partial.csv"
        d.to_csv(path)
        assert len(path.read_text().splitlines()) == len(d) + 1
        assert m.parameters["drag"] == pytest.approx(1.2)
        d = m.auto.equilibria("drag")          # again, from where it stopped
        assert m.parameters["drag"] == pytest.approx(1.2)
        sol = m.run(total=20)
        assert len(sol["t"]) > 100 and sol["M"][-1] == pytest.approx(3.14159, abs=1e-3)


def test_auto_leaves_the_parameters_as_they_were():
    # AUTO evaluates the model at trial values and XPPAUT kept the last one:
    # in 6x6.ode on x86-64 Windows and Linux a step jumps from a = 0.26 to
    # a = -1.3e6, which then stayed the model's parameter (on Intel macOS the
    # branch ends elsewhere). The diagram keeps the points; the model does not.
    with xs.load(ODE / "6x6.ode") as m:
        d = m.auto.equilibria("a")
        assert any(p.value != 0.0 for p in d.points)      # AUTO moved a
        assert m.parameters["a"] == 0.0


def test_a_singular_matrix_stops_only_the_continuation():
    # forcpend.ode meets a zero pivot in AUTO's linear solver (ge() in
    # autlib1.c), where XPPAUT exits. The continuation ends there with its
    # points kept, and the engine goes on working.
    with xs.load(ODE / "forcpend.ode") as m:
        d = m.auto.equilibria("f")
        assert d.special("BP")
        assert "AUTO stopped here" in m.log
        assert d.termination == "numerical_failure"
        assert m.parameters["f"] == pytest.approx(0.1)
        d = m.auto.equilibria("w")                  # the same engine, again
        assert len(m.run(total=10)["t"]) > 10
        # Move off the singular forcing amplitude. At t=0, x=asin(a)
        # is a simple root for a=.4 and every value of the damping.
        m.set(a=.4, x=np.arcsin(.4), y=0)
        recovery = m.auto.equilibria("f", nmax=5)
        assert recovery.termination == "step_limit"


KITE = """
par vw=8,lam=245,clmax=1.2,cd0=0.06,k=0.12
number grav=9.81,len=100
vwtilde=vw/sqrt(grav*len)
vat=omg+vwtilde*sin(gamma)
van=vwtilde*cos(gamma)
va2=vat^2+van^2
alpha=atan2(van,vat)
cl=clmax*sin(2*alpha)
cd=cd0+k*cl^2
gamma'=omg
omg'=-cos(gamma)+lam*va2*(cl*sin(alpha)-cd*cos(alpha))
aux alpha_deg=180*alpha/pi
init gamma=1.3089969389957472,omg=0
@ meth=rungekutta,dt=0.02,total=80,maxstor=100000,xp=gamma,yp=omg
@ parmin=0,parmax=8,ds=-0.02,dsmin=0.00001,dsmax=0.05,nmax=400,npr=10,ntst=60
%s
done
"""


def _grab_periodic_and_run(bound_line):
    with xs.Model.from_text(KITE % bound_line, "kite.ode") as m:
        d = m.auto.equilibria("vw")
        m.auto.continue_from(d.first("HB"), "periodic")
        orbit = next(p for p in m.auto.diagram.labelled() if p.periodic)
        m.auto._eng.call("xppe_auto_grab", orbit.label)
        return m.run().t[-1]


def test_aux_quantity_beyond_bound_stops_integration():
    # An aux in degrees passes the default bound of 100, and XPPAUT stops.
    assert _grab_periodic_and_run("") < 80


def test_raised_bound_lets_grabbed_orbit_run_to_total():
    assert _grab_periodic_and_run("@ bound=1000000") == pytest.approx(80)


def test_diagram_csv(lecar_hopf, tmp_path):
    d = lecar_hopf.auto.equilibria("iapp")
    d.to_csv(tmp_path / "d.csv")
    lines = (tmp_path / "d.csv").read_text().splitlines()
    head = lines[0].split(",")
    assert head[:7] == ["branch", "point", "type", "label", "stable", "periodic",
                        "two_parameter"]
    assert head[-4:] == ["V_max", "W_max", "V_min", "W_min"]
    assert len(lines) == len(d) + 1
    row = dict(zip(head, lines[1 + d.points.index(d.first("HB"))].split(",")))
    assert row["type"] == "HB" and row["parameter"] == "iapp"
    assert float(row["value"]) == d.first("HB").value


def test_homoclinic_tail_is_not_littered_with_limit_points():
    # The kite's periodic branch runs into a homoclinic orbit: the period
    # grows to 1e6 at a fixed parameter, and AUTO flags an LP almost every
    # step. Those are noise and must not be reported as bifurcations.
    with xs.Model.from_text(KITE % "", "kite.ode") as m:
        d = m.auto.equilibria("vw")
        orbits = m.auto.continue_from(d.first("HB"), "periodic")
        assert max(p.period for p in orbits) > 1e5
        flagged = [p for p in orbits if p.type in ("LP", "BP", "PD", "TR")]
        # None on the tail itself (ten times the first period and more),
        # where they were about 65 before. On the way there AUTO's test
        # functions are at the edge of rounding: the Windows build flags one
        # BP, the manylinux wheel (an older glibc's libm) three.
        first = orbits.points[0].period
        assert not [p for p in flagged if p.period >= 10 * first]
        assert len(flagged) <= 4


def test_a_saved_diagram_comes_back_and_can_be_continued(lecar_hopf, tmp_path):
    a = lecar_hopf.auto
    a.set(parmax=0.6, nmax=220)
    a.equilibria("iapp")
    a.continue_from(a.diagram.first("HB"), "periodic")
    before = a.diagram
    a.save(tmp_path / "d.auto")
    a.reset()
    assert len(a.diagram) == 0
    after = a.load(tmp_path / "d.auto")
    # Exactly: XPPAUT itself wrote 6 digits (see docs/upstream-issues.md).
    assert [(p.value, p.norm, p.umax, p.stable) for p in after] == \
           [(p.value, p.norm, p.umax, p.stable) for p in before]
    assert a.get("parmax") == 0.6
    periodic = [p for p in after.labelled() if p.periodic]
    more = a.continue_from(periodic[-1], "extend")    # AUTO's restart data came too
    assert len(more) > 0
    with xs.load(ODE / "lecar.ode") as fresh:
        assert len(fresh.auto.load(tmp_path / "d.auto")) == len(before)


def test_the_orbit_at_a_point(lecar_hopf):
    a = lecar_hopf.auto
    a.set(parmax=0.6, nmax=220)
    a.equilibria("iapp")
    orbits = a.continue_from(a.diagram.first("HB"), "periodic")
    p = [q for q in orbits.labelled() if q.periodic][1]
    sol = a.orbit(p)
    assert len(sol) > 10 and sol.t[0] == 0
    assert sol.t[-1] == pytest.approx(p.period, rel=1e-6)
    assert sol["V"].max() == pytest.approx(p.umax["V"], abs=1e-3)
    with pytest.raises(xs.EngineError, match="steady state"):
        a.orbit(a.diagram.first("HB"))


def test_diagram_and_point_html(lecar_hopf):
    from html.parser import HTMLParser
    d = lecar_hopf.auto.equilibria("iapp")
    for obj in (d, d.first("HB"), d[:0]):
        html = obj._repr_html_()
        assert html.startswith("<")
        HTMLParser().feed(html)
    html = d._repr_html_()
    special = d.special()
    # "unstable" contains "stable", so count whole cells.
    for label in ("stable", "unstable", "unknown"):
        assert html.count(f"<td>{label}</td>") == sum(
            p.stability_description == label for p in special)
    for p in d.special("HB"):
        label = "stable" if p.stable else "unstable"
        assert (f"<tr><td>HB</td><td>{p.label}</td><td>{label}</td>"
                f"<td>{p.parameter}</td>") in html
    hb = d.first("HB")
    label = "stable" if hb.stable else "unstable"
    ph = hb._repr_html_()
    assert f"<tr><td>stability</td><td>{label}</td></tr>" in ph
    assert f"<tr><td>label</td><td>{hb.label}</td></tr>" in ph
    assert "<tr><td>type</td><td>HB (Hopf bifurcation)</td></tr>" in ph
