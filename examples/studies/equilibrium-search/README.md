# Newton search and physical attraction on the same grid

Start at $(0.5,0.5)$. Newton's method converges to $(-1,-1)$.
Forward integration approaches $(1,1)$. Both answers are correct.
The first describes convergence of a numerical iteration. The second
describes attraction under the flow.

## Reproduce the comparison

Use the development Python package, NumPy and the C engine with API
33 or later. From the repository root run

```sh
python examples/studies/equilibrium-search/study.py --output results/equilibrium-search --plot
```

Omit `--plot` to run without Matplotlib. The script prints the path to
`record.json` in a fresh directory. It saves the source, script, original
studies, fresh replays and `comparison.csv` there. With `--plot` it also
saves `attraction.png`. The plot marks the example start in both panels.

## Two independent predictions

In `wells.ode` each coordinate follows $u'=a u(1-u^2)$, with $a=1$
for $x$ and $a=1.5$ for $y$. Each coordinate has roots $-1,0,1$.
The corresponding Jacobian entry is $a(1-3u^2)$. The nine planar
equilibria therefore include four sinks, four saddles and a source.

The exact Newton update and forward solution are

$$
N(u)=\frac{2u^3}{3u^2-1},\qquad
u(t)=\frac{u_0}{\sqrt{u_0^2+(1-u_0^2)e^{-2at}}}.
$$

$N(0.5)=-1$ in a single step. For $|u|\leq 0.25$ the update decreases
every nonzero magnitude and converges to zero. At $|u|=0.75$ or $1.25$
it reaches a magnitude above one and converges to the root of the
same sign. The flow preserves the initial sign for all nonzero starts.
An axis stays invariant and leads to a saddle or the source.

## What the archive checks

* Two Monte Carlo searches use 200 starts each and seed 17. Only the
  sampling box changes. On Windows with API 33, the box $[-10,10]^2$
  missed the origin. The box $[-1.5,1.5]^2$ found all nine roots.
  Replay reproduced both ordered results. The script requires the
  smaller box to recover all nine, and reports missing roots from
  either box. XPPAUT returns only distinct roots for this operation.
* The explicit Newton search uses the 81 points on the plotted grid,
  starting with the model's initial state $(0,0)$. It compares the
  result of **each** attempt against the scalar update and analytic
  spectrum, including 72 grouped attempts. It records both the raw
  and independently checked coordinates and residuals. Every mathematical
  root occurred nine times.
* The basin study uses the four checked sinks from the smaller box.
  It saves a checkpoint after the first stage, then resumes. The
  three RK4 runs have $(dt,T)$ of $(1/16,5)$, $(1/32,5)$ and
  $(1/32,10)$. Each samples every $1/8$ time unit. A sink assignment
  requires both coordinates within 0.02 of the same target at all
  nine samples spanning the final time unit of each run.
* All 243 stage and initial-state pairs agreed with the analytical
  dwell labels. The largest absolute error in any stored endpoint or
  dwell extremum was $5.51\times 10^{-8}$ or smaller on Windows. The
  script requires errors below $2\times 10^{-6}$. The first two runs
  had equal maximum errors at the stored output precision. This
  comparison cannot establish an order of convergence.

| CSV `comparison` | Outcome | Initial states |
| --- | --- | ---: |
| `same_sink` | Newton found the sink approached by the trajectory. | 16 |
| `wrong_sink` | Newton found a different sink. | 20 |
| `non_sink` | Newton found a saddle or source while the trajectory approached a sink. | 28 |
| `axis` | The invariant axis approaches no sink. | 17 |

A rule that used Newton's result as a physical prediction would name
the wrong sink in 20 of the 36 cases where it names one. The basin
calculation assigned all 64 off-axis starts correctly and kept all
17 axis controls unresolved. These counts describe the selected grid.
A finite observation window alone cannot prove asymptotic attraction.

## Inspect or transfer

The manifest `record.json` identifies the engine and stores relative
filenames, SHA-256 digests, counts, errors and replay comparisons.
The field `basins.stages` records false labels per stage. The column
`attempt` in `comparison.csv` indexes the ordered Newton attempts from
zero. Read the actual grouped candidate for that row. The CSV's
`newton_x` and `newton_y` give the matched analytical root. The
`raw_` and `checked_` columns retain the measured positions.

Copy the result directory to another machine and inspect the native
study JSON files without opening a model.

```sh
python -m xpplab.recover .
```

From the copied directory, the following verifies the file hashes and
reads the recorded search. Hashes detect edits but cannot establish
who created the files.

```python
import hashlib
import json
from pathlib import Path
from xpplab.equilibria import read_equilibria

record = json.loads(Path("record.json").read_bytes())
for name, digest in record["sha256"].items():
    assert Path(name).name == name
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest
study = read_equilibria(record["targeted"]["study"])
print(study.counts)
```

Run `python study.py --output repeat` only if you trust the copied script
and model. It writes another independent bundle. Compare the search and
basin `record_sha256` fields on the same build. Different binaries can
change exact values, ordering and recorded hashes. Retain the analytic
checks across builds.
