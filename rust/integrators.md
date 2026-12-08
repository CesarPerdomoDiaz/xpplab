# Native numerical methods and qualification

## Fixed-step integration

The Rust model executes explicit Euler, the XPPAUT modified Euler predictor/corrector and classical RK4 in binary64. Each differential stage reevaluates fixed expressions with the current time, state and parameters. A discrete map evaluates all next-state expressions on the old state and then updates the vector simultaneously. Negative map DT advances the *same* map with a decreasing iteration coordinate. Inverting a nonlinear map would be a different mathematical operation.

`Experiment::run` follows the qualified XPPAUT batch convention for duration and whole NOUT groups. `run_steps` executes an exact number of internal steps. Both expose requested end, achieved solver time and the retained observations separately. NOUT selects output rows and TRANS suppresses rows by absolute time. Ordinary bound checking evaluates state and auxiliary values at observation points. Step failures, storage exhaustion and cancellation preserve earlier rows. Native storage exhaustion is a distinct status. C may report a different stopping condition or precision. [Source](crates/core/src/simulation.rs) · [Cross-backend controls](crates/experiment/tests/contract.rs)

## Adaptive nonstiff integration

The Rust method `bs32` uses the Bogacki–Shampine embedded 3(2) pair. It accepts the third-order step when the maximum component of the embedded difference scaled by `atol + rtol * max(abs(y_start), abs(y_end))` is at most one. A bounded controller adjusts the internal step. Cubic Hermite interpolation evaluates requested observations in either time direction, including the exact final time. Each completed trial evaluates the RHS four times. Counters separate accepted and rejected steps. Minimum-step failure, nonfinite stages and exhausted budgets retain valid observations and a reason. [Method paper](https://doi.org/10.1016/0893-9659(89)90079-7) · [Implementation](crates/core/src/adaptive.rs)

This explicitly selected method keeps the bytecode cost accounting, cancellable steps, signed observation grid and native partial-result contract in one small implementation. XPPAUT's qualrk, Dormand–Prince methods and CVODE remain available through C. The Rust `ode_solvers` crate provides Dopri5 and Dop853 with dense output and is a candidate for a separate, higher-order comparison. Integrating a library candidate would require mapping its stopping, event, observation, memory and work limits into the same result contract. [Candidate solver APIs](https://docs.rs/ode_solvers/latest/ode_solvers/) · [SciPy independent controls](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.solve_ivp.html)

```sh
cargo test --manifest-path rust/Cargo.toml -p xpplab-core --test integrators
python rust/qualification/adaptive.py path/to/xpplab-rs
```

The versioned van der Pol control compares both states at 173 observation times against SciPy DOP853. Maximum absolute state error fell from 5.73e-4 to 5.43e-6 to 5.39e-8 as relative tolerance decreased from 1e-4 to 1e-6 to 1e-8. Accepted steps rose from 211 to 981 to 4,573. Analytical regressions check exponential decay, backward integration of a manufactured cubic, dense auxiliary observations and minimum-step failure. [Recorded measurements](qualification/adaptive-windows.json) · [Reproducer](qualification/adaptive.py)

## Programmatic hybrid events

`Experiment::hybrid` runs forward RK4 ODEs with trusted Rust guard and reset callbacks. A signed endpoint crossing brackets an event. Bisection reintegrates from the segment's left state to refine the time. The solver restarts from the reset state for the remainder of the step. One reset reads a single immutable pre-event state, and coincident guards apply in declaration order. The hit record retains both sides. A terminal event identifies the one-based guard and its physical time. The routine caps guard count, splits, event records, expression work and output. Its bracket requires a sign crossing, so grazing roots and multiple crossings within a segment require other controls. XPPAUT source-level `global`, secant interpolation and special actions remain on the C path. [Event implementation](crates/core/src/hybrid.rs) · [Regression tests](crates/core/tests/hybrid.rs)

The analytic clock produces seven resets at successive multiples of 0.37. The curved trajectory `x=t²` reaches its terminal surface at sqrt(0.4). The shipped drinking-duck equations were integrated with an explicit rising-angle reset. At DT 0.004 the three dip times were 93.424598, 446.096232 and 798.767544. The independent SciPy DOP853 times were 93.424597, 446.099205 and 798.773816. Radau agreed with DOP853 within 0.000006. DT 0.05 produced ten apparent dips, and DT 0.01 retained three with a final timing error of 0.679. Physical convergence requires resolving the strong force near the lower stop. [Independent event oracle](../tools/wasm_probe/check_hybrid_events.py) · [Original model](../engine/xppaut/ode/duck.ode)

## Constant-delay method of steps

`delay::ConstantDelay::rk4_stage_history` integrates a typed vector RHS with one constant retarded lag at least as large as DT. The user supplies the state at T0 and the history function for earlier physical times. Every RK stage queries the history at its own time minus the lag. Between accepted nodes, cubic Hermite interpolation uses the accepted states and their endpoint derivatives. A bounded deque retains the needed interpolation bracket. A completed N-step run uses 4N + 1 derivative calls. Validation covers state width, finite values, positive forward steps, history storage, observations and work. A cancelled or failed run owns its valid prefix. Arbitrary delay source syntax, shorter and variable lags, neutral equations, discontinuity scheduling, checkpointed history and combined event/delay runs require additional work. [Delay API](crates/core/src/delay.rs) · [Native controls](crates/core/tests/delay.rs)

For `x'=e*x(t-1)` with exponential history, the exact solution is exp(t). Over three lag intervals at DT 0.2, 0.1 and 0.05, maximum relative error was 2.24e-6, 1.40e-7 and 8.72e-9 in Rust. API 30 C stage-relative mode gave 3.97e-5, 2.54e-6 and 2.60e-7. Its default historical convention gave 0.0653, 0.0321 and 0.0159. Both C behaviors remain selectable on the legacy backend. Off-grid cubic trajectories verify stage-time interpolation for lag 0.175 and 0.35 and absolute-time histories with multiple state components. [Upstream reference](../tests/upstream/delay_history.py) · [Cross-engine tests](crates/experiment/tests/contract.rs)

```sh
cargo test --manifest-path rust/Cargo.toml -p xpplab-core --test hybrid --test delay -- --nocapture
cargo test --manifest-path rust/Cargo.toml -p xpplab-experiment -- --include-ignored
```

The second command requires the API 30 engine and isolated worker. [Worker setup](legacy-ffi.md)
