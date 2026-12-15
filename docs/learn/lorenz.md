# Two wings of the Lorenz attractor

An idealized model of convection describes the strength of a circulating
flow $x$ and two temperature modes $y,z$. Its equations are

$$
\dot x=\sigma(y-x),\quad \dot y=x(r-z)-y,\quad \dot z=xy-bz.
$$

At $\sigma=10$, $r=28$, $b=8/3$, the two nonzero equilibria are
$(\pm\sqrt{72},\pm\sqrt{72},27)$, with matching signs. The symmetry
$(x,y,z)\mapsto(-x,-y,z)$ exchanges them. A trajectory winds around one
side before switching to the other. The symmetry explains the paired
lobes. A picture alone cannot establish chaos.

## Reproduce the projection

1. Open the simulation below. Start from $(1,1,1)$ with fourth-order
   Runge–Kutta, step 0.01 and end time 40. Compare **X** against **Z**.
2. Run again with initial **X** set to 1.00001. Export both CSVs. Compare
   early samples, then the order in which the trajectory visits the lobes.
3. For the gallery figure, download the model and notebook below. Run the
   notebook from the first cell. It uses the model's longer interval of
   60 and step 0.005. Compare the geometry, since trajectories with
   different discretizations can separate over time.

[Edward N. Lorenz, Deterministic Nonperiodic Flow (1963)](https://doi.org/10.1175/1520-0469%281963%29020%3C0130%3ADNF%3E2.0.CO%3B2)

<!-- xpplab-study -->
