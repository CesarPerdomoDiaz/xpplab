# Explicit experiment backends

`xpplab-experiment` exposes the common deterministic model inspection and vector-field operations. A caller supplies one UTF-8 model snapshot, selects a backend and reads state and parameter declarations in model order. The returned derivatives use binary64. Each call supplies a finite time and a finite value for each state.

```rust
use xpplab_experiment::{Backend, Experiment};

fn derivative() -> Result<Vec<f64>, xpplab_experiment::Error> {
    let source = "par rate=2\ninit x=3\nx'=-rate*x\ndone\n";
    let mut model = Experiment::from_source(Backend::Native, source)?;
    assert_eq!(model.states()[0].default, 3.0);
    model.rhs(0.0, &[1.5])
}
```

Select `Backend::Legacy { worker, library }` with absolute paths to the trusted worker and API 30 library to run the same code against C. Both selections require a model in the native deterministic ODE subset. For C, the adapter writes the validated bytes into an exclusively created directory under the user's temporary directory, opens a worker there and checks C's names, order and default values against the parsed source. Unix permissions restrict the directory and file to their owner. Normal destruction reaps the worker before removing the source. A crashed host can leave temporary files.

For integration, the native API accepts explicit step counts, stores binary64 samples and treats numerical or bound failure as an error. The C engine can store float columns, include auxiliary observations, halt on events or return a bounded prefix. Use the existing backend-specific run result to retain the scientific meaning of these outcomes. A future common trajectory type needs an explicit observation grid, precision and termination contract. [Native execution](../core/src/simulation.rs) · [C worker audit and test setup](../../legacy-ffi.md)

Run `cargo test -p xpplab-experiment -- --include-ignored` with `XPPLAB_RUST_WORKER` and `XPPLAB_RUST_ENGINE` set to the absolute paths used by the legacy tests. The real-backend regression compares declaration order and defaults, independently calculated vector fields at three points, and numerical-domain failure and recovery.
