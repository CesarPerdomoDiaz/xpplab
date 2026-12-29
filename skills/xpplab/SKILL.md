---
name: xpplab
description: Simulate ODE models and compute bifurcation diagrams with XPP Lab, which runs XPPAUT's integrators and its AUTO continuation. Use when the user wants to write or fix an XPPAUT .ode file; simulate a dynamical system (neuron, oscillator, population, chemical or mechanical model); find equilibria and their stability; follow steady states or limit cycles as a parameter changes (Hopf, fold, period doubling); sweep a parameter; or compute phase response curves, spectra or Liapunov exponents.
---

# Dynamical systems with XPP Lab

XPP Lab is XPPAUT 8.0 (Ermentrout's ODE and bifurcation tool, with AUTO)
as a library. Its MCP server, `xpplab`, gives you these tools:

| Step | Tool |
|---|---|
| Write and fix a model | `check_model` (parse errors with line numbers), `describe_model`, `find_examples` |
| Simulate | `simulate`, `plot_simulation`, `plot_phase_plane` |
| Stochastic trials | `ensemble(model, trials, seed=...)` returns a full-precision time, mean and variance CSV. Each call starts a fresh stream. Omitting the seed uses the model's own initialization. |
| Equilibria | `equilibria` reports convergence and a separate local stability check. Read the residual, correction and margin before classifying a root. |
| Constant delays | `delay_spectrum(instantaneous, lags, delayed)` uses explicit linearization matrices. Check `coverage` separately. Negative returned roots can miss an unstable pair. |
| Saddle branches | `saddle_manifolds(model, guess={...})` returns the checked equilibrium, full CSVs and replay. Verify each termination and `pair_visible`. Stable map branches need an inverse. |
| Follow one root | `equilibrium_sweep(model, parameter, at=[...])` preserves order. Inspect unresolved signs and failed rows before interpreting the plot. Use AUTO to follow a fold. |
| Search a box for equilibria | `find_equilibria(model, guesses=100, box={"x": [0, 4]}, seed=17)` starts Newton at uniformly sampled points. Read the residuals, stability and exact CSV. A finite search can miss roots. |
| Bifurcations | `continuation` (AUTO), `plot_bifurcation` |
| Parameter scans | `sweep` for XPPAUT Range. Use `sweep_path` and `sweep_study` for ordered visits. Compare a carried state with a reset at each value. |
| Parameter maps | `sweep_grid` and `grid_study` for two-axis studies, checkpoints, comparison and replay. |
| Basins | `equilibrium_basins` and `basin_study` for three finite-horizon tests. Use `basin_returns` to investigate recurrent crossings in unresolved cells. |
| Calibration | `estimate_parameters` for a complete SciPy fit. Use `calibrate` for checkpoints after each optimizer start and `calibration_study` to inspect, compare, resume or replay. |
| Oscillations | `limit_cycle`, `phase_response`, `asymptotic_phase`, `isochrons`, `phase_model`, `phase_locks`, `spectrum`, `lyapunov` |
| Data | `fit` (Levenberg-Marquardt), `bvp` (shooting), `plot_table` |
| Control design | `linearize`, `place_poles`, `lqr`, `root_locus`, `sensitivity` |
| In the researcher's open app | `app_status`, `app_command` (any command-window command), `app_run`: the app's plots follow |

The .ode format is in the resource `xpplab://docs/ode-format`, the AUTO
guide in `xpplab://docs/auto`. If the tools are missing, see "Without the
MCP server" below.

## How the tools behave

- `model` is a path to an .ode file, the name of an example (`lecar.ode`),
  or the model's text. Prefer a file in the user's project: edit it, then
  call `check_model` on the path.
- `values` sets parameters, initial conditions and options for **one call**:
  `{"I": 0.5, "v": -1, "total": 500, "meth": "stiff"}`. The next call starts
  from the file again. Put values the user settles on into the file.
- AUTO keeps the diagram between calls. `continuation(from_label=N, ...)`
  continues from label N with the values and settings that produced it.
  Editing the source or starting again with `reset=true` clears the
  diagram. Keep the saved label distinct from the original CSV row.
  Inspect each traversal's stop reason and unknown stability rows.
  An oscillatory pair may cross even if both endpoints are unstable.
  Use `action="refine-hopf"` with the one-based ending `row` from
  `hopf_brackets.intervals` to check it. Report the two rate slopes,
  warning scale and remaining modes. This local linear result cannot
  supply a restart label or establish nonlinear criticality.
  A planar Hopf curve with falling frequency can be checked with
  `action="double-zero"`. Treat the estimate as a separate candidate.
- Study JSON files preserve inputs, results and incomplete work. Compare
  them before resuming. Use only a trusted model for execution. A
  missing cell, failed start or unresolved trajectory must stay explicit.
  Successful fitting alone says little about identifiability. Check
  the sensitivity rank and errors on separate validation observations.
- Results are short JSON. Full data is in the CSV file named in `csv`.
  Every result has a `python` entry: show it to the user when they want to
  repeat or extend the analysis.

## Workflow

1. **Write the model.** One equation per line, then parameters, initial
   values and options, and `done`. Describe the model in the first comment
   lines.

   ```
   # FitzHugh-Nagumo neuron: v is the voltage, w the recovery variable
   v' = v - v^3/3 - w + I
   w' = eps*(v + a - b*w)
   par I=0, a=0.7, b=0.8, eps=0.08
   init v=-1.2, w=-0.6
   @ total=300, dt=0.05
   @ parmin=0, parmax=2, ds=0.01, dsmax=0.05, ntst=50, nmax=400
   done
   ```

   Names ignore case (`v` and `V` are the same). Use `x(t+1)=` for maps
   with `meth=discrete`, `aux` for outputs, `wiener` for noise.

2. **Check it.** `check_model` after every edit. An error gives the line,
   the expression with a caret, and a hint such as "did you mean sin?".
   Warnings flag `par a=` without a value and right-hand sides that are not
   finite at the initial values.

3. **Look at it.** `describe_model`, then `simulate`. Read `behaviour`:
   steady state, periodic (with the period), damped oscillation, or not
   settled. "Not settled" means: run longer (`total`), or test for chaos
   with `lyapunov`. `plot_phase_plane` for two-variable models shows the
   nullclines, the flow and the equilibrium; look at the image.

4. **Equilibria.** `equilibria` runs Newton's method from the initial
   values. To find others, pass `guesses`: the final state of runs that
   settle elsewhere, or where the nullclines cross.

5. **Follow the steady states.** `continuation(parameter="I")`. Set
   `parmin`/`parmax` around the range of interest (in `settings` or on an
   `@` line); the parameter's current value must lie inside it. AUTO goes
   in one direction, set by the sign of `ds`: if `next` says the other side
   is missing, run again with a negative `ds`.

6. **From each Hopf point (HB)**: `continuation(from_label=<label>,
   action="periodic")` gives the branch of limit cycles, with their period
   and amplitude (max/min). Use `ntst` 50 to 100 for spiky orbits such as
   action potentials, and a moderate `nmax`.

7. **Other points.** LP (fold): `action="two-parameter",
   second_parameter=...` traces the fold in a parameter plane, likewise for
   HB. BP on orbits: `action="switch"`; at a BP of steady states AUTO has
   already followed the other branch in the same run (up to `mxbf`, 5 a
   run). PD on orbits: `action="doubling"`. If an endpoint offers
   `curve_restart`, `action="resume"` with its `from_label` keeps the
   recorded two-parameter problem. Check that the first steps move
   forward. Reverse `ds` if they retrace the previous arc.

8. **Check against simulation.** `sweep` over the same range with a
   `transient` and `total` long enough for 3 or more cycles after it. Its
   regimes should match AUTO's stable branches; `continue_runs=true`
   follows one attractor where the system is bistable.

9. **Show it.** `plot_bifurcation` (stable solid, unstable dashed; red and
   black steady states, green and blue orbits). Look at the image before
   describing it.

10. **Explain.** Say what happens as the parameter moves, in plain words:
    where the rest state loses stability, how oscillations are born (and
    whether there is bistability), their period and amplitude. Give the
    `python` snippet so the user can repeat it.

## Control design

The control-design tools treat chosen parameters as inputs. Pass them as
`inputs=["u"]`.

- `linearize` gives A and B at the equilibrium (or at `at`), the eigenvalues
  and the controllability rank. Check `controllable` first, and `residual`:
  it is near 0 only at an equilibrium.
- `place_poles(inputs, poles)` takes one pole per state: a number, or
  `[re, im]` for each member of a complex pair. `lqr(inputs, q, r)` takes
  weights: a number, one per state or input, or a matrix. Both return K for
  the law u = u0 - K (x - x*), the closed-loop eigenvalues and
  `closed_loop_text`, an `.ode` model with the law built in (its file is in
  `closed_loop_ode`). Run `simulate` on that file to see the controller work.
  The design holds near the point only; a large `residual` means the closed
  loop will not settle there.
- `root_locus(parameter=..., start, stop)` follows the equilibrium's
  eigenvalues along a parameter and lists the `crossings` of the stability
  edge (Hopf points). With `inputs` and `K` it follows A - g B K in g.
- `sensitivity` gives dx/dp along a run; it does not work for models with
  tables, delays, maps or noise.

## Reading the results

| Label | Meaning | What it says about the system |
|---|---|---|
| HB | Hopf bifurcation | A pair of eigenvalues crosses the imaginary axis; small oscillations are born with the period given (`period_at_onset`). |
| LP on steady states | Fold, saddle-node | Two equilibria meet and vanish; hysteresis between branches. |
| LP on orbits | Fold of limit cycles | Stable and unstable cycles meet; with a subcritical Hopf point, bistability between rest and oscillation. |
| BP | Branch point | Branches cross; often symmetry. |
| PD | Period doubling | A cycle loses stability to one of twice the period; repeated PDs lead to chaos. |
| TR | Torus | Quasi-periodic motion appears. |
| EP, MX | End point, no convergence | Where AUTO stopped; `ends` gives the reason. |

- A Hopf point is **supercritical** when the stable cycles start right at it
  (small amplitude growing from zero), **subcritical** when the cycles near
  it are unstable and turn back at an LP of cycles. Read `stability` of the
  periodic branch near the HB.
- Check every entry of `ends`, including both directions of switched
  branches, and the run-level `termination`. An MX marks a correction
  failure. A guarded abort can leave no endpoint. Use `d.endpoints` in
  Python to inspect the branch, label and stop code on engine API 32.
- Read `auto_stability` in the MCP CSV or `Point.stability_description`.
  The original `stable` flag can precede its spectrum. A JSON null or
  `unknown` withholds the classification. Inspect the Floquet multipliers
  and repeat near-unit results at finer resolution before reporting stability.
- A period that grows without bound along a branch signals a homoclinic
  orbit or a SNIC (saddle-node on an invariant circle).
- A phase response curve of type I only advances the cycle (typical near a
  SNIC); type II also delays it (typical near a Hopf point).

## Pitfalls

- **AUTO computed no points**: the start was not an equilibrium. Check that
  `equilibria` converges with the same values; use the end of a `simulate`
  run that settles as initial values.
- **The branch stops at once**: the parameter lies outside `parmin..parmax`
  (the tool says so), or `normmax` is too small.
- **Jagged branches or missed points**: lower `dsmax`. **MX** at the end:
  lower `ds` and `dsmax`; for orbits raise `ntst`.
- **The same special points again and again**: AUTO is going round a closed
  loop of orbits until `nmax`. Lower `nmax`; `labels` lists the repeats.
- **Stiff systems** (fast and slow time scales, e.g. Hodgkin-Huxley with
  small capacitance, chemical kinetics): the run blows up or stops early.
  Use `meth: "stiff"` or `"cvode"`, or a smaller `dt`. A run that stops
  early may also have hit `bound` (default 100): raise it if the values are
  real.
- **Transients**: `simulate`, `sweep`, `sweep_grid`, `spectrum` and `lyapunov` see the
  whole run unless you skip the start: `trans` in values, or `transient`
  for `sweep`.
- **Maps** need `meth=discrete`; their equilibria are stable when every
  |eigenvalue| < 1.
- **Liapunov exponents** from one run are estimates: only a clearly positive
  value that survives a longer run suggests chaos.

## Without the MCP server

The tools are a thin layer over the `xpplab` Python package
(`pip install "xpplab[mcp]"` installs both). The same analysis in Python:

```python
import xpplab as xs
m = xs.load("fhn.ode")
sol = m.run(I=0.5)                         # sol.t, sol["V"]
eq = m.equilibrium()                       # eq.values, eq.eigenvalues, eq.kind
d = m.auto.equilibria("I", parmin=0, parmax=2)
d.special()                                # [<HB #2: ... I=0.331>, ...]
orbits = m.auto.continue_from(d.first("HB"), "periodic", ntst=50)
m.auto.diagram.plot("V")
prc = m.phase_response()                   # with I set where it oscillates
```

For phase analysis of an autonomous stable cycle, prepare a full period
with `m.phase_response(align=True)`. Keep the run and its adjusted
integration step in place. Then use `m.asymptotic_phase(point)` for phase
in cycles relative to the first stored point, `m.isochrons()` for the
curves in two dimensions, or `m.phase_model({"V": "V'-V"})` for the
phase locks of a weakly coupled pair. The corresponding MCP tools prepare
their cycle in each call. Use the snippets they return to reproduce it.

To start the server yourself: `python -m xpplab.mcp` (stdio).
