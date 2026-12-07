"""Inventory SBML Test Suite cases for the XPP Lab importer."""

import argparse
from collections import Counter
from graphlib import CycleError, TopologicalSorter
import hashlib
import json
from math import isfinite
from pathlib import Path
import xml.etree.ElementTree as ET


CORE = "{http://www.sbml.org/sbml/level3/version2/core}"
MATH = "{http://www.w3.org/1998/Math/MathML}"
TIME = "http://www.sbml.org/sbml/symbols/time"
TRUE = {"true", "1"}
METADATA = {CORE + name for name in ("notes", "annotation", "listOfUnitDefinitions")}
OPERATORS = {
    "plus": (2, None), "times": (2, None), "minus": (1, 2), "divide": (2, 2),
    "power": (2, 2), "exp": (1, 1), "ln": (1, 1), "sin": (1, 1), "cos": (1, 1),
}
REFUSED_LISTS = {
    "listOfEvents": "events", "listOfConstraints": "constraints",
    "listOfFunctionDefinitions": "functions",
}
INITIAL_TAGS = {MATH + tag for tag in ("math", "apply", "ci", "cn", "plus", "minus", "times")}


def finite(text):
    try:
        return isfinite(float(text))
    except (TypeError, ValueError):
        return False


def core_elements(root):
    """Yield semantic elements without inspecting annotations or unit metadata."""
    yield root
    for child in root:
        if child.tag not in METADATA and child.tag != MATH + "math":
            yield from core_elements(child)


def math_refusal(node, symbols):
    if node.tag == MATH + "apply" and len(node):
        operator = node[0].tag.removeprefix(MATH)
        if operator not in OPERATORS or len(node[0]):
            return f"MathML operator {operator}"
        minimum, maximum = OPERATORS[operator]
        count = len(node) - 1
        if count < minimum or (maximum is not None and count > maximum):
            return f"MathML operand count for {operator}"
        for operand in list(node)[1:]:
            if reason := math_refusal(operand, symbols):
                return reason
        return None
    if node.tag == MATH + "ci" and len(node) == 0:
        return None if (node.text or "").strip() in symbols else "unsupported MathML identifier"
    if node.tag == MATH + "cn" and len(node) == 0 and finite(node.text):
        if node.get("type", "real") in {"real", "integer"}:
            return None
    if node.tag == MATH + "csymbol" and len(node) == 0 and node.get("definitionURL") == TIME:
        return None
    return f"MathML element {node.tag.removeprefix(MATH)}"


def scope_refusals(root):
    if root.tag != CORE + "sbml" or root.get("level") != "3" or root.get("version") != "2":
        return ["outside SBML Level 3 Version 2 Core"]
    model = root.find(CORE + "model")
    if model is None:
        return ["missing model"]
    reasons = set()
    if any(not el.tag.startswith(CORE) or any(key.startswith("{") for key in el.attrib)
           for el in core_elements(root)):
        reasons.add("package or foreign extension")
    for name, reason in REFUSED_LISTS.items():
        if model.find(CORE + name) is not None:
            reasons.add(reason)
    compartments = model.findall(f"{CORE}listOfCompartments/{CORE}compartment")
    species_list = model.findall(f"{CORE}listOfSpecies/{CORE}species")
    parameters = model.findall(f"{CORE}listOfParameters/{CORE}parameter")
    parameter_ids = {parameter.get("id") for parameter in parameters}
    species_ids = {species.get("id") for species in species_list}
    assigned = {}
    initial_assignments = model.findall(f"{CORE}listOfInitialAssignments/{CORE}initialAssignment")
    if len(initial_assignments) > 255:
        reasons.add("too many initial assignments")
    for assignment in initial_assignments:
        target = assignment.get("symbol")
        math = assignment.find(MATH + "math")
        if target not in species_ids | parameter_ids:
            reasons.add("initial assignment target outside species and global parameters")
        elif math is None or len(math) != 1:
            reasons.add("missing initial assignment expression")
        elif any(n.tag not in INITIAL_TAGS for n in math.iter()) or len(list(math.iter())) > 64:
            reasons.add("initial assignment outside supported polynomial arithmetic")
        elif reason := math_refusal(math[0], parameter_ids):
            reasons.add(f"initial assignment: {reason}")
        else:
            if target in assigned:
                reasons.add("duplicate initial assignments")
            assigned[target] = {(node.text or "").strip() for node in math.iter(MATH + "ci")}
    try:
        tuple(TopologicalSorter({k: refs & assigned.keys() for k, refs in assigned.items()}).static_order())
    except CycleError:
        reasons.add("circular initial assignments")
    for element in (model, *species_list):
        factor = element.get("conversionFactor")
        if factor is not None and factor not in parameter_ids:
            reasons.add("conversion factor without a global parameter")
    global_symbols = {element.get("id") for element in (*compartments, *species_list, *parameters)}
    rules = model.find(CORE + "listOfRules")
    changing_parameters = {p.get("id") for p in parameters if p.get("constant") not in TRUE}
    rate_targets = set()
    if rules is not None:
        for rule in rules:
            if rule.tag in METADATA:
                continue
            target = rule.get("variable")
            if rule.tag != CORE + "rateRule" or target not in changing_parameters or target in rate_targets:
                reasons.add("rule outside distinct variable global parameter rates")
                continue
            rate_targets.add(target)
            math = rule.find(MATH + "math")
            if math is None or len(math) != 1:
                reasons.add("missing rate rule expression")
            elif reason := math_refusal(math[0], global_symbols):
                reasons.add(f"rate rule: {reason}")
    if any(element.get("conversionFactor") in rate_targets for element in (model, *species_list)):
        reasons.add("conversion factor requires a fixed parameter")
    for compartment in compartments:
        size = compartment.get("size")
        dimension = compartment.get("spatialDimensions")
        if (compartment.get("constant") not in TRUE or not finite(size) or float(size) <= 0
                or not finite(dimension) or float(dimension) not in {1, 2, 3}):
            reasons.add("compartment without fixed positive size and dimensions 1–3")
    for species in species_list:
        amounts = [species.get(name) for name in ("initialAmount", "initialConcentration")
                   if name in species.attrib]
        if species.get("id") not in assigned and (
                len(amounts) != 1 or not finite(amounts[0]) or float(amounts[0]) < 0):
            reasons.add("species without one finite nonnegative literal initial value")
    for parameter in parameters:
        if ((parameter.get("constant") not in TRUE and parameter.get("id") not in rate_targets)
                or (parameter.get("id") not in assigned and not finite(parameter.get("value")))):
            reasons.add("parameter without a fixed finite value")
    reactions = model.findall(f"{CORE}listOfReactions/{CORE}reaction")
    if not reactions and not rate_targets:
        reasons.add("no reactions")
    for reaction in reactions:
        if reaction.get("fast") in TRUE:
            reasons.add("fast reaction")
        for group in ("listOfReactants", "listOfProducts"):
            for ref in reaction.findall(f"{CORE}{group}/{CORE}speciesReference"):
                stoichiometry = ref.get("stoichiometry")
                if (ref.get("constant") not in TRUE or not finite(stoichiometry)
                        or float(stoichiometry) < 0):
                    reasons.add("nonconstant or invalid stoichiometry")
        law = reaction.find(CORE + "kineticLaw")
        math = law.find(MATH + "math") if law is not None else None
        if math is None or len(math) != 1:
            reasons.add("missing kinetic law expression")
            continue
        local_parameters = law.findall(f"{CORE}listOfLocalParameters/{CORE}localParameter")
        symbols = global_symbols | {parameter.get("id") for parameter in local_parameters}
        if reason := math_refusal(math[0], symbols):
            reasons.add(reason)
        for parameter in local_parameters:
            if not finite(parameter.get("value")):
                reasons.add("local parameter without a finite literal value")
    return sorted(reasons)


def inventory(suite):
    results = {}
    for directory in sorted(suite.iterdir()):
        case = directory.name
        if not directory.is_dir() or not (directory / f"{case}-settings.txt").is_file():
            continue
        path = directory / f"{case}-sbml-l3v2.xml"
        if path.is_file():
            source = path.read_bytes()
            document = ET.fromstring(source)
            results[case] = {
                "source_sha256": hashlib.sha256(source).hexdigest(),
                "refusals": scope_refusals(document),
            }
        else:
            results[case] = {"refusals": ["no Level 3 Version 2 Core variant"]}
    if not results:
        raise ValueError(f"no test cases under {suite}")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path, help="SBML Test Suite cases/semantic directory")
    parser.add_argument("output", type=Path, help="JSON paths, hashes and scope refusals")
    args = parser.parse_args()
    cases = inventory(args.suite)
    counts = Counter(reason for case in cases.values() for reason in case["refusals"])
    eligible = sum(not case["refusals"] for case in cases.values())
    report = {"eligible": eligible, "cases": cases, "refusal_counts": counts}
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(report, output, indent=2, sort_keys=True)
        output.write("\n")
    print(f"{eligible}/{len(cases)} cases within the supported subset")


if __name__ == "__main__":
    main()
