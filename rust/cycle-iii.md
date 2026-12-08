# Rust Edition Cycle III

The reviewed starting tree is `61dcbb38706a613bcffef367308c7c3a87558511`. The C engine remains the production reference. Rust is an explicitly selected experimental backend. The [source-language report](qualification/source-dynamics.md) describes the active declaration and event conventions. The complete [206-file inventory](qualification/cycle-iii-source-corpus.json) records the inputs, comparison settings, achieved endpoints and refused files. The [Cycle II record](cycle-ii.md) identifies the 65 earlier regression models.

| Collection | Short runs matching C at binary32 | Files examined |
| --- | ---: | ---: |
| Classic gallery | 25 | 25 |
| Original ODEs | 56 | 153 |
| Original AUTO examples | 20 | 28 |
| Total | 101 | 206 |

All 101 received a second comparison at their source defaults. Of those, 83 reached the endpoint with every recorded time, state and auxiliary matching at binary32. Nine more matched when only the Rust storage capacity was increased. Six hybrid models reached the endpoint with convention-dependent differences. One run reproduced a bound-terminated prefix. Two models encountered an overflowing intermediate exponential. The remaining 105 sources have explicit refusal records. A successful integration of an AUTO example exercises its model equations. Special-point and continuation qualification uses separate controls.

## Scientific and application parity

| Function | Current route | Qualified scope or boundary |
| --- | --- | --- |
| Source language and model resources | Rust subset with C comparison | Fixed and auxiliary quantities, functions, ranges, bounded sums, initial expressions, qualified sets, uniform tables and includes. Embedder-authorized resources carry hashes. Forward reads, unsupported export actions and ambiguous declarations receive diagnostics. |
| Fixed-step and discrete dynamics | Rust qualified for named fixtures | Euler, modified Euler, RK4 and discrete maps. Eleven four-engine fixtures cover 9,291 observations. Rotation-map reference has 8,001 rows. |
| Nonstiff adaptive integration | Rust qualified on smooth ordinary ODE controls | BS3(2) and Dormand–Prince 5(4) support signed observation grids, bounds, cancellation and work accounting. Adaptive reset and stochastic workflows have separate qualification requirements. |
| Source events | Rust experimental | Directed brackets, textual sequential reset assignments and a separately named simultaneous convention. Clock, ball and drinking-duck studies exercise event location. Grazing and multiple interior roots lack a guarantee. |
| Stochastic and delayed dynamics | Rust qualified for named conventions | Source Gillespie maps and Euler Wiener streams have independent seeded controls. Constant-retarded source models provide historical and stage-relative options. General Markov declarations, variable lags and history restart need further work. [Four-implementation scenarios](qualification/cycle-iii-source-scenarios.json) |
| Stiff integration | Corrected C CVODE, isolated experimental Rust BDF | C exposes explicit historical tolerance routing. Diffsol remains separately identified and separately built. Windows, Linux and macOS native jobs and the Chromium/Firefox WebAssembly gate passed the portable controls, including a 512-state sparse diffusion solve. Its acceptance and dependency records are in the [portable stiff study](qualification/stiff/cycle-iii.md). |
| Local geometry, equilibria and derivatives | Rust bounded numerical analysis | Scalar and planar fields/nullclines, damped Newton equilibria and local spectra through eight states. Smooth straight-line bytecode also supports an independently checked forward AD Jacobian. Eigenvectors for clustered modes are unresolved. |
| Linearization and feedback | Rust experimental SISO | Measured-state output, local input matrix, numerical controllability/observability rank, steady sensitivity, real distinct pole placement and output-feedback root locus. Continuous LQR accepts positive diagonal Q, scalar R and up to five states. General MIMO and robust control remain C or external-analysis workflows. |
| Equilibrium continuation | Rust experimental predictor/corrector | Up to eight states, normalized bordered tangents, adaptive arclength, restart, localized fold and single-pair oscillatory crossing. The transcritical normal form also produced a real zero-eigenvalue candidate. Nonlinear Hopf criticality, automatic branch switching and codimension-two points require further analysis. |
| Periodic, BVP, homoclinic and delay continuation | Retained C AUTO | Embedded C AUTO provides ordinary periodic collocation and branch workflows. The qualified delay-periodic rotating wave uses the separate stock 8.4.2 probe. A delayed period-doubled daughter branch is still unqualified. |
| Study execution | Persistent Rust ABI through Python, native CLI and MCP | Persistent compiled-model handles, independent experiment ownership, binary64 transfer, deterministic seed assignment, parallel sweeps, equilibrium search and model-aware estimation. The research examples below give the numerical scopes. The separate CLI remains available for isolation. |
| Ordinary application and plotting | Production SDL3/ImGui/ImPlot with experimental Rust execution; experimental egui prototype | Rust model controls, integration, trajectory inspection, time/phase plots, export and session replay. The full production GUI continues to supply the original analysis dialogues. [Desktop qualification](qualification/gui/README.md) |
| Structured source editing | Lossless Rust library and CLI, integrated C editor | Byte partitions, revisions, named scalar edits, atomic symbol operations, undo/redo and dependency diagnostics. Unsupported syntax can be preserved and copied. Full GUI authoring, opaque-block structure and richer edits remain in C. |
| Web | Rust WebAssembly and separate C WebAssembly workers | Bounded local resources, seed, Dopri5, source dynamics, small equilibrium branches, CSV and experiment JSON. C comparisons record both terminations, sample agreement and worker round-trip timings. |
| Remaining original scientific tools | Retained C / external packages | Lyapunov and Floquet analysis, adjoints/phase reduction, spectral and statistical tools, Volterra, DAEs, SBML import, general firing/Poincaré tools and legacy sessions retain their established routes. |
| Platform acceptance | Automated native and browser gates; physical acceptance tracked separately | Cross-platform packages are experimental. Physical Retina verification remains an open hardware task. The frozen candidate archive remains at `f55bd0807698e9caa9a1a6c567a1c6fb4ea38b95`. |

## Numerical controls

Dormand–Prince uses the embedded 5(4) estimate, endpoint-derivative reuse and the Shampine quartic continuous extension. One initial RHS evaluation plus six per attempt accounts for every complete trial. On the driven Duffing grid, 174 observations to +12.629 at relative tolerance 1e−8 gave a maximum error of 7.46e−9 against SciPy DOP853 with 1,153 RHS evaluations. BS3(2) used 10,496 evaluations and reached 6.10e−8. The reverse Dormand–Prince grid reached −12.629 with a maximum error of 1.53e−7. Relative tolerances 1e−4, 1e−6 and 1e−8 were tested in both directions. These are nonstiff results. [Measurements](qualification/cycle-iii-science.json) · [RK45 method and continuous extension](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.RK45.html)

The small dense spectrum routine applies unitary Hessenberg reduction and complex shifted QR, with a bounded iteration count. Each isolated right eigenvector has an explicit residual check. Across 32 seeded matrices of orders 1–8, the largest matched eigenvalue error against SciPy was 1.60e−14. The maximum absolute residual for 109 resolved vectors was 7.11e−15. A repeated eigenvalue has no certified individual vector. The triple-integrator feedback test matched SciPy's continuous Riccati solution within 8.74e−12. Finite-difference derivatives remain the default equilibrium route. Forward AD implements derivative rules for smooth scalar arithmetic, fixed expressions, functions and elementary transcendentals. It refuses conditionals, nonsmooth instructions, table interpolation and undefined derivatives. [Implementation and reproduction](qualification/cycle3_analysis.py)

The three-state fold localized at parameter 5.77e−11, with analytical value zero. The Goodwin oscillator's complex pair crossed at 5.74349167, against analytical 5.74349177 and C AUTO 5.74349177. A mathematical projection of the shipped Morris–Lecar source gave 0.262453468, against the independently evaluated trace-zero condition 0.262453445 and archived AUTO value 0.262463843. Its automatic and centered-difference Jacobians differed by at most 4.59e−10. The receipt identifies both source hashes. A crossing only establishes the local spectral condition. Nonlinear cycle emergence and criticality require their own tests. [Branch and derivative results](qualification/cycle-iii-science.json)

## Reproducible research

Four persistent Python fits to the shipped nonlinear spring recovered the two coefficients from 257 retained C RK4 displacement samples. They converged to 2.00000017 and 1.49999970 with an RMS residual of 1.39e−8. For the shipped square-prism galloping model, native continuation found the linear onset at wind 29.73977757. The analytical onset is 29.73977695. Three finite trajectories through time 32 were compared with an independently written SciPy DOP853 model. The largest Rust state error was 1.05e−7. The established galloping periodic-branch and shooting studies remain separate workflows. In a three-state basin study, all 24 fixed-seed endpoints matched C at binary32. The record distinguishes the dynamical basin from the Newton root found from the same initial guess. [Study script](qualification/cycle3_studies.py) · [Settings and results](qualification/cycle-iii-studies.json)

## Retained C workflows

A failed corrector on the coaster model retained two exportable AUTO points ending in `MX`, restored the model parameter and allowed a subsequent integration. A five-point cap and a separate parameter-bound run both ended in `EP`. The current C and Python interfaces preserve these points but expose no structured reason distinguishing those two stops. The corrected stock 8.4.2 delay-periodic probe recovered the rotating wave with period π on two meshes. Refinement reduced the maximum radius error from 1.56e−5 to 9.26e−7. The refined nontrivial Floquet multiplier differed from the analytical value by 1.02e−9. A delayed period-doubling control with an independently known daughter is still needed. [Native AUTO tests](../python/tests/test_auto.py) · [Stock scientific reference](../tests/upstream/verify_science.py)

The [epidemiology tutorial](../docs/learn/epidemics.md) derives the transcritical threshold of a demographic SIR model, finds both equilibria and checks the branch point with the retained C AUTO engine. Changing the recovery rate shifts the predicted threshold from 0.25 to 0.40.

## Building and editing

The Rust workspace builds offline with its checked-in lockfile. Examples below run from the repository root with `xpplab-rs` on PATH. The source command writes the resulting bytes to standard output. Binary-safe shell redirection or the library's byte slice preserves arbitrary historical input.

```sh
xpplab-rs run examples/classics/duffing.ode --method dopri5 --dt .02 --steps 500
xpplab-rs jacobian examples/studies/nonlinear-spring/spring.ode --initial x=.5
xpplab-rs branch-report examples/studies/square-prism-galloping/prism.ode --vary wind --ds .25 --steps 24
xpplab-rs source examples/studies/nonlinear-spring/spring.ode set setting dt .01
```

The editor partitions all 218 original C round-trip fixtures. It preserves CRLF, LF, comments, trailer bytes and opaque or non-UTF-8 content. The first unrecognized construct owns the remaining source, so a declaration inside an unknown multiline block cannot be mistaken for an editable equation. Symbol-wide operations require a complete, validated scalar namespace and reject collisions, hidden dependencies and removal of referenced declarations. Each edit checks its base revision. Successful undo and redo also advance the revision. The dedicated C editor still handles a broader set of logical items. [Editor tests](crates/core/tests/source.rs)

The next scientific priorities are event-aware adaptive integration with controlled missed-root behavior, complete stiff-backend promotion gates, nonlinear classification and periodic branch continuation, and robust resource provenance in every application entry point. Desktop promotion also needs physical display and accessibility acceptance. [Large-system timings](bench/cycle-iii.md) · [CVODE correction and backport evidence](../docs/development/cvode-tolerances.md)
