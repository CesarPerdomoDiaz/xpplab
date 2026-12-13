# Simulation

## Running

`Model.run()` integrates from the current initial values, exactly as
XPPAUT's batch mode (`xppaut -silent`) does, and returns a `Trajectory`.
Keyword arguments are applied with `set()` first:

```python
sol = m.run(total=500, dt=0.01, meth="5dp")
```

A `Trajectory` holds time (`sol.t`) and every output column: the state
variables, then the auxiliary quantities declared with `aux`.

| Method | Result |
|---|---|
| `sol["V"]` | one column as a NumPy array |
| `sol.columns` | the column names |
| `sol.to_numpy()` | all columns, one row per output time |
| `sol.to_pandas()` | a DataFrame indexed by time |
| `sol.save("out.dat")` | XPPAUT's `output.dat` text format |
| `sol.plot("V", "W")` | a matplotlib plot against time |
| `sol.plot("W", x="V")` | one column against another |

The values are XPPAUT's stored data (single precision), the same numbers
XPPAUT writes to `output.dat`.

### Continuing a run, and saving it

`m.continue_run(sol, 50)` is XPPAUT's Continue: it integrates 50 more time
units from where `sol` ended and returns `sol` with the new points
appended, leaving the initial conditions as they were. `m.last_run()` is
the engine's most recent run, such as the one period of the limit cycle
that `m.phase_response()` leaves behind.

### Initial conditions

```python
m.ics["V"] = -0.3                       # one value (m.initial_conditions)
m.ic_last()                             # from the end of the last run (I L)
m.ic_last(shift=True)                   # and T0 from its end time (I S)
m.write_ics("ics.dat")                  # one per line, exactly
m.read_ics("ics.dat")                   # one number per variable (I F)
m.ic_formula("V", "vk + 0.1")           # a formula, evaluated by XPPAUT
m.ic_formula("u[0..199]", "0.8*exp(-([j]-100)^2/50)")   # [j]: the index
```

`read_ics` takes the first numbers in a text file, in the order of
`m.variables`; a file with too few raises `EngineError` and changes
nothing. `ic_formula` is XPPAUT's *Initial conds > formUla*: the formula
may use the parameters and the model's functions, and a numbered range of
variables gets one value per index.

`sol.to_csv("run.csv")` writes a run with a header and every number exact;
`Table` results and bifurcation diagrams (`m.auto.diagram.to_csv(...)`)
have the same method. The files match the desktop app's CSV exports.

`sol.to_mat("run.mat")` writes the same data as a MATLAB file that `load`
reads with no toolbox: `t`, one column per variable and aux quantity, and the
struct `params` with the parameter values of the run. `Table` results,
`RunList`, equilibrium lists, root loci and bifurcation diagrams have
`to_mat` too (a diagram leaves out its text columns). `Table(..., params={...})`
adds a `params` struct. The writer is in the engine, so the desktop app's
`export FILE.mat` writes the same bytes and SciPy is not needed. How names
are changed to valid MATLAB names is in the manual, under
[MATLAB `.mat` files](../manual/commands.md#matlab-mat-files).

## Integrators

`meth=` takes XPPAUT's names or friendlier aliases:

| XPPAUT name | Alias | Kind |
|---|---|---|
| `rungekutta` | `rk4` | fixed-step RK4 |
| `5dp` | `dopri5`, `dormand-prince` | adaptive Dormand-Prince 5 |
| `83dp` | `dopri8`, `dopri853` | adaptive Dormand-Prince 8 |
| `stiff` | | adaptive stiff Rosenbrock |
| `cvode` | | CVODE |
| `2rb` | `rosenbrock` | Rosenbrock 2(3) |
| `euler`, `modeuler`, `backeul` | `backward-euler` | for noise |
| `gear`, `adams`, `qualrk`, `volterra`, `ymp` | `symplectic` | |
| `discrete` | `map` | maps |

`xs.METHODS` lists them all.

## Options

Any option an ODE file's `@` line accepts can be set from Python:

```python
m.set(total=200, dt=0.05, trans=50, bound=1e6, nout=10, tol=1e-8)
m.options          # a snapshot: {'TOTAL': 200.0, 'DT': 0.05, 'METH': ...}
m.get("total")
```

In delay equations, `ddehist=1` selects the XPPAUT 8.4.2 stage-relative
cubic interpolation for a forward fixed-step Euler, modified Euler, RK4
or Volterra run without events. Use `m.run(ddehist=1, dt=.05)` or put
`@ ddehist=1` in the model. The default `ddehist=0` preserves XPPAUT 8.0
trajectories. The stage-aware solver samples the initial history on a
uniform grid that extends beyond the maximum lag to supply its four-point
stencil. History formulas must be defined there. Use a single run covering
the whole requested interval. A stored endpoint alone cannot recover the
history needed to continue. [Delay comparison and refinement](../development/upstream-qualification.md#delayed-history)

## Parameter sweeps

```python
runs = m.sweep("I", [0.1, 0.2, 0.3])          # a list of Trajectory
amp = m.sweep("I", np.linspace(0, 2, 100),    # an array: a brute-force
              measure=lambda s: np.ptp(s["V"][len(s)//2:]),
              total=400)                      # bifurcation diagram
```

The parameter is restored after the sweep.

Two parameters move together when `sweep` gets a pair of names and a list
of pairs, or over every combination with `sweep_grid` (XPPAUT's 2par
range):

```python
peak = lambda s: s["V"][len(s) // 2:].max()
line = m.sweep(("I", "gk"), [(0.1, 1.0), (0.2, 1.5)], measure=peak)
grid = m.sweep_grid("I", np.linspace(0, 2, 40),     # across
                    "gk", np.linspace(1, 3, 20),    # up
                    measure=peak)                   # shape (20, 40)
xs.Table.from_grid("I", np.linspace(0, 2, 40), "gk", np.linspace(1, 3, 20),
                   {"peak": grid}).to_csv("grid.csv")
```

Row `j` of the grid holds the runs at the second parameter's `j`-th value.
A measure that returns several numbers adds a last axis. Without a
measure, `sweep_grid` returns the trajectories as a list of rows.
`continue_runs=True` starts each run where the previous one ended, going
through the grid row by row. Both parameters are restored afterwards.

## Reopen a grid study

How does a change of frequency affect the period of a harmonic oscillator?
Vary the angular frequency along the rows and the initial displacement
between rows. The oscillator at rest has no measurable period.

```python
from xpplab.studies import run_grid, read_grid

source = """par w=1
x'=y
y'=-w*w*x
init x=1,y=0
@ total=32,dt=.01,meth=rungekutta
done
"""
study = run_grid(source, ("w", 1, 2, 5), ("X", 0, 1, 3), "X",
                 measure="period", workdir="oscillator")
print(study.status)
study.plot().figure.savefig("periods.png", bbox_inches="tight")
```

The two moving rows should agree with $2\pi/w$. The first row is
`unresolved`. The estimator needs three upward midrange crossings and
checks the spread of up to five consecutive periods. A finite observation
window cannot establish asymptotic periodicity. Shorten the integration
step and repeat before interpreting changes near a transition.

The directory holds a CSV and a versioned JSON study. Pass the JSON
filename to `read_grid` to reconstruct the map without executing any code
from the file. The same file is available from the
[two-axis tool](../agents.md#explore-two-parameters). `study.record`
includes the axes, initial state, parameters, solver options, software
versions, diagnostics and measured prefix. `study.source` contains the
original model bytes with a checked SHA-256 digest. Archive any external
tables and includes separately. The study does not capture random stream
state. The model source may contain private comments, so inspect it
before sharing.

The grid has at most 400 trials. A failure stops the sweep. The first
failed cell and subsequent unrun cells have separate hatch patterns.
All missing measurements remain NaN in `study.values`. The plot uses
one tile per grid index with the requested coordinate labels in the
original order, including for descending axes.

## Many initial values, and how each run ended

```python
inf = float("inf")
starts = m.sample_initial(100, {"x": (0, 1.5), "v": (-0.4, 0.4)},
                          require={"energy": (0, inf)}, seed=1)
runs = m.run_many(starts)      # one Trajectory per start, in order
runs.counts()                  # {0: 52, 1: 46, 3: 2}
runs.plot("v", "x", colors={0: "green", 1: "red", 3: "gray"})
```

`sample_initial` draws states uniformly in a box. `require` keeps only the
draws where some output columns, variables or `aux` quantities, lie in a
range: here the states with a positive auxiliary `energy`. The random
numbers come from a seeded generator that the desktop app uses too, so a
seed gives the same states in both.

A model can stop a run with a global flag, such as
`global -1 x {arret=1}` (stop when `x` crosses zero going down). The
flags are listed by `m.flags`, as `(condition, sign)`, and each
trajectory's `event` is the number of the flag that stopped it, counted
from 1, or 0 when it ran to the end. `runs.counts()` and `runs.events`
collect them.

`m.evaluate(state)` gives every output column, `aux` quantities
included, at one state, without a run:

```python
m.evaluate({"x": 1.0, "v": 0})["energy"]
```

## Interactive sliders in Jupyter

```python
m.interact("I", "eps")          # sliders around the current values
m.interact(I=(0, 2), y="V")     # explicit range, plot only V
```

This needs `ipywidgets` and `matplotlib`.

## Errors

A model with a mistake raises `xs.EngineError`. The message quotes
XPPAUT's parser, and `err.log` holds everything the engine printed:

```python
try:
    xs.load("broken.ode")
except xs.EngineError as err:
    print(err)        # could not load broken.ode: Y is a duplicate name
```

## Comparing solutions under refinement

The development module `xpplab.verification` runs each settings dictionary on a
fresh copy of a model. Each returned trajectory carries the engine's completion
diagnostics, including any retained samples from a failed integration. The
following compares the reduced Hodgkin–Huxley voltage on a common output grid.

```python
import numpy as np
import xpplab as xs
from xpplab.verification import refinement_runs, sampled_difference

runs = refinement_runs(xs.example("hhred.ode"), {
    "coarse": {"meth": "rungekutta", "dt": 0.0025, "nout": 100},
    "fine": {"meth": "rungekutta", "dt": 0.00125, "nout": 200},
})
change = sampled_difference(runs["coarse"], runs["fine"], "V", np.arange(161) / 4)
print(np.max(abs(change)))  # about 0.0042 voltage units in the Windows reference
```

Each requested time must occur once in each completed trajectory, at the
engine's single-precision storage resolution. The result retains the units
and sign of the selected column. Compare reset times and states separately for
hybrid systems. For late sensitive dynamics, choose a physical observable and
specify its averaging interval. The [worked convergence study](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/numerical-convergence)
shows both choices.
