# toolbox

Run an installed Python analysis on a stored trajectory.

## Syntax

```text
toolbox list
toolbox run ID NAME=VALUE ...
toolbox status
toolbox cancel
```

## Description

Open **Run > Analyse the run > Installed toolboxes**. **Find installed
toolboxes** reads manifests from the Workspace's Python interpreter. Select an
entry to see its package, version, project link, compatibility and typed
inputs. **Activate and run** executes that package with your user permissions
in a separate worker. **Cancel** stops the worker.

## Examples

In the command window, wait for the discovery or calculation completion
message before starting the next operation.

```text
toolbox list
toolbox run oscillator-returns variable=X level=0 ascending=true
toolbox status
export returns.csv analysis
```

Use the command line for a fresh model run or an exported trajectory.

```shell
python -m xpplab.toolbox list
python -m xpplab.toolbox run oscillator-returns --model oscillator.ode --arg variable=X --arg level=0 --arg ascending=true --csv returns.csv --plot returns.png --replay replay.py
```

## Settings

Select the interpreter with `python use PATH`. Install the reference
distribution from a source checkout with
`python -m pip install --no-deps examples/toolboxes/oscillator-returns`.
The manifest declares stored-column, boolean, integer and numerical inputs.

The [reference index](https://cesarperdomodiaz.github.io/xpplab/toolboxes/index.json)
lists source packages with their tested versions. **oscillator-returns**
estimates section return times. **trajectory-excursion** computes the running
range of a column. The desktop can discover locally installed wheels offline.

## Results

A completed table appears in Analysis. Choose a vertical column to plot.
Choose **Export result...** or use `export FILE.csv analysis`. Saving the session records
the action, inputs, XPP Lab version and toolbox distribution version.

## More about

The desktop worker receives an immutable copy of the stored trajectory.
Full-model analyses that use other public methods on `xpplab.Model` can run
through the CLI. Replace `--model oscillator.ode` with `--trajectory run.csv`
for a snapshot from a specific run.

## Tips

For section returns, choose an output step small enough to resolve each
crossing. Replay requires the recorded input file and package versions.

## Algorithms

The reference **oscillator-returns** action interpolates section times on
segments between samples on opposite sides. An exact hit or a plateau uses
the first recorded time on the section if the trajectory subsequently emerges
on the opposite side. Successive crossings in the selected direction determine
the return intervals. A tangency contributes no crossing.

## When it fails

Duplicate identifiers and incompatible versions appear with diagnostics.
The return-interval analysis requires finite values, increasing times and
at least two crossings in the selected direction. When another model, run
or analysis supersedes a pending result, rerun the analysis on the new data.

## References

The toolbox manifest and local reference distributions are described in the
[toolbox design](../design/toolboxes.md).

## See also

[Export](export.md), [Python interpreter](python.md), [session scripts](script.md).

## Version history

Added in the 0.3.0 development series.
