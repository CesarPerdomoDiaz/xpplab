# A forced delay response close to neutral stability

The [source model](delay-forced.ode) tests the fixed-step method of steps
against a manufactured nonlinear solution, independently of the rotating
wave. The drive and the constant lag both have period one. With $w=2\pi$,
$s=\sin(wt)$ and feedback gain $b$, the equation is

$$
x'=w\cos(wt)+(0.4-b)s+0.4s^3-0.4x-0.4x^3+b x(t-1).
$$

Substitution gives the exact response $x=s$. Its linearization has
instantaneous coefficient $-1+0.6\cos(2wt)$. Setting
$v(t)=e^{0.3\sin(2wt)/w}u(t)$ cancels this oscillatory term and leaves
$u'=-u+b u(t-1)$. Choose $b=(1+\sigma)e^\sigma$ for real $\sigma>-1$.
Then $u=e^{\sigma t}$ and the leading multiplier is $e^\sigma$.
Indeed any root $z$ with real part larger than $\sigma$ would have
$|1+z|e^{\Re z}>b$, contradicting the characteristic equation.
Equality at the same real part requires zero imaginary part.

The [regression](../crates/core/tests/delay_forced.rs) perturbs the full
history by $\pm 10^{-5}v(t)$, including the initial value. It compares
the central difference of two nonlinear runs against the whole mode over
two periods. A third, unperturbed run checks the response itself. Run
from the Rust workspace with the following command.

```sh
cargo test --locked --offline -p xpplab-core --test delay_forced -- --nocapture
```

Windows x64, Rust 1.100.1, stage-relative interpolation. The maxima cover
$\sigma=-0.25,-10^{-6},0,10^{-6},0.2$. The last column follows only
the weakly unstable case with exact multiplier 1.0000010000005.

| Steps per period | Max response error | Max mode error | Max multiplier error | Estimated weakly unstable multiplier |
| ---: | ---: | ---: | ---: | ---: |
| 32 | 1.37e-5 | 2.54e-5 | 7.70e-6 | 0.999993665543 |
| 64 | 8.58e-7 | 1.58e-6 | 4.69e-7 | 1.000000550943 |
| 128 | 5.36e-8 | 9.82e-8 | 2.90e-8 | 1.000000972234 |
| 256 | 3.35e-9 | 6.30e-9 | 1.85e-9 | 1.000000998292 |

The coarse result puts the unstable mode on the wrong side of one.
At 256 steps the two weakly hyperbolic modes each lie more than twice
the last change from unity. The neutral control stays inside that band.
This empirical check gives no rigorous bound on another problem.

The period, orbit and perturbation direction are prescribed. This
exercise measures one directional return. Computing unknown periodic
solutions, recovering an entire monodromy spectrum and switching to a
delayed daughter branch require separate controls. For a comparison of
these operations see the [DDE-BIFTOOL manual](https://arxiv.org/abs/1406.7144).
