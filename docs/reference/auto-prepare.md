# auto prepare

Prepare a stable AUTO orbit for phase analysis on a uniform time grid.

## Syntax

```
auto prepare LABEL [INTERVALS]
```

In **Bifurcation**, select a stable labelled periodic orbit and press
**Prepare for phase analysis**. In Python, use `m.auto.prepare_cycle(point)`.

## Description

The engine adopts the stored branch parameters, uses AUTO's starting state
and integrates one period with the current numerical method. It adjusts
the step to include both endpoints, verifies the orbit closes and leaves
the prepared cycle as the current run.

Check `point.floquet.phase_eligible` before preparing a labelled orbit.
Missing or disputed stability, a critical label or a transverse mode
near the unit circle prevents preparation. With a phase warning alone,
a planar orbit can qualify through [two independent integrations](../development/floquet-screen.md).
This applies to label 8 below. Its original diagram status remains
`unknown`. Preparation tests a new, uniformly sampled run.

Cycle preparation reads the actual storage and Poincaré settings.
It adjusts the integration controls even if a model parameter or
state also uses a name such as `dt` or `nout`. Such a parameter keeps
the value from the selected branch. A successful preparation retains
the new output step and one sample per step. The previous start time,
duration and transient interval are restored.

## Examples

### Morris–Lecar phase response

Open [Morris–Lecar](example:lecar.ode) and follow the periodic branch.

```
use hopf
auto steady iapp
auto set nmax=50 npr=10
auto from 2 periodic
auto prepare 8
prc stored
phase_model V'-V; 0
```

```python
m.apply_set("hopf")
d = m.auto.equilibria("iapp")
branch = m.auto.continue_from(d.first("HB"), "periodic", nmax=50, npr=10)
cycle = m.auto.prepare_cycle(branch.label(8))
adj = m.adjoint()
reduced = m.phase_model({"V": "V'-V"})
```

## Settings

`INTERVALS` defaults to 400. Use 8 to 20000 and allow at least one more
row in `MAXSTOR`. Disable Poincare sampling to store the whole cycle.

## Results

The run includes `INTERVALS + 1` rows. The branch parameters, `DT` and
`NOUT` stay active for the phase calculation. The original initial
conditions, `TOTAL`, `T0` and `TRANS` are restored.

## More about

The phase origin is the starting state stored by AUTO. The cycle is a
new integration at that parameter point. [auto orbit](auto-orbit.md)
instead displays the samples already computed on AUTO's adaptive mesh.

## Tips

Use `prc stored` on the prepared cycle before computing phase, isochrons
or a phase model. Keep the branch parameters and output step active
throughout that analysis. To see more labelled points, lower `npr` before
running continuation.

## Algorithms

XPPAUT integrates from the state stored at the labelled point, with
`DT` equal to AUTO's period divided by the interval count and `NOUT=1`.
The endpoint of each state variable must agree with its starting value
within 0.002 times the greater of one and the variable's AUTO range.

## When it fails

| Problem | What to do |
| --- | --- |
| No stable labelled period | Choose a stable periodic point on a one-parameter branch. |
| Missing endpoints or cycle fails to close | Increase the interval count if using a fixed-step solver, check solver tolerances and make sure parameters outside AUTO's stored set match the original branch. |
| Unsupported model | Use deterministic differential equations without delays, integral terms, global resets or folded variables. |

A failed preparation restores the original settings and parameters.
If integration began, the attempted run can replace the previous run.

## References

See the [phase analysis design](../design/isochrons.md) for assumptions
and numerical conventions.

## See also

- [auto orbit](auto-orbit.md), [prc](prc.md), [isochrons](isochrons.md)
  and [phase_model](phase_model.md).

## Version history

Added during XPP Lab 0.3.0 development.
