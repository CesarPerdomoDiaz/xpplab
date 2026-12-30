# Legacy C engine binding

`xpplab-legacy` gives a Rust program owned values from XPP Lab C engine APIs 30 and 31. Each `LegacyModel` starts one persistent, single-threaded native worker. The worker uses the repository's `xpp_instance_open` and `xppe_load`. Independent models have different address spaces, copies of the shared library and AUTO scratch directories. The Rust-native engine uses a different ownership model and does not pay these process or copy costs.

Process isolation matters beyond the model globals. In `engine/api/xppe_auto.c`, AUTO changes the process environment variable `HOME` while it accesses restart data. Python's existing engine adapter also temporarily changes the current directory. Each Rust worker starts in its model's parent directory so relative model inputs resolve there. It reserves private pipe descriptors for the protocol before running C, redirects ordinary output to stderr and gives interactive C reads EOF.

## Build and verify

Build the C library using the normal XPP Lab instructions. From the repository root, build the additional worker independently.

```sh
cmake -S rust/crates/legacy/worker -B build-rust-worker -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build-rust-worker
export XPPLAB_RUST_ENGINE="$PWD/build/engine/libxppe.so"
export XPPLAB_RUST_WORKER="$PWD/build-rust-worker/xpplab-rust-worker"
cargo test --manifest-path rust/Cargo.toml -p xpplab-legacy -- --include-ignored
```

On macOS use `libxppe.dylib`. On Windows use the UCRT64 C toolchain, `libxppe.dll` and `xpplab-rust-worker.exe`, and set the variables in PowerShell with `$env:XPPLAB_RUST_ENGINE` and `$env:XPPLAB_RUST_WORKER`. A Rust-only build compiles and tests the value decoder. The real-engine test explicitly requires the worker and library.

```rust
use xpplab_legacy::{LegacyModel, NameList, Termination};

fn simulate(worker: &str, engine: &str, ode: &str) -> Result<(), xpplab_legacy::Error> {
    let mut model = LegacyModel::open(worker, engine, ode)?;
    println!("{:?}", model.names(NameList::Variables)?);
    let run = model.run()?;
    match run.termination {
        Termination::Success => println!("{} rows", run.trajectory.rows),
        Termination::Bound(why) | Termination::NumericalFailure(why) => {
            eprintln!("{why}; retained {} rows", run.trajectory.rows);
        }
    }
    Ok(())
}
```

## Boundary audit

| Boundary | Ownership and checks |
| --- | --- |
| Dynamic loading | The worker compiles against the checked-in C headers. The existing loader resolves symbols by ABI version. The worker builds with the API 31 headers and accepts engines 30 and 31. The appended AUTO termination query does not change the process protocol. Its result is available through the C and Python interfaces. The Rust side verifies the handshake. Worker and library paths select trusted native executable code. |
| Calls and callbacks | The C compiler checks the call signatures in `xpp_instance.h`. The client and worker exchange length-delimited values. The native engine never receives a Rust pointer or callback. Rust panics stay within Rust. No structure layout or function-pointer table is mirrored in Rust. |
| Input buffers | The worker checks field counts, byte lengths and textual NULs before C string calls. RHS input and result buffers contain exactly one double per reported variable. A Markov slot without a deterministic derivative is initialized to NaN. Source parsing uses an explicit byte length. |
| Results and errors | Engine names, error messages, diagnostics, trajectory columns, scientific result columns and AUTO point metadata are copied while the image is live. A C negative status retains the engine code. The run result represents a BOUND or numeric stop alongside its retained data. Fatal engine status retires the worker. |
| Limits | Both sides cap wire arguments at 1 MiB each and response payloads at 64 MiB. The worker bounds table dimensions before allocation, verifies copied column lengths, and reports over-limit results. The reader validates available bytes, lengths, UTF-8 fields and full consumption. These are transport limits. C may allocate larger internal workspaces or run for longer than a caller wants. |
| Lifetimes | The Rust handle owns the child and its pipes. AUTO and source handles borrow it exclusively. Source edits retain the C revision check. The worker frees source handles through the originating image. On normal closure it unloads the image and removes its private directory. Rust waits for the child. The parent owns a private temporary root and removes it after reaping a terminated worker. An abrupt host exit can leave files. |
| Thread safety | A private `Rc` marker keeps the model handle thread-affine. All engine calls take an exclusive Rust borrow. Owned numerical snapshots can be passed between threads. The C engine retains its original memory-safety and reentrancy limitations. |
| Portability | The process-local binary protocol uses little-endian 32-bit integers and 64-bit IEEE doubles on supported native targets. Windows uses binary pipes. The Rust side passes UTF-8 paths in the protocol, bypassing narrow Windows argv conversion. The underlying engine's remaining filesystem and platform limits apply. |

The binding has no Cargo dependencies and forbids unsafe Rust. Generated in-process bindings such as bindgen would mirror header layouts, but would still need a separate design for symbol lifetimes, engine globals, process environment, working directory and cleanup. The present adapter reuses the C table and narrows its Rust surface to operations covered by tests. Timing through it measures process messaging, column copying and cold process/image setup as well as numerical work.

## Scientific scope

The real-library regression opens two independent models and checks a parameter override, RHS shape and values, errors, 101 RK4 samples against analytic decay, a bounded stop with retained samples, histogram output, revision conflicts, undo/redo and snapshots after unload. It traverses a steady-state AUTO branch in physical parameter coordinates before resetting the diagram. These cases verify the binding and reuse existing C algorithms.

The initial source interface supports draft parameter edits and undo/redo. The first scientific result producer is an XPPAUT histogram. The AUTO view exposes settings inspection, equilibrium continuation, point metadata and reset. For ordinary runs, `run_controlled` observes an atomic flag and an optional monotonic deadline. It kills and reaps only the affected child when interrupted in flight. Previous snapshots survive and the caller can reopen the model. Startup, editing and AUTO operations still use synchronous requests. Periodic continuation, branch switching, spectral arrays, restart files and broader editor operations require further work. Legacy models retain XPP Lab's native file access and executable-library capabilities. This interface is intended for trusted scientific inputs. Browser-submitted models run through the bounded Rust-native parser and worker.
