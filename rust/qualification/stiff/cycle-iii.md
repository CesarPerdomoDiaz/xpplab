# Portable Diffsol BDF qualification

The optional library exposes `integrate(&Experiment, rtol, atol, times, cancel)` for up to 64 smooth ordinary states, 256 increasing observation times starting at zero, and 100,000 accepted implicit steps. It returns sampled states, solver time, work counters and cancellation status. The solver polls before each step and retains the previously completed observations on cancellation. Domain errors identify the state and time. The experimental crate has its own lockfile and stays outside the distributed native and web packages.

Windows native, Chrome 158 and Firefox 159 executed the same six controls. The desktop and browser programs instantiate Diffsol BDF and solve the systems in binary64. Both browsers loaded a 1,414,250-byte WebAssembly module. The dense 64-state system comes from generated ordinary XPPAUT source. A separate 512-state test constructs the tridiagonal matrix action analytically, enables Jacobian coloring and uses Faer sparse LU. The two-mode diffusion solution checks the rapidly decaying and slow spatial components at eight times. The model-source API uses a dense directional-difference Jacobian. Selecting general sparse source-model execution requires a validated model-to-sparsity mapping.

| Control | Windows native | Chrome / Firefox |
| --- | ---: | ---: |
| Forced stiff solution, maximum error | 3.37e−8 | 3.37e−8 |
| Robertson endpoint/invariant residual | 1.22e−7 | 1.22e−7 |
| 64-state dense diffusion, maximum error | 5.51e−8 | 5.51e−8 |
| 512-state sparse diffusion, maximum error | 1.04e−7 | 1.04e−7 |
| Stop after five accepted steps | Prefix verified | Prefix verified |
| Invalid derivative after t=0.25 | Failure propagated | Failure propagated |

The corrected CVODE, historical CVODE and Diffsol work study used the same public settings throughout. Every C observation from the static work-counter executable matched the independently loaded shared library. The optional CI matrix runs the native controls on Windows, Linux and macOS and the WebAssembly controls in Chromium and Firefox. [Measured errors, work and browser outcomes](cycle-iii-windows.json) · [Native controls](src/controls.rs) · [Browser execution](browser.mjs) · [CI workflow](../../../.github/workflows/rust-stiff.yml)

## Dependency review

The Cycle III refresh checked all 150 locked entries against 1,628 RustSec advisories. It again reported zero vulnerabilities and the unmaintained `paste` advisory. The pinned Diffsol manifest enables both Faer and nalgebra in its internal adapter dependency, even with default features disabled on the application dependency. Changing the top-level solver feature retains the affected path. [Audited database revision](https://github.com/RustSec/advisory-db/commit/c12b32d91533e8987f841fbe08cb8b77da0058fb) · [Pinned Diffsol manifest](https://docs.rs/crate/diffsol/0.20.3/source/Cargo.toml)

For a separate candidate, an isolated manifest pinned `russell_ode = "=5.8.0"`, which implements Radau5. Its 60-entry lockfile eliminated `paste`. The same audit reported four unmaintained packages and one unsoundness advisory for `atty`. It reported zero vulnerability-category entries. This comparison measured dependencies only. Russell numerical performance and portability remain open. The optional package keeps Diffsol isolated pending a reviewed distribution dependency path. [Russell ODE](https://docs.rs/russell_ode/5.8.0/russell_ode/) · [Both audit summaries](cycle-iii-windows.json)

## Reproduction

```sh
cargo test --locked --release --manifest-path rust/qualification/stiff/Cargo.toml
cargo build --locked --release --lib --target wasm32-unknown-unknown --manifest-path rust/qualification/stiff/Cargo.toml
# Set PLAYWRIGHT_MODULE to the installed Playwright module.
BROWSER_ENGINE=chromium node rust/qualification/stiff/browser.mjs rust/qualification/stiff/target/wasm32-unknown-unknown/release/xpplab_diffsol_probe.wasm
BROWSER_ENGINE=firefox node rust/qualification/stiff/browser.mjs rust/qualification/stiff/target/wasm32-unknown-unknown/release/xpplab_diffsol_probe.wasm
```
