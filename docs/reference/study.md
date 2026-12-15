# study

Inspect a saved two-axis experiment in **Workspace > Studies**. The map
and CSV preserve every requested cell, including those with no measurement.

## Syntax

```text
study open FILE.json
study cell ROW COLUMN
study export FILE.csv
study close
```

## Description

Select **Open grid JSON...** to read an archive from Python or MCP. The
desktop checks the file in a separate Python process. Opening a grid leaves
the current model, its parameters and its trajectory alone. The reader
does not run the saved model. Choose **Cancel reading** to stop the reader.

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
The viewer accepts grid archives up to 16 MiB and 400 cells. Use the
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

## More about

The CSV has one row per requested cell, with one-based indices, both
coordinates, status, value and elapsed transient. The headers name the
axes, measure and variable. A missing measurement has an empty value field.
Keep the JSON for the source, settings, per-run diagnostics and recovery.

## Tips

Save a copy of the JSON before resuming the study. A saved desktop
script checks the fingerprint of the original record before using it.
Compare archives with `study.compare(other)` and continue the unfinished
prefix with `study.resume()` in Python.

## Algorithms

The viewer uses [read_grid](../python/reference.md) to validate the
record and its measured prefix. The archive fingerprint is a SHA-256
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
