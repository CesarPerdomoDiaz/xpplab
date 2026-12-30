# Running XPP Lab in the browser

The [browser laboratory](../lab/index.md) implements the bounded worker
for bundled models. The Node wrapper qualifies representative batch
runs. Pull requests affecting the lab and the Pages build run the same
Chrome and Firefox acceptance suite against a freshly compiled module.
The full golden-corpus inventory below records the native and WebAssembly
differences. Local models and AUTO have separate acceptance criteria.

## First-model lesson

The [logistic growth lesson](../learn/first-model.md) opens the lab with the
lesson's parameters and starts a two-time-unit RK4 run. The same page
provides the desktop `.ode` file. Chrome and Firefox acceptance tests follow
both links and compare the original and edited trajectories with the exact
logistic solution. In local tests, both browsers matched the native engine
at all 201 stored times in each run, with a maximum population error below
\(1.6\times10^{-7}\) against the exact solution.

On a locally served build under `/xpplab/dev/`, two first visits from the
lesson to the completed run took 0.4–2.8 s in Chrome and 0.52–0.54 s in
Firefox. The browser check prints this timing for each run.
The engine module was 952,310 bytes and its JavaScript loader was 68,077
bytes. With gzip level 9 their sizes were 368,586 and 18,885 bytes,
respectively. Repeat the lesson check against Pages after deployment.

## Full corpus on Node

Emscripten 4.0.20 and the native Linux headless executable ran all 197
shipped golden fixtures and six additional method, table and error
fixtures. Exit status and dimensions agreed in every case. Of the 197
shipped fixtures, 170 produced identical values, ten produced no output
in either runtime, and 17 had numerical differences. The five positive
additional fixtures matched exactly. The additional invalid expression
produced no output in either runtime. The unchanged 11-case gate and
the original XPPAUT Morris–Lecar comparison also passed.
[Full per-model report and timings](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46310634358)

The [controlled trajectory comparisons](trajectory-differences.md) cover
all 17 differing fixtures. They distinguish wrapped phase, arithmetic
differences, adaptive solver behavior, event timing and sensitivity to
initial conditions. Their acceptance criteria specify the observable and
the time interval that the evidence supports.

Use the **full_corpus** workflow input or pass `--all --inventory` to
`tools/wasm_probe/qualify.py` for a diagnostic report. The report includes
each executable's elapsed time, including process startup. It does not
measure peak memory. The full inventory does not qualify arbitrary
models for bitwise use, and the native golden gate stays unchanged.

## Replaying a two-axis parameter map

The [parameter maps](../lab/parameter-maps.md){ hreflang="en" } and
[mapas de parámetros](../learn/es/mapas-de-parametros.md){ hreflang="es" } share the simulator's
model generator. Each request selects one of two bounded experiments.
Both use XPPAUT RK4, time zero, unit output stride and independent
initial conditions at each coordinate. A worker sets and reads back
each coordinate before integration. There is no native library switch.

| Experiment | Coordinates, first varied fastest | Measurement |
| --- | --- | --- |
| Harmonic oscillator | $\omega=0.5,0.75,\ldots,2$ and $X(0)=-1,-0.5,\ldots,1$ at $Y(0)=0$ | Final $X(8)$ on 513 points with step $1/64$. |
| Wilson–Cowan | $\mathrm{drive}=(-3,\ldots,3)/32$ and $\mathrm{bias}=(-2,\ldots,2)/32$ at $(U,V)=(0.27,0.25)$ | Sampled maximum $U$ on $[64,128]$. The full run stores 4,097 points with step $1/32$. |

Both time grids are binary fractions. A measured cell requires a completed
native status, matching method and time settings, full sample count,
exact requested, solver and stored end times, all timestamps on schedule,
the expected initial state at storage precision and finite states. With
a native failure the attempted cell is failed. With inconsistent evidence
after a successful call it is unresolved. Both stop the study. A cancellation
discards the in-flight trial. New work starts from the first unrun cell.
The first row appears at the bottom of the map, as in the Python plot.
The desktop viewer displays row one at the top. CSV uses one-based row and
column indices in calculation order, including all unrun cells.

The browser JSON stores the engine digest, exact model source, grid,
solver settings, per-cell observations, diagnostics, stop reason and
selected index. Inputs must match a reviewed preset. The page never
executes source from the archive. Reopening runs every attempted trial
again and compares the resulting record with the file before installing
it. A different engine or a difference in any observation or diagnostic
leaves the previous map available. This is a reproducibility check. It
does not authenticate the file's author or the original interruption.

For a map with a measured prefix and no failures, the downloaded Python
script uses `run_grid` with that trial budget. It reopens its native archive
and checks every status, time grid summary and value exactly. Keep the
original browser JSON to preserve its stop reason. Use the resulting
[study archive](../reference/study.md) in the desktop app and MCP.

`check_parameter_maps.mjs` runs both languages in headless Chrome and
Firefox. It cancels after ten cells and verifies a mid-row restart,
modified files, a deliberately low native bound, keyboard navigation and
both color schemes. `compare_grid_exports.py` executes the downloaded
workflows, resumes the seven-cell native file and compares both cell
models and every grid entry. For the oscillator the independent bound
is $512(2/64)^5/120$ plus one binary32 epsilon and $64\cdot512$ binary64
epsilons for storage and arithmetic. For Wilson–Cowan the independent
logistic equations and DOP853 check all 35 maxima and the actual sample
marked in each run, within one binary32 epsilon on the unit rate scale.
Close peaks may change order after rounding. No test equates these
sampled times with the times of continuous extrema.

## Discrete maps

The lab runs the Hénon map, the logistic map and local models written with `x(t+1)=...` through
XPPAUT's discrete method. Each result includes the starting state and one row
per iteration. Both plots show the iterates as points. On import, the lab
replaces the desktop run length and storage settings with its bounded
settings. Desktop `xp`/`yp` axis choices and plot limits are discarded.

The first 100 Hénon iterations matched between the native Windows engine and
the WebAssembly module. At 8,000 iterations a periodic quarter-turn map
matched at every point, including its auxiliary output. The long chaotic
Hénon trajectories first differed at iteration 2,869 on these builds.

The [cobweb lesson](../learn/cobweb.md) follows the geometry used in XPPAUT's
bundled `cobweb2.ode` example. The browser uses the actual output of the
one-state recurrence. For each adjacent pair it draws
$(x_n,x_n)\to(x_n,x_{n+1})\to(x_{n+1},x_{n+1})$. A window contains up to 64
steps. For the logistic preset, 129 native `xppe_rhs` evaluations on $[0,1]$
provide the graph of the map; local models show their measured return pairs.

The C API supplies the same states through `xppe_column`, Python through
`model.run()`, and MCP through `simulate`. In the desktop command window,
`run` and `export map.csv` reproduce the iterate table. The acceptance suite
checks the displayed SVG coordinates against the CSV and every one of 101
logistic-map samples against a native replay of the downloaded model.

## What the build proves

The Linux Emscripten 4.0.20 build compiles `engine/xppaut`,
`engine/platform` and `engine/api`. The existing null Xlib layer
satisfies XPPAUT's display calls. A small C entry point loads and runs
Morris–Lecar through the public C API. Headless Chrome matched all 601
rows and seven columns of the native Linux run bit for bit. The release
mode probe module was 951,227 bytes uncompressed and its JavaScript
loader was 69,285 bytes. These are the probe's sizes, before adding an
interface or more fixtures. [Probe source and build instructions](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/tools/wasm_probe) ·
[Verified run and artifacts](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46273406599)

LLVM link-time optimization resolves the legacy tentative definitions
in this build. Emscripten 4.0.20 also builds the lab module on Windows
with Ninja. The simulator and the bifurcation laboratory use separate
modules and worker filesystems.

## Front end and hosting

The lab uses HTML controls and a dedicated, single-threaded worker. The
worker loads the model into Emscripten's in-memory filesystem and returns
the stored trajectory to the page. A cancelled run terminates its worker.
Parameter edits start a fresh run, while changing plot axes redraws the
stored data. If every pair of selected coordinates coincides, the phase
portrait draws one point. This records the observed trajectory without
assigning a stability classification.

The page accepts bounded local scalar models and offers model and CSV
downloads. External includes, arbitrary supporting files and the desktop
Python console are outside the simulator.
The Pages build packages the module, loader and site together with
same-origin URLs. Deployment runs on the public repository's main branch.
Pull requests can run the build and acceptance tests with read-only
repository permissions.

## Direction fields for planar lessons

The [English](../lab/index.md?lesson=direction-field){ hreflang="en" } and
[Spanish](../learn/es/laboratorio.md?lesson=direction-field){ hreflang="es" } exercises
use the same XPPAUT worker and saved trajectory. Each run of a reviewed
autonomous, two-state preset also evaluates `xppe_rhs` at $t=0$ on a
$17 \times 17$ grid. A failure at any point withholds the entire field.
The completed trajectory remains available. Maps, local sources and
projections of higher-dimensional systems do not acquire a planar field.

The default square is $[-2,2]^2$ for the harmonic oscillator and radial
clock, $[-\pi,\pi]^2$ for the pendulum and rotating hoop, and $[0,1]^2$
for Wilson–Cowan. When the trajectory exceeds this square, the half-width
expands to 1.05 times the largest absolute displacement of any saved
state coordinate from the center. The grid CSV keeps both coordinates
and both unscaled derivatives in model order, including points omitted
from a narrow display. Switching axes swaps both the displayed coordinates
and the components of each vector. The worker does not reintegrate.

Arrows use equal physical axis scales and equal screen lengths. They
indicate the local direction of motion. A circle replaces an arrow when
both absolute derivatives are at most $10^{-10}\max(1,M)$, where $M$
is the largest absolute component sampled on the grid. The readout
distinguishes a computed zero from a small derivative. A separate cue
identifies identical saved states or a maximum peak-to-peak span below
$10^{-6}$ of the grid width. These are display safeguards. They cannot
certify an equilibrium or stability, or resolve motion between samples.

`check_phase_field.mjs` compares every component against direct equations,
including a double-angle identity for the hoop and an exponential
sigmoid for Wilson–Cowan. It checks all five fields in English and
Spanish in Chrome and Firefox, tests the painted arrow direction after
an axis swap, checks keyboard and touch, and audits accessibility in both
palettes. The classroom sequence transfers $(0,1)$, sets $\omega=2$ and
compares all 401 trajectory samples with the exact oscillator solution.
`compare_map_exports.py` reopens each downloaded model and evaluates
all 289 coordinates with native XPPAUT.

In the local Windows qualification, the largest component discrepancy
among 1,445 vectors per browser was $3.56\times10^{-15}$ or less
against the independent formulas and $4.45\times10^{-16}$ or less
against native XPPAUT. The latter maximum occurred for the rotating
hoop. Both harmonic and radial clock fields matched the native values
exactly. These observations apply to the tested grids and parameters.

## Nullcline resolution and ambiguity

**Show nullclines** starts a separate worker with the exact settings
of a completed planar preset. It calls `xppe_nullcline` once per
component. XPPAUT alone supplies the line segments. Changing a parameter
discards pending and completed contours. Changing axes exchanges their
displayed coordinates. Disabling the field cancels a pending computation.
A failed or timed-out pair leaves the time series, field and trajectory
downloads available. No partial pair is drawn.

The 31 and 95 cell meshes have odd side counts. A line through the origin
then avoids the central grid vertices of a symmetric domain. A 64-cell
native check of the harmonic oscillator produced 128 segments per
component, including 64 exact repeats. On the 95-cell mesh XPPAUT
reported 95 segments per component. Even the finer mesh has only 9,025
cells and XPPAUT emits at most one segment per cell, below its internal
10,000-segment limit.

The grid audit counts exact zero vertices and cells with alternating
corner signs in binary32. It also reports collapsed and duplicate native
segments. A segment touches the boundary when an endpoint lies within
eight binary32 machine epsilons times the larger of one and the maximum
absolute coordinate bound. The plot leaves disconnected segments
separate. A thin branch or a tangency can escape both meshes even
without a flagged cell. A finer mesh can also increase rounding error
when a coarser line happens to pass through an exact zero.

The contour CSV preserves model order, the mesh side count, the native
endpoints, and the signed values of the corresponding derivative at the
start, midpoint and end. The on-screen residual is the largest absolute
value at these samples. It gives no bound between samples.

### Independent checks

The [population experiment](../learn/neuroscience.md#where-does-each-population-stop-changing)
inverts the response function for both Wilson–Cowan nullclines.
`check_nullclines.mjs` samples each inverse curve at increments of 0.001
on the open unit interval. It checks the nearest distance to an actual
XPPAUT segment for all 999 in-domain excitatory and 925 inhibitory
samples at drives 0 and 0.08 with zero bias. This tests coverage as well
as local residuals. The largest values observed across both examples in
Windows Chrome and Firefox were as follows.

| Cells per side | Distance to a segment | Sampled absolute residual |
|---|---:|---:|
| 31 | 0.003402 | 0.001970 |
| 95 | 0.000432 | 0.000241 |

Values are rounded up. Both browsers also checked the undamped pendulum
at $(\pm\pi,0)$ and the rotating hoop at those boundary points and
$(\pm\arccos(1/3),0)$. A radial clock with rate $1/7$ exercises exact
zero vertices at domain corners. `compare_map_exports.py` reopens eight
models per browser and checks 2,800 segments in native order, followed
by 8,400 signed evaluations of `xppe_rhs` per browser.

## Checking a selected equilibrium

**Check equilibrium** is available only in the reviewed two-state,
autonomous presets. A fresh worker loads the exact ODE of the completed
run and passes the selected grid point in model order to `xppe_equilibrium`.
No root is inferred from a near-zero arrow or a nullcline crossing.
Newton can fail, or it can leave the plotted region and converge to a
different root. **Refine once** starts one more native solve at the
returned candidate. The browser allows at most three solves per check.
Each requires an explicit action.

The browser requests exactly twelve evidence fields per solve. It
does not request the extended native buffer for an optional automatic
verification step. Residual or correction flags stay attached to the
original candidate. A user-requested refinement has its own candidate,
diagnostics and spectrum in the history.

For each successful solve, `xppe_equilibrium_check` (API 33) independently
checks the residual, conditioning, estimated correction and spectrum.
With $S_{ii}=\max(1,|x_i|)$ the flow check examines $S^{-1}f$ and
$S^{-1}JS$, where $J$ is the Jacobian of the vector field. A small
residual can be misleading if the Jacobian is nearly singular. The
condition estimate and the magnitude of the next scaled correction
help expose this case.

The native check compares the Newton eigenvalues with the independently
linearized system. It also repeats the calculation at two central
difference steps. The neutral band accounts for these discrepancies and
a roundoff floor. The band is an empirical warning threshold.
The browser uses stable and unstable counts only
when the check supplies both counts and the spectra are consistent with
them. A repeated pair can leave the spectral type unresolved even when
both real parts are safely negative. Any other flag
withholds a stability verdict. Missing values appear as unmeasured
and as `null` in JSON.

The evidence file (`xpplab.browser-equilibrium`, version 1) records
the preset, ODE text, state order, selected sample, native API version,
the twelve-field verification mode, the limit on manual refinements,
each guess and candidate, both spectra, the twelve named check fields,
the displacement from the sample and the shift from the first candidate.
In a secure context, the worker hashes the WebAssembly bytes it executes
and rejects a refinement if the engine has changed. Without Web Crypto
the hash is recorded as `null`.
A failed attempt records its diagnostic without assigning a candidate.
Changing the sample clears the previous result. A swap of the two axes
preserves the sample and its evidence. Only a resolved state within the
initial-value interval can be copied to the controls.

An automated test compares the exact transferred numbers with the
downloaded initial conditions. Firefox can round a number submitted
to a Spanish decimal-comma input. If assignment changes the value,
the control uses Spanish decimal-point formatting and checks the value
again. A second mismatch aborts the transfer and restores all prior
values. Applying integration settings from a file uses the same check.

### Analytic controls

`check_equilibrium_contracts.mjs` tests the handling of synthetic
status masks and missing data separately from the numerical tests.
`check_equilibrium.mjs` exercises the following cases in both languages.
`compare_equilibrium_exports.py` reopens the actual source from each
download, repeats the seeded Newton calls with native XPPAUT and
compares residuals, scaled corrections, conditioning and checked spectra
with independent analytic derivatives.

| Case | Independent control |
|---|---|
| Harmonic oscillator | The eigenvalues $\pm 2i$ require an unresolved stability verdict. |
| Pendulum | The origin is a damped focus at damping 0.2. At 2 the double eigenvalue $-1$ still gives decay. The inverted state is a saddle. |
| Newton starting point | Starting at $3\pi/8$ can converge to $4\pi$ outside the field. The attempted start at $\pi/2$ checks the failure path. |
| Rotating hoop | The cubic zero at spin 1 can have a tiny residual and a large scaled correction. At spin 2 a start at $\pi/4$ approaches the branch $\theta=\pi/3$. |
| Radial clock | At rate 1 the origin has eigenvalues $1\pm i$. |
| Wilson–Cowan | Substitution of the first inverse sigmoid into the second equation gives a scalar root bracket on $[0.2,0.3]$ for drives $-0.08$, 0 and 0.08. |

At zero drive and bias the population model has an exact equilibrium
at $(1/4,1/4)$. Its eigenvalues are $\pm i\sqrt{11}/4$. The original
forward-difference spectrum has real part about $8.54\times10^{-4}$
there despite a zero residual. The independent check leaves stability
unresolved. This example separates errors in locating a root from errors
in estimating its local dynamics.

In a local run on Windows, the checked real part at that point was
$-3.33\times10^{-15}$ in native C and $+2.89\times10^{-15}$ in Chrome
WebAssembly. Both values are inside the measured neutral band
of about $0.00304$. The tiny sign difference makes the additional
sign-disagreement flag platform dependent. The analytic test requires
a neutral warning, both stable and unstable counts missing and the
correct complex pair, allowing for floating-point roundoff.

In the local Windows tests each browser produced 14 studies. The
downloaded evidence included 21 completed Newton solves and one expected
failure. Repeating the successful solves from the stored guesses in
native XPPAUT gave the same coordinates within $10^{-9}$. Across both
browsers the largest difference between a checked eigenvalue and the
corresponding eigenvalue of the analytic Jacobian was below
$2.20\times10^{-11}$. The comparison matches the two eigenvalues
in either order.

## Tracing a saddle

[The guided experiment](../lab/index.md#saddle) starts a separate worker
for each calculation. It accepts a case name only. The WebAssembly build
embeds the same tilted flow and sign-flipping map as the native tests.
The worker checks the equilibrium at the origin before requesting any
branches. For a map the stability boundary is the unit circle, so the
multiplier $-2$ is unstable even though it is negative.

Each branch replaces the engine's output table. The worker copies all
three columns and the run diagnostics before requesting the next branch.
The study records both spectra, flags, settings, model text, branch sides
and run diagnostics. When available, the SHA-256 digest identifies the
WebAssembly bytes used for this run.

The downloadable Python replay accepts only these fixed studies. It
compares the native and WebAssembly samples with each other and with the
exact solution, scaling the maximum absolute difference by each branch's
peak amplitude. The tolerance $3\times10^{-7}$ allows for single-precision
sample storage. The checks cover four outcomes.

| Case | Expected samples and direction |
| --- | --- |
| Tilted flow | Two branches of 65 samples on $Y=0$ in forward time and two on $3X+4Y=0$ in backward time. |
| Sign-flipping map | Two forward branches with four points each. $Y_n=(-2)^n Y_0$. An inverse would be needed to trace stable branches outward. |
| Amplitude limit | With `BOUND=0.00045`, 37 samples on each unstable branch and 19 on each stable branch. The first out-of-bounds step is absent from the table. |
| Undamped oscillator | The checked eigenvalues $\pm i$ leave the linear stability verdict unresolved. No branches are offered. |

## Replaying a downloadable desktop model

Opening a local model validates the byte limit, UTF-8 and line endings
before a textarea can normalize the source. A failed read leaves the
previous result available. A newer edit, run or file selection invalidates
the pending read. Opening the text does not run its equations.
`check_simulation_replay.mjs` delays a read until after a new edit, then
reopens the same model. It also checks malformed bytes, empty files, lone
carriage returns and oversized files against an existing map trajectory.

Numeric literals in local equations, parameter declarations, initial
values and CVODE tolerances must fit in binary64. A nonzero literal
that rounds to zero is rejected. This check is lexical. Computed expressions
can still underflow. The options `tol` and `toler` address the same
setting, as do `atol` and `atoler`. Duplicate tolerances or repeated
`cvodeold` declarations fail on the second occurrence.

`Apply file settings` validates the entire file before changing the
controls. Only `total`, `dt` and `meth` transfer to the run controls.
The six desktop display options `xp`, `yp`, `xlo`, `xhi`, `ylo` and `yhi`
are checked separately. Names must be scalar identifiers and limits must
be finite numbers. The status identifies the omitted options in English
or Spanish. Neither the simulation nor its exported source receives
them. An invalid or repeated axis option fails at the source line.
Additional solver settings such as `nout=2` and AUTO directives remain
outside the simulation profile.

`check_axis_import.mjs` opens the pendulum builder lesson and eight
gallery files in Chrome and Firefox, exercises both languages and keeps
a model and CSV for each case. `compare_map_exports.py` compares all
41,369 rows per browser with the original file and a native replay of
the exported file. It checks the complete time grids against the expected
step times rounded to XPPAUT's binary32 storage. Independent controls
guard against an error shared between the two engines.

| Model | Final time | Step | Additional check |
|---|---|---|---|
| Pendulum builder | 18 | 0.05 | Damping decreases mechanical energy |
| Damped oscillator | 50 | 0.01 | Exact position and velocity |
| Brusselator | 60 | 0.01 | All output columns |
| FitzHugh–Nagumo | 200 | 0.05 | All output columns |
| Lotka–Volterra | 30 | 0.005 | Positive states and constant $x+y-\log x-\log y$ |
| Pendulum | 80 | 0.01 | Energy decay at the 8,000-step limit |
| Selkov | 200 | 0.05 | All output columns |
| SIR | 100 | 0.05 | Nonnegative fractions with sum one |
| Van der Pol | 60 | 0.01 | All output columns |

For the damped oscillator $x''+0.2x'+x=0$ with $x(0)=1$ and $x'(0)=0$,
write $q=\sqrt{0.99}$. The exact displacement is
$e^{-0.1t}(\cos(qt)+0.1\sin(qt)/q)$ and velocity is
$-e^{-0.1t}\sin(qt)/q$. Evaluating these at $t_j=0.01j$, before rounding
the time column, gave maximum absolute errors below $3.0\times10^{-8}$
for both columns on the Windows release build.

The [Wilson–Cowan lesson](../learn/neuroscience.md) provides a separate
6,401-row browser experiment. The download must match the generated
model and reproduces the same samples in a fresh worker. The full
desktop model contains a named sigmoid and AUTO settings, and requests
12,000 steps. The browser checks that the original file cannot silently
replace the bounded run settings. The native comparison also runs the
desktop model with the browser grid and checks both sides of the Hopf
point against the inlined response.

## Periodic-orbit stability

The experimental AUTO worker runs the native continuation code compiled
to WebAssembly. AUTO chooses its step and mesh adaptively. In the archived
Morris–Lecar run, periodic point 224 on Linux had a voltage excursion of
0.00470. Point 224 in WebAssembly had an excursion of 0.02272 and a different
period. These are separate cycles. Reconstructing the native cycle also
exposed an incorrect stability flag: its transverse multiplier was reported
as 0.999837, while an independent periodic solve gives 1.001657.
[Original diagrams and spectra](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965359136)

For a planar autonomous periodic orbit, a time shift gives a neutral
multiplier of one. The transverse multiplier is the exponential of the
Jacobian trace integrated over the orbit. XPP Lab computes this integral on
the accepted AUTO mesh with AUTO's existing model Jacobian and quadrature.
Higher-dimensional cycles use AUTO's general Floquet solver. A starting
point with no measured spectrum now exports NaN components.
[Deflated Floquet method](https://doi.org/10.1137/0728075)

The scientific check reconstructs the inner and outer cycles at the same
applied current, verifies their geometry and periods, and checks their
stability separately. At current 0.26 the inner cycle has period 15.10565
and transverse multiplier 1.57414 (unstable). The outer cycle has period
18.39323 and multiplier 0.0000580055 (stable). At the lower fold the
true cycle is marginal. A numerical fold marker can land on either side.
The experimental worker runs also check the full diagrams and spectra
in Chrome and Firefox.

## Higher-dimensional periodic orbits

Two four-state autonomous models test AUTO's general Floquet solver in
native XPPAUT and in Node, Chrome and Firefox. Each starts at an equilibrium
and follows the primary cycle from its Hopf bifurcation at `a = 0`.
The cycle has period $2\pi$ and clock radius $\sqrt a$. The checks compare
all four Floquet multipliers on every measured cycle with analytic values.

| Model | Bifurcation on the primary cycle | Independent check |
| --- | --- | --- |
| Period doubling | At `a = 0.16` one real multiplier passes through −1. | AUTO switches to a stable cycle with period $4\pi$. Its stored transverse state reverses after one clock turn and returns after two. |
| Torus | At `a = 0.20` a conjugate pair crosses the unit circle at about $-0.858216 \pm 0.513288i$. | At `a = 0.30` integration gives a transverse radius of $\sqrt{0.1}$ and an advance of $\sqrt 2 - 1$ turns per clock return. |

The stability flags on ordinary points immediately before and after each
crossing distinguish the stable and unstable sides. At the crossing itself
the critical multiplier has unit modulus. The workflow retains raw spectra,
the doubled orbit, and results from both real browser workers.
[AUTO probe and reproduction commands](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/tools/wasm_probe)

## Bifurcation laboratory

The [English](../lab/continuation.md){ hreflang="en" } and [Spanish](../learn/es/bifurcaciones.md){ hreflang="es" }
pages share one form template, one set of request bounds and one worker.
The language link carries a public lesson name. Model text, edited values
and results stay out of the URL and browser storage. Save an analysis to
transfer those values. Static instructions and the physical forest model
remain available without scripts.

Three checks govern the interface.

- A click or tap on either extremum selects a computed sample. Keyboard
  selection must reach the same values. Changing the view must not call AUTO.
- A failed file read, cancelled worker or rejected replay leaves the last
  verified diagram and its exports intact. Marks of nonconvergence (MX)
  carry no measured stability. Partial runs must say why they stopped.
- Loading an analysis in the other language checks the same engine, model,
  settings and physical restart points. The CSV headers, numbers and
  stability keys stay independent of the language.

The experimental bifurcation laboratory runs
one-parameter continuation for eight embedded smooth autonomous ODEs. Its
point budget applies independently to each branch. The fold lesson offers
two initial steps. Each lesson specifies its mesh and tolerances. The UI
offers only the selected model's qualified parameters, seeds and restarts.

| Lesson | Starting point | Periodic continuation and inspection |
| --- | --- | --- |
| [Saddle-node](../lab/continuation.md?lesson=saddle_node) | Choose either root. Vary `a` through the fold or translate the equilibria in `b`. | Equilibria only |
| [Supercritical Hopf](../lab/continuation.md?lesson=hopf) | The origin loses stability at zero. | The cycle from HB has radius $\sqrt a$ and period $2\pi$. |
| [Wilson–Cowan](../lab/continuation.md?lesson=wilson_cowan) | Track population rates in the excitatory drive from −0.08 to the crossing at zero. | Compare the linear period with the period and transverse multiplier of a finite cycle. |
| [Two oscillators](../lab/continuation.md?lesson=sheared) | Follow the origin with an unstable or neutral second pair. | Check an unlabelled growth crossing and a refusal. |
| [Morris–Lecar](../lab/continuation.md?lesson=lecar) | Two Hopf crossings occur as applied current increases in the `hopf` set. | Follow the first HB for up to 50 points to see the lower and upper folds of cycles. |
| [Period doubling](../lab/continuation.md?lesson=period_doubling) | Find the primary Hopf bifurcation. | Find the primary cycle, detect PD, and switch to its daughter. Inspect the stored transverse states over two revolutions. |
| [Van der Pol](../lab/continuation.md?lesson=vanderpol) | Integrate a trial period with RK4 at $\mu=1$. | Test two refused guesses and repeat the periodic branch on three meshes. |
| [Torus onset](../lab/continuation.md?lesson=torus) | Find the primary Hopf bifurcation. | Follow the primary periodic branch to TR and inspect the complex multiplier pair and adjacent samples. |

Each computation starts a fresh worker with an in-memory filesystem and a
128 MiB WebAssembly memory ceiling. A restart replays the preceding steps
with their original settings and validates the selected label and point
type. The worker accepts the eight bundled lessons and autonomous scalar
and planar polynomial models through a restricted declaration reader. It checks
the grammar, bounds and point budget again inside the worker. Cancelling or
exceeding 45 seconds terminates it and preserves the last completed diagram.

Use the point selector or step through the visible samples with the previous
and next buttons. Click or tap near a plotted sample to select it. All three
methods show the same extrema and spectra without rerunning the solver.

The diagram CSV preserves the signed AUTO point number, the raw
`stable` bit, the API 32 `native_stability` reading, each endpoint's
`termination` code and the stored spectra in their original order.
The `stability` column gives the checked result shown on the diagram.

At the starting equilibrium the independent Newton solve can supply
Jacobian eigenvalues when the coordinates agree. AUTO's remaining
steady spectra store $\exp(\lambda)$. A measured equilibrium crossing
is marginal. At ordinary steady samples a modulus within $10^{-5}$
of one is marginal if no other mode is clearly unstable. Missing
measurements, MX and contradictory signs yield `unknown`.

For cycles the worker requests `XPPE_AUTO_FLOQUET` (API 36). The first
stored Floquet multiplier is the deflated phase estimate $\mu_0$.
Its slot stays fixed even if another multiplier is closer to $+1$.
The remaining modes measure transverse growth over a period.

| CSV field | Interpretation on periodic rows |
| --- | --- |
| `floquet_phase_error` | Distance $e=\lvert\mu_0-1\rvert$ |
| `floquet_band` | Warning band $8\max(\sqrt{\epsilon},e)$ using binary64 machine epsilon |
| `floquet_gap` | Smallest transverse distance $\min_{j>0}\lvert\lvert\mu_j\rvert-1\rvert$ |
| `floquet_nearest` | Zero-based index of that transverse mode. Index 1 is multiplier #2 in the panel and `spectrum_real_2` in the CSV. |
| `floquet_radius` | Largest transverse modulus |
| `floquet_outside` | Number of transverse moduli above one before checking the gap |
| `floquet_flags` | Numerical mask returned by the engine. Any nonzero value withholds the sign. |
| `floquet_issues` | Reasons separated by a vertical bar, including any stricter browser checks. |

The browser withholds the sign when phase error reaches $10^{-4}$
or when a transverse mode is within $10^{-5}$ of unit modulus and no
other mode clearly grows. The engine can also withhold a sign because
the gap is at most the warning band, a spectrum is incomplete, a cycle
is unsupported or constant, or signs disagree. The periodic markers
**LP**, **BP**, **PD** and **TR** retain their labels and get `unknown`.
A warning does not prevent an otherwise qualified branch restart.
Missing measurements stay blank and steady rows have no Floquet fields.
The band is a resolution check. Assess mesh convergence separately.

When the engine returns `XPPE_AUTO_VARIATIONAL`, **Independent checks**
shows two DOP853 integrations of the state and its variational equations.
The second changes the starting mesh node and tolerance. Both use the
stored orbit to limit accumulated drift. The diagram CSV adds ten fields
with the prefix `variation_`. They stay blank when no check was recorded.

- `difference` compares the two spectra with AUTO and `repeat` compares
  them with each other. Each paired complex distance is divided by the
  larger of one and the reference modulus.
- `closure` is the largest scaled state mismatch at a mesh node.
  `determinant` checks the product of multipliers against Liouville’s
  identity. `evaluations` counts right-hand side evaluations in both runs.
- `clearance` and `band` are normalized. Compare them with each other.
  `phase` gives the larger phase error. `radius` and `outside` refer to
  the transverse modes in the second run.

For cycles with more than two states the engine requires this extra
evidence. Missing integrations give `unchecked_variation` (128). A gap
at or below the normalized band, phase error of at least $10^{-4}$ or
a disagreement in the count outside gives `disputed_variation` (256).
Both warnings leave the checked result unknown. The archived spectra
and any branch labels stay unchanged.

The browser acceptance suite saves `<browser>-torus-resolution.json`
with two nearby ordinary cycles on the stable side of **TR**. Both
have AUTO’s raw stable flag. At `a ≈ 0.091899`, the lesson’s default
`NTST=40, NCOL=4` gives an independent phase error near $10^{-13}$
and a checked stable result. A test worker loads the same embedded
model and WebAssembly engine with `NTST=16, NCOL=2`. At
`a ≈ 0.091890` the stored phase error is still below $10^{-8}$,
but the independent phase error reaches $1.08\times10^{-4}$. Mask
256 alone withholds the sign. The coarse mesh is a test setting.

Inspect the raw spectra and adjacent samples when the classification is
sensitive. A run can stop before writing a terminal point. Its overall
termination reason appears in the run summary and saved analysis.

### Local oscillatory crossings

In [Wilson–Cowan](../lab/continuation.md?lesson=wilson_cowan) and
[the two oscillators](../lab/continuation.md?lesson=sheared), expand
**Check an oscillatory crossing**. The worker asks API 37 for the first
observed sign change of oscillatory growth (`XPPE_AUTO_HB_WINDOW`).
The estimate (`XPPE_AUTO_HB_CHECK`) uses fresh equilibria and their
Jacobian spectra. The local derivative of the growth rate follows
the equilibrium branch. The engine compares it with centered differences
at multiple parameter spacings. The resolution scale is empirical.
The [crossing manual](../reference/auto-crossing.md) details the
isolation tests. This check alone cannot determine nonlinear Hopf
criticality.

The buttons select existing rows. The Wilson–Cowan interval spans rows
14–16 and contains the original HB. The raw flag at HB can depend on
rounding. In one comparison the stored pair had unit modulus in the
browser and exceeded one by $1.11\times10^{-10}$ in native AUTO. Both
builds located the crossing within the empirical parameter resolution
of zero. The browser comparison checks both raw spectra and keeps the
labelled point marginal. It verifies the adjacent signs separately.

In the sheared example, the step
is 0.013 with `IADS=0` and 17 rows. At `sense = -0.03` the branch is
already unstable. The local check finds $a=0$ between rows 7 and 8,
without any new label or restart. At `sense = 0` the other pair lies on
the imaginary axis and the independent check withholds an estimate.

The settings and analysis JSON record `crossing`. A null value means
there is no measured interval in the sampled rows. A null `estimate`
within an observed interval preserves its `bracket` and refusal
`reason`. Row indices in the JSON start at zero. The controls and
`auto crossing` command count from one. The diagram CSV retains AUTO’s
original rows, labels, signs and spectrum order.

### Wilson–Cowan from equilibrium to periodic motion

The browser embeds the [gallery source](../gallery/models/wilson_cowan.ode)
and changes `drive` from its simulation default to $-0.08$. The same
override appears in the desktop commands and the downloaded Python
workflow. The Newton guess can have residual above $10^{-7}$. In that
case the initial sample has no stability verdict. The neighboring AUTO
measurements provide the evidence of a change in stability.

The HB table row preserves AUTO's positive linear period. The period
chart still requires periodic orbits. Both continuation stages use
`DS=0.002`, `DSMAX=0.012`, `PARMAX=0.084` and a uniform mesh with
`NTST=60`, `NCOL=7`, `IAD=0`. Each saved orbit has 421 rows counting
the closing sample. Both stages record the effective numerical settings.
An endpoint one accepted step beyond the bound is expected.

`check_wilson_continuation.mjs` follows the link from the population
lesson in both languages and checks numerical files, the saved orbit and
the reopened analysis. `compare_continuation_exports.py` also runs the
downloaded Python workflow. It compares the physical Hopf coordinates
and linear period with $(1/4,1/4)$ and $8\pi/\sqrt{11}$. At the
actual endpoint drive, the independent shooting calculation from
`examples/studies/wilson-cowan/verify.py` uses the logistic response
and integrates the divergence to recover the transverse multiplier.
The comparison includes all stored samples, using a fresh DOP853 solve
from the first binary32 row.

### Van der Pol from a measured period

The [one-cycle exercise](../lab/continuation.md?lesson=vanderpol) uses
the [gallery oscillator](../gallery/models/vanderpol.ode). The browser
sets $x=2.00862$, $y=0$ and $\mu=1$ before calling `xppe_run`. A
completed ordinary RK4 integration with `DT=0.01301425` and `NOUT=1`
must include the requested end time. The 513 stored samples include
both ends of a trial period of 6.663296. The WebAssembly worker calls
`xppe_auto_seed` (API 37) on this same table before starting AUTO.
The [auto cycle manual](../reference/auto-cycle.md) gives the spacing,
excursion and endpoint criteria. With half the duration the two
endpoints differ by the entire range of **X**. Starting at the origin
gives a stationary trace. A refusal keeps the trial CSV and any earlier
accepted diagram available separately.

The accepted guess occupies the first row. Its raw `stable` flag is
zero and checked stability is unknown. The diagram CSV records `stage`
and the AUTO initial state `start_X`, `start_Y` on every row. The
workflow starts periodic continuation directly. `DS=DSMAX=0.02`,
`NMAX=10` and `NCOL=4` are fixed. The saved analysis includes the
trial options, measured endpoints, run diagnostics and seed report.

The two-language browser checks and native replay run from
`check_continuation_lab.mjs` and `compare_continuation_exports.py`.
For a focused check, pass `cycle` as the last argument to the Node
command below and run
`python tools/wasm_probe/compare_cycle_seed.py build/hosted-continuation-check`
with SciPy and the tested native engine. The checker verifies the model
and script text before executing each download in a temporary directory.
It reuses the independent return and divergence checks in
`tests/verify_cycle_seed.py` at **each corrected row’s own parameter**.
The table reports maximum absolute errors across the nine corrected
rows in each run on Chrome and Firefox.

| NTST | Period | State after one return | Transverse multiplier |
| ---: | ---: | ---: | ---: |
| 16 | 2.15e−6 | 2.00e−6 | 6.34e−9 |
| 32 | 9.01e−9 | 1.10e−8 | 1.55e−10 |
| 64 | 3.73e−11 | 4.50e−11 | 2.26e−12 |

An additional DOP853 integration compares every saved time on the
final orbit with the coordinates from AUTO. Across the 65, 129 and 257
binary32 samples, the largest state discrepancy drops from 4.06e−4
to 8.06e−6 and then 1.31e−6. This comparison includes rounding of
the exported time coordinates.

### Imported planar equilibria and radial Hopf orbits

Select **Your planar model** in the [bifurcation laboratory](../lab/continuation.md?lesson=planar).
Give two distinct state equations and one initial value per state. Each
equation can reference both states and up to four declared parameters.
The worker reconstructs the numerical source after applying the same
4 KiB, line, token and nesting limits as the scalar reader. It checks all
components of the Newton residual using the infinity norm, with a threshold
of 1e−7. Select an equilibrium sample to inspect its measured AUTO
spectrum. The initial sample shows the independently computed Newton
eigenvalues in the starting-equilibrium summary.

Periodic restart is qualified for the displayed radial cubic family,

```text
par mu=-.12,k=2
x'=(mu-(x^2+y^2))*x-k*y
y'=k*x+(mu-(x^2+y^2))*y
init x=.05,y=.03
done
```

The growth parameter crosses zero from below. The first Hopf point must be
at the origin within 1e−5. Positive frequency is restricted to 0.5–3,
and continuation bounds to [−1, 1]. Keep the displayed ordering of terms
and powers for periodic restart. State and parameter names may be changed
within the grammar. AUTO uses 40 collocation intervals with four points
each. At positive growth the radius is sqrt(mu), the period is 2π/k
and the transverse multiplier is exp(−2 mu × period). The exported
orbit records physical time and coordinates. AUTO stops after an accepted step crosses a parameter bound, so the endpoint can lie slightly beyond it. A saved analysis replays
the equilibrium branch, Hopf restart and numerical settings in order.

The browser controls also exercise a damped mechanical fold with
q′=v and v′=a+(q−b)²−kv. At the fold, q=b and a=0. The stable
lower root becomes a saddle on the upper branch. On the Van der Pol
family the origin's eigenvalues cross the imaginary axis at zero
damping, where the system is a center. AUTO can label that crossing
HB. The interface offers its equilibrium spectra, and the radial
family supplies the qualified periodic restart.

### Import and reproduce a scalar analysis

Select **Your scalar model** in the [bifurcation laboratory](../lab/continuation.md).
Paste or upload a scalar polynomial model. The source editor lists the accepted
state and parameter names. The import limit is 4 KiB, four parameters, 64
expression tokens and eight levels of parentheses. Each run follows one
equilibrium branch for at most 100 samples. Newton must produce a finite
equilibrium with an absolute right-hand-side residual of at most $10^{-7}$.

The starter model uses $x'=a+(x-b)^2$. Predict the two equilibria at
$a=-0.16$, $b=0.1$. Continue in `a` and inspect the LP near $(a,x)=(0,0.1)$.
Choose ordinary samples on both sides. The derivative $2(x-b)$ changes sign
at the fold. Then vary `b` at fixed `a` and inspect the translation of the
lower branch. Try a different initial guess to start on the upper branch.

**Save replayable analysis** records the source, initial state, parameter
values, effective AUTO numerics, ordered restarts, stop reasons and SHA-256
digest of the WebAssembly binary that ran. Version 2 also records the solved
equilibrium or trial measurements, selected solution and endpoints with
their spectra, branch filter and axes. **Reopen saved analysis** computes the diagram again and
checks those fields before displaying it. Numeric checkpoints allow a
difference of $10^{-10}\max(1, |x|)$ for a recomputed value $x$.
Version 1 files retain their original checks. Both formats require the
same engine digest. Download the CSV files separately to archive every
sample and the selected periodic orbit.

To reproduce the calculation with native XPPAUT, save the model and
Python workflow in one directory and run the script with XPP Lab installed.

The public-interface acceptance suite runs all eight lessons and imported
scalar and planar models in Chrome and Firefox. It checks numeric exports,
bounded requests, rejected files, cancellation, keyboard and pointer
selection, and English–Spanish replay in both directions. A native Python
replay compares physical event locations and branch periods across both
browsers. Each Pages deployment repeats the UI suite against the served
development URL. Run the same suite against a
locally served docs build or the deployed development URL:

```sh
node tools/wasm_probe/check_continuation_lab.mjs \
  https://cesarperdomodiaz.github.io/xpplab/dev/lab/continuation/ \
  build/lab-test build/hosted-continuation-check
```
