# Coupled systems and parameter identification

Two 32-state problems exercise the bounded native interpreter on Windows 11, Ryzen 7 8840HS (eight cores, 16 logical processors). The periodic Gray–Scott system couples two concentrations at each of 16 sites. The second model calls a user function at each site of a forced chain. The generated equations come from XPP Lab's compiled-evaluator benchmark. Each of the three implementations used RK4, DT 0.02 and 300 steps. Every stored cell matched the C interpreter at binary32 precision. The timed integrations used their ordinary storage types. Rust stores binary64, while C stores binary32.

The probe times integration inside each process with the model already loaded. Compilation, process startup, CSV and Python conversion are outside this interval. Each cell below is the median ± median absolute deviation over five observations after a warm-up, in milliseconds. C was built with GCC 16.2.0 UCRT64 in Release mode. The generated kernels use the repository's `-O2 -fno-fast-math -ffp-contract=off -fno-builtin` flags. Rust used the pinned 1.90 GNU toolchain's Cargo release profile.

| Workload | Interpreted C | Compiled C evaluator | Rust |
| --- | ---: | ---: | ---: |
| Reaction–diffusion integration | 2.792 ± 0.041 | 0.482 ± 0.023 | 1.875 ± 0.099 |
| User-function chain integration | 5.126 ± 0.603 | 1.399 ± 0.176 | 3.880 ± 0.186 |
| Reaction–diffusion identification, ten trials | 27.699 ± 1.026 | 6.310 ± 0.109 | 20.754 ± 0.920 |
| User-function identification, ten trials | 49.432 ± 2.157 | 9.941 ± 0.117 | 46.368 ± 7.531 |

The identification experiment generated observations at gain 3.75, evaluated two five-point search windows and recovered 3.75 in all three engines. All ten mean squared errors agreed, with observations compared at C storage precision. The compiled evaluator was the fastest on these eligible models. Its compilation and loading costs appear separately in the raw samples. The reported identification exercises a controlled inverse problem with known observations. [Measurements, binary fingerprints and dispersion](windows-cycle-ii.json) · [Experiment](scientific.py)

## Parallel scaling

Each sweep evaluated 16 reaction–diffusion parameter values with 4,096 steps at DT 1/4096. Preflight compared all 4,097 rows, all 32 states and time for each case. The timing starts after the workers have opened their models and ends when the ordered summaries reach the controller. C uses independent processes, Rust uses scoped threads. Column extraction, scheduling, IPC and the two storage layouts all contribute to wall time.

| Workers | Interpreted C, ms | Rust, ms |
| ---: | ---: | ---: |
| 1 | 502.10 | 380.05 |
| 2 | 269.65 | 214.77 |
| 4 | 205.77 | 154.83 |
| 8 | 112.21 | 95.47 |

At eight workers the sum of private resident bytes, sampled **after** the timed work, was 22.26 MiB for C and 0.57 MiB for Rust. These are post-run observations of still-live workers. The raw report also records total RSS, nonprivate resident bytes and individual process peak estimates. Shared pages may appear in multiple C processes' RSS. No simultaneous private peak was measured. Thread creation is included in the Rust sweep timing. The production-style CLI assigns the next available case to an idle worker and returns results in input order. The scaling harness uses equal-size chunks on a uniform grid. Forty repeated submissions of four small experiments each took 10.18 ms median with freshly created threads and 0.91 ms with threads kept alive. With 2,048 integration steps per experiment the medians were 38.02 and 27.80 ms. Both paths used identical work queues and returned identical ordered digests. These observations justify evaluating a persistent client for interactive studies. The measured CLI currently uses scoped workers per submission. [Seven-run worker-pool observations](windows-pool.json) · [Benchmark](../crates/core/examples/study_pool.rs) [Raw scaling series](windows-cycle-ii.json)

## Repeat with an archived revision

The second series rebuilt the Rust CLI and both benchmark programs from a Git archive of `29a336f48430e81380dfdc721246eea5b18aee74`. The C binaries were the same as in the first series. The 301-row controls and all 16 full sweep digests reproduced. Each reported value below is a median ± median absolute deviation across five new timings. [Raw repeat with source revisions and executable hashes](windows-cycle-ii-repeat.json)

| 32-state integration, ms | Interpreted C | Compiled C evaluator | Rust |
| --- | ---: | ---: | ---: |
| Reaction–diffusion | 2.432 ± 0.172 | 0.361 ± 0.012 | 1.264 ± 0.039 |
| Forced user-function chain | 4.065 ± 0.247 | 0.659 ± 0.063 | 2.683 ± 0.019 |

| Sweep workers | Interpreted C, ms | Rust, ms |
| ---: | ---: | ---: |
| 1 | 421.00 ± 5.43 | 383.76 ± 10.58 |
| 2 | 218.65 ± 4.17 | 204.65 ± 1.13 |
| 4 | 124.67 ± 1.88 | 137.21 ± 5.85 |
| 8 | 88.69 ± 2.92 | 88.60 ± 5.03 |

Both series placed compiled C first on each standalone integration. The parallel comparison varied between series. In the repeat C finished sooner at four workers, and at eight workers the difference between medians was smaller than either sample's dispersion.

## Reproduction

From the repository root, build the existing C reference, the compiled-evaluator probe and the Rust examples. On Windows, use UCRT64 GCC, add the executable suffix and select the DLL. Python needs NumPy and psutil. Use Rust 1.90.0.

```sh
cmake -S . -B build/c -DCMAKE_BUILD_TYPE=Release -DXPPS_BUILD_APP=OFF
cmake --build build/c --target xppe --parallel
cmake -S tools/compiled_rhs -B build/probe -DCMAKE_BUILD_TYPE=Release
cmake --build build/probe --target rhs_probe --parallel
cc -std=gnu11 -O3 -Iengine/api rust/bench/reference.c engine/api/xpp_instance.c -ldl -o build/c-bench
(cd rust && cargo build --release --examples --locked --offline && cargo build --release -p xpplab-cli --locked --offline)
python rust/bench/scientific.py --probe build/probe/rhs_probe --cli rust/target/release/xpplab-rs --scientific rust/target/release/examples/scientific-bench --native rust/target/release/examples/native-bench --reference build/c-bench --engine build/c/engine/libxppe.so --output build/cycle-ii-bench.json
```

The measured development binaries are identified in the JSON receipt. The first integrated source increment for these drivers and equations is [8719523](https://github.com/CesarPerdomoDiaz/xpplab/commit/871952388c09168fc5a7dfb6281abc0ae9f6a4e2). The [Cycle I report](README.md) retains the separate small-model results.
