# lyap_spectrum

Estimate all Lyapunov exponents along a smooth deterministic trajectory.

## Syntax

```
lyap_spectrum [DURATION [TRANSIENT [INTERVAL [TOLERANCE]]]]
```

- **In the app:** Open **Run > Analyse the run > Full Lyapunov spectrum**.
- **In Python:** `m.lyapunov_spectrum(duration, transient=20, interval=1, tolerance=1e-9)`.

## Description

The orbit and its tangent frame start at the current initial conditions.
During the transient the frame aligns with stretching and contracting directions.
Measurement begins after the transient. Select an exponent to inspect its
running estimate, or expand **Final estimates** for the complete spectrum.

## Examples

### Check the volume contraction in the Lorenz system

Open the [Lorenz model](example:lorenz.ode). Set the Prandtl number to 10,
the Rayleigh parameter to 28 and the remaining coefficient to 8/3.
The analytical divergence is constant at −41/3. Check how closely it
agrees with the sum of the three exponents.

```
set r=28 s=10 b=2.6666666666666665 x=1 y=1 z=1
lyap_spectrum 80 20 0.25
export lorenz-qr.csv analysis
```

```python
import xpplab as xs

m = xs.load(xs.example("lorenz.ode"))
m.set(r=28, s=10, b=8/3, x=1, y=1, z=1)
tab = m.lyapunov_spectrum(80, transient=20, interval=.25)
total = sum(tab[c][-1] for c in ("lambda1", "lambda2", "lambda3"))
print(float(total), -41/3)
tab.to_csv("lorenz-qr.csv")
```

## Settings

| Setting | Default | Meaning |
| --- | ---: | --- |
| Duration | 100 | Time measured after the transient. |
| Transient | 20 | Unmeasured time for the trajectory and frame. |
| Interval | 1 | Maximum spacing between QR factorizations. A shorter final interval reaches each endpoint. |
| Tolerance | 1e-9 | Absolute and relative tolerance of the combined state and tangent integrator for flows. |

## Results

The first column is elapsed measurement time for flows and iterations for
maps. Subsequent columns list the ranked finite-time rates in descending
order. For flows, the final column reports mean divergence evaluated along
the same orbit. CSV output retains double precision.

## More about

A bounded nonstationary autonomous flow typically has a neutral direction.
Its finite-time estimate can have either sign. An equilibrium can instead
have all negative exponents. A singular tangent map can have a genuinely
infinite negative rate, which this finite-spectrum operation cannot resolve.

## Tips

Increase the transient and repeat at longer measurement durations. Check
the dependence on the QR spacing and tolerance. The convergence plot shows
the early and late estimates computed during one measurement.

## Algorithms

The method evolves all tangent vectors with the orbit and accumulates the
logarithms of successive QR diagonal magnitudes. It uses XPPAUT 8.4.2’s
central directional differences and adaptive Dormand–Prince 5(4) for flows.
A discrete map advances once per iteration.

## When it fails

Use a smooth deterministic system with 1–32 states. Events, random or
piecewise expressions, delay, networks, and algebraic solves require
different tangent dynamics. A collapsing tangent direction can also
indicate an excessive QR interval. Inspect the error before changing it.

## References

The [mathematical contract and controls](../development/lyapunov-spectrum.md)
describe the raw calculations, supported expressions and numerical limits.

## See also

[mean](mean.md) provides the existing largest-exponent estimate.

## Version history

Added in development API 29 for the 0.4.0 development line.
