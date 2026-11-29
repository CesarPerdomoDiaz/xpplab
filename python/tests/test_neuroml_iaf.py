import math
from xml.etree.ElementTree import ParseError

import numpy as np
import pytest

import xpplab
from xpplab._neuroml import iaf_ode


CELL = '''<neuroml xmlns="http://www.neuroml.org/schema/neuroml2" id="example">
  <iafCell id="iaf" leakReversal="-0.065V" thresh="-50mV" reset="-65mV"
      C="0.2nF" leakConductance="0.01uS" />
</neuroml>'''


def test_iaf_matches_subthreshold_solution_and_spike_intervals(tmp_path):
    path = tmp_path / "cell.nml"
    path.write_text(CELL, encoding="utf-8")
    with xpplab.Model.from_text(iaf_ode(path, current_pa=80)) as model:
        run = model.run()
        reference = -57 - 8 * np.exp(-run["T"] / 20)
        np.testing.assert_allclose(run["V"], reference, rtol=0, atol=1e-5)
        assert run["SPIKES"][-1] == 0

    with xpplab.Model.from_text(iaf_ode(path, current_pa=250)) as model:
        run = model.run()
        spikes = run["T"][1:][np.diff(run["SPIKES"]) > 0]
        assert len(spikes) == 5
        expected = 20 * math.log(25 / 10) * np.arange(1, 6)
        np.testing.assert_allclose(spikes, expected, rtol=0, atol=0.012)
    assert path.read_text(encoding="utf-8") == CELL


@pytest.mark.parametrize(("text", "error", "message"), [
    ('<!DOCTYPE neuroml SYSTEM "outside.xml">' + CELL, ValueError, "document type"),
    (CELL.replace("</neuroml>", '<include href="https://invalid.local/outside.nml"/></neuroml>'),
     ValueError, "without networks, includes"),
    (CELL.replace('id="example"', 'id="iaf"'), ValueError, "IDs must differ"),
    (CELL.replace("<iafCell", "<iafRefCell"), ValueError, "expected one iafCell"),
    (CELL.replace("0.2nF", "90ms"), ValueError, "C needs a value"),
    (CELL.replace("-0.065V", "-50mV").replace('thresh="-50mV"', 'thresh="-55mV"'),
     ValueError, "must be below threshold"),
    (CELL[:-10], ParseError, "no element found"),
    (" " * 65537, ValueError, "64 KiB"),
], ids=["doctype", "include", "duplicate-id", "component", "units", "initial-threshold", "malformed", "size"])
def test_iaf_refusal(tmp_path, text, error, message):
    path = tmp_path / "invalid.nml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(error, match=message):
        iaf_ode(path)
