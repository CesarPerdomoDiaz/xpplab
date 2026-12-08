# rust

Open the experimental Rust backend for a saved model in the desktop app.

## Syntax

```text
rust open
rust set NAME=VALUE
rust run
rust wait
rust cancel
rust export FILE.csv
```

- **In the app:** choose **Run > Rust experiment**.
- **In Python:** select `xs.load(path, backend="rust")` with the experimental package or a local Rust CLI build.

## Description

The experiment window reads the saved model, accepts parameter and initial-condition edits and starts the Rust CLI in a separate process. The diagnostics identify the backend, source fingerprint and stopping condition.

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

The model and experiment settings belong to the Rust window. Reopen the experiment after saving edits to the source file.

## Tips

Use `rust wait` before exporting in a scripted desktop session. The oscillator example yields 65 observations including its initial state and final time of 2.

## Algorithms

The example uses classical fourth-order Runge–Kutta. Its analytic solution is x(t) = 0.5 cos(2t) and v(t) = −sin(2t).

## When it fails

Read the diagnostics if the grammar, method or model is unsupported or integration stops early. For a local build, place `xpplab-rs` beside the desktop executable or set `XPPLAB_RUST_CLI` to its absolute path.

## References

[Qualified native methods and user interfaces](../development/rust-edition.md).

## See also

[Integrate with the C engine](run.md) and [save the session as Python](script.md).

## Version history

Added in the Rust Edition Cycle II experiment.
