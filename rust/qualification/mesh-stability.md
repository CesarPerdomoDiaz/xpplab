# Checking planar stability on a periodic branch

This optional Rust diagnostic assesses every traced point and each
resolved geometric turn on a [periodic mesh](mesh-restart.md). It
supports smooth autonomous ordinary differential equations with two
states. It leaves the branch, its step selection and its checkpoint
unchanged. C remains the default engine.

## Try a radial fold

The upper and lower cycles meet at $a=-1/4$. The radial equation is
$\dot r=r(a+r^2-r^4)$ and $\dot\theta=1$. At a nonzero cycle the
transverse log multiplier is $2r^2(1-2r^2)T$. The upper cycle attracts,
the lower cycle repels and the cycle at the turn has multiplier one.

```python
import math
import xpplab

source = """par a=-.2
s=x*x+y*y
g=a+s-s*s
x'=g*x-y
y'=x+g*y
init x=.85065080835204,y=0
done"""
with xpplab.Model.from_text(source, backend="rust") as model:
    result = model.periodic_mesh_branch(
        "a", math.tau, -.025, 10, segments=32, grid=256, tol=1e-11,
        turn_tol=1e-6, stability_grid=512,
    )
    study = result["planar_stability"]
    assert study["termination"] == result["termination"] == "completed"
    for point, check in zip(result["points"], study["points"]):
        print(point["parameter"], check["stability"], check["transverse_multiplier"])
    print(study["turns"][0]["message"])
    assert [s["stability"] for s in study["points"]] == ["stable"]*7 + ["unstable"]*3
    assert study["turns"][0]["stability"] == "unresolved"
    tail = model.periodic_mesh_branch(
        points=3, checkpoint=result["checkpoint"], stability_grid=512,
    )
    assert tail["planar_stability"]["points"][0] == study["points"][-1]
```

- In Python or MCP use `stability_grid` on a fresh or restarted
  `periodic_mesh_branch`. On the CLI append `--stability-grid 512`.
  In the browser set **Planar stability grid**. In Rust call
  `branch.planar_stability(512, turns.as_ref(), &cancel)` with an
  optional turn report.
- Supply the **finer** number of integration steps per period. The
  solver also runs half as many. Use 64 to 8,192 fine steps, at least
  four per mesh interval, divisible by twice the interval count. The
  browser caps the fine grid at 1,024. Choose a compatible grid after
  resizing the mesh.
- On native hosts only, the [shorter projection option](mesh-projection.md)
  accepts 2, 4, 8 or 16 blocks per interval and a compatible fine grid
  of up to 16,384 steps. The comparisons below use one block per interval.
- `planar_stability.points` and `.turns` follow the order of the trace
  and `turn_localization.turns`. A completed diagnostic can still
  contain unresolved entries. For these, `transverse_multiplier` is null
  and `message` identifies the reason. The coarse and fine estimates
  remain available when finite.
- The diagnostic has a separate bounded instruction allowance and honors
  cancellation. It retains the assessed prefix if interrupted. Check
  `termination` and both array lengths before using the results.
  `trace_termination`, the trace points and the restart remain available
  if the diagnostic exhausts its budget. If the trace itself stopped
  early, this optional postprocessing is skipped.

## Two estimates on each grid

In the plane, one multiplier follows motion along a regular autonomous
orbit and equals one. Liouville's formula then gives the other
multiplier as $\exp L$, with $L=\int_0^T\mathrm{div}f(x(t))\,dt$.
See [Teschl, Ordinary Differential Equations and Dynamical Systems, Lemma 12.6](https://www.mat.univie.ac.at/~gerald/ftp/book-ode/ode.pdf#page=330)
and the [C engine's planar analysis](../../docs/development/planar-floquet.md).
Resets, explicit time dependence, nonsmooth expressions and higher
dimensions need other analyses.

The [implementation](../crates/core/src/analysis/periodic/mesh_branch/planar.rs)
first rechecks the orbit and phase condition. It integrates each physical
mesh interval from its reported state using classical RK4, automatic
state derivatives and the actual interval duration. A local variational
matrix $P_i$ and divergence integral $L_i$ are computed together. Starting
again at each node limits the distance over which an expanding mode is
propagated. See [Guckenheimer on multiple shooting](https://pi.math.cornell.edu/~gucken/PDF/algorithms.pdf#page=16).

Let $s_i=\|f_i\|_2$ and let $n_i$ be the unit tangent rotated 90 degrees
counterclockwise. For the exact flow $P_i f_i=f_{i+1}$. Expressing $P_i$
in the two oriented tangent-normal frames therefore gives

$$
\det P_i=\frac{s_{i+1}}{s_i}p_i,\qquad
p_i=n_{i+1}^{\mathsf T}P_i n_i.
$$

Thus $\sum_i \log p_i$ supplies a second log multiplier. The speed terms
cancel around the full orbit. Each `projection_error_sum` adds the
absolute local differences between $L_i$ and
$\log p_i+\log s_{i+1}-\log s_i$. This avoids cancellation of opposite
errors on different intervals. Both estimates use the same reported
nodes and RK4 stages, so check the orbit itself on a finer mesh as well.

## Resolution and uncertainty

Both grids record the peak and sum of two additional errors.

1. The endpoint error compares each integrated endpoint with the next
   mesh node. Each component is scaled by the larger of one and its
   maximum absolute value on this orbit, then the maximum is taken.
2. The neutral transport error is
   $\|P_i f_i-f_{i+1}\|_\infty/s_{i+1}$.

Withhold classification if either peak exceeds 1e-4, any of the three
sums exceeds 1e-3 or the two divergence integrals differ by more than
1e-3. A nonpositive or numerically unresolved normal projection also
blocks classification. The projection floor is 128 times machine epsilon
times the largest Euclidean row norm of the local matrix.

The `log_resolution_margin` is the larger of 1e-6 and 32 times the
largest of the Newton tolerance, the absolute grid difference and the
three error sums on either grid. This empirical screen extends the
[existing neutral-transport check](redistribution.md). It supplies no
rigorous error bound or confidence interval. A fine estimate inside
this margin around zero is unresolved. A corrected geometric reversal
always remains unresolved for stability, with a specific warning if
the non-neutral estimate disagrees with that interpretation.

Outside these exclusions, a negative fine log multiplier indicates
attraction and a positive one repulsion. The report also requires a
finite positive binary64 exponential before publishing a multiplier.
Changing the integration grid alone cannot remove errors inherited
from the chosen mesh, phase condition or root correction.

## Independent checks

Run the [qualification script](mesh_stability.py) from the repository root
with NumPy, SciPy and the release CLI. See the [Windows results and
binary hashes](mesh-stability-windows.json) for the numerical controls,
work counts and selected individual comparisons.

```sh
python rust/qualification/mesh_stability.py --cli rust/target/release/xpplab-rs --out mesh-stability.json
```

### Square prism

For each of three collocation meshes, the solver traced 114 points at
arclength step 0.4 and corrected two turns. It used the same grid of 256
steps for the initial solve and 256 and 512 steps for the diagnostic.
Each trace followed its own continuation steps. At each reported wind
a separate MINPACK solve adjusted the amplitude and period to close an
orbit on $v=0$. DOP853 integrated the physical model and its divergence.
The largest closure residual of those independent solves was 2.15e-12
or less. The comparison covers every node and both components, including
the return, of all 342 independently closed cycles.

| Intervals | Largest node error | Largest period error | Largest log multiplier error | Diagnostic work | Total work |
| --- | ---: | ---: | ---: | ---: | ---: |
| 32 | 7.20e-5 | 1.29e-5 | 3.89e-5 | 46,464,264 | 59,113,992 |
| 64 | 4.37e-6 | 8.09e-7 | 2.49e-6 | 48,023,304 | 73,000,872 |
| 128 | 2.80e-7 | 5.06e-8 | 1.70e-7 | 51,141,384 | 100,338,168 |

Each trace had 68 stable and 46 unstable points. Every sign agreed
with the independently closed orbit. The smallest absolute reference
log multiplier at these samples was about 0.00406. The six separately
corrected reversals all remained unresolved. At 128 intervals their
estimated logs were 6.06e-9 and −2.96e-8, inside margins of 1.49e-6 and
3.60e-6. See the [independent turn checks](mesh-restart.md#independent-square-prism-comparison)
for the neutral condition and C AUTO comparison.

The work counter measures model instruction charges. The optional
postprocessing alone used more than half of the total charges in all
three cases. The counter excludes linear algebra, data transport and
the external SciPy verification.

### Van der Pol and radial controls

At each damping value a long DOP853 trajectory supplied the times of
successive maxima. A fresh integration over that period gave the
reference log multiplier. The table compares the first point of each
two-point Rust trace. Multiple shooting used 32 intervals and the
4,096 and 8,192 step diagnostic grids. Collocation used 128 intervals
and the 1,024 and 2,048 step grids. Here the shooting grid denotes the
steps used to correct the orbit.

| Damping | Method | Shooting grid | Absolute log error | Stability |
| --- | --- | ---: | ---: | --- |
| 1 | Multiple shooting | 4,096 | 1.95e-11 | Stable |
| 5 | Multiple shooting | 4,096 | 3.29e-7 | Stable |
| 5 | Uniform collocation | 2,048 | 5.09e-2 | Unresolved |
| 5 | Two seed redistributions | 2,048 | 2.11e-5 | Unresolved |
| 12 | Multiple shooting | 4,096 | 5.70e-4 | Unresolved |
| 12 | Multiple shooting | 8,192 | 3.67e-5 | Unresolved |

At damping 5 redistribution improved the divergence estimate, but the
peak neutral transport error of 6.32e-4 exceeded the screen. At damping
12 the reference log was about −442.49347. The 4,096-step shooting
control missed the log error target of 2e-4. Doubling the shooting grid
recovered the target, but the summed projection discrepancy was still
0.589. With 16 intervals the normal projection lost numerical resolution.
A 128-interval collocation trial at damping 12 stalled in the initial
line search. No stability inference follows from that failed trial.

The [distributed guesses study](mesh-seed.md) subsequently recovered
collocation orbits at damping 12 with explicit time fractions. The
[projection study](mesh-projection.md) resolves the sign on the stiff
shooting control with shorter projections and additional diagnostic
work. The one-block checks and the 2e-4 accuracy target above remain
unchanged.

The [Rust tests](../crates/core/tests/mesh_planar.rs) also exercise
both signs of a near-neutral radial exponent. Log multipliers near
±1.26e-7 remain unresolved. The controls near ±1.26e-3 separate.
Another stiff control produces a positive projected log and a strongly
negative divergence estimate on the same grid. The diagnostic rejects
this disagreement. The [transport tests](../../python/tests/test_periodic_restart.py)
cover invalid grids and models, deterministic restart and recovery after
a stability work limit.
