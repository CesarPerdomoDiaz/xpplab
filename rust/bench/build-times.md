# CLI build time and allocation profiling

## Linux heap profile

The Linux CI comparison on revision `ddd8c90704555b197aee1fb0a3b9b38767337373` used Valgrind 3.26.0. Both complete CLI processes loaded the decay model and exported 129 samples. Rust made **more allocations** and requested fewer total bytes. These counts include parsing, startup and output.

| Linux heap observation | C headless | Rust CLI |
| --- | ---: | ---: |
| Allocation calls / frees | 51 / 14 | 57 / 56 |
| Cumulative allocated bytes | 110,807 | 16,460 |
| Peak useful live heap, bytes | 99,981 | 12,451 |
| Peak including allocator overhead, bytes | 100,512 | 12,808 |
| Definitely lost at exit, bytes | 2,609 | 0 |
| Still reachable at exit, bytes | 88,708 | 456 |

Memcheck placed the C definitely-lost bytes in nine blocks. This report does not localize those allocations to a numerical routine. Peak heap excludes stacks and executable mappings. [Original allocation logs and Massif snapshots](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47890055975/artifacts/16092127045)

## Release builds on Windows

Each trial started with empty build directories and used the same committed source snapshot, `ee8afde73aa0cbb52a0fa05ee4e1882c3f477d6d`. The mini-benchmark uses four compile jobs and alternates the order of the two targets between trials. The host was an AMD Ryzen 7 8840HS with 16 logical processors and 15.3 GiB usable RAM on Windows build 26300. Rust used rustc and Cargo 1.90.0, GNU x86-64 target, LLVM 20.1.8. The C executable used MSYS2 UCRT64 GCC 16.2.0, CMake 4.4.4 and Ninja 1.13.2.

The clean measurement includes the Cargo release command, or CMake configure and the Ninja release build of `xppaut-headless`. A second command rebuilds with unchanged inputs. A third rebuilds after adding a comment to the private snapshot's CLI entry point. This reuses the C engine objects or Rust core crate. Cargo uses its standard release profile. Source snapshot creation, toolchain installation, file verification and package generation are outside the timed interval. OS file caches remained warm across runs.

Both programs ran the same 128-step, fixed-step RK4 decay model after each edited build. The driver checks all 129 reported time/state pairs against the analytic solution. C prints decimal values from binary32 trajectory storage. Rust exports binary64 values. The limits are 1e-8 for absolute time error and 2e-7 for absolute state error.

| Target and operation | Trial 1 (s) | Trial 2 (s) | Trial 3 (s) | Median (s) | Range (s) |
|---|---:|---:|---:|---:|---:|
| Rust clean | 1.972 | 2.913 | 2.866 | 2.866 | 1.972–2.913 |
| C clean, including configure | 15.843 | 18.217 | 18.378 | 18.217 | 15.843–18.378 |
| Rust unchanged | 0.0385 | 0.0502 | 0.0409 | 0.0409 | 0.0385–0.0502 |
| C unchanged | 0.0610 | 0.0723 | 0.0771 | 0.0723 | 0.0610–0.0771 |
| Rust edited entry point | 1.126 | 1.599 | 1.354 | 1.354 | 1.126–1.599 |
| C edited entry point | 0.283 | 0.346 | 0.351 | 0.346 | 0.283–0.351 |

C configuration alone took a median 3.331 s (3.250–3.925). The clean executables measured 1,457,269 bytes for Rust and 1,707,283 bytes for C in every trial. The Rust executable implements a deterministic model subset. The C executable links the established XPPAUT numerical engine and supports a much wider model and solver repertoire. The shorter Rust clean build reflects that difference in scope as well as the toolchains. After the entry-point edit, GCC and Ninja rebuilt a single C translation unit and relinked in less time than Cargo took to rebuild the Rust CLI crate and relink.

Run the driver from the repository root with Python 3, Git, CMake, Ninja, a C compiler and the pinned Rust toolchain on PATH.

```sh
python rust/bench/build_times.py --out build/compile-bench --jobs 4 --trials 3
```

Use `--revision COMMIT` to reproduce a particular source revision and `--cc COMPILER` to select the C toolchain. Each invocation writes a fresh directory with build logs, raw timings, tool versions, SHA and summary in `results.json`. On Windows use the UCRT64 toolchain first on PATH, followed by the pinned Rust toolchain.

## Linux allocation profiling procedure

Run from the repository root in an environment with Valgrind, CMake, Ninja, a C compiler and Rust 1.90. The procedure profiles a complete process that loads the model, integrates it and exports the trajectory. The two output formats and model loaders contribute to its allocation counts.

```sh
repo="$(pwd -P)"
profile="$(mktemp -d)"
export CARGO_TARGET_DIR="$profile/rust"
cmake -S . -B "$profile/c" -G Ninja -DCMAKE_BUILD_TYPE=Release -DXPPS_BUILD_APP=OFF -DXPPS_BUILD_TESTS=OFF
cmake --build "$profile/c" --target xppaut-headless xppe --parallel 4
(cd rust && cargo build --locked --offline --release -j 4 -p xpplab-cli --bin xpplab-rs)
model="$repo/rust/fixtures/decay.ode"
rust="$profile/rust/release/xpplab-rs"
legacy="$profile/c/cli/xppaut-headless"
# With NumPy available, verify the release binaries' numerical settings and trajectories.
python rust/qualification/compare.py --rust "$rust" --engine "$profile/c/engine/libxppe.so" > "$profile/numerics.json"
cd "$profile"
mkdir home
export HOME="$profile/home" LC_ALL=C
valgrind --tool=memcheck --leak-check=summary --log-file=rust.alloc "$rust" run "$model" --dt .0078125 --steps 128 > rust.csv
valgrind --tool=memcheck --leak-check=summary --log-file=c.alloc "$legacy" "$model" -silent -outfile c.dat > c.stdout
valgrind --tool=massif --time-unit=B --massif-out-file=rust.massif "$rust" run "$model" --dt .0078125 --steps 128 > rust.csv
valgrind --tool=massif --time-unit=B --massif-out-file=c.massif "$legacy" "$model" -silent -outfile c.dat > c.stdout
ms_print rust.massif > rust.heap.txt
ms_print c.massif > c.heap.txt
```

For each executable, record Memcheck's total allocation calls, frees, cumulative allocated bytes and remaining bytes at exit. Keep the error summary with the results. Massif provides sampled live-heap bytes and an allocation-site tree. Its heap figure excludes executable mappings, static state and stack storage under these settings. Process RSS and uninstrumented wall time are separate measurements. The Windows benchmark host had no Valgrind installation or Linux subsystem, so the allocation commands are supplied for reproduction on Linux.
