# Explicit experiment backends

`xpplab-experiment` loads a model with a caller-selected Rust parser or an isolated API 30 C library. Each complete or partial run returns an owned numerical table and a termination category. Scientific errors such as a bound crossing retain available observations. Loading, invalid requests and transport failures return an error.

```rust
use std::sync::atomic::AtomicBool;
use xpplab_experiment::{Backend, Experiment, Status};

fn decay() -> Result<(), xpplab_experiment::Error> {
    let source = "par rate=2\ninit x=3\nx'=-rate*x\naux q=x^2\n@ dt=.1,total=1\ndone\n";
    let mut model = Experiment::from_source(Backend::Native, source)?;
    assert_eq!(model.states()[0].default, 3.);
    model.set_parameter("rate", 1.)?;
    assert_eq!(model.rhs(0., &[2.])?, [-2.]);
    let run = model.run(&AtomicBool::new(false))?;
    assert_eq!(run.status, Status::Completed);
    assert_eq!(run.trajectory.rows, 11);
    Ok(())
}
```

Select `Backend::Legacy { worker, library }` with absolute paths to trusted binaries. The C engine accepts its own language, including model events, lookup tables and solver options outside the Rust grammar. `from_path` opens the model in its parent directory so relative dependencies resolve there. `from_source` writes an isolated temporary snapshot with owner-only Unix permissions. Every run carries the SHA-256 of the top-level source bytes. Archive external tables, includes, dynamic libraries and any other dependencies for reproducibility.

The report records the requested and executed backend, model path when supplied, method selection, ordered state and auxiliary names, precision, requested endpoint, achieved time and last stored time. For a C model using `only`, auxiliary metadata follows the selection and order of exported columns. Native trajectories use binary64. Ordinary C stored columns are binary32 widened to binary64 on copying. The native method and settings are typed. The C method selection is the API 30 `METH` integer, and the original ordinary-run JSON includes its name, step, error-control and output-coordinate information. Range or ensemble operations can omit those diagnostics and yield `Unreported`. Work and evaluation counts are optional when the engine does not expose them. A parameter or initial-condition override belongs to the individual experiment. Declaration defaults retain their loaded values.

`run_with_deadline` takes an `AtomicBool` and an optional monotonic `Instant`. Rust stops at a step boundary and returns the valid prefix. Interrupting C before dispatch preserves its worker. Interrupting an active C call reaps the worker, returns the interruption reason and requires reopening that model. Already returned tables and other workers remain usable. C cannot export a newly accumulated prefix after its process has been terminated.

Real-engine controls cover simultaneous Hénon and logistic iterates, 8,001 periodic rotation samples, reverse Euler, modified Euler, auxiliary ordering, a legacy-only terminal event, independent deadlines and the two C delay-history modes. Run `cargo test -p xpplab-experiment -- --include-ignored` with the worker and engine configured. [Worker setup](../../legacy-ffi.md) · [Native methods and controls](../../integrators.md)
