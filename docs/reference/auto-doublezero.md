# auto doublezero

Estimate where the angular frequency of a planar Hopf curve approaches
zero. Compare the projected limit with the last point that AUTO computed.

## Syntax

```text
auto doublezero LABEL
```

- **In the app:** Select a labelled point on a two-parameter Hopf curve in
  **Bifurcation**, then press **Estimate double-zero limit**.
- **In Python:** `estimate = m.auto.double_zero(point)`

## Description

If an equilibrium has a zero trace and positive determinant, a planar
linearization has imaginary eigenvalues. On a Hopf curve, the determinant
equals the square of the angular frequency. What happens when that number
approaches zero? The equilibrium can meet a fold at a Bogdanov–Takens
(BT) point. A long period by itself does not establish that conclusion.

This command uses the selected point and its predecessors. The estimate
appears in the command window and as a separate diamond in the
**Two parameters** plot. The diamond is included in the exported figure.
It leaves the original AUTO labels, solution, parameters and stopping
conditions intact. There is no new restart label. Use
[auto view](auto-view.md) to inspect the nearby computed rows.

## Examples

### Excitation and inhibition

Open the supplied `classics/wilson_cowan.ode`. Start below the oscillatory
regime and follow the first HB in the direction of decreasing drive. With
these settings the Hopf point has label 2 and the last point has label 4.
Check the labels in your diagram if you have run other continuations.

```text
open classics/wilson_cowan.ode
set drive=-0.08
auto set epsu=1e-9 epsl=1e-9 epss=1e-9 npr=500
auto steady drive
auto set ds=-0.02 dsmax=0.08 nmax=160 parmin=-1.05 parmax=1
auto from 2 two bias
auto doublezero 4
```

```python
import xpplab as xs

with xs.load(xs.example("classics/wilson_cowan.ode")) as m:
    m.set(drive=-.08)
    d = m.auto.equilibria("drive", epsu=1e-9, epsl=1e-9, epss=1e-9, npr=500)
    c = m.auto.continue_from(d.first("HB"), "two-parameter", second="bias",
                             ds=-.02, dsmax=.08, nmax=160, parmin=-1.05, parmax=1)
    estimate = m.auto.double_zero(c[-1])
    print(c.termination, estimate.classification)
    print(round(estimate.parameters["drive"], 6), round(estimate.parameters["bias"], 6))
```

AUTO ends at its step limit with a positive angular frequency near 0.084.
The local estimate lies farther along the curve. Confirm it independently
by setting the trace and determinant to zero in the equilibrium equations.

## Settings

Select a labelled point toward the low-frequency end. Use `npr` to label
intermediate samples. Increase `nmax` or reduce `dsmax` and repeat from
the same HB to check sensitivity. Only the two parameters of this curve vary.

## Results

The command gives two coordinates, two parameters, the equilibrium residual,
trace, determinant, quadratic coefficients and their resolutions. The
reciprocal condition estimate measures the sensitivity of the four scaled
equations to small perturbations. Compare it to `regularity_resolution`,
the larger of 1e-8 and twice the observed variation across step sizes.
If it falls at or below that threshold, the parameter independence check
is inconclusive.

**BT candidate** means that both quadratic coefficients and regularity
were numerically resolved. **Unresolved** means a double-zero estimate
exists but at least one of these checks is inconclusive. The estimate
does not identify a homoclinic orbit or prove uniqueness.

## More about

For the population model let `a = u(1-u)` and `b = v(1-v)` denote the two
sigmoid slopes at equilibrium. The trace vanishes at `a = 1/6 + b/9`.
Along this curve the determinant is `48ab - 1`. On the branch with both
rates below one half, the double zero has `b = sqrt(3)/2 - 3/4`. Solving
for the two rates and inverting the sigmoids gives the result above.

## Tips

Compare the prediction over two windows, the Newton correction and the
spread across differentiation scales. They use the maximum absolute
coordinate difference after scaling each coordinate by the larger of
one and its absolute value at the selected point. These are sensitivity
diagnostics. They do not give an error bound.

## Algorithms

The two windows extend back until squared frequency has doubled and
quadrupled. Each predicts a limit by linear extrapolation. XPPAUT's
Newton solver then solves both equilibrium equations together with
zero trace and determinant. The Jacobian uses centred fourth-order
differences with relative steps 0.001, 0.0005 and 0.00025.

At a nonzero nilpotent Jacobian, take a unit null vector `q`. In a
Jordan basis with `J q1 = q`, the two quadratic coefficients equal
`-Dq(det J)/2` and `Dq(trace J)`, where `Dq` differentiates in the
state direction `q`. The two coefficients reverse sign together if
the direction of `q` is reversed. The calculation compares both across
the three scales, with a roundoff floor.

## When it fails

A failed AUTO correction (MX), a rising or nearly constant frequency,
inconsistent predictors or a large Newton correction prevent an estimate.
Use a smooth autonomous two-state flow with all parameters saved in AUTO.
The test excludes maps, delays, events, external callbacks and higher
dimensions. If the equations are poorly scaled, change units and repeat.

## References

The double-zero, quadratic and unfolding conditions follow Yuri Kuznetsov,
[Bogdanov–Takens bifurcation](https://doi.org/10.4249/scholarpedia.1854).
The [Wilson–Cowan exercise](../learn/neuroscience.md) introduces the rate model.

## See also

[Two-parameter continuation](auto-from.md), [Hopf criticality](auto-criticality.md)
and [codimension-two bifurcations](../manual/codim2.md).

## Version history

Added in development with engine API 32.
