# Checking a trajectory under numerical refinement

From a development checkout with its Python package and shared engine available,
run `python examples/studies/numerical-convergence/study.py`. The program prints a
JSON record of three studies. All simulations start from the original model and
its initial conditions.

| Model | Quantity to compare | Windows development result |
|---|---|---|
| Reduced Hodgkin–Huxley | Voltage at the same 161 times from 0 to 40, with RK4 steps 0.0025 and 0.00125 | Maximum absolute difference 0.004204 voltage units. The Gear control with relative tolerance 1e-7 retained seven samples through 1.5 and reported a failed step at 1.72798449. |
| Drinking duck | Recorded dip times, post-reset state and first-swing angle at integer times through 80 | Both step sizes detected three dips. At step 0.125 they occurred at 93.42458, 446.09894 and 798.77368. The first-swing angle changed by at most 2.99e-7 radians. |
| Delayed optical cavity | Instantaneous power at 50 and trapezoidal mean power on [150, 200] | At steps 0.0125, 0.00625 and 0.003125 the instantaneous powers were 4.09622, 6.46112 and 2.81176. The means were 2.97995, 2.99596 and 2.99407. |

The two finest cavity means differ by approximately 0.00188. This finite
comparison gives no extrapolated limit. These runs use the model's shipped
negative-time history. Changing it defines a different problem. The
[independent DOP853, Radau and optical reference calculations](../../../docs/design/trajectory-differences.md)
give the reference settings, validity intervals and platform-dependent Gear outcomes.

Runtime changes to the integration step and maximum delay now resize the
physical history ring. An invalid replacement grid preserves the previous
step, maximum delay and history, including when a named preset requests
the change. Other assignments in the preset take effect in source order.
For a manufactured ramp with delay 0.75, changing the
step from 0.25 to 0.0625 gives the exact value 1.25 at time 2. The previous
runtime path returned 1.875. The regression compares every sample with a
freshly loaded grid and tests the exact ramp once the delayed state is at
nonnegative time. For a nonconstant prescribed prehistory the stock method
can introduce a one-step offset at early times. Stage-aware interpolation
and method-of-steps accuracy are separate questions.
