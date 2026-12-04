"""Routes for worked examples whose desktop and Python steps are interleaved or implicit."""

LIVE_WINDOW = {"clear", "hide", "layout", "palette", "show", "theme"}

COMMAND = {
    "auto-from/3": "auto steady r",
    "eq/2": "run\nexport run.csv\neq",
    "fitdata/2": "set gca=1 gk=2 w=0.1\nfitdata data.csv V,W 2,3 W",
    "hfun/2": "use hopf\nset iapp=0.3\nhfun V'-V; 0",
    "ic-read/2": "ic read rest.txt\nget V\nget W",
    "isochrons/1": "isochrons 8 0.5",
    "phase/1": "phase 0.7 0.5",
    "spectrum/2": "spectrum V",
}

# Display the difference where computing a similar object in Python,
# operating a live desktop, and running a native batch command are distinct.
LIMITS = {
    **{f"{slug}/1": ("Python", "This changes the connected desktop. A standalone model does not own its windows or command history.")
       for slug in LIVE_WINDOW},
    "quit/1": ("Python", "A standalone Python model cannot stop the native batch interpreter. This launches a separate installed batch tool and exercises its own quit command."),
    "dirfield/2": ("Command", "`dirfield` draws directions. It does not print the unscaled derivative grid or its component maxima. Use the Python calculation for these values."),
    "hist/2": ("Command", "The native `hist` command accepts a column, bins and optional bounds. Set the condition in the desktop histogram form or pass it to Python."),
    "prc/2": ("Command", "`prc` computes the response curve. The signed kick comparison and interpolation of the next spike require the calculation in the Python tab."),
    "echo/1": ("Python", "These calls reproduce the calculation. Action echo records changes in a live desktop session."),
    "script/1": ("Python", "This is the saved script. Recording desktop actions as a script requires a running desktop session."),
    "serve/1": ("Python", "This client requires the running desktop and its local server."),
    "erase/1": ("Python", "Python keeps its own trajectory and equilibrium objects. Clearing the app's phase portrait operates on the desktop."),
    "fit/1": ("Python", "The calculation reads the trajectory bounds. The desktop Fit action also changes its plot views."),
    "kinescope-clear/1": ("Python", "This closes Matplotlib figures. Clearing the desktop's Kinescope buffer requires the running desktop."),
    "python/1": ("Python", "This reports the interpreter running this code. The desktop's interpreter can differ from a notebook's."),
}

DESKTOP = {
    "auto-from/3": "Choose **File > New model**, apply the pitchfork source above, then follow steady states in `r` in **Bifurcation**.",
    "dirfield/2": "View the arrows in **Phase Plane**. They have equal display length. Use the Python tab to inspect unscaled components at the stated points.",
    "eq/2": "In Morris–Lecar, run from the original initial values and read the last voltage in **Data**. Press **Equilibrium** from the original initial values.",
    "export/2": "Find **All equilibria** in the displayed phase-plane box. Enter the export command in the command window to write the equilibria table.",
    "fitdata/2": "Use the preceding example's `data.csv`. Reset `gca=1`, `gk=2` and `W=0.1`. In **Fit to data**, select variables V,W, columns 2,3 and parameter W.",
    "hfun/2": "Apply the `hopf` set and set `iapp=0.3`. In **H function**, supply `V'-V` and `0` for the two coupling terms.",
    "hist/2": "In **Histogram**, select V, set 10 bins and enter the condition `W>0.2` for the stored firing run.",
    "ic-read/2": "Save the displayed line as `rest.txt`. Read it through the initial-condition file action. Inspect V and W in **Workspace**.",
    "isochrons/1": "Store the full period and adjoint as in the [phase tutorial](../learn/phase.md). In **Isochrons**, compute 8 phase levels of length 0.5.",
    "phase/1": "Store the full period and adjoint as in the [phase tutorial](../learn/phase.md). In **Phase of a point**, enter 0.7 and 0.5.",
    "phase_compare/1": "Prepare the single clock's cycle and adjoint. In **Synchronization comparison**, select the downloaded coupled clocks, LAG and the two radius columns. Use the coupling and detuning shown below.",
    "prc/2": "Compute the first neuron's phase response at `iapp=0.1`. The peak identifies the kick phase. The Python tab repeats the two perturbed trajectories and interpolates their next spikes.",
    "quit/1": "The example is a batch script. In the interactive desktop **File > Quit** closes the application.",
    "spectrum/2": "Reuse the firing run in the preceding example. Open **Spectrum** for V with the default 512-point window.",
    "toolbox/1": "Install the oscillator-returns toolbox, open the downloadable oscillator and run it. Under **Installed toolboxes** select oscillator-returns, X, level 0 and ascending crossings.",
}

CLOCK = """import math
import xpplab as xs

m = xs.load("sync_clock.ode")
period = math.tau / m.get("w")
m.run(total=period, dt=period/600)
m.adjoint()
"""
PYTHON = {
    "eq/2": """sol = m.run()
print(sol["V"][-1], e["V"], low["V"])""",
    "export/2": """found = m.find_equilibria(box={"V": (-0.6, 1.2), "W": (-0.25, 1.2)})
found.to_csv("eq.csv")""",
    "isochrons/1": CLOCK + """curves = m.isochrons(count=8, length=0.5)
print(curves.floquet_multiplier)""",
    "phase/1": CLOCK + """phase, elapsed = m.asymptotic_phase([0.7, 0.5])
print(phase, elapsed)""",
    "phase_compare/1": CLOCK + """reduced = m.phase_model({"X": "X'-X", "Y": "Y'-Y"})
with xs.load("coupled-clocks.ode") as pair:
    full = pair.run()
result = m.phase_comparison(reduced, full, strength=0.015, detuning=0.018/math.tau,
                            amplitudes=("RADIUS1", "RADIUS2"))
result.to_csv("comparison.csv")""",
    "prc/2": """import numpy as np

m.set(iapp=0.1)
response = m.phase_response()
orbit = m.last_run()
i = np.argmax(response["V"])

def next_peak(kick):
    sol = m.run(V=float(orbit["V"][i]) + kick, W=float(orbit["W"][i]),
                total=2 * response.period)
    v = sol["V"]
    j = np.flatnonzero((v[1:-1] > v[:-2]) & (v[1:-1] >= v[2:]) & (v[1:-1] > 0.1))[0] + 1
    a, b, c = v[j-1:j+2]
    return sol.t[j] + 0.5 * (a-c)/(a-2*b+c) * (sol.t[1]-sol.t[0])

t0 = next_peak(0)
print(0.001 * response["V"][i], t0 - next_peak(0.001), next_peak(-0.001) - t0)""",
}
