"""Compare isolated NeuroML point-cell trajectories and spike events against jLEMS."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np

from import_observations import require_trajectory
from xpplab import _neuroml, import_model


JAR_SHA256 = "45ee565a65a66008a3b41935358d11b7c19cb6b5a67bbec22481d519f53db931"
SLOW = dict(leakReversal="-65mV", thresh="-50mV", reset="-65mV", C="0.2nF", leakConductance="10nS")
FAST = dict(leakReversal="-60mV", thresh="-45mV", reset="-70mV", C="100pF", leakConductance="20nS")
STIFF = dict(SLOW, C="1pF", leakConductance="1uS")
REF = dict(SLOW, reset="-68mV", refract="0.005s")
RS = dict(v0="-60mV", C="100pF", k="0.7nS_per_mV", vr="-60mV", vt="-40mV",
          vpeak="35mV", a="0.03per_ms", b="-2nS", c="-50mV", d="100pA")
IB = dict(v0="-75mV", C="150pF", k="1.2nS_per_mV", vr="-75mV", vt="-45mV",
          vpeak="50mV", a="0.01per_ms", b="5nS", c="-56mV", d="130pA")


def check_units(jar):
    """Check every accepted symbol and SI scale against the actual reference library."""
    with ZipFile(jar) as archive:
        root = ET.fromstring(archive.read("NeuroML2CoreTypes/NeuroMLCoreDimensions.xml"))
    units = {unit.get("symbol"): unit for unit in root if unit.get("symbol")}
    checked = {}
    for dimension, table, per_si in [
        ("time", _neuroml.TIME, 1e3), ("per_time", _neuroml.PER_TIME, 1e-3),
        ("voltage", _neuroml.VOLTAGE, 1e3), ("current", _neuroml.CURRENT, 1e12),
        ("conductance", _neuroml.CONDUCTANCE, 1e9), ("capacitance", _neuroml.CAPACITANCE, 1e12),
        ("conductance_per_voltage", _neuroml.CONDUCTANCE_PER_VOLTAGE, 1e6),
    ]:
        for symbol, scale in table.items():
            unit = units.get(symbol)
            if unit is None or unit.get("dimension") != dimension:
                raise ValueError(f"{symbol} is not a NeuroML unit of {dimension}")
            reference = float(unit.get("scale", 1)) * 10.0 ** int(unit.get("power")) * per_si
            if float(unit.get("offset", 0)) or not np.isclose(reference, scale, rtol=1e-14, atol=0):
                raise ValueError(f"{symbol} has an incompatible scale or offset")
        checked[dimension] = sorted(table)
    return checked


def check_trace(times, voltage, name, start_tol, end_tol):
    if (len(times) < 2 or times.shape != voltage.shape or not np.isfinite(times).all()
            or not np.isfinite(voltage).all() or not np.all(np.diff(times) > 0)
            or abs(times[0]) > start_tol or abs(times[-1] - 100) > end_tol):
        raise ValueError(f"{name}: incomplete or nonfinite 100 ms trace")


def reference_grid(trace, step, recovery):
    """Check all reference records before interpolation, including the final one."""
    rows = round(100 / step) + 1
    if trace.shape != (3 if recovery else 2, rows) or not np.isfinite(trace).all():
        raise ValueError(f"jLEMS requires {rows} finite time and state rows")
    time = trace[0] * 1000  # seconds to milliseconds
    # jLEMS writes seconds in single precision. The decimal text differs
    # from the ideal 100 ms grid by at most 4e-6 ms in the pinned profiles.
    if (time[0] != 0 or time[-1] != 100
            or not np.allclose(time, np.arange(rows) * step, rtol=0, atol=1e-5)):
        raise ValueError("jLEMS reference times are outside the requested grid")
    return time


def spike_times(lines):
    times = []
    for line in lines:
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) != 2 or fields[0] != "0":
            raise ValueError("jLEMS spike does not identify the isolated cell")
        time = float(fields[1]) * 1000
        if not 0 <= time <= 100 or (times and time <= times[-1]):
            raise ValueError("invalid or unordered jLEMS spike time")
        times.append(time)
    return np.array(times)


def lems_run(directory, jar, element, current, step, recovery):
    voltage = '<OutputColumn id="v" quantity="pop[0]/v"/>'
    columns = voltage + ('<OutputColumn id="u" quantity="pop[0]/u"/>' if recovery else "")
    lems = f"""<Lems>
      <Target component="sim"/><Include file="Cells.xml"/>
      <Include file="Networks.xml"/><Include file="Simulation.xml"/>
      {ET.tostring(element, encoding="unicode")}
      <pulseGenerator id="stim" delay="0ms" duration="101ms" amplitude="{current}pA"/>
      <network id="net"><population id="pop" component="cell" size="1"/>
        <explicitInput target="pop[0]" input="stim" destination="synapses"/></network>
      <Simulation id="sim" length="100ms" step="{step}ms" target="net">
        <OutputFile id="trace" fileName="trace.dat">{columns}</OutputFile>
        <EventOutputFile id="events" fileName="events.dat" format="ID_TIME">
          <EventSelection id="0" select="pop[0]" eventPort="spike"/></EventOutputFile>
      </Simulation></Lems>"""
    (directory / "run.xml").write_text(lems, encoding="utf-8")
    subprocess.run(["java", "-Djava.awt.headless=true", "-Xmx1g", "-jar", str(jar), "run.xml", "-nogui"],
                   cwd=directory, check=True, stdout=subprocess.DEVNULL, timeout=180)
    trace = np.loadtxt(directory / "trace.dat", unpack=True)
    time = reference_grid(trace, step, recovery)
    values = {"V": trace[1] * 1000}  # volts to millivolts
    if recovery:
        values["U"] = trace[2] * 1e12  # amperes to picoamperes
    for state in values.values():
        check_trace(time, state, "jLEMS", 1e-6, step * 2)
    if np.max(np.diff(time)) > step * 1.15:
        raise ValueError("jLEMS reference grid contains a gap")
    events = spike_times((directory / "events.dat").read_text(encoding="utf-8").splitlines())
    return time, values, events


def compare(directory, jar, name, cell, current_pa, expected_spikes, *, component="iafCell",
            step=0.0002, plateau=None):
    source = directory / "cell.nml"
    element = ET.Element(component, id="cell", **cell)
    document = ET.Element("neuroml", xmlns="http://www.neuroml.org/schema/neuroml2", id="test")
    document.append(element)
    ET.ElementTree(document).write(source, encoding="utf-8")
    recovery = component == "izhikevich2007Cell"
    time, states, events = lems_run(directory, jar, element, current_pa, step, recovery)
    with import_model(source, format="neuroml-point-cell", current_pa=current_pa) as model:
        run = model.run()
        t = run["T"]
        require_trajectory(run, np.arange(10001) * 0.01, backend="native",
                           method="rungekutta", atol=1e-5)
        increments = np.diff(run["SPIKES"])
        if run["SPIKES"][0] != 0 or not np.isin(increments, [0, 1]).all():
            raise ValueError(f"{name}: invalid cumulative spike count")
        spikes = t[1:][increments > 0]
        if len(events) != expected_spikes or len(spikes) != len(events):
            raise ValueError(f"{name}: XPPAUT {len(spikes)}, jLEMS {len(events)}, expected {expected_spikes}")
        np.testing.assert_allclose(spikes, events, rtol=0, atol=0.02)
        # Compare continuously sampled states away from the discontinuity.
        # Spike times and the clamped part of each refractory interval have separate checks.
        use = np.ones(len(t), dtype=bool)
        for event in events:
            use &= np.abs(t - event) > 0.02
        result = {"case": name, "component": component, "jLEMS_step_ms": step, "spikes": len(events),
                  "spike_times_jLEMS_ms": events.tolist(), "output_points": len(t),
                  "points_outside_resets": int(use.sum()), "jLEMS_points": len(time),
                  "state_observations": int(use.sum()) * len(states),
                  "spike_times_XPPAUT_ms": spikes.tolist(), "current_pA": current_pa,
                  "termination": run.diagnostics["status"],
                  "max_spike_time_error_ms": float(np.max(np.abs(spikes - events))) if len(events) else 0.0}
        for state, reference in states.items():
            check_trace(t, run[state], name, 1e-6, 0.002)
            interpolated = np.interp(t[use], time, reference)
            difference = float(np.max(np.abs(run[state][use] - interpolated)))
            # The Izhikevich spike rises steeply before reset. Voltage is evaluated
            # with a 0.25 mV bound and the recovery current with a 0.15 pA bound.
            limit = (0.25 if recovery else 0.03) if state == "V" else 0.15
            unit = "mV" if state == "V" else "pA"
            if difference > limit:
                raise ValueError(f"{name}: {state} differs by {difference:.6g} {unit}, limit {limit}")
            result[f"max_{state}_error_{unit}"] = difference
        if plateau is not None:
            duration, reset = plateau
            held = np.zeros(len(t), dtype=bool)
            for event in events:
                inside = (t > event + 0.02) & (t < event + duration - 0.02)
                if inside.sum() == 0:
                    raise ValueError(f"{name}: missing samples inside refractory interval")
                held |= inside
            if len(events):
                np.testing.assert_array_equal(run["HOLD"][held], 1)
                np.testing.assert_allclose(run["V"][held], reset, rtol=0, atol=1e-5)
                np.testing.assert_allclose(np.interp(t[held], time, states["V"]), reset, rtol=0, atol=1e-5)
            result["refractory_samples"] = int(held.sum())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jar", type=Path, help="jNeuroML 0.14.0 JAR with dependencies")
    parser.add_argument("--report", type=Path, help="write the complete comparison as JSON")
    parser.add_argument("--only", help="run cases whose names contain this substring")
    args = parser.parse_args()
    jar = args.jar.resolve()
    if hashlib.sha256(jar.read_bytes()).hexdigest() != JAR_SHA256:
        parser.error("jNeuroML JAR does not match the pinned 0.14.0 SHA-256")
    units = check_units(jar)
    cases = [
        ("slow-depolarizing", SLOW, 80, 0, {}), ("slow-spiking", SLOW, 250, 5, {}),
        ("fast-hyperpolarizing", FAST, -100, 0, {}), ("fast-deep-reset", FAST, 450, 13, {}),
        ("short-time-constant", STIFF, 1, 0, {}),
        ("ref-subthreshold", REF, 80, 0, dict(component="iafRefCell")),
        ("ref-repetitive", REF, 250, 4, dict(component="iafRefCell", plateau=(5, -68))),
        ("ref-long-hold", dict(REF, refract="120ms"), 250, 1,
         dict(component="iafRefCell", plateau=(120, -68))),
        ("rs-equilibrium", RS, 0, 0, dict(component="izhikevich2007Cell")),
        ("rs-negative", dict(RS, v0="-65mV"), -50, 0, dict(component="izhikevich2007Cell")),
        ("rs-spike", RS, 100, 1, dict(component="izhikevich2007Cell")),
        ("rs-repetitive", dict(RS, v0="-55mV"), 200, 4, dict(component="izhikevich2007Cell")),
        ("rs-drive-225", RS, 225, 4, dict(component="izhikevich2007Cell")),
        ("rs-drive-low-v", dict(RS, v0="-65mV"), 250, 5, dict(component="izhikevich2007Cell")),
        ("rs-drive-high-v", dict(RS, v0="-55mV"), 250, 5, dict(component="izhikevich2007Cell")),
        ("ib-equilibrium", IB, 0, 0, dict(component="izhikevich2007Cell")),
        ("ib-subthreshold", IB, 300, 0, dict(component="izhikevich2007Cell")),
        ("ib-single", IB, 350, 1, dict(component="izhikevich2007Cell")),
        ("ib-burst", IB, 550, 3, dict(component="izhikevich2007Cell")),
    ]
    # Keep the original nineteen profiles and six refinement pairs. The
    # two extra runs check physical-unit conversions through jLEMS itself.
    cases.extend([
        ("ref-equivalent-units", dict(REF, leakReversal="-0.065V", thresh="-0.05V",
                                     reset="-0.068V", refract="5ms", C="2e-10 F", leakConductance="10000pS"),
         250, 4, dict(component="iafRefCell", plateau=(5, -68))),
        ("rs-equivalent-units", dict(RS, v0="-0.055V", C="0.1nF", k="7e-7S_per_V", a="30per_s",
                                    b="-0.002uS", d="0.1nA"),
         200, 4, dict(component="izhikevich2007Cell")),
    ])
    results = []
    for name, cell, current, count, options in cases:
        if args.only and args.only not in name:
            continue
        if name == "ib-burst" or name.startswith("rs-drive"):
            steps = (0.0002, 0.0001)
        else:
            steps = (0.0004, 0.0002) if name in {"ref-repetitive", "rs-repetitive"} else (0.0002,)
        for step in steps:
            with TemporaryDirectory() as work:
                row = compare(Path(work), jar, name, cell, current, count, step=step, **options)
                print(json.dumps(row), flush=True)
                results.append(row)
        if len(steps) == 2:
            coarse, fine = results[-2:]
            for key in ("max_V_error_mV", "max_U_error_pA"):
                if key in coarse and coarse[key] > 0 and fine[key] >= coarse[key]:
                    raise ValueError(f"{name}: refining jLEMS did not reduce {key}")
    if not results:
        parser.error("no matching case")
    if not args.only and (len(results) != 27 or len({r["case"] for r in results}) != 21):
        raise ValueError("the reference matrix must contain 21 distinct cases and 27 runs")
    if args.report:
        args.report.write_text(json.dumps({"jNeuroML_jar_sha256": JAR_SHA256, "units": units, "cases": results},
                                         indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
