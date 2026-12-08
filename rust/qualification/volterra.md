# Regular scalar Volterra equations

```sh
xpplab-rs run engine/xppaut/ode/voltex1.ode
xpplab-rs run engine/xppaut/ode/voltex2.ode
```

The scalar second-kind solver accepts a forcing expression followed by one signed regular integral. In `u(t)=g(t)+int{K(t,t')*u}`, unprimed time denotes the observation and primed time the historical abscissa. In `int{K(t)#u}`, XPPAUT samples a lag kernel. The source loader selects the Volterra method, and an incompatible ODE method override receives a diagnostic.

The integration uses the historical trapezoidal half-weights at both ends. Since the endpoint term is linear in the unknown, Rust solves its scalar coefficient directly and checks for loss of invertibility. It checks cancellation during the history sum and preserves valid observations on numerical failure. The first stored sample is the input initial value. XPPAUT subsequently initializes internal history from the equation’s forcing at zero. The two values can differ.

The lag cache retains the source’s DT and original parameter values when runtime settings change, matching the C engine API. The direct two-time kernel evaluates with current parameters. Reparse a source with the new DT or kernel parameters to obtain the corresponding new lag cache. The CLI reports `source_lag_dt` for cached kernels. Advancing from zero with the entire history retained supports up to 3,999 intervals, subject to the quadratic work budget. Browser trajectories are limited to 512 intervals. Singular/fractional kernels, nonlinear or coupled integral equations, mixed ODE/integral systems and restarts require other numerical methods.

Four original models matched C on the 32-step grid and all original default observations. Independently halving the mesh gave error ratios from 3.98 to 4.01 for the sine solution in direct and lag forms, the damped solution of the cosine-kernel equation and a manufactured exponential solution with a nonseparable kernel. [Numerical receipt](cycle-v-volterra.json)

The original fourth example labels `exp(4*t)` as the solution. Substitution into its written equation leaves the residual `(1+exp(-(4+t)))/(4+t)`, already about 0.25458 at zero. The original source and its auxiliary are preserved. The manufactured control uses the analytically consistent forcing in a separate fixture. [Original source](../../engine/xppaut/ode/voltex4.ode)
