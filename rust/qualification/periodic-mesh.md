# Periodic multiple shooting, collocation and localized bifurcations

Multiple shooting recovered a strongly unstable periodic orbit that the existing single-shooting solver could not follow for a full turn. The two solvers used the same initial physical state, trial period, RK4 grid and equations. Multiple shooting also received 16 independently perturbed node states distributed around the orbit. Its corrected period was 6.28318530725, its transverse multiplier was approximately 4.40315 × 10¹³, and it took three Newton updates. Forward initialization with a single initial state has the same exposure to outward growth as single shooting. The supplied node data are part of the measured advantage. [Machine-readable results](cycle-v-periodic-mesh.json) · [Independent reproduction](periodic_mesh.py)

## Mesh formulation

Each shooting interval has an independent physical initial state. Its integrated endpoint must match the next state, with wraparound on the final interval. A plane through the first supplied node fixes the time phase. Forward-mode derivatives propagate each segment's full state-transition matrix and its discrete RK4 duration derivative. The bordered Jacobian couples adjacent state blocks to the period column. Sparse row storage, pivoted elimination, a fixed per-coordinate scale, row equilibration and a residual-decreasing line search solve the simultaneous equations. The report retains individual node defects, transition matrices, accepted damping factors, residual history, sparse assembly count, minimum scaled pivot and the infinity-norm condition of the equilibrated system. A failed correction reports the last accepted mesh and its available diagnostics. [Implementation](../crates/core/src/analysis/periodic/multiple.rs) · [Sparse solver](../crates/core/src/analysis/periodic/sparse.rs)

The supplied node matrix has one row per interval and one column per source state. The first node is the reference for the phase condition. The core accepts two through eight states, 2–32 shooting intervals, and 32–8,192 total RK4 steps divisible by the number of segments, with at least two steps per interval. Numerical work, line-search attempts and Newton iterations are bounded. The CLI accepts `--nodes 'x0,y0;x1,y1;...'` or a CSV file with numeric rows and no header. The corresponding Rust APIs return both typed data and the shared JSON report. [Report contract](../crates/core/src/periodic_report/mesh.rs)

For the planar radial normal form, the true transverse logarithmic multiplier is 2aT. At a = −25 the native result was −314.15926536. At a = 2.5 it was 31.41592654. The 16-node scaled bordered condition numbers were 29.94 and 93.76, respectively. Mild stable and unstable controls converged with both solvers. Single and multiple condition numbers refer to different matrix dimensions and scaling. They cannot directly rank the methods.

The solver composes variational segment maps and transports the tangent direction using independently evaluated endpoint fields. Orthogonal complements to each tangent give shorter transverse products. The elapsed-time multiplier of an autonomous orbit is identified analytically. In two dimensions the divergence integral supplies the transverse logarithmic multiplier, and the directly projected product is also reported. For the strongly contracting van der Pol case with μ = 12 the independent log multiplier was −442.49347145. The direct projected multiplier varied from 2.28 × 10⁻¹⁹³ to 3.75 × 10⁻¹⁹³ under grid refinement, illustrating the loss of relative precision in small products. Real neutral families and complex neutral pairs have independent controls, return unresolved stability at the crossing, and carry no individual eigenvectors. Beyond the planar identity, a general periodic Schur decomposition for extreme spectra remains open.

## Relaxation and collocation

Independent SciPy DOP853 crossings provided the period and node seeds. A second integration started at the actual corrected state and compared every reported RK4 sample. The coarser μ = 12 case makes the difference between closure and trajectory accuracy visible.

| van der Pol μ | RK4 steps | Shooting nodes | DOP853 period | Period error | Maximum full-grid state error |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 512 | 8 | 6.66328686 | 2.51 × 10⁻⁸ | 8.58 × 10⁻⁸ |
| 5 | 2,048 | 16 | 11.61223067 | 3.35 × 10⁻⁷ | 7.71 × 10⁻⁶ |
| 12 | 4,096 | 32 | 22.15822161 | 1.56 × 10⁻⁵ | 1.73 × 10⁻³ |
| 12 | 8,192 | 32 | 22.15822161 | 1.01 × 10⁻⁶ | 1.12 × 10⁻⁴ |

The bounded collocation solver uses fourth-order Lobatto IIIA with the Hermite–Simpson midpoint eliminated. Each residual uses two endpoint fields and the cubic's midpoint field. Forward-mode derivatives form the two neighboring Jacobian blocks and the period derivative, including the midpoint's dependence on duration. Doubling a uniform mesh samples the old cubic at its midpoints. Each level records collocation residual, period change, aligned node change and the maximum continuous differential defect at both quarter points of every interval. A separate RK4 integration from each final collocation node checks interval matching and supplies the reported trajectory and Floquet data. The report distinguishes that integration defect from the algebraic collocation residual. Up to three refinements, 256 final intervals and 512 free state coordinates are supported. [Collocation equations](../crates/core/src/analysis/periodic/collocation.rs)

On the analytic radial cycle, 8, 16, 32 and 64 intervals gave period errors of 3.21 × 10⁻³, 2.06 × 10⁻⁴, 1.29 × 10⁻⁵ and 8.10 × 10⁻⁷. The corresponding off-node defects fell from 3.51 × 10⁻³ to 7.40 × 10⁻⁶. On van der Pol with μ = 5, even 128 uniform intervals left a maximum independent integrated defect of 0.0101 and an off-node differential defect of 1.20. Small algebraic residuals alone do not establish that a relaxation layer is resolved. AUTO's variable collocation degree, interval redistribution, general boundary and integral conditions and continuation remain available through C. Its original implementation constructs its quadrature and interpolation weights for user-selected collocation points. This native increment shares the existing Rust AD, phase, sparse solve and diagnostics, and uses uniform refinements only. [Original AUTO collocation weights](../../engine/xppaut/autlib1.c) · [Original periodic boundary and integral conditions](../../engine/xppaut/autlib3.c)

## Special points

The existing pseudo-arclength branch first supplies adjacent corrected points. The localizer corrects trial points on a plane transverse to the chord, brackets a scalar crossing and repeats the entire localization with twice as many RK4 steps. Folds use the parameter component of the normalized continuation tangent. An isolated real negative multiplier crossing −1 identifies a local flip. A complex conjugate pair crossing unit modulus away from the real axis identifies a local torus condition. The report includes both mesh results, crossing residual, bracket width, slope, mesh displacement and any isolation failure. Overlapping modes, loss of a bracket or unstable slope under refinement leave an unresolved record. The original branch points survive. Nearby quasiperiodic trajectories require a separate investigation. [Localization algorithm](../crates/core/src/analysis/periodic/branch/special.rs)

| Source and crossing | Native parameter, refined | Independent reference | Parameter change, 128 → 256 steps |
| --- | ---: | ---: | ---: |
| Analytical fold of radial cycles | 0.00000001518 | 0 | 2.29 × 10⁻⁷ |
| Square prism, first fold | 54.5818933614 | 54.5818936767, C AUTO | 2.03 × 10⁻⁶ |
| Square prism, second fold | 36.8020066833 | 36.8020303279, C AUTO | 2.53 × 10⁻⁵ |
| Four-dimensional period doubling | 0.160000000675 | 0.16 analytically, 0.1600000000001 in C AUTO | 1.13 × 10⁻⁸ |
| Four-dimensional torus | 0.200000000067 | 0.2 analytically, 0.1999999999851 in C AUTO | 2.16 × 10⁻⁹ |

The stock C reference continued from Hopf on the original physical model and both original four-dimensional sources. The public `periodic-branch` operation records `special_points`; `localized_folds` contains confirmed periodic folds. The underlying continuation still uses single shooting. [Square-prism source](../../examples/studies/square-prism-galloping/prism.ode) · [Period-doubling fixture](../../tools/wasm_probe/fixtures/period_doubling.ode) · [Torus fixture](../../tools/wasm_probe/fixtures/torus.ode)

For a localized flip, pass the refined state, parameter and period
to the [two-grid switch](verify-doubling.md). The verification uses
parameter derivatives of the critical multiplier. The slope in the
localization record is taken along arclength.

## Reproduction

Build the release Rust CLI and the production C library. With NumPy, SciPy and the source Python package available, run the following from the repository root. Select the corresponding DLL or dynamic-library path on other platforms. All source and executable digests are recorded in the JSON receipt.

```sh
cargo build --manifest-path rust/Cargo.toml --release --locked --offline -p xpplab-cli
cmake -S . -B build/c -DCMAKE_BUILD_TYPE=Release -DXPPS_BUILD_APP=OFF
cmake --build build/c --target xppe --parallel
PYTHONPATH=python/src python rust/qualification/periodic_mesh.py --cli rust/target/release/xpplab-rs --engine build/c/engine/libxppe.so --out build/periodic-mesh.json
```
