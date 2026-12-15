# Restarting a periodic family on a new mesh

This is an experimental Rust workflow for smooth autonomous ODEs. The
default XPP Lab engine is C. The mesh remains fixed within each segment.
A saved point can start another segment on the same mesh or, for
collocation, on a finer or coarser one. Choosing the interval count at
restart is also a useful workflow in
[AUTO-07p](https://depts.washington.edu/bdecon/workshop2012/auto-tutorial/documentation/overview%20auto07p%20essentials.pdf).
The record below belongs to XPP Lab's Rust solver and cannot be loaded
as an AUTO solution.

For a fresh branch on an unstable or sharp orbit, try
[distributed guesses and uneven collocation intervals](mesh-seed.md).

## Reproduce a turn

Run from the repository root with the [Rust Python backend](../python/README.md)
installed. Keep the saved JSON, model, input values and any included resources
together. The restored call can run in another process.

```python
import json
import math
from pathlib import Path
import xpplab

source = Path("examples/studies/square-prism-galloping/prism.ode")
seed = {"q": 4.5}
with xpplab.load(source, backend="rust") as model:
    model.set(wind=45)
    first = model.periodic_mesh_branch(
        "wind", math.tau, .4, 26, at=seed, segments=32, grid=384, tol=1e-12,
    )
assert first["termination"] == "completed"
Path("first.json").write_text(json.dumps(first), encoding="utf-8")

saved = json.loads(Path("first.json").read_text(encoding="utf-8"))
with xpplab.load(source, backend="rust") as model:
    model.set(wind=45)
    second = model.periodic_mesh_branch(
        points=47, at=seed, checkpoint=saved["checkpoint"], remesh=64, turn_tol=1e-6,
    )
assert second["termination"] == "completed"
assert second["fold_brackets"] == [[0, 1]]
print(second["mesh_checks"])
turn = second["turn_localization"]["turns"][0]
print(turn["kind"], turn["point"]["parameter"], turn["width"])
```

- With no mesh change, the first point repeats the checkpoint. Count
  this overlap once when stitching segments. With a mesh change, retain
  both representations of the anchor for comparisons. The correction
  can change its parameter and period.
- For automatic selection, replace `remesh=64` with `target_defect=1e-6`.
  The target applies at the anchor only. It can fail if the required
  mesh exceeds the limits. A failed transfer leaves the prior record usable.
- For a [check throughout the segment](#stopping-before-an-under-resolved-point),
  add `guard_defect` on any collocation call.
- For smooth planar systems, add `stability_grid=512` on either call
  for a [two-grid transverse stability check](mesh-stability.md).
  Check grid compatibility with the final interval count.
- `checkpoint_index` is the zero-based index of the last point with an
  oriented tangent, which need not be the last point on partial return.
  Check `termination`, `message` and the index before continuing.
  `restart_sha256` identifies the parent record's binary bytes.
- For MCP use `scientific_report` with `operation="periodic_mesh_branch"`.
  Supply the model path and `values={"wind": 45}` on both calls. Place the
  method arguments above in `options`, including `at={"q": 4.5}`.
  The [wheel check](../python/check_cycle_v.py) replays the generated Python
  and compares the saved and live reports.
- For the CLI use `xpplab-rs mesh-branch MODEL --method collocation
  --vary wind --period 6.283185307179586 --ds .4 --steps 26 --segments 32
  --grid 384 --tol 1e-12 --param wind=45 --initial q=4.5`. Then use
  `xpplab-rs mesh-branch MODEL --checkpoint HEX --steps 47 --remesh 64
  --turn-tol 1e-6 --param wind=45 --initial q=4.5` with the first report's `checkpoint`.
  Pass the hexadecimal value as one argument. Use a subprocess argument
  array or the Python API for long records, especially on Windows.
- Rust callers use `Checkpoint::to_bytes` and
  `Checkpoint::resume_from_bytes` with `MeshChange::Keep`,
  `MeshChange::Intervals(m)` or `MeshChange::TargetDefect(d)`.
  `Method::Multiple` supports keeping its existing discretization.

## What is verified

The [binary format](../crates/core/src/analysis/periodic/mesh_branch/checkpoint.rs)
starts with `XPPMSH01` and uses little-endian 64-bit counts and binary64
numbers. The limit is 11 KiB or 22,528 hexadecimal characters. It stores
the varied parameter index, method, grid, solver settings, period scale,
phase section, normalized edges of a moved mesh, all node coordinates,
period, parameter, incoming border, parameter tangent and next step.
Method tag 6 preserves explicit time fractions supplied without subsequent
redistribution. Readers predating this tag reject such checkpoints.
The experiment fingerprint covers the exact source, dependency hashes,
evaluator, ordered state and parameter names, original input values and
table samples. The trailing SHA-256 checksum detects corruption. Neither
hash authenticates who produced the record.

The decoder checks size, version, dimensions, finite values, grid and mesh
compatibility and the reconstructed phase condition. It then re-evaluates
the entire orbit, section crossing, closure, phase residual and oriented
tangent before returning an anchor. A matching checksum alone cannot
qualify a solution. The [restart tests](../crates/core/tests/mesh_restart.rs)
include deliberately rechecksummed invalid records, changes to a resource
comment, and exact replay on both sides of the analytic fold of
$\dot r=r(a+r^2-r^4)$, $\dot\theta=1$ at $r^2=1/2$, $a=-1/4$.
Binary64 equality is tested for the same build and platform. Floating-point
variation across platforms can change the last bits or prevent revalidation.

The [mesh transfer](../crates/core/src/analysis/periodic/mesh_branch/remesh.rs)
uses a periodic cubic Hermite interpolant for states and a piecewise linear
interpolant for the incoming direction. It normalizes the latter with
periodic trapezoidal weights and corrects on the corresponding arclength
plane with the parameter free. The corrected tangent must have at least
0.5 alignment with the transferred direction and retain the sign of the
parameter slope. A possible fold crossing during transfer is refused.

### Resolution diagnostic

For each component use the larger of one and its maximum absolute value
on the initial anchor as the common scale. The solver compares two maxima
over all intervals and components in those units.

1. `scaled_defect` samples the absolute difference between the cubic's
   derivative and the model RHS at quarter and three-quarter positions,
   multiplied by the physical interval length.
2. `scaled_integrated_defect` measures the mismatch between the next node
   and a local RK4 integration from the current node.

The larger value drives selection. If above target, try doubling the
interval count. When doubling is incompatible, try the largest finer
count below double, then the first compatible count above double.
Repeat until both checks pass or no finer count fits.
If below one sixteenth of the target on the input mesh,
try halving once where permitted. Accept that coarsening only after the
coarser mesh passes both checks. A failed score is visible as
`accepted=false`. Other transfer failures return an error.
`mesh_checks` stores the original anchor and the trials in order.
A forced `remesh` records both diagnostics without enforcing a target.
Moved meshes use [defect redistribution](redistribution.md) when resized.
The saved grid must remain divisible by the interval count with at least
two RK4 steps per interval. Native collocation uses 4 to 256 intervals
and at most 511 nodal values. Browser limits are tighter.

The factor 16 reflects the expected fourth-order scaling of a smooth
cubic's derivative residual times the step. The two samples can miss a
feature, the RK4 check has its own integration error and a small local
defect can accumulate into a large trajectory error. These are empirical
screens. See [Kierzenka and Shampine on residual and error control](https://jnaiam.org/wp-content/uploads/2024/02/A-BVP-Solver-that-Controls-Residual-and-Error.pdf)
for the assumptions behind stronger results.

### Stopping before an under-resolved point

For collocation, set `guard_defect` in Python or `--guard-defect` in
the CLI. Both the initial call and any restart accept it. Rust callers
can pass `TraceOptions` to `continue_mesh`, then use `resume_guarded`
or `resume_from_bytes_with_guard`. This is a per-segment control.
Repeat it on each restart. The segment uses the corrected anchor's
component scales throughout, including after an interval change.

Inspect `defect_guard.checks` for the two scores at each candidate.
With `termination="defect_limit"` the last check records a rejected
candidate. The returned branch, brackets and checkpoint cover the
accepted prefix only. The CLI writes partial JSON and returns status 1.
If the anchor itself failed, no checkpoint is returned. Keep the input
record. A non-null `suggested_intervals` is a compatible count to try,
without assurance the correction or defect check will pass. If there
is no finer compatible mesh, review the original grid and dimensions.
Rerunning the same failed step from the same checkpoint can reproduce
the same limit. Avoid automatic retries without a progress check.

For example, the following branch reaches that limit after three points.
The second call corrects the third point on a finer mesh before continuing.

```python
import math
import xpplab

with xpplab.load("rust/qualification/variable-clock.ode", backend="rust") as model:
    model.set(a=0)
    prefix = model.periodic_mesh_branch(
        "a", math.tau, .25, 8, segments=32, grid=256, tol=1e-11, guard_defect=1e-4,
    )
    assert prefix["termination"] == "defect_limit" and prefix["checkpoint_index"] == 2
    finer = prefix["defect_guard"]["suggested_intervals"]
    assert finer == 64
    tail = model.periodic_mesh_branch(
        points=3, checkpoint=prefix["checkpoint"], remesh=finer, guard_defect=1e-4,
    )
    assert tail["termination"] == "completed"
```

With a grid of 96 the diagnostic suggests 48 intervals. With grid 64
the first three points are still recoverable, but no finer count fits.
The [native and CLI tests](../../python/tests/test_periodic_restart.py)
exercise all three cases.

### Varying-speed clock

On the invariant circle of the [clock model](variable-clock.ode) the
angular velocity is $1+a\cos\theta$. For $|a|<1$ the period is
$2\pi/\sqrt{1-a^2}$. With $u$ the normalized mesh coordinate,
$\phi=2\pi u$ and initial state $(1,0)$, the exact orbit satisfies

$$
(x,y)=\frac{(\cos\phi-a,\sqrt{1-a^2}\sin\phi)}{1-a\cos\phi}.
$$

The [qualification script](mesh_families.py) checks every node and
period from $a=-0.8$ to about $0.84029$, using the actual parameter
of each corrected solution. Each run has ten groups of four new points,
41 distinct points including the seed, grid 384, arclength step 0.25
and Newton tolerance 1e-11. The work includes validation of overlapping
anchors, rejected trials and retries. The automatic paths start at 128
intervals. Each restart can change the count, with an extra restart
whenever the guard rejects a candidate.

| Policy | Charged work | Largest period error | Largest node error |
| --- | ---: | ---: | ---: |
| Fixed 96 intervals | 8,431,140 | 1.52e-5 | 5.51e-6 |
| Fixed 128 intervals | 11,179,740 | 4.83e-6 | 1.75e-6 |
| Anchor target 1e-4 | 7,588,770 | 7.95e-5 | 3.63e-5 |
| Anchor and segment 1e-4 | 11,669,970 | 2.50e-5 | 1.41e-5 |
| Anchor and segment 5e-5 | 12,706,590 | 1.11e-5 | 6.46e-6 |

The 1e-4 guard caught two under-resolved trials between planned
restarts. The extra checks cut both maximum errors by more than half
relative to checking anchors alone. The fixed 128-interval run was more
accurate than either guarded run and used 4.2% less work than the 1e-4
guarded run. This example supports checking for drift when coarsening
and retaining a fixed-mesh control.

## Independent square-prism comparison

Use the [periodic qualification driver](periodic_mesh.py) to generate a
fresh `--auto` input if source bytes differ from the checked-in receipt.
Run the following with a release CLI and NumPy and SciPy installed.
`--auto-settings` additionally needs XPP Lab with the C engine.

```sh
python rust/qualification/mesh_families.py --cli rust/target/release/xpplab-rs --out mesh-families.json --auto-settings
```

On Windows x64, SciPy 1.18.1 DOP853 integrated each orbit from its first
reported node with relative tolerance 2e-12 and absolute tolerance 1e-13.
The largest absolute component difference includes every node and the
return to node zero, including both representations of transferred anchors.
Both traces used grid 384 and an arclength step of 0.4. The chosen restart
points precede the two detected reversals.

| Path | Distinct points | Charged work | Largest node error |
| --- | ---: | ---: | ---: |
| 48 intervals | 114 | 13,454,322 | 2.92e-5 |
| 32 → 64 → 32 intervals | 114 | 13,338,402 | 1.48e-4 |

The restarted path's stage maxima were 1.01e-4, 7.20e-6 and 1.48e-4.
A finer middle segment improved accuracy locally. Coarsening worsened
the maximum error over the full trace. The ratio of charged work was
0.9914. This counter measures model instruction charges including
variational evaluations, validation and restart work. It excludes linear
algebra, interpolation, transport and process startup. It supplies no
wall-clock speedup estimate.

An independent shooting solve on the section $v=0$ required both states
to return and the integral of the planar divergence to vanish. At each
root, a pair of separately closed cycles with amplitudes offset by
±0.01 had opposite log-multiplier signs. Both winds moved down at the
first root and up at the second.

| Turning wind | DOP853 and MINPACK | C AUTO defaults |
| --- | ---: | ---: |
| Maximum | 54.58189367658 | 54.58189367670 |
| Minimum | 36.80200511496 | 36.80203032794 |

### When a C AUTO label is missing

The [Windows qualification data](mesh-restart-windows.json) include
16 settings of the local C API 32 build. Every branch reached
`parameter_max` and reversed twice. Five branches carried only the
first LP label. This occurred for `epss` alone at 1e-6, 1e-7 and 1e-8,
and for `epss=epsu=epsl` at 1e-6 and 1e-8. At `epss=1e-6` the sampled
winds around the unlabelled minimum were 36.80203744, 36.80202971 and
36.83207238. Integrating from the first two AUTO initial states gave
transverse log multipliers of +7.61e-4 and −6.65e-4. The orbit closes
at both sampled states within 3.5e-11. The reversal is present in the
underlying data even though the second label is missing.

The table reports absolute differences from the independent winds and
absolute transverse log multipliers at the labelled minimum. Tight
settings use `epss=epsu=epsl=1e-9`, `itmx=20` and `itnw=12`. The two
smaller-step runs also raise `nmax` from 1,000 to 1,800.

| Settings | Intervals | Maximum step | Points | Maximum wind error | Minimum wind error | At minimum, abs(log μ) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Defaults | 60 | 0.15 | 467 | 1.20e-10 | 2.52e-5 | 6.74e-4 |
| Tight | 30 | 0.15 | 475 | 5.61e-11 | 4.24e-5 | 8.74e-4 |
| Tight | 60 | 0.15 | 473 | 1.54e-10 | 2.19e-10 | 8.40e-12 |
| Tight | 90 | 0.15 | 474 | 7.54e-11 | 2.61e-5 | 6.85e-4 |
| Tight | 120 | 0.15 | 474 | 7.23e-11 | 2.41e-5 | 6.59e-4 |
| Tight | 180 | 0.15 | 474 | 7.04e-11 | 2.56e-5 | 6.79e-4 |
| Tight | 60 | 0.075 | 927 | 3.10e-10 | 2.82e-10 | 2.42e-10 |
| Tight | 120 | 0.075 | 927 | 7.34e-11 | 5.93e-12 | 1.35e-11 |

Check the sampled reversal, repeat with smaller `dsmax` and enough
`nmax`, then vary the mesh independently. Here the smaller step gave
two accurate labels on both tested meshes at about twice the point
count. Increasing the interval count alone gave inconsistent results.
This diagnostic leaves C defaults and historical references unchanged.

The independent root tolerance matters at the last displayed digits.
Changing MINPACK's tolerance from 1e-10 to 1e-11 shifted the maximum wind
by 7.74e-11. Repeating at that tighter tolerance with DOP853 relative
tolerance 1e-13 or Radau relative tolerance 1e-11 changed the original
maximum by less than 8e-11 and the minimum by less than 3e-13. Differences
of comparable size should be interpreted with that uncertainty in mind.

The driver also reintegrates every labelled orbit from its binary64
initial state and compares all rows of AUTO's imported binary32 table.
It scales the stored times to end at the reported period. The largest
absolute state difference was 3.72e-6 or less. A small orbit mismatch
and a small closure residual alone do not certify a neutral transverse
multiplier or an accurately localized turning wind.

## Correcting a parameter reversal

Set `turn_tol` in Python or MCP, `--turn-tol` on the CLI or **Turn bracket
width** in the browser. The equivalent Rust method is
`branch.localize_turns(width, cancel)`. The width is the distance between
the two final points in the arclength metric, which includes the physical
period, parameter and time-weighted states. It must be at least 16 times
the Newton tolerance. The result is a geometric extremum on this
discretization. Establishing a simple fold of continuous periodic orbits
also requires independent stability and nondegeneracy checks.

The [implementation](../crates/core/src/analysis/periodic/mesh_branch/turns.rs)
recomputes oriented tangents at each bracket endpoint. It bisects the
chord, solves the full periodic mesh equations on a plane normal to that
chord, and retains the side with a parameter tangent sign change. A
final interpolated tangent zero is corrected on the same kind of plane.
The branch parameter stays free throughout, following the augmented
system idea in [Dickson et al.](https://doi.org/10.1137/060654384).
The tangent residual must be at most 1e-5. A poorly oriented or singular
system, insufficient progress or a weak slope change leaves the turn
unresolved. Narrow pairs of turns between sampled points can escape
detection.

Localization gets its own bounded work allowance. The report's total
`work_units` includes it, and `turn_localization.work_units` isolates
this cost. A failed search retains the original points, checkpoint and
`trace_termination`. Inspect the overall `termination`, `message` and
`turn_localization.unresolved_bracket` before using any partial results.
A null localization means the analysis was not requested or the trace
did not complete.

With `guard_defect`, the solver checks each corrected turn against the
same scales as the rest of the segment. Inspect
`turn_localization.defect_checks`. An under-resolved turn is excluded
and its bracket reported as unresolved. The original points, trace status
and checkpoint remain available. On a radial fold with varying angular
speed, the [regression test](../crates/core/tests/mesh_restart.rs)
finds a maximum sampled defect of 8.34e-5 along the trace and 8.50e-5
at the corrected turn between points 9 and 10. A limit of 8.4e-5
admits the trace and rejects the turn. Recheck on a finer mesh before
interpreting such a reversal.

On this model the exact fold has radius $1/\sqrt{2}$ and angular speed
$1+(0.55/\sqrt{2})\cos\theta$. The
[Python regression](../../python/tests/test_periodic_restart.py)
checks each corrected turn against the exact clock solution above,
with coordinates multiplied by the radius. The 32-interval comparison
uses a separate 9e-5 run to inspect the solution that missed the
original target. Both finer meshes meet the original 8.4e-5 limit.

| Intervals | Corrected turn defect | Period error | Largest node error |
| --- | ---: | ---: | ---: |
| 32 | 8.50e-5 | 2.64e-7 | 5.68e-6 |
| 64 | 5.54e-6 | 2.13e-8 | 3.57e-7 |
| 128 | 3.50e-7 | 1.61e-9 | 2.24e-8 |

The same qualification driver checks both prism turns with a bracket
width of 1e-6 and Newton tolerance of 1e-12. Each row shows the larger
error over the maximum and minimum. The final column compares all nodes
of each corrected turn with the DOP853 solution over one period.

| Method | Intervals | Integration steps | Largest wind error | Largest node error |
| --- | ---: | ---: | ---: | ---: |
| Multiple shooting | 8 | 128 | 2.69e-5 | 2.67e-6 |
| Multiple shooting | 8 | 256 | 1.57e-6 | 1.67e-7 |
| Uniform collocation | 32 | 128 | 7.86e-7 | 1.12e-4 |
| Uniform collocation | 64 | 128 | 5.01e-8 | 7.03e-6 |
| Uniform collocation | 128 | 256 | 3.43e-9 | 4.40e-7 |
| Two seed redistributions | 64 | 128 | 7.99e-6 | 7.29e-6 |
| Two seed redistributions | 128 | 256 | 5.05e-7 | 4.56e-7 |

This study shows why both errors matter. Uniform collocation at 32
intervals located the turning winds accurately even with a node mismatch
above 1e-4. Two redistributions degraded the wind estimate on this
model. Changing only the Newton tolerance to the default 1e-9 gave
maximum wind errors of 8.95e-7 and 3.63e-7 on 32 and 64 uniform intervals.
The bracket width measures localization on a mesh and provides no bound
on the underlying discretization or algebraic error.

The [native timing study](../bench/periodic.md) checks the cost and
full report digest before and after derivative workspace reuse.
