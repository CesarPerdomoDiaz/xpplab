# isochrons

Compute equal-phase curves around a stable planar limit cycle.

## Syntax

```
isochrons
isochrons COUNT
isochrons COUNT LENGTH
```

In Analysis, choose **Isochrons**, set the phase levels and arc length,
then press **Compute**. In Python, use
`curves = m.isochrons(count=8, length=0.5)`.

## Description

Each isochron joins starting states that approach the same phase. First
store one full period of an autonomous planar cycle and compute its
adjoint with [prc](prc.md). If you set the time step to include both
endpoints of a known period, use `prc stored`.

## Examples

The [phase tutorial](../learn/phase.md) uses an oscillator with a known
period. Run `isochrons 8 0.5` after preparing the adjoint. At nonzero
shear the curves are spirals. At zero shear they are rays.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `COUNT` | 12 | Number of phase levels, evenly spaced over a cycle. |
| `LENGTH` | 1 | Maximum arc length from the cycle on either side. |

The command uses the Python method's defaults for the other limits.

## Results

Analysis plots the isochrons and the stored run on the two state axes.
The transverse Floquet multiplier appears above the plot. Use
`export FILE.csv analysis` to save phase in cycles and the two state
columns. Rows of NaNs separate the curves.

## More about

Phase zero is the first point of the stored orbit. The multiplier
measures transverse contraction over one period.

## Tips

Choose a shorter length near basin boundaries. Use [phase](phase.md) to
measure the phase at a point on one of the curves.

## Algorithms

The engine starts near the cycle in the direction perpendicular to the
adjoint and integrates backward by full periods, adding points as needed.
The calculation stops at the arc length, point, period or model bounds.

## When it fails

The run must be a closed orbit and its adjoint must match the run and
current output step. Gear and Rosenbrock cannot integrate backward.
Choose a supported method, integrate the orbit again and recompute the
adjoint before retrying.

## References

The [phase-reduction design](../design/isochrons.md) gives the checks against
analytic curves and the numerical error sources.

## See also

- [prc](prc.md) for the adjoint.
- [phase](phase.md) for the asymptotic phase of one point.

## Version history

Introduced with the planar phase commands.
