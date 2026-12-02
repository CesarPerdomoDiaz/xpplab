"""Compare the experimental single-cell importer with jLEMS via a jNeuroML JAR."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import numpy as np

from xpplab import Model
from xpplab._neuroml import iaf_ode


def check_trace(times, voltage, name, start_tol, end_tol):
    if (len(times) < 2 or not np.isfinite(times).all() or not np.isfinite(voltage).all()
            or not np.all(np.diff(times) > 0) or abs(times[0]) > start_tol
            or abs(times[-1] - 100) > end_tol):
        raise ValueError(f"{name}: incomplete or nonfinite 100 ms trace")


def compare(directory, jar, name, cell, current_pa, expected_spikes):
    source = directory / "cell.nml"
    element = ET.Element("iafCell", id="cell", **cell)
    document = ET.Element("neuroml", xmlns="http://www.neuroml.org/schema/neuroml2", id="test")
    document.append(element)
    ET.ElementTree(document).write(source, encoding="utf-8")
    lems = f"""<Lems>
      <Target component="sim"/><Include file="Cells.xml"/>
      <Include file="Networks.xml"/><Include file="Simulation.xml"/>
      {ET.tostring(element, encoding="unicode")}
      <pulseGenerator id="stim" delay="0ms" duration="101ms" amplitude="{current_pa}pA"/>
      <network id="net"><population id="pop" component="cell" size="1"/>
        <explicitInput target="pop[0]" input="stim" destination="synapses"/></network>
      <Simulation id="sim" length="100ms" step="0.0002ms" target="net">
        <OutputFile id="trace" fileName="trace.dat"><OutputColumn id="v" quantity="pop[0]/v"/></OutputFile>
        <EventOutputFile id="events" fileName="events.dat" format="ID_TIME">
          <EventSelection id="0" select="pop[0]" eventPort="spike"/></EventOutputFile>
      </Simulation></Lems>"""
    (directory / "run.xml").write_text(lems, encoding="utf-8")
    subprocess.run(["java", "-Djava.awt.headless=true", "-jar", str(jar), "run.xml", "-nogui"],
                   cwd=directory, check=True, stdout=subprocess.DEVNULL, timeout=90)
    times, voltage = np.loadtxt(directory / "trace.dat", unpack=True)
    # jLEMS writes seconds and volts. XPPAUT stores milliseconds and millivolts.
    times, voltage = times * 1000, voltage * 1000
    check_trace(times, voltage, f"{name} jLEMS", 1e-6, 0.002)
    events = [float(line.split()[1]) * 1000 for line in
              (directory / "events.dat").read_text().splitlines() if line.strip()]
    with Model.from_text(iaf_ode(source, current_pa=current_pa)) as model:
        run = model.run()
        check_trace(run["T"], run["V"], f"{name} XPPAUT", 1e-6, 0.002)
        np.testing.assert_allclose(run["T"], np.arange(10001) * 0.01, rtol=0, atol=1e-5)
        if not np.isfinite(run["SPIKES"]).all():
            raise ValueError(f"{name}: nonfinite spike counts")
        spikes = run["T"][1:][np.diff(run["SPIKES"]) > 0]
        if len(events) != expected_spikes or len(spikes) != len(events):
            raise ValueError(f"{name}: spike count differs: {len(spikes)}, {len(events)}, expected {expected_spikes}")
        np.testing.assert_allclose(spikes, events, rtol=0, atol=0.02)
        # A reset is discontinuous. Compare voltage outside two XPPAUT output steps
        # of each event and compare the spike times separately above.
        use = np.ones(len(run["T"]), dtype=bool)
        for event in events:
            use &= np.abs(run["T"] - event) > 0.02
        difference = np.abs(run["V"][use] - np.interp(run["T"][use], times, voltage))
        max_error = float(np.max(difference))
        if max_error > 0.03:
            raise ValueError(f"{name}: voltage differs by {max_error:.6g} mV")
    return {"case": name, "spikes": len(events), "voltage_points": int(np.count_nonzero(use)),
            "max_voltage_error_mV": max_error,
            "max_spike_time_error_ms": float(np.max(np.abs(spikes - events))) if events else 0.0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jar", type=Path, help="jNeuroML 0.14.0 JAR with dependencies")
    args = parser.parse_args()
    slow = dict(leakReversal="-65mV", thresh="-50mV", reset="-65mV", C="0.2nF", leakConductance="10nS")
    fast = dict(leakReversal="-60mV", thresh="-45mV", reset="-70mV", C="100pF", leakConductance="20nS")
    stiff = dict(leakReversal="-65mV", thresh="-50mV", reset="-65mV", C="1pF", leakConductance="1uS")
    for case in [("slow-depolarizing", slow, 80, 0), ("slow-spiking", slow, 250, 5),
                 ("fast-hyperpolarizing", fast, -100, 0), ("fast-deep-reset", fast, 450, 13),
                 ("short-time-constant", stiff, 1, 0)]:
        with TemporaryDirectory() as work:
            print(json.dumps(compare(Path(work), args.jar.resolve(), *case)), flush=True)


if __name__ == "__main__":
    main()
