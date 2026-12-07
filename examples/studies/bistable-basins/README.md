# Basins with an exact separating boundary

Which initial conditions lead to each of two stable states? Set
$u=(x+y)/2$ and $v=(x-y)/2$. The model integrates the equivalent planar
system $u'=u-u^3$, $v'=-v$. The sign of $u(0)$ is invariant. Positive and
negative initial values approach the sinks $(x,y)=(1,1)$ and $(-1,-1)$.
The line $x+y=0$ leads to the saddle at the origin. At either sink the
two eigenvalues are $-2$ and $-1$ in inverse model time units.

The study computes a Newton equilibrium for each supplied guess, checks its
residual, and evaluates the eigenvalues of the extrapolated central-difference
Jacobian. It integrates independent trajectories on a 17-by-17 grid with
RK4 step 0.025 and stores every fourth step. To receive a sink label, a
completed run must be within 0.02 of that sink in each coordinate throughout
the stored samples bracketing the final time unit. Zero denotes an unresolved
initial state. The result depends on the integration horizon, output
frequency, radii, dwell time and choice of stable targets.

For elapsed time $s$, independent endpoint values follow from

$$
u(s)=\frac{u_0}{\sqrt{u_0^2+(1-u_0^2)e^{-2s}}},\quad v(s)=v_0 e^{-s}.
$$

At time 10 the full grid assigned 136 samples to each sink and left all
17 points on the exact boundary unresolved. The largest absolute endpoint
error over both coordinates was $5.87\times10^{-8}$ or smaller on Windows.
The sparse run first samples a 9-by-9 grid. It refines each cell with
mixed or unresolved corners, for a total of 163 integrations. All 163
labels agreed with the full grid. The other 126 locations retain the
unsampled label -1. A small or disconnected basin can lie wholly inside a
cell with agreeing corners. Use a denser pilot grid to investigate that
possibility on other models.

## Run and transfer

Install the matching development Python package and engine, NumPy and
Matplotlib. From the repository root run

```sh
python examples/studies/bistable-basins/study.py --output results/basins
```

Copy the whole result directory to the other machine. From the copied
directory, replay into a new directory.

```sh
python study.py --replay record.json --output repeat
```

The record follows the existing spring study's schema 1 bundle convention.
Its `study` identifier selects the basin workflow. The `recipe` contains
the ordered grid axes, Newton guesses, tolerances, solver settings and
parameters. The record also stores the effective settings, equilibrium
spectra, engine version and binary digest, library versions, ordered
operations, figure definition, observed outcomes and SHA-256 digests of
the source, script, CSV tables and figure. The study is deterministic.
Desktop sessions and browser analyses retain their own replay formats.

Both CSVs use row-major order, with the horizontal coordinate varying
fastest. Each row gives the initial point, label, completion status,
last stored time and final coordinates. Unsampled rows carry empty numerical
outputs. Replay checks the original files' hashes, recomputes both grids,
checks the exact solution and compares the transferred tables. Initial
points, statuses and labels must match exactly. Endpoint times and coordinates
use absolute and relative tolerances of $2\times10^{-6}$ across platforms.
The regenerated record identifies the local engine and libraries.
