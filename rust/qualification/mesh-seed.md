# Starting a periodic branch from a set of orbit samples

If a small perturbation grows rapidly, forward integration can leave the
orbit before one period. Give the experimental Rust solver guesses for
**all** the nodes. It corrects them together with the period. For a sharp
transition, place collocation nodes closer together where the motion is
fast. C remains the default engine.

[Guía breve en español](#guía-breve-en-español)

## A repelling cycle

Try this example with the [development wheel](../python/README.md).
The radial equation is $r'=a r(r^2-1)$ and the angular velocity is one.
On the unit circle the exact period is $2\pi$. A small radial perturbation
grows by a factor $\exp(4\pi a)$ per cycle. At $a=2.5$ that exceeds
$4\times10^{13}$. The initial radius deliberately misses the orbit by 0.001.

```python
import math
import xpplab

source = """par a=2.5
g=a*(x*x+y*y-1)
x'=g*x-y
y'=x+g*y
init x=1.001,y=0
done
"""
m = 16
theta = [math.tau*k/m for k in range(m)]
nodes = [[1.001*math.cos(t), 1.001*math.sin(t)] for t in theta]
with xpplab.Model.from_text(source, backend="rust") as model:
    result = model.periodic_mesh_branch(
        "a", 6.24, .02, 4, method="multiple", segments=m, nodes=nodes,
        grid=1024, tol=1e-10, stability_grid=2048,
    )
assert result["termination"] == "completed"
for p, d in zip(result["points"], result["planar_stability"]["points"]):
    assert d["stability"] == "unstable"
    print(p["parameter"], p["period"], d["fine"]["log_multiplier"])
```

For nonuniform collocation, provide the boundary times in fractions of a
period. Use the same model text as above.

```python
m = 64
knots = [k/m + .05*math.sin(math.tau*k/m) for k in range(m+1)]
nodes = [[1.001*math.cos(math.tau*t), 1.001*math.sin(math.tau*t)] for t in knots[:-1]]
with xpplab.Model.from_text(source, backend="rust") as model:
    start = model.periodic_mesh_branch(
        "a", 6.24, .02, 3, segments=m, nodes=nodes, knots=knots,
        grid=1024, tol=1e-10, guard_defect=1e-4, stability_grid=2048,
    )
    assert start["termination"] == "completed"
    more = model.periodic_mesh_branch(
        points=3, checkpoint=start["checkpoint"], guard_defect=1e-4,
    )
assert more["termination"] == "completed"
assert more["normalized_edges"] == knots
assert more["points"][0] == start["points"][-1]
```

A fresh solve uses the experiment's initial values, including any explicit
`at` overrides, to define its phase section. Supply a nonstationary point
near the desired crossing. The guesses can differ from the section.
Standalone `periodic_multiple` and `periodic_collocation` anchor
their phase at the first supplied node. To reuse their solutions, copy
`nodes`, set `segments` to the final node count, copy `period` and, for
collocation, use the final `normalized_edges` as `knots`. Check the phase
and parameter values again. A new solve can converge to a different
orbit or a multiple traversal.

## Data and limits

- Supply one vector per **left** interval boundary, in model state order.
  The final endpoint reuses node zero. Use 2–32 segments for multiple
  shooting or 4–255 intervals for planar collocation. All dimensions
  combined allow at most 511 nodal values and two to eight states.
- Omit `knots` for uniform times. Otherwise give exactly one more fraction
  than nodes, from 0 to 1, each separated by more than 64 times binary64
  machine epsilon. Only collocation accepts these fractions. Optional
  `redistributions` can move these boundaries after the first correction.
  Compare `mesh_seed` with `points[0]` and `normalized_edges`.
- Use a divisible `grid` of 32–8192 steps with at least two steps per
  interval. On an uneven mesh the same number of RK4 steps covers each
  interval. Check long intervals for integration error.
- Fresh collocation with supplied nodes defaults to a segment
  `guard_defect` of 0.001. This empirical screen checks the interpolation
  defect and a separate integration mismatch. Give an explicit positive
  limit to change it. Even the default can let through a scientifically
  inaccurate orbit. Check convergence under mesh and grid refinement.
  A `defect_limit` stop excludes the failed point. If the first point
  fails, there is no checkpoint. Other starting procedures retain their
  existing defaults.
- On [restart](mesh-restart.md) supply the original experiment and the
  checkpoint. Omit the guesses. Repeat the guard on every segment that
  needs it. A checkpoint with supplied knots and zero redistribution
  uses method tag 6 within `XPPMSH01`. Older readers reject this new tag.
  With explicit time fractions, a change in interval count redistributes
  nodes using the measured defects, even if the input times were uniform.
- The [two-grid stability check](mesh-stability.md) is optional. A complete
  trace can contain unresolved stability estimates. Inspect each point.

## Other interfaces

Use `mesh-branch` with `--nodes "x0,y0;x1,y1;..."` and, for uneven
collocation, `--knots 0,...,1`. The CLI accepts at most 14 KiB of node
text and 7 KiB of time fractions. The Rust API takes `MeshStart` through
`mesh_branch::continue_mesh_with`. For MCP choose `scientific_report`
with operation `periodic_mesh_branch` on a Rust model. Supply numeric
arrays as `nodes` and `knots` in its options. The Python replay retains
both arrays.

In the Rust browser, run **Multiple shooting** or **Periodic collocation**
on a model with a parameter and choose **Use orbit as a branch guess**.
Review the selected parameter, step, period and phase anchor before
running. You can also paste values into the fresh branch fields. The
browser allows at most 64 intervals, 1,024 integration steps, 12 branch
points and 8 KiB for the scientific options combined. Larger inputs
need the native solver. Use **Prepare restart** to preserve the saved
direction and corrected state.

## Independent checks

Run the [qualification script](mesh_seed.py) with a release Rust CLI
and SciPy and NumPy installed. From the repository root, use the
appropriate executable suffix for your platform.

```sh
python -W error rust/qualification/mesh_seed.py --cli rust/target/release/xpplab-rs --out mesh-seed.json
```

The [Windows results](mesh-seed-windows.json) record the CLI and model
hashes, library versions, work counts and errors. The work column counts
charged Rust model instructions, including stability checks, across four
points. It excludes SciPy, the external preparation of the guesses and
input handling. The counts describe cost within this solver.

### Repelling cycle

Forward seed construction failed for every setting below. The supplied
guesses give radius 1.001, period guess 6.24 and $a=2.5$ initially. All
traces use an arclength step of 0.02 and tolerance $10^{-10}$. Shooting
uses uniform times. Collocation uses the nonuniform sinusoidal spacing
above. The integration grid has 1,024 steps. The stability grids use
1,024 and 2,048 steps. Each entry is the maximum absolute error over the
four corrected points. Compare nodes by Euclidean distance after aligning
the first node's angle. Evaluate the exact log multiplier at each
corrected value of $a$.

| Method | Intervals | Work | Period error | Node error | Log error | Stability |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Multiple shooting | 8 | 7,914,543 | 4.32e-11 | 3.67e-10 | 6.02e-7 | Unstable |
| Multiple shooting | 16 | 7,915,383 | 7.45e-11 | 3.67e-10 | 1.42e-7 | Unstable |
| Multiple shooting | 32 | 7,917,063 | 7.45e-11 | 3.67e-10 | 7.59e-8 | Unstable |
| Collocation | 32 | 3,837,351 | 1.95e-5 | 7.59e-6 | 1.06e-3 | Unresolved |
| Collocation | 64 | 3,935,463 | 1.22e-6 | 4.77e-7 | 4.92e-5 | Unstable |
| Collocation | 128 | 4,172,007 | 7.68e-8 | 2.99e-8 | 2.69e-6 | Unstable |

Increasing the number of shooting segments does little for the period
or node error at a fixed integration grid. Doubling the collocation
count reduces these errors about sixteenfold on this example. The
stability check correctly withholds the coarsest collocation result
even though the branch meets its defect target.

### Van der Pol at and near $\mu=12$

The DOP853 period between successive positive maxima is 22.1582216073.
At 128 intervals, a period guess 0.1% high and a 4,096-step grid, the
forward seed stalls during line search. Even samples of the DOP853 orbit
at uniform times give a spurious corrected period of 28.03673. Its
scaled integration mismatch is 1.21 and the default screen rejects it.
For better guesses, the study uses a cumulative monitor with equal
contributions from normalized time and the integral of the square root
of the scaled acceleration norm. It scales each component by that
state's range over a cycle. The resulting mesh reduces the period error
to 2.78e-4. The scaled interpolation defect of 2.91e-3 still exceeds the
screen. Both rejected runs return zero accepted points and no checkpoint.

One further redistribution of the mixed mesh gives the following
results. All started at $\mu=12$ and took three arclength steps of
0.02 with tolerance $10^{-9}$. The final points are near $\mu=12.0315$.
For each point, DOP853 independently closes the orbit at its actual
parameter and compares both state components at every normalized mesh
time. The node error is the largest absolute component difference.
An independent Radau integration begins at $(2,0)$ and uses the cycle
between its last two positive maxima. Across all twelve points, the
two references agree to 3.1e-12 in period, 6.7e-10 at the nodes and
1.1e-10 in the divergence integral.

| Intervals | Grid | Work | Period error | Node error | Log estimate error | Return time error |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 128 | 4,096 | 5,360,772 | 3.97e-5 | 6.08e-3 | 1.87e-3 | 3.42e-5 |
| 192 | 6,144 | 8,013,444 | 5.25e-6 | 8.48e-4 | 2.51e-4 | 4.67e-6 |
| 240 | 7,680 | 9,982,212 | 1.93e-6 | 3.26e-4 | 8.97e-5 | 1.85e-6 |

The return time uses DOP853 starting at the corrected first node and
locating the next full downward crossing of $y=0$. Repeating from
$x_0\pm0.001$ changed the next maximum by at most 2.8e-14. This is
consistent with strong attraction. It cannot resolve the magnitude of
a multiplier with logarithm near $-442.49$. **All twelve Rust stability
classifications remain unresolved.** The transverse projection loses
resolution on long intervals or the transported tangent disagrees with
the local flow direction. Increasing the grid and node count together
improves the measured errors here, while nearly doubling the charged
work. This comparison does not isolate those two effects.

A useful counterexample uses 64 intervals, two redistributions and
2,048 grid steps. The first point passes the 0.001 screen with scaled
defect 6.30e-4 and integration mismatch 1.08e-4. Its period error is
3.50e-4, yet its largest state error is **0.0664**. The coarse planar
integration fails. Always compare whole trajectories under refinement,
especially during sharp transitions.

## Guía breve en español

En una órbita repulsora, una perturbación mínima puede alejar la
trayectoria antes de completar una vuelta. Para iniciar una rama nueva,
indica en `nodes` un vector por intervalo, en el orden de las variables
del modelo. Omite el extremo final, que coincide con el primer nodo.
El estado inicial del modelo o el valor indicado en `at` define la
sección de fase. El primer ejemplo comprueba una órbita repulsora de
radio uno y periodo $2\pi$.

En colocación, `knots` permite concentrar nodos en las transiciones
rápidas. Debe contener una fracción de tiempo más que el número de nodos,
desde 0 hasta 1 en orden creciente. Si aportas nodos de colocación, el
límite predeterminado de `guard_defect` es 0,001. El último ejemplo de
Van der Pol demuestra que cumplir ese límite local puede dejar un error
apreciable en la trayectoria. Repite el cálculo con una malla más fina
y compara el periodo, los estados y los diagnósticos de estabilidad.

En el navegador, **Use orbit as a branch guess** copia los datos para
corregir una rama nueva. **Prepare restart** conserva la dirección y el
punto corregido. Al reanudar desde Python, indica el `checkpoint` con
los datos originales del modelo y vuelve a elegir el límite de defecto.
Si la estabilidad aparece como `unresolved`, no la interpretes como
estable ni inestable.
