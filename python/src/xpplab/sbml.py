"""Translate a fixed-compartment SBML reaction model into XPPAUT source."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from math import isfinite
from pathlib import Path
from typing import TYPE_CHECKING
import warnings
import xml.etree.ElementTree as ET

from ._engine import EngineError
from .model import Model, load

if TYPE_CHECKING:
    from .rust import RustModel


_CORE = "{http://www.sbml.org/sbml/level3/version2/core}"
_MATH = "{http://www.w3.org/1998/Math/MathML}"
_TRUE = {"true", "1"}
_TIME = "http://www.sbml.org/sbml/symbols/time"
_SKIP = {_CORE + n for n in ("notes", "annotation", "listOfUnitDefinitions")}
_OPERATORS = {
    "plus": (2, None, "+"), "times": (2, None, "*"), "minus": (1, 2, "-"),
    "divide": (2, 2, "/"), "power": (2, 2, "^"), "exp": (1, 1, "exp"),
    "ln": (1, 1, "ln"), "sin": (1, 1, "sin"), "cos": (1, 1, "cos"),
}
_UNSUPPORTED = {
    "listOfEvents": "events", "listOfConstraints": "constraints",
    "listOfFunctionDefinitions": "functions",
}


@dataclass(frozen=True)
class _ReactionModel:
    source: str
    amounts: dict[str, str]
    concentrations: dict[str, str]
    values: dict[str, str]
    table_warnings: tuple[str, ...]


def _children(node, group, item):
    return node.findall(f"{_CORE}{group}/{_CORE}{item}")


def _number(text, context):
    try:
        value = float(text)
    except (TypeError, ValueError):
        value = float("nan")
    if not isfinite(value):
        raise ValueError(f"{context} requires a finite literal")
    if value == 0 and any(c in "123456789" for c in text.lower().split("e", 1)[0]):
        raise ValueError(f"{context} is nonzero but underflows to zero")
    return value


def _product(left, right, context):
    result = left * right
    if not result and left and right:
        raise ValueError(f"{context} underflows to zero during conversion")
    return result


def _formula(node, symbols):
    tag = node.tag.removeprefix(_MATH)
    if tag == "ci" and not len(node):
        name = (node.text or "").strip()
        if name in symbols:
            return symbols[name]
        raise ValueError(f"unsupported MathML identifier {name!r}")
    if tag == "cn" and not len(node) and node.get("type", "real") in {"real", "integer"}:
        return f"({_number(node.text, 'MathML number'):.17g})"
    if tag == "csymbol" and not len(node) and node.get("definitionURL") == _TIME:
        return "t"
    if tag != "apply" or not len(node):
        raise ValueError(f"unsupported MathML element {tag}")
    operator = node[0].tag.removeprefix(_MATH)
    if operator not in _OPERATORS or len(node[0]):
        raise ValueError(f"unsupported MathML operator {operator}")
    minimum, maximum, op = _OPERATORS[operator]
    count = len(node) - 1
    if count < minimum or (maximum is not None and count > maximum):
        raise ValueError(f"unsupported MathML operand count for {operator}")
    args = [_formula(operand, symbols) for operand in list(node)[1:]]
    if op.isalpha():
        return f"{op}({args[0]})"
    if count == 1:
        return f"(-{args[0]})"
    return "(" + op.join(args) + ")"


def _reject_extensions(root):
    if not root.tag.startswith(_CORE) or any(key.startswith("{") for key in root.attrib):
        raise ValueError("unsupported SBML package or foreign extension")
    for child in root:
        if child.tag not in _SKIP and child.tag != _MATH + "math":
            _reject_extensions(child)


def _polynomial_value(node, values):
    """Evaluate validated initial-assignment MathML in binary64 operand order."""
    tag = node.tag.removeprefix(_MATH)
    if tag == "cn":
        return _number(node.text, "MathML number")
    if tag == "ci":
        return values[(node.text or "").strip()]
    op = node[0].tag.removeprefix(_MATH)
    operands = iter(_polynomial_value(arg, values) for arg in list(node)[1:])
    value = next(operands)
    if op == "minus":
        return -value if len(node) == 2 else value - next(operands)
    for operand in operands:
        value = _product(value, operand, "initial assignment product") if op == "times" else value + operand
    return value


def _initial_values(model, species_ids, parameters, rate_rules):
    """Resolve fixed global parameters before initializing species in SBML units."""
    assignments = {}
    polynomial = {"math", "apply", "cn", "ci", "plus", "times", "minus"}
    for assignment in _children(model, "listOfInitialAssignments", "initialAssignment"):
        target = assignment.attrib["symbol"]
        if target not in species_ids and target not in parameters:
            raise ValueError(f"unsupported initial assignment to {target}: target must be a species or fixed global parameter")
        math = assignment.find(_MATH + "math")
        if math is None or len(math) != 1 or any(n.tag.removeprefix(_MATH) not in polynomial
                                                  for n in math.iter()):
            raise ValueError(f"initial assignment of {target} requires polynomial arithmetic")
        if len(list(math.iter())) > 64 or len(assignments) >= 255:
            raise ValueError("initial assignments exceed the supported expression or output limit")
        if target in assignments:
            raise ValueError(f"duplicate initial assignment to {target}")
        assignments[target] = math[0]

    values = {}
    for ident, parameter in parameters.items():
        if parameter.get("constant") not in _TRUE and ident not in rate_rules:
            raise ValueError(f"parameter {ident} must be fixed")
        if ident not in assignments:
            values[ident] = _number(parameter.get("value"), f"parameter {ident}")
    if not assignments:
        return values, {}

    names = {target: f"sbi{i}" for i, target in enumerate(assignments, 1)}
    symbols = {ident: f"({value:.17g})" for ident, value in values.items()}
    symbols.update({ident: names[ident] for ident in parameters if ident in assignments})

    dependencies = {}
    for target, expression in assignments.items():
        formula = _formula(expression, symbols)
        line = f"{names[target]}={formula}"
        if len(line) >= 1016:
            raise ValueError(f"initial assignment of {target} exceeds XPPAUT's line limit")

        dependencies[target] = {(node.text or "").strip() for node in expression.iter(_MATH + "ci")} & assignments.keys()
    try:
        order = tuple(TopologicalSorter(dependencies).static_order())
    except CycleError as error:
        raise ValueError("circular initial assignments: " + " -> ".join(error.args[1])) from error
    initial = {}
    for target in order:
        value = _polynomial_value(assignments[target], values)
        if target in species_ids and (not isfinite(value) or value < 0):
            raise ValueError(f"initial assignment of {target} requires a finite nonnegative value")
        if not isfinite(value):
            raise ValueError(f"initial assignment of {target} requires a finite value")
        if target in parameters:
            values[target] = value
        initial[target] = value
    return values, initial


def _read_model(path):
    try:
        xml = path.read_text(encoding="utf-8-sig")
    except UnicodeError as error:
        raise ValueError("SBML import requires UTF-8 XML") from error
    if "<!DOCTYPE" in xml:
        raise ValueError("SBML import rejects XML document type declarations")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as error:
        raise ValueError(f"invalid SBML XML: {error}") from error
    if root.tag != _CORE + "sbml" or root.get("level") != "3" or root.get("version") != "2":
        raise ValueError("import requires SBML Level 3 Version 2 Core")
    _reject_extensions(root)
    try:
        import libsbml
    except ImportError as error:
        raise ImportError("install xpplab[sbml] to validate and import SBML") from error
    doc = libsbml.readSBMLFromString(xml)
    doc.setConsistencyChecks(libsbml.LIBSBML_CAT_UNITS_CONSISTENCY, False)
    doc.setConsistencyChecks(libsbml.LIBSBML_CAT_MODELING_PRACTICE, False)
    doc.checkConsistency()
    for i in range(doc.getNumErrors()):
        message = doc.getError(i)
        if message.getSeverity() >= libsbml.LIBSBML_SEV_ERROR:
            raise ValueError(f"invalid SBML at line {message.getLine()}: {message.getMessage().strip()}")
    model = root.find(_CORE + "model")
    if model is None:
        raise ValueError("missing SBML model")
    return model


def _compile_sbml(path: Path) -> _ReactionModel:
    model = _read_model(path)
    for tag, feature in _UNSUPPORTED.items():
        if model.find(_CORE + tag) is not None:
            raise ValueError(f"unsupported SBML {feature}")

    comments = [f"# SBML Level 3 Version 2 Core model {model.get('id', '(unnamed)')}",
                "# Source time and units are retained without rescaling."]
    for attribute in ("timeUnits", "substanceUnits", "volumeUnits", "areaUnits",
                      "lengthUnits", "extentUnits"):
        if attribute in model.attrib:
            comments.append(f"# {attribute} = {model.get(attribute)}")
    for definition in _children(model, "listOfUnitDefinitions", "unitDefinition"):
        for unit in _children(definition, "listOfUnits", "unit"):
            components = ", ".join(f"{key}={unit.get(key)}"
                                   for key in ("kind", "exponent", "scale", "multiplier"))
            comments.append(f"# unit {definition.attrib['id']}: {components}")
    lines = []
    symbols, values, volumes = {}, {}, {}
    amounts, concentrations, derivatives, reactions, observables = {}, {}, {}, [], []
    parameter_count = 0
    table_warnings = []

    def check_sample(label, value):
        # The C integrator keeps binary64 state, but exports binary32 samples.
        # At these round-to-nearest midpoints a finite, nonzero value becomes
        # zero or infinity. Keep the original value in the generated source.
        if value and (abs(value) <= 2.0**-150 or abs(value) >= float.fromhex("0x1.ffffffp127")):
            table_warnings.append(f"{label} = {value:.17g}")

    def parameter(name, value):
        nonlocal parameter_count
        parameter_count += 1
        lines.append(f"par {name}={value:.17g}")

    def remember(identifier, name, element, unit_attr):
        units = element.get(unit_attr)
        comments.append(f"# {name} = {identifier}" + (f" (units: {units})" if units else ""))

    for i, compartment in enumerate(_children(model, "listOfCompartments", "compartment"), 1):
        ident = compartment.attrib["id"]
        size = _number(compartment.get("size"), f"compartment {ident}")
        dimensions = _number(compartment.get("spatialDimensions"), f"dimensions of {ident}")
        if compartment.get("constant") not in _TRUE or size <= 0 or dimensions not in {1, 2, 3}:
            raise ValueError(f"compartment {ident} requires a fixed positive size and dimensions 1–3")
        name = f"sbv{i}"
        parameter(name, size)
        check_sample(f"compartment {ident}", size)
        remember(ident, name, compartment, "units")
        symbols[ident] = values[ident] = name
        volumes[ident] = (name, size)

    global_parameters = {}
    species_list = _children(model, "listOfSpecies", "species")
    parameters = {item.attrib["id"]: item for item in _children(model, "listOfParameters", "parameter")}
    rules = model.find(_CORE + "listOfRules")
    rate_rules = {}
    if rules is not None:
        for rule in rules:
            if rule.tag in _SKIP:
                continue
            target = rule.get("variable")
            if rule.tag != _CORE + "rateRule" or target not in parameters:
                raise ValueError("supported SBML rules are rate rules on global parameters")
            if parameters[target].get("constant") in _TRUE or target in rate_rules:
                raise ValueError(f"rate rule for {target} requires one nonconstant global parameter")
            math = rule.find(_MATH + "math")
            if math is None or len(math) != 1:
                raise ValueError(f"rate rule for {target} requires one expression")
            rate_rules[target] = math[0]
    parameter_values, assigned = _initial_values(model, {s.attrib["id"] for s in species_list},
                                                parameters, rate_rules)
    for i, (ident, item) in enumerate(parameters.items(), 1):
        name = f"sbp{i}"
        check_sample(f"parameter {ident}", parameter_values[ident])
        if ident in rate_rules:
            lines.append(f"init {name}={parameter_values[ident]:.17g}")
        else:
            parameter(name, parameter_values[ident])
        remember(ident, name, item, "units")
        global_parameters[ident] = name
    symbols.update(global_parameters)
    values.update(global_parameters)

    def conversion_factor(element, default=None):
        ref = element.get("conversionFactor")
        if ref is None:
            return default
        if ref not in global_parameters or ref in rate_rules:
            raise ValueError(f"conversion factor {ref!r} must reference a fixed global parameter")
        return global_parameters[ref]

    model_factor = conversion_factor(model)
    factors = {}
    for target, value in assigned.items():
        comments.append(f"# Initial assignment for {target} evaluated at import: {value:.17g}")
    for i, species in enumerate(species_list, 1):
        ident = species.attrib["id"]
        factor = conversion_factor(species, model_factor)
        volume, size = volumes[species.attrib["compartment"]]
        initial = [kind for kind in ("initialAmount", "initialConcentration") if kind in species.attrib]
        if ident in assigned:
            amount = assigned[ident]
            concentration_initial = species.get("hasOnlySubstanceUnits") not in _TRUE
        else:
            if len(initial) != 1:
                raise ValueError(f"species {ident} requires one literal initial amount or concentration")
            amount = _number(species.get(initial[0]), f"species {ident}")
            concentration_initial = initial[0] == "initialConcentration"
        if concentration_initial:
            amount = _product(amount, size, f"initial amount of species {ident}")
        if not isfinite(amount) or amount < 0:
            raise ValueError(f"species {ident} gives an invalid initial amount")
        initial_concentration = amount / size
        if not isfinite(initial_concentration) or (amount and not initial_concentration):
            raise ValueError(f"species {ident} gives an unrepresentable initial concentration")
        check_sample(f"amount of {ident}", amount)
        check_sample(f"concentration of {ident}", initial_concentration)
        name, conc = f"sba{i}", f"sbc{i}"
        remember(ident, name, species, "substanceUnits")
        comments.append(f"# {conc} = concentration of {ident}")
        if species.get("constant") in _TRUE or species.get("boundaryCondition") in _TRUE:
            parameter(name, amount)
            amounts[ident] = f"sbo{i}"
            observables.append(f"aux {amounts[ident]}={name}")
        else:
            derivatives[ident] = []
            if factor is not None:
                factors[ident] = factor
            amounts[ident] = name
            lines.append(f"init {name}={amount:.17g}")
        concentrations[ident] = conc
        concentration = f"({name}/{volume})"
        symbols[ident] = name if species.get("hasOnlySubstanceUnits") in _TRUE else concentration
        observables.append(f"aux {conc}={concentration}")

    for i, reaction in enumerate(_children(model, "listOfReactions", "reaction"), 1):
        ident = reaction.attrib["id"]
        if reaction.get("fast") in _TRUE:
            raise ValueError(f"unsupported fast reaction {ident}")
        law = reaction.find(_CORE + "kineticLaw")
        formula = law.find(_MATH + "math") if law is not None else None
        if formula is None or len(formula) != 1:
            raise ValueError(f"reaction {ident} requires one kinetic law expression")
        local = {}
        for item in _children(law, "listOfLocalParameters", "localParameter"):
            key = item.attrib["id"]
            local[key] = f"({_number(item.get('value'), f'local parameter {key} of {ident}'):.17g})"
        rate = f"sbr{i}"
        try:
            reactions.append(f"{rate}={_formula(formula[0], symbols | local)}")
        except (ValueError, RecursionError) as error:
            raise ValueError(f"kinetic law of reaction {ident}: {error}") from error
        comments.append(f"# {rate} = rate of reaction {ident}")
        for sign, group in ((-1, "listOfReactants"), (1, "listOfProducts")):
            for ref in _children(reaction, group, "speciesReference"):
                species = ref.attrib["species"]
                coefficient = _number(ref.get("stoichiometry"), f"stoichiometry of {species} in {ident}")
                if ref.get("constant") not in _TRUE or coefficient < 0:
                    raise ValueError(f"reaction {ident} requires constant stoichiometry for species {species}")
                if species in derivatives and coefficient:
                    derivatives[species].append(f"({sign * coefficient:.17g})*{rate}")

    rate_equations = []
    for ident, expression in rate_rules.items():
        try:
            derivative = _formula(expression, symbols)
        except (ValueError, RecursionError) as error:
            raise ValueError(f"rate rule for {ident}: {error}") from error
        rate_equations.append(f"{global_parameters[ident]}'={derivative}")
    if not reactions and not rate_equations:
        raise ValueError("SBML model requires at least one reaction or global parameter rate rule")
    equation_count = max(1, len(derivatives) + len(rate_equations)) + len(reactions) + len(observables) + len(values)
    if parameter_count >= 400 or equation_count >= 5000:
        raise ValueError("SBML model exceeds XPPAUT's parameter or equation limit")
    equations = []
    for name, terms in derivatives.items():
        rate_sum = "+".join(terms) or "0"
        if terms and name in factors:
            rate_sum = f"{factors[name]}*({rate_sum})"
        equations.append(f"{amounts[name]}'={rate_sum}")
    equations.extend(rate_equations)
    if not equations:
        equations.append("sbzero'=0")
    fixed_values = [f"aux sbu{i}={name}" for i, name in enumerate(values.values(), 1)]
    value_outputs = {ident: f"sbu{i}" for i, ident in enumerate(values, 1)}
    if table_warnings:
        comments.append("# Native binary32 output cannot represent these initial samples. Rescale before using the table.")
        comments.extend(f"#   {entry}" for entry in table_warnings)
    content = comments + lines + reactions + equations + observables + fixed_values + ["done"]
    if any(len(line) >= 1016 for line in content):
        raise ValueError("a generated SBML declaration exceeds XPPAUT's line limit")
    return _ReactionModel("\n".join(content) + "\n", amounts, concentrations, value_outputs, tuple(table_warnings))


def import_model(path: str | Path, *, out: str | Path | None = None,
                 format: str = "sbml", current_pa: float | None = None,
                 backend: str = "c") -> Model | RustModel:
    """Translate a supported SBML model or experimental isolated NeuroML point cell.

    Args:
        path: the source XML file.
        backend: execution backend for the translated ODE, either ``"c"`` or ``"rust"``.
            Supported polynomial initial assignments are evaluated during translation in Python.
        format: ``"sbml"`` (default) or ``"neuroml-point-cell"`` for the
            experimental isolated-cell profile. File extensions do not select a format.
        current_pa: constant injected current in pA for a NeuroML point cell.
            The default is zero. Time and voltage are expressed in ms and mV.
        out: new output ODE file. Defaults to the source path with a `.ode` suffix.

    Returns:
        An open XPPAUT model whose source is the converted ODE file.

    Examples:
        >>> with xs.import_model("reaction.xml", out="reaction.ode") as model:  # doctest: +SKIP
        ...     run = model.run(total=10)

    See also:
        [SBML import scope](../design/import.md) and [`load`][xpplab.load].
    """
    path = Path(path)
    target = Path(out) if out is not None else path.with_suffix(".ode")
    if target.suffix.lower() != ".ode":
        raise ValueError("the SBML output path must end in .ode")
    if format == "sbml":
        if current_pa is not None:
            raise ValueError("injected current is available only for NeuroML point cells")
        translation = _compile_sbml(path)
        source = translation.source
        if backend == "c" and translation.table_warnings:
            entries = ", ".join(translation.table_warnings[:3])
            if len(translation.table_warnings) > 3:
                entries += f" and {len(translation.table_warnings) - 3} more"
            warnings.warn(
                "The generated model retains its binary64 values, but the native binary32 output table "
                f"cannot represent these initial samples: {entries}. Rescale the model before using the table.",
                RuntimeWarning, stacklevel=2,
            )
    elif format == "neuroml-point-cell":
        from ._neuroml import point_cell_ode
        try:
            source = point_cell_ode(path, current_pa=0.0 if current_pa is None else current_pa)
        except ET.ParseError as error:
            raise ValueError(f"invalid NeuroML XML: {error}") from error
    else:
        raise ValueError(f"unsupported model format {format!r}")
    stream = target.open("x", encoding="utf-8", newline="\n")
    try:
        with stream:
            stream.write(source)
        return load(target, backend=backend)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description="Translate an SBML model or isolated NeuroML point cell")
    parser.add_argument("path", type=Path, help="source XML file")
    parser.add_argument("--out", type=Path, help="new ODE file (default: source with .ode suffix)")
    parser.add_argument("--format", choices=("sbml", "neuroml-point-cell"), default="sbml")
    # Keep the literal until the unit converter can detect nonzero values rounded to zero.
    parser.add_argument("--current-pa", metavar="PA", help="constant injected current for a NeuroML point cell")
    args = parser.parse_args(argv)
    try:
        with import_model(args.path, out=args.out, format=args.format, current_pa=args.current_pa) as model:
            print(model.path)
    except (ValueError, OSError, ImportError, EngineError) as error:
        parser.error(str(error))
    return 0
