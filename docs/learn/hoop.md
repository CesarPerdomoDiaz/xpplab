# Where does a bead settle on a spinning hoop?

Release a bead just to the right of the bottom of a vertical hoop.
At low rotation speed it returns to the bottom. At high speed it climbs
the hoop. Does the final angle tell you when the bottom loses stability?

## Model and prediction

The rigid hoop has radius $R$ and rotates about its vertical diameter
at constant angular speed $\Omega$. The bead is a point mass. Gravity
and viscous drag act along the track. Measure $\theta$ in radians from
the downward vertical and time in units of $\sqrt{R/g}$. With
$s=\Omega^2R/g$ and dimensionless damping $c$, the equations are

$$
\dot\theta=v,\qquad \dot v=\sin\theta(s\cos\theta-1)-cv .
$$

At the bottom the characteristic polynomial is
$\lambda^2+c\lambda+1-s$. For $c>0$ the bottom attracts nearby beads
when $s<1$ and becomes a saddle when $s>1$. Two attracting branches
$\theta=\pm\arccos(1/s)$ emerge at a supercritical pitchfork.
The top at $\theta=\pi$ is unstable.

## Test the threshold

Open the lab below. Use **drag** 0.8, **V** 0, RK4, time step 0.015625
and end time 64. Change **spin** and **TH** and run again.

| spin | TH at time 0 | TH at time 64 (rad) |
| ---: | ---: | ---: |
| 0.5 | 0.1 | approximately 0 |
| 1 | 0.1 | 0.074609 |
| 2 | 0.1 | 1.047198 |
| 2 | −0.1 | −1.047198 |
| 2 | 0 | 0 |

At the threshold the linear restoring force vanishes. The bead is still
moving at time 64. Above threshold a bead exactly at rest at the bottom
stays there. Disturb it slightly in either direction before inferring
stability. A map of final angles alone can mislead in both cases.

The notebook checks both stable branches. To check dissipation, differentiate
$E=v^2/2+1-\cos\theta-(s/2)\sin^2\theta$ and recover $\dot E=-cv^2$.
Set **drag** to 0 and halve the time step to 0.0078125 with end time 32.
Compare energy drift over the same interval.

<!-- xpplab-study -->

See [École Polytechnique, MAP551, section 4.3, equation 6](https://www.cmap.polytechnique.fr/~massot/MAP551_web_20182019/Notes/MAP551_PC6_3A_MassotSeries_2018_2019.pdf#page=4)
and S. H. Strogatz, *Nonlinear Dynamics and Chaos*, second edition,
section 3.5. This exercise retains inertia.
