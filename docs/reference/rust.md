# rust

Open the experimental Rust backend for a saved model in the desktop app.

## Syntax

```text
run backend rust
run
run backend c
rust open
rust set NAME=VALUE
rust run
rust wait
rust cancel
rust export FILE.csv
```

- **In the app:** choose **Run → Run button backend → Rust workspace curve** for ordinary runs and F5. **Run → Rust experiment** opens the dedicated panel.
- **In Python:** select `xs.load(path, backend="rust")` with the experimental package or a local Rust CLI build.

## Description

Choose **Run → Scientific analysis with Rust** to analyze the current model, parameters and initial state. Select an operation, inspect the result columns and plot, then save the complete JSON or an executable Python session. The source fingerprint, selected evaluator, settings and termination reason travel with the result. [Experimental package examples](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/python/README.md)

The ordinary Rust run uses the saved model and the current parameter and initial-condition panels. The dedicated experiment view has its own settings. Both can use a persistent native model handle. Diagnostics identify the backend, source fingerprint and stopping condition. Use `run backend c` to return the ordinary Run button to the C engine.

## Examples

Save this model as `oscillator.ode` and open it in XPP Lab.

```ode
par k=1
x'=v
v'=-k*x
init x=1,v=0
@ meth=rungekutta,dt=.03125,total=2,maxstor=1000
done
```

1. Choose **Run > Rust experiment**. Set `k` to 4 and `x` to 0.5. Run the experiment and export the completed trajectory.

```text
rust open
rust set k=4
rust set x=0.5
rust run
rust wait
rust export run.csv
script replay.py
```

```python
import xpplab as xs

with xs.load("oscillator.ode", backend="rust") as model:
    result = model.run(k=4, x=0.5)
    result.to_csv("run.csv")
```

## Settings

The window offers a method, starting time, duration, step size, output stride, transient and bound. Adaptive BS3(2) also accepts relative and absolute tolerances. `rust set` changes the named model parameter or initial value.

## Results

The window displays the time series, phase plane and run diagnostics. CSV export writes the completed binary64 trajectory. Saving a session as Python records the source fingerprint and Rust backend selection.

## More about

Reopen the dedicated experiment after saving changes outside the model builder. Use the structured editor’s compile operation to check edits and its undo and redo controls to revisit source revisions.

## Tips

Use `rust wait` before exporting in a scripted desktop session. The oscillator example yields 65 observations including its initial state and final time of 2.

## Algorithms

The example uses classical fourth-order Runge–Kutta. Its analytic solution is x(t) = 0.5 cos(2t) and v(t) = −sin(2t).

## When it fails

Read the diagnostics when a model uses an unsupported method or a run stops early. For a local build, place the native Rust library beside the desktop executable. The optional CLI transport accepts an absolute executable path through `XPPLAB_RUST_CLI`.

## References

[Qualified native methods and user interfaces](../development/rust-edition.md).

## See also

[Integrate with the C engine](run.md) and [save the session as Python](script.md).

## Version history

Added in the Rust Edition Cycle II experiment.
