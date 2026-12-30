"""Experimental, bounded conversion of isolated NeuroML 2 point cells to XPPAUT."""

import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET


NML = "{http://www.neuroml.org/schema/neuroml2}"
SCHEMA_LOCATION = "{http://www.w3.org/2001/XMLSchema-instance}schemaLocation"
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
QUANTITY = re.compile(r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*([a-zA-Z_]+)\s*", re.ASCII)
# Only accept symbols defined for the matching dimension in the pinned
# NeuroMLCoreDimensions.xml. Similar-looking SI prefixes are not aliases.
VOLTAGE = {"V": 1000, "mV": 1}
CAPACITANCE = {"F": 1e12, "uF": 1e6, "nF": 1000, "pF": 1}
CONDUCTANCE = {"S": 1e9, "mS": 1e6, "uS": 1000, "nS": 1, "pS": 0.001}
TIME = {"s": 1000, "ms": 1}
PER_TIME = {"per_s": 0.001, "Hz": 0.001, "per_ms": 1}
CURRENT = {"A": 1e12, "uA": 1e6, "nA": 1000, "pA": 1}
CONDUCTANCE_PER_VOLTAGE = {"S_per_V": 1e6, "nS_per_mV": 1}
MAX_BYTES = 65536
OUTPUT_STEP_MS = 0.01
MAX_SUBSTEPS = 256


def _scaled(text, scale, field):
    value = float(text) * scale
    if not math.isfinite(value) or abs(value) > 1e12:
        raise ValueError(f"{field} is outside the supported finite range")
    if value == 0 and isinstance(text, str) and any(c in "123456789" for c in text.lower().split("e", 1)[0]):
        raise ValueError(f"{field} is nonzero but underflows to zero after conversion")
    return value


def _number(element, field, scales):
    match = QUANTITY.fullmatch(element.attrib.get(field, ""))
    if not match or match[2] not in scales:
        raise ValueError(f"{field} needs a value in {' / '.join(scales)}")
    return _scaled(match[1], scales[match[2]], field)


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


def _cell(path, allowed):
    root = _document(path)
    if root.tag != NML + "neuroml" or set(root.attrib) - {"id", SCHEMA_LOCATION}:
        raise ValueError("expected a NeuroML 2 document with an ID")
    if len(root) != 1 or root[0].tag not in {NML + name for name in allowed} or (root.text or "").strip():
        raise ValueError(f"expected one {' / '.join(allowed)} without networks, includes or other elements")
    cell = root[0]
    if len(cell) or ((cell.text or "") + (cell.tail or "")).strip():
        raise ValueError("the cell must contain only its electrical attributes and ID")
    document_id, cell_id = root.attrib.get("id", ""), cell.get("id", "")
    if not IDENTIFIER.fullmatch(document_id) or not IDENTIFIER.fullmatch(cell_id):
        raise ValueError("NeuroML identifiers must be ASCII names")
    if document_id == cell_id:
        raise ValueError("the document and cell IDs must differ")
    return cell


def _current(current_pa):
    return _scaled(current_pa, 1, "the injected current")


def _settings(substeps):
    dt = OUTPUT_STEP_MS / substeps
    return (f"@ meth=rungekutta,total=100,dt={dt:.17g},nout={substeps},"
            "maxstor=20000,bound=1e12,xp=t,yp=v\ndone\n")


def _iaf(cell, current_pa):
    kind = cell.tag[len(NML):]
    expected = {"id", "leakReversal", "thresh", "reset", "C", "leakConductance"}
    refractory = 0.0
    if kind == "iafRefCell":
        expected.add("refract")
        refractory = _number(cell, "refract", TIME)
        if refractory <= 0:
            raise ValueError("iafRefCell refract must be positive")
    if set(cell.attrib) != expected:
        raise ValueError(f"{kind} must contain only its required electrical attributes and ID")
    reversal = _number(cell, "leakReversal", VOLTAGE)
    reset = _number(cell, "reset", VOLTAGE)
    threshold = _number(cell, "thresh", VOLTAGE)
    capacitance = _number(cell, "C", CAPACITANCE)
    conductance = _number(cell, "leakConductance", CONDUCTANCE)
    if capacitance <= 0 or conductance <= 0:
        raise ValueError("iafCell capacitance and leak conductance must be positive")
    if max(reversal, reset) >= threshold:
        raise ValueError("the initial and reset voltages must be below threshold")
    # Resolve the membrane, each possible rise to threshold, and the hold interval.
    rate = conductance / capacitance
    if current_pa > conductance * (threshold - reversal):
        for start in (reversal, reset):
            slope = (current_pa + conductance * (reversal - start)) / capacitance
            rate = max(rate, slope / (threshold - start))
    if refractory:
        rate = max(rate, 1 / refractory)
    required = 20 * OUTPUT_STEP_MS * rate
    if not math.isfinite(required) or required > MAX_SUBSTEPS:
        raise ValueError(f"{kind} needs more than 256 integration steps per 0.01 ms output")
    substeps = max(1, math.ceil(required))
    common = (
        f"# NeuroML 2 {kind} {cell.get('id')} with voltage in mV, time in ms and current in pA\n"
        f"par eleak={reversal:.17g},vreset={reset:.17g},vth={threshold:.17g}\n"
        f"par cm={capacitance:.17g},gleak={conductance:.17g},stim={current_pa:.17g}\n"
        "imem=gleak*(eleak-v)+stim\n"
    )
    if refractory:
        dynamics = (
            f"par refract={refractory:.17g}\n"
            "v'=if(hold>0.5)then(0)else(imem/cm)\nspikes'=0\nhold'=0\nresumeat'=0\n"
            f"init v={reversal:.17g},spikes=0,hold=0,resumeat=-1\n"
            "global 1 v-vth {v=vreset;spikes=spikes+1;hold=1;resumeat=t+refract}\n"
            "global 1 t-resumeat {hold=0}\n"
        )
    else:
        dynamics = ("v'=imem/cm\nspikes'=0\n" + f"init v={reversal:.17g},spikes=0\n"
                    "global 1 v-vth {v=vreset;spikes=spikes+1}\n")
    return common + dynamics + "aux imemb=imem\n" + _settings(substeps)


def _izhikevich_2007(cell, current_pa):
    units = {"C": CAPACITANCE, "k": CONDUCTANCE_PER_VOLTAGE, "vr": VOLTAGE, "vt": VOLTAGE,
             "vpeak": VOLTAGE, "a": PER_TIME, "b": CONDUCTANCE, "c": VOLTAGE, "d": CURRENT}
    if set(cell.attrib) != {"id", "v0", *units}:
        raise ValueError("izhikevich2007Cell requires its ten parameters and ID")
    p = {name: _number(cell, name, scale) for name, scale in units.items()}
    # NeuroML's iz2007RS example and Izhikevich (2007), figure 8.19 (IB).
    rs = dict(C=100, k=.7, vr=-60, vt=-40, vpeak=35, a=.03, b=-2, c=-50, d=100)
    ib = dict(C=150, k=1.2, vr=-75, vt=-45, vpeak=50, a=.01, b=5, c=-56, d=130)
    initial = _number(cell, "v0", VOLTAGE)
    if all(math.isclose(p[key], value, rel_tol=1e-14) for key, value in rs.items()):
        if not -65 <= initial <= -55 or not -50 <= current_pa <= 250:
            raise ValueError("iz2007RS requires v0 from -65 to -55 mV and current from -50 to 250 pA")
    elif all(math.isclose(p[key], value, rel_tol=1e-14) for key, value in ib.items()):
        if initial != -75 or not 0 <= current_pa <= 550:
            raise ValueError("the IB profile requires v0 of -75 mV and current from 0 to 550 pA")
    else:
        raise ValueError("parameters are outside the qualified iz2007RS and IB profiles")
    return (
        f"# NeuroML 2 izhikevich2007Cell {cell.get('id')}; mV, ms and pA\n"
        f"par cm={p['C']:.17g},kk={p['k']:.17g},vr={p['vr']:.17g},vt={p['vt']:.17g}\n"
        f"par vpeak={p['vpeak']:.17g},aa={p['a']:.17g},bb={p['b']:.17g}\n"
        f"par vreset={p['c']:.17g},ujump={p['d']:.17g},stim={current_pa:.17g}\n"
        "imem=kk*(v-vr)*(v-vt)+stim-u\nv'=imem/cm\nu'=aa*(bb*(v-vr)-u)\nspikes'=0\n"
        f"init v={initial:.17g},u=0,spikes=0\n"
        "global 1 v-vpeak {v=vreset;u=u+ujump;spikes=spikes+1}\naux imemb=imem\n"
        + _settings(10)
    )


def point_cell_ode(path, *, current_pa=0.0):
    """Translate a supported isolated point cell. Time is ms and injected current is pA."""
    cell = _cell(path, ("iafCell", "iafRefCell", "izhikevich2007Cell"))
    current_pa = _current(current_pa)
    if cell.tag == NML + "izhikevich2007Cell":
        return _izhikevich_2007(cell, current_pa)
    return _iaf(cell, current_pa)


def iaf_ode(path, *, current_pa=0.0):
    """Return a closed XPPAUT draft for an isolated iafCell or iafRefCell."""
    return _iaf(_cell(path, ("iafCell", "iafRefCell")), _current(current_pa))
