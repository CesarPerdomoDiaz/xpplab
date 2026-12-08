# Running a source model with BDF

`xpplab-bdf` integrates a smooth continuous XPPAUT source model with Diffsol 0.20.3. Select `dense` for nalgebra LU (1–64 states) or `sparse` for faer sparse LU (1–512 states and at most 32,768 structural entries). Both paths use forward-mode automatic differentiation of the source equations. This is a separate Rust executable and library built from a locked, optional workspace. [Solver](src/source.rs) · [Manifest](Cargo.toml)

```sh
cargo build --locked --release --manifest-path rust/qualification/stiff/Cargo.toml --bin xpplab-bdf
rust/qualification/stiff/target/release/xpplab-bdf sparse \
  rust/qualification/stiff/series-rlc.ode 1e-7 1e-12 0,.0001,.001,.01,.1,1
```

The positional arguments are matrix solver, source path, relative tolerance, absolute tolerance and comma-separated observation times. Append a maximum number of accepted steps (default 100,000), then optionally a wall-clock deadline in milliseconds. Use a strictly increasing grid of 2–256 times, starting at zero and ending at or before 10,000. The program uses the model's parameter and initial values. The supplied grid and tolerances govern integration. Only state variables are reported. Maps, events, delay, stochastic, tables, comparisons and nonsmooth functions are outside this source solver's contract.

The single JSON record includes the source SHA-256, labels, initial values, parameter settings, selected factorization, separate tolerances, solver time, observed rows and work counters. Exit 0 means the final requested sample was returned. Exit 3 returns the finite observations completed before a deadline, step limit, model error or solver error. The initial state is included even on immediate cancellation. Input and model-eligibility errors exit 1 with a diagnostic on stderr. Cancellation is cooperative between accepted steps and cannot interrupt a factorization already in progress. Library callers can edit an `Experiment` before solving and supply their own cancellation callback. [CLI](src/bin/xpplab-bdf.rs) · [Retained-prefix and solver tests](tests/source.rs)

## Downloading or rebuilding the executable

In a successful optional BDF workflow run, select `xpplab-bdf-ubuntu-24.04`, `xpplab-bdf-macos-15` or `xpplab-bdf-windows-2022`. Download and extract the Actions artifact. It contains the host ZIP and its SHA-256 file. On Unix, check the outer digest with `shasum -a 256 -c *.zip.sha256`, unpack the ZIP and run `./xpplab-bdf sparse series-rlc.ode 1e-7 1e-12 0,.001,.1,1`. On Windows, compare `Get-FileHash *.zip` with the supplied digest, extract the ZIP, then use `.\xpplab-bdf.exe`. The output is a four-sample JSON trajectory. The ZIP contains the target triple, compiler version, source commit, lockfile, component notices and an internal checksum manifest. These development artifacts expire under the repository's Actions retention policy. [Optional BDF workflow](https://github.com/CesarPerdomoDiaz/xpplab/actions/workflows/rust-stiff.yml)

The matching `xpplab-bdf-corresponding-source` artifact contains a tarball, its digest, the first-party code and the complete locked Cargo dependency tree. Verify the digest and extract the tarball into an empty directory. From that directory, use Rust 1.90 and a host C linker to run `cargo build --offline --locked --release --manifest-path rust/qualification/stiff/Cargo.toml --bin xpplab-bdf`. CI rebuilds from the actual extracted archive with an empty Cargo cache, and replays the series RLC circuit using both factorizations. Each host separately extracts its binary, validates its internal checksums, and exercises complete and step-limited runs. [Package verifier](package.py)

## Numerical qualification

The forced equation, series RLC circuit and spring with fast actuator use closed forms. Robertson and Hodgkin–Huxley use independently expressed right-hand sides and SciPy Radau at relative tolerance 3e−12 and absolute tolerance 1e−14. Each of six problems ran through both Rust solvers and corrected C CVODE at two tolerance pairs and 129 common times. The maximum absolute errors below use the tighter pair (1e−7, 1e−12). The Hodgkin–Huxley row is voltage in mV. Each other row reports the largest error over its states. [Full per-state results and work counts](cycle-iv-windows.json) · [Reproduction driver and budgets](qualify_source.py)

| Model | Dense BDF | Sparse BDF | Corrected CVODE | Accepted steps, dense / sparse |
|---|---:|---:|---:|---:|
| Forced | 3.36e−8 | 3.36e−8 | 1.22e−7 | 105 / 105 |
| Robertson onset | 1.33e−11 | 1.33e−11 | 2.95e−8 | 122 / 122 |
| Robertson to 100 | 1.32e−7 | 1.32e−7 | 3.80e−7 | 280 / 280 |
| Hodgkin–Huxley | 0.00434 | 0.00434 | 0.00541 | 760 / 760 |
| Overdamped series RLC | 1.32e−7 | 1.32e−7 | 2.92e−7 | 202 / 202 |
| Mass, spring and actuator | 4.99e−7 | 4.99e−7 | 4.09e−7 | 222 / 222 |

The same compiler propagates state dependencies through fixed expressions, function arguments and calls. Its conservative pattern includes derivatives that happen to be zero at initialization. Diffsol 0.20.3 uses NaN-marked directions during sparse pattern discovery. The adapter answers those discovery calls from the compiled structure, then supplies numerical Jacobian-vector products throughout integration. Updating Diffsol requires replaying the structural-zero and sparse analytical tests. [Differentiation and structure](../../crates/core/src/analysis/dual.rs)

A parsed 512-state diffusion model with two known eigenmodes produced exactly 1,534 structural entries. Maximum sampled error was 1.038e−7, matching the hand-written sparse control. The optimized WebAssembly module (1,614,556 bytes, SHA-256 `faaa08d18b9b2a9b1600cb5ac0a11d340c17a6b39b27ad9046cbe558933f006e`) executed seven controls in Chromium 158 and Firefox 159, including the parsed source, failure and cancellation. The browser export runs these fixed controls. Running arbitrary source through this optional solver currently uses the native executable or Rust library. [Controls](src/controls.rs) · [Browser runner](browser.mjs)

The isolated lock contains 150 packages. Cargo-audit 0.23.0 checked all targets against 1,629 advisories with no ignores and found zero known vulnerabilities and one maintenance warning. The sparse numerical stack still depends on the archived build-time macro `paste` 1.0.15. RustSec lists no patched version. Keep this backend explicitly selectable while dependency replacement and qualification on additional production models remain open. The primary Rust workspace retains its existing dependency graph. [Database revision](https://github.com/RustSec/advisory-db/commit/35cac1c5054654c38bccc4e77818412dd03f1f3d) · [RustSec advisory](https://rustsec.org/advisories/RUSTSEC-2024-0436.html)

```sh
python rust/qualification/stiff/qualify_source.py \
  --bdf rust/qualification/stiff/target/release/xpplab-bdf \
  --engine build/engine/libxppe.so --output stiff-source.json
```
