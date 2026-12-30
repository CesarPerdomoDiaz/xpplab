"""Independent model and solver names through native runs, checkpoints and replay."""
from copy import deepcopy
import json
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs
from xpplab import recover
from xpplab.basins import equilibrium_basins, read_basins, run_basins
from xpplab.calibration import read_calibration, run_calibration
from xpplab.identification import Observation
from xpplab.mcp import Session, ToolError
from xpplab.recurrence import read_returns, run_returns
from xpplab.studies import _save_grid, read_grid, run_grid
from xpplab.sweeps import read_sweep, run_sweep


SOURCE = Path(__file__).resolve().parents[2] / "tests" / "models" / "solver_names.ode"
PARAMETERS = dict(dt=2., nout=.125, meth=.4, poimap=.125, maxstor=.1)
DECAY = ("par dt=2,nout=.125,meth=.4,maxstor=.1,newt_tol=.75\n"
         "x'=-dt*x\ny'=-dt*y\n@ dt=.125,total=2,nout=2,maxstor=100\ndone\n")
BASIN = dict(axes={"x": [0., 1.], "y": [0., 1.]}, guesses=[dict(x=0., y=0.)],
             dwell=.25, radii=[.2, .2])


def recover_study(partial, reader, capsys):
    """Both actions run on the checksummed bytes. Each parent remains unchanged."""
    for action in ("--resume", "--replay"):
        original = partial.path.read_bytes()
        digest = partial.record["record_sha256"]
        code = recover.main([action, str(partial.path), "--trust-model", "--expect", digest])
        report = json.loads(capsys.readouterr().out)
        assert not code and report["status"] == "ok", report
        assert original == partial.path.read_bytes()
        result = reader(report["result"]["path"])
        assert result.path != partial.path and result.stop == "completed"
        if action == "--replay":
            assert report["comparison"]["same_results"]
        else:
            assert report["restored"] > 0
        partial = result
    return partial


@pytest.mark.parametrize("kind", ["grid", "path"])
def test_parameter_axis_and_storage_growth_survive_scripts_and_recovery(tmp_path, capsys, kind):
    # The scalar exact solution is x0 + dt*t. The solver must use a fixed
    # step of 1/8 for every coefficient, storing five rows in a growing buffer.
    session = Session(workdir=tmp_path)
    try:
        if kind == "grid":
            report = session.sweep_grid(str(SOURCE), "dt", 1, 2, "X", 0, 1, "X", steps=2,
                                        steps2=2, measure="final", max_trials=2)
            reader, expected = read_grid, [[1., 2.], [2., 3.]]
        else:
            report = session.sweep_path(str(SOURCE), "dt", [1., 2., 3.], "X",
                                        continue_runs=True, round_trip=True, max_trials=2)
            reader, expected = read_sweep, [1., 3., 6., 8., 9.]
    finally:
        session.close()
    partial = reader(report["study"])
    assert partial.stop == "budget"
    namespace = {}
    exec(report["python"], namespace)
    if kind == "grid":
        with namespace["m"] as model:
            np.testing.assert_array_equal(namespace["measurements"], expected[0])
            assert model.get_option("MAXSTOR") >= 5 and model.get("maxstor") == .1
    else:
        assert namespace["study"].compare(partial)["same_results"]
    study = recover_study(partial, reader, capsys)
    np.testing.assert_array_equal(study.values, expected)
    settings = study.record["settings"]
    assert settings["parameters"] == PARAMETERS
    opts = settings["options"]
    assert (opts["DT"], opts["NOUT"], opts["METH"], opts["MAXSTOR"]) == (.125, 2, "rungekutta", 4)
    rows = (study.record["diagnostics"] if kind == "grid"
            else [row["diagnostics"] for row in study.record["trials"]])
    assert all((d["dt"], d["nout"], d["samples"], d["solver_time"]) == (.125, 2, 5, 1) for d in rows)
    if kind == "path":
        invalid = deepcopy(study.record)
        invalid["trials"][0]["diagnostics"]["samples"] = 6
        _save_grid(tmp_path / "edited.json", invalid)
        with pytest.raises(ValueError):
            read_sweep(tmp_path / "edited.json")


def test_old_engine_cannot_archive_a_hidden_control_left_at_its_default(tmp_path, monkeypatch):
    pytest.importorskip("scipy")
    original = xs.Model.__init__

    def legacy(model, *args, **kwargs):
        original(model, *args, **kwargs)
        model._engine.api_version = 35

    monkeypatch.setattr(xs.Model, "__init__", legacy)
    src = tmp_path / "rate.ode"
    src.write_text("par nout=1\nx'=nout\n@ dt=.125,total=1,nout=2\ndone\n")
    with pytest.raises(ValueError, match="API 36"):
        run_calibration(src, [Observation([1.], {"X": [1.]})], bounds={"nout": (0., 4.)},
                        starts=[{"nout": 1.}], workdir=tmp_path)
    assert not list(tmp_path.glob("*.json"))


def test_empty_checkpoint_requires_both_meanings_of_a_shared_name(tmp_path, monkeypatch):
    empty = run_grid(SOURCE, ("dt", 1, 2, 2), ("X", 0, 1, 2), "X",
                     cancelled=lambda: True, workdir=tmp_path)
    assert empty.completed == 0
    monkeypatch.setattr(xs.Model, "_from_source_bytes", lambda *a, **k: pytest.fail("reader ran model"))
    for key in ("DT", "METH", "MAXSTOR"):
        edited = deepcopy(empty.record)
        del edited["settings"]["options"][key]
        _save_grid(tmp_path / "edited.json", edited)
        with pytest.raises(ValueError):
            read_grid(tmp_path / "edited.json")


@pytest.mark.parametrize("kind", ["grid", "path"])
def test_sorted_json_cannot_change_solver_assignment_order(tmp_path, kind):
    # A map enforces DT=1 until the method changes. Reordering dictionary
    # keys used to set dt first and silently undo the requested step.
    source = "par k=0\nx'=k*x\ninit x=1\n@ meth=discrete,total=1\ndone\n"
    kwargs = dict(values={"meth": "rk4", "dt": .125}, max_trials=1, workdir=tmp_path)
    z = np.array([.5, 1.]) / 8
    gain = (1 + z + z**2 / 2 + z**3 / 6 + z**4 / 24)**8
    if kind == "grid":
        partial = run_grid(source, ("k", .5, 1, 2), ("X", 1, 2, 2), "X", measure="final", **kwargs)
        expected, reader = np.array([gain, 2*gain]), read_grid
    else:
        partial = run_sweep(source, "k", [.5, 1], "X", **kwargs)
        expected, reader = gain, read_sweep
    ordered = tmp_path / "sorted.json"
    ordered.write_text(json.dumps(partial.record, sort_keys=True))
    saved = reader(ordered)
    assert saved.fingerprint == partial.fingerprint
    assert list(saved.record["settings"]["overrides"]) == ["dt", "meth"]
    assert saved.record["settings"]["override_order"] == ["meth", "dt"]
    complete = saved.resume()
    assert complete.compare(complete.replay())["same_results"]
    np.testing.assert_array_equal(complete.values, expected.astype(np.float32))
    invalid = deepcopy(saved.record)
    invalid["settings"]["override_order"] = ["dt", "dt"]
    _save_grid(ordered, invalid)
    with pytest.raises(ValueError):
        reader(ordered)
    invalid = deepcopy(saved.record)
    invalid["settings"]["overrides"]["dt"] = 1.
    _save_grid(ordered, invalid)
    with pytest.raises(ValueError, match="did not take effect"):
        reader(ordered)


@pytest.mark.parametrize("values", [{"NOUT": 1, "NJMP": 2}, {"TOL": .1, "toler": .2},
                                    {"ATOL": .1, "ATOLER": .2}, {"njmp": 0},
                                    {"njmp": 2.5}, {"poimap": 1}])
def test_aliased_or_ignored_solver_controls_do_not_start_trials(tmp_path, monkeypatch, values):
    source = "par k=0\nx'=k\n@ dt=.125,total=1,poivar=x,poipln=.25\ndone\n"
    monkeypatch.setattr(xs.Model, "run", lambda *a, **k: pytest.fail("invalid study ran"))
    with pytest.raises(ToolError):
        run_grid(source, ("k", 1, 2, 2), ("X", 0, .125, 2), "X",
                 measure="final", values=values, workdir=tmp_path)
    assert not list(tmp_path.glob("*.json"))


def test_model_solver_aliases_survive_grid_path_and_basin_recovery(tmp_path):
    # METHOD and NJMP in a model option line refer to the solver, even
    # when each alias and the corresponding canonical name are parameters.
    source = "par k=0,meth=.4,method=.25,nout=.75,njmp=.125\n"
    line = source + "x'=k*x\ninit x=1\n@ dt=.125,total=1,njmp=2,method=euler\ndone\n"
    grid = run_grid(line, ("k", 1, 2, 2), ("X", 1, 2, 2), "X", measure="final",
                    max_trials=1, workdir=tmp_path).resume()
    path = run_sweep(line, "k", [1, 2], "X", max_trials=1, workdir=tmp_path).resume()
    # Eight Euler steps, with every other state stored.
    gain = (1 + np.array([1., 2.]) / 8)**8
    np.testing.assert_array_equal(grid.values, np.array([gain, 2*gain]).astype(np.float32))
    np.testing.assert_array_equal(path.values, gain.astype(np.float32))
    sink = source + "x'=-2*x\ny'=-2*y\n@ dt=.125,total=2,njmp=2,method=rk4\ndone\n"
    basin = run_basins(sink, **BASIN, max_stages=1, workdir=tmp_path).resume()
    np.testing.assert_array_equal(basin.labels, 1)
    for result, method in ((grid, "euler"), (path, "euler"), (basin, "rungekutta")):
        settings = result.record["settings"]
        assert settings["parameters"] == dict(k=0., meth=.4, method=.25, nout=.75, njmp=.125)
        assert settings["options"]["METH"] == method and settings["options"]["NOUT"] == 2
        assert result.compare(result.replay())["same_results"]


def test_grid_section_solver_settings_match_every_reported_crossing(tmp_path, monkeypatch):
    # Every line x = x0 + k*t crosses the plane once in the positive direction.
    source = ("par k=0,poimap=.125,poivar=.25,poipln=.5,poisgn=.25\nx'=k\n"
              "@ dt=.03125,total=1,poivar=x,poimap=section,poipln=.375,poisgn=1\ndone\n")
    partial = run_grid(source, ("k", 1, 2, 2), ("X", 0, .125, 2), "X", measure="final",
                       max_trials=1, workdir=tmp_path)
    result = partial.resume()
    np.testing.assert_array_equal(result.values, .375)
    assert result.compare(result.replay())["same_results"]
    monkeypatch.setattr(xs.Model, "_from_source_bytes", lambda *a, **k: pytest.fail("reader ran model"))
    for name, value in (("poincare_variable", 0), ("poincare_sign", -1), ("poincare_plane", .5)):
        edited = deepcopy(partial.record)
        edited["diagnostics"][0][name] = value
        _save_grid(tmp_path / "edited.json", edited)
        with pytest.raises(ValueError, match="trial diagnostics"):
            read_grid(tmp_path / "edited.json")


@pytest.mark.parametrize("old", [0, 1])
def test_sweep_checks_reported_cvode_settings_and_tolerance_routing(tmp_path, old):
    source = ("par k=0,tol=.5,atol=.25,dtmin=.125,dtmax=3,trans=.25,cvodeold=.75\nx'=k\n"
              f"@ meth=cvode,dt=.125,total=1,tol=.0002,atol=1e-10,cvodeold={old}\ndone\n")
    study = run_sweep(source, "k", [1, 2], "X", workdir=tmp_path)
    np.testing.assert_array_equal(study.values, [1., 2.])
    assert study.compare(study.replay())["same_results"]
    diagnostics = study.record["trials"][0]["diagnostics"]
    assert diagnostics["effective_rtol"] == (1e-10 if old else .0002)
    assert diagnostics["effective_atol"] == (.0002 if old else 1e-10)
    for name in ("toler", "atoler", "dtmin", "dtmax", "trans",
                 "cvode_tolerance_mode", "effective_rtol", "effective_atol"):
        edited = deepcopy(study.record)
        mode = "corrected" if old else "historical"
        edited["trials"][0]["diagnostics"][name] = mode if name == "cvode_tolerance_mode" else .25
        _save_grid(tmp_path / "edited.json", edited)
        with pytest.raises(ValueError, match="trial diagnostics"):
            read_sweep(tmp_path / "edited.json")


def test_rk4_only_studies_choose_the_method_before_assigning_the_step(tmp_path):
    pytest.importorskip("scipy")
    src = tmp_path / "default-map.ode"
    src.write_text("par k=1\nx'=k\ny'=-y\n@ meth=discrete,total=1\ndone\n")
    options = dict(dt=.125, meth="rk4")
    fit = run_calibration(src, [Observation([.5, 1.], {"X": [.75, 1.5]})],
                          bounds={"k": (0., 4.)}, starts=[{"k": 1.5}], settings=options, workdir=tmp_path)
    assert fit.record["settings"]["options"]["DT"] == .125
    assert fit.estimate.parameters == {"k": 1.5}
    edited = deepcopy(fit.record)
    edited["recipe"]["settings"]["meth"] = "euler"
    edited["settings"]["overrides"]["meth"] = "euler"
    _save_grid(tmp_path / "edited.json", edited)
    with pytest.raises(ValueError, match="solver option"):
        read_calibration(tmp_path / "edited.json")
    src.write_text(DECAY.replace("@ dt=", "@ meth=discrete,dt="))
    basin = equilibrium_basins(src, **BASIN, options=options)
    assert basin.options["dt"] == .125 and basin.options["meth"] == "rungekutta"
    assert basin.parameters["dt"] == 2 and basin.parameters["meth"] == .4


def test_flat_shared_name_never_silently_changes_a_model(tmp_path, monkeypatch):
    monkeypatch.setattr(xs.Model, "run", lambda *a, **k: pytest.fail("ambiguous request ran"))
    values = {"dT": .0625}
    with pytest.raises(ToolError, match="(?i)ambiguous"):
        run_grid(SOURCE, ("meth", 1, 2, 2), ("X", 0, 1, 2), "X", values=values, workdir=tmp_path)
    with pytest.raises(ToolError, match="(?i)ambiguous"):
        run_sweep(SOURCE, "meth", [1, 2], "X", values=values, workdir=tmp_path)
    src = tmp_path / "sink.ode"
    src.write_text(DECAY)
    with pytest.raises(ValueError, match="Ambiguous"):
        equilibrium_basins(src, **BASIN, settings=values)
    with pytest.raises(ValueError, match="Ambiguous"):
        run_basins(src, **BASIN, values=values, workdir=tmp_path)
    assert not list(tmp_path.glob("*.json"))


@pytest.mark.parametrize("kind", ["grid", "path"])
def test_prior_flat_override_is_restored_only_with_matching_effective_values(tmp_path, kind):
    if kind == "grid":
        partial = run_grid(SOURCE, ("dt", 1, 2, 2), ("X", 0, 1, 2), "X",
                           measure="final", max_trials=1, workdir=tmp_path)
        reader = read_grid
    else:
        partial = run_sweep(SOURCE, "dt", [1, 2], "X", max_trials=1, workdir=tmp_path)
        reader = read_sweep
    # Before the ambiguity guard, a flat override changed the parameter
    # before the axis set it again at each visit. Both inputs were recorded.
    record = deepcopy(partial.record)
    settings = record["settings"]
    settings["overrides"] = {"dt": .0625}
    settings["parameters"]["dt"] = .0625
    parent = tmp_path / "prior.json"
    _save_grid(parent, record)
    completed = reader(parent).resume()
    assert completed.record["settings"]["options"]["DT"] == .125
    assert completed.compare(completed.replay())["same_results"]
    settings["parameters"]["dt"] = 2.
    _save_grid(parent, record)
    with pytest.raises(ValueError, match="differ"):
        reader(parent).resume()


def test_basin_step_refines_the_discretization_and_preserves_the_decay_rate(tmp_path):
    src = tmp_path / "sink.ode"
    src.write_text(DECAY)
    direct = equilibrium_basins(src, **BASIN, with_diagnostics=True)
    refined = equilibrium_basins(src, **BASIN, with_diagnostics=True,
                                 options=dict(dt=.0625, nout=4, meth="rk4", maxstor=64, newt_tol=1e-10))
    for study, h, stride in [(direct, .125, 2), (refined, .0625, 4)]:
        assert study.parameters == dict(dt=2., nout=.125, meth=.4, maxstor=.1, newt_tol=.75)
        control, run = study.options, study.diagnostics[0, 1]
        assert control["dt"] == h == run["dt"] and control["nout"] == stride == run["nout"]
        assert control["meth"] == run["method"] == "rungekutta"
        z = -2 * h
        gain = 1 + z + z**2 / 2 + z**3 / 6 + z**4 / 24
        assert study.final_state[0, 1, 0] == np.float32(gain**round(2 / h))
        np.testing.assert_array_equal(study.labels, 1)
    assert refined.options["newt_tol"] == 1e-10 and refined.options["maxstor"] == 64
    exact = np.exp(-4)
    assert abs(refined.final_state[0, 1, 0] - exact) < abs(direct.final_state[0, 1, 0] - exact) / 12


def test_state_named_dt_and_section_controls_through_all_basin_stages(tmp_path, capsys):
    # In polar coordinates r'=r*(r²-1/4)*(1-r²), theta'=1. The inner
    # initial states approach the origin. The others have period 2*pi.
    source = ("par nout=.125,meth=.4,newt_tol=.75,poimap=.125,poipln=.5,total=.25\n"
              "r2=dt*dt+y*y\ng=(r2-.25)*(1-r2)\ndt'=g*dt-y\ny'=g*y+dt\n"
              "init dt=.1,y=0\n@ total=64,dt=.03125,nout=2,maxstor=64\ndone\n")
    partial = run_basins(source, {"dt": [0., 1.], "y": [0., .125]}, radii=[.005, .005],
                         dwell=1., guesses=[dict(dt=0., y=0.)], workdir=tmp_path, max_stages=1)
    basin = recover_study(partial, read_basins, capsys)
    assert basin.status.tolist() == [["consistent", "unresolved"]] * 2
    assert basin.record["settings"]["initial_conditions"]["DT"] == .1
    assert basin.record["settings"]["parameters"]["newt_tol"] == .75
    edited = deepcopy(basin.record)
    edited["settings"]["overrides"]["dt"] = 1.
    _save_grid(tmp_path / "edited.json", edited)
    with pytest.raises(ValueError, match="solver option"):
        read_basins(tmp_path / "edited.json")
    for stage, h, stride, total in zip(basin.record["stages"], [1/32, 1/64, 1/64], [2, 4, 4], [64, 64, 128]):
        o = stage["options"]
        assert (o["dt"], o["nout"], o["total"], o["newt_tol"]) == (h, stride, total, 1e-10)
    returns = run_returns(basin, "y", min_speed=.2, min_excursion=.1,
                          state_tolerance={"dt": .001, "y": .001}, time_tolerance=.001,
                          workdir=tmp_path, max_cells=1)
    checked = recover_study(returns, read_returns, capsys)
    assert checked.counts["repeatable"] == checked.counts["excluded"] == 2
    for cell in checked.record["cells"]:
        assert abs(cell["summary"]["mean_return_time"] - 2*np.pi) < 1e-5
        for stage in cell["stages"]:
            assert stage["ordinary"]["poincare_mode"] == 0
            assert stage["section"]["poincare_mode"] == 1
            assert stage["section"]["poincare_plane"] == 0


def test_fitted_dt_and_solver_dt_are_independent_including_held_out_predictions(tmp_path, capsys):
    pytest.importorskip("scipy")
    training = Observation([0., .5, 1.], {"X": [0., .75, 1.5]}, sigma={"X": .125})
    held = Observation([.25, .75], {"X": [2.375, 4.]}, initial={"X": 2.})
    partial = run_calibration(SOURCE, [training], held_out=[held], known_noise=True,
                              bounds={"dt": (0., 4.)}, starts=[{"dt": 1.5}, {"dt": .25}],
                              settings=dict(DT=.0625, nout=1, maxstor=64, method="rk4"),
                              max_starts=1, workdir=tmp_path)
    fit = recover_study(partial, read_calibration, capsys)
    settings = fit.record["settings"]
    assert settings["parameters"] == PARAMETERS
    assert [settings["options"][k] for k in ("DT", "NOUT", "MAXSTOR")] == [.0625, 1, 64]
    assert fit.estimate.parameters == {"dt": 1.5}
    np.testing.assert_array_equal(fit.estimate.weighted_jacobian, [[0.], [4.], [8.]])
    np.testing.assert_array_equal(fit.estimate.held_out[0]["X"], [2.375, 3.125])
    edited = deepcopy(fit.record)
    edited["settings"]["options"]["DT"] = 1.5
    _save_grid(tmp_path / "edited.json", edited)
    with pytest.raises(ValueError, match="solver option"):
        read_calibration(tmp_path / "edited.json")
