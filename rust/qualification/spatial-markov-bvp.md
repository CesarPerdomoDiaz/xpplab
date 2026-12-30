# Spatial fields, finite-step chains and endpoint problems

## Direct spatial coupling

The native evaluator supports `special z=conv(boundary,n,radius,table,root)` and `fconv(boundary,n,radius,table,post,pre,function)` in ordinary fixed-grid models. Each RHS evaluates fixed quantities, then the spatial sums, then derivatives, following XPPAUT’s `my_rhs.c` and `simplenet.c`. For output site i, tap j uses site i+j and raw table entry j+radius. The table’s first 2·radius+1 samples participate. Models supply any normalization or spatial integration factor themselves.

Even boundaries reflect through the endpoint site, periodic boundaries wrap, and zero boundaries omit out-of-domain taps. In a functional convolution the first argument is the neighboring presynaptic value and the second is the local postsynaptic value. Roots can reference consecutive states or consecutive fixed values. Radius must be positive and smaller than the site count. Regenerated parameter-dependent tables take effect on the next evaluation. Direct network lookups in auxiliaries and fixed expressions require historical cached outputs and receive a diagnostic. FFT convolution and other matrix-network operators remain with C.

All three original 200-site Amari fields reproduced the C binary32 trajectory across 2,001 observations. An independent SciPy mirror-boundary calculation differed by at most 4.45e−16 in binary64. The final exponential-kernel bump occupied sites 88–112 and the Gaussian bump sites 84–116. Twelve asymmetric controls independently exercised every boundary, both operators, distinct pre/post roots and parameter regeneration. [Numerical receipt](cycle-v-spatial.json)

## Full Kuramoto run

```sh
xpplab-rs run engine/xppaut/ode/kuramot100.ode --research-work 1526400000 > kuramoto.csv
```

The explicit native budget applies to one ordinary fixed-grid run. It accepts up to four billion work units. The default budget of 128 million applies to ordinary calls and browser clients. Step, output-memory and cancellation limits remain active. The unmodified 100-site source takes 2,000 RK4 steps, 8,000 RHS evaluations and 80 million pair interactions. Its 2,001 × 101 stored cells matched historical C, with a final first-order parameter magnitude of 0.968911302525. A separate O(N) harmonic reduction differed by at most 4.32e−12 across all phases and times.

The measured native CLI took 7.28 seconds including CSV formatting and process startup, and reached 8,941,568 bytes of peak working set. Its binary64 samples required 1,616,808 bytes. The C in-process calculation took 5.16 seconds on the same host. The dominant cost is repeated nonlinear pair evaluation. Streaming those samples would address a different, smaller cost. [Work, timing and memory receipt](cycle-v-spatial.json)

## Finite-step Markov declarations

The `markov NAME N` header takes N rows of N braced expressions. Up to eight chains of 2–16 integer states may accompany an ODE. At every forward fixed step, each chain draws one shuffled Park–Miller uniform number, including absorbing states. The transition probability to an off-diagonal target is its old-state rate multiplied by DT. Targets are scanned in declaration order. The unassigned probability retains the current state. All chains read the same old vector, commit together, then draw any Euler Wiener forcing before the ODE stages. Each experiment owns its stream.

The native solver checks the active row for finite nonnegative rates and total exit probability at most one. A violation ends the run with the preceding valid observations. Fixed RK4 and Euler are qualified, with Euler required for mixed Wiener forcing. Gillespie’s direct method uses a separate continuous-time event clock.

The original Kepler ODE and both shipped thermal ratchets matched C on the short and full grids. Four independent seeds produced 80,000 transitions with exactly the C state sequences. The empirical three-state transition probabilities differed by at most 2.41 conditional standard errors, and the largest stationary occupancy error was 0.00604. [Markov receipt](cycle-v-markov.json)

## Finite-interval boundary-value shooting

```sh
xpplab-rs bvp engine/xppaut/ode/cable.ode --end 1 --grid 128 --tol 1e-10
xpplab-rs bvp engine/xppaut/tstauto/exp.ode --param p0=2 --initial u1=8 --grid 256
```

The explicit BVP command solves one declared boundary equation per differential state. Unprimed state, time and fixed quantities use the left endpoint. Primed states and time use the right endpoint. A regular `run` still performs the source initial-value experiment. Solving an IVP with boundary declarations and correcting an initial guess to satisfy those declarations are separately tested capabilities.

The BVP solver integrates a signed, uniform RK4 mesh, forms a centered finite-difference shooting Jacobian and damps Newton corrections until the maximum endpoint residual decreases. It returns physical mesh times and states, corrected initial values, boundary residuals and numerical work. A singular corrector or unsuccessful line search retains the last accepted shot. A bound crossing during the initial shot retains the valid prefix. The operation has an aggregate work limit, 1–16 states, at most 16,384 mesh intervals, 131,072 stored state values and 32 Newton iterations. It preserves the caller’s initial guesses.

The killed and sealed cable, opposite-end mixed conditions, two Bratu solutions at λ=2, and the forced nonlinear boundary problem were tested on four meshes against independent SciPy collocation. Five also have closed forms. At 256 intervals the largest state discrepancy with collocation was 1.09e−8 on the upper Bratu branch. All six matched C shooting to within 4.77e−7 in stored values. A small endpoint residual measures satisfaction of the discretized equations. Mesh refinement tests discretization error, and separate initial guesses can converge to different branches. This routine treats the interval and parameters as prescribed. Periodic continuation and AUTO’s homoclinic conditions have their own numerical contracts. [Boundary-value receipt](cycle-v-bvp.json)
