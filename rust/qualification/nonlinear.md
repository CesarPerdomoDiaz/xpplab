# Full finite-time spectra and first-order phase reduction

The native Rust API, CLI and application compute full finite-time Lyapunov spectra for smooth flows and discrete maps with one through 32 states. The one-to-eight-state comparisons below document the Cycle IV baseline. The larger frame uses signed Householder reflectors and reports the maximum orthogonality error and second-half rates. A triangular twelve-state map with a known neutral exponent checks the larger path. [Tangent-frame controls](../crates/core/tests/large_spectrum.rs)

For planar attracting cycles the shared report interface also computes phase response, first-order isostable covectors, right Floquet functions, finite-return isochron arms, and post-impulse recovery. The interpolated phase drift supplies both its classified zeros and the reduced integration field. Tests cover tangent and closely spaced zeros in one interpolation interval, the periodic seam, exact locking continua, detuning and coupling down to subnormal magnitudes. [Implementation](../crates/core/src/analysis/periodic/phase) · [Independent full-system recovery comparisons](cycle-v-phase-amplitude.json)

## Reproduce

Build the release Rust CLI, install the development Python package with NumPy and SciPy, and set `XPPLAB_ENGINE` to the matching C engine. From the repository root run

```sh
cargo test --release --manifest-path rust/Cargo.toml -p xpplab-core --test nonlinear
python rust/qualification/nonlinear.py --cli rust/target/release/xpplab-rs --out nonlinear-results.json
xpplab-rs spectrum examples/classics/lorenz.ode --duration 150 --transient 20 --interval .25 --dt .005
xpplab-rs phase-response tests/models/lambda_omega.ode --param w=1.5 --period 4.19 --grid 512
xpplab-rs phase-interaction tests/models/lambda_omega.ode --param w=1.5 --period 4.19 --grid 512 --matrix "1,0;0,1" --lags 128
```

[Measured numerical receipt](cycle-iv-nonlinear.json) · [Periodic shooting qualification and CLI](periodic.md)

## Finite-time QR spectra

The transient evolves the orbit and a deterministic generic orthonormal frame. Measurement retains the resulting frame and discards its transient log growth. Each QR block applies two passes of modified Gram–Schmidt. The logarithms of the positive diagonal magnitudes accumulate per unit elapsed time, or per iteration for a map. The algorithm follows the frame and QR conventions in the tagged XPPAUT 8.4.2 source. The Rust flow advances all tangent columns and the divergence integral at the same fixed RK4 stages. State maps evaluate their Jacobian at each pre-update state, including the correct iteration time. [Retained C full-spectrum contract and upstream attribution](../../docs/development/lyapunov-spectrum.md)

The output ranks rates at each cumulative measurement horizon. A short final block lands on the requested endpoint. The implementation limits the frame to eight states, accepts at most one million integration steps and 100,000 QR intervals, and publishes at most 1,000 cumulative rows. Cancellation, the model's state bound, unresolved frame rank and the instruction budget affect termination. A failure during measurement preserves the last completed QR estimates. The reported rate sum and mean divergence are two separately computed diagnostics. Extending the horizon and refining the integration and QR intervals helps interpret near-neutral directions.

The five-dimensional diagonal flow has exact exponents 0.25, 0, −0.5, −1 and −2. At both QR spacings (0.25 and 1), increasing the measured duration from 40 to 160 reduced the maximum rate error to less than 30% of its former value, with absolute error below 4 × 10⁻⁷. The smooth diagonal map reproduced log(1.2) and log(0.8) per iterate over 63 measured iterates, including the final three-iterate block. Phase-coupled oscillators recovered a neutral common phase and a −0.8 difference mode. An explicitly time-dependent linear test checks the nonzero initial clock, transient and final partial interval against its exact integral.

For the original Lorenz model, the native and retained C control at QR interval 0.25 gave

| Measurement horizon | Rust ranked rates | C ranked rates |
|---:|---|---|
| 60 | 0.92127, −0.03376, −14.55418 | 0.89427, −0.01639, −14.54454 |
| 150 | 0.91494, −0.01339, −14.56821 | 0.92384, −0.00821, −14.58230 |

Both used a 20-unit transient. The C engine used adaptive Dormand–Prince at tolerance 10⁻¹⁰. Rust used a maximum RK4 step of 0.005. At duration 150 the two rate sums agree with analytical divergence −41/3 within 0.00004. Changing the Rust QR interval to 0.5 gave 0.89487, −0.00738 and −14.55415. Endpoint rounding and distinct step sequences can change the state path at this chaotic horizon. These results establish finite-time behavior and the sum identity.

## Adjoint phase and diffusive coupling

The solver corrects a periodic orbit with single shooting, finds the neutral left covector in a bordered system and propagates it backward with the transposes of the individual RK4 step Jacobians. This discrete adjoint avoids inverting a severely contracting one-period matrix. Phase uses model time units. The returned samples satisfy Z(t)·f(x(t)) ≈ 1 and Z(T) ≈ Z(0). The report includes both residuals. A unique resolved attracting cycle and a transverse shooting section are required. The work bound covers both shooting and adjoint propagation.

Independent SciPy DOP853 integrates explicit model Jacobians forward for its monodromy and the continuous adjoint backward along a dense orbit. The retained C control computes XPPAUT's adjoint on four times the Rust mesh resolution. At 512 Rust steps the maximum absolute differences were

| Model | Rust versus SciPy | Rust versus C | Maximum normalization residual |
|---|---:|---:|---:|
| Radial clock with shear | 8.73 × 10⁻⁹ | 5.13 × 10⁻⁶ | 6.66 × 10⁻¹⁵ |
| van der Pol, μ = 1 | 4.35 × 10⁻⁸ | 2.05 × 10⁻⁵ | 3.86 × 10⁻⁸ |
| FitzHugh–Nagumo, ε = 0.2 | 1.80 × 10⁻⁶ | 5.93 × 10⁻⁵ | 7.18 × 10⁻⁸ |

For the radial clock with angular frequency and shear both 1.5, the analytical time phase is (θ − 1.5 log r)/1.5. Its gradient on the cycle agrees with the native adjoint within 1.58 × 10⁻⁹.

The interaction calculation accepts a finite physical coupling matrix K for the force K(x₂−x₁). It averages the phase response dotted with that force over a complete cycle for each of 8–512 phase lags. The lag count must divide the orbit grid. Relative phase drift is detuning + H(−ψ) − H(ψ). Simple sign-changing sampled roots yield stable or unstable lock estimates. Tangent roots, degenerate drifts and multiple roots within one lag interval need refinement. The output labels a whole unresolved locking continuum explicitly.

For identity coupling on the radial clock with shear, the measured interaction differs from the analytical function by 5.14 × 10⁻⁹ and from XPPAUT's measured interaction by 6.57 × 10⁻⁶. The in-phase lock is stable and the half-period lock is unstable. This first-order calculation assumes weak coupling. The general formula-coupling, isochron tracing and higher-order reductions continue to use their existing C controls. [Existing phase and isochron qualification](../../docs/design/isochrons.md)
