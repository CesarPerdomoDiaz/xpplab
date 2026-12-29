# Native periodic orbits and Hopf criticality

The experimental Rust engine corrects a state and an unknown period together. It integrates the model and its variational equations in physical coordinates. It follows smooth autonomous ordinary differential equations with two through eight states. The original planar Hopf controls below are supplemented by three-to-eight-state normal-form calculations, including the Goodwin oscillator and transformed stable-mode controls. C AUTO supplies independent collocation and bifurcation references. [Higher-dimensional Hopf qualification](cycle-v-goodwin-hopf.json) · [Multiple shooting, collocation and localization](periodic-mesh.md) · [Physical mesh continuation](cycle-v-mesh-families.json)

## Reproduce

From the repository root, build the release CLI and set `XPPLAB_ENGINE` to a matching C engine library. The qualification script needs the development `xpplab` Python package, NumPy and SciPy.

```sh
cargo build --release --manifest-path rust/Cargo.toml -p xpplab-cli
cargo test --release --manifest-path rust/Cargo.toml -p xpplab-core --test periodic
python rust/qualification/periodic.py --cli rust/target/release/xpplab-rs --out periodic-results.json
```

A positive displacement maximum gives a physical phase section for galloping. These commands recover the repelling orbit at reduced wind 45 and follow the lower branch through its first and second folds.

```sh
xpplab-rs periodic examples/studies/square-prism-galloping/prism.ode --param wind=45 --initial q=8.8 --period 6.28 --grid 512
xpplab-rs periodic-branch examples/studies/square-prism-galloping/prism.ode --param wind=45 --initial q=4.5 --vary wind --period 6.28 --ds .125 --steps 330 --grid 128
xpplab-rs hopf examples/studies/hopf-criticality/bautin.ode --param a=0 --vary a
xpplab-rs hopf-orbit examples/studies/hopf-criticality/bautin.ode --param a=0 --vary a --amplitude .05
```

The [measured receipt](cycle-iv-periodic.json) records the source and executable digests, independently located periods, numerical errors and AUTO point coordinates. Rust uses binary64 throughout.

## Shooting and stability

The residual contains the flow endpoint minus its starting state and a scalar phase condition. The phase plane passes through the supplied seed, with a unit normal in its velocity direction. A damped Newton corrector solves the bordered system. The solver integrates on normalized time with a fixed RK4 grid. The state transition matrix starts at the identity. A further sensitivity column differentiates the discrete endpoint with respect to the period. Every stage uses the existing forward-mode AD state Jacobian. Sampled tables and unqualified nonsmooth derivatives give an explicit error.

The report includes the closure and phase residuals, phase slope, sampled orbit, monodromy matrix and complex multipliers. It measures the multiplier nearest one and the defect of the velocity as a neutral eigenvector. The infinity-norm condition of the bordered matrix measures sensitivity in the supplied coordinate units. Singular or unrepresentable condition estimates return JSON `null`. Stability uses the transverse multiplier moduli with a resolution band from the neutral defects and matrix scale. An extra unit multiplier gives unresolved stability. A tiny multiplier extracted from a nearly rank-deficient matrix can lose its magnitude to roundoff. In two dimensions the integrated divergence gives an independent estimate of its logarithm.

A period seed can converge to an integer multiple of the fundamental period. The mesh spacing controls discretization error. A small Newton residual checks closure on that mesh. The solver checks velocity orientation and sampled excursion on each side of the phase plane to reject collapsed equilibria and trivial small-period roots. Each run accepts 32–8,192 RK4 steps per period, 1–24 Newton updates and a single bounded evaluator budget. Large unstable multipliers, poor seeds, strongly stiff flows and nearly tangent sections may prevent single shooting from converging.

## Periodic continuation and physical controls

A tangent predictor and bordered pseudo-arclength corrector follow the initial orbit in state, period and one model parameter. A centered parameter perturbation differentiates the fixed-mesh return. Arclength uses the Euclidean metric on the physical coordinates, so unit choices affect step selection. The corrector halves difficult steps and reports confirmed points up to a later work limit, cancellation or correction failure. The upper bound is 512 accepted points. Fold brackets record a reversal in the parameter tangent between adjacent solutions. Higher-codimension classification calls for additional nondegeneracy tests.

Native Rust recovered two attracting cycles separated by one repelling cycle on the original square-prism model. The fresh C AUTO comparison selected by displacement and used the exact wind from each collocation point.

| Reduced wind | Rust peak displacement | Rust transverse multiplier | C AUTO transverse multiplier |
|---:|---:|---:|---:|
| 45.03419846 | 4.55355022 | 0.921999006 | 0.921999005 |
| 45.02803597 | 8.82971478 | 1.177665188 | 1.177665189 |
| 44.92891606 | 11.96593981 | 0.525124621 | 0.525124619 |

At constant RK4 resolution of 128, local cubic interpolation of wind against peak displacement in the two fold neighborhoods gave the following estimates. The application marks the brackets themselves. Interpolation is a separate qualification calculation. C AUTO recovered 54.58189368 and 36.80203033. The fine arclength errors were 0.000051 and 0.000479. The independent physical study also includes Poincaré-return derivatives, Radau and first-harmonic comparisons. [Square-prism study](../../examples/studies/square-prism-galloping/README.md)

| Maximum arclength step | Accepted points | First fold wind | Second fold wind |
|---:|---:|---:|---:|
| 0.25 | 170 | 54.58397809 | 36.80120768 |
| 0.125 | 330 | 54.58194418 | 36.80155174 |

An independent SciPy DOP853 calculation located oriented section crossings and integrated a separately written analytical Jacobian and divergence from the exact phase state returned by Rust. The qualification repeats at 128, 256 and 512 RK4 steps. The table gives the independent period and the maximum absolute difference in monodromy entries at 512 steps.

| Oscillator | Section period | Monodromy error |
|---|---:|---:|
| Weak van der Pol, μ = 0.1 | 6.2871112723 | 1.35 × 10⁻⁹ |
| van der Pol, μ = 1 | 6.6632868593 | 1.27 × 10⁻⁷ |
| FitzHugh–Nagumo, ε = 0.2 | 21.1872197023 | 7.22 × 10⁻⁸ |
| Morris–Lecar, applied current 0.1 | 16.4744998129 | 2.50 × 10⁻⁷ |

The Morris–Lecar qualification loads the complete original `engine/xppaut/ode/lecar.ode`, including its auxiliary declarations, named sets and historical tutorial. Eight periodic points carry applied current from 0.100000 to 0.101971.

## Hopf classification and periodic initialization

Supply a candidate equilibrium and critical parameter. The computation checks a resolved nonzero imaginary pair and a small equilibrium residual. It follows the equilibrium on both sides at two parameter increments to check that the real eigenvalue part crosses with nonzero speed. A unit complex right eigenvector fixes the coefficient's scale. In the corresponding real planar coordinates the first Lyapunov coefficient uses centered differences of AD Jacobians at three scales. This implements the planar form of the Kuznetsov convention used by the retained XPPAUT projection. The classification compares coefficient magnitude with mesh spread and a roundoff estimate. [Kuznetsov, Scholarpedia, equation for a planar Hopf point](https://www.scholarpedia.org/article/Andronov-Hopf_bifurcation) · [Retained C projection and upstream attribution](../../engine/platform/embed/hopf_projection.c)

For the Bautin fixture with angular frequency two, the analytical coefficient equals its cubic parameter. Rust measured −1.000000375 and 0.999999625 for −1 and +1. C measured −1.000001125 and 0.999998875. Both engines classified zero and 10⁻⁸ as unresolved. Regression tests also cover stretched coordinates, nonlinear coordinate changes and a tangential parameter approach. An unresolved coefficient alone gives insufficient evidence for a generalized Hopf point.

The initializer uses the Hopf eigenvector, period 2π/ω and a nonzero amplitude in the real Hopf basis. The radial normal form predicts a parameter offset. A second bordered solve corrects the parameter, state and period together under the prescribed amplitude and phase. The analytical model satisfies a = r⁴ − c r². Successive radii 0.1, 0.05 and 0.025 satisfy this relation on both criticality branches. Independently, the script selects three C AUTO radii on each branch and compares the independently corrected Rust parameter, period and stability.

## Continuation capability matrix

| Operation | Rust native | Retained C AUTO |
|---|---|---|
| Equilibrium continuation and folds | Bounded pseudo-arclength and candidate localization | Reference engine |
| Hopf classification | Smooth planar equilibria with transversality and resolved coefficient | Qualified planar projection on labelled Hopf points |
| Periodic continuation | Bounded single shooting and [mesh continuation with restart](mesh-restart.md) | Collocation, labelled folds, branch restart |
| Hopf-to-periodic initialization | Seeded planar critical point and amplitude constraint | Restart from labelled HB |
| Period doubling | [Crossing localization](periodic-mesh.md), [verified switch](verify-doubling.md) and [opposite-node checks](half-period.md) | Switch from labelled PD |
| Torus and codimension two | [Local torus detection](periodic-mesh.md), further continuation open | Continue with retained engine where qualified |
| Homoclinic and boundary-value branches | Open | Retained engine |
| Delay continuation and AUTO restart files | Open | Retain existing workflows and their documented limits |

[Multiple shooting and collocation](periodic-mesh.md) extend the tested range for strongly unstable and stiff solutions. Preserving AUTO restart data and physical-coordinate comparisons keeps C available for studies outside the bounded native workflow.
