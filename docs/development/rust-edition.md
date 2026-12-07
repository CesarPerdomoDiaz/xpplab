# Experimental Rust Edition

XPP Lab Rust Edition can load a deterministic XPPAUT model, evaluate its equations, integrate it with fixed-step RK4 and export a trajectory. It runs from the command line or in a browser worker. The existing native application, Python package and MCP server use the qualified C engine. [Open the experimental browser](https://cesarperdomodiaz.github.io/xpplab/dev/rust-lab/) · [Rust source and development handover](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/rust)

## Why model ownership matters

In the C engine, the symbol table, solver workspace and active model belong to a loaded library image. Opening eight independent models means making eight private copies. In Rust, a compiled model is immutable. Experiments can share that definition while owning their parameters, initial conditions, numerical workspace and output. A failed or cancelled run releases its workspace. The core forbids unsafe Rust. Independent native experiments can run on separate CPU threads. [C engine architecture](architecture.md) · [Rust architecture and parity matrix](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/architecture.md)

Rust programs can also use a subset of API 30 through a persistent C worker. Each legacy model has its own process. This contains the engine's globals, AUTO's changes to the process environment and foreign failures. The worker copies results before releasing the native storage. The C engine retains its original memory-safety properties. [Binding contract and boundary audit](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/legacy-ffi.md)

## Try a model

From the repository root, enter the Cargo workspace. Rustup selects the pinned 1.90.0 toolchain. The CLI runs on a local file and writes CSV to standard output and diagnostics to standard error.

```sh
cd rust
cargo build --release --locked --offline
cargo run --quiet --release -p xpplab-cli -- inspect fixtures/decay.ode
cargo run --quiet --release -p xpplab-cli -- rhs fixtures/decay.ode --initial x=3
cargo run --quiet --release -p xpplab-cli -- run fixtures/decay.ode --dt 0.0078125 --steps 128 > decay.csv
cargo run --quiet --release -p xpplab-cli -- sweep fixtures/decay.ode --dt 0.0078125 --steps 128 --vary rate --values 0.25,0.5,1,2 --jobs 4
```

The example starts at `x=2` and obeys `x'=-rate*x`. At the default rate of 0.5 it reaches approximately 1.21306132 at time 1. The sweep writes results in the order of the four supplied rates. The CLI accepts `--cancel-file PATH` for interruptible runs. The browser has a Cancel button, an execution deadline and a 32 MiB WebAssembly memory ceiling. [Browser build, limits and tests](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/rust/browser)

Rust callers can also select the native or C backend on a single model snapshot and inspect its declarations or evaluate its vector field. The cross-backend test checks independently calculated derivatives and recovery after a domain error. [Programmatic interface](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/rust/crates/experiment)

## Scientific coverage

The parser accepts a bounded subset of differential equations, literal parameters and initial conditions, time, arithmetic, selected built-in functions and fixed-step settings. Unsupported syntax produces a diagnostic. Discrete maps, auxiliary and fixed expressions, events, noise, delays, adaptive and stiff solvers, AUTO and the full desktop workflows still use C. The legacy worker exposes a subset of those C operations to Rust, including steady-state AUTO continuation. [Supported operations and migration gates](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/architecture.md)

Seven cases exercised the native slice on Windows against the development C engine and stock XPPAUT 8.0 and 8.4.2. They included exponential decay, logistic growth, a driven polynomial, both harmonic and damped oscillators, Lorenz and 16 coupled diffusion sites. At step 1/128 over one time unit, all 903 Rust rows reproduced the C trajectory bytes after rounding to the binary32 precision used for C storage. Both stock programs matched within the precision of their text exports. Six closed-form solutions gave a largest absolute Rust error of 6.0 × 10⁻¹¹. The Lorenz comparison covers the stated time interval. [Differential test](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/qualification/compare.py)

The CLI also inspected 206 original files across the classics gallery and the two top-level XPPAUT model collections. It accepted 14 of 25 classics, eight of 153 files under `ode/`, and five of 28 under `tstauto/`. All 27 accepted files matched the development C engine in declaration order, defaults, sampled derivatives and 33-row short trajectories at step 1/256. These runs exercise the differential equations in the AUTO examples. Continuation requires its own scientific tests. [Shipped-file results](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/qualification/windows-four-engines.json)

## What the first benchmarks measured

On a Windows Ryzen 7 8840HS with eight physical cores, each Lorenz sweep ran 64 independent integrations of 4,096 RK4 steps. The table gives seven-run medians and median absolute deviations. The C reference used one resident process per worker. Rust used native threads. All 128 decay and Lorenz qualification runs matched at C storage precision before timing.

| Workload | C | Rust |
| --- | ---: | ---: |
| 64 Lorenz runs, one worker | 111.1 ± 1.8 ms | 55.7 ± 0.7 ms |
| 64 Lorenz runs, four workers | 45.5 ± 2.4 ms | 32.0 ± 1.2 ms |
| Eight live instances of one decay model | 13.66 MiB | 5.18 MiB |
| Empty harness process startup, median | 10.83 ms | 12.35 ms |

The eight-instance figures are peak working sets. Rust shares the compiled model and C loads eight independent libraries. The sweep measurements include the interpreter, integrator and trajectory storage. Across the two programs these differ in representation and entry costs. Compiler choice, storage precision and the breadth of the engines also differ. These results support shared immutable models for repeated small simulations. They give no speed estimate for stiff solvers or AUTO. [Full methodology and raw samples](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/rust/bench)

The next scientific steps are fixed expressions and user functions, then maps and event timing. Each extension needs an independently checkable oracle. AUTO stays on the qualified C path while restart behavior, branch geometry and stability are compared in physical coordinates. Desktop migration starts with replayable engine operations and scientific plotting acceptance. [Development roadmap](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/architecture.md)
