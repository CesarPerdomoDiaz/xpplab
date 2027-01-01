# Scientific validation and performance

## Desktop replay and time steps

The [spring exercise](../learn/projects.md) tests both states against the exact
solution at all 33 stored times. The maximum absolute error fell from
$3.182\times10^{-6}$ to $2.017\times10^{-7}$ after halving the RK4 step.
For the [Lorenz system](../learn/lorenz.md), exact replay succeeded, yet
halving the step changed one state by about 39.51 near time 43.43.
Reproducibility alone cannot guarantee pointwise predictability.

Local medians in milliseconds for five calls after one warm-up on Windows
with Python 3.12.10, using the native engine in a running interpreter.
Columns give the sample count, save with replay, inspection, trusted replay
and the two-run step check. Times exclude desktop worker startup.

```text
project-spring.ode      33     123.03     0.82    112.66    229.06
lorenz.ode           12001     389.38    93.40    196.76    271.54
```

## Earlier integration

[Draft integration #359](https://github.com/CesarPerdomoDiaz/xpplab/pull/359)
extends #357. Use the C engine for production. The main change for
researchers is that a raw solver output, its numerical checks and the
decision to interpret it can now travel together. Missing evidence can
leave a result unresolved even when the numerical solver returned a point.

## Acceptance matrix

The [development log](scientific-integration.md) gives the initial gaps,
failed experiments, measurement revisions and individual corrections.
This table describes what a reviewer can test in the integrated source.
The final run identifiers and outcomes belong to the exact commit on
the pull request. Never combine passes on different revisions to accept
a build.

| Area | Capability to exercise | Independent check and scope |
| --- | --- | --- |
| Numerical reliability | Inspect a checked root, its uncertainty, a bounded trajectory and a fixed-horizon ensemble. | Compare analytic Jacobians, delay root counts and exact finite-step moments. Preserve all 187 XPPAUT trajectories and ten expected empty results. |
| Continuation | Select a traversal, inspect its stop, restart a saved two-parameter curve and launch a periodic orbit from data. | Compare the Wilson–Cowan locus and van der Pol periods to separate calculations. Distinguish a missing label from missing evidence of a crossing. |
| Experiments | Interrupt a grid or a calibration, resume from an archive and revisit selected cells. | Compare against fresh serial runs, independent basin destinations and known-force identification. Preserve failed, pending and unresolved cells. |
| Desktop | Repair a draft, recover a model revision, inspect Range and AUTO, export an annotated figure and data. | Replay generated Python in a new directory. Check numerical CSV and MAT files and inspect hosted screenshots. Verify discrete markers and frozen sets. |
| Python and MCP | Run the same study through NumPy and an agent session, then replay the returned source. | Exercise stdio and in-process requests, invalid inputs, model replacement, partial output and exact sample hashes. |
| Browser and education | Use the English and Spanish lessons, keyboard and touch layouts. Download the source, results and independent replay. | Test Chrome and Firefox, both palettes, numerical exports, accessible controls and executed notebooks. The saddle lesson uses four fixed models or settings. Switch languages within each video and reproduce the [four course exercises](../learn/video-course.md). |
| Experimental Rust | Switch simple real branches, restart a saved periodic family, compare evaluators and parallel studies. | Check both arms, independent orbit and multiplier errors, restart identity, C parity for supported semantics and paired timings. Keep opt-in status. |
| Interoperability | Import supported SBML and NeuroML profiles and preserve source identity. | Require all supported reference values, explicit refusals for unsupported semantics and checks against jLEMS and the Rust library. |
| Engineering | Build the installed packages and the current clients against pinned earlier libraries. | Run platform, recovery, sanitizer, memory, full Python and embedded help checks. Require zero skips in the combined desktop suite. |

## Scientific results

### When a fixed point is credible

In the two 56-case spectral scans the Windows API 38 build resolved
20 flows and 26 maps correctly. It withheld 36 and 30 respectively.
A raw count of zero had missed one unstable flow and four unstable maps.
The controls include neutral modes and strongly coupled coordinates.
The original Newton rows remain available for reproducing XPPAUT.
The sign screen is conservative and does not prove that a nearby root
is unique.

A displacement contour for a map is a zero of a component of
$F(z)-z$. With $F(x,y)=(x/2+1,y/4-3/4)$ the previous intersection
$(-2,3)$ maps to the origin. Both corrected contours pass through
$(2,-1)$, which maps to itself. For a quadratic contour, halving
the grid spacing reduced the largest measured displacement about
fourfold twice. The [command reference](../reference/nullclines.md)
explains the slice and the limits of grid interpolation.

The hardest saddle example deliberately shifts the origin and changes
the units. A raw eigenvalue can look accurate while a corresponding
direction is wrong by 50 degrees. API 38 checks the root correction,
right eigenvector and represented offset separately. A section through
the curved basin boundary had a maximum error of 0.00007472 against
a sampling margin of 0.03125. Halving the time step at fixed offset
reduced the trajectory error from 2.52e−5 to 1.75e−6 and 1.15e−7.
Halving the offset at fixed step reduced the initial gap to the curve
fourfold each time. These measure different sources of error.
All 45 off-boundary starts agreed on replay. The five boundary starts
remained unresolved. See the [experiment and analytic solution](https://github.com/CesarPerdomoDiaz/xpplab/tree/1aab21622118d3fa3368778a63b5028227aa8d34/examples/studies/saddle-boundary).

### Bifurcations and periodic motion

- For the Wilson–Cowan teaching parameters, the oscillatory crossing is
  at zero drive. The frequency is $\sqrt{11}/4$ and the derivative of
  the real part is $39/44$. The observed slope was 0.886363634882.
  The local cubic calculation gives a supercritical Hopf. A separate
  [double-zero calculation](../reference/auto-doublezero.md) finds
  drive −0.827253522757 and bias −0.799085045583. The local candidate
  does not establish a global bifurcation diagram.
- In the sheared family the 45 runs retained 1,020 original rows.
  Of 42 simple crossings, 20 lacked an AUTO Hopf label. The additional
  [crossing calculation](../reference/auto-crossing.md) resolved 36,
  including 14 without that label. Six difficult crossings and three
  neutral controls remained unresolved. A bracket in a measured
  traversal cannot exclude a crossing between unseen samples.
- From a 513-sample van der Pol guess the native solver corrected nine
  orbits at each of 16, 32 and 64 intervals. Independent DOP853 and
  Radau integrations put the finest period error below 3.74e−11 and
  the transverse multiplier error below 2.18e−12. A candidate can
  still span several turns. Verify the waveform and minimal period
  before interpreting a period doubling.
- In the cancellation control, 25 of 81 raw results disagreed with the
  analytic reference. The corrected screen resolved 33 correctly and
  withheld 48. A determinant alone can hide opposite mode errors.
  See [the Floquet report](floquet-screen.md) for mode matching and
  the coverage cost. Separate Rust restart and mesh studies are linked
  from [the experimental backend](rust-edition.md). In that workflow
  the interval count can change at restart. It remains fixed within
  a segment.

### Time, uncertainty and identification

- Of 15 constant-delay controls, nine included an unstable pair missed
  by the raw candidates. The independent count detects missing coverage.
  One case remained unresolved. The check requires explicit constant
  matrices. It cannot certify a general state-dependent delay equation.
- A seeded Ornstein–Uhlenbeck experiment uses 2,048 trials per step at
  1/4, 1/8 and 1/16. The exact Euler recursion predicts each finite-step
  mean and variance. The test checks both against sampling uncertainty
  and separately checks convergence of the mean to the continuous limit.
  A partial trial is excluded from a completed ensemble. Separate exact
  event tests check the random stream and absorption in Gillespie runs.
- In an 81-start comparison, Newton iteration found the same sink as
  forward time in 16 cases, a different sink in 20 and a non-sink in 28.
  Seventeen starts lay on the axis. In a separate curved basin map
  140 samples were consistent and 13 unresolved. Halving the step
  changed no labels, extending the horizon changed eight. A finite
  observation cannot establish an asymptotic basin.
- The return study retained 68 repeatable cells, four unresolved and
  nine excluded. The known-force study used 24 paired replicates and
  three optimizer starts in each of three designs. The unforced
  observations resolved two independent parameter combinations even
  where a nominal fit reported three. Compare the sensitivity evidence
  before interpreting fitted parameters.

### Exchange and reproducibility

The pinned interchange investigation on `c81b769` recorded 41,415 SBML
observations from 292 supported cases, 1,400 explicit refusals and 131
cases without the designated variant. The latter two groups do not
count as passes. For NeuroML, 27 jLEMS runs covered 439,536 state
observations, 79 spikes and 14,094 refractory samples. A separate Rust
comparison checked 41,415 SBML observations and 160,016 NeuroML table
values. These profiles do not imply arbitrary network import. The
combined qualification driver is `tools/qualify_imports.py`.

## Performance measurements

The [hosted measurements](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52752307545)
use source `bc79636890da122d83b34183106776c1c0b9988b` on Linux with
two physical cores and four logical CPUs. These are measurements of
that build. Recompute the table for any new host. The archived reports
retain timings, binary hashes and toolchain details.

Each grid has 35 trials. Six timed runs per worker count follow warm-up,
with numerical library thread counts set to one. All 1,260 observations
passed the analytic checks. The median readiness time of the two-worker
pool was 0.1064 seconds. Cancelling preserved ten results and the serial
resume computed the other 25.

| Steps per trial | Serial median, s | Two workers, s | Serial / parallel | Largest absolute error |
| ---: | ---: | ---: | ---: | ---: |
| 512 | 0.01759 | 0.15434 | 0.114 | 6.89e−8 |
| 524,288 | 2.18102 | 1.31007 | 1.665 | 2.55e−8 |
| 2,097,152 | 8.66625 | 4.61541 | 1.878 | 2.28e−8 |

The experimental Rust comparison alternates execution order for 20
pairs against `55e701afbbc4e9b1a216ae2603e1203ad3cbc268`. Each loaded
measurement batches eight native library calls. A value above one means
the new execution took less time. The last two columns repeat the same
protocol with identical binaries to expose noise.

| Workload | Run ratio | Loaded ratio | Run control | Loaded control |
| --- | ---: | ---: | ---: | ---: |
| Reaction–diffusion, 64 | 0.972 | 0.928 | 1.013 | 0.999 |
| Reaction–diffusion, 256 | 0.982 | 0.933 | 0.996 | 1.000 |
| Forced oscillators, 256 | 1.003 | 1.005 | 0.997 | 1.000 |
| Advection, 1,000 | 1.181 | 1.135 | 1.000 | 1.006 |
| User function, 64 | 0.949 | 0.871 | 1.004 | 1.001 |
| Goodwin | 1.027 | 1.024 | 0.996 | 0.959 |
| Prism | 1.025 | 1.018 | 1.002 | 0.999 |

Advection benefited. The loaded user-function and reaction–diffusion
cases regressed. Several small changes were comparable to control
variation. In the 206-source inventory, 106 eligible originals matched
across the stack and both register evaluators, 71 sources were refused
and 29 were ineligible. Goodwin matched separately. Keep the evaluator
experimental, profile those regressions and repeat the same-binary
controls before any change in defaults.

The [ModelDB comparison](modeldb.md) checks reported values against
stock XPPAUT across 250 external files. Read the default and historical
CVODE results separately. A verified prefix or storage refusal cannot
supply a completed scientific trajectory.

## Reproducing the evidence

Set `XPPLAB_ENGINE` to the absolute path of the built C library and
`PYTHONPATH` to this checkout's `python/src`. Use an environment with
the scientific extras. Choose unused output directories.

```sh
python tests/experiment_workflow.py --out build/science
python tests/experiment_workflow.py --benchmark --out build/timing
python examples/studies/saddle-boundary/study.py --output build/boundary --plot
```

Read `index.json` and the per-study manifests before reusing a result.
The [integration workflow](https://github.com/CesarPerdomoDiaz/xpplab/blob/codex/xpp-scientific-integration/.github/workflows/integration.yml)
records the source revision, tree and raw evidence for each fresh run.
Check the native and Python XML for skipped cases, the original-reference
summary, the per-model parity record, the saved desktop exports, the
independent studies and the pinned client report. Use the corresponding
browser and platform runs for packaging, notebook and memory evidence.
The [handover](handover.md) identifies checks that require a separate
dispatch and the distribution boundary.
