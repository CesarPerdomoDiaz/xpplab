# study

Inspect a saved two-axis experiment in **Workspace > Studies**. The map
and CSV preserve every requested cell, including those with no measurement.
Open either parameter grids or finite-time equilibrium basin studies.

## Syntax

```text
study open FILE.json
study compare SECOND.json
study back
study cell ROW COLUMN
study export FILE.csv
study close
study projects
study pin NAME
study diff N
study restore N
study check
study save FILE.xpplab
study inspect FILE.xpplab
study cancel
```

## Description

Select **Open study JSON...** to read an archive from Python or MCP. The
desktop checks the file in a separate Python process. Opening a grid leaves
the current model, its parameters and its trajectory alone. The reader
does not run the saved model. Choose **Cancel reading** to stop the reader.
A cancelled read or invalid file leaves the previous study available.

**Study map** opens in the plot area. Each row or column has equal display
width or height, even for descending or nonuniform coordinates. The first
trial is at the top left. Click a cell, move the row and column sliders or
use **Ctrl + arrow keys** with the map in focus. Read the full coordinates
and measurement under the map. Numbers printed inside grid cells are
rounded. Use **View > Study map** or `show study` to reopen the tab at
the selected cell. **Close study** in the Workspace releases the archive.

Choose **Compare with another study...** to hold the open study as A
and compare a second study B without executing either model. Use **Back
to study A** to leave the comparison. The viewer checks the fingerprint
of A before reading B. Both paths and fingerprints appear in the saved
Python script.

### Run projects

Open **Workspace > Projects** to work with one completed run. Use
`study pin baseline` to keep the curve and its inputs. After a new run,
`study diff 1` compares the first frozen curve with the plotted run.
`study restore 1` replaces current inputs and runs again. The numbers
follow the frozen curves. Erasing curves clears the pins.

Enable **Link samples** in either plot. Hold the cursor with
**Ctrl + Space** and step through rows with **Ctrl + Left** or
**Ctrl + Right**. Use **Compare...** and **Values...** to compare
the two runs at exactly matching times.

For a trusted local model, **Check step** repeats the run, halves
the step and doubles the output stride. The largest change at shared
times measures sensitivity to the step size. It gives no error bound.
**Save project...** checks replay before writing a new archive.
Both actions need Python, NumPy and a complete forward ODE run with
Euler, modified Euler or RK4. Use **Inspect project...** to read an
archive without executing its model. Use **Cancel task** to stop the worker.

## Examples

For a system with a constant slope, the exact final value at time 2 is
the initial value plus twice the slope. Save a study after four of six trials.

```python
from xpplab.studies import run_grid

study = run_grid("par k=0\nx'=k\n@ total=2,dt=.125\ndone\n",
                 ("k", 1, 0, 3), ("X", 0, 1, 2), "X",
                 measure="final", max_trials=4)
print(study.completed, study.values.size)
print(float(study.values[1, 0]), str(study.status[1, 2]))
```

Evaluate `study.path` and use its value in place of FILE.json. The path occupies the remainder
of the command, so spaces need no quotes. Wait for the reader to finish in
an interactive window. Batch and screenshot commands wait automatically.

```text
study open FILE.json
study cell 2 1
study cell 2 3
study export all-cells.csv
```

Row 2, column 1 has initial value 1 and slope 1, giving 3. Row 2,
column 3 is unrun. After selecting a cell, the log and Python script retain
the selection. The Python indices start at zero.

## Settings

Choose an interpreter with NumPy using [python use](python.md).
The viewer accepts grid or basin archives up to 16 MiB and 400 cells. Use the
row and column controls for keyboard selection, including on narrow
screens. Choose a new CSV filename for each export.

## Results

The first axis runs across columns and the second down rows. Every cell
occupies one position in trial order. The axes can decrease or repeat.
The colours cover the finite measurements from low to high.

| Cell | Meaning |
| --- | --- |
| Measured | A number is available. Zero is a measurement. |
| Slash | The trial finished but the requested quantity was unresolved. |
| Cross | The trial failed. Read the stored error before retrying. |
| Blank | No result was accepted for this trial. |

### Reading a comparison

Compare two studies of the same kind at identical coordinates in the same
order. Grids must also have the same variable, measure and transient.
Select a cell for its individual outcomes. For a pair of finite grid
measurements, the signed difference is B minus A. The summary distinguishes
input and software changes from result and diagnostic changes.

| Mark | Interpretation |
| --- | --- |
| = | Equal measurements or the same label for identical ordered targets. |
| V | Different binary64 measurements, including a change in the sign of zero. |
| S | The status changed. This includes a previously unrun cell that now has data. |
| L | Same sink list but a different positive label. |
| ? | Different ordered sinks. Label numbers cannot be compared. |
| Blank | The same unavailable status on both sides. Neither side supplies a comparable pair. |

The comparison export contains the two outcomes for every trial. The
Python equivalent is `compare_cells(a, b).to_csv("pairs.csv")` from
`xpplab.studies`. In MCP use `action="compare"` with `grid_study` or
`basin_study` and inspect the `comparison_csv` path. An equal value in a
cell does not establish that the models, settings or causes of stopping
were identical.

### Equilibrium basins

A number identifies the same candidate sink in all three runs. Open
**Candidate sinks** for its location and the largest real part of its
eigenvalues. The numbers distinguish targets even when colours repeat.
The map shows the initial state at each sampled index. The first row
is at the top even when the second coordinate increases down the screen.

Select a cell to compare its baseline run with a run at half the time
step and then a longer run at that smaller step. The details show how
many samples were checked in the final dwell interval. For old records
without sampled bounds the window is marked unavailable. An unchecked
comparison and an unchanged assignment are different results.

- **Unresolved** covers disagreements and completed trajectories without
  a common positive label. Increasing the final time can change a result.
- **Incomplete** means that the necessary output did not reach the
  requested endpoint. A failed trial retains its separate status.
- **Unsampled** indicates a cell omitted by adaptive sampling.
  **Pending** indicates a missing stage in an interrupted study.
- **No targets** means that no candidate passed the sink tests. A search
  over finitely many starting guesses can miss a stable equilibrium.

The [curved basin example](https://github.com/CesarPerdomoDiaz/xpplab/tree/codex/xpp-scientific-integration/examples/studies/curved-basins)
has a known boundary. At the origin, the trajectory stays at a saddle.
This cell remains unresolved even though its integrations all finish.
No finite set of saved samples proves attraction.

## More about

The grid CSV has one row per requested cell, with one-based indices, both
coordinates, status, value and elapsed transient. The headers name the
axes, measure and variable. A missing measurement has an empty value field.
The basin CSV also retains stage labels, times, states, changes and
available dwell evidence. A positive sink label is meaningful only in
the context of that study's candidate list. Keep the JSON for the
source, targets, settings, per-run diagnostics and recovery.

## Tips

Save a copy of the JSON before resuming the study. A saved desktop
script checks the fingerprint of the original record before using it.
Compare archives with `study.compare(other)` and continue the unfinished
prefix with `study.resume()` in Python.

### Solver names in archived experiments

A coefficient declared as `par dt=2` and a time step declared as
`@ dt=.125` are independent. Axes refer to model variables and
parameters. New grid and path studies refuse a flat override when
its meaning would be ambiguous. Put coefficients and initial states
on `par` and `init` lines, and solver settings on `@` lines. The
`method` and `njmp` spellings are accepted on model option lines.

Archives record override order when it affects the computation.
Readers compare the section and integration diagnostics with the
recorded settings, including the tolerances actually used by CVODE.
Older files can lack some settings. A replay must reproduce the
recorded evidence. The reader cannot infer missing controls.

## Algorithms

The viewer shares validation with [read_grid and read_basins](../python/reference.md). The archive fingerprint is a SHA-256
digest of its canonical JSON, excluding the digest field itself.
This detects changes between viewing and replay. It cannot authenticate
who created an archive. Legacy records can lack a stored record digest.

## When it fails

On a hash mismatch, recover the original file. On a missing Python
dependency, select the interpreter that ran the study. To replay an
export, move the earlier CSV to a separate directory or choose a new
destination. The exporter refuses to overwrite an existing file.

## References

[Parameter sweeps and reproducible studies](../python/simulation.md).

## See also

[Range](range.md), [export](export.md), [save a Python session](script.md).

## Version history

Added in the development series after 0.3.0.
