# Where does the oscillation begin?

The [Wilson–Cowan teaching model](../../classics/wilson_cowan.ode) has two
dimensionless rates, excitatory $u$ and inhibitory $v$. It illustrates
two interacting populations. The parameters are illustrative.
For a first pass, open the [neuroscience lesson](../../../docs/learn/neuroscience.md).
For the calculation in the desktop app see
[auto doublezero](../../../docs/reference/auto-doublezero.md).

Run the independent checks from a checkout with the native engine, the
Python package, NumPy and SciPy. A failed gate exits with an explanation.
The output includes the actual model digest, Python and library versions,
settings, point counts, stopping conditions and numerical differences.

```sh
python examples/studies/wilson-cowan/verify.py --out wilson-cowan.json
```

## From the rates to the Hopf point

The model uses a shifted hyperbolic tangent. The independent Python right
hand side uses $S(z)=1/(1+3e^{-z})$ and the equations

$$
\dot u=-u+S(12(u-1/4)-8(v-1/4)+p),\qquad
\dot v=-v+S(8(u-1/4)-4(v-1/4)/3+q).
$$

Write $p$ for drive and $q$ for bias. At equilibrium let $a=u(1-u)$,
$b=v(1-v)$. The Jacobian has rows $(12a-1,-8a)$ and $(8b,-1-4b/3)$.
At zero input, $u=v=1/4$, its trace is zero and determinant $11/16$.
Consequently the linearized oscillation period is $8\pi/\sqrt{11}$.
Implicitly differentiating the equilibrium at fixed bias gives
$du/dp=15/44$ and $dv/dp=9/22$. The trace crosses zero with slope $39/22$.
The signed cubic test in the native engine gives a supercritical Hopf.
The independent check follows the attracting cycles on the positive side.

In the Windows development run, changing drive from −0.08 to +0.08
changed the largest real part from −0.0790710 to +0.0640021. Both
equilibria matched SciPy root solves within $2\times10^{-16}$. The
numerical Jacobian had larger errors, at most $1.61\times10^{-7}$ in
the eigenvalues. The independent DOP853 and Radau solutions agreed within
$4.7\times10^{-12}$ at time 32.

Halving the RK4 step from 1/2 to 1/4 and then 1/8 gave observed orders
4.01 and 3.93 for the damped solution, 3.83 and 3.86 for the growing
oscillation. The errors are maxima over both states and every output
time. At 1/64 both maxima are near $1.5\times10^{-8}$ because XPPAUT
stores these rows in binary32. Do not expect fourth-order convergence of
the **stored values** below that scale.

## The second parameter

Trace zero requires $a=1/6+b/9$. Insert this in the determinant to obtain
$\omega^2=48ab-1$. Given $v$, recover $u$ from the lower root, then invert
each sigmoid by $S^{-1}(z)=\log(3z/(1-z))$. This gives the entire local
Hopf locus independently of AUTO. Across the four continuation runs, the
largest absolute differences in $u,p,q,\omega^2$ were below
$2.7\times10^{-9}$ on Windows. The increasing-frequency branch stopped
at the parameter bound. The other three stopped at 120, 160 and 240 points
with positive frequencies 0.102, 0.0768 and 0.0515. These runs set
`itnw=12` and `itmx=20`. The desktop lesson uses the default iteration
limits, so its arclength steps and final frequency differ.

At a double zero, $b=\sqrt{3}/2-3/4$. The lower-rate solution is
$(u,v)=(0.234591594327,0.133974596216)$, with
$(p,q)=(-0.827253522761,-0.799085045588)$. The Jacobian has rank one.
After eliminating $p,q$, the augmented determinant is
$ab(576a+64b)(1-2u)(1-2v)$, about 0.8974. An independent
[Jordan-chain projection](../../../python/tests/test_double_zero.py)
checks both nonzero quadratic coefficients using analytic sigmoid
derivatives. The three estimates agreed with the closed form to
$5\times10^{-12}$. The generic tool reports a **candidate**. These
checks do not locate the associated homoclinic orbit.

## Period and stability

AUTO steps across the parameter limit 0.084. Shooting at 0.084 would
compare different cycles. Instead, use the actual terminal drive, about
0.08972725, in a separate transient, section crossing, and two-variable
root solve for the return with $u=1/4$, $\dot u>0$. Check that the return
has one resolved maximum and minimum. For a planar autonomous cycle one
Floquet multiplier is 1. Liouville’s determinant formula gives the other
as $\exp\int_0^T\mathrm{tr}(J(t))\,dt$. Integrate the divergence along
the solution, using the current sigmoid outputs for its derivatives.

The independent period is about 7.39922114 and the transverse multiplier
about 0.377808, consistent with attraction. The table gives absolute
differences from the independent solution at **each mesh's own drive**.

| Intervals | Period | Transverse multiplier | Larger error in the two sampled extrema of u |
| ---: | ---: | ---: | ---: |
| 15 | 1.68e−8 | 8.32e−8 | 4.94e−5 |
| 30 | 8.93e−11 | 1.41e−9 | 1.39e−5 |
| 60 | 6.56e−13 | 1.81e−11 | 9.38e−7 |
| 120 | 2.40e−13 | 2.61e−11 | 1.42e−6 |

These are the initial Windows observations with four collocation points
per interval and mesh adaptation. The identical 15-interval request in
[the Linux investigation](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49677724295)
missed the neutral multiplier target (1.10e−7), transverse target
(2.33e−7) and sampled extrema target (1.54e−4). The cycle still closed
to 1.54e−9. A good closure alone is insufficient. The AUTO routines
`rmxups` and `rmnups` measure extrema over stored samples. Redistributing
those samples changes how closely they approach a peak.

The verifier retains these four initial attempts and names every
failed measure. At each interval count it independently follows the
same branch at the highest supported order (`ncol=7`) on a fixed
phase grid (`iad=0`). The branch steps and accuracy targets stay the
same. Require the same point count, endpoints within 1e−6 in drive,
all high-order checks, and improvement of every missed measure.
This table records the second Windows run.

| Intervals | Period | Transverse multiplier | Larger sampled extrema error |
| ---: | ---: | ---: | ---: |
| 15 | 3.96e−13 | 1.14e−8 | 4.41e−5 |
| 30 | 2.94e−13 | 2.47e−11 | 3.36e−5 |
| 60 | 3.30e−13 | 5.41e−12 | 1.93e−6 |
| 120 | 3.51e−13 | 7.47e−12 | 1.89e−7 |

The final two period discrepancies are comparable to the independent
integration uncertainty. Neither the sampled extrema nor the multipliers
improve monotonically. The last time in the binary32 orbit table differs
by about $2\times10^{-7}$. Use the branch period for precision work.

For context, see [the history of Wilson–Cowan rate models](https://pmc.ncbi.nlm.nih.gov/articles/PMC4763930/)
and Kuznetsov’s [Bogdanov–Takens bifurcation](https://doi.org/10.4249/scholarpedia.1854).
The coefficients and acceptance tests in this example are specific to
the included teaching model.
