"""A sampled cycle is an input guess, with its own clock and provenance."""
import math

import numpy as np
import pytest

import xpplab as xs


OSC = """\
par a=.25,w=1
g=a-x*x-y*y
x'=g*x-w*y
y'=w*x+g*y
init x=.5,y=0
@ meth=rungekutta,dt=.01,total=10,maxstor=5000
@ ds=.01,dsmax=.01,nmax=4,parmin=-1,parmax=2
done
"""
GRID = dict(dt=math.tau / 512, total=math.tau)
AUTO = dict(ntst=32, ncol=4, iad=0, iads=0, npr=2,
            epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12)


def test_seed_is_a_measurement_and_keeps_the_trajectory_and_selection(tmp_path):
    with xs.Model.from_text(OSC) as m:
        original = m.run(**GRID)
        seed = m.auto.cycle_seed()
        assert seed.samples == 513 and seed.period == float(np.float32(math.tau))
        assert not seed.imported and seed.moving == 2 and seed.variable == "Y"
        assert seed.closure == abs(original["Y"][-1] - original["Y"][0]) / np.ptp(original["Y"])
        assert seed.time_error == np.max(abs(original.t / seed.period - np.arange(513) / 512))
        assert seed.closure < 1e-8 and seed.time_error < 1e-7
        first = m.auto.start("periodic", "a", **AUTO)
        assert len(first) == 4 and first.termination == "step_limit"
        assert first[0].period == seed.period
        assert abs(first[-1].period - math.tau) < 1e-9
        assert all(point.periodic for point in first)
        assert first[-1].stability_description == "stable"
        m.auto.diagram.to_csv(tmp_path / "before.csv", evidence=True)
        orbit = m.auto.orbit(first[-1])
        imported = m.auto.cycle_seed()
        assert imported.imported and imported.samples == len(orbit) == 129
        assert imported.closure < 1e-6 and imported.time_error < 1e-7
        m.auto.diagram.to_csv(tmp_path / "after.csv", evidence=True)
        assert (tmp_path / "after.csv").read_bytes() == (tmp_path / "before.csv").read_bytes()
        m.run(**GRID)
        assert not m.auto.cycle_seed().imported


def test_multiple_turns_are_admissible_guesses_not_minimal_periods():
    with xs.Model.from_text(OSC) as m:
        m.run(dt=math.tau / 512, total=math.tau * 2)
        assert m.auto.cycle_seed().period == float(np.float32(2 * math.tau))


@pytest.mark.parametrize("changes,reason", [
    ({"t0": .5}, "time zero"), ({"trans": .01}, "time zero"),
    ({"total": math.pi}, "endpoints of X"), ({"x": 0}, "stationary"),
    ({"total": .0123}, "longer trajectory"),
    ({"total": math.tau * 4, "poimap": "section", "poivar": "x"}, "Poincare"),
])
def test_bad_inputs_do_not_append_points_or_replace_settings(changes, reason, tmp_path):
    with xs.Model.from_text(OSC) as m:
        m.run(**GRID)
        m.auto.start("periodic", "a", **AUTO)
        m.auto.diagram.to_csv(tmp_path / "before.csv", evidence=True)
        settings = m.auto.settings
        m.run(**{**GRID, **changes})
        # The source of Poincare data is a property of the stored samples.
        if "poimap" in changes:
            m.set_options(poimap="off")
        with pytest.raises(xs.EngineError, match=reason):
            m.auto.start("periodic", "w", ntst=51)
        assert m.auto.settings == settings
        m.auto.diagram.to_csv(tmp_path / "after.csv", evidence=True)
        assert (tmp_path / "after.csv").read_bytes() == (tmp_path / "before.csv").read_bytes()
        assert m.auto.diagram[-1].termination == "step_limit"


def test_each_state_is_measured_in_its_own_units():
    with xs.Model.from_text(OSC.replace("init ", "z'=1e-12\ninit ")) as m:
        m.run(**GRID)
        with pytest.raises(xs.EngineError, match="endpoints of Z differ by 100%"):
            m.auto.cycle_seed()


def test_failed_and_stopped_runs_cannot_supply_a_new_cycle():
    with xs.Model.from_text(OSC) as m:
        with pytest.warns(RuntimeWarning, match="incomplete"):
            m.run(**GRID, bound=.49)
        with pytest.raises(xs.EngineError, match="uninterrupted"):
            m.auto.start("periodic", "a")
    with xs.Model.from_text(OSC.replace("init ", "global 1 t-6.28 {arret=1}\ninit ")) as m:
        s = m.run(total=2 * math.tau, dt=math.tau / 512)
        assert len(s) < 550
        with pytest.raises(xs.EngineError, match="uninterrupted"):
            m.auto.cycle_seed()


def test_discrete_dynamics_cannot_silently_switch_to_fixed_points():
    with xs.Model.from_text("par a=1\nx(t+1)=-a*x\ninit x=1\n@ meth=discrete,total=6\ndone\n") as m:
        m.run()
        with pytest.raises(xs.EngineError, match="discrete map"):
            m.auto.start("periodic", "a")
        assert not m.auto.diagram


def test_no_trajectory_and_no_spurious_state_changes():
    with xs.Model.from_text(OSC) as m:
        for kind, other in [("periodic", {}), ("bvp", {}),
                            ("homoclinic", dict(second="w", left=[0, 0])),
                            ("heteroclinic", dict(second="w", left=[0, 0], right=[1, 0]))]:
            with pytest.raises(xs.EngineError, match="completed trajectory"):
                m.auto.start(kind, "a", **other)
        assert not m.auto.diagram


def test_legacy_morris_lecar_start_retains_the_sampled_period():
    # The unaligned guess in the original Python guide ends at 15.6.
    with xs.load(xs.example("lecar.ode")) as m:
        m.apply_set("hopf")
        estimate, sol = m.set(iapp=.3).limit_cycle()
        seed = m.auto.cycle_seed()
        assert 0 < seed.closure < .01
        assert seed.period == sol.t[-1] < estimate
        branch = m.auto.start("periodic", "iapp", nmax=30)
        assert len(branch) == 30 and branch[0].period == seed.period
        assert branch.first("LP").label == 2
