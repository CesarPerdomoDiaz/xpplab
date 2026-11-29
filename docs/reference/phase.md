# phase

Find the asymptotic phase of a point relative to a planar limit cycle.

## Syntax

```
phase X Y
phase X Y DELTA
phase X Y DELTA TMAX
```

In Python, use `phase, elapsed = m.asymptotic_phase([x, y])`.

In **Analysis**, select **Phase of a point**, enter the coordinates and
press **Compute**. **Use initial values** copies the current initial
values into the form. **Approach settings** gives access to the stopping
distance and time limit. Prepare the cycle and its adjoint before measuring.

For a planar model, you can also open **Phase Plane > Phase analysis...**
and choose **Measure phase by clicking**. Click a point to measure it
using the current approach settings. The result opens in **Analysis**.
Press **Esc** in the plot window to cancel a pending pick. The same menu
opens **Phase response curves** to prepare the cycle or **Isochrons** to
plot curves of equal phase.

## Description

Enter the point in the model's variable order. The command estimates the
phase it approaches on the current stable cycle. Prepare the cycle and
adjoint first with [prc](prc.md), or integrate one known period and use
`prc stored`.

## Examples

The [phase tutorial](../learn/phase.md) starts with an exact period of
the lambda-omega model. Use `phase 0.7 0.5` after preparing its
adjoint. The command window reports about 0.135 cycles.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `DELTA` | 0.02 | Distance to the stored cycle at which to stop. |
| `TMAX` | 100 | Maximum approach time in the model's time units. |

## Results

The command window shows phase in cycles in the range [0, 1) and the
approach time. The Python echo reports both values in the saved script.
The stored orbit stays available for further analysis.

## More about

Phase zero is the first point of the stored orbit. The approach time
counts output steps until the point is close to a segment of that orbit.

## Tips

Give the model time to settle onto its cycle before the one-period run.
Use a smaller `DT` when the sampled cycle is coarse.

## Algorithms

XPPAUT integrates forward with the model's method. The engine uses the
adjoint to correct for the remaining distance from the stored cycle.

## When it fails

If the adjoint is missing or stale, prepare it again on a full period.
If the point leaves the model's bounds or does not approach the cycle
by `TMAX`, the engine reports the failure. Models with delays, noise,
maps, global events or folded variables are unsupported.

## References

The [phase-reduction design](../design/isochrons.md) gives the numerical method.

## See also

- [prc](prc.md) to prepare the adjoint.
- [isochrons](isochrons.md) for curves through points with the same phase.

## Version history

Introduced with the planar phase commands.
