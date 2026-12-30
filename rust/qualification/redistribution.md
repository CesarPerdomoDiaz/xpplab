# Moving periodic collocation nodes

For an autonomous ODE, the existing solver corrects a periodic cubic Hermite
interpolant with Simpson quadrature, the period and a phase constraint.
The optional redistribution step moves nodes after a uniform solve. It
keeps the number of unknowns fixed. A separate [checkpoint
workflow](mesh-restart.md) can adjust the interval count between branch
segments. Polynomial degree remains fixed.

## Run the experiment

From the repository root, build the release CLI and native library from
`rust/`. Set `XPPLAB_RUST_LIBRARY` to the native library for the Python
timings. Use a fresh interpreter for each row.

```sh
cd rust
cargo build --release --locked --offline -p xpplab-cli -p xpplab-native
cargo test --locked --offline -p xpplab-core --test adaptive_mesh -- --nocapture
cargo test --locked --offline -p xpplab-core --test mesh_branch
cd ..
python rust/qualification/adaptive_mesh.py --cli rust/target/release/xpplab-rs
python rust/qualification/mesh_families.py --cli rust/target/release/xpplab-rs --out mesh-results.json
python rust/qualification/adaptive_cost.py 64 0
python rust/qualification/adaptive_cost.py 64 2
```

Append `.exe` to the CLI path on Windows. The independent solver needs
NumPy and SciPy. The cost script needs psutil and the matching XPP Lab
Python package. The Rust wheel supports both native and CLI transports.

```python
import xpplab as xs

with xs.load("examples/classics/vanderpol.ode", backend="rust") as model:
    model.set(x=2, y=0, mu=1)
    orbit = model.periodic_collocation(
        6.6, segments=32, refinements=1, redistributions=2, grid=1024)
    if orbit["termination"] == "completed":
        print(orbit["period"], orbit["normalized_edges"])
        print(orbit["orbit"]["times"], orbit["orbit"]["stability"])
    else:
        print(orbit["message"])
```

Use `--redistributions 2` for `periodic-collocation` or `mesh-branch
--method collocation`. The Python methods `periodic_collocation` and
`periodic_mesh_branch` accept the same count in the range 0 to 4, including
through MCP `scientific_report`. Zero is the default.
Set `refinements=0` for a fixed number of cells in a standalone solve.
Input node arrays are always assumed uniform. The reported normalized edges
include both endpoints. The last state is identified with the first.
Use the actual timestamps for the validation trajectory.

## Monitor and phase

The residual of the cubic derivative against the flow is sampled at a
quarter and three quarters of every interval. Let d be the larger absolute
component residual after division by the initial component scale, which is
at least one. For a smooth resolved solution, the derivative defect of a
cubic scales as the third power of the interval duration h. The monitor
mass is (h d) to the power 1/4. The floor is 10% of the largest mass.
The implementation inverts a cumulative piecewise-linear approximation
and interpolates the previous cubic, including the wrap to node zero.
The monitor can miss narrow features. It supplies no rigorous error bound.

Node zero and the phase plane stay anchored. The new Newton system scales
each duration and its period derivative by the corresponding fraction of
the cycle. Verification integrates each interval separately with the same
number of RK4 steps. On a continued branch the corrected seed determines
the time fractions for the whole trace. The arclength metric uses periodic
trapezoidal weights. No remeshing takes place between predictor steps.

In the Rust core, `branch.checkpoint.as_ref().unwrap().resume(points, cancel)`
repeats the last point with a resolved tangent. Check for `None` on a partial
return. The owned checkpoint includes every node, model data, parameter,
period, phase anchor and normal, incoming border, step and grid. The
incoming border reproduces the tangent solve on either side of a fold.
A checkpoint lives in memory. There is no portable mesh restart file or
AUTO restart import. The existing single-shooting session is separate.

Background on [adaptive collocation](https://doi.org/10.2307/2006301)
and [scaled residual control](https://jnaiam.org/wp-content/uploads/2024/02/A-BVP-Solver-that-Controls-Residual-and-Error.pdf).
This implementation uses its own bounded two-probe monitor.

## Equal resolution results

The variable-speed circle has exact period 2π / 0.6 and transverse
multiplier exp(−0.24 T). Both configurations used 1,024 validation steps,
tolerance 1e-11 and period guess 10.4. The waveform error compares all
samples to the analytic solution at their actual times. The column for
the multiplier gives absolute error.

| Intervals | Moves | Period error | Waveform error | Off-node defect | Integrated defect | Multiplier error | Field evaluations |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 0 | 1.596e-2 | 2.396e-2 | 4.368e-2 | 4.769e-3 | 9.085e-4 | 8146 |
| 16 | 2 | 1.793e-3 | 3.069e-3 | 4.459e-3 | 1.948e-4 | 7.565e-5 | 8434 |
| 32 | 0 | 1.126e-3 | 1.763e-3 | 5.839e-3 | 2.629e-4 | 6.557e-5 | 8482 |
| 32 | 2 | 1.113e-4 | 1.959e-4 | 5.863e-4 | 7.070e-6 | 4.432e-6 | 8930 |
| 64 | 0 | 7.252e-5 | 1.209e-4 | 9.243e-4 | 9.676e-6 | 4.206e-6 | 8962 |
| 64 | 2 | 6.877e-6 | 1.225e-5 | 7.287e-5 | 2.320e-7 | 2.643e-7 | 9858 |

Doubling from 32 to 64 cells reduced period error by factors of 15.5
and 16.2. With the same 64 cells, moving the nodes cost 10% more field
evaluations. The 32-cell moved solve and 64-cell uniform solve cost
8,930 and 8,962 evaluations. The uniform solve had the smaller period
error at that comparable work budget.

Local Windows x64 release build with Rust 1.100.1 MSVC and Python 3.11.7,
including transfer of the full report. Load includes model preparation after
imports. Warm time is the median of 11 further calls. Peak working set
covers the entire interpreter process. No compiler time is included.

| Intervals | Moves | Load ms | First call ms | Warm ms | Peak MiB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 0 | 10.15 | 8.61 | 8.09 | 41.07 |
| 16 | 2 | 8.10 | 9.80 | 8.94 | 40.93 |
| 32 | 0 | 8.97 | 9.81 | 9.05 | 41.37 |
| 32 | 2 | 8.85 | 11.08 | 9.95 | 41.20 |
| 64 | 0 | 8.57 | 11.82 | 10.26 | 41.16 |
| 64 | 2 | 8.71 | 14.06 | 13.08 | 41.50 |

## Independent trajectories

SciPy 1.11.4 DOP853 supplied the reference period, initial uniform node
states and the planar divergence integral. The trajectory check starts
a fresh DOP853 solve at the corrected first state and compares all 2,049
output samples. Each pair below gives uniform followed by two moves.

| Model | Cells | Period error | Maximum trajectory error | Log multiplier error | Reported stability |
| --- | ---: | --- | --- | --- | --- |
| Van der Pol, μ = 5 | 128 | 3.16e-3 → 8.95e-7 | 7.82e-2 → 1.44e-4 | 5.09e-2 → 2.12e-5 | unresolved → unresolved |
| FitzHugh–Nagumo, I = 0.5 | 128 | 2.98e-5 → 2.72e-7 | 1.19e-4 → 2.76e-6 | 1.44e-4 → 3.36e-5 | unresolved → stable |
| Square prism, wind = 45 | 64 | 8.09e-7 → 8.14e-7 | 3.61e-6 → 3.64e-6 | 3.50e-8 → 4.60e-8 | stable → stable |

The van der Pol integration mismatch fell from 0.01005 to 5.88e-6.
Keep the unresolved stability flag. In the 114-point prism branch, both
64-cell meshes found two reversals near the stored C AUTO values 54.58189
and 36.80203. The maximum independent node error on selected orbits
increased from 9.25e-6 to 1.04e-5. The traces bracket reversals. Fold
localization is separate. The comparison uses the [existing hashed AUTO results](cycle-v-periodic-mesh.json).
The 3D controls exercise a decoupled stable mode and two coexisting
attracting and repelling cycles. Coarsening is available at an explicit
collocation restart. DDE collocation remains open.

## A coupled three-state control

The [coupled clock regression](../crates/core/tests/adaptive_mesh.rs)
sets $q=x^2+y^2-1$, $g=-\alpha q/2+0.4z$ and $w=1+0.8x+0.2z$.
Its equations are

$$
\dot x=gx-wy,\quad \dot y=gy+wx,\quad \dot z=-0.5q-\alpha z .
$$

The unit circle with $z=0$ still has period $T=2\pi/0.6$. Since
$\dot q=2g(1+q)$, the transverse linearization in $(q,z)$ has diagonal
entries $-\alpha$ and off-diagonal entries $0.8$ and $-0.5$.
The exact transverse pair is $\exp[(-\alpha\pm i\sqrt{0.4})T]$.

With 128 intervals, two moves and 1,024 validation steps at $\alpha=0$,
the modulus fell short of unity by 1.11e-6. The maximum local tangent
transport error was 1.99e-8. Using just that maximum gave a false
stable classification. The sum of the segment maxima was 8.13e-7.
The stability margin now includes 32 times that sum for segmented
orbits. Both the maximum and sum are available as
`neutral_transport_error` and `neutral_transport_sum`.
The factor and the absolute floor are unchanged. This check is empirical.
It can withhold a classification, and it cannot bound eigenvalue errors
for an arbitrary ill-conditioned monodromy matrix.

At 128 intervals both tested meshes keep the neutral case unresolved,
resolve the stable and unstable controls at $\alpha=10^{-4}$ and
$-10^{-4}$ respectively, and match the period and both complex multipliers
within 5e-5. A 16-interval initial solve stalled for all three of these
near-neutral cases. The test only qualifies the refined meshes.
