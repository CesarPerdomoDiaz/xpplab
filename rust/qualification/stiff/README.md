# Isolated stiff integration study

Diffsol 0.20.3 BDF solved a forced analytical system, Robertson kinetics and the shipped Hodgkin–Huxley model using XPP Lab's native model evaluator. This package has its own Cargo workspace and lockfile. Its results support further qualification as a separately named solver. Callers select the legacy engine explicitly for XPPAUT CVODE, Gear and stiff-method requests. [Measured results](windows.json) · [Study driver](study.py) · [Diffsol](https://github.com/martinjrobins/diffsol)

[Run a source model with dense or sparse BDF, inspect retained output and reproduce the Cycle IV comparisons](source-bdf.md)

[Cycle III portable BDF results, sparse LU, problems and dependency review](cycle-iii.md)

## Cycle II accuracy and work

Each solver returns 129 observations including both endpoints. The forced equation has exact solution `cos(t)` and decay rate 1,000. Independently written Robertson and Hodgkin–Huxley equations use SciPy Radau with relative tolerance 3e−12 and absolute tolerance 1e−14. An additional Robertson grid resolves the initial fast transient. The tight comparison below uses low-level relative tolerance 1e−7 and absolute tolerance 1e−12 in both BDF solvers. Errors are maxima across the full observation grid. C's storage rounds observations to binary32 before export.

| Model and endpoint | Diffsol max error | C CVODE max error | Accepted steps, Rust / C | RHS calls, Rust / C |
|---|---:|---:|---:|---:|
| Analytical forced system, 4 | 3.36e−8 | 1.22e−7 | 105 / 106 | 141 / 165 |
| Robertson onset, 1/64 | 1.33e−11 | 2.95e−8 | 122 / 116 | 177 / 156 |
| Robertson, 100 | 1.32e−7 | 3.80e−7 | 280 / 439 | 507 / 648 |
| Hodgkin–Huxley voltage, 20 ms | 0.00434 mV | 0.00541 mV | 760 / 730 | 1,343 / 990 |

At relative tolerance 1e−4 and absolute tolerance 1e−9 the candidate's voltage error reached 1.179 mV and the corresponding C error reached 1.096 mV. Each candidate state improved on tightening. Both tight solutions located the highest sampled voltage at 2.1875 ms. Across both grids and tolerances, Rust's Robertson concentrations stayed nonnegative and total mass drift stayed below 3.34e−15. The driver enforces per-state regression budgets, improvement on tightening, mass conservation, non-negativity and finite outputs. [All states, rejection counts and bounds](windows.json)

### Historical C tolerance routing (Cycle II)

The Cycle II public C API assigned `TOL` to `TOLER` and `ATOL` to `ATOLER`. The ordinary integrator passes their addresses in that order to a function whose final arguments are named `atol, rtol`. The wrapper passes `rtol, atol` to `CVodeMalloc`. Thus public `TOL` becomes low-level absolute tolerance and public `ATOL` becomes relative tolerance on this CVODE path. The table uses public options reversed to match the low-level pair. [Integrator](../../../engine/xppaut/integrate.c) · [CVODE wrapper](../../../engine/xppaut/cv2.c)

The driver also exercises identical *public* settings. On the long Robertson grid, setting public `TOL=1e−4, ATOL=1e−9` returned a completed C run with minimum concentration −6.624 and maximum error 7.496. With matched internal tolerances the minimum was zero and maximum error was 4.58e−5. All C trajectories in the report matched the shared-library results exactly, including the negative case. [Both settings per trial](windows.json)

The corrected engine now implements the documented routing by default. The current driver explicitly selects corrected and historical modes with identical public settings on each trial. The original measurements above record the Cycle II binary. [Correction, upstream patch and reproduction](../../../tests/upstream/cvode/README.md)

## Implementation and limits

The prototype uses dense nalgebra LU, an initial step hint of 1e−7 and centered directional differences for Jacobian-vector products. Both RHS counters include the calls used for numerical Jacobians. The Rust counter excludes one initial-domain preflight evaluation. The C worker reads the original CVODE statistics from a static library built from the same objects as the shared library. Every static-worker column is checked against an independent run through the shared-library API. The driver also records nonlinear failures and linear setups. Diffsol Jacobian-vector calls and C full dense Jacobians count different operations.

Each memory reading covers one native process including code, runtime, model parsing and stored observations. Windows peak working set was approximately 5.5 MiB for Diffsol and 6.3–6.5 MiB for C in these runs. This measurement is platform- and executable-specific. Separate workers close after each trial. The Cycle II harness capped models at eight states and output at 256 points, and the controller has a 45-second per-worker watchdog. A map and an invalid initial derivative both produced errors. A later invalid derivative identified the state and the failing trial time. No trajectory was emitted in the three refusal cases.

Diffsol and its matrix adapters declare MIT licenses. Nalgebra declares Apache-2.0. The locked Windows native build graph had 96 distinct packages including the two XPP Lab packages. The top-level dependency selects nalgebra and disables default features, but Diffsol's internal adapters still pull in faer 0.24.4. The numerical implementation uses safe Rust. The scalar-only WebAssembly entry point declares one explicit exported symbol. The dependency graph includes platform-specific numerical kernels. The original Cycle II run type-checked WebAssembly. The Cycle III controls execute dense and sparse solves in two browsers. A production backend still requires packaging and performance review, a decision on the dependency advisory, and a trusted sparsity contract for user models. [Pinned dependencies](Cargo.lock) · [Candidate manifest](Cargo.toml) · [Nalgebra](https://github.com/dimforge/nalgebra)

## Dependency advisory review

Cargo-audit 0.23.0 checked all 150 entries in this lockfile against the RustSec snapshot dated 2026-12-07 22:07 UTC, across all targets with no ignored advisories. It reported zero known vulnerabilities and one maintenance advisory. The Windows build uses the unmaintained `paste` 1.0.15 procedural macro through `gemm` and `pulp` in the faer dependency tree. RustSec lists no patched version. Before promoting this solver, review a numerical backend that removes or replaces this build-time dependency, then replay the scientific checks with the resulting lockfile. Repeat the advisory scan at promotion time. [RustSec database revision](https://github.com/RustSec/advisory-db/commit/b5747e8b3a855e37e7667a550df07110e553de13) · [RUSTSEC-2024-0436](https://rustsec.org/advisories/RUSTSEC-2024-0436.html)

## Reproduce from the repository root

Build the ordinary C reference first. Supply its static libraries and shared library from the same build. The Python environment needs NumPy, SciPy and psutil. The commands below use the Windows GNU names from the measured run. On Linux, select the platform's executable paths and shared-library extension and add `-ldl` when linking the static engine.

```sh
cargo build --locked --release --manifest-path rust/qualification/stiff/Cargo.toml
cargo check --locked --target wasm32-unknown-unknown --manifest-path rust/qualification/stiff/Cargo.toml
gcc -std=c11 -O2 -Iengine/api -Iengine/xppaut rust/qualification/stiff/c_work.c \
  build/engine/libxppengine.a build/engine/libxpp_ode_source.a -lm -o c-work.exe
python rust/qualification/stiff/study.py \
  --probe rust/qualification/stiff/target/release/xpplab-diffsol-probe.exe \
  --engine build/engine/libxppe.dll --c-counter ./c-work.exe --output stiff-results.json
```
