# XPPAUT interpreter benchmarks

The benchmark generates a diffusion chain with fixed zero endpoints and
a ring of phase oscillators with nearest-neighbor sine coupling. Each
model has 2, 100 or 1,000 states and integrates for six time units.
The chain runs with RK4, dense CVODE and tridiagonal banded CVODE.
The ring runs with RK4.

Build the existing engine in release mode, install NumPy and use
the Python package from the same checkout. For example, on Linux:

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DXPPS_BUILD_APP=OFF
cmake --build build --target xppe
PYTHONPATH=python/src python tools/benchmark_engine.py \
    --engine build/engine/libxppe.so --cmake-cache build/CMakeCache.txt \
    --source "$(git rev-parse HEAD)" --output build/benchmark-baseline
```

Use `libxppe.dylib` on macOS or `libxppe.dll` on Windows. For a second
build, supply its library, CMake cache and revision, choose a new
output directory, and add `--reference build/benchmark-baseline`.
The command compares the generated model bytes and every stored value,
including time, and exits with an error for a differing numerical
result. The output includes the `.ode` files, raw arrays in NumPy
`.npy` format and a JSON report with each timing sample, shape, dtype,
SHA-256 and maximum absolute differences. Trajectories use
little-endian single precision, the format of XPPAUT's stored values.
RHS outputs use little-endian double precision.

The two measurements are an isolated `xppe_rhs` call and the time
inside `xppe_run`, including integrator work and XPPAUT storage. Model
load, Python trajectory collection and numerical verification take
place outside the timers. The RHS loop includes a Python-to-C call.
Use `--case chain-cvode --size 1000 --component run --repeat 40` to
focus a native sampling profiler on one workload. For a scoped timing
breakdown with a GNU-compatible linker, build the standalone profiling
program and use one of the generated models:

```sh
cmake -S tools/engine_profile -B build/engine-profile -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/engine-profile --target profile_run
build/engine-profile/profile_run build/benchmark-baseline/chain-cvode-1000.ode 20
```

The executable times `my_rhs` and the CVODE dense and banded
factorization and backsolve calls where they cross C translation units.
The rest includes Jacobian bookkeeping, integrator work, storage and
timer overhead. The two measured regions are disjoint for these
fixtures. The timers are linked only into the profiling executable.

The diffusion trajectory is checked against exponentiation in the
discrete sine basis. A separate check uses the exact mean phase of
the oscillator ring, since the two coupling terms for each edge sum
to zero. Each timed run must reproduce its warm-up trajectory bit
for bit.

## First measurements

Windows 11 build 26200, Ryzen 7 8840HS, 8 cores, MSYS2 UCRT64 GCC 16.2,
Ninja Release with the engine's `-O2 -DNDEBUG -ffp-contract=off`, CPython 3.12.10
and NumPy 2.5.4. Engine source was
`a5385f726a943696996078d694c0a968f787289f` and the engine DLL SHA-256 was
`5f367017ab3daeb545f27ef612ecc1c6d24ade0226a45e777094718b9963b271`.
The table shows the range of medians from two runs of five samples.

| Workload | 2 states, ms | 100 states, ms | 1,000 states, ms |
| --- | ---: | ---: | ---: |
| Diffusion, RK4 | 0.80–0.85 | 6.6–7.9 | 68–80 |
| Diffusion, dense CVODE | 0.59–0.67 | 7.1–7.4 | 570–611 |
| Diffusion, banded CVODE | 0.57–0.62 | 3.8–4.1 | 28–29 |
| Phase ring, RK4 | 0.71–0.74 | 6.9–9.5 | 76–92 |

All 24 numerical arrays agreed bit for bit between the independent
runs. Dense and banded CVODE also stored identical trajectories for
these three chains. In the 1,000-state chain, both CVODE variants
stayed within `9.2e-8` of the analytic solution. Banding yielded
roughly a 20-fold speedup there and little improvement for two states.
It reduces both the work of constructing a numerical Jacobian and the
size of the linear algebra problem. It requires the actual dependency
pattern to fit the specified bandwidth. The periodic ring has corner
entries in its Jacobian and is outside this tridiagonal comparison.

On the same machine, direct timers on the native integration recorded
these shares in 20 runs of each 1,000-state fixture:

| Workload | RHS | CVODE factorization and backsolve | Other |
| --- | ---: | ---: | ---: |
| Diffusion, RK4 | 92.5% | | 7.5% |
| Diffusion, dense CVODE | 49.7% | 41.5% | 8.8% |
| Diffusion, banded CVODE | 51.5% | 17.8% | 30.6% |
| Phase ring, RK4 | 93.6% | | 6.4% |

Dense CVODE called the RHS 84,860 times across these runs. Banded CVODE
called it 5,100 times. With a perfect accelerator that eliminated all
RHS time, the upper bound for both CVODE workloads would be roughly
2×. The explicit runs spent much more time in the RHS, which makes
them the first candidates for an expression-evaluation experiment.
Actual speedups will be smaller because compiling expressions would
only accelerate part of the RHS. A compiled evaluator has yet to
be measured with these fixtures. Use the interpreted engine as the
reference and check every stored value before comparing time.
A MinGW `gprof` build produced no function samples on this host,
so the reported profiling shares use direct timers.
