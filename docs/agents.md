# Coding agents

Many researchers now run their analyses through a coding agent such as
Claude Code, Codex or Claude Desktop. XPP Lab can serve those agents
through the **Model Context Protocol** (MCP): the agent writes an `.ode`
file, checks it, simulates it, runs AUTO, and looks at the figures, with
XPPAUT's own numerics. Every answer the agent gets also carries the Python
code that reproduces it, so you can check and extend what it did.

The server is part of the Python package. It runs on your machine and
reads and writes only the files you point it at and its work folder.

## Install

From PyPI:

```
pip install "xpplab[mcp]"
```

Or from a clone of the repository, with `pip install ".[mcp]"` (see the
README for Windows notes). The extra adds the official MCP SDK and matplotlib to the
package. The server needs Python 3.10 or later.

Check that it starts:

```
python -m xpplab.mcp --help
```

## Connect an agent

The server speaks MCP over stdio: the agent starts `python -m xpplab.mcp`
(or the `xpplab-mcp` command) and talks to it. Use the Python that has
xpplab installed; on Windows, give its full path if `python` is not on
`PATH`.

### Claude Code

Add the server to a project:

```
claude mcp add xpplab -- python -m xpplab.mcp
```

or put this `.mcp.json` at the root of the project:

```json
{
  "mcpServers": {
    "xpplab": {
      "command": "python",
      "args": ["-m", "xpplab.mcp"]
    }
  }
}
```

XPP Lab is also a Claude Code **plugin**: the MCP server plus a skill
that teaches Claude the workflow and the usual pitfalls of AUTO. Install it
from the repository's marketplace:

```
/plugin marketplace add CesarPerdomoDiaz/xpplab
/plugin install xpplab@xpplab
```

`/mcp` in Claude Code shows whether the server is connected.

### Codex

In `~/.codex/config.toml`:

```toml
[mcp_servers.xpplab]
command = "python"
args = ["-m", "xpplab.mcp"]
```

The repository's `AGENTS.md` describes the workflow for agents that work
inside a clone.

### Claude Desktop

Claude Desktop starts servers from its own folder, so name the work folder
and the full path of Python. In `claude_desktop_config.json` (Settings >
Developer > Edit config):

```json
{
  "mcpServers": {
    "xpplab": {
      "command": "C:\\Users\\you\\AppData\\Local\\Programs\\Python\\Python312\\python.exe",
      "args": ["-m", "xpplab.mcp", "--workdir", "C:\\Users\\you\\Documents\\xpplab"]
    }
  }
}
```

Without a filesystem tool, the agent passes model text instead of paths;
the server saves it under the work folder.

## What the agent can do

| Tool | What it does |
|---|---|
| `check_model` | Loads a model and reports parse errors with the line, the expression with a caret, and a hint ("did you mean sin?"). Warns about empty values and non-finite right-hand sides. |
| `describe_model` | Variables and initial values, parameters and defaults, auxiliary columns, named sets, numerical options, AUTO settings. |
| `find_examples` | Searches the example models that ship with XPPAUT. |
| `import_sbml` | Converts a supported SBML reaction model to a new `.ode` file in the work folder. Install `xpplab[mcp,sbml]` to use it. |
| `simulate` | One integration: min, max, mean and final value of each column, what the run does in the end (steady, periodic with its period, damped, not settled), warnings, and a CSV file. |
| `ensemble` | Each call opens a fresh engine. The default CSV contains native population moments. Inspect `warnings` for unreliable values. With `checked=true` and an integer `seed`, each trial starts from the same model inputs. The CSV includes accepted and requested counts, means, sample variances and standard errors. Verify `complete` before using `csv`. A failed trial sets `csv` to null and reports `failed_trial`, `diagnostics` and separate paths for any accepted prefix (`partial_csv`) and rejected trajectory (`rejected_csv`). A stopped prefix can be biased. See [ensemble uncertainty](reference/ensemble.md#fixed-horizon-sampling-uncertainty-in-python). |
| `delay_spectrum` | Supply `instantaneous`, `lags` and `delayed` for a [linearization with constant delays](python/analysis.md#delay-equilibrium-spectra). The first 16 candidates are shown. The full CSV and replay include individual signs and the independent count of unstable modes. Check `coverage.status`, `coverage.positive_roots` and `coverage.issues` even if all returned roots have negative real parts. A missing count means unresolved. A zero count cannot certify stability. |
| `saddle_manifolds` | [Trace a saddle](#trace-a-saddle) from a named guess. Inspect each branch's termination, CSV and replay and the separate root evidence. |
| `equilibrium_sweep` | Follow one equilibrium by Newton searches in the given parameter order. Pass `at=[...]` and an optional `guess`. Returns four outcome counts, a preview with warnings, full CSV and replayable Python. |
| `equilibria` | Newton's method from the initial values and from guesses, with eigenvalues, stability and type. |
| `find_equilibria` | XPPAUT's Monte Carlo equilibrium search, from 1–400 random starts. Supply state bounds with `box={"x": [0, 4]}` and an optional `seed` for fresh-engine replay. The bounds apply to initial guesses. The tolerance merges nearby roots by their summed absolute coordinate differences. The result gives distinct numerical candidates, their stability, the infinity norm of the equation residual evaluated at time zero, and exact state/eigenvalue CSV. Per-start Newton outcomes are unavailable. |
| [`equilibrium_study`](#verify-a-completed-equilibrium-search) | Inspect or compare completed C searches. Replay checks all saved outcomes from a trusted source. |
| `continuation` | AUTO: steady states in a parameter, or from a labelled point (limit cycles from a Hopf point, two-parameter curves, branch switching). Returns the special points with labels, where the branch is stable, why it ended, and what to try next. If an endpoint has `curve_restart`, pass `from_label` and `action="resume"` to keep both axes. Inspect the first new steps for retracing. |
| `sweep_path` | Ordered parameter visits, optional reverse path and state carryover. Pause, recover and compare paired visits. |
| `sweep_study` | Inspect and compare saved paths, replay trusted models or verify the full prefix and resume. |
| `sweep_grid` | Two-axis Range for extrema, peak-to-peak excursion, final sample or estimated period. Exports CSV, a JSON study and Python replay. Use `max_trials` for a bounded batch. |
| `grid_study` | Inspect a saved grid or compare two studies without running the model. Resume or replay a trusted, self-contained experiment in a new file. |
| `equilibrium_basins` | Find candidate sinks and assess finite-time attraction in three stages. Exports all-cell CSV, JSON with Newton attempts and diagnostics, and Python replay. |
| `basin_returns` | Check repeated visits to an oriented section on unresolved basin cells. Preserve the basin labels and save separate JSON and CSV evidence. |
| `basin_study` | Inspect or compare basin studies. Resume at the next stage or replay the recorded search and stages from trusted source. |
| `sweep` | XPPAUT's Range: one run per value with max/min, period and Liapunov exponent, summarised as regimes. |
| `limit_cycle`, `phase_response` | One period of a stable cycle; its phase response curves (type I or II). |
| `asymptotic_phase` | The phase a point approaches, in cycles from the first stored point, and the approach time. |
| `isochrons` | The equal-phase curves of a planar cycle, their CSV and the transverse Floquet multiplier. Plot the two state columns. NaN rows separate the curves. |
| `phase_model` | The phase locks of a weakly coupled identical pair and their stability for positive coupling. The CSV contains the adjoint and the interaction function. |
| `phase_locks` | The isolated locks for signed coupling and detuning, with stability and phase difference in cycles. Also identifies drift and the all-neutral case. |
| `spectrum`, `lyapunov` | Welch spectra with their peaks; the largest Liapunov exponent. |
| `estimate_parameters` | Bounded SciPy fits, held-out checks, local rank, optional known-noise covariance, CSV and a portable Python replay. |
| `calibrate` | Checkpoint a bounded SciPy fit after each optimizer start. Use `max_starts` to work in batches. |
| `calibration_study` | Inspect and compare saved calibrations, resume the unrun starts or replay a trusted fit. |
| `fit`, `bvp` | Parameter fitting to data; boundary-value problems by shooting. |
| `linearize` | A and B at an equilibrium (the parameters in `inputs` are the controls), eigenvalues, stability, controllability matrix and rank. |
| `place_poles`, `lqr` | A feedback gain K from wanted poles, or from the weights `q` and `r` (with the Riccati solution). Both return the closed-loop eigenvalues and the closed-loop model as `.ode` text, also saved in the work folder. |
| `root_locus` | The eigenvalues along a parameter, or along a feedback gain (`K`, or one `state` through one `input`), with the values where a pole crosses the edge of stability. |
| `sensitivity` | dx/dp along a run for each parameter and variable (final value, peak, when it peaks), with the whole time course in a CSV. |
| `plot_simulation`, `plot_phase_plane`, `plot_bifurcation`, `plot_table` | PNG or SVG figures in the work folder. The agent also receives the PNG, so it can look at it. |
| `app_status`, `app_command`, `app_run` | Act in the XPP Lab window the researcher has open, through its local channel ([Driving the desktop app](python/app.md)): `app_command` takes any command of the app's command window (`run`, `set iapp=0.2`, `nullclines`, `auto steady iapp`, ...), so the researcher watches the plots follow. Values set here stay set in the app. |

The server also offers the [.ode format](manual/odefile.md) and the
[AUTO guide](manual/auto.md) as resources (`xpplab://docs/ode-format`,
`xpplab://docs/auto`), the list of examples (`xpplab://examples`) and
each example's text (`xpplab://examples/lecar.ode`), and a prompt,
`explore_model`, that asks for a complete analysis of a model.

## Choosing an interface for a parameter study

| Study | Direct MCP entry point | Python operations for a larger study |
|---|---|---|
| Equilibria and basins | `equilibria` for named guesses, `find_equilibria` for a sampled box and `equilibrium_basins` for planar attraction | `equilibrium_sweep` follows one Newton solution along specified values and distinguishes failed searches from unresolved stability. A multistart root search samples Newton's basins of convergence. Physical attraction basins require integrating initial conditions, for example with `Model.run_many`. |
| Parameter and initial-condition grids | `sweep` for a line, `sweep_path` for an archived path or `sweep_grid` for a rectangle | `Model.sweep_grid` accepts custom measurements. `Model.sample_initial` and `Model.run_many` support initial-condition studies. The latter two have no dedicated MCP tools. |
| Phase locking | `phase_model` and `phase_locks` provide reduction and lock classification | `Model.phase_comparison` compares a reduced prediction with a full trajectory. This comparison has no dedicated MCP tool. |
| Parameter identification | `fit` invokes XPPAUT's data-fitting routine. [`estimate_parameters`](#check-a-parameter-estimate) uses SciPy for bounded fits. Use [`calibrate`](#checkpoint-a-parameter-fit) for checkpointing. | The [nonlinear spring experiment](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/nonlinear-spring) combines multiple records, bounded fits and held-out predictions. The [known-force study](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/known-force-identification) tests uncertainty and full-rank fits with little information about mass. |

Use the returned Python and exact exports to retain settings and data
when moving between interfaces. The native `app_command` tool can also run
a supported command in a connected desktop session.

## Check a parameter estimate

`estimate_parameters` needs SciPy in the server's environment
(`python -m pip install scipy`). It fits smooth, self-contained forward
RK4 models with known initial conditions. Use `fit` for XPPAUT's own
Levenberg-Marquardt routine.

Here one measurement constrains only the sum of two rates. The second
start fits equally well and predicts a different value of `y`.

```python
from xpplab.mcp import Session

session = Session()
try:
    result = session.estimate_parameters(
        model="x'=a+b\ny'=a-b\npar a=1,b=1\n@ total=1,dt=.125\ndone\n",
        observations=[{"times": [1], "values": {"x": [2]}}],
        held_out=[{"times": [1], "values": {"y": [-1]}}],
        bounds={"a": [0, 2], "b": [0, 2]},
        starts=[{"a": 1.5, "b": .5}, {"a": .5, "b": 1.5}])
    assert result["identifiability"]["resolved_rank"] == 1
    assert result["attempts"][1]["cost_delta"] == 0
    assert result["held_out"]["standardized_rms"] == 2
finally:
    session.close()
```

Report each start and the [local rank checks](python/analysis.md#local-parameter-rank).
Training and held-out records can include `initial` state values and a
`sigma` mapping of states to positive standard deviations. The CSV keeps
all measured and predicted values. Weighted derivative columns are blank
for held-out rows. Record and starting-guess indices begin at zero.

With `known_noise=True` the caller asserts independent additive
zero-mean errors and supplies absolute standard deviations for every
training state. Read `uncertainty.withheld` before reporting results.
If empty, the matrix in `uncertainty.covariance` and the per-parameter
standard errors describe only the selected optimum. If nonempty,
explain the [blocking checks](python/analysis.md#known-measurement-uncertainty)
and leave the uncertainties unreported. The default omits this request.

Keep the JSON `study` and Python `script` together. They contain model
source, observations and software provenance. Running the script checks
the JSON bytes before refitting, then reports parameter changes, start
outcomes and rank. For known noise it also compares exclusions and any
issued standard errors. Review the source and replay only trusted records.
The returned `python` snippet uses the original JSON path.

## Checkpoint a parameter fit

Choose `calibrate` for a bounded SciPy fit that may need to stop or move
between machines. It uses the same forward RK4 estimator, weights and
held-out prediction rules as `estimate_parameters`. The latter returns
a paired JSON file and standalone replay script at the end of one call.
`calibration_study` uses the [checkpoint format](python/analysis.md#calibration-checkpoints)
produced by `calibrate`.

```python
from xpplab.mcp import Session

session = Session()
try:
    first = session.calibrate(
        model="x'=rate\npar rate=1\n@ total=1,dt=.125\ndone\n",
        observations=[{"times": [.5, 1], "values": {"x": [.75, 1.5]}}],
        held_out=[{"times": [1], "values": {"x": [4.]}, "initial": {"x": 2.}}],
        bounds={"rate": [0., 3.]},
        starts=[{"rate": 1.5}, {"rate": .25}], max_starts=1)
    assert first["stop"] == "budget" and first["counts"]["unrun"] == 1
    assert "parameters" not in first
    done = session.calibration_study(first["study"], "resume")
    assert done["restored"] == 1 and done["parameters"] == {"rate": 1.5}
    assert done["held_out"]["standardized_rms"] == .5
    replay = session.calibration_study(done["study"], "replay")
    assert replay["comparison"]["same_results"]
finally:
    session.close()
```

The measured slope is 1.5. Starting from 2, the predicted value after
one time unit is 3.5. The withheld measurement of 4 differs by 0.5.
Its weight defaults to one. Each training or validation record has an
independent known starting state.

- Supply up to 400 complete guesses. `max_starts` limits additional
  tries, including failures. Check `counts` and `failed_start_indices`.
  `attempts` previews at most 30 outcomes with zero-based indices.
  Read the JSON for the complete list.
- On interruption, [locate the latest JSON](python/simulation.md#recover-a-study-from-the-command-line)
  in the server work folder. `calibration_study(path)` inspects it.
  `action="compare", other=...` checks two records. Both use only JSON.
- Only resume or replay a model you trust. `action="resume"` keeps the
  saved starts and repeats any unfinished start from its original guess.
  It requires matching software and the original engine binary.
  `action="replay"` independently checks the archived outcomes. Both
  actions create a new record.
- `complete` means the final assessment succeeded. A converged start
  alone does not establish a fit. A failed assessment includes a reason
  in `failure`. Check [local rank and uncertainty](python/analysis.md#local-parameter-rank)
  before reporting any parameter estimate.

## Revisit a parameter

Use `sweep_path` on a trusted deterministic ODE or map. One parameter
can visit up to 400 values in order. With `continue_runs=True` each run
starts from the previous full-precision solver endpoint and resets the
clock to `T0`. With `round_trip=True` supply a strictly monotone first
leg. The reverse leg omits the shared turnaround. Always inspect the
counts before interpreting a return gap.

```python
from xpplab.mcp import Session

session = Session()
try:
    first = session.sweep_path(
        "par k=0\nx'=k\n@ total=1,dt=.125\ndone\n",
        "k", [0., 1., 2.], "X", round_trip=True, continue_runs=True,
        max_trials=2)
    assert first["stop"] == "budget" and first["measured_pairs"] == 0
    done = session.sweep_study(first["study"], "resume")
    assert done["verified"] == 2 and done["measured_pairs"] == 2
    assert done["max_abs_return_gap"] == 4.
    replay = session.sweep_study(done["study"], "replay")
    assert replay["comparison"]["same_results"]
finally:
    session.close()
```

A short holding time alone can produce a large gap. Test longer runs,
smaller steps, and the reset control `continue_runs=False` before
interpreting the result. A failed trial stops the path. Period estimates
without enough crossings remain unresolved. The CSV includes all visits
and the signed difference on paired return rows. Inspection and comparison
are read-only. Resume reruns every prior visit before extending a trusted
study, so avoid many small batches.
[Work through a nonlinear example](python/simulation.md#revisit-a-parameter).

## Explore two parameters

To map the largest voltage recorded after a transient, vary the applied
current along each row and calcium conductance between rows.

```python
from xpplab.mcp import Session

session = Session()
result = session.sweep_grid("lecar.ode", "iapp", 0, 0.3, "gca", 0.9, 1.2, "V",
                            steps=9, steps2=5, transient=100, values={"total": 200},
                            parameter_set="hopf", measure="max")
session.close()
print(result["csv"])
```

Each axis can also name an initial condition. Each trial starts independently.
The limits include both endpoints. Choose at least two samples per axis and
at most 400 trials in total. The result previews 30 rows and writes all
completed trials to CSV in row order, including solver times. The Python
replay returns `measurements` with shape `(steps2, steps)` for a complete
grid. If the run stops early, check `stop` and `failed_trial` before
plotting. The replay retains a flat sequence of completed measurements
and, on failure, the failed coordinates.

Use `measure="min"` for minima. Both extrema use stored samples after the
specified elapsed time. A coarse output interval may miss a peak between
samples. Compare a finer interval before interpreting a narrow feature.

Use `measure="peak_to_peak"` for the difference between extrema, or
`"final"` for the last stored value in integration order. The `"period"`
estimate uses interpolated upward midrange crossings in increasing
physical time. An unresolved period appears as a null measurement and a
blank CSV cell with status `unresolved`. It does not stop the next trial.
`complete` indicates that all simulations ran. Inspect `unresolved` before
interpreting the measurements.

Check the CSV's `last_sample_time` against `requested_end_time`. For
example, a fixed step of 1/8 with output every three steps can store at
9/8 for a requested end time of 1. A final measurement uses that stored
time. Include it when comparing the result with an analytical solution.

Reopen `result["study"]` with `xpplab.studies.read_grid` to see the
[measurement map and missing cells](python/simulation.md#reopen-a-grid-study).

### Recover a saved grid

For a long investigation, return control to the client after each batch.
The next call uses only the saved JSON file. The source path may have
moved. Check the termination reason and counts after every request.

```python
from xpplab.mcp import Session

session = Session()
try:
    part = session.sweep_grid("lecar.ode", "iapp", 0, 0.3, "gca", 0.9, 1.2, "V",
                              steps=9, steps2=5, transient=100, values={"total": 200},
                              parameter_set="hopf", measure="max", max_trials=9)
    info = session.grid_study(part["study"])
    assert info["stop"] == "budget" and info["unrun"] == 36
    whole = session.grid_study(part["study"], "resume")
    assert whole["complete"]
    repeat = session.grid_study(whole["study"], "replay")
    diff = session.grid_study(whole["study"], "compare", other=repeat["study"])
    assert diff["comparison"]["same_results"]
    print(diff["comparison_csv"])
finally:
    session.close()
```

`runs` includes measured and unresolved cells. A failed trial is
reported separately, followed by any unrun cells. A paused or cancelled
study can resume from its completed prefix. A failed trial requires
diagnosis and a new study. An exact replay can reproduce a failure or
an unresolved measurement. Inspect `comparison["coverage"]` and
`comparison["measured_pairs"]` before reporting scientific agreement.

The two comparison tools also return a local `comparison_csv` path.
Read the table in axis order to find the cells behind an aggregate
change. A blank difference marks a missing measurement or a categorical
comparison. Check `relation` for the cause. Basin labels have meaning
only against the same ordered list of sinks. The generated script checks
both archive fingerprints and rebuilds the same table in memory.

A legacy record can have only a model checksum. Its `record_sha256`
is null. The response's `fingerprint` covers all fields at inspection
time. Generated Python verifies the whole observed record before reuse,
including legacy values and failure information.

The default `inspect` action and `compare` read JSON without running a
model. Only request `resume` and `replay` for trusted archives. These
actions load the original bytes into a fresh C engine, check effective
settings and require independent, deterministic trials. See the
[eligibility and version checks](python/simulation.md#pause-recover-and-verify).

Set `workers=2` on `sweep_grid` or a `resume` request for expensive
independent simulations. The default is serial and the limit is eight
processes. Results are accepted in row order. A failure can discard
already queued work. Check `execution` for restored, submitted and
accepted counts. Generated Python uses the serial path for independent
reproduction. See [parallel trials](python/simulation.md#parallel-trials).

## Trace a saddle

Use `saddle_manifolds` with the C engine (API 38 or later). Supply the
same `values` and `parameter_set` used to find the point. `guess` selects
the Newton starting state and `options` controls the integration. A
fresh process-local engine computes the directions for this model.

```python
from contextlib import closing
from xpplab.mcp import Session

with closing(Session()) as lab:
    result = lab.saddle_manifolds(
        "x'=x+4*y\ny'=-2*y\ndone\n",
        guess={"x": 0.0, "y": 0.0},
        options={"dt": 1/256, "total": .25},
    )
    print(result["status"], result["expected_branches"])
    for branch in result["branches"]:
        print(branch["direction"], branch["termination"], branch["csv"])
```

This example gives four complete paths of 65 samples each. Check the
outgoing line $y=0$ and the incoming line $3x+4y=0$. Each branch includes
a full CSV, a SHA-256 of its little-endian binary64 sample array and the
solver's diagnostic snapshot. The returned `python` script checks the root,
spectrum, evidence, directions, diagnostics and samples on replay.

* `partial` covers missing paths, fewer than two distinct ordered time
  samples, Poincaré output, an early stop or offsets poorly represented
  in binary32 output. A completed solver step alone cannot establish
  a resolved path. The model must include every state in its output. Inspect
  `warnings`, `termination`, `last_sample_time` and `pair_visible` in context.
* `forward_only` means the available unstable map paths completed.
  `inverse_unavailable` means the only one-dimensional side needs an inverse.
* `unresolved`, `not_saddle` and `no_one_dimensional_side` distinguish
  an uncertain sign, a point without mixed signs and a saddle needing
  a higher-dimensional calculation.

A finite path approximates a branch near the saddle. Repeat with a smaller
step and inspect [eq](reference/eq.md) and [shoot](reference/shoot.md)
before interpreting a distant crossing.

## Verify a completed equilibrium search

Both C search tools return `study`, `record_sha256` and `coverage`.
For `equilibria`, `all_attempts` includes the initial conditions, every
named starting guess, failures and grouped candidates. For
`find_equilibria`, `distinct_roots_only` means XPPAUT returned the
distinct candidates without a record for each random guess. Keep the JSON
alongside the raw CSV to preserve the checked spectrum and uncertainty
flags. A null `stable` field means the test was inconclusive.

Read `candidate_note` with the `equilibria` list, `roots_found` or
`counts.roots`. All three include unresolved candidates. Inspect
residuals and corrections before counting distinct equilibria. Near
a [fold](python/analysis.md#interpret-candidate-counts-near-a-fold),
a numerical search can return candidates even when the equation has
no real root.

```python
from contextlib import closing
from xpplab.mcp import Session

with closing(Session(workdir="checks")) as session:
    first = session.equilibria("x'=x-x^3\ndone\n", guesses=[{"x": -1}, {"x": 1}])
    print(session.equilibrium_study(first["study"])["counts"])
    again = session.equilibrium_study(first["study"], action="replay")
    print(again["comparison"])
```

`inspect` and `compare` read only JSON. For `compare`, supply `other` as
a second JSON path. Use `replay` only for trusted source with no
`replay_issue`. It starts a fresh C engine, saves new outputs and checks
all recorded values, including attempts and raw and checked spectra.
Use `comparison.first_result_difference` to locate a changed measurement.
The tool previews up to 30 candidates with 16 state variables each and up to
30 ordered attempts when available. For full data use the
[Python equilibrium reader](python/analysis.md#save-and-verify-an-equilibrium-search).
These are completed searches. Only the C backend writes this format.

## Explore attraction to equilibria

For planar polynomial ODEs, `equilibrium_basins` checks a physical
trajectory against the same candidate sink under three numerical
settings. First locate candidates with supplied or sampled Newton
starts. Then compare a baseline integration, a half step with the
same output spacing, and an extended duration. Request one stage at
a time with `max_stages=1` or omit it to run all remaining stages.

```python
from xpplab.mcp import Session

session = Session()
try:
    part = session.equilibrium_basins(
        "x'=x-x^3\ny'=-y\n@ total=8,dt=.03125\ndone\n",
        axes={"x": [-1, 0, 1], "y": [-1, 1]}, radii={"x": .02, "y": .02},
        guesses=[{"x": -1, "y": 0}, {"x": 1, "y": 0}], dwell=1, max_stages=1)
    whole = session.basin_study(part["study"], "resume")
    assert whole["counts"]["consistent"] == 4
    assert whole["counts"]["unresolved"] == 2
    assert whole["equilibrium_evidence"]["search"]["resolved"] == 2
    assert whole["equilibrium_evidence"]["stages"]["resolved"] == 6
    verified = session.basin_study(whole["study"], "replay")
    assert verified["comparison"]["same_results"]
finally:
    session.close()
```

Check `search_counts` separately from `counts`. The former describes
Newton attempts. The latter accounts for every requested initial state.
A search returning `no_targets` gives no evidence about other attractors.
Read `equilibrium_evidence` to see how many native stability checks
resolved, remained uncertain or were unavailable. The search and stage
counts are separate. With API 33 or later a candidate needs a
resolved native stability check and sufficient decay for a basin label.
`inconclusive_candidates` shows up to eight failed or unresolved searches
and their reasons. Each `targets` entry retains its original state and
the checked point in horizontal and vertical axis order. The JSON
includes the full search and the checks at each completed stage.
For temporal comparisons report `step_changed` out of `step_pairs` and
`horizon_changed` out of `horizon_pairs`. These counts include only pairs
of completed integrations. The CSV retains all requested cells, including
unsampled and unresolved ones. The JSON includes every Newton attempt and
solver snapshot. `dwell_evidence` reports completed trajectories with
checked bounds and older trajectories whose bounds are unavailable.
Only `classified_pairs` with consistent assignments to the same ordered
targets enter label comparisons. The default `inspect` action and
`compare` read archives
without running a model. Use `resume` and `replay` only on trusted files.
See the [analytical control and interpretation](python/analysis.md#finite-time-attraction-basins).

## Check late returns

Use `basin_returns` on a trusted `equilibrium_basins` archive with
unresolved cells. A separate study checks late oriented crossings at
two steps and two durations. Give absolute tolerances and minimum
crossing speed and excursion in the state and time units of the model.

```python
from xpplab.mcp import Session

session = Session()
try:
    radial = "s=x*x+y*y\ng=(s-.25)*(1-s)\nx'=g*x-y\ny'=g*y+x\n"
    source = session.equilibrium_basins(
        radial + "@ total=64,dt=.03125,maxstor=10000\ndone\n",
        axes={"x": [0, 1], "y": [0, .125]}, radii={"x": .005, "y": .005},
        guesses=[{"x": 0, "y": 0}], dwell=1)
    first = session.basin_returns(
        source["study"], "run", max_cells=1,
        section=dict(axis="y", level=0, direction="rising", intervals=4,
                     min_speed=.2, min_excursion=.1, time_tolerance=.001,
                     state_tolerance={"x": .001, "y": .001}))
    assert first["counts"]["unrun"] == 1
    result = session.basin_returns(first["study"], "resume")
    assert result["counts"]["repeatable"] == 2
    assert session.basin_returns(result["study"])["action"] == "inspect"
finally:
    session.close()
```

`run` takes a basin archive and a `section` object. All other actions
take the separate return archive. `inspect` and `compare` are read-only.
`resume` adds cells and `replay` checks the same cells again from trusted
model bytes. The table previews up to 30 checked cells. The CSV includes
every original cell. Report `repeatable` as agreement of finite returns
under the recorded tolerances. A slow transient can pass. Keep the
original basin labels intact and check the
[scientific limitations](python/analysis.md#return-visits-to-a-section).

## How calls work

- **Models** are given by path, by example name (`lecar.ode`), or by text.
  A model is loaded once and reloaded when its file changes. Inline
  C models use Latin-1. Rust uses UTF-8. Pass an existing `.ode` path to
  retain exact file bytes. The server checks cached text before reuse,
  including older Windows files with translated line endings. If someone
  edited a cached model, its path still opens that edit. Reusing the
  original text creates a separate copy.
- **Values for one call.** `values` sets parameters, initial conditions and
  options (`{"iapp": 0.1, "total": 500, "meth": "stiff"}`) for that call
  only; afterwards the model's own values are restored. Names the model
  does not have are rejected with the list of names it does have.
- **AUTO's diagram persists.** Each `continuation` adds to the model's
  diagram, and its labels can be continued from later. A continuation from
  a label reuses the values and AUTO settings of the call that computed
  it. Editing the file, or `reset=true`, clears the diagram.
- **Phase analyses.** These tools prepare a cycle and adjoint inside
  each request. Supply `period` if known or `variable` and `transient`
  to guide period estimation. For `phase_model` and `phase_locks`, pass one coupling
  formula per variable or a dict such as `{"V": "V'-V"}`. A prime names
  the other oscillator's variable. See the [phase tutorial](learn/phase.md).
- **Compact results, full data in files.** Results are one line of JSON.
  Whole runs, spectra, sweeps and diagrams go to CSV files in the work
  folder: `--workdir`, else `$XPPLAB_WORKDIR`, else `./xpplab-out`.
- **Reproducible.** Each result has a `python` entry. A script that
  reopens the original model checks its SHA-256 digest before loading.
  This check covers the model file. Keep any external dependencies too.
  For AUTO the script repeats
  every step of the diagram in order, so pasting it into Python rebuilds
  the same diagram, labels included.
- **Errors say what to do**, for example "iapp = 3 lies outside AUTO's
  range parmin..parmax = -0.2..0.5 ... Pass settings={'parmin': ...,
  'parmax': ...}".

## An example

Asked to analyse the FitzHugh-Nagumo model as the current `I` varies, an
agent typically calls:

1. `check_model("fhn.ode")`: it parses.
2. `simulate("fhn.ode")`: a steady state; with `values={"I": 0.5}`,
   periodic with period 39.5.
3. `continuation("fhn.ode", parameter="I")`: Hopf points at I = 0.331 and
   I = 1.419, the rest state unstable between them.
4. `continuation("fhn.ode", from_label=2, action="periodic")`: the branch of
   limit cycles, which folds at I = 0.324, just below the Hopf point: a
   narrow range of bistability between rest and spiking.
5. `sweep("fhn.ode", "I", 0, 2, steps=21, transient=200, values={"total": 600})`:
   steady, then periodic from I = 0.4 to 1.4, then steady, as AUTO says.
6. `plot_bifurcation("fhn.ode", y="V")`, and an explanation in words, with
   the Python code that repeats it.

## The skill

`skills/xpplab/SKILL.md` in the repository is the guide the Claude Code
plugin loads: the workflow above, how to read special points (sub- and
supercritical Hopf, folds of cycles, SNICs), and the pitfalls (AUTO's
parameter range, the sign of `ds`, `ntst` for spiky orbits, closed loops of
orbits, stiff systems). Other agents can be pointed at the same file.

### Check for a crossing without a Hopf label

Look at `hopf_brackets` on a steady-state `continuation` response.
Each of the first 32 intervals includes `row`, the one-based ending
row of the interval. Use that number even if neither endpoint has a
restart label. For example, on the four-state sheared oscillator,
an already growing pair masks the change in the other pair.

```python
model = "examples/studies/sheared-floquet/sheared.ode"
branch = continuation(model, parameter="a", values={"sense": -.03},
                      settings={"ds": .013, "dsmax": .013, "iads": 0, "nmax": 17,
                                "npr": 6, "epsu": 1e-9, "epsl": 1e-9, "epss": 1e-9,
                                "itmx": 20, "itnw": 12})
b = branch["hopf_brackets"]["intervals"][0]
result = continuation(model, action="refine-hopf", row=b["row"])
```

The local estimate has frequency 1, rate slope 1 and two other
unstable modes. `result["python"]` reproduces the diagram and check.
Report `scale` as an empirical resolution and compare `slope` against
`local_slope`. The [crossing check](reference/auto-crossing.md) can
refuse an ambiguous pair. Never use a diagnostic as an AUTO label.

### Starting from an observed period

For a fresh C run, use `action="cycle"` without a label. For example,
after opening the van der Pol model the following call integrates one
approximate period and follows the branch in the damping coefficient.

```python
result = session.continuation(
    "classics/vanderpol.ode", parameter="mu", action="cycle",
    values={"x": 2.00862, "y": 0, "mu": 1},
    options={"dt": .01301425, "total": 6.663296, "nout": 1, "t0": 0, "trans": 0},
    settings={"ntst": 64, "ncol": 4, "ds": .02, "dsmax": .02,
              "parmin": .5, "parmax": 3, "nmax": 10, "npr": 3,
              "epsl": 1e-9, "epsu": 1e-9, "epss": 1e-9, "itnw": 12, "itmx": 20})
```

Pass the path to the model if the example directory is unavailable.
Read the 513 sampled rows in `seed_csv` and the per-state endpoint check
in `cycle_seed`. The branch CSV has ten rows. The first is a guess with
unknown stability. A second call at another mesh resolution adds a new
branch. Run the returned Python to reproduce both from their own start
settings. `reset=True` clears earlier work only after the new input
passes the checks. Correction can still fail, so inspect `termination`.
For an existing Hopf label, use `from_label` and `action="periodic"`.

### Inspecting numerical evidence

On the C backend, `simulate` accepts `options={"dt": 0.0625, "nout": 1}`
alongside `values={"dt": 3}` when the model declares `par dt=2`.
The last dictionary changes the model rate. `options` changes only
the integration controls. Inspect `describe_model` for both namespaces.
A flat study override with a shared name is ambiguous. Put the rate
in the model or use a study axis and specify the solver on an `@` line.

For a periodic branch, read `floquet.issue_counts` and
`floquet.first_by_issue`. The latter gives full measurements and the
original point index for one example per reason. `smallest_gap`
locates the closest measured transverse mode. A label's `raw_stable`
is AUTO's historical flag. Report a null `stable` or an `unknown`
classification as unresolved. See [checking Floquet spectra](development/floquet-screen.md)
for independent returns and controls that defeat the determinant test.

## Without MCP

The tools are a thin layer over the [Python package](python/quickstart.md).
An agent that can run Python can use `xpplab` directly; the `python`
entries of the results show how.

## Troubleshooting

- **The server does not start**: run `python -m xpplab.mcp --help` with
  the same Python. "No module named mcp" means the `[mcp]` extra is missing.
- **"the XPP Lab engine library was not found"**: the package was
  imported from a source tree without a build. Install the wheel, build the
  engine (`cmake --build build`), or set `XPPLAB_ENGINE` to the library.
- **No examples**: set `XPPLAB_EXAMPLES` to a folder of `.ode` files.
