"""Experimental conversion of a standalone NeuroML 2 iafCell to XPPAUT."""

import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET


NML = "{http://www.neuroml.org/schema/neuroml2}"
SCHEMA_LOCATION = "{http://www.w3.org/2001/XMLSchema-instance}schemaLocation"
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
QUANTITY = re.compile(r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*([a-zA-Z]+)\s*")
VOLTAGE = {"V": 1000, "mV": 1, "uV": 0.001}
CAPACITANCE = {"F": 1e12, "mF": 1e9, "uF": 1e6, "nF": 1000, "pF": 1}
CONDUCTANCE = {"S": 1e9, "mS": 1e6, "uS": 1000, "nS": 1, "pS": 0.001}
MAX_BYTES = 65536
OUTPUT_STEP_MS = 0.01
MAX_SUBSTEPS = 256


def _number(element, field, scales):
    match = QUANTITY.fullmatch(element.attrib.get(field, ""))
    if not match or match[2] not in scales:
        raise ValueError(f"{field} needs a value in {' / '.join(scales)}")
    value = float(match[1]) * scales[match[2]]
    if not math.isfinite(value) or abs(value) > 1e12:
        raise ValueError(f"{field} is outside the supported finite range")
    return value


def _document(path):
    with Path(path).open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("NeuroML point-cell input exceeds 64 KiB")
    text = raw.decode("utf-8-sig")
    if "\0" in text or re.search(r"<!\s*(?:doctype|entity)\b", text, re.IGNORECASE):
        raise ValueError("NeuroML input must omit XML document type and entity declarations")
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_pis=True))
    return ET.fromstring(text, parser=parser)


def iaf_ode(path, *, current_pa=0.0):
    """Return a closed XPPAUT draft for a single NeuroML 2 iafCell.

    State voltage uses mV and time uses ms. ``current_pa`` applies a
    constant injected current to the isolated cell, independent of XML.
    ``spikes`` counts threshold crossings recorded by XPPAUT.
    """
    root = _document(path)
    if root.tag != NML + "neuroml" or set(root.attrib) - {"id", SCHEMA_LOCATION}:
        raise ValueError("expected a NeuroML 2 document with an ID")
    if len(root) != 1 or root[0].tag != NML + "iafCell" or (root.text or "").strip():
        raise ValueError("expected one iafCell without networks, includes or other elements")
    cell = root[0]
    expected = {"id", "leakReversal", "thresh", "reset", "C", "leakConductance"}
    if len(cell) or set(cell.attrib) != expected or ((cell.text or "") + (cell.tail or "")).strip():
        raise ValueError("iafCell must contain only the five electrical attributes and its ID")
    document_id, cell_id = root.attrib.get("id", ""), cell.attrib["id"]
    if not IDENTIFIER.fullmatch(document_id) or not IDENTIFIER.fullmatch(cell_id):
        raise ValueError("NeuroML identifiers must be ASCII names")
    if document_id == cell_id:
        raise ValueError("the document and cell IDs must differ")

    reversal = _number(cell, "leakReversal", VOLTAGE)
    reset = _number(cell, "reset", VOLTAGE)
    threshold = _number(cell, "thresh", VOLTAGE)
    capacitance = _number(cell, "C", CAPACITANCE)
    conductance = _number(cell, "leakConductance", CONDUCTANCE)
    current_pa = float(current_pa)
    if capacitance <= 0 or conductance <= 0:
        raise ValueError("iafCell capacitance and leak conductance must be positive")
    if max(reversal, reset) >= threshold:
        raise ValueError("the initial and reset voltages must be below threshold")
    if not math.isfinite(current_pa) or abs(current_pa) > 1e12:
        raise ValueError("the injected current is outside the supported finite range")
    # Keep RK4's internal step below 1/20 of a membrane time constant.
    # For suprathreshold drive the initial slope bounds the speed of the
    # entire rise. Resolve both the first spike and the post-reset interval.
    rate = conductance / capacitance
    if current_pa > conductance * (threshold - reversal):
        for start in (reversal, reset):
            slope = (current_pa + conductance * (reversal - start)) / capacitance
            rate = max(rate, slope / (threshold - start))
    required = 20 * OUTPUT_STEP_MS * rate
    if not math.isfinite(required) or required > MAX_SUBSTEPS:
        raise ValueError("iafCell needs more than 256 integration steps per 0.01 ms output")
    substeps = max(1, math.ceil(required))
    dt = OUTPUT_STEP_MS / substeps
    return (
        f"# NeuroML 2 iafCell {cell_id} with voltage in mV, time in ms and current in pA\n"
        f"par eleak={reversal:.17g},vreset={reset:.17g},vth={threshold:.17g}\n"
        f"par cm={capacitance:.17g},gleak={conductance:.17g},stim={current_pa:.17g}\n"
        "imem=gleak*(eleak-v)+stim\n"
        "v'=imem/cm\n"
        "spikes'=0\n"
        f"init v={reversal:.17g},spikes=0\n"
        "global 1 v-vth {v=vreset;spikes=spikes+1}\n"
        "aux imemb=imem\n"
        f"@ meth=rungekutta,total=100,dt={dt:.17g},nout={substeps},maxstor=20000,bound=1e12,xp=t,yp=v\n"
        "done\n"
    )
