# Stock XPPAUT numerical qualification

The 197-fixture experiment compares two independent stock builds with the
current XPP Lab batch executable. All three use the same local platform and
the same model files within each comparison. The first run used XPP Lab
`ef43222b2fef1720bd1d521a36f0a9dc27360d5c` (vendor tree
`95b02f8fc40080c2bd7ce8500a877b20436f4141`). Stock 8.0 comes from the
[original import](https://github.com/CesarPerdomoDiaz/xpplab/tree/f48ffdb26936aee638d6720cb3ab865f51af9df8/engine/xppaut).
Stock 8.4.2 comes from the [peeled release tag](https://github.com/Ermentrout/xppaut/tree/497bf97671fed6fcee85ba1f425bda145dc61f5c).

## Corpus

On Linux x86-64 (Ubuntu GCC 15.2.0) and macOS arm64 (Apple Clang 21.0.0),
stock 8.0 and the embedding produced exactly the same 187 numeric outputs
and 10 matching no-output cases. Comparing either to 8.4.2 gave the
following results on each host. [Initial Unix builds and raw outputs](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47315116318)

| Result | Models | Interpretation |
| --- | ---: | --- |
| Identical values | 176 | Every stored output cell matched. |
| Within tolerance | 2 | `ode/sine-circel` and `canonical/sine-circle` use the delayed shift operator. |
| Different | 9 | `ode/dde`, `delay`, `dlog`, `fr`, `junk`, `myret`, `vtst`, `canonical/fp` and `canonical/mackey` all query delayed history. |
| No output | 10 | Both processes returned successfully without a trajectory. |

Tolerance is the maximum over every cell of `abs(x-y)/max(1,abs(x),abs(y))`,
with a threshold of `1e-6`. The report retains exit codes, timeouts, malformed
data, nonfinite values, exact output-file hashes and normalized numerical
hashes separately. A tolerance pass describes the recorded output precision.

On Windows 11 x86-64 (MinGW-w64 UCRT GCC 16.2.0), the current embedding
matched the historical index on all 187 numerical hashes and ten no-output
cases. Its comparison with 8.4.2 yielded the four counts above. Both stock
trees compile unchanged with batch-only X11 and CRT adapters on Windows.
Linux and macOS link their system X11 libraries.

One Windows stock 8.0 run had a nonfinite initial auxiliary in
`canonical/gb_wnet`. Its three state columns, times and **every subsequent
row** matched the embedding. Ten fresh processes per executable produced
nonfinite initial auxiliary values once in 8.0, twice in 8.4.2 and zero
times in the embedding. The `GILL` declaration in `simplenet.c` allocates
its reaction-output array with `malloc` before the initial row reads the
auxiliaries. The qualification recognizes a difference confined to these
five initial auxiliaries. The original run record and raw trajectory
retain the observed nonfinite value. On 7 December the one-molecule
control established that the outputs describe the last event. XPP Lab
now starts them at zero and clears them on absorbing steps. The same
four-file correction passed in separate builds of stock 8.0 and 8.4.2.
[Reaction semantics, reproduction and historical hashes](gillespie-events.md)

### Delayed history

Stock 8.4.2 records the newest history timestamp and evaluates a delayed
argument relative to the actual integrator stage. The previous buffer uses
the step index. For `x′=e x(t−1)` with history `x(s)=exp(s)` and fixed-step
RK4, the exact solution is `exp(t)`. The maximum relative errors through
`t=3` on Windows were:

| Step | Stock 8.0 and default XPP Lab | Stock 8.4.2 and XPP Lab with `DDEHIST=1` |
| ---: | ---: | ---: |
| 0.20 | 0.06532 | 3.97e−5 |
| 0.10 | 0.03213 | 2.54e−6 |
| 0.05 | 0.01593 | 2.63e−7 |

These runs attribute the corpus differences to the transition between the
stock releases. They demonstrate an accuracy gain on this analytical
delay equation. Independent solutions for the nine individual trajectories
would be needed to quantify their accuracy. [Tagged history implementation](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/delay_handle.c)

XPP Lab selectively ports the timestamped, four-sample interpolation as
`@ DDEHIST=1`. Repeated stores at a solver time overwrite that sample.
A positive lag shorter than the current stage offset uses at most one
step of extrapolation. A zero lag retains the upstream newest-sample
convention. The initial grid has three guard steps beyond the rounded-up
maximum lag and at least eight samples. The supported forward fixed-step
methods are Euler, modified Euler, RK4 and Volterra, without global events.
The historical `DDEHIST=0` remains the default. [Python options](../python/simulation.md#options)

On Windows the selected kernel reproduced every stored cell of the nine
delayed models and two delayed-shift models on the original mesh and at
half the integration step. The refined mesh doubles the output stride.
Comparisons use the same physical times to assess each observable. For
`canonical/fp`, halving the step from 0.05 to 0.025 changed the mean late
optical power from 3.7463 to 2.9973. For `ode/myret` the maximum
population balance error stayed below 4e−7. For the Volterra sinusoidal
test the late maximum reference error was about 9.1e−5 on both grids.
These controls distinguish agreement with upstream from convergence of
an individual model. The workflow retains every row and the two-grid
physical-observable report in `stage-history/`. Smooth manufactured
cubic histories additionally test fractional lags, sub-step lags and
the declared maximum at a nonintegral grid boundary.

### Incomplete integrations

Six models stop early in all three engines. Stock 8.0 and 8.4.2 exit
successfully after writing the last retained row. The embedded driver
returns exit code 3 and prints its solver stop time and cause. The corpus
requires that diagnostic for each named model and compares every retained
value with both stock runs. On Windows it also requires the full historical
numerical hash. The JSON run record identifies each `partial` result.

| Model | Solver stop time | Reported cause | Retained rows |
|---|---:|---|---:|
| `ode/cable` | 5.3 | V out of bounds | 106 |
| `ode/dae_ex3` | 0.5 | Solver or delay evaluation failed | 10 |
| `ode/gausvolt` | 8.35 | X out of bounds | 167 |
| `ode/lecwave` | 10.6 | W out of bounds | 212 |
| `ode/lin` | 3.95 | X out of bounds | 79 |
| `tstauto/wcbiwave` | 11.06 | W out of bounds | 1,106 |

`ode/lin` exports only X and Y. Its solver time comes from the driver
diagnostic.

## Scientific controls

The test driver calls the tagged upstream objects with explicit vector
fields. Including `lyapunov.c` in the driver provides access to its
file-local QR computation. The stock executable retains its own entry
point. These results qualify the indicated numerical routines outside the
GUI. Those stock experiments used a standalone driver. The [development API 29 spectrum](lyapunov-spectrum.md) now adopts the qualified tangent integrator.

| Capability | Independent reference and measured result |
| --- | --- |
| Full Lyapunov spectrum | A five-dimensional linear system has ordered rates `(.25,0,−.5,−1,−2)`. At both QR intervals (0.25 and 1), increasing the measurement time from 40 to 160 reduced the maximum rate error from about 1.03e−6 to 2.57e−7 after a 20-unit transient. Two phase-coupled oscillators gave `(0,−0.8)`. The Lorenz flow at (10,28,8/3) gave finite-time rates near (0.89,0,−14.55) in one Windows run. The analytic divergence is −41/3. Checks cover ordering, the finite-time Lorenz leading-rate range and the full-spectrum sum. |
| Hopf criticality | For `z′=(α+2i)z+c zabs(z)²−zabs(z)⁴` at α=0, unit-norm q and the Hermitian pairing ⟨p,q⟩=1 give `l₁=2c/ω=c`. The estimates at `c=−1,0,+1` were −1.0000045, −4.50e−6 and +0.9999955 with frequency 2. The residual at the generalized Hopf quantifies the finite-difference bias. A reliable general-purpose generalized-Hopf classifier must account for derivative error near zero. |
| Phase and amplitude | The radial clock has period π, transverse exponent −0.5 and multiplier exp(−π/2). Its time-phase adjoint is `(−y,x)/2`; the radial Floquet direction and dual normalization also agree. With isotropic diffusion the predicted second-order phase-difference term vanishes. For x-only diffusion at ε=0.02 the full transverse monodromy gives −0.0199938657. First-order error is 6.13e−6 and second-order error is 1.95e−8. This measures the local in-phase rate for that coupling. |
| Other oscillators | The tagged first-order response against the XPP Lab first-order interaction curve differs by at most 0.00177 on van der Pol and 0.00157 on FitzHugh–Nagumo in the Windows run. Independent DOP853 crossings verify the periods. The tagged solver skips a transverse multiplier of magnitude below 1e−10. The planar study below resolves the classic FitzHugh–Nagumo multiplier and both of its moving directions. |
| Delay equilibrium | For `x′=−k x(t−1)`, the four rightmost roots agree with four SciPy Lambert W branches to 1e−8 at `k/(π/2)=0.9,1,1.1`. The public matrix interface agrees with tagged XPPAUT within 1e−9. The Hopf pair is ±iπ/2 and the sampled positive counts are 0,0,2. A nonsymmetric two-lag system checks the returned **right** eigenvectors. Raw residuals and mesh differences are in the scientific JSON. [Public interface, numerical limits and example](../python/analysis.md#delay-equilibrium-spectra) |
| Delay periodic continuation | The genuine delayed oscillator `z′=(a+2.2i−abs(z)²)z+0.2z(t−π/4)` has the exact rotating wave `sqrt(a) exp(2it)`. Pseudo-arclength continuation with degree 3 followed `a=0.6…0.8`. Refining from 12 to 24 intervals reduced the maximum radius error from 1.56e−5 to 9.26e−7. In rotating coordinates the characteristic equation is `λ(λ+2a)+0.04(exp(−λπ/4)−1)²=0`. At the endpoint its nontrivial real root predicts multiplier 0.00983100165; the refined numerical value is 0.00983100063. This covers one branch and one transverse multiplier. Delay branch switching and general delay spectra need separate controls. |

The independent scientific checks use NumPy and SciPy. Their raw tables,
measurement grids, tolerances, operating system, binary hashes and exact
compiler commands accompany each qualification run. The Python check uses
the freshly built public XPP Lab API for the first-order phase comparison.

### FitzHugh–Nagumo transverse Floquet resolution

For an autonomous planar periodic orbit, one Floquet multiplier is one.
Liouville's formula then gives the other multiplier directly. For the
shipped model `v'=v-v³/3-w+I`, `w'=eps*(v+a-b*w)`, integrate
$\log\mu=\int_0^T(1-v^2-\mathrm{eps}\,b)\,dt$ over one period. The study
uses three successively finer XPP Lab RK4 grids and the existing
`Model.limit_cycle` and `Model.adjoint` interfaces. It exports the
time-dependent transverse Floquet direction and its dual in voltage and
recovery coordinates. Run the study from a source checkout with
`python examples/studies/fhn-floquet/fhn_floquet.py --out meshes.json --modes modes`.
[Study script](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/examples/studies/fhn-floquet/fhn_floquet.py) ·
[Tagged isostable selection](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/phase_red.c)

| FHN regime | Period | Reference multiplier | Transverse exponent | Fine-grid error in log multiplier |
| --- | ---: | ---: | ---: | ---: |
| Weak, `eps=25, a=b=I=0` | 1.25977534 | 0.282826994 | −1.00249612 | 1.2e−8 |
| Moderate, `eps=.2` | 21.18721970 | 4.5699501e−7 | −0.68902827 | 6.4e−7 |
| Classic, `eps=.08` | 39.47441498 | 2.2994790e−17 | −0.97053405 | 2.5e−7 |
| Strong relaxation, `eps=.04` | 67.95077492 | 2.8622980e−34 | −1.13665030 | 2.6e−7 |

The last three regimes use `a=.7, b=.8, I=.5`. Rescaling time in the weak
case gives the van der Pol equation with nonlinearity 0.2. The independent
reference detects upward voltage crossings with DOP853 and integrates the
two-column variational system on 32 and 64 short subintervals. Summing
their log determinants avoids extracting a tiny eigenvalue from an almost
rank-one period matrix. The compact report includes the direct matrix
estimate, both numerical refinement differences and the independent
residual. These differences describe measured sensitivity at the stated
resolutions.

Let $S(v,w)=(-w,v)$, $Z$ be the time-phase adjoint and
$\kappa=\log(\mu)/T$. The right mode is proportional to
$\exp(\int_0^t(\mathrm{div}\,f-\kappa)ds)SZ$. Its maximum Euclidean
norm is one. The dual $I$ is proportional to $Sf$ with $I^TR=1$. The
common sign of the modes is arbitrary. Comparing their transport across
64 intervals with independently integrated tangent maps gave maximum
relative residuals below 3.2e−5 over these four controls. Raw mode samples
accompany the full workflow artifact.

For two identical oscillators with voltage-only diffusive coupling at
strengths 0.01, 0.02 and 0.04, the tagged second-order in-phase decay rate
had less than one fifth of the first-order error in the weak and moderate
cases. At strength 0.02, the weak errors were 2.15e−6 and 1.61e−7. The
moderate errors were 2.63e−4 and 2.07e−6. Their reference is the full
antisymmetric variational dynamics. The tagged second-order calculation
continues to skip the classic and strong-relaxation cases. Obtaining the
transverse modes alone does not establish the needed phase-response
correction in those regimes.

The detuned comparison is experimental. It scales the second oscillator's
intrinsic vector field by $1\pm0.0005$ at coupling 0.02 and measures the
locked lag between rising voltage sections in cycles. At positive
detuning the weak first- and second-order predictions were 0.0199943
and 0.0199922 against 0.0199911 observed. With moderate damping they
were 0.0014555 and 0.0014797 against 0.0014183. The second-order
correction increased the moderate section-lag error for both detuning
signs. Section lags and reduced phase differ under coupling, so the
zero-detuning improvement in local decay rate has a narrower scope.

## Patch inventory and adoption boundary

`tests/upstream/inventory.py` fingerprints all top-level C sources and
headers in the three trees with CRLF normalized. It assigns each local
source patch to a subsystem and records unclassified changes for review.
Of 22 locally changed files at the experiment revision, upstream also
modified 18. The four still at their 8.0 source content upstream were
`autlib5.c`, `cv2.c`, `extra.h` and `xAuto.h`. The [function-level fix
register](../upstream-issues.md) gives individual symptoms and reproductions.

| Boundary | Ownership and integration action |
| --- | --- |
| Platform and X11 | Keep null Xlib, UTF-8/CRT and dynamic loading in `engine/platform`. Port new X11 calls behind the adapter. The Windows comparison's extra drawing stubs stop if reached. A batch run provides no GUI evidence. |
| Process globals and error handling | Preserve library initialization, run scope, log capture, queued dialog answers and guarded AUTO exits. Snapshot/restore tests must exercise sequential models and failed runs. |
| Model storage and C API | Upstream owns its float trajectory storage. XPP Lab's `engine/api` owns the ABI, data-copy conventions and model lifetime. Porting the double QR work arrays does not change stored trajectory precision. |
| Parser, event and external callbacks | Review `form_ode.c`, `load_eqn.c`, `extra.*`, `flags.c` and their upstream deltas independently. Use malformed models, event ownership, missing external functions and Unicode paths as controls. |
| Numerical integration | The 8.0 delay contract remains the default. Opt-in stage-relative history is qualified on the fixed-step controls above. CVODE cleanup and Volterra no-history fixes are separate upstream contribution candidates. |
| AUTO and scientific analyses | Preserve restart ownership, point-specific spectra, full-precision diagrams and dimension checks. Extract one tagged kernel at a time behind an adapter with explicit state and callbacks. Verify each using its own controls before exposing it through the API. |
| WebAssembly | Table and compiler parity above cover native hosts. A new browser kernel needs the browser worker's cancellation and memory limits, ABI tests and numerical comparisons against the same analytic controls. |

Rerun the **Stock XPPAUT qualification** workflow manually, or change its
test directory in a PR. The workflow retains compressed raw outputs and
logs as GitHub Actions artifacts subject to repository retention. The
separate compact artifact contains the per-model outcomes, options,
fingerprints, numerical probes and comparison report. The regular CI
still checks the original golden index independently.
