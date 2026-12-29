# Simulation


## Solver and model names

A parameter or initial condition can share an option name. For
`par dt=2` and `x'=dt`, use `m.set(dt=3)` to set the slope and
`m.set_options(dt=.0625, nout=1)` to sample the trajectory every
sixteenth of a time unit. Read them back with `m.get("dt")` and
`m.get_option("dt")`. The distinction requires C engine API 36.
`m.options` snapshots the numerical controls independently.
`m.set_options(**snapshot)` applies a method before a step or stride
so that XPPAUT's method defaults cannot silently replace them.

`m.run(**values)` keeps the usual model-first interpretation.
Control design, sensitivity, continuation and period searches use the
dedicated solver settings internally. For low-level Python examples
see [set](../reference/set.md) and [get](../reference/get.md).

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

## Revisit a parameter

When a parameter comes back to the same value, does the model return
to the same state? Keep the order of visits and compare the two legs
of a path. This example carries the end state from one trial into the
next and pauses partway through the experiment.

```python
from xpplab.sweeps import run_sweep, read_sweep

model = """par a=0
x'=a+x-x^3
init x=-1.25
@ total=80,dt=.03125,nout=4
done
"""
part = run_sweep(model, "a", [-.5, -.25, 0, .25, .5], "X",
                 continue_runs=True, round_trip=True, max_trials=4)
assert part.stop == "budget" and part.counts["unrun"] == 5
study = read_sweep(part.path).resume()
assert study.record["verified"] == 4 and study.counts["measured"] == 9
print(study.coordinates, study.legs)
print(study.values, study.return_gaps)
assert study.return_gaps[2] == 2.
assert study.compare(study.replay())["same_results"]
```

The first leg visits five coordinates. The return leg visits the
first four in reverse order. The shared turnaround at $a=0.5$ appears
only once. `return_gaps` lists return minus outbound in the order of
the **first** leg. Here the visit at $a=0$ ends near $-1$ on the way
up and near $+1$ on the way down. Run the same code with
`continue_runs=False` to reset the initial conditions for every trial.
Then all four paired differences vanish.

Each step runs for a finite duration. The equation $x'=a-x$ also shows
a loop with short runs, even though its only equilibrium $x=a$ attracts
every solution. Test longer durations, smaller integration steps and
finer parameter spacing before interpreting a gap. The executable study in
`examples/studies/ordered-sweep/` derives both controls and checks
them independently.

### What the archive preserves

- Supply one model parameter and up to 400 ordered visits, counting
  both legs. A round trip requires strictly increasing or decreasing
  input. Without it, an explicit sequence can repeat values arbitrarily.
- The model must be a trusted, self-contained deterministic C ODE or
  map with numerical initial values. Delay or Volterra memory, random
  inputs, events and section outputs are outside this workflow.
  In model text XPPAUT selects section output with `@ poimap=section`.
  The numeric string in `@ poimap=1` leaves section output off. Check
  the effective option in `study.record["settings"]["options"]["POIMAP"]`
  when inspecting an unexpected run.
- With `continue_runs=True` the next trial starts from the solver's
  full binary64 end state. Each trial starts its clock at `T0`, even
  with explicit time dependence. Printed and stored observations use
  XPPAUT's binary32 history and may differ from the carried state.
- For `measure` choose `final`, `min`, `max`, `peak_to_peak` or `period`.
  The transient is elapsed time from the first stored point. A missing
  period is `unresolved`. An integration or measurement failure ends the
  path, with its diagnostics retained. In particular a requested duration
  of 1, step 1/8 and `NOUT=3` can integrate to 9/8. This mismatch stops
  the path before the wrong endpoint can propagate to another visit.
- The JSON file is sufficient to reopen a study. Its CSV lists all
  requested visits. Empty measurements have explicit statuses, and the
  return row carries its signed difference only when both visits were
  measured. `study.to_csv()` returns the same text without writing a file.
- A progress callback receives one `SweepProgress` per attempt. A
  cancellation predicate runs before each trial. A later `resume()`
  first recomputes all prior visits in order on the same engine, XPP Lab
  and NumPy versions. Progress during that phase has `verifying=True`.
  New trials begin only after every prior measurement, diagnostic and
  full-precision state agrees. Verification costs grow with the prefix.
  Use substantial batches. Failed trials cannot be skipped.
- `read_sweep` and `compare` inspect data without executing the model.
  Resume and replay write separate files and execute the archived source.
  Use trusted archives. Replay checks the same stop reason and results.
  Compare `changed_software` and `changed_settings` when evaluating a rerun.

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

Each new measurement must have a successful trial diagnostic with the
recorded controls, a valid output coordinate, samples and finite times.
The final stored time can differ from the requested end. A period needs
strictly ordered timestamps. Repeated timestamps can arise at large
origins with small steps because XPPAUT stores times in binary32. Such
a period is unresolved. A malformed new checkpoint cannot replace an
earlier valid one. Inspect older files without per-run diagnostics
cautiously.

### Pause, recover and verify

To work in batches, set `max_trials`. A callback can record progress or
signal cancellation between trials. Here we pause after entering the
second row and resume using only the JSON file.

```python
events = []
part = run_grid(source, ("w", 1, 2, 5), ("X", 0, 1, 3), "X",
                measure="period", workdir="oscillator",
                progress=events.append, cancelled=lambda: len(events) == 7,
                checkpoint_every=2)
assert (part.stop, part.completed) == ("cancelled", 7)
assert part.status[0].tolist() == ["unresolved"] * 5
assert events[-1].index == 7 and events[-1].path == part.path

saved = read_grid(part.path)
next_part = saved.resume(max_trials=3)
assert (next_part.stop, next_part.completed) == ("budget", 10)
final = next_part.resume()
report = final.compare(study)
assert report["same_results"] and report["measured_pairs"] == 10
assert report["coverage"][0]["unresolved"] == 5
verified = final.replay()
assert final.compare(verified)["same_results"]

from xpplab.studies import compare_cells
changes = compare_cells(saved, final)
assert changes.rows[0][-2] == "no_pair"   # zero amplitude in both runs
assert changes.rows[7][-2] == "status_changed"
print(changes.to_csv().splitlines()[8])
```

Compare two checked archives in their original row and column order.
Both axes must match, even when coordinates occur more than once.
The CSV reports B minus A for two measured values. A blank value can
mean a missing measurement, a changed status or a categorical label.
Read the relation and both statuses before interpreting the difference.
For two basin maps, labels can be compared only with identical ordered
sink coordinates. The [desktop viewer](../reference/study.md) uses the
same rows and the same checks.

Each progress event has the attempted cell's one-based index, total,
zero-based row and column, coordinates, status and value. The checkpoint
path is stable during a run. The file is atomically replaced every 20
completed trials by default and when the run stops. A process interruption
can lose work since the last replacement. A callback exception saves the
latest completed prefix before propagating. Look for `stop="checkpoint"`
when reopening an interrupted run. Wait for the original process to stop
before resuming if you want to avoid duplicate work.

A resume writes a new JSON file in the same directory by default and
preserves the original. It runs only the missing suffix and refuses a
solver failure. Examine `record["failed_trial"]` and begin a new study
with revised inputs if appropriate. Fresh runs and MCP resume and replay
actions also export a CSV. A Python resume or replay returns the new
`GridStudy` directly. Use `workdir` to choose its destination.

Only use `resume` and `replay` with model source you trust. Both load the
archived bytes into a fresh C engine. Automatic recovery accepts a
conservative subset of deterministic, self-contained ODEs and maps
with independent trials and literal initial values. It rejects external
files, delay histories, random draws, state-changing events and ambiguous
syntax. A serial result from an unsupported model can still be inspected,
plotted and compared. The study retains the original SHA-256 model
digest and adds a digest of the complete record. These checks detect
accidental changes. They cannot establish who created a file.

Resuming also requires the same engine binary, API, XPP Lab and NumPy
versions and the same effective settings. Earlier studies with no record
digest remain readable. Replay repeats the saved prefix, including the
first failed trial where present. It raises a mismatch with the new file
path if any measured value, cell status, solver diagnostic or failure
differs. Compare studies only on matching axes, variable, measure and
transient. Check `same_source`, `changed_settings` and `changed_software`
alongside `same_results`. The maximum absolute difference uses paired
measurements alone. It is `None` if there are no pairs.

### Parallel trials

For expensive independent simulations, test `workers=2` on your own
model. One is the default and eight is the upper limit. Each worker
starts a private C engine in a newly spawned process and verifies the
source settings and binary. The same source restrictions apply as for
resuming. Process startup and independent engine loads can dominate a
short study. Run the
[analytical timing example](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/recoverable-grid)
to compare both costs on your computer.

Run parallel code from an importable Python script. Guard the entry
point so a worker can import the script without starting another pool.

```python
from xpplab.studies import run_grid

if __name__ == "__main__":
    oscillator = "par w=1\nx'=y\ny'=-w*w*x\ninit x=1\n@ total=32,dt=.01\ndone\n"
    result = run_grid(oscillator, ("w", 1, 2, 5), ("X", 0, 1, 3), "X",
                      measure="period", workers=2)
    assert result.compare(result.replay())["same_results"]
```

Only the parent writes the archive, invokes callbacks and accepts
results, always in row order. It queues at most one outstanding trial
per worker. After cancellation or a failure it discards later results
and waits for active calls to finish. A cell marked `unrun` has no
accepted outcome, even if a worker started it. A resume computes that
cell again. The `execution` record gives the process limit for this
batch, the number restored, the number submitted and the number
accepted. The last count includes the first failed attempt. Subtract
accepted from submitted to count outstanding or discarded work. The
serial `replay()` independently checks the accepted prefix, regardless
of which process ran each trial.

## Recover a study from the command line

After a job stops, inspect its directory or a single JSON file. For
example, list the records in the oscillator directory above and then
substitute one of their paths for `saved.json`.

```sh
python -m xpplab.recover oscillator
python -m xpplab.recover saved.json
```

Inspection reads data only. It checks the source, record digest and
study-specific evidence without loading an engine, running a model or
following file references in the archive. `fingerprint` identifies
the canonical record. Only the source digest is available for legacy
grids marked `legacy_source_only`. A digest cannot establish authorship.
CSV tables, desktop sessions, example bundles named `record.json` and
the earlier MCP `xpplab-estimate-v1` summaries use different formats.

| Format | Names found in a directory | One unit in `stored` |
| --- | --- | --- |
| `xpplab.sweep-grid/1` | `*-sweep_grid-*.json` | Independent trial |
| `xpplab.sweep-path/1` | `sweep-path-*.json` | Ordered visit |
| `xpplab.equilibrium-basins/1` | `basins-*.json` | [Whole basin stage](analysis.md#finite-time-attraction-basins) |
| `xpplab.basin-returns/1` | `basin-returns-*.json` | [Eligible return cell](analysis.md#return-visits-to-a-section) |
| `xpplab.equilibria/1` | `equilibria-*.json` | [Newton attempt or distinct Monte Carlo candidate](analysis.md#save-and-verify-an-equilibrium-search) |
| `xpplab.calibration/1` | `calibration-*.json` | [Optimizer start](analysis.md#calibration-checkpoints) |

Select a renamed file directly. The command accepts regular UTF-8 JSON
files up to 16 MiB. It examines one directory level, up to 2,048 entries,
128 matching names and 64 MiB total. It skips unrelated names and refuses
links and special files. Check `truncated` and the individual `records`
before relying on a listing. A truncated listing can omit valid records.

`stored.completed` counts saved units. `counts` distinguishes measurements,
unresolved outcomes, failures and unrun work in the study's own terms.
Equilibrium searches are complete. They record either every named
Newton start or only the distinct candidates returned by the Monte
Carlo routine. The `root` unit includes unresolved candidates.
Check `candidate_note`, `coverage` and `replay_issue`. A missing
per-start count is `null`.
A basin stage can contain several hundred cells. Return studies exclude
cells already classified by the basin experiment. Calibration counts
include failed as well as converged starts. Check `fit_available` and
`resolved_rank` before interpreting a completed assessment. `stored.restored` is
`null` when the file lacks the history of the previous batch.

A `checkpoint` can belong to a live job. Check that the job has stopped
before resuming. Work completed in memory since the last replacement is
unknown (`stored.unrecorded` is `null`). For a grid or ordered path, pass
`--observed 5` if the progress log from that same job confirms completion
through trial five. With three saved trials, `stored.observed_not_saved`
is two. Those two trials will run again. On a parallel grid,
`submitted_without_outcome` counts queued or discarded work at the
snapshot. It cannot tell how many workers finished later.

`actions` lists candidates for resume and replay. Only a checked,
unfinished study can resume. A trusted action still checks the model and
runtime. Resuming requires identical software, engine binary and inputs.
An ordered path rechecks every earlier visit before adding any. A
calibration keeps completed starts and repeats an interrupted optimization
from its initial guess. Resuming a calibration requires the same SciPy
version as well. A replay
repeats the recorded work including any failure. A reproduced failure
still has `stop="failed"` and a nonzero exit code.

Run either of these commands **only if you trust the model**. Both
execute the archived source through the same public Python APIs.

```sh
python -m xpplab.recover --resume saved.json --trust-model --limit 2
python -m xpplab.recover --replay saved.json --trust-model --output checks
```

Add `--expect` followed by the inspected 64-digit hexadecimal fingerprint
to refuse a changed selection. `--limit` bounds additional work on resume,
from 1 to 400 units, or 1 to 3 stages for basins. Each action writes to a
fresh directory beside the input or under `--output`. The original stays
intact. A start event on standard error identifies the directory in case
of interruption. Inspect that directory for its last checkpoint.

Standard output is one JSON report. After execution, compare `original`
and `result`. The top-level `restored` counts units taken from the input.
`comparison.same_results` normally changes to `false` when a resume adds
results. A successful replay requires agreement.

| Exit code | Meaning |
| --- | --- |
| 0 | Inspection or action succeeded. Check `stop` and `counts` for unfinished or unresolved results. |
| 1 | Unrecoverable outcome, no targets, refused resume or disagreement on replay. |
| 2 | Invalid arguments or missing trust flag. |
| 3 | Unsupported, unavailable, invalid or over-limit input. |
| 4 | Changed selection or execution error. |
| 130 | Interrupted. |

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
