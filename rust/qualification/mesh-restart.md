# Restarting a periodic family on a new mesh

This is an experimental Rust workflow for smooth autonomous ODEs. The
default XPP Lab engine is C. The mesh remains fixed within each segment.
A saved point can start another segment on the same mesh or, for
collocation, on a finer or coarser one. Choosing the interval count at
restart is also a useful workflow in
[AUTO-07p](https://depts.washington.edu/bdecon/workshop2012/auto-tutorial/documentation/overview%20auto07p%20essentials.pdf).
The record below belongs to XPP Lab's Rust solver and cannot be loaded
as an AUTO solution.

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

The larger value drives selection. If above target, double the interval
count and repeat. If below one sixteenth of the target on the input mesh,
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

The settings diagnostic on the local C API 32 build exposed a sensitivity.
With only `epss` tightened to 1e-6, 1e-7 or 1e-8, AUTO reached
`parameter_max` with just one LP label. With `epss=epsu=epsl=1e-9`,
`itmx=20`, `itnw=12` and 60 mesh intervals it recovered both within
2.2e-10 of the independent winds. At 120 intervals the second discrepancy
was about 2.41e-5. A successful termination at a parameter bound alone
does not establish that all labels were found. The optional diagnostic
retains these missed labels in its output. C defaults and historical
references remain unchanged.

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
