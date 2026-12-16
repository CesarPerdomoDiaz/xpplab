"""Switch from a verified affine parent and replay both arms across transports."""
import copy
from itertools import repeat
import json
import math
import os

import pytest
import xpplab as xs


SOURCE = "par a=-.4,k=1\nx'=x*(a-k*x*x)\ninit x=.1\ndone"
ANCHOR = {"x": 0.}


@pytest.fixture(params=["native", "cli"])
def transport(request):
    variable = "XPPLAB_RUST_LIBRARY" if request.param == "native" else "XPPLAB_RUST_CLI"
    if not os.environ.get(variable):
        pytest.skip(f"requires {variable}")
    return request.param


def rust(source, transport, **kwargs):
    return xs.Model.from_text(source, backend="rust", transport=transport, **kwargs)


def test_daughters_replay_from_original_experiment(transport, tmp_path):
    path = tmp_path / "switch.json"
    with rust(SOURCE, transport) as m:
        original = m.get("x"), m.get("a")
        report = m.switch_equilibrium("a", .003, at=ANCHOR, points=4, parent_slope=iter([0]))
        assert (m.get("x"), m.get("a")) == original
        assert report["termination"] == "completed" and report["family"] == "pitchfork_like"
        assert abs(report["critical"]["point"]["parameter"]) < 1e-14
        assert len(report["probes"]) == 6
        path.write_text(json.dumps(report, allow_nan=False), encoding="utf-8")
        full = m.switch_equilibrium("a", .003, at=ANCHOR, points=12)
    with rust(SOURCE, transport) as m:
        saved = json.loads(path.read_text(encoding="utf-8"))
        replayed = m.extend_equilibrium_switch(saved, 8, at=ANCHOR)
        assert replayed == full and report == saved
        for arm, sign in zip(replayed["arms"], [-1, 1]):
            assert arm["sign"] == sign and arm["parameter_direction"] == 1
            assert arm["tangent_at_crossing"] == [sign, 0]
            for p in arm["points"]:
                x = p["state"][0]
                assert sign * x > 0 and abs(p["parameter"] - x*x) < 2e-9
        with pytest.raises(ValueError, match="reproduced|changed"):
            m.extend_equilibrium_switch(saved, 1)
        m.set(k=1.1)
        with pytest.raises(ValueError, match="changed|reproduced"):
            m.extend_equilibrium_switch(saved, 1, at=ANCHOR)
    with rust(SOURCE + "\n", transport) as changed:
        with pytest.raises(ValueError, match="source"):
            changed.extend_equilibrium_switch(report, 2, at=ANCHOR)
    with rust(SOURCE, transport, evaluator="register") as registers:
        with pytest.raises(ValueError, match="evaluator"):
            registers.extend_equilibrium_switch(report, 2, at=ANCHOR)
        reg = registers.switch_equilibrium("a", 0, points=2, at=ANCHOR)
        assert registers.extend_equilibrium_switch(reg, 1, at=ANCHOR)["points_per_arm"] == 3


def test_replay_does_not_trust_saved_numerical_evidence(transport):
    with rust(SOURCE, transport) as m:
        prefix = m.switch_equilibrium("a", 0, at=ANCHOR, points=4)
        for path, replacement in [
            (["work_units"], 0),
            (["parameter_values", 0], -1),
            (["initial", 0], .01),
            (["critical", "right_kernel", 0], -1),
            (["critical", "alpha"], True),
            (["coefficients", 0, "secant_cubic"], -2),
            (["probes", 5, "parameter"], 0),
            (["parent", "samples", 3, "residual"], 1e-8),
            (["arms", 0, "points", 1, "state", 0], -.3),
            (["arms", 1, "points", 3, "tangent", 0], 1),
            (["arms", 1, "parameter_direction"], -1),
            (["arms", 0, "points", 1, "eigenvalues", 0, 0], 0),
        ]:
            altered = copy.deepcopy(prefix)
            value = altered
            for key in path[:-1]:
                value = value[key]
            value[path[-1]] = replacement
            with pytest.raises(ValueError, match="changed"):
                m.extend_equilibrium_switch(altered, 1, at=ANCHOR)
        for invalid in [None, "path.json", {}, dict(prefix, termination="partial"),
                        dict(prefix, dependencies={"include": "changed"})]:
            with pytest.raises(ValueError, match="completed"):
                m.extend_equilibrium_switch(invalid, 1, at=ANCHOR)
        for count in (True, 0, -1, 2.5, 125):
            with pytest.raises(ValueError):
                m.extend_equilibrium_switch(prefix, count, at=ANCHOR)


def test_moving_parent_and_refused_inputs(transport):
    source = "par a=-.4\nx'=x*(a-x)\ninit x=-.4\ndone"
    with rust(source, transport) as m:
        refused = m.switch_equilibrium("a", 0)
        assert refused["stage"] == "parent" and refused["termination"] == "unresolved"
        assert refused["family"] is None and not refused["arms"]
        report = m.switch_equilibrium("a", 0, parent_slope=[1])
        assert report["family"] == "transcritical_like"
        for arm in report["arms"]:
            assert arm["parameter_direction"] == -arm["sign"]
            assert abs(arm["tangent_at_crossing"][0]) < 1e-12
            assert all(abs(p["state"][0]) < 1e-12 for p in arm["points"])
        for slope in ([], [1, 0], [10**400], [math.inf], [True], repeat(1), "1", {"x": 1}, {1}):
            with pytest.raises(ValueError):
                m.switch_equilibrium("a", 0, parent_slope=slope)
        for controls in (dict(ds=0), dict(ds=-.01), dict(tol=1e-20), dict(points=True),
                         dict(points=129), dict(radius=False), dict(amplitude=math.nan)):
            with pytest.raises(ValueError):
                m.switch_equilibrium("a", 0, **controls)
        with pytest.raises(ValueError):
            m.switch_equilibrium("bad", 0)
        with pytest.raises(ValueError):
            m.switch_equilibrium("a", math.inf)
        with pytest.raises(ValueError, match="range"):
            m.switch_equilibrium("a", 10**400)
    with rust("par a=0\n" + "".join(f"u{i}'=-u{i}\n" for i in range(9)) + "done", transport) as m:
        with pytest.raises(ValueError, match="one to eight"):
            m.switch_equilibrium("a", 0)


def test_suffix_can_stop_without_discarding_accepted_points(transport):
    source = "par a=-.4\nx'=x*(a-x*x)\ny'=(x-.125)*y\ndone"
    with rust(source, transport) as m:
        prefix = m.switch_equilibrium("a", 0, points=3)
        result = m.extend_equilibrium_switch(prefix, 29)
        assert result == m.switch_equilibrium("a", 0, points=32)
        assert result["termination"] == "partial"
        complete, stopped = result["arms"]
        assert complete["termination"] == "completed" and len(complete["points"]) == 32
        assert "unstable dimension" in stopped["message"]
        assert 3 < len(stopped["points"]) < 32
        assert all(p["state"][0] < .125 for p in stopped["points"])
        with pytest.raises(ValueError, match="completed"):
            m.extend_equilibrium_switch(result, 1)


def test_cross_transport_replay_and_resource_identity():
    if not all(os.environ.get(k) for k in ("XPPLAB_RUST_LIBRARY", "XPPLAB_RUST_CLI")):
        pytest.skip("requires native Rust and CLI")
    with rust(SOURCE, "native") as m:
        prefix = m.switch_equilibrium("a", 0, points=3, at=ANCHOR)
    with rust(SOURCE, "cli") as m:
        assert m.extend_equilibrium_switch(prefix, 1, at=ANCHOR) == m.switch_equilibrium(
            "a", 0, points=4, at=ANCHOR)
        short = m.switch_equilibrium("a", 0, points=3, at=ANCHOR)
    with rust(SOURCE, "native") as m:
        assert m.extend_equilibrium_switch(short, 1, at=ANCHOR) == m.switch_equilibrium(
            "a", 0, points=4, at=ANCHOR)
    include = "#include family.inc\nx'=x*(a-x*x)\ndone"
    with rust(include, "native", resources={"family.inc": "par a=-.4\n"}) as m:
        saved = m.switch_equilibrium("a", 0, points=3)
    with rust(include, "native", resources={"family.inc": "par a=-.40\n"}) as m:
        with pytest.raises(ValueError, match="resources"):
            m.extend_equilibrium_switch(saved, 1)
