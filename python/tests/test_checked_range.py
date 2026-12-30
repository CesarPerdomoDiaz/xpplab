"""Independent linear spectra and cross-client checked Range tests."""
import asyncio
import csv
import json
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs
from xpplab.mcp import Session, ToolError


ROOT = Path(__file__).resolve().parents[2]
ROTATION = (ROOT / "tests/models/rotating_equilibrium.ode").read_text(encoding="utf-8")
FAILURE = "par a=2\nx'=a*x-1\ninit x=.5\ndone\n"


def test_rotation_has_one_neutral_boundary_and_retains_reversals(tmp_path):
    # J has the eigenvalues a +/- i. Its root remains well conditioned at zero.
    grid = [-.1, 0., .1, .1, 0., -.2]
    with xs.Model.from_text(ROTATION) as m:
        original = m.get("a")
        legacy = m.equilibrium_sweep("a", grid)
        path = m.equilibrium_sweep("a", grid, checked=True)
        assert m.get("a") == original
        assert type(legacy) is xs.Table
        assert isinstance(path, xs.EquilibriumSweep)
        assert path.raw.to_numpy().tobytes() == legacy.to_numpy().tobytes()
        np.testing.assert_array_equal(path["a"], grid)
        assert path.status == ("stable", "unresolved", "unstable",
                               "unstable", "unresolved", "stable")
        assert path.issues == ((), ("near_neutral",), (), (), ("near_neutral",), ())
        assert all(path["eq_rcond"] > .5)
        np.testing.assert_allclose(path["eq_margin"], np.abs(grid), rtol=0., atol=2e-13)
        np.testing.assert_array_equal(path["eq_stable"], [2, np.nan, 0, 0, np.nan, 2])
        np.testing.assert_array_equal(path["eq_unstable"], [0, np.nan, 2, 2, np.nan, 0])
        assert path["unstable"][1] == path["stable"][1] == 0
        # Independently re-evaluate every coordinate at its own parameter value.
        for i, value in enumerate(grid):
            m.set(a=value)
            e = m.equilibrium().evidence
            assert e.flags == path["eq_flags"][i]
            assert e.issues == path.issues[i]
            assert tuple(path["checked_" + col][i] for col in m.variables) == e.point
            assert path["eq_drift"][i] == e.drift
    file = tmp_path / "rotation.csv"
    path.to_csv(file)
    restored = np.loadtxt(file, delimiter=",", skiprows=1)
    np.testing.assert_array_equal(restored, path.to_numpy())


def test_failed_newton_does_not_invent_coordinates_or_lose_the_next_row():
    with xs.Model.from_text(FAILURE) as m:
        grid = [1., 0., -1.]
        path = m.equilibrium_sweep("a", grid, checked=True)
        assert m.get("a") == 2.
        assert path.status == ("unstable", "failed", "stable")
        assert path.issues[1] == ("search_failed",)
        assert path["a"][1] == 0. and np.isnan(path.to_numpy()[1, 1:]).all()
        np.testing.assert_allclose(path["X"][[0, 2]], [1., -1.], rtol=0., atol=1e-8)
        np.testing.assert_array_equal(path.raw.to_numpy(), m.equilibrium_sweep("a", grid).to_numpy())
    plt = pytest.importorskip("matplotlib.pyplot")
    ax = path.plot("x")
    try:
        assert all(line.get_linestyle() == "None" for line in ax.lines)
        missing, = (line for line in ax.lines if "failed" in line.get_label())
        assert list(missing.get_xdata()) == [0.]
        assert missing.get_transform() == ax.get_xaxis_transform()
        with pytest.raises(ValueError, match="state"):
            path.plot("eq_margin", ax=ax)
    finally:
        plt.close(ax.figure)


@pytest.mark.parametrize(("source", "expected"), [
    ("par a=.5\nx(t+1)=a*x\n@ meth=discrete\ndone\n",
     ("unstable", "unresolved", "stable")),
    ("par a=.5\nx'=a*x+1e10*y\ny'=-y\ndone\n",
     ("unresolved", "unresolved", "unresolved")),
])
def test_map_moduli_and_ill_conditioned_coupling(source, expected):
    with xs.Model.from_text(source) as m:
        path = m.equilibrium_sweep("a", [-1.1, -1., -.9], checked=True)
        assert path.status == expected
        if len(path.variables) > 1:
            assert all("ill_conditioned" in issues for issues in path.issues)
            assert np.isnan(path["eq_unstable"]).all()
        else:
            assert "near_neutral" in path.issues[1]


def test_checked_sweep_preflight_keeps_the_last_solution():
    with xs.Model.from_text(ROTATION) as m:
        m.set(a=.4)
        solution = m.run(total=1.)
        with pytest.raises(TypeError, match="boolean"):
            m.equilibrium_sweep("a", [1], checked="False")
        for path in ([], [0., np.inf], [np.nan, 1.]):
            with pytest.raises(xs.EngineError):
                m.equilibrium_sweep("a", path, checked=True)
        api = m._engine.api_version
        try:
            m._engine.api_version = 33
            with pytest.raises(RuntimeError, match="API 34"):
                m.equilibrium_sweep("a", [0.], checked=True)
            assert len(m.equilibrium_sweep("a", [0.])) == 1
        finally:
            m._engine.api_version = api
        assert m.get("a") == .4
        np.testing.assert_array_equal(solution["X"], 0.)


def test_session_keeps_late_warnings_all_records_and_exact_python(tmp_path):
    s = Session(workdir=tmp_path)
    try:
        grid = [-.1] * 19 + [0., .1]
        r = s.equilibrium_sweep(ROTATION, "a", grid, values={"a": .2}, guess={"x": 0.})
        json.dumps(r, allow_nan=False)
        assert r["total"] == len(grid)
        assert r["counts"] == {"stable": 19, "unresolved": 1, "failed": 0, "unstable": 1}
        assert r["preview"][-2]["row"] == 20
        assert r["preview"][-2]["unstable_count"] is None
        assert r["preview"][-2]["issues"] == ["near_neutral"]
        with Path(r["csv"]).open() as stream:
            header, *rows = csv.reader(stream)
        assert header == r["columns"] and len(rows) == len(grid)
        namespace = {}
        exec(r["python"], namespace)
        try:
            assert namespace["m"].get("a") == .2
            replay = tmp_path / "replay.csv"
            namespace["path"].to_csv(replay)
            assert replay.read_bytes() == Path(r["csv"]).read_bytes()
        finally:
            namespace["m"].close()
        failure = s.equilibrium_sweep(FAILURE, "a", [1., 0., -1.])
        assert failure["counts"]["failed"] == 1
        assert failure["preview"][1]["residual"] is None
        json.dumps(failure, allow_nan=False)
        for bad in ([], [1., float("nan")], [[1.]], [1.] * 2001):
            with pytest.raises(ToolError, match="finite"):
                s.equilibrium_sweep(ROTATION, "a", bad)
        with pytest.raises(ToolError, match="single finite"):
            s.equilibrium_sweep(ROTATION, "a", [0.], guess={"x": 1., "X": 2.})
    finally:
        s.close()


def test_checked_range_on_mcp_sdk(tmp_path):
    pytest.importorskip("mcp")
    from xpplab.mcp.server import create_server
    s = Session(workdir=tmp_path)
    try:
        server = create_server(s)
        response = asyncio.run(server.call_tool(
            "equilibrium_sweep", {"model": ROTATION, "parameter": "a", "at": [-.1, 0., .1]}))
        content = response[0] if isinstance(response, tuple) else response
        blocks = content if isinstance(content, list) else content.content
        r = json.loads(blocks[0].text)
        assert [row["status"] for row in r["preview"]] == ["stable", "unresolved", "unstable"]
        assert Path(r["csv"]).is_file()
    finally:
        s.close()


@pytest.mark.parametrize("name", ["eq_flags", "eq_margin", "stable", "unstable", "EQ_BAND", "checked_x"])
def test_input_name_and_computed_column_never_alias(name, tmp_path):
    source = f"par {name}=.2\nx'=-x+{name}\ndone\n"
    grid = [.2, .3, .4]
    with xs.Model.from_text(source) as model:
        path = model.equilibrium_sweep(name, grid, checked=True)
        assert len(set(c.lower() for c in path.columns)) == len(path.columns) == 23
        np.testing.assert_array_equal(path[name], grid)
        np.testing.assert_allclose(path["X"], grid, rtol=0, atol=1e-8)
        np.testing.assert_array_equal(path.evidence["eq_flags"], 0.)
        np.testing.assert_allclose(path.evidence["eq_margin"], 1., atol=1.e-9)
        assert path.status == ("stable",) * 3
        assert ("xpplab_result_" + name.lower()) in path
        raw = model.equilibrium_sweep(name, grid)
        assert raw.columns == path.raw.columns
        np.testing.assert_array_equal(raw.to_numpy(), path.raw.to_numpy())
    session = Session(workdir=tmp_path)
    try:
        table = session.equilibrium_sweep(source, name, grid)
        assert [row["parameter"] for row in table["preview"]] == grid
        assert all(row["status"] == "stable" for row in table["preview"])
        with open(table["csv"]) as f:
            names, *rows = csv.reader(f)
        assert names == path.columns
        np.testing.assert_array_equal(np.array(rows, dtype=float), path.to_numpy())
    finally:
        session.close()


def test_parameter_locus_and_range_preserve_named_states(tmp_path):
    with xs.load(ROOT / "tests/models/column_names.ode") as m:
        path = m.equilibrium_sweep("eq_flags", [.2, .3, .4], checked=True)
        np.testing.assert_allclose(path["STABLE"], [.2, .3, .4], atol=1.e-8)
        np.testing.assert_array_equal(path["xpplab_result_stable"], 2)
        assert "xpplab_result_eq_flags" in path.columns
        assert path.status == ("stable",) * 3
        locus = m.root_locus("re1", (.5, .7), steps=3)
        np.testing.assert_allclose(locus.poles, -1., atol=1.e-7)
        np.testing.assert_allclose(locus.values, [.5, .6, .7])
        np.testing.assert_allclose(locus.x[:, 1], [.5, .6, .7])
        locus.to_csv(tmp_path / "locus.csv")
        with (tmp_path / "locus.csv").open() as f:
            header, *rows = csv.reader(f)
        assert header == ["re1", "STABLE", "IM1", "xpplab_result_re1",
                          "xpplab_result_im1", "re2", "im2"]
        np.testing.assert_array_equal(np.array(rows, dtype=float)[:, 0], locus.values)


def test_preview_keeps_an_isolated_late_cluster_even_when_all_signs_are_clear(tmp_path):
    session = Session(workdir=tmp_path)
    try:
        result = session.equilibrium_sweep(
            "par a=.5\nx'=-x\ny'=-a*y\ndone\n", "a", [.5] * 18 + [1., 1.5, 2.])
        assert result["counts"]["stable"] == 21
        assert result["issue_counts"] == {"clustered_spectrum": 1}
        assert result["preview"][-2]["row"] == 19
        assert result["preview"][-2]["issues"] == ["clustered_spectrum"]
    finally:
        session.close()


def test_harvest_candidates_above_fold_are_never_resolved_and_search_recovers():
    # The discriminant 1 - 4h is negative even at the first tiny overshoot,
    # where the default Newton stopping rule can still return a candidate.
    grid = [.20, .249, .25, .25000001, .251, .26, .27, .249, .2]
    with xs.Model.from_text("par h=0\nx'=x*(1-x)-h\ninit x=.9\ndone\n") as model:
        path = model.equilibrium_sweep("h", grid, checked=True)
        assert all(s in ("failed", "unresolved") for s in path.status[2:7])
        assert path.status[4:7] == ("failed",) * 3
        assert path.status[-2:] == ("stable", "stable")
        np.testing.assert_allclose(path.evidence["checked_X"][-2:],
                                   (1 + np.sqrt(1 - 4*np.array(grid[-2:]))) / 2,
                                   rtol=0., atol=1.e-7)
        assert model.get("h") == 0


@pytest.mark.parametrize("lo,hi,first,last", [
    (-.3, -.1, "stable", "unstable"),
    (0., .1, "unstable", "stable"),
])
def test_morris_lecar_trace_zeros_are_unresolved_in_both_directions(lo, hi, first, last):
    # Independent reduction for the hopf set. At equilibrium w = n_inf(v).
    # Insert it in the current balance and differentiate each original RHS
    # before substitution. No automatic differentiation or XPPAUT Jacobian.
    from math import cosh, tanh

    def trace_det_current_w(v):
        m, n = tanh((v + .01) / .15), tanh(v / .3)
        u, w, rate = (1 + m) / 2, (1 + n) / 2, .2 * cosh(v / .6)
        a = -.5 - 2*w - 1.1*(u + (v - 1)*(1 - m*m)/.3)
        b, c = 2*(-.7 - v), rate*(1 - n*n)/.6
        return a - rate, -rate*a - b*c, .5*(.5 + v) - b*w + 1.1*u*(v - 1), w

    left = trace_det_current_w(lo)[0]
    assert left * trace_det_current_w(hi)[0] < 0
    for _ in range(60):
        v = (lo + hi) / 2
        if left * trace_det_current_w(v)[0] < 0:
            hi = v
        else:
            lo = v
    tr, det, current, w = trace_det_current_w(v)
    assert abs(tr) < 1.e-14 and det > .1
    grid = [current + delta for delta in (-.02, 0, .02, 0, -.02)]
    with xs.load(xs.example("lecar.ode")) as model:
        model.apply_set("hopf")
        path = model.equilibrium_sweep("iapp", grid, checked=True)
        assert path.status == (first, "unresolved", last, "unresolved", first)
        for i in [1, 3]:
            assert "near_neutral" in path.issues[i]
            np.testing.assert_allclose([path.evidence["checked_V"][i], path.evidence["checked_W"][i]],
                                       [v, w], rtol=0, atol=5e-8)
        assert path.raw.to_numpy().tobytes() == model.equilibrium_sweep("iapp", grid).to_numpy().tobytes()
