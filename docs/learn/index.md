# Learn by example

Follow one spring from motion to measurement. [Discover](discover.md)
lets you play and pause the motion. In [Learn](course.md#module-4),
predict whether the spring crosses the center. In [Research](research.md),
compare the simulated motion with the exact solution and save a reproducible study.

- <span class="xl-availability">Browser</span> [Explore numerical methods](methods.md) without installing anything.
- <span class="xl-availability">Development desktop and Python</span> [Compare and share runs](projects.md) with the model and inputs intact.

These pages teach the mathematics of dynamical systems through models from
several fields. Each page opens with the theory it needs, then works through
examples: a model you can save and run, what to expect and why, the Python
that reproduces it, and exercises with worked solutions. They are meant for
a course, or for self-study with the desktop app open beside the text.

## First investigation { #first-investigation }

1. [Predict whether a fish population will recover](explore.md#experiment).
   Keep the initial population at 0.30 and try quotas of 0.20, 0.21 and
   0.22. Which changes the sign of the initial growth rate?
2. [Run the same model in XPP Lab](explore.md#check-the-time-series-in-xpp-lab).
   Record the population at $t=10$. Use the exported CSV to check your
   reading of the graph.
3. [Trace both equilibria with AUTO](explore.md#trace-the-branches-with-auto).
   Why can a quota below 0.25 still lead to collapse? Explain the role
   of the initial population using the lower branch.

## Two more interactive investigations { #investigations }

- [When does a spring stop oscillating?](damping.md) Follow the same
  instant in the phase plane and on the time trace. Change the initial
  velocity in XPP Lab to test your explanation.
- [Which equilibrium will you reach?](pitchfork.md) Start on opposite
  sides of a basin boundary. Compare the long-term prediction with the
  two CSV files and check what happens at the bifurcation.

## Choose a learning path

Follow the [video course](video-course.md) or choose a single experiment
from the [Video Library](../videos.md). Start with the [Lorenz attractor](lorenz.md)
and compare two flows that begin almost together.

The [downloadable cobweb notebook](../gallery/notebooks/05_map_cobweb.ipynb){ download="05_map_cobweb.ipynb" }
is a 30-minute lab on fixed points and two-cycles. It creates its own
desktop model and CSVs, plots the actual map iterates and includes instructor checks.

The [numerical convergence lab](numerical-convergence.md) asks you to choose an
integration step for a spring oscillator, measure its observed order, and explain an
early solver stop using the exact solution and the recorded diagnostics.

To begin in a browser, [build a first model](first-model.md) and run it in
the [simulation lab](../lab/index.md). Inspect the
[oscillator direction field](../lab/index.md?lesson=direction-field) to
predict the direction and size of an orbit before you trace it. Compare the
[branches of a saddle](../lab/index.md#saddle) in a flow and a map. Use the
[bifurcation lab](../lab/continuation.md) to follow equilibria as a parameter
changes. The [classroom sequence](#classroom-sequence) connects simulation,
phase planes and continuation through one neuron model.

The theory follows established textbooks and cites them by chapter and
section, so that every page can be read next to a book that treats the
subject in full:

- mechanics and the kite: Sanz Recio and Sánchez Arriaga, *Mecánica
  analítica: lagrangiana, hamiltoniana y sistemas dinámicos* (McGraw-Hill,
  2019), whose chapters 8 to 10 on dynamical systems are also the general
  theory the other pages refer to, and which follows the kite from its
  first chapter to its last;
- neuroscience: Izhikevich, *Dynamical Systems in Neuroscience* (MIT Press,
  2007);
- ecology: Murray, *Mathematical Biology I* (Springer, 2002), and Strogatz,
  *Nonlinear Dynamics and Chaos* (CRC Press, 2024);
- chemistry: Epstein and Pojman, *An Introduction to Nonlinear Chemical
  Dynamics* (Oxford University Press, 1998), with Murray, Keener and Sneyd,
  and Atkins for the kinetics.

- control: Åström and Murray, *Feedback Systems* (Princeton University
  Press, 2021).

The full references are at the end of each page.

| Page | Models | What you learn |
|------|--------|----------------|
| [Build a first model](first-model.md) | logistic growth | write an equation, edit parameters and check the numerical result |
| [One-dimensional maps](cobweb.md) | logistic map | use a cobweb to relate fixed-point slopes to convergence and a two-cycle |
| [Build a nonlinear pendulum](pendulum-builder.md) | damped pendulum | build two coupled equations, find visible equilibria and export a phase portrait |
| [Neuroscience](neuroscience.md) | passive membrane, theta neuron, FitzHugh-Nagumo | equilibria and eigenvalues, excitability, saddle-node and Hopf onset of firing, relaxation oscillations |
| [Ecology](ecology.md) | harvested population, Lotka-Volterra, Rosenzweig-MacArthur, competition | tipping points and hysteresis, conserved quantities, the paradox of enrichment, basins of attraction |
| [Epidemiology](epidemics.md) | SIR with demographic turnover | invasion threshold, equilibria and transcritical bifurcation |
| [Chemistry](chemistry.md) | consecutive reactions, Michaelis-Menten, Schlögl, Brusselator | exact solutions as tests, time scales and stiffness, bistability, chemical oscillators |
| [Aerospace: a kite on a tether](kite.md) | single-line kite, from the Lagrangian to the lab | fold and subcritical Hopf, unstable orbits and Floquet multipliers, tether tension, invariant manifolds, which flights survive, scaling of the minimum wind, figures for a report |
| [Control](control.md) | inverted pendulum, unstable reactor | linearisation, controllability, pole placement, LQR, the closed loop on the nonlinear model |
| [Phase and synchronization](phase.md) | clocks with and without shear | asymptotic phase, isochrons, phase response and locks of a coupled pair |
| [Gene circuits](genes.md) | a toggle switch and a repressilator | two attractors, hysteresis, a Hopf bifurcation and a periodic branch |
| [Mechanics](mechanics.md) | pendulum, pendulum on a rotating hoop, pendulum with a vibrating support, van der Pol, forced pendulum | energy and Lagrange's theorem, pitchfork and Hopf bifurcations, averaging, parametric resonance, period doubling and chaos |

## How a page works

Every model is an `.ode` file shown in a code block. The first line is a
comment with the file name:

```ode
# fhn.ode
v' = v - v^3/3 - w + I
...
```

Save it under that name in the folder where you work. You can open it in
the desktop app (**Open** in the toolbar, or **File > Open...**), or load it in Python:

```python
import xpplab as xs

m = xs.load("fhn.ode")
```

The Python snippets of a page run one after the other in a single script,
so a name defined in an early snippet (`m`, `eq`, `d`) is available in the
later ones. The numbers in the comments (`# 0.3313`) are what the code printed when
the pages were written. The test suite runs every snippet, and checks the
numbers that the text and the solutions quote, so the pages stay correct as
the software changes.

The exercises are for you to do. Their solutions are folded below them:
open one only after you tried.

## Classroom sequence

Use the same Morris–Lecar model through three exercises so students can
connect trajectories, equilibria and bifurcations.

1. **Simulation.** Follow [Rest and firing](../manual/neuron-tutorial.md#1-simulate-rest-and-firing)
   with the `hopf` parameter set. Record a time series at applied current
   0.1 (rest) and 0.3 (sustained firing). Write down the integration settings.
2. **Phase plane.** Use the [nullclines](../manual/neuron-tutorial.md#2-the-phase-plane-and-the-nullclines)
   to locate equilibria. Predict stability and test
   the prediction with trajectories from two nearby initial points.
3. **Continuation.** Use the [AUTO guide](../manual/auto.md) to follow the
   steady states in applied current, then continue periodic orbits from
   a Hopf point. Annotate one figure to connect the two runs from exercise
   1 with the steady-state and periodic branches.

For assessment, collect the `.ode` file, the annotated figure and the
[saved Python session](../reference/script.md). Have students replay the
session and explain the observed stability in a few sentences.

## What you need

- The Python package (`pip install "xpplab[all]"`), which brings NumPy,
  matplotlib and pandas, or the [desktop app](../install.md). Install and
  Python quick start: [Python quick start](../python/quickstart.md).
- A little calculus and linear algebra: derivatives, and eigenvalues of a
  2 by 2 matrix. Everything else is explained when it is first used.

## Notebooks

If you prefer to work in Jupyter, the repository's `notebooks/` folder has
guided notebooks on first steps, bifurcations, control, and phase
synchronization. Open them with `pip install "xpplab[all]" jupyterlab`
and `jupyter lab notebooks/`. See the
[Python quick start](../python/quickstart.md#notebooks).

Work through [first steps](files/01_first_steps.ipynb){ download="01_first_steps.ipynb" },
[bifurcations](files/02_bifurcations.ipynb){ download="02_bifurcations.ipynb" }
and [control](files/03_control.ipynb){ download="03_control.ipynb" }
on the same Morris–Lecar model. Try the
[phase notebook](files/04_phase.ipynb){ download="04_phase.ipynb" }
to study synchronization in two coupled oscillators.

In *First steps*, the first `m.phase_plane()` may report
`IK out of bounds` at a negative time. To draw the stable manifold of a
saddle, XPP Lab traces two branches backward in time. One branch stops
when the potassium current `IK` crosses the numerical bound. Check each
forward simulation by evaluating `(float(sol.t[-1]), sol.failure)` just
after `sol = m.run(...)`. Expect `(100.0, None)` for the first run and
`(300.0, None)` for the second.

## Where to look things up

- [The .ode file format](../manual/odefile.md): every statement a model can
  contain.
- [Numerical methods](../manual/numerics.md): the integrators and when to
  choose each.
- [Bifurcation analysis with AUTO](../manual/auto.md): the point types and
  what each continuation does.
- [Python API reference](../python/reference.md).
- [Gallery](../gallery/index.md): classic models, from the Lorenz
  attractor to the heat equation, each with its figure and its equations.
  The example models that come with XPPAUT have
  [their own page](../gallery/xppaut.md).
