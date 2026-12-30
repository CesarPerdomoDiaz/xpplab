# Can opposite Floquet errors cancel?

Yes. Two transverse multipliers can have the correct product and the
wrong individual signs of growth. Here a moving pair of coordinates also
tests whether the computed modes stay real. The model has an exact orbit,
four known multipliers and an independently measurable return matrix.

Run offline with the development Python package, NumPy and C engine
API 36 or later.

```sh
python examples/studies/floquet-cancellation/audit.py --output results
```

Each run creates a fresh directory with this script, `pulses.ode`,
`record.json` and 27 `.auto` diagrams. It reloads each diagram into a
fresh model, checks the saved evidence, then compares the labelled
endpoint orbit with the exact cycle sample by sample. Run the copied
script to repeat the study. The JSON includes software and file hashes,
the settings, all rows and five direct return measurements.

## Exact solution

Let $w=x+iy$, $r=\text{rate}$, $b=\text{bias}$, $G=\text{gain}$ and
$m=\text{mirror}$. The first two equations are
$\dot w=(1/4-|w|^2+i)w$. On the circle
$w=e^{i(t+\phi)}/2$ the pulse is

$$
P=G(2x+2(x^2-y^2))
 =G\left(\cos(t+\phi)+\tfrac12\cos(2t+2\phi)\right).
$$

It integrates to zero over $T=2\pi$. Let $R$ be a planar rotation by
$\theta=\text{angle}+\text{twist}\ y$. In the rotating basis
$(p,q)^T=R^T(u,v)^T$ the terms involving $\dot\theta$ cancel, giving

$$
\dot p=(r+b+P)p,\qquad \dot q=(r-b-mP)q.
$$

With $u=v=0$, the four multipliers are
$1,e^{-\pi},e^{T(r+b)},e^{T(r-b)}$. They are independent of gain, mirror,
angle, twist and initial phase. Setting $m=1$ cancels both pulses in the
trace even between samples. Setting $m=0$ leaves one pulse. In both cases
the exact logarithm of the determinant is $T(-1/2+2r)$.

For the default $r=-10^{-6}$ and $b=2\times10^{-6}$ one transverse
multiplier is $1.0000062832$ and the other is $0.9999811506$. Replacing
both by $e^{Tr}=0.9999937168$ preserves their product exactly and would
make this unstable cycle appear stable.

## What the archive measures

Each scan seeds AUTO with 512 RK4 steps on the circle, then continues
`gain` for four rows with four collocation points per interval.
`raw_stable` preserves AUTO's signed point. `flags`, `issues` and
`description` record the loaded engine's assessment. `reference` uses
the exact largest transverse growth rate $r+|b|$. The anchor has no
measured spectrum and no comparison of signs.

The signed `log_det_error` subtracts the exact log determinant from the
sum of all four measured log moduli. A second field omits slot zero.
`max_mode_error` is the smallest possible maximum complex distance over
all 24 assignments, so even the most favorable pairing incurs this much
error. `phase_locked_error` keeps slot zero assigned to the phase mode.
`closest_to_one` is a diagnostic only. The study retains the original
ordering.

A Windows run using the initial API 36 phase screen gave these endpoints.
The orbit error in all 27 diagrams was below $1.30\times10^{-7}$.

| Case | Intervals | Log determinant error | Mode error | Reported | Exact |
|---|---:|---:|---:|---|---|
| Balanced | 32 | +4.36e-11 | 1.22e-5 | stable | unstable |
| Fixed rotation | 32 | +8.73e-11 | 1.22e-5 | stable | unstable |
| Moving rotation | 32 | −5.91e-11 | 3.29e-4 | stable | unstable |
| Moving rotation | 48 | +6.35e-11 | 1.84e-5 | stable | unstable |
| Moving rotation | 64 | −1.15e-10 | 1.74e-7 | unstable | unstable |
| Moving rotation | 128 | +1.74e-11 | 1.31e-10 | unstable | unstable |
| Attracting | 24 | +2.82e-9 | 9.84e-4 | unstable | stable |
| Neutral | 32 | −9.24e-11 | 1.24e-5 | unstable | neutral |
| One gain | 32 | −8.85e-2 | 6.48e-2 | stable | unstable |
| One gain, quarter-turn start | 32 | −8.85e-2 | 6.48e-2 | unknown | unstable |

The one-gain control has $r=-0.01,b=0.02,G\approx12$. Its determinant
discrepancy gives a useful warning. At a quarter-turn start the measured
first slot was about $0.97470$ and another slot was near $+1$. The phase
screen withheld the verdict. The neutral control has $r=b=0$. The
attracting case uses $r=-10^{-5},b=0$ with moving coordinates.

Across the 81 measured rows this build gave 11 false stable signs, one
false unstable sign and six unstable signs on neutral cases. In 17 of
these 18 rows the absolute log determinant error was below $10^{-8}$.
These counts describe correlated rows in deliberately difficult cases.
Later engines can withhold or correct any of these signs.

## Direct return in a moving basis

With `angle=0.37`, `twist=1`, $G=5.03$ and $\phi=0$, the transverse
return matrix in physical coordinates is
$R(0.37)\operatorname{diag}(e^{T(r+b)},e^{T(r-b)})R(0.37)^T$.
Two native RK4 integrations from $(u,v)=(10^{-5},0)$ and
$(0,10^{-5})$ measure its columns after rescaling. This is exact in
amplitude because the transverse equations are linear.

At 512 steps this check also produced a spurious complex pair. The
maximum matrix entry error fell from $1.16\times10^{-4}$ at 512 steps
to $7.22\times10^{-6}$, $4.50\times10^{-7}$ and $2.81\times10^{-8}$
at 1,024, 2,048 and 4,096 steps. The finest run recovered both real modes.

Compare complex modes under refinement. At 32 and 48 intervals the AUTO
pair had nearly identical moduli of 0.99999372 while the imaginary parts
changed from about $\pm3.28\times10^{-4}$ to $\pm1.35\times10^{-5}$.
A matching determinant, accurate phase and agreement of the two radii
can all coexist with an incorrect stability sign.

A separate check kept 32 intervals and the moving case settings while
changing only `ncol` in the continuation call. Three and four collocation
points gave radii 0.9999937156 and 0.9999937169. Five and seven gave
1.0000063172 and 1.0000062832. The exact largest transverse radius is
1.0000062832 at every gain.
