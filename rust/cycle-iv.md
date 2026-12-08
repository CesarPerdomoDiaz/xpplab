# Rust Edition Cycle IV

Cycle IV starts at `415926c6ec68436a40cfdd316ed201ece20193f6`. The C engine remains the production reference. The Limit Cyclist’s Goodwin oscillator entered the gallery in `9480d9658544b490f08f08f0550a1f585993a4da`. The original comparison still covers the same 25 classics, 153 ODE sources and 28 AUTO examples. The runner verifies every source against its archived SHA-256. [Contributor review](https://github.com/CesarPerdomoDiaz/xpplab/pull/342) · [Original inventory](qualification/original_sources.py) · [Cycle III evidence](cycle-iii.md)

## Reading the trajectory results

On the measured Windows build, 115 of 206 sources match C on the short numerical grid. At full duration, 96 match every C observation using default settings. Ten more match when Rust uses `--storage grow`, and six match with the historical RK4 event convention. Two reproduce C’s bound-terminated prefixes. The 100-oscillator Kuramoto source matches on the short grid and exceeds the native work budget at its full horizon. Goodwin is a separate gallery case and matches all 10,001 C rows with growing storage. Each comparison includes time, state and auxiliary values at C’s binary32 storage precision. The other 91 original files have individual refusal records. The remaining distance to the 150-model research target is 35 models. [Full per-source results and settings](qualification/cycle-iv-source-corpus.json)

The sigmoid in `bnn` and `wcbiwave` can have a representable value when its intermediate exponential exceeds binary64 range. The checked evaluator recognizes the inverse-logistic form. It preserves the ordinary evaluation order for finite exponentials and evaluates the tail using the reciprocal exponential beyond that range. The source `bnn` completes all 241 rows. The growing biological-wave solution in `wcbiwave` now reaches C’s bound, with 1,106 stored observations. Other invalid intermediate results retain their diagnostics. [Extreme-value tests](crates/core/tests/language.rs)

Six original continuous ODEs also qualify under XPPAUT’s native Cash–Karp QUALRK convention, including forward and backward analytical controls. Source flags with QUALRK remain outside this subset. [QUALRK controls](qualification/qualrk-windows.json)

The six full hybrid comparisons use two independently built C libraries. A passive observer recorded the event index, timestamp and all states before and after each reset without changing the saved C trajectories. The historical Rust route reproduced every one of the 2,647 records exactly in binary64 on the reference platform, including the Lorenz tangent resets. It supports fresh runs with directed, nonterminal source flags and ordered state resets. The default refined RK4 and optional Dopri5 use different crossing conventions. In the drinking-duck RK4 projection, dt = 0.04 produced eight historical dips and seven refined dips. Both finer grids produced three. At dt = 0.01 the last RK4 dip is still about 0.68 time units earlier than the adaptive result. The original source asks for QUALRK with flags. [Ledgers, analytical comparisons and refinement](qualification/cycle-iv-events.json) · [Passive observer](qualification/instrument_flags.py) · [Reproduction driver](qualification/cycle4_events.py)

## Scientific and application parity

| Workflow | Qualified native scope | Retained dependency or limit |
| --- | --- | --- |
| Source and storage | Bounded fixed methods, ordinary functions and uniform formula tables with parameter regeneration, forward growth within the output budget, preserved inactive menu sets and tutorial text | Data-dependent random tables, general external functions, BVP, Volterra, algebraic and Markov workflows use C. Browser storage stays bounded. |
| Adaptive hybrid simulation | Dopri5 dense interpolation, directed guards, ordered or simultaneous resets, terminal output, reset-induced crossings, restart and cancellation | Eight sign-search panels per accepted step can miss grazing contacts and closely spaced crossings. [Controls](crates/core/tests/adaptive_events.rs) |
| Equilibrium continuation | Bounded native pseudo-arclength continuation and smooth planar Hopf criticality with qualified near-Hopf initialization | C AUTO handles general restart files, codimension-two curves, homoclinic, boundary-value and delayed continuation. |
| Periodic continuation and stability | Phase-fixed shooting, variational RK4, monodromy and Floquet multipliers, stable and unstable cycles, bounded periodic pseudo-arclength | Single shooting loses conditioning for strongly unstable orbits. Physical branch comparisons include both square-prism folds and the full original Morris–Lecar source. General periodic collocation, restart, period-doubling and torus classification use AUTO. [Periodic study](qualification/periodic.md) |
| Nonlinear analysis | Finite-time QR spectra for continuous systems and maps, periodic adjoints and first-order phase interaction and locking | Higher-order reductions, global isochron geometry and isostables remain separate. [QR and adjoint controls](qualification/nonlinear.md) |
| Section and control analysis | Directed sampled Poincaré sections with physical coordinates and return intervals and local 1–8 state MIMO linearization, joint input/output ranks and complex frequency response | Sampled sections require resolved crossings between observations. MIMO outputs select measured states, direct feedthrough is zero, and near-singular frequency solves return a diagnostic. [SciPy, C and analytical comparisons](qualification/control_sections.py) |
| Stiff integration | Optional Diffsol dense/sparse BDF packages and Python `bdf_report` with explicit tolerances, current experiment inputs, work diagnostics, retained prefixes and source AD sparsity | Production CVODE and Gear use C. Cancellation is checked between accepted BDF steps. [Optional component and evidence](qualification/stiff/source-bdf.md) |
| SBML and NeuroML | The existing importer writes a single XPPAUT source snapshot. All 292 eligible SBML translations met official tolerances through the Rust ABI. Three NeuroML profiles matched every C observation using historical RK4. | SBML initial assignments can call the C evaluator during translation. Translator support remains confined to its established SBML and isolated-cell profiles. [Model-level results](qualification/cycle-iv-imports.json) · [Official semantic suite](https://sbml.org/software/sbml-test-suite/) |
| Desktop, Python, MCP and browser | Persistent native model handles, ordered and adaptive events, periodic studies, structured source edits. The SDL Run button and model builder support explicit Rust selection. | Dedicated C analyses consume C-owned scientific data. The egui application remains experimental. [Client interfaces](python/README.md) · [Browser limits](browser/README.md) |

Two regressions cover the limits of binary64 arithmetic. The control rank calculation rescales its full matrix before taking column norms. Historical event integration retains the last valid solver time when a step is too small to advance the clock or its right-hand side fails after a reset. [Control tests](crates/core/tests/control_sections.rs) · [Historical event tests](crates/core/tests/legacy_source.rs)

On the contributed Goodwin oscillator, equilibrium continuation locates the oscillatory crossing at a = 5.7434916781, compared with the analytical value 5.7434917750. Independently corrected cycles at a = 7, 6.15 and 5.86 have decreasing amplitude, periods of 3.64970, 3.63475 and 3.62964, and stable transverse multipliers. This three-state result uses shooting and spectral comparison. Native first-Lyapunov-coefficient classification is currently planar. [Goodwin study](qualification/cycle-iv-goodwin.json)

## Reproducing selected workflows

Build the release CLI from `rust/` using the pinned toolchain and the committed lockfile. Run the following commands at the repository root with that binary on PATH.

```sh
xpplab-rs run examples/classics/bouncing_ball.ode --event-mode xppaut8
xpplab-rs run examples/classics/goodwin.ode --storage grow
xpplab-rs section rust/fixtures/harmonic.ode --axis x --direction rising --total 25
```

On the measured Windows workstation the optional checked register evaluator reduced median warm RK4 time by factors of 1.96–3.32 across five generated workloads, 2.39 for the physical prism and 1.47 for Goodwin. Generated C was fastest on the five generated systems. Compilation, process startup, memory and break-even measurements are reported separately. [Four-engine timings and workloads](bench/cycle-iv.md)

## Release and provenance

The independent C-based 0.3.0 backport derives from the frozen source `f55bd0807698e9caa9a1a6c567a1c6fb4ea38b95`. Candidate `a6d8d544a734de9e45db1ce2ddcbf632c6d38a12` keeps the public API at 26 and exposes historical CVODE tolerance routing through `CVODEOLD=1`. Production release and updater activation require a separate maintainer decision. The development workflows distribute experimental artifacts. [Candidate PR and release sheet](https://github.com/CesarPerdomoDiaz/xpplab/pull/343) · [Development PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/344)
