# XPP Lab Rust Edition

An opt-in Cargo workspace for native XPPAUT experiments and process-isolated access to the existing C engine. Start with the [examples and measured results](../docs/development/rust-edition.md), [architecture and feature-parity matrix](architecture.md), [legacy ABI audit](legacy-ffi.md), [native benchmark](bench/README.md) and [browser lab](browser/README.md).

## Current development handover

The [Cycle V handover](cycle-v.md) covers native periodic mesh continuation, bifurcation and phase analysis, new source families and the unified application. It includes the scientific parity matrix, reproducible research cases and links to the measured accuracy and performance.

[Check equilibrium stability](qualification/equilibrium-stability.md) compares resolved and withheld signs on nonnormal flows and explains how cancellation affects the evidence.
[Switch at an equilibrium crossing](qualification/equilibrium-switch.md) verifies an affine parent, follows both signed daughter arms and checks the result against analytic curves and C AUTO.
[Verify a period-doubling switch](qualification/verify-doubling.md) compares corrected orbits on two grids with exact solutions, independent return maps and C AUTO.
[Check the two turns of a doubled cycle](qualification/half-period.md) detects loss of separation on an even uniform continuation mesh.
[Start a periodic branch from orbit samples](qualification/mesh-seed.md) uses distributed state guesses on a repelling orbit and uneven time intervals on a stiff oscillator.
[Check a strongly contracting cycle](qualification/mesh-projection.md) compares bounded native transverse projections at matched and increased integration counts.
[Restart a periodic family on a new mesh](qualification/mesh-restart.md) shows how to save a full-node checkpoint, replay it in another process and inspect corrections and resolution diagnostics across two parameter reversals.

The [Cycle IV handover](cycle-iv.md) records the frozen 206-source comparisons, new contributor models, periodic shooting and continuation, full spectra, adjoint phase response, model editing, optional BDF and application interfaces. The [Cycle III handover](cycle-iii.md) preserves the 101-model baseline and the [Cycle II handover](cycle-ii.md) the preceding 65-model baseline.

## Reproduce the first cycle

For code that needs either implementation, `xpplab-experiment` accepts one source snapshot and an explicit backend. Both return ordered state and parameter declarations and binary64 derivatives. The legacy backend verifies its parsed names and defaults against that snapshot. Trajectory consumers choose the backend-specific API so they can handle C's retained prefixes and storage precision. [Rust API example](crates/experiment/README.md)

Use Rust 1.90.0, the pinned and minimum supported toolchain. Run the following in `rust/`. The lockfile contains workspace packages only. Installing the toolchain and the optional WebAssembly target requires network access once.

```sh
cargo fmt --all -- --check
cargo clippy --locked --offline --workspace --all-targets -- -D warnings
cargo test --locked --offline --workspace
cargo build --locked --offline --release --workspace
cargo run --release -p xpplab-cli -- run fixtures/harmonic.ode --dt 0.0078125 --steps 128
```

For the C comparison, build the shared library and worker from the same checkout. The following commands run from the **repository root** on Linux. On macOS use `libxppe.dylib`. On Windows use the UCRT64 compiler for C, the `.exe` suffix for programs, and `libxppe.dll`. Python needs NumPy.

```sh
cmake -S . -B build/c -DCMAKE_BUILD_TYPE=Release -DXPPS_BUILD_APP=OFF
cmake --build build/c --target xppe
cmake -S rust/crates/legacy/worker -B build/worker -DCMAKE_BUILD_TYPE=Release
cmake --build build/worker
export XPPLAB_RUST_ENGINE="$PWD/build/c/engine/libxppe.so"
export XPPLAB_RUST_WORKER="$PWD/build/worker/xpplab-rust-worker"
(cd rust && cargo test --locked --offline --workspace -- --include-ignored)
python rust/qualification/compare.py --rust rust/target/release/xpplab-rs --engine "$XPPLAB_RUST_ENGINE"
```

Supply both `--stock80 PATH` and `--stock842 PATH` for the four-implementation test. Build the first from the original repository import with `tests/build_reference.sh`. The [Rust workflow](../.github/workflows/rust-edition.yml) pins and builds the 8.4.2 reference; the [stock workflow](../.github/workflows/upstream-qualification.yml) includes Windows batch-adapter instructions. The comparison prints source and binary digests, dimensions and errors to standard output. It does not update the historical goldens.

## Check a slow scalar field

The zero of `x'=-rate*x` stays at zero for any positive decay rate.
Use a single cell with its midpoint away from zero to test localization.

```sh
cargo run --quiet --release -p xpplab-cli -- nullclines fixtures/decay.ode --x -0.3,0.7 --cells 1 --param rate=1e-14 --tol 1e-10
```

The CSV should contain one root within `1e-10` of zero. Every sample in this
cell has a residual below that tolerance. Unless the field evaluates to zero
exactly, the scalar search also requires a sign bracket of width at most
`tol * max(1, |x|)`. The scan bisects up to 80 times per crossing and
requires the two endpoint residuals to fall below 1% of the original
maximum. Only straight-line expressions passing the smoothness check
qualify for this approximate test. A conditional or a table requires a
sample that evaluates to zero.

An exact zero can also occur at a jump. On each available side, the
scan probes at 1/256 and 1/65536 of a cell, shortening the cell at the
domain boundary. The inner magnitude must be nonzero and less than half
the outer magnitude. This excludes a sampled plateau and the isolated
zero of `sign(x-.5)`. A small residual at a same-sign minimum is only
a possible contact. For `(x-.3)^2` the local search reaches a zero,
whereas adding `1e-18` leaves an unconfirmed minimum.

The CLI sends unresolved evidence to stderr. Only accepted coordinates
go to CSV. Rust callers can inspect `analysis::field::scan_scalar` for
unresolved brackets, isolated zero samples that failed the decay check,
and possible contacts with signed residuals. These are finite sampling
tests. They cannot prove continuity, isolation or multiplicity. Closely
spaced roots, very flat fields, boundary minima and scales near floating
point resolution can require a narrower domain or independent analysis.

## Development handover, 7 December 2026

| Role | Source or receipt |
| --- | --- |
| Integrated development baseline | `52aa9d8e908959a2322ba4bd59a903ab9787facb` |
| Qualified C scientific source, API 30 | `08344fcae328306867c4e6b5f0a95a534ba71d7b`, tree `d1816bc738c88c0c34428d16581b76aa08e892c1`. [C handover](../docs/development/handover.md) |
| XPPAUT 8.0 and 8.4.2 | Original import `f48ffdb26936aee638d6720cb3ab865f51af9df8` and upstream tag commit `497bf97671fed6fcee85ba1f425bda145dc61f5c` |
| First Rust workspace increment | [ee8afde](https://github.com/CesarPerdomoDiaz/xpplab/commit/ee8afde). [Integrated review and exact tested revisions](https://github.com/CesarPerdomoDiaz/xpplab/pull/339) |
| Frozen 0.3.0 candidate, API 26 | `f55bd0807698e9caa9a1a6c567a1c6fb4ea38b95`. All eight archived packages rehashed successfully against manifest `def7ea2fef05cbedf7f90ae3e108494a646c312f32aa78774e789b84fd99b0c7`. [Candidate receipt](../docs/development/release-0.3.0-candidate.md) |

The Windows four-engine comparison used GCC 16.2.0 UCRT64 and Rust 1.90.0 GNU. Seven fixtures passed with 129 samples each. Every binary32 timestamp and state matched the C API. Independent checks covered six analytic solutions and fourth-order refinement. The acceptance test compares parameter and initial values, RHS at two points, completed termination, step accounting, actual row count, time grid and all output columns. [Per-fixture receipt](qualification/windows-four-engines.json)

Pass `--shipped` to scan all 206 original files in the three top-level model directories. At `ddd8c90704555b197aee1fb0a3b9b38767337373` the native subset accepted 14/25 classics, 8/153 upstream ODE files and 5/28 AUTO examples. All 27 accepted sources passed the short-run C comparison. The suite retains their names as regressions and exercises each additional model that becomes eligible. The AUTO examples are integrated as time-domain systems.

The browser exercised two logistic lesson runs against an identified C WebAssembly binary on Windows. The native benchmark qualified 64 decay and 64 Lorenz trajectories before recording timings. The workspace tests cover parse bounds, per-run cancellation, serial and parallel ordering, an isolated failed sweep case, actual C worker calls and owned results after worker shutdown. [Browser test and timing](browser/README.md) · [Raw native observations](bench/windows-samples.json)

The Windows build study measured clean, unchanged and single-entry-point rebuilds. The edited C CLI rebuilt in 0.346 s median and the Rust CLI in 1.354 s. The Linux native job retains cumulative allocation counts and sampled live heap from both executable paths after the numerical qualification. [Build timings and allocation protocol](bench/build-times.md)

The rebuilt Windows C reference passed all 1,457 Python tests with zero skips and 20 warnings, all 28 applicable CTests, and all 58 desktop-to-Python replays. The Windows installer CTest skipped in this development build. The golden test retained 187 matches and ten expected no-output cases. The frozen package qualification has its own receipt above.

The initial Rust revision passed the native C and Rust jobs on Linux, Windows and macOS. Its hosted browser job stopped during Playwright installation on Ubuntu 26.04. With the browser runner pinned to 24.04, revision `ddd8c90` passed the two-worker comparison in Chromium 145 and Firefox 146. Each browser matched all 804 cells at C storage precision. The separate Linux worker ASan/UBSan job also passed. Experimental CLI packages and a browser bundle are Actions artifacts. [Initial run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47888538041) · [Browser and native checks](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47890055975) · [Worker memory check](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47890055966) · [Final checks](https://github.com/CesarPerdomoDiaz/xpplab/pull/339/checks)

### Priorities recorded at the end of Cycle I

1. Extend fixed and auxiliary expressions with topological ordering, cycle rejection, name resolution and output-column comparisons. Keep a single source grammar and explicit capability checks at each client.
2. Add discrete maps with simultaneous old-state updates, fixed-point and two-cycle controls, before adding hybrid events. Use pre/post-reset values and physical crossing times for the latter.
3. Extend long-run and allocation instrumentation and measure larger workloads, adaptive methods and browser memory before generalizing the timings. Evaluate a streaming endpoint reducer for sweeps.
4. Keep delay periodic continuation, branch switching and native AUTO termination diagnostics on the maintained C workstream. Preserve physical Retina acceptance as a hardware exercise. The Limit Cyclist's proposals for the Goodwin example, epidemiology threshold tutorial and Windows file-opening coverage are tracked separately. [Goodwin](https://github.com/CesarPerdomoDiaz/xpplab/issues/336) · [Epidemiology](https://github.com/CesarPerdomoDiaz/xpplab/issues/337) · [Windows paths](https://github.com/CesarPerdomoDiaz/xpplab/issues/338)

A new scientific capability starts with a reference operation, fixture, units, failure contract and acceptance criterion that both backends can consume. Keep full C behavior available until native qualification covers the operation. Deliberate numerical corrections preserve the previous result, identify the affected versions, and record an independent scientific justification.
