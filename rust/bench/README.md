# Native C and Rust measurements

The [checked register study](checked.md) measures instruction storage, preparation, derivative calls, parameter fitting and full trajectories. It includes a comparison against the same executable to estimate timing noise and a separate test of models kept open through Python.

The [periodic workflow benchmark](periodic.md) compares full fixed-step trajectories across C and both Rust evaluators. It also checks the effect of reusing derivative workspaces on the cost and numerical results of a complete Rust continuation and turn search.

The [Cycle II benchmark](cycle-ii.md) adds two 32-state problems, comparison with the compiled C evaluator, parameter identification, memory sampling and parallel scaling. The original small-model measurements follow below.

The Windows experiment on 7 December 2026 measures the same decay and Lorenz equations through the API 30 C engine and the experimental Rust core. Both integrate with classical RK4 in binary64, step size 1/4096, duration 1, and retain every step. Before timing, the driver compared a digest of every timestamp and state after rounding the Rust output to the C engine's binary32 storage precision. All 128 runs agreed, each with 4,097 rows. The preflight covers rate = (i+1)/128 for decay and r = 20+(i+1)/8 for Lorenz, for i from 0 to 63. The timed sequential and parallel jobs also check result order and the binary32 endpoint of every run. Direct RHS checks compare the binary64 checksum.

## Windows results

AMD Ryzen 7 8840HS, 8 physical cores, 16 logical CPUs, 15.28 GiB RAM, Windows build 26300. The C engine was built from the C scientific baseline at integrated revision `52aa9d8e908959a2322ba4bd59a903ab9787facb`, with GCC 16.2.0 UCRT64, CMake Release (`-O3 -DNDEBUG`). The C timing driver used `-O3`. Rust used rustc 1.90.0, x86_64-pc-windows-gnu, the standard Cargo release profile. Native CPU-specific tuning, affinity pinning, disk-cache flushing and allocator instrumentation were disabled or unused. Timings are from one workstation under ordinary OS scheduling.

Times are median milliseconds, with median absolute deviation in parentheses. Each cell has seven observations following an unreported warm-up. The driver alternates which implementation runs first. Individual operations use the worker's monotonic clock. For the 64-case sweeps the controller times from signaling the prepared workers to receiving their results. Startup uses parent wall time for launch and exit of a fresh harness process with no model.

| Workload | C | Rust |
|---|---:|---:|
| Load one decay model | 7.950 (0.265) | 0.185 (0.007) |
| Load eight live instances of the same model | 113.937 (15.694) | 0.176 (0.012) |
| Load and destroy a fresh model 16 times | 146.018 (15.701) | 0.757 (0.080) |
| Decay RHS, 200,000 calls | 14.196 (0.764) | 7.136 (0.094) |
| Lorenz RHS, 200,000 calls | 21.562 (0.349) | 13.218 (0.776) |
| Integrate decay once | 1.460 (0.051) | 0.366 (0.016) |
| Integrate Lorenz once | 2.151 (0.069) | 1.140 (0.110) |
| 64 decay runs, one worker | 76.359 (3.442) | 22.587 (0.809) |
| 64 decay runs, four workers | 32.742 (0.974) | 17.072 (0.969) |
| 64 Lorenz runs, one worker | 111.145 (1.845) | 55.720 (0.690) |
| 64 Lorenz runs, four workers | 45.506 (2.448) | 32.011 (1.229) |

| Workload | C peak working set (MiB) | Rust peak working set (MiB) |
|---|---:|---:|
| One live decay instance | 6.40 | 5.18 |
| Eight live decay instances | 13.66 | 5.18 |
| 64 Lorenz runs, one worker | 6.62 | 5.32 |
| 64 Lorenz runs, four workers | 26.49 | 5.75 |

The C loader copies and opens one library per independently owned instance and parses the model file for each. Rust parses once and shares the immutable definition behind eight experiments with independent parameters and initial values. The one-instance and eight-instance Rust times overlap at this resolution. The churn case in both implementations reads the model anew and includes destruction. The resident-memory numbers include code, runtime, libraries and touched data. For parallel C, the sum of four individual peaks is an upper bound on the simultaneous working set and can double-count shared pages. Virtual reservations and per-allocation counts need separate instrumentation.

For four workers the C driver uses four prepared processes, each holding one model, and the Rust driver creates four threads in one process. Both partition the same ordered grid into contiguous chunks of 16. C parallelism reduced Lorenz wall time by 2.44× and Rust parallelism by 1.74×. The smaller Rust sequential time and the fixed costs of a short threaded job affect the observed scaling. The C public API returns the final stored state through a column copy. The Rust API exposes the final row in its owned vector, and allocates new binary64 output for each run. Each RHS timing calls the backend's public checked evaluation entry point from native code with caller-owned buffers. These timings include the specified APIs, evaluator design, storage and compiler choices. They do not isolate language-level costs.

Launching and exiting an empty harness took 10.826 ms median for C and 12.346 ms for Rust. The Rust executable occupied 1,367,784 bytes. The C driver occupied 71,938 bytes and loaded a separate 1,951,885-byte engine DLL for numerical work. Each executable depends on its platform runtime. These are development harnesses with different scientific coverage. Cold disk startup, application GUI startup, exact allocation counts, browser timings, long-duration chaotic observables and release packaging size remain unmeasured by this suite. [Raw observations, model and binary hashes, and host details](windows-samples.json)

## Reproduce

From the repository root, build the existing C reference in Release mode and the Rust example with the pinned toolchain. The runner needs Python and psutil (measured with 7.2.2). The following commands build and run the suite on Linux with GCC.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DXPPS_BUILD_APP=OFF
cmake --build build --config Release --target xppe
cargo build --locked --release --manifest-path rust/Cargo.toml --example native-bench
cc -std=gnu11 -O3 -Iengine/api rust/bench/reference.c engine/api/xpp_instance.c -ldl -o rust/target/release/examples/c-bench
python rust/bench/run.py --native rust/target/release/examples/native-bench --reference rust/target/release/examples/c-bench --engine build/engine/libxppe.so --lorenz examples/classics/lorenz.ode --output rust/target/native-benchmark.json
```

On Windows, put the MSYS2 UCRT64 compiler on PATH, omit `-ldl`, use `.exe` driver paths and pass `build/engine/libxppe.dll`. On macOS use the native `.dylib` path and omit `-ldl`. Windows supplies a process peak working set. On platforms without that counter the runner records RSS while each worker is still alive. The runner exits on numerical disagreement before emitting a report. It writes observations to the requested output file so earlier results can be retained.
