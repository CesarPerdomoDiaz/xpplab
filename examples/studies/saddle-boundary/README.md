# Can a saddle tangent locate a curved basin boundary?

At the saddle in `boundary.ode`, **both finite starts along the stable
tangent go to the lower sink in forward time**. Tracing them backward
still gives a useful approximation to the boundary. This study measures
the two effects separately.

From a checkout with the matching XPP Lab Python package, NumPy and C
engine (API 38), run

```sh
python examples/studies/saddle-boundary/study.py --output results/saddle --plot
```

Choose a new output directory. Omit `--plot` to run without Matplotlib.
The optional `summary.png` shows the sampled destinations and independent
refinement tests. All runs are local. The MCP check uses the in-process
`Session` and needs no server or SDK.

## Exact solution and directions

Set $s=(x-\mathrm{base})/u$ with $u=1/\mathrm{scale}$ and
$w=y-g(s)$ with $g(s)=a s+b s^2$, where $a$ is `tilt` and $b$ is `bend`.
Substitution gives $\dot s=-s$ and $\dot w=w-w^3$. Thus

$$
s(t)=s_0e^{-t},\qquad
w(t)=\frac{w_0}{\sqrt{w_0^2+(1-w_0^2)e^{-2t}}},\qquad
y(t)=g(s(t))+w(t).
$$

The formula applies wherever the denominator is positive. For positive
time the sign of $w_0$ selects the sink at $(\mathrm{base},\pm1)$.
Only $w_0=0$ leads to the saddle at $(\mathrm{base},0)$. Its right
eigenvectors in $(x,y)$ coordinates are $(u,a)$ for $-1$ and $(0,1)$ for
$+1$. A stable tangent displacement of $\pm\delta(u,a)$ gives
$w_0=-b\delta^2$ for either sign. During backward integration $|w|$
shrinks for these starts, while $|s|$ grows. Following the tangent for a
finite distance introduces a geometric error even with exact integration.

## Branches and two independent controls

Use `base=0`, $a=1/2$, $b=2$, $u=1/4,1,4$ and
$\delta=1/512,1/1024,1/2048$. The largest component of an automatic
`manifolds()` launch is $d=0.1|h|$. Set $|h|=10\max(u,1/2)\delta$.
To match that start, `shoot` needs a Euclidean distance of
$\delta\sqrt{u^2+1/4}$ for the stable direction and $d$ for the unstable
direction. Follow the stable pair backward and the unstable pair forward
for 6.25 time units with RK4. The study checks both signs, the stored
times, solver termination and all 58,312 samples across 72 trajectories.

On a Windows API 38 run the maximum absolute error in either $s$ or $y$
was $5.16\times10^{-6}$ across these nine configurations. Linear
interpolation of the two stable branches at $s=\pm1/8,\pm1/4$ missed
$g(s)$ by at most $7.48\times10^{-5}$. The central section uses the
exact saddle. Interpolation depends on where a section falls between
samples. At $u=4$ the three maximum section errors were
$7.47\times10^{-5}$, $8.05\times10^{-6}$ and $1.15\times10^{-5}$.
This coupled scan alone cannot establish an order of convergence.

The controls use `shoot` with $u=1$ over 2.5 time units, varying one
quantity at a time. The table shows maxima across both stable signs.

| Halvings | RK4 step, fixed $\delta=1/32$ | Trajectory error | Offset $\delta$, fixed step $1/32$ | Initial gap |
| --- | --- | --- | --- | --- |
| 0 | 1/4 | 2.52e-5 | 1/32 | 1.953125e-3 |
| 1 | 1/8 | 1.75e-6 | 1/64 | 4.8828125e-4 |
| 2 | 1/16 | 1.15e-7 | 1/128 | 1.220703125e-4 |

The trajectory error compares each saved sample with the exact solution
from the finite start. It falls by factors of 14.4 and 15.3, approaching
the RK4 factor of 16 before single-precision storage limits the comparison.
The initial gap measures $|w_0|$ and falls by exactly four on each halving.

## Independent basin observations

At each of the five sections take $g(s)$ and $g(s)\pm1/32$. Crossing the
five section coordinates with the ten distinct heights gives 50 starts.
Search from the two sinks and the saddle. The classifier checks the last
time unit against each sink with tolerance 0.02 in both coordinates,
using 65 observations spaced 1/64 apart. The study compares the recorded
extrema and labels to the exact solution at every observation time.
Ten adjacent starts also get a separate direct trajectory comparison.

| Duration | RK4 step | Largest endpoint error | Largest dwell extremum error |
| --- | --- | --- | --- |
| 8 | 1/64 | 9.30e-7 | 9.30e-7 |
| 8 | 1/128 | 5.80e-8 | 5.80e-8 |
| 12 | 1/128 | 3.17e-6 | 3.17e-6 |

All 45 off-curve samples agreed with the analytical sink at every stage.
The five starts on the curve remained unresolved. Near $w=0$ a small
transverse numerical error grows approximately as $e^t$. Extending the
observation time can therefore increase errors. The exact solution
establishes the boundary here. Finite-time observations alone would
leave open the behavior between samples and at later times.

## Two ways to get a direction wrong

* **Translation.** Use `base=100`, $a=0$, $b=8$ and $u=1$. The stable
  tangent is horizontal. A forward difference of length $q=0.1$ in $x$
  gives $-24q+512q^5=-2.39488$ for the lower-left Jacobian entry,
  whose exact value is zero. Even with both diagonal entries exact,
  the triangular matrix keeps its eigenvalues while tilting the stable
  direction by about 50 degrees. The study checks both starts at distance
  $1/256$ and all four trajectories, comparing `saddle_manifolds` CSV
  values, diagnostics and sample hashes with a fresh Python run.
  Near 100 half the spacing of binary32 samples is $2^{-18}$, so the
  absolute tolerance for $x$ is $4\times10^{-6}$.
* **Map.** In `flip.ode` the new $x$ is $-2x$ and $y-x/2$ contracts by
  $1/2$. For both launch signs the expected state after $n$ iterates is
  $\pm0.1(-2)^n(1,1/2)$. The sign alternates at every iterate. Both
  interfaces reproduce all seven samples to within $3\times10^{-7}$.
  The map is mathematically invertible. The forward solver supplies no
  inverse for tracing the stable direction, which the study checks.

## Replay and inspect

`record.json` identifies the engine, file hashes, settings, errors, CSVs
and two basin archives. The study reopens the first archive, replays its
search and integrations, and compares the results with the second. Run the
copied script in a fresh directory to repeat the complete experiment.

```sh
python results/saddle/study.py --output results/repeated
```

Archive filenames can differ. Use `record.json` to locate the data.
Each `branches.npz` table contains the negative and positive stable
branches followed by the negative and positive unstable branches. Its
columns are time, automatic $(s,y)$, shooting $(s,y)$ and exact $(s,y)$.
For example, to inspect the first pair of automatic launch points, run

```python
import json
from pathlib import Path
import numpy as np

folder = Path("results/saddle")
record = json.loads((folder / "record.json").read_text(encoding="utf-8"))
with np.load(folder / "branches.npz") as samples:
    table = samples[record["branches"][0]["table"]]
    print(table[:2, 0, 1:3])
```
