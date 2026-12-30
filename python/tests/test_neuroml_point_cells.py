from xml.etree import ElementTree as ET

import numpy as np
import pytest

from xpplab import Model, import_model
from xpplab.sbml import main
from xpplab._neuroml import iaf_ode, point_cell_ode


REF = dict(leakReversal="-65mV", thresh="-50mV", reset="-68mV", C="200pF",
           leakConductance="10nS", refract="0.005s")
RS = dict(v0="-60mV", C="100pF", k="0.7nS_per_mV", vr="-60mV", vt="-40mV",
          vpeak="35mV", a="0.03per_ms", b="-2nS", c="-50mV", d="100pA")
IB = dict(v0="-75mV", C="150pF", k="1.2nS_per_mV", vr="-75mV", vt="-45mV",
          vpeak="50mV", a="0.01per_ms", b="5nS", c="-56mV", d="130pA")


def document(path, kind, attributes):
    root = ET.Element("neuroml", xmlns="http://www.neuroml.org/schema/neuroml2", id="doc")
    ET.SubElement(root, kind, id="cell", **attributes)
    ET.ElementTree(root).write(path, encoding="utf-8")
    return path


def test_refractory_equilibrium_rise_hold_and_resume(tmp_path):
    path = document(tmp_path / "refractory.nml", "iafRefCell", REF)
    source = point_cell_ode(path, current_pa=250)
    assert iaf_ode(path, current_pa=250) == source
    with Model.from_text(source) as model:
        run = model.run()
        t = run["T"]
        spikes = t[1:][np.diff(run["SPIKES"]) > 0]
        first = 20 * np.log(25 / 10)
        cycle = 5 + 20 * np.log(28 / 10)
        expected = first + cycle * np.arange(4)
        np.testing.assert_allclose(spikes, expected, rtol=0, atol=0.011)
        assert run["V"][0] == -65 and run["HOLD"][0] == 0
        for event in expected:
            held = (t > event + 0.02) & (t < event + 5 - 0.02)
            assert np.count_nonzero(held) > 400
            np.testing.assert_array_equal(run["HOLD"][held], 1)
            np.testing.assert_array_equal(run["V"][held], -68)
            np.testing.assert_array_equal(run["IMEMB"][held], 280)
            resumed = (t > event + 5 + 0.02) & (t < event + 6)
            if np.any(resumed):
                np.testing.assert_array_equal(run["HOLD"][resumed], 0)
                np.testing.assert_allclose(run["V"][resumed], -40 - 28 * np.exp(
                    -(t[resumed] - event - 5) / 20), rtol=0, atol=0.002)


def test_iz2007rs_physical_units_recovery_and_resets(tmp_path):
    path = tmp_path / "cell.nml"
    point = dict(RS, v0="-55mV")
    equivalent = dict(point, C="0.1nF", k="7e-7S_per_V", a="30per_s", d="0.1nA")
    # Equivalent SI inputs can print differently at the last binary digit.
    for attrs in [point, equivalent]:
        source = point_cell_ode(document(path, "izhikevich2007Cell", attrs), current_pa=200)
        with Model.from_text(source) as model:
            run = model.run()
            t = run["T"]
            hits = np.where(np.diff(run["SPIKES"]) > 0)[0] + 1
            # DOP853 with directional threshold events, rtol 1e-10, atol 1e-12.
            expected = [18.132060659, 38.806024549, 65.453250779, 93.804108522]
            np.testing.assert_allclose(t[hits], expected, rtol=0, atol=0.011)
            assert (run["V"][0], run["U"][0], run["SPIKES"][0]) == (-55, 0, 0)
            np.testing.assert_allclose(run["U"][hits] - run["U"][hits - 1], 100, rtol=0, atol=0.1)
            np.testing.assert_allclose(run["V"][hits], -50, rtol=0, atol=0.1)

    with Model.from_text(point_cell_ode(document(path, "izhikevich2007Cell", RS))) as model:
        run = model.run()
        np.testing.assert_array_equal(run["V"], -60)
        np.testing.assert_array_equal(run["U"], 0)
        np.testing.assert_array_equal(run["SPIKES"], 0)


@pytest.mark.parametrize(("kind", "attributes", "current", "error"), [
    ("iafRefCell", {k: v for k, v in REF.items() if k != "refract"}, 0, "refract needs"),
    ("iafRefCell", dict(REF, refract="0ms"), 0, "must be positive"),
    ("iafRefCell", dict(REF, refract="0.00001ms"), 0, "integration steps"),
    ("iafRefCell", dict(REF, refract="1mV"), 0, "refract needs"),
    ("iafRefCell", dict(REF, unhandled="1"), 0, "required electrical attributes"),
    ("iafTauRefCell", REF, 0, "expected one"),
    ("izhikevichCell", RS, 0, "expected one"),
    ("izhikevich2007Cell", dict(RS, a="0.03ms"), 0, "a needs"),
    ("izhikevich2007Cell", dict(RS, k="1nS"), 0, "k needs"),
    ("izhikevich2007Cell", dict(RS, k="0.6nS_per_mV"), 0, "qualified iz2007RS"),
    ("izhikevich2007Cell", dict(RS, v0="-66mV"), 0, "requires v0"),
    ("izhikevich2007Cell", RS, 251, "current from"),
    ("izhikevich2007Cell", dict(IB, v0="-70mV"), 0, "requires v0"),
    ("izhikevich2007Cell", IB, 551, "current from"),
    ("izhikevich2007Cell", dict(IB, d="100pA"), 0, "qualified iz2007RS and IB"),
    ("izhikevich2007Cell", RS, float("nan"), "finite range"),
])
def test_unqualified_point_cells_are_diagnosed(tmp_path, kind, attributes, current, error):
    path = document(tmp_path / "cell.nml", kind, attributes)
    with pytest.raises(ValueError, match=error):
        point_cell_ode(path, current_pa=current)


def test_iz2007_bursting_spikes_recovery_and_equivalent_units(tmp_path):
    attributes = dict(IB, v0="-0.075V", C="0.15nF", k="1.2e-6S_per_V", a="10Hz", d="0.13nA")
    cell = document(tmp_path / "burst.nml", "izhikevich2007Cell", attributes)
    with Model.from_text(point_cell_ode(cell, current_pa=550)) as model:
        run = model.run()
    t = run.t
    hits = np.where(np.diff(run["SPIKES"]) > 0)[0] + 1
    # Independent DOP853 estimate with directional terminal events,
    # rtol=1e-11 and atol=1e-13, restarting at (-56 mV, u + 130 pA).
    np.testing.assert_allclose(t[hits], [18.249077371, 31.632556188, 59.025800433], rtol=0, atol=.011)
    np.testing.assert_allclose(run["U"][hits], np.array([22.877657, 156.982405, 254.300751]) + 130,
                               rtol=0, atol=.03)
    np.testing.assert_allclose(run["V"][hits], -56, rtol=0, atol=.1)
    assert (run["V"][0], run["U"][0], run["SPIKES"][0]) == (-75, 0, 0)


def test_public_point_cell_import_and_cli_share_source_and_spike_times(tmp_path):
    cell = document(tmp_path / "source.nml", "izhikevich2007Cell", dict(RS, v0="-55mV"))
    original = cell.read_bytes()
    target = tmp_path / "from-cli.ode"
    with import_model(cell, format="neuroml-point-cell", current_pa=250) as model:
        run = model.run()
        observed = run.t[1:][np.diff(run["SPIKES"]) > 0]
        # Independent event-localized DOP853 integration in mV, ms and pA.
        expected = [14.83580716, 30.64339607, 50.19729174, 71.85409041, 94.09966852]
        np.testing.assert_allclose(observed, expected, rtol=0, atol=.011)
        source = model.path.read_bytes()
    assert main([str(cell), "--format", "neuroml-point-cell", "--current-pa", "250",
                 "--out", str(target)]) == 0
    assert target.read_bytes() == source and cell.read_bytes() == original
    with pytest.raises(FileExistsError):
        import_model(cell, format="neuroml-point-cell", out=target)
    assert target.read_bytes() == source
    with pytest.raises(ValueError, match="only for NeuroML"):
        import_model(cell, current_pa=2)


@pytest.mark.parametrize(("field", "value", "diagnostic"), [
    ("leakReversal", "-65000uV", "leakReversal needs a value in V / mV"),
    ("C", "2e-7mF", "C needs a value in F / uF / nF / pF"),
    ("leakReversal", "-1e-500mV", "leakReversal.*underflows"),
    ("leakConductance", "1e-322pS", "leakConductance.*underflows"),
    ("reset", "-６５mV", "reset needs"),
])
def test_unrecognized_or_unrepresentable_quantities_leave_no_output(tmp_path, field, value, diagnostic):
    cell = document(tmp_path / "source.nml", "iafRefCell", {**REF, field: value})
    original = cell.read_bytes()
    with pytest.raises(ValueError, match=diagnostic):
        import_model(cell, format="neuroml-point-cell")
    assert cell.read_bytes() == original
    assert not cell.with_suffix(".ode").exists()


def test_cli_preserves_nonzero_current_literal_until_checked(tmp_path, capsys):
    cell = document(tmp_path / "source.nml", "iafRefCell", REF)
    with pytest.raises(SystemExit) as error:
        main([str(cell), "--format", "neuroml-point-cell", "--current-pa=1e-500"])
    assert error.value.code == 2
    assert "current is nonzero but underflows" in capsys.readouterr().err
    assert not cell.with_suffix(".ode").exists()
    assert main([str(cell), "--format", "neuroml-point-cell", "--current-pa=0.0e-500"]) == 0
    assert "stim=0" in cell.with_suffix(".ode").read_text()


def test_public_point_cell_refusal_keeps_existing_files(tmp_path):
    path = tmp_path / "invalid.nml"
    path.write_text("<neuroml>", encoding="utf-8")
    target = tmp_path / "new.ode"
    with pytest.raises(ValueError, match="invalid NeuroML XML"):
        import_model(path, format="neuroml-point-cell", out=target)
    assert not target.exists()
