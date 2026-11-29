"""SBML translation checks independent of the upstream semantic suite."""

from pathlib import Path

import numpy as np
import pytest

import xpplab as xs
from xpplab.mcp import Session, ToolError
from xpplab.sbml import _compile_sbml, main

pytest.importorskip("libsbml")


MODEL = """<?xml version="1.0" encoding="UTF-8"?>
<sbml xmlns="http://www.sbml.org/sbml/level3/version2/core" level="3" version="2">
  <model id="two_compartments">
    <listOfCompartments>
      <compartment id="v" size="2" spatialDimensions="3" constant="true"/>
      <compartment id="V" size="5" spatialDimensions="3" constant="true"/>
    </listOfCompartments>
    <listOfSpecies>
      <species id="sin" compartment="v" initialAmount="4" hasOnlySubstanceUnits="true"
               boundaryCondition="false" constant="false"/>
      <species id="SIN" compartment="V" initialConcentration=".2" hasOnlySubstanceUnits="false"
               boundaryCondition="false" constant="false"/>
      <species id="clock" compartment="v" initialAmount="2" hasOnlySubstanceUnits="false"
               boundaryCondition="true" constant="true"/>
    </listOfSpecies>
    <listOfParameters>
      <parameter id="k" value="17" constant="true"/>
      <parameter id="timeRate" value=".2" constant="true"/>
    </listOfParameters>
    <listOfReactions>
      <reaction id="transfer" reversible="false">
        <listOfReactants><speciesReference species="sin" stoichiometry="2" constant="true"/></listOfReactants>
        <listOfProducts><speciesReference species="SIN" stoichiometry="3" constant="true"/></listOfProducts>
        <listOfModifiers><modifierSpeciesReference species="clock"/></listOfModifiers>
        <kineticLaw>
          <math xmlns="http://www.w3.org/1998/Math/MathML">
            <apply><times/><ci>k</ci><ci>sin</ci><ci>clock</ci></apply>
          </math>
          <listOfLocalParameters><localParameter id="k" value=".5"/></listOfLocalParameters>
        </kineticLaw>
      </reaction>
      <reaction id="source" reversible="false">
        <listOfProducts><speciesReference species="SIN" stoichiometry="1" constant="true"/></listOfProducts>
        <kineticLaw>
          <math xmlns="http://www.w3.org/1998/Math/MathML">
            <apply><times/><ci>timeRate</ci>
              <csymbol encoding="text" definitionURL="http://www.sbml.org/sbml/symbols/time">time</csymbol>
            </apply>
          </math>
        </kineticLaw>
      </reaction>
    </listOfReactions>
  </model>
</sbml>
"""


def test_case_sensitive_ids_and_analytic_amounts(tmp_path):
    path = tmp_path / "original.xml"
    path.write_text(MODEL, encoding="utf-8")
    translated = _compile_sbml(path)
    with xs.import_model(path, out=tmp_path / "translated.ode") as model:
        assert model.path.read_bytes() == translated.source.encode()
        run = model.run(meth="cvode", dt=.05, total=2, tol=1e-10, atol=1e-12)
    time = run["T"]
    a = 4 * np.exp(-time)
    b = 1 + 1.5 * (4 - a) + .1 * time ** 2
    np.testing.assert_allclose(run[translated.amounts["sin"]], a, atol=2e-7)
    np.testing.assert_allclose(run[translated.amounts["SIN"]], b, atol=2e-7)
    np.testing.assert_allclose(run[translated.concentrations["SIN"]], b / 5, atol=2e-7)
    np.testing.assert_allclose(run[translated.amounts["clock"]], 2)
    np.testing.assert_allclose(run[translated.concentrations["clock"]], 1)
    np.testing.assert_allclose(run[translated.values["k"]], 17)
    assert path.read_text(encoding="utf-8") == MODEL


@pytest.mark.parametrize(("original", "replacement", "diagnostic"), [
    ('species="sin" stoichiometry="2"', 'species="missing" stoichiometry="2"', "invalid SBML"),
    ('<model id="two_compartments">', '<model id="two_compartments" conversionFactor="k">',
     "model conversion factor"),
    ('<ci>sin</ci>', '<apply><tan/><ci>sin</ci></apply>', "operator tan"),
    ('<sbml xmlns=', '<!DOCTYPE sbml SYSTEM "forbidden.xml"><sbml xmlns=', "document type"),
])
def test_refusal_leaves_no_output(tmp_path, original, replacement, diagnostic):
    path = tmp_path / "original.xml"
    path.write_text(MODEL.replace(original, replacement), encoding="utf-8")
    with pytest.raises(ValueError, match=diagnostic):
        xs.import_model(path)
    assert not path.with_suffix(".ode").exists()


def test_original_output_is_never_overwritten(tmp_path):
    path = tmp_path / "original.xml"
    path.write_text(MODEL, encoding="utf-8")
    target = path.with_suffix(".ode")
    target.write_bytes(b"existing model")
    with pytest.raises(FileExistsError):
        xs.import_model(path)
    assert target.read_bytes() == b"existing model"


def test_command_and_mcp_use_the_same_translation(tmp_path, capsys):
    path = tmp_path / "original.xml"
    path.write_text(MODEL, encoding="utf-8")
    cli_output = tmp_path / "converted.ode"
    assert main([str(path), "--out", str(cli_output)]) == 0
    assert str(cli_output) in capsys.readouterr().out
    session = Session(cwd=tmp_path, workdir=tmp_path / "results")
    try:
        with pytest.raises(ToolError, match="missing.xml"):
            session.import_sbml("missing.xml")
        result = session.import_sbml("original.xml")
        assert "SBA1" in result["variables"]
        mcp_output = Path(result["path"])
        assert mcp_output.parent == session.workdir
        assert mcp_output.read_bytes() == cli_output.read_bytes()
    finally:
        session.close()
