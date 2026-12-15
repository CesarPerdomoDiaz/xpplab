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

SPECIES_FACTOR_MODEL = MODEL.replace(
    '<species id="SIN"', '<species id="SIN" conversionFactor="K"'
).replace(
    "<listOfParameters>",
    '<listOfParameters>\n      <parameter id="K" value=".25" constant="true"/>',
)
FACTORED_MODEL = SPECIES_FACTOR_MODEL.replace(
    '<model id="two_compartments">', '<model id="two_compartments" conversionFactor="k">'
)


@pytest.mark.parametrize(("xml", "reactant_factor", "product_factor"), [
    pytest.param(MODEL, 1, 1, id="implicit-unity"),
    pytest.param(SPECIES_FACTOR_MODEL, 1, .25, id="species-only"),
    pytest.param(FACTORED_MODEL, 17, .25, id="model-and-species"),
    pytest.param(FACTORED_MODEL.replace('id="K" value=".25"', 'id="K" value="0"'),
                 17, 0, id="zero-override"),
])
def test_case_sensitive_ids_and_analytic_amounts(tmp_path, xml, reactant_factor, product_factor):
    path = tmp_path / "original.xml"
    path.write_text(xml, encoding="utf-8")
    translated = _compile_sbml(path)
    with xs.import_model(path, out=tmp_path / "translated.ode") as model:
        assert model.path.read_bytes() == translated.source.encode()
        run = model.run(meth="cvode", dt=.05, total=2, tol=1e-10, atol=1e-12)
    time = run["T"]
    # The transfer rate uses local k=.5, while the model factor uses global k=17.
    # dA/dt = -f_A A and dB/dt = f_B (1.5 A + .2 t).
    a = 4 * np.exp(-reactant_factor * time)
    b = 1 + product_factor * (1.5 * (4 - a) / reactant_factor + .1 * time ** 2)
    np.testing.assert_allclose(run[translated.amounts["sin"]], a, atol=2e-7)
    np.testing.assert_allclose(run[translated.amounts["SIN"]], b, atol=2e-7)
    np.testing.assert_allclose(run[translated.concentrations["SIN"]], b / 5, atol=2e-7)
    np.testing.assert_allclose(run[translated.amounts["clock"]], 2)
    np.testing.assert_allclose(run[translated.concentrations["clock"]], 1)
    np.testing.assert_allclose(run[translated.values["k"]], 17)
    assert path.read_text(encoding="utf-8") == xml


@pytest.mark.parametrize(("original", "replacement", "diagnostic"), [
    ('species="sin" stoichiometry="2"', 'species="missing" stoichiometry="2"', "invalid SBML"),
    ('conversionFactor="k"', 'conversionFactor="missing"', "invalid SBML"),
    ('conversionFactor="k"', 'conversionFactor=""', "conversion factor|invalid SBML"),
    ('conversionFactor="K"', 'conversionFactor="SIN"', "invalid SBML"),
    ('id="K" value=".25" constant="true"', 'id="K" value=".25" constant="false"', "invalid SBML"),
    ('id="K" value=".25"', 'id="K"', "parameter K requires a finite literal"),
    ('<ci>sin</ci>', '<apply><tan/><ci>sin</ci></apply>', "operator tan"),
    ('<sbml xmlns=', '<!DOCTYPE sbml SYSTEM "forbidden.xml"><sbml xmlns=', "document type"),
])
def test_refusal_leaves_no_output(tmp_path, original, replacement, diagnostic):
    path = tmp_path / "original.xml"
    path.write_text(FACTORED_MODEL.replace(original, replacement), encoding="utf-8")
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
    path.write_text(FACTORED_MODEL, encoding="utf-8")
    cli_output = tmp_path / "converted.ode"
    assert main([str(path), "--out", str(cli_output)]) == 0
    assert str(cli_output) in capsys.readouterr().out
    with xs.load(cli_output) as model:
        # The generated header maps species factor K to sbp1 and model factor k to sbp2.
        run = model.run(sbp1=0, sbp2=2, dt=.01, total=1)
        np.testing.assert_allclose(run["SBA1"], 4 * np.exp(-2 * run["T"]), atol=2e-7)
        np.testing.assert_allclose(run["SBA2"], 1)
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


def initial_assignment(target, expression):
    return (f'<initialAssignment symbol="{target}"><math xmlns="http://www.w3.org/1998/Math/MathML">'
            f'{expression}</math></initialAssignment>')


def with_assignments(*assignments):
    group = "<listOfInitialAssignments>" + "".join(assignments) + "</listOfInitialAssignments>"
    return MODEL.replace("<listOfReactions>", group + "<listOfReactions>")


@pytest.mark.parametrize(("xml", "message"), [
    (MODEL.replace('size="5"', 'size="1e-150"').replace('initialConcentration=".2"', 'initialConcentration="1e-200"'),
     "initial amount of species SIN.*underflows"),
    (MODEL.replace('size="2"', 'size="1e300"').replace('initialAmount="4"', 'initialAmount="1e-100"'),
     "species sin.*unrepresentable initial concentration"),
    (MODEL.replace('size="2"', 'size="1e-100"').replace('initialAmount="4"', 'initialAmount="1e300"'),
     "species sin.*unrepresentable initial concentration"),
    (with_assignments(initial_assignment("k", "<apply><times/><ci>timeRate</ci><ci>timeRate</ci></apply>"))
     .replace('value=".2"', 'value="1e-200"'), "initial assignment product.*underflows"),
    (MODEL.replace("two_compartments", "m" * 1024), "line limit"),
])
def test_unrepresentable_translations_are_atomic(tmp_path, xml, message):
    path = tmp_path / "source.xml"
    path.write_text(xml, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        xs.import_model(path)
    assert not path.with_suffix(".ode").exists()
    assert path.read_text(encoding="utf-8") == xml


@pytest.mark.parametrize(("middle", "absolute", "diagnostic"), [
    ("0.5,nan", "0.001", "nonfinite reference trajectory"),
    ("0.5,inf", "0.001", "nonfinite reference trajectory"),
    ("0,4", "0.001", "reference times"),
    ("0.5,2", "nan", "invalid reference tolerances"),
    ("0.5,2", "-1", "invalid reference tolerances"),
])
def test_corrupt_reference_cannot_pass_comparison(tmp_path, monkeypatch, middle, absolute, diagnostic):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    from sbml_conformance import compare_case

    path = tmp_path / "source.xml"
    path.write_text(MODEL, encoding="utf-8")
    (tmp_path / "test-settings.txt").write_text(
        "start: 0\nduration: 1\nsteps: 2\nvariables: sin\namount: sin\nconcentration:\n"
        f"absolute: {absolute}\nrelative: 0.0001\n")
    (tmp_path / "test-results.csv").write_text(f"time,sin\n0,4\n{middle}\n1,1\n")
    with pytest.raises(ValueError, match=diagnostic):
        compare_case(tmp_path, "test", _compile_sbml(path),
                     simulate=lambda *_: pytest.fail("invalid references must be rejected before integration"))


def test_pinned_gate_detects_missing_cases_and_changed_hashes(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    from sbml_conformance import pinned_mismatches

    # These are deliberately corrupted control records, never comparison results.
    bad = {"00001": {"status": "passed", "source_sha256": "wrong", "ode_sha256": "wrong"}}
    errors = pinned_mismatches(bad)
    assert any("expected 292 passes" in error for error in errors)
    assert "00001: official model XML changed" in errors
    assert "00002: previously qualified model did not pass" in errors
    bad["00001"]["source_sha256"] = "afd102e64e68b7a71ebd8f6a3061a1bdec293ee2672260a589c533397a753d65"
    assert "00001: generated XPPAUT source changed" in pinned_mismatches(bad)


def test_archived_xml_hash_permits_only_git_checkout_endings(monkeypatch, tmp_path):
    import hashlib
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    from sbml_conformance import _matches_archived_xml

    xml = b"<model>\n  <parameter value='1'/>\n</model>\n"
    archived = xml.replace(b"\n", b"\r\n")
    path = tmp_path / "model.xml"

    def digest(data):
        return hashlib.sha256(data).hexdigest()

    for content in (xml, archived):
        path.write_bytes(content)
        assert _matches_archived_xml(path, digest(content), digest(archived))
        assert not _matches_archived_xml(path, "stale report", digest(archived))
    for content in (xml.rstrip(), xml.replace(b"1", b"2"),
                    xml.replace(b"\n", b"\r\n", 1), xml.replace(b"\n", b"\r"),
                    archived.replace(b"  ", b"\t")):
        path.write_bytes(content)
        assert not _matches_archived_xml(path, digest(content), digest(archived))
    assert not _matches_archived_xml(tmp_path / "missing", digest(archived), digest(archived))


def test_native_output_range_warning_preserves_small_initial_state(tmp_path):
    path = tmp_path / "small.xml"
    path.write_text(MODEL.replace('initialAmount="4"', 'initialAmount="1e-100"'), encoding="utf-8")
    with pytest.warns(RuntimeWarning, match=r"binary32 output table.*amount of sin = 1e-100.*Rescale"):
        model = xs.import_model(path)
    with model:
        # The solver state remains double precision even when the table rounds it to zero.
        assert model.get("sba1") == 1e-100
        assert model.run(total=.1)["SBA1"][0] == 0
        source = model.path.read_text()
        assert "init sba1=1e-100" in source
        assert "# Native binary32 output cannot represent" in source
        assert "#   amount of sin = 1e-100" in source


def test_zero_products_and_cancellation_remain_valid(tmp_path):
    path = tmp_path / "zero.xml"
    xml = with_assignments(
        initial_assignment("sin", "<apply><times/><ci>k</ci><cn>0</cn></apply>"),
        initial_assignment("SIN", "<apply><minus/><ci>k</ci><ci>k</ci></apply>"),
    )
    path.write_text(xml, encoding="utf-8")
    with xs.import_model(path) as model:
        assert model.get("sba1") == model.get("sba2") == 0


def test_species_initial_assignments_use_global_scope_and_species_units(tmp_path):
    # k=17 globally; the reaction's local k=.5 is out of scope here.
    xml = with_assignments(
        initial_assignment("sin", "<apply><minus/><ci>k</ci><cn>13</cn></apply>"),
        initial_assignment("SIN", "<apply><plus/><ci>timeRate</ci><cn>.2</cn></apply>"),
        initial_assignment("clock", "<cn>3</cn>"),
    ).replace('initialAmount="4"', '').replace('initialConcentration=".2"', 'initialAmount="99"')
    path = tmp_path / "initial.xml"
    path.write_text(xml, encoding="utf-8")
    translation = _compile_sbml(path)
    with xs.Model.from_text(translation.source) as m:
        run = m.run(dt=.005, total=1)
    t = run.t
    # The boundary concentration is 3. Clock's own compartment size is 2,
    # and SIN is initialized by concentration in its compartment of size 5.
    np.testing.assert_allclose(run[translation.amounts["clock"]], 6)
    np.testing.assert_allclose(run[translation.amounts["sin"]], 4*np.exp(-3*t), atol=3e-7)
    np.testing.assert_allclose(run[translation.amounts["SIN"]], 2+6*(1-np.exp(-3*t))+.1*t*t,
                               atol=5e-7)


@pytest.mark.parametrize(("target", "expression", "diagnostic"), [
    ("v", "<cn>1</cn>", "target must be a species or fixed global parameter"),
    ("k", "<ci>clock</ci>", "unsupported MathML identifier"),
    ("k", "<apply><times/><cn>1e308</cn><cn>1e308</cn></apply>", "finite"),
    ("SIN", "<ci>sin</ci>", "unsupported MathML identifier"),
    ("SIN", "<apply><divide/><cn>1</cn><cn>2</cn></apply>", "polynomial arithmetic"),
    ("SIN", "<cn>-1</cn>", "finite nonnegative"),
])
def test_unsupported_initial_assignment_preserves_input(tmp_path, target, expression, diagnostic):
    path = tmp_path / "initial.xml"
    original = with_assignments(initial_assignment(target, expression))
    path.write_text(original, encoding="utf-8")
    with pytest.raises(ValueError, match=diagnostic):
        xs.import_model(path)
    assert path.read_text(encoding="utf-8") == original
    assert not path.with_suffix(".ode").exists()


def test_forward_parameter_assignments_feed_amount_concentration_and_factor(tmp_path, monkeypatch):
    xml = with_assignments(
        initial_assignment("SIN", "<apply><plus/><ci>k</ci><ci>timeRate</ci></apply>"),
        initial_assignment("k", "<apply><times/><cn>2</cn><ci>base</ci></apply>"),
        initial_assignment("sin", "<ci>k</ci>"),
        initial_assignment("base", "<apply><minus/><ci>offset</ci></apply>"),
        initial_assignment("offset", "<cn>-1</cn>"),
    ).replace('<model id="two_compartments">', '<model id="two_compartments" conversionFactor="k">')
    xml = xml.replace("</listOfParameters>", '<parameter id="base" constant="true"/>'
                      '<parameter id="offset" value="99" constant="true"/></listOfParameters>')
    path = tmp_path / "chain.xml"
    path.write_text(xml, encoding="utf-8")
    # Translation must work before either numerical library is loaded.
    with monkeypatch.context() as patch:
        def engine_loaded(*args, **kwargs):
            pytest.fail("SBML polynomial initialization opened a numerical engine")
        patch.setattr(xs.Model, "from_text", engine_loaded)
        translated = _compile_sbml(path)
    with xs.Model.from_text(translated.source) as model:
        run = model.run(dt=.005, total=1)
    for key, value in (("offset", -1), ("base", 1), ("k", 2)):
        np.testing.assert_array_equal(run[translated.values[key]], value)
    # k=2 globally scales both extent rates. The reaction-local k remains .5.
    # sin starts at amount 2, SIN at concentration 2.2 in a volume of 5.
    t = run.t
    expected = 11 + 3 * (1 - np.exp(-2*t)) + .2*t*t
    np.testing.assert_allclose(run[translated.amounts["sin"]], 2*np.exp(-2*t), atol=3e-7)
    np.testing.assert_allclose(run[translated.amounts["SIN"]], expected, atol=1e-6)
    np.testing.assert_allclose(run[translated.concentrations["SIN"]], expected/5, atol=3e-7)


def test_circular_parameter_initial_assignments_preserve_source(tmp_path):
    path = tmp_path / "cycle.xml"
    xml = with_assignments(initial_assignment("k", "<ci>timeRate</ci>"),
                           initial_assignment("timeRate", "<ci>k</ci>"))
    path.write_text(xml, encoding="utf-8")
    with pytest.raises(ValueError, match="(?i)circular|cycle|loop"):
        xs.import_model(path)
    assert path.read_text(encoding="utf-8") == xml
    assert not path.with_suffix(".ode").exists()


def test_time_dependent_parameter_drives_compartment_reaction(tmp_path):
    time_symbol = '<csymbol encoding="text" definitionURL="http://www.sbml.org/sbml/symbols/time">t</csymbol>'
    xml = MODEL.replace('id="timeRate" value=".2" constant="true"',
                        'id="timeRate" value=".2" constant="false"')
    rules = (f'<listOfRules><rateRule variable="timeRate"><math xmlns="http://www.w3.org/1998/Math/MathML">'
             f'{time_symbol}</math></rateRule></listOfRules>')
    path = tmp_path / "changing-rate.xml"
    path.write_text(xml.replace("<listOfReactions>", rules + "<listOfReactions>"), encoding="utf-8")
    converted = _compile_sbml(path)
    with xs.import_model(path) as model:
        run = model.run(meth="cvode", dt=.05, total=2, tol=1e-10, atol=1e-12)
    t = run.t
    expected = 1 + 6 * (1 - np.exp(-t)) + .1*t**2 + t**4/8
    np.testing.assert_allclose(run[converted.amounts["SIN"]], expected, atol=4e-7)
    np.testing.assert_allclose(run[converted.concentrations["SIN"]], expected/5, atol=1e-7)
    np.testing.assert_allclose(run[converted.values["timeRate"]], .2 + t**2/2, atol=1e-7)


def test_coupled_parameter_rate_rules_without_reactions(tmp_path):
    header = '<sbml xmlns="http://www.sbml.org/sbml/level3/version2/core" level="3" version="2">'
    math = '<math xmlns="http://www.w3.org/1998/Math/MathML">'
    xml = (header + '<model id="oscillator"><listOfParameters>'
           '<parameter id="q" constant="false"/><parameter id="p" constant="false" value="0"/>'
           '<parameter id="a" constant="true" value="1"/></listOfParameters>'
           f'<listOfInitialAssignments><initialAssignment symbol="q">{math}<ci>a</ci></math>'
           '</initialAssignment></listOfInitialAssignments><listOfRules>'
           f'<rateRule variable="p">{math}<apply><minus/><ci>q</ci></apply></math></rateRule>'
           f'<rateRule variable="q">{math}<ci>p</ci></math></rateRule>'
           '</listOfRules></model></sbml>')
    path = tmp_path / "rates.xml"
    path.write_text(xml, encoding="utf-8")
    converted = _compile_sbml(path)
    with xs.import_model(path) as native:
        run = native.run(meth="rungekutta", dt=.01, total=6)
    np.testing.assert_allclose(run[converted.values["q"]], np.cos(run.t), atol=3e-7)
    np.testing.assert_allclose(run[converted.values["p"]], -np.sin(run.t), atol=3e-7)
    for symbol in ("assignmentRule", "algebraicRule"):
        path.write_text(xml.replace("rateRule", symbol), encoding="utf-8")
        with pytest.raises(ValueError, match="rules|invalid SBML"):
            _compile_sbml(path)
