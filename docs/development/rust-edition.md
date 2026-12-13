# Experimental Rust Edition

XPP Lab offers an experimental Rust backend for selected XPPAUT models. Run it in the browser, select it in Python or the SDL desktop, or open a model in the standalone Rust application. C remains the production default. [Open the Rust laboratory](https://cesarperdomodiaz.github.io/xpplab/dev/rust-lab/) · [Scientific coverage and handover](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/cycle-v.md)

Cycle V adds multiple shooting, bounded periodic collocation, localized bifurcations and first-order phase-amplitude reduction. Python, MCP, the desktop and the browser can run scientific reports using the same Rust routines. [Scientific results and parity matrix](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/cycle-v.md)

## Why model ownership matters

In the C engine, the symbol table, solver workspace and active model belong to a loaded library image. Opening eight independent models means making eight private copies. In Rust, a compiled model is immutable. Experiments can share that definition while owning their parameters, initial conditions, numerical workspace and output. A failed or cancelled run releases its workspace. The core forbids unsafe Rust. Independent native experiments can run on separate CPU threads. [C engine architecture](architecture.md) · [Rust architecture and parity matrix](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/architecture.md)

Rust programs can also use a subset of engine APIs 30 and 31 through a persistent C worker. Each legacy model has its own process. This contains the engine's globals, AUTO's changes to the process environment and foreign failures. The worker copies results before releasing the native storage. The C engine retains its original memory-safety properties. [Binding contract and boundary audit](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/legacy-ffi.md)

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

### Python, MCP and desktop

Download the experimental wheel for your platform from the **Experimental Rust Python wheels** workflow. Install it in a separate Python environment with `python -m pip install path/to/wheel.whl`. A source checkout can select its compiled shared library via `rust_library=...` or `XPPLAB_RUST_LIBRARY`. Select `transport="cli"` for the process-isolated reference route. [Experimental builds and test results](https://github.com/CesarPerdomoDiaz/xpplab/pull/346/checks)

```python
import xpplab as xs

with xs.load(xs.example("classics/kepler.ode"), backend="rust") as model:
    result = model.run(dt=0.005, total=2)
    print(result["energy"][-1], result.diagnostics["status"])
    result.to_csv("kepler.csv")
```

Select `backend="rust"` to run a native experiment with its own parameters, initial conditions, counters and results. Available structured analyses include local equilibria, periodic branches, Hopf criticality, Floquet multipliers, Lyapunov spectra, phase response, sections, MIMO frequency response and trajectory statistics. MCP tools return Python reproductions of the selected operations. [Python examples and scope](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/python/README.md)

The experimental workflows build platform-specific hybrid Python wheels, SDL desktop bundles and standalone Rust executables for Windows, Linux and macOS. In SDL, **Run → Scientific analysis with Rust** uses the active workspace's parameters and initial state. The analysis window plots the primary table and saves the full report or a Python replay. Open the standalone archive's bundled oscillator to run a scientific study offline. [Desktop commands](../reference/rust.md) · [Experimental packages and replay](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/rust/python)

A matched Windows test exercised the production SDL renderer with each Rust transport and the experimental egui model application. All nine recorded sessions produced identical 65-row CSV exports and replayed independently in Python. [Matched workload, timing and limitations](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/qualification/gui/README.md#cycle-iii-native-model-application)

## Scientific coverage

Of the 206 original files, 135 match C on the short numerical grid. At their specified horizon 114 complete at source defaults, ten further cases complete with growing storage, six with historical event handling and two with an explicit native research budget. Three reproduce the C bound-terminated prefix. Goodwin is a separate contributed model and matches all 10,001 C observations. [Per-source scientific receipt](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/qualification/cycle-v-source-corpus.json)

The earlier Cycle II comparison covered 65 short runs. Eleven fixtures produced 9,291 rows against Rust, the API 30 C engine and stock XPPAUT 8.0 and 8.4.2, including 8,001 map observations. Rust matched C at its binary32 storage precision. The stock output was checked at its printed precision. Euler, modified Euler, RK4 and discrete maps have reference and analytic controls. The adaptive BS3(2) solver was checked against SciPy DOP853. [Numerical methods](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/integrators.md) · [Four-engine receipt](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/qualification/cycle-ii-windows.json)

Periodic families can be followed with single shooting, multiple shooting or uniform Hermite–Simpson collocation. On the square prism, the multiple-shooting and collocation methods each followed 114 points across both turns. A refined native localization agreed with the two C AUTO fold parameters to within 0.000024. General AUTO restart data, adaptive collocation, homoclinic and codimension-two continuation still use C. [Mesh methods and scope](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/qualification/periodic-mesh.md)

For stiff source models, extract the optional `xpplab-bdf` package for your platform and set `XPPLAB_BDF` to the executable’s absolute path. Call `model.bdf_report([0., .1, 1.], linear_solver="sparse", rtol=1e-7, atol=1e-12)` on a Rust model or use the program directly. The report records the current model parameters, initial values, work counts and observations up to termination. [Python example](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/python/README.md#optional-diffsol-bdf-reports) · [Packages and numerical comparisons](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/qualification/stiff/source-bdf.md)

Cycle III corrected the shared C CVODE tolerance routing. The default now passes public TOL as relative tolerance and ATOL as absolute tolerance. The original routing remains available for historical reproduction through `CVODEOLD=1`. Two stock XPPAUT builds and the frozen candidate reproduced the defect. [Numerical changes, compatibility mode and upstream patch](cvode-tolerances.md)

In the browser, select **Hopf normal form** to run periodic shooting and continue its branch. **Reset clock** exercises event location and restart. The laboratory also supports parameter overrides, time-series and phase-plane plots, scalar-map cobwebs, local equilibria and a fixed-step refinement check. **Compare with C** runs a shared source through both workers and reports the measured discrepancy and timings. For direct comparison, supply parameter values in the source and use the shared RK4 or discrete-map subset. The experiment JSON downloads the source, inputs and observations.

## Coupled-system benchmarks

Median time per 32-state simulation on the same eight-core Ryzen 7 8840HS was measured after model loading. Five timed samples followed a warm-up. All compared output cells were qualified first.

| Workload | C interpreter | Compiled C evaluator | Rust |
| --- | ---: | ---: | ---: |
| Reaction–diffusion, 300 RK4 steps | 2.79 ms | 0.48 ms | 1.88 ms |
| Forced chain with a user function, 300 RK4 steps | 5.13 ms | 1.40 ms | 3.88 ms |

The compiled evaluator was fastest on both eligible models in two separately built series. On a 16-case reaction–diffusion sweep with 4,097 observations per trajectory, the first series took 112 ms for eight prepared C processes and 95 ms for eight Rust threads. A repeat from an archived Git revision took 88.7 ms and 88.6 ms respectively. The repeat's four-worker medians favored C. The serial medians favored Rust in both series. These timings include the particular solver, evaluator and data representations. [Hardware, dispersion, private memory and raw measurements](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/bench/cycle-ii.md)

## What the first benchmarks measured

On a Windows Ryzen 7 8840HS with eight physical cores, each Lorenz sweep ran 64 independent integrations of 4,096 RK4 steps. The table gives seven-run medians and median absolute deviations. The C reference used one resident process per worker. Rust used native threads. All 128 decay and Lorenz qualification runs matched at C storage precision before timing.

| Workload | C | Rust |
| --- | ---: | ---: |
| 64 Lorenz runs, one worker | 111.1 ± 1.8 ms | 55.7 ± 0.7 ms |
| 64 Lorenz runs, four workers | 45.5 ± 2.4 ms | 32.0 ± 1.2 ms |
| Eight live instances of one decay model | 13.66 MiB | 5.18 MiB |
| Empty harness process startup, median | 10.83 ms | 12.35 ms |

The eight-instance figures are peak working sets. Rust shares the compiled model and C loads eight independent libraries. The sweep measurements include the interpreter, integrator and trajectory storage. Across the two programs these differ in representation and entry costs. Compiler choice, storage precision and the breadth of the engines also differ. These results support shared immutable models for repeated small simulations. They give no speed estimate for stiff solvers or AUTO. [Full methodology and raw samples](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/rust/bench)

The Cycle V matrix lists qualified operations, experiments, retained C dependencies and seven reproducible research workflows. The register benchmark includes compilation cost, process memory, complete trajectory equality and first and repeated execution timings. [Parity matrix](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/cycle-v.md) · [Evaluator measurements](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/rust/bench/cycle-v.md)
