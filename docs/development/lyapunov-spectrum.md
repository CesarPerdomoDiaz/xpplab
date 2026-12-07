# Full Lyapunov spectrum

The development C API, Python, desktop, batch and MCP compute full finite-time
spectra through the same engine call. The [worked Lorenz example](../reference/lyap_spectrum.md)
shows how to reproduce a calculation and export the convergence table.

![Lorenz finite-time exponent convergence, final ranked spectrum and analytical divergence](../images/lyapunov-spectrum.png)

## Mathematical contract

Start at the model's current double-precision initial conditions and initial
time. Evolve the state and a deterministic generic orthonormal frame during
the transient. Discard its log growth, retain its orientation, then measure
for the specified duration. Each natural-log rate is the accumulated log
diagonal of a repeated QR factorization divided by elapsed measurement time.
The output ranks these estimates in descending order at each sample. A rank
can change during the transient approach to a limiting spectrum.

For flows, integrate the augmented orbit and tangent system in double precision
using the tagged Dormand–Prince 5(4) stage formulas. Each component's error
scale is `tol * (1 + max(abs(old), abs(new)))`. The chosen ordinary solver,
output spacing, and stored float trajectory play no part. The central
directional derivative is `(f(t,y+h*q)-f(t,y-h*q))/(2*h)` with
`h=1e-6*(1+norm(y))/norm(q)`. Modified Gram–Schmidt runs twice.
The independent divergence diagnostic takes central differences along the
coordinate axes and uses a trapezoidal time average on QR endpoints.
Refine the QR interval to check quadrature error for variable divergence.
Neither agreement of the sum nor small local integration error establishes
convergence of each exponent.

Maps advance their tangent vectors with the Jacobian of each iterate and
report exponents per iteration. The map time argument advances by one, as
in XPP Lab's native discrete solver. Durations and QR intervals must be
whole iteration counts. A smooth invertible map has a sum related to log
absolute Jacobian determinant. Mean flow divergence is omitted for maps.

The initial transient and measurement each end at the specified time.
The final QR block in each phase can be shorter than the interval. Up to
1,000 double-precision cumulative rows include the measurement endpoint.
The original trajectory is preserved after success or failure. A failed
calculation clears the numerical result table. A near-zero rate carries
its computed sign and magnitude. Extend the transient and measurement
before interpreting it as neutral.

## Qualification

| Control | Independent expectation | Acceptance |
| --- | --- | --- |
| Five-dimensional diagonal flow at its equilibrium | 0.25, 0, −0.5, −1, −2 | At both QR spacings 0.25 and 1, the 160-unit maximum rate error is below 4e−7 and less than 30% of its 40-unit value after transient 20. |
| Phase-coupled oscillators | Synchronous phase is neutral and the difference decays at twice the coupling strength. | At gains 0.4 and 0.6 both rates agree within 2e−7. |
| Lorenz at (10,28,8/3) | Negative constant divergence −41/3, one positive and one neutral direction. | The 150-unit sum and measured divergence each agree within 5e−6, with a leading rate in 0.7–1.1 and second rate within 0.1 of zero. |
| Diagonal map with factors −1.2 and 0.8 | log(1.2), log(0.8) per iteration | Error below 1e−9, including a final three-iterate block. A constant map reports tangent collapse. |
| Time-dependent scalar linear flow | Exact integrated rate from its physical initial time and transient | At each output sample the rate agrees within 2e−8 and the averaged divergence within 1e−12. |

`python/tests/test_lyapunov_spectrum.py` runs the controls against the shared
library. The MCP test checks the spectrum and divergence of a radial clock.
The desktop replay exports every running estimate and compares against the
Python echo. From a development environment with Matplotlib, run
`python tools/plot_lyapunov.py` to regenerate the figure.

## Scope and limits

The adapter accepts 1–32 smooth deterministic states. It checks parsed
equations and fixed quantities for supported arithmetic, elementary smooth
functions, parameters and time. Single-level user functions may receive
fixed values through arguments. A fixed expression may reference earlier
fixed quantities. The modeller must ensure smoothness in the region visited,
including the domains of powers, division, roots and logarithms. Independent
auxiliary output expressions are outside the field calculation. Derived
parameters, events, folding, stochastic terms, table lookups in the field,
networks, algebraic solves, external callbacks and delays are outside the
qualified scope. The bounds are 100,000 QR intervals including the transient,
one million map iterates, and approximately ten million field evaluations.
The state bound applies at accepted steps. Tolerance applies to flows.

The CSV provides running estimates for convergence inspection. It supplies
no confidence intervals. Slowly converging exponents, stiff tangent equations
and unresolved rank loss require further investigation.

## Upstream attribution and changes

Bard Ermentrout's GPLv2 XPPAUT release supplies the tangent integrator,
directional difference, reproducible frame initialization, two-pass QR,
trace estimator and tangent-map step. The [tagged source](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/lyapunov.c)
is preserved independently of the embedded 8.0 engine. The extracted
routines live in `engine/upstream842/lyapunov.c`. The [stock qualification](upstream-qualification.md)
records the separate reference experiment.

XPP Lab supplies the bounded callback adapter, initialization from model
settings, explicit time endpoints, per-iteration map convention, solver
errors and double-precision convergence table. Its existing leading-exponent
operations retain their original semantics. The frozen API 26 candidate
predates this development feature.
