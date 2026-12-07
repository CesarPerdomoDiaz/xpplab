# auto criticality

Inspect the frequency and first Lyapunov coefficient of a planar Hopf point.

## Syntax

```
auto criticality LABEL
```

## Description

Select an HB on a one-parameter equilibrium branch of a smooth autonomous
two-state ODE, or a labelled point on a two-parameter Hopf curve.
The engine evaluates the equilibrium at the parameter values
saved with that point. The console reports the sign classification,
frequency, coefficient, numerical resolution and the two complex eigenvectors.

## Examples

### A change in the stability of the emerging cycle

Open the provided `bautin.ode` model. Its radial equation is
$r'=r(a+c r^2-r^4)$ and its angular velocity is 2. At $a=0$ the radial
cubic changes sign with $c$. Starting at the default $c=-1$, inspect the
HB and continue its periodic branch.

```
open bautin.ode
auto steady a
auto criticality 2
auto from 2 periodic
```

```python
import xpplab as xs

for c in (-1, 0, 1):
    with xs.load("bautin.ode") as m:
        m.set(c=c)
        hb = m.auto.equilibria("a").first("HB")
        result = m.auto.hopf_criticality(hb)
        print(c, result.omega, result.l1, result.classification)
```

| Cubic $c$ | Angular frequency | Calculated coefficient, rounded | Classification |
|---:|---:|---:|---|
| −1 | 2 | −1.000001 | supercritical |
| 0 | 2 | −0.000001 | unresolved |
| +1 | 2 | +0.999999 | subcritical |

For $c=-1$ small periodic orbits are stable and lie at $a>0$. For $c=1$
the small orbits are unstable and lie at $a<0$. Independent AUTO branch
checks use $a=r^4-c r^2$ and period $\pi$. With $c=0$ the fifth-order
term contributes to the finite-difference residual.

## Settings

The directional difference steps are $4h,2h,h$, with
$h=0.0005(1+\max_i |x_i|)$ in the supplied state coordinates. Coordinates
and their scaling affect the coefficient magnitude and numerical resolution.

## Results

`omega` is in radians per model time unit. `l1` is the finest of three
coefficient estimates. Python also returns `coefficients` in coarse-to-fine
order, `fine_step`, the equilibrium residual norm and the real part of
the imaginary pair. The complex right vector `q` has Euclidean norm one.
The left vector `p` has Hermitian pairing $p^*q=1$. Both use the model's
state order. Their common complex phase is arbitrary.

## More about

A confidently negative coefficient gives a supercritical Hopf and a
positive coefficient gives a subcritical Hopf under the usual transverse
crossing assumption. Opposite resolved signs along a smooth family of
Hopf points bracket a candidate generalized Hopf. In this example continue
the HB in `a` and `c` with `auto from LABEL two c`. Set `npr` to 1 to
label every point. Inspect successive labels to locate a bracket and
decrease `dsmax` if a narrower interval is needed. Establishing a Bautin
bifurcation also requires a nonzero second Lyapunov coefficient and
two independent unfolding parameters.

## Tips

Inspect the periodic branch on each side for its amplitude, period and
stability. For the supplied model the second radial coefficient is known
from the equation. For a different model that coefficient needs its own
calculation. Reopen a saved AUTO diagram with its original model source.
AUTO's saved parameter slots alone cannot identify edits to the equations.

## Algorithms

The engine uses the projection kernel of stock XPPAUT 8.4.2, with a central
Jacobian and directional second and third differences of XPPAUT's right-hand
side. XPP Lab checks the equilibrium and eigenvector residuals and repeats
the projection at three scales. The sign resolution uses the larger of
twice the largest change between successive coefficients and a third-difference
roundoff estimate. It is an empirical resolution estimate.

## When it fails

A small coefficient within the resolution is reported as unresolved.
The query requires a labelled Hopf point, a resolved nonzero angular
frequency and all parameters in AUTO's saved slots. The supported expression
set is the same conservative smooth-flow subset as planar Floquet analysis.
Maps, delays, events, external callbacks and higher-dimensional systems are
outside this implementation.

## References

The projection and eigenvector conventions follow Yuri Kuznetsov's
[Andronov–Hopf bifurcation](https://doi.org/10.4249/scholarpedia.1858).
The two-parameter nondegeneracy conditions are described by Guckenheimer and
Kuznetsov in [Bautin bifurcation](https://doi.org/10.4249/scholarpedia.1853).
The numerical source is XPPAUT `497bf976` under GPL version 2.
[Tagged upstream kernel](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/hopf_l1.c)

## See also

[Continue from a labelled point](auto-from.md) and
[AUTO scientific qualification](../development/auto-qualification.md).

## Version history

Added during development after the frozen 0.3.0 candidate.
