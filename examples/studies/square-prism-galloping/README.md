# Two galloping amplitudes at one wind speed

A spring-mounted square prism can sustain two stable transverse oscillations at
the same air speed. This study follows the equilibrium and periodic solutions
of the Parkinson–Smith quasi-steady force model, then tests which oscillation
two different releases approach. The force coefficients come from the published
square-prism model. The mass and damping below are illustrative.
[Parkinson and Smith (1964)](https://doi.org/10.1093/qjmam/17.2.225) ·
[Open force law and coefficients, Appendix A, Eq. A2](https://www.bsee.gov/sites/bsee.gov/files/tap-technical-assessment-program/052av.pdf#page=18)

## Reproduce the study

Install the development Python package and its matching engine, plus SciPy and
Matplotlib. From the repository root run

```sh
python examples/studies/square-prism-galloping/study.py --output results/galloping
```

`cycles.csv` contains the continued upper and lower displacements, period and
stability. `settled.csv` contains the final 20 time units of each release.
`galloping.png` plots both branches and the settled trajectories.
`record.json` includes the numerical results, versions, engine fingerprint,
file digests and replay command. The directory includes the model and script.
To repeat the AUTO branch in the desktop app, open `prism.ode`, run
`auto steady wind`, select the labelled HB and start its periodic branch.

## Equations and conventions

The prism moves across a uniform wind, on a spring with viscous damping.
For section width $B$, displacement $y$, natural angular frequency $\omega_0$,
air density $\rho$ and mass per unit length $m$, use $q=y/B$,
$\tau=\omega_0 t$, $U=U_\infty/(B\omega_0)$ and $\mu=\rho B^2/(2m)$.
Primes denote derivatives with respect to $\tau$. The model uses
$\mu=0.0005$, damping ratio $\zeta=0.02$ and positive $U$.

$$
q'=v,\qquad v'=-q-2\zeta v+\mu U^2 C(v/U),\qquad
C(s)=2.69s-168s^3+6270s^5-59900s^7.
$$

At rest, the Jacobian has determinant one and trace $2.69\mu U-2\zeta$.
The predicted onset is $U_H=2\zeta/(2.69\mu)=29.73978$, with angular
frequency one. AUTO recovered this speed and a period of $2\pi$. The starting
endpoint of an AUTO equilibrium branch has no computed eigenvalues. The
study checks stability at each subsequent computed point away from onset.

## Independent checks

The continued oscillations turn at reduced wind speeds 54.58189 and 36.80203.
A first-harmonic estimate uses $z=(A/U)^2$, where $A$ is the harmonic
velocity amplitude. Averaging $v v'$ over a cycle gives
$2\zeta/(\mu U)=2.69-(3/4)168z+(5/8)6270z^2-(35/64)59900z^3$.
Stationary points of this polynomial predict 54.58203 and 36.80175.
This is a weak-damping approximation.

An independent SciPy integration starts at a positive displacement maximum
and stops at the next positive maximum. Three separate roots of the return
map at $U=45$ give the following dimensionless quantities.

| Peak displacement / width | Period | Transverse multiplier | Stability |
|---:|---:|---:|---|
| 4.544745 | 6.283295 | 0.922045 | Attracting |
| 8.828441 | 6.283310 | 1.177795 | Repelling |
| 11.988596 | 6.283623 | 0.522979 | Attracting |

The script checks DOP853 returns with Radau. The derivative of the return
map agrees with the exponential of the divergence integrated over one period.
For each branch it repeats shooting at the actual wind speed of the nearby
AUTO point. Releases from rest at $q=6$ and $q=11$ settle on the smaller and
larger attracting orbits respectively. The middle orbit separates these two
responses on the positive-peak section.

The dimensional conversion requires a particular structure's width, mass,
stiffness and damping. The aerodynamic law assumes quasi-steady across-wind
loading on a square section. Vortex lock-in, angular motion and three-dimensional
flow lie outside the equations. The results verify solutions of this mathematical
model. Experiments on other orientations and structural parameters report
different hysteresis behaviour. [Nguyen, Macdonald and Cammelli](https://research-information.bris.ac.uk/ws/files/230701727/Non_across_wind_galloping_of_a_square_section_cylinder.pdf)
