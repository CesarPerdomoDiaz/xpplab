"""Reproduce the numerical results shown below the manual's worked examples.

Run with --write to refresh reference_outcomes.json, or --check to repeat the
experiments and compare with it. Building the site only reads the records.
"""
import argparse
import contextlib
from hashlib import sha256
import io
import json
import math
import os
from pathlib import Path
import tempfile

from reference_examples import EXAMPLES, REFERENCE, ROOT, TABLE, notebook, python_sources, worked_examples

RECORDS = Path(__file__).with_suffix(".json")
BOX = {"V": (-.6, 1.2), "W": (-.25, 1.2)}

# Each label describes the arguments of one print call in the authored code.
# Repeated rows (e.g. one per equilibrium) use the same label.
PRINTED = {
    "click/1": ["Peak V for the lower and upper initial voltages"],
    "closedloop/1": ["Final angle (radians), feedback and free pendulum"],
    "continue/2": ["Model duration and initial V after continuation"],
    "dirfield/1": ["(dV/dt, dW/dt) at (1, 0.2)", "(dV/dt, dW/dt) at (−0.5, 0.5)"],
    "dirfield/2": ["(dV/dt, dW/dt) near rest", "Maximum absolute derivatives across the grid"],
    "echo/1": ["Equilibrium type, V and W"],
    "eq-all/1": ["Equilibrium type, V and W"],
    "erase/1": ["Trajectories and equilibria before clearing the portrait"],
    "fit/1": ["Minimum V, maximum V, minimum W and maximum W"],
    "fourier/1": ["Fundamental frequency, cosine and sine coefficients"],
    "freeze/1": ["Minimum and maximum V for each run"],
    "get/1": ["Applied current, duration and integrator"], "get/2": ["Initial V after IC Last"],
    "hfun/1": ["Sample times bracketing sign changes of the odd interaction"],
    "hist/1": ["Bin centres and counts"], "hist/2": ["Samples satisfying W > 0.2"],
    "hist2d/1": ["V, W and count in the most populated bin"],
    "ic/1": ["Centre of the rod, initial and final values"],
    "many/1": ["Starts with large oscillations and starts near rest"],
    "mean/1": ["Resting neuron: (mean V, SD), Lyapunov exponent",
               "Firing neuron: (mean V, SD), Lyapunov exponent",
               "Lorenz model: (mean X, SD), Lyapunov exponent"],
    "new/1": ["Template variables and parameters"], "open/1": ["Opened variables and parameters"],
    "phase_locks/1": ["Locked lags in cycles and stability signs"],
    "poles/1": ["State-feedback gains (angle, velocity)"],
    "py/1": ["Maximum V", "Equilibrium classification"], "save/1": ["Variables in the reloaded file"],
    "set/1": ["Saved points, last time and integrator"], "set/2": ["First stored V and W"],
    "sets/1": ["Named parameter sets"], "shoot/1": ["Peak and final V on each outgoing branch"],
    "spectrum/1": ["Peak frequency in cycles per model time"],
    "spectrum/2": ["Frequency bins and first nonzero frequency"],
    "use/2": ["Duration and applied current after selecting vvst"],
    "view3d/1": ["Changes of sign of X and fraction of time with X positive"],
    "whos/1": ["Variables", "Initial conditions", "Parameters", "Method, duration and time step"],
    "whos/2": ["Parameters after applying the named set"],
    "xcorr/1": ["Lag of the next autocorrelation peak"],
    "xcorr/2": ["Lag of the V–W cross-correlation peak"],
}

# Read values out of the objects produced by the example. The additional
# expressions here inspect named public objects in this repository's examples.
MEASURE = {
    "ani/1": {"Animation frames": "len(a)", "Initial bob coordinates": "[a.frame(0)[-1].x1, a.frame(0)[-1].y1]",
              "Final bob coordinates": "[a.frame(len(a)-1)[-1].x1, a.frame(len(a)-1)[-1].y1]"},
    "annotate/1": {"Marks in the phase plane": "[n['kind'] for n in notes['phase'].notes]",
                   "Text size (points)": "notes['phase'].notes[0]['size']"},
    "auto-from/2": {"Starting (iapp, phi)": "[curve[0].value, curve[0].value2]",
                    "Largest phi on the continued Hopf curve": "max(p.value2 for p in curve)"},
    "auto-from/3": {"Branch-point parameter": "d.first('BP').value",
                    "Branches followed": "sorted({p.branch for p in d})"},
    "auto-load/1": {"Reloaded equilibrium points": "len(d)", "Fold currents of the continued orbits": "[p.value for p in orbits.special('LP')]"},
    "auto-orbit/1": {"Orbit current": "point.value", "AUTO period": "point.period", "Minimum and maximum V": "[sol['V'].min(),sol['V'].max()]"},
    "auto-orbit/2": {"Period of the unstable orbit": "unstable.t[-1]", "Minimum and maximum V": "[unstable['V'].min(),unstable['V'].max()]"},
    "auto-prepare/1": {"Prepared cycle samples": "len(cycle)", "Period": "cycle.t[-1]", "Phase-reduction samples": "len(reduced)"},
    "auto-reset/1": {"Points in the fresh diagram": "len(d)", "Hopf currents": "[p.value for p in d.special('HB')]"},
    "auto-save/1": {"Saved equilibrium points": "len(d)", "Hopf labels": "[p.label for p in d.special('HB')]"},
    "auto-set/1": {"Equilibrium points": "len(short)", "Detected Hopf currents": "[p.value for p in short.special('HB')]"},
    "auto-set/2": {"Coarse continuation points": "len(coarse)", "Hopf currents": "[p.value for p in coarse.special('HB')]",
                   "Second Hopf labelled stable by the coarse run": "coarse.special('HB')[1].stable"},
    "builder/1": {"Population at start and end": "[population['X'][0], population['X'][-1]]", "Final time": "population.t[-1]"},
    "continue/1": {"Retained samples": "len(sol)", "First and final times": "[sol.t[0],sol.t[-1]]"},
    "eq-all/2": {"Equilibria found from 50 guesses": "len(one)", "Kind and V": "[one[0].kind, one[0]['V']]"},
    "eq/2": {"Saddle V found by Newton": "e['V']", "Stable-node V": "low['V']", "Final V of the default run": "m.run()['V'][-1]"},
    "export/1": {"Rows written to both formats": "len(sol)", "Data columns": "sol.columns"},
    "export/2": {"Equilibrium voltages in the search box": "sorted(e['V'] for e in m.find_equilibria(box=box))"},
    "figure/1": {"Exported PNG (pixels)": "Image.open('lecar.png').size", "PDF written": "Path('lecar.pdf').read_bytes().startswith(b'%PDF')"},
    "fitdata/1": {"Recovered gCa and gK": "[m.get('gca'), m.get('gk')]"},
    "fitdata/2": {"Recovered initial W": "m.get('W')"},
    "hfun/2": {"Hopf neuron's odd-interaction slope near zero": "(hh['Hodd'][1]-hh['Hodd'][0])/(hh['phi'][1]-hh['phi'][0])"},
    "ic-last/1": {"V at first endpoint and next start": "[first['V'][-1], second['V'][0]]"},
    "ic-read/1": {"V and W restored from the saved file": "[m.get('V'), m.get('W')]"},
    "ic-read/2": {"V and W read from the hand-written file": "[m.get('V'),m.get('W')]"},
    "ic-shift/1": {"Shifted start and final time": "[second.t[0],second.t[-1]]", "Final angle X": "second['X'][-1]"},
    "ic-write/1": {"V and W written to firing.txt": "[float(v) for v in path.read_text().split()]"},
    "kinescope-capture/1": {"Frames in the GIF": "Image.open('film.gif').n_frames", "Size in pixels": "Image.open('film.gif').size"},
    "kinescope-play/1": {"Stored phase portraits": "len(runs)", "Frame interval (ms)": "film.event_source.interval"},
    "linearize/1": {"State matrix A": "lin.A", "Input matrix B": "lin.B", "Real eigenvalues": "sorted(lin.eigenvalues.real)", "Controllable": "lin.controllable"},
    "locus/1": {"Gain at the real-axis stability crossing": "rl.crossings()[0][0]"},
    "locus/2": {"Friction at the imaginary-axis crossing": "loc.crossings()[0][0]", "Imaginary parts of the poles": "sorted(z.imag for _,z in loc.crossings())"},
    "nullclines/1": {"V at the nullcline intersections": "sorted(e['V'] for e in m.find_equilibria(box=box))"},
    "nullclines/2": {"V at the remaining intersection": "m.find_equilibria(box=box)[0]['V']"},
    "nullclines-freeze/1": {"Currents": "values", "Lower V-nullcline knee (W)": "[knee(vn) for vn,wn in frozen]"},
    "nullclines-play/1": {"Frames": "len(frozen)", "Current in frames 17 and 18": "[values[16],values[17]]"},
    "nullclines-unfreeze/1": {"Frozen nullcline pairs after clearing": "len(frozen)"},
    "phase_model/1": {"Locked lags (cycles)": "reduced['locked'][np.isfinite(reduced['locked'])]/reduced.period",
                      "Stable (1) or unstable (0)": "reduced['stable'][np.isfinite(reduced['locked'])]"},
    "phase_model/2": {"Locked lags (cycles)": "reduced['locked'][np.isfinite(reduced['locked'])]/reduced.period",
                      "Stable (1) or unstable (0)": "reduced['stable'][np.isfinite(reduced['locked'])]"},
    "range/1": {"Sampled currents with voltage swing above 0.1": "[min(values[up>.1]),max(values[up>.1])]"},
    "range/2": {"First firing current on the upward sweep": "min(values[climb>.1])",
                "Lowest firing current on the downward sweep": "min(values[fall>.1])"},
    "run/3": {"Last saved time at Euler step 0.5": "rough.t[-1]", "Last saved time at Euler step 5": "broken.t[-1]"},
    "script/1": {"Equilibrium from replay": "eq.kind", "Equilibrium V and W": "[eq['V'],eq['W']]", "Exported rows": "len(sol)"},
    "shoot/2": {"Stable branches": "len(stable)", "Threshold V where W equals 0.0013": "threshold(stable)"},
    "use/1": {"Equilibria under snic and hopf": "[len(snic),len(hopf)]", "Hopf parameter set equilibrium type": "hopf[0].kind"},
}

# An explicit state or interface response is the observable for these examples.
INTERFACE = {
    "clear/1": "The command window becomes empty. The session can still be exported as a script.",
    "doc/1": "The command and its Python method open the range page. An unknown name opens the reference index.",
    "help/1": "The command window prints the range command's syntax and description.",
    "hide/1": "Help closes and the loaded model remains in the workspace.",
    "kinescope-clear/1": "The stored frames disappear from Kinescope. The Python counterpart closes the Matplotlib figures.",
    "layout/1": "Time Series and Phase Plane appear side by side, showing the spike and its trajectory.",
    "palette/1": "The palette lists the matching Nullclines action and commands in the order shown above.",
    "python/1": "The console reports its interpreter path, Python version and NumPy version. These values depend on the installation.",
    "quit/1": "The script completes the run and equilibrium search, then exits before the range command.",
    "serve/1": "The connected desktop returns 4,001 samples and reports an unstable focus in its command window, as transcribed above.",
    "show/1": "Phase Plane comes to the front with its computed nullclines visible.",
    "theme/1": "Window backgrounds become light and curves and text use the light-theme colours.",
}


def scalar(value):
    """Portable display precision. Never capture reprs containing paths or object addresses."""
    import numpy as np
    if isinstance(value, np.ndarray):
        return scalar(value.tolist())
    if isinstance(value, np.generic):
        return scalar(value.item())
    if isinstance(value, dict):
        return {k: scalar(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [scalar(v) for v in value]
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"non-finite display value {value}")
        return float(f"{value:.6g}")
    if not isinstance(value, (str, bool, int)):
        raise TypeError(type(value))
    return value


def knee(segments):
    import numpy as np
    seg = np.asarray(segments).reshape(-1, 4)
    pts = np.vstack([seg[:, :2], seg[:, 2:]])
    return pts[(pts[:, 0] > -.45) & (pts[:, 0] < -.1), 1].min()


def threshold(branches):
    import numpy as np
    for r in branches:
        w, v = r["W"], r["V"]
        for i in np.flatnonzero(np.diff(np.sign(w-.0013))):
            return v[i] + (.0013-w[i])/(w[i+1]-w[i])*(v[i+1]-v[i])
    raise ValueError("the stable manifold did not cross the specified section")


def dark_preview(figure, target):
    """Redraw the actual plotted artists with readable axes against the dark site palette."""
    from matplotlib.colors import to_rgb
    bg, fg = "#202635", "#e7edf7"
    figure.set_facecolor(bg)
    for ax in figure.axes:
        ax.set_facecolor(bg)
        ax.tick_params(colors=fg)
        for spine in ax.spines.values():
            spine.set_color(fg)
        for text in [ax.title, ax.xaxis.label, ax.yaxis.label, *ax.texts]:
            text.set_color(fg)
        for line in ax.lines:
            red, green, blue = to_rgb(line.get_color())
            if .2126*red + .7152*green + .0722*blue < .55:
                line.set_color(tuple(.42 + .58*c for c in (red, green, blue)))
        for group in ax.collections:
            if len(group.get_edgecolors()):
                group.set_edgecolor("#a4b9d1")
    figure.savefig(target, dpi=160, bbox_inches="tight")


def observed(text, slug, extra, asset_dir):
    import numpy as np
    import xpplab as xs
    from PIL import Image
    import matplotlib.pyplot as plt
    section = EXAMPLES.search(text)[0]
    examples = list(worked_examples(section))
    book = notebook(slug, section)
    codes = [c["source"] for c in json.loads(book)["cells"] if c["cell_type"] == "code"] if book else []
    setup = codes[:len(codes) - sum(len(python_sources(body)) for _, body in examples)]
    ns = dict(np=np, box=BOX, Image=Image, Path=Path, knee=knee, threshold=threshold)
    results = {}
    try:
        for source in setup:
            exec(compile(source, slug + " setup", "exec"), ns)
        for i, (title, body) in enumerate(examples, 1):
            key = f"{slug}/{i}"
            calls = []
            ns["print"] = lambda *values, **kwargs: calls.append(values)
            if key not in INTERFACE:
                for source in python_sources(body):
                    exec(compile(source, f"{slug}.md: {title}", "exec"), ns)
            if key in INTERFACE:
                continue
            if asset_dir is not None:
                # The actual authored publication export, animation and annotated plot.
                if key == "figure/1":
                    (asset_dir / "neuron-figure.png").write_bytes(Path("lecar.png").read_bytes())
                    dark_preview(ns["fig"].draw(), asset_dir / "neuron-figure-dark.png")
                elif key == "kinescope-capture/1":
                    (asset_dir / "neuron-film.gif").write_bytes(Path("film.gif").read_bytes())
                elif key == "annotate/1":
                    ns["ax"].figure.savefig(asset_dir / "annotated-phase.png", dpi=110, bbox_inches="tight")
                    dark_preview(ns["ax"].figure, asset_dir / "annotated-phase-dark.png")
            if TABLE.search(body) or (slug in ("run", "bvp") and i <= 2):
                continue
            if key in extra:
                results[key] = extra[key]
            elif key in MEASURE:
                results[key] = [[label, scalar(eval(expr, ns))] for label, expr in MEASURE[key].items()]
            elif key in PRINTED:
                labels = PRINTED[key]
                if len(labels) != len(calls) and len(labels) != 1 or not calls:
                    raise ValueError(f"{key} printed {len(calls)} rows for {len(labels)} labels")
                results[key] = [[labels[j % len(labels)], scalar(v[0] if len(v) == 1 else v)]
                                for j, v in enumerate(calls)]
            else:
                raise ValueError(f"{key} needs a scientific result or observable interface outcome")
    finally:
        for value in ns.values():
            if isinstance(value, xs.Model):
                value.close()
        plt.close("all")
    return results


def supplemental():
    """Experiments whose authored step is a desktop command or an interpretation."""
    import numpy as np
    import xpplab as xs
    from xpplab_oscillator_returns import return_intervals
    results = {}
    with xs.load(ROOT / "tests/models/sync_clock.ode") as m:
        period = math.tau / m.get("w")
        m.run(total=period, dt=period/600)
        m.adjoint()
        phase, elapsed = m.asymptotic_phase([.7, .5])
        curves = m.isochrons(count=8, length=.5)
        results["phase/1"] = [["Asymptotic phase (cycles)", phase], ["Approach time", elapsed]]
        results["isochrons/1"] = [["Distinct phase levels", len(np.unique(curves['phase'][np.isfinite(curves['phase'])]))],
                                  ["Transverse Floquet multiplier", curves.floquet_multiplier]]
        reduced = m.phase_model({"X": "X'-X", "Y": "Y'-Y"})
        with xs.load(ROOT / "docs/learn/files/coupled-clocks.ode") as pair:
            full = pair.run()
            comparison = m.phase_comparison(reduced, full, strength=.015, detuning=.018/math.tau,
                                            amplitudes=("RADIUS1", "RADIUS2"))
        results["phase_compare/1"] = [["Final observed lag (cycles)", comparison['observed'][-1]],
                                      ["Final reduced lag (cycles)", comparison['reduced'][-1]],
                                      ["Final signed phase error (cycles)", comparison['phase_error'][-1]]]
    with xs.load(ROOT / "tests/models/toolbox_oscillator.ode") as m:
        m.run()
        returns = return_intervals(m, variable="X", level=0, ascending=True)
        results["toolbox/1"] = [["Intervals, harmonic test model (x″ = −4x)", len(returns)],
                                ["Mean return interval, analytical period π", np.mean(returns['return_interval'])]]
    with xs.load(xs.example("lecar.ode")) as m:
        m.set(iapp=.1)
        prc = m.phase_response()
        orbit = m.last_run()
        i = int(np.argmax(prc["V"]))
        def peak(kick):
            s = m.run(V=float(orbit["V"][i])+kick, W=float(orbit["W"][i]), total=2*prc.period)
            v = s["V"]
            j = np.flatnonzero((v[1:-1] > v[:-2]) & (v[1:-1] >= v[2:]) & (v[1:-1] > .1))[0]+1
            a,b,c = v[j-1:j+2]
            return s.t[j]+.5*(a-c)/(a-2*b+c)*(s.t[1]-s.t[0])
        t0 = peak(0)
        results["prc/2"] = [["Predicted advance for +0.001 V", .001*prc["V"][i]],
                            ["Measured advance", t0-peak(.001)], ["Measured delay for −0.001 V", peak(-.001)-t0]]
    return {key: [[label, scalar(v)] for label, v in rows] for key, rows in results.items()}


def page_hash(text):
    return sha256(EXAMPLES.search(text)[0].encode("utf-8")).hexdigest()


def record(write_assets=False):
    import sys
    sys.path.insert(0, str(ROOT / "examples/toolboxes/oscillator-returns"))
    os.environ["MPLBACKEND"] = "Agg"
    extra = supplemental()
    pages, results = {}, {}
    asset_dir = ROOT / "docs/reference/results" if write_assets else None
    if asset_dir:
        asset_dir.mkdir(exist_ok=True)
    for p in sorted(REFERENCE.glob("*.md")):
        text = p.read_text(encoding="utf-8")
        if not EXAMPLES.search(text):
            continue
        pages[p.stem] = page_hash(text)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            previous = Path.cwd()
            try:
                os.chdir(d)
                results.update(observed(text, p.stem, extra, asset_dir))
            finally:
                os.chdir(previous)
    return {"sources": pages, "results": results, "interface": INTERFACE}


def compare(actual, expected, key=""):
    if isinstance(actual, float) and isinstance(expected, (float, int)):
        assert math.isclose(actual, expected, rel_tol=2e-4, abs_tol=2e-6), (key, actual, expected)
    elif isinstance(actual, list) and isinstance(expected, list):
        assert len(actual) == len(expected), key
        for a,b in zip(actual, expected):
            compare(a,b,key)
    elif isinstance(actual, dict) and isinstance(expected, dict):
        assert actual.keys() == expected.keys(), key
        for k in actual:
            compare(actual[k],expected[k],key+"/"+k)
    else:
        assert actual == expected, (key,actual,expected)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = cli.parse_args()
    actual = record(write_assets=args.write)
    if args.write:
        # One entry per line keeps the generated numerical data reviewable.
        with RECORDS.open("w", encoding="utf-8", newline="\n") as f:
            f.write("{\n")
            for name in actual:
                f.write(f'  "{name}": {{\n')
                f.write(",\n".join(f'    {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}'
                                  for k,v in actual[name].items()))
                f.write("\n  }" + ("\n" if name == "interface" else ",\n"))
            f.write("}\n")
    else:
        compare(actual, json.loads(RECORDS.read_text(encoding="utf-8")))
    print(f"{len(actual['results'])} reproduced result summaries, {len(INTERFACE)} desktop/session outcomes")
