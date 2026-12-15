# Measuring a strongly contracting cycle

A planar trajectory can contract in the direction transverse to its
motion so strongly that a full integration interval loses numerical
resolution. In the native Rust solver, try **shorter transverse
projections** and compare the results with the
[ordinary two-grid diagnostic](mesh-stability.md). This option applies
to smooth autonomous two-state ODEs. It changes only the diagnostic.
The C engine remains the production default.

## Reproduce the stiff example

Use the [development wheel](../python/README.md) from the repository
root. The starting values below come from independent integrations of
the van der Pol equation at $\mu=12$. The period guess is deliberately
0.1% high. The code compares the same corrected branch three times.

```python
import xpplab

with xpplab.load("examples/classics/vanderpol.ode", backend="rust") as model:
    model.set(mu=12)
    settings = dict(
        parameter="mu", period=1.001*22.15822160725753, ds=.025, points=2,
        method="multiple", segments=32, grid=8192, tol=1e-9,
        at={"x": 2.0123598285672664, "y": -3.387871580495805e-14},
    )
    for steps, blocks in [(8192, 1), (8192, 4), (16384, 4)]:
        branch = model.periodic_mesh_branch(
            **settings, stability_grid=steps, stability_blocks=blocks,
        )
        study = branch["planar_stability"]
        assert study["termination"] == branch["termination"] == "completed"
        if blocks == 1:
            initial = branch
        assert initial["points"] == branch["points"]
        assert initial["checkpoint"] == branch["checkpoint"]
        p = study["points"][0]
        print(steps, blocks, p["stability"], p["fine"]["log_multiplier"],
              p["log_resolution_margin"], p["message"])
```

For the CLI add `--stability-grid 16384 --stability-blocks 4` to a
`mesh-branch` call. MCP accepts the same Python options through
`scientific_report` with operation `periodic_mesh_branch`. In Rust use
`branch.planar_stability_with(16384, 4, turns.as_ref(), &cancel)`.
Request the diagnostic again on each [restart](mesh-restart.md).

- Omit both options to skip stability analysis. A single block retains
  the original two-grid calculation with at most 8,192 fine steps.
- On native hosts choose 2, 4, 8 or 16 blocks per interval for the
  additional projections. The fine grid then allows 64 to 16,384 total
  steps per period. Use at least four steps per block and a count
  divisible by twice the total number of blocks. Both grids use the
  same partition. The browser remains limited to one block and 1,024
  fine steps. The branch solver still allows at most 8,192 native steps.
- The report includes `blocks_per_interval` for these extra projections.
  Inspect `log_resolution_margin`, the two grids' endpoint and transport
  errors, and `message`. The margin is an empirical screening threshold.
  A completed run can include unresolved entries. A work limit keeps
  the corrected branch, its checkpoint and the computed diagnostic prefix.

## What changes numerically

For each corrected interval, the solver carries the physical state
through the consecutive blocks. It integrates a fresh variational
matrix from the identity on each block and projects an oriented unit
normal onto the next normal. Internal boundaries use the velocity at
the propagated state. The last projection in each interval uses the velocity at the
original corrected target node. As in the
[derivation](mesh-stability.md#two-estimates-on-each-grid), the log
of each projection plus the change in log speed should equal the
integral of the divergence over that block. The speed terms still
cancel around a closed orbit.

The full interval endpoint and tangent checks remain in force. A
separate tangent vector advances through the product of the block
matrices without any reset. The peak neutral transport error includes
each block and the full interval. For the accumulated error each
interval contributes the larger of its full discrepancy and the sum of
the block discrepancies. All other thresholds and the work budget are
unchanged. A missing projection, underflow, inconsistent transport or
insufficient resolution still withholds the classification.

Power-of-two subdivisions retain binary scaling of the existing RK4
state steps. Each grid charges one extra velocity evaluation at every
internal boundary. The diagnostic avoids a poorly conditioned projection
over a long interval. It does not improve the underlying orbit.

## Results and limitations

Run the [independent study](mesh_projection.py) with NumPy, SciPy and
a native release CLI. From the repository root, adjust the executable
suffix as needed.

```sh
python -W error rust/qualification/mesh_projection.py --cli rust/target/release/xpplab-rs --out mesh-projection.json
```

The [Windows qualification record](mesh-projection-windows.json)
contains the solver and model hashes, settings, complete estimates and
independent checks. All comparisons verified identical corrected points,
trace work and checkpoint bytes across the diagnostic modes. Work in the
table counts model instructions charged to the additional diagnostic on
two points, excluding the continuation solve and external references.

### Van der Pol at $\mu=12$

The following estimates refer to the first point on a 32-interval
shooting mesh corrected with 8,192 RK4 steps. The projection discrepancies
sum absolute differences over the blocks. The acceptance limit remains
0.001 on **both** grids.

| Blocks per interval | Coarse and fine steps | Coarse discrepancy | Fine discrepancy | Log margin | Diagnostic work | Stability |
| ---: | --- | ---: | ---: | ---: | ---: | --- |
| 1 | 4,096 and 8,192 | 0.589 | 0.579 | 18.84 | 5,899,032 | Unresolved |
| 4 | 4,096 and 8,192 | 0.00245 | 1.49e-4 | 0.0783 | 5,903,640 | Unresolved |
| 4 | 8,192 and 16,384 | 1.49e-4 | 1.54e-5 | 0.00477 | 9,442,584 | Stable |

The identical-step comparison adds 4,608 charged instructions. The
discrepancy drops substantially, yet the coarser estimate still fails.
Doubling the integration counts increases diagnostic work by about 60%
over the original. The resulting fine log estimate is −442.49350831.
DOP853 independently gives −442.49347145. The error of 3.69e-5 lies
within the empirical margin. With 16 shooting intervals and two blocks
the larger grids still leave a coarse discrepancy of about 0.583.
At four blocks the 16-interval trace also passes.

The study checks two points on each of three branches, including the
corrected parameter near 12.01357. For each distinct parameter DOP853
locates full cycles and integrates the divergence. A separate Radau solve
from $(2,0)$ agrees within 3.1e-12 in period, 1.1e-10 at the 64
comparison times and 9.5e-11 in the divergence integral. DOP853 also
integrates the full nonlinear return from each corrected initial state
and repeats with changes of $\pm0.001$ in the first component. The
next positive maxima differ by less than 1e-14. These returns support
contraction but cannot measure a multiplier this small.

**Accuracy of the corrected orbit still matters.** With only 4,096
shooting steps, four projection blocks and a 16,384-step fine diagnostic,
the first point passes the stability screen. Its log error is 5.70e-4.
That is within the 0.00835 empirical margin but misses the separate
[2e-4 accuracy target](mesh-stability.md#van-der-pol-and-radial-controls).
Doubling the shooting grid reduces the log error more than fifteenfold.
The sign classification alone cannot guarantee a requested precision.

### Exact controls and refusal

For $r'=a r(r^2-1)$ and $\theta'=1$ on the unit circle the exact
transverse logarithm is $4\pi a$. At $a=-25$ with eight shooting
intervals, the whole-interval projection loses resolution. Four blocks
at the same two grid counts recover the stable classification. The
absolute log error at the first point is below 2e-12. The two-point
diagnostic costs 10,324,314 charged instructions versus 10,322,298
originally. At $a=-60$ the log is about −753.98. The multiplier would
underflow to zero in binary64, so its value is withheld even when the
projection discrepancies pass.

The [Rust tests](../crates/core/tests/mesh_planar.rs) check every allowed
block count, unchanged interval endpoints, both sides of a radial fold,
near-neutral cases, cancellation, invalid dimensions and altered points.
The [transport tests](../../python/tests/test_periodic_restart.py) check
restart and a forced diagnostic work stop. At the 128-million-unit limit
the original run preserves 40 points and a checkpoint with 34 completed
diagnostics. The larger grid preserves the same branch and checkpoint
with 17 completed diagnostics.

## Lectura en español

En un ciclo fuertemente atractivo, la contracción transversal puede
perderse por redondeo durante un solo intervalo. En el motor nativo,
`stability_blocks=4` calcula cuatro proyecciones por intervalo. Compara
primero el mismo número de pasos y después prueba una malla más fina.
En el ejemplo de Van der Pol, la comprobación sigue sin resolverse con
8.192 pasos en la malla fina. Al subir a 16.384, los dos cálculos pasan
el límite y la clasificación es estable. El coste aumenta y la precisión
de la órbita original sigue siendo decisiva. Consulta el margen, los
errores de transporte y los avisos antes de interpretar el multiplicador.
