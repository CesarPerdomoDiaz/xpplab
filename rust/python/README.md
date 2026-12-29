# Rust through Python, MCP and the desktop

The experimental wheel contains the existing C reference engine, the Rust shared library and the reference Rust CLI. C remains the default. Python, MCP and the SDL desktop can run independent experiments on a compiled Rust model through native ABI 1.

## Scientific analyses in the installed application

The development build exposes [equilibrium switching and verified replay](../qualification/equilibrium-switch.md)
through `switch_equilibrium` and `extend_equilibrium_switch` on native and CLI
transports and the MCP `scientific_report` tool. Supply an affine parent
equilibrium, then inspect each signed arm, its initial parameter direction
and its termination. Extending a completed report reruns the original solve
with a longer trace and checks its entire saved prefix.

Use `switch_period_doubling` with a positive `verify_radius` to
[check a localized flip](../qualification/verify-doubling.md). Both
transports and `scientific_report` return the trial orbits and the
stopping reason. Only use the doubled orbit when `termination` is
`completed`. The `family` field describes the local flip mode, and
`stability` describes the full orbit.

The development branch also supports [full-state periodic mesh checkpoints](../qualification/mesh-restart.md)
through `periodic_mesh_branch` on both transports and the MCP `scientific_report`
tool. Keep the original inputs and the hexadecimal checkpoint with your report.
For a fresh solve with distributed guesses, see the
[nodes and time fractions examples](../qualification/mesh-seed.md).
On even uniform meshes, [check opposite nodes](../qualification/half-period.md)
with `min_half_period_separation` to stop before two turns coincide.

The `+rust.5` wheel runs these analyses on a persistent native model. Pass `transport="cli"` to replay the same report through the reference executable. The native library retains the model and any parameter-dependent tables across requests. Explicit `evaluator="register"` prepares the checked RHS evaluator when the model is opened. Its forks share that plan. Automatic differentiation evaluates the model derivatives independently.

```python
import xpplab as xs

with xs.load("limit-cycle.ode", backend="rust", evaluator="register") as m:
    rates = m.lyapunov_spectrum(duration=20, interval=1, dt=0.01)
    orbit = m.periodic_multiple(6.28, segments=4)
    defects = m.periodic_collocation(6.28, segments=16, refinements=1)
    response = m.phase_response(6.28)
    locks = m.phase_interaction(6.28, [[1, 0], [0, 1]], strength=0.2)
    recovery = m.phase_amplitude(6.28, [0.01, 0], [0, 0.1, 1])
    crossings = m.poincare_section("x", total=20)
    gains = m.mimo_response(["mu"], ["x", "y"], omega=[0.1, 1, 10])
    trials = m.trajectory_study("mu", [0.5, 1, 1.5], steps=256, dt=0.01)
    refinement = m.convergence_study(steps=32, dt=0.1, levels=4)
    samples = m.trajectory_statistics("x", "y", steps=512, dt=0.02,
                                      max_lag=16, bins=12, frequencies=[0.1, 0.2])
```

All reports carry the source SHA-256, named-resource hashes, backend and configuration. Mesh methods return the correction history, partial status and final nodes. For an explicit mesh seed, supply a list of state vectors in source order. The compiled ABI provides a full JSON result, numerical coordinate and row-major value buffers, column names and a short summary. Request handles remain independent when another thread releases their model. A client can cancel a prepared request or an in-progress scientific operation. A worker can finish its current bounded kernel before observing the cancellation flag.

Trajectory studies restart each trial from the same configuration. Set `kind="initial"` to vary an initial condition. Each trial records its termination, last observed state and work. A failed trial leaves later independent trials available. Refinement compares the maximum absolute difference for each state at *all* shared sample times. The observed-order estimate uses three nested grids. Its interpretation depends on resolution and smoothness.

Statistics use the returned regular-grid samples. The covariance and variance divide by the sample count. Correlation uses full-series centering, with positive lag pairing an earlier x with a later y. Constant signals have null correlation. Extrema are strict interior sample extrema. The return map pairs consecutive sampled maxima. Histograms include the rightmost endpoint. The direct Fourier measurement returns the centered complex coefficient at each requested frequency, divided by the sample count. Frequencies use cycles per time unit. MIMO angular frequencies use radians per time unit.

The MCP tool `scientific_report` accepts the ordinary typed Python method name and a JSON object of its keyword arguments. It returns the structured values, a saved JSON path and executable Python replay. For example, choose `trajectory_statistics` with `{"x":"x","steps":128,"dt":0.02}`.

Boundary-value models can use `m.bvp()` on either backend. The Rust operation solves the physical two-point boundary residual using damped RK4 shooting, updates the converged initial states, and returns a trajectory. `m.bvp_report(end=1, grid=128)` preserves the original state guesses and returns the last accepted shot, boundary residual, step count and termination, including partial outcomes. The MCP `bvp` tool accepts `backend="rust"` and emits a Python replay.

Qualified algebraic model declarations execute through the ordinary source-selected RK4 path. The diagnostics identify the dynamics as `algebraic`; the algebraic qualification report records the requested and historical correction controls.

The SDL **Run → Scientific analysis with Rust** menu uses the active workspace's parameters and initial state. Its analysis window plots the primary table and exports a report or Python session. The standalone Rust desktop archive includes `limit-cycle.ode`. Open it, choose **Scientific analysis**, compute a result, select the plot axes, and save the complete JSON plus executable replay. In the standalone workspace, **Open another model** or Ctrl/Cmd+O creates an independent tab. Ctrl+Tab switches models and Ctrl/Cmd+W closes the active tab. Each document keeps its own source edits, running computation, parameter values, plot view and result. Closing a tab with unsaved edits requires confirmation. The packaged application embeds the Rust model runtime, runs offline and uses the platform graphics runtime. Replaying a Python script requires the matching experimental wheel.

## Install an experimental wheel

Download and unpack the wheel artifact for your OS and architecture from the **Experimental Rust Python wheels** workflow. Install the wheel in a separate virtual environment. For example, on Windows x86-64:

```powershell
python -m venv .venv-rust
.venv-rust/Scripts/python -m pip install .\xpplab-0.3.0+rust.5-py3-none-win_amd64.whl pandas "mcp>=1.25,<2"
```

To build a local wheel from the checkout, install the ordinary project C build prerequisites, Python's `build` module, Ninja and a native Rust toolchain, then run:

```sh
python rust/python/build_wheel.py --out wheelhouse
```

The script builds the locked local Rust workspace offline, then builds the C engine with the project's wheel configuration. It adds the platform executable and the `+rust.5` version in a temporary build tree. These artifacts are specific to their build platform. The workflow retains them as nonpublishing CI artifacts. Ordinary release packaging continues to use the base version.

For development, point `XPPLAB_RUST_LIBRARY` at a trusted ABI 1 library or pass `rust_library=...`. To select the subprocess use `transport="cli"` and optionally `XPPLAB_RUST_CLI` or `rust_executable=...`. An explicit path takes precedence over its environment variable and packaged component.

## Optional Diffsol BDF reports

The separate experimental `xpplab-bdf` package runs Diffsol 0.20.3 with dense or sparse linear solves. Extract its executable and set `XPPLAB_BDF` to the absolute path, or pass `executable=` on the call. A Rust model using either client transport sends its current parameter and initial values together with its original source snapshot.

```python
import xpplab as xs

with xs.Model.from_text("par k=2\\nx'=-k*x\\ninit x=1\\ndone", backend="rust") as model:
    model.set(k=4, x=.75)
    report = model.bdf_report([0., .02, .2, 1.], linear_solver="sparse",
                              rtol=1e-8, atol=1e-11, deadline_ms=10000)
    print(report["status"], report["time"], report["states"])
```

The explicit grid accepts 2–65,536 increasing finite physical times over a span of at most 10,000. Initial values apply at the first time, which may be negative or positive. Each request may return up to one million time, state and auxiliary values. The program accepts smooth, self-contained continuous equations with at most 64 states for dense LU or 512 for sparse LU. The state and auxiliary columns retain declaration order in `states` and `auxiliary_values`. The report records the executed backend, matrix solver, source SHA-256, parameter and initial values, accepted internal steps, and the actual observation prefix. Check `status` before using its endpoint. The statuses `step_limit`, `deadline`, `cancelled`, `model_failure` and `solver_failure` preserve fully evaluated rows. A deadline or another thread's `model.cancel()` is observed between internal solver steps and during long observation copies. Startup and unsupported-model errors raise `EngineError`.

## Periodic orbits, continuation and source editing

The native ABI, CLI, Python, MCP, browser and SDL desktop call the same phase-fixed single-shooting and pseudo-arclength continuation routines. A smooth autonomous ODE with two to eight states requires a nonstationary initial guess and a positive period guess. The solution may cover multiple traversals if the guess is close to a multiple of the fundamental period. The mesh contains 32 to 8192 RK4 intervals on native hosts. Each report identifies the source and dependencies, initial state, parameters, mesh and residual tolerance.

```python
import xpplab as xs

text = """par mu=1
x'=mu*x-y-(x*x+y*y)*x
y'=x+mu*y-(x*x+y*y)*y
init x=1,y=0
done
"""
with xs.Model.from_text(text, backend="rust") as model:
    orbit = model.periodic_orbit(6.28, grid=256)
    print(orbit["period"], orbit["residual"], orbit["multipliers"])
    branch = model.periodic_branch("mu", 6.28, .05, 12)
    print(branch["termination"], branch["fold_brackets"])
```

The orbit report gives the sampled trace, monodromy matrix, real/imaginary Floquet pairs, neutral multiplier index, conditioning and phase diagnostics. A branch returns the accepted points and the reason it stopped. The MCP `limit_cycle` tool accepts `backend="rust"` and `period`. The `continuation` tool accepts `backend="rust", action="periodic"`, a parameter and settings for period, step, point count and shooting mesh. Each includes a CSV and a Python replay.

The Run menu's **Run button backend** setting selects C integration or a Rust workspace curve. Selecting Rust makes an explicit toolbar, menu, keyboard or console Run read the current workspace parameters and initial conditions. The result appears on the existing time-series and phase plots. The C engine retains its own run for analyses that read its internal data. Use `run backend rust`, `run`, `rust wait` and `export curve.csv rust` to reproduce this path. Use `run backend c` to switch back.

In the SDL model editor, **Use Rust source editor** directs the structured numeric, equation, insertion, rename, removal and history controls through the native document handle. **Check Rust model** compiles the current draft. The console forms are `builder backend rust` and `builder check rust`. Writing a draft and saving a session preserve its bytes and a Python replay of each successful source edit.

In the SDL desktop, open **Rust experiment** and expand **Periodic orbit and Floquet multipliers**. Correct an orbit, inspect the phase-plane curve, or continue it in one parameter. Export the complete report as JSON. The equivalent console commands are `rust periodic 6.28 256`, `rust periodic-branch mu 6.28 .05 12 256`, `rust wait` and `rust report cycle.json`. Saved Python sessions reproduce both operations.

```python
with xs.SourceDocument(text) as doc:
    doc.set_number("parameter", "mu", 1.5, expected_revision=0)
    doc.expression("x", "mu*x-y-(x*x+y*y)*x")
    with doc.compile() as model:
        print(model.rhs())
    doc.undo()
    doc.redo()
    doc.save("edited.ode")
```

The optional egui desktop provides **Edit model source** in its existing model controls. Edit a numerical field or equation, insert a recognized declaration, undo or redo, compile, run and save a new .ode copy. A replay of an edited draft embeds its exact source. The packaged science check validates the edited equation against an analytical solution. The Linux rendering check uses the same editing actions and captures the resulting window.

The document owns the original bytes, CRLF line endings, opaque text and a bounded undo history. Up to 16 live editor documents and 32 owned edit snapshots may coexist per process. Reservations survive handle release during an in-flight call or copy. Document history, field and byte caps also apply. `snapshot()` returns exact bytes. `items()` and `references(name)` report half-open byte ranges. Each edit can require an expected revision. Expression changes, renames and removals require a fully understood namespace and must compile before they commit. Compiled models retain their independent source snapshot. Source files can be up to 2 MiB for editing and 64 KiB for execution.

For host simulations, `run(storage="grow")` expands trajectory capacity to the shared numeric output budget. The default `bounded` policy honors model `MAXSTOR`. An explicit `maxstor` override conflicts with `grow`. For a hybrid source, `run(method="rk4", event_mode="xppaut8")` selects historical endpoint-secant timing and step remainders for qualified forward directed nonterminal runs. `event_mode="refined"` selects the refined RK4 or dense DOPRI5 convention according to the numerical method. The MCP `simulate` tool accepts the same event-mode argument. CLI uses `--event-mode xppaut8|refined`. Diagnostics record the actual convention (`xppaut8_secant`, `rk4_refined`, or `dopri5_dense`). Adaptive DOPRI5 hybrid diagnostics include accepted and rejected steps, event count, terminal reason and achieved time. Installation acceptance exercises both transports, the editor, MCP and terminal output in `rust/python/check_cycle_iv.py`.

## Python model and trajectory

```python
import xpplab as xs

source = """par k=0.5
x'=-k*x
init x=2
@ dt=.125,total=1
done
"""

with xs.Model.from_text(source, backend="rust") as model:
    model.parameters["k"] = 1.0
    model.ics["X"] = 3.0
    derivative = model.rhs({"X": 4.0}, t=0.0)
    run = model.run(method="bs32", atol=1e-10, rtol=1e-7)
    matrix = run.to_numpy()
    frame = run.to_pandas()
    run.to_csv("decay.csv")
    diagnostics = run.diagnostics
    eq = model.equilibrium({"x": 1.0})
    print(eq.values, eq.jacobian, eq.eigenvalues, eq.stability)
```

`xs.load("file.ode")` selects C. Use `xs.load("file.ode", backend="rust")` for the same Rust interface as `from_text`. A Rust model takes an immutable snapshot of the input bytes. The numerical worker verifies its SHA-256 against the Python model, including each run. Parameters and numeric overrides persist on that model. Separate instances own their settings and temporary files.

Local equilibria use the native Newton solver. A near-zero real eigenvalue can give an unresolved stability classification and `eq.stable is None`. Time, state and algebraic output columns use binary64. pandas is optional. Fixed methods are `discrete`, `euler`, `modeuler` and `rk4`. Adaptive `bs32` and `dopri5` accept absolute and relative tolerances. Qualified stochastic source takes a reproducible integer `seed`. Supply local include/table contents with `resources={"constants.ode": text}` or explicitly authorize one directory with `resource_dir=path.parent`. The latter reads only referenced local files. The model exposes their content hashes as `dependencies`.

After cancellation, a bound violation, or another numerical termination, the thrown `xpplab.EngineError` contains `.diagnostics` and `.trajectory`. The latter contains the complete stored rows up to that stopping point and may be empty. Inspect `achieved_time` and `last_stored_time` independently. Syntax and unsupported-feature errors occur before integration. No result or partial numerical prefix exists in that case. To cancel from a Python worker thread, call `model.cancel()` from another thread. The return value indicates whether an active operation received a cancellation request. The calling thread can subsequently inspect and reuse the model.

The persistent ABI releases the GIL during solver calls and copies numerical arrays directly into Python-owned memory. A per-model lock serializes mutations on the Python object. Independent model owners can run concurrently. Context management closes handles, and returned trajectories remain usable. The separately selectable CLI produces protocol 2 JSON and CSV. [Ownership and alternatives](../crates/native/README.md)

Seven alternating Windows x86-64 trials measured public Python calls in one imported interpreter, with a fresh model owner for each cycle. Median native/CLI times were 2.05/15.87 ms to load, 0.035/13.83 ms per warm RHS, 0.137/16.14 ms through a 65-row NumPy result and 0.935/22.83 ms through a 4,097-row NumPy result. Export of the already-owned 4,097-row trajectory took 16.73/15.88 ms. Binary trajectories and CSVs matched. Reproduce with `python rust/python/bench_native.py --out measurements.json`. [Raw samples and hashes](bench-windows.json)

## MCP

Use `child = model.fork()` to retain the same compiled native model and snapshotted dependencies with independent parameter, initial-state and solver settings. Each child can be cancelled and closed separately, and can run on a different Python thread after its parent closes. The optional CLI transport forks by taking another source snapshot.

The persistent Python model also exposes `linearization_report(input, output=None, at=None)`, `branch_report(parameter, ds, steps, tangent=None, tol=1e-10)` and `jacobian_report(at=None, time=None)`. The first reports the physical A and B matrices, modal residuals, controllability/observability ranks and equilibrium sensitivity. Continuation reports include branch tangents and qualified special-point classifications. Jacobian reports contain both forward automatic derivatives and centered differences. The same calls support the explicit CLI transport. Model-file terminal events return the stored trajectory with its one-based flag in `sol.event`.

The existing MCP `linearize` and `continuation` tools accept `backend="rust"`. Rust linearization accepts a single parameter input. Rust continuation accepts one equilibrium-branch parameter and numeric settings `ds`, `nmax` and `tol`. Both record the selected transport, source hash, CSV and replayable Python. The default C tools continue to expose full AUTO workflows. [Cross-transport and MCP replay check](check_science.py)

Use the optional JSON argument `"backend": "rust"` with `describe_model`, `simulate` and `equilibria`. The existing default is `"c"`. The server keys cached models by source and backend, restores overrides between calls, and includes the backend selection in generated Python. Simulation produces a CSV plus the numerical diagnostics. Selection errors and unsupported source are reported directly.

## Desktop experiment

On Windows x86-64, download the **experimental-xpplab-rust-portable-windows-x86_64** artifact from the same workflow as the wheel. Unpack its inner `xpplab-rust-experimental-windows-x86_64.zip` and launch `xpplab.exe` from the extracted folder. The portable folder includes the reference engine, SDL runtime, licenses, examples, normal desktop and batch programs, and the same Rust executable as the Windows wheel. The Run menu finds this adjacent executable automatically. Keep the folder together when moving the application. Install the matching experimental wheel in a Python environment to replay a saved Python session.

Build the usual desktop with SDL3 and its data target. Put the native library and `xpplab-rs` beside the application executable, or set `XPPLAB_RUST_LIBRARY` and `XPPLAB_RUST_CLI`. The portable Windows archive includes both from its matching wheel. Python session replay needs the matching experimental package.

1. Open a saved supported model in XPP Lab and choose **Run â†’ Rust experiment…**. The window identifies the active native backend and source file. Initial values come from the current desktop controls.
2. Edit the parameters, initial conditions, method, step size and duration. For BS32, the window also accepts absolute and relative tolerances. Choose **Run with Rust**. The interface remains available during the worker calculation and **Cancel Rust run** requests cancellation.
3. Use the time-series and phase-plane selectors to inspect the returned columns. Open **Run diagnostics** for the selected and executed backend, source SHA-256, attained and stored endpoints, output precision, method and work counts.
4. Enter a CSV path and choose **Export Rust CSV** after a complete run. The ordinary session-script command saves the model path, source fingerprint, Rust selection, overrides and export path for replay. A partial termination exposes its diagnostic and available prefix in the window.

The **Run â†’ Add Rust run to workspace plots** action adds an owned, labeled Rust trajectory to the ordinary time-series and phase-plane views. Its column names and source must match the open model. The same action is available as `rust workspace`. Use `rust resources on` to authorize the model folder for explicit includes and tables. This choice and the files' hashes enter the Python replay. Select `rust native` or `rust cli`. Other commands include `rust open`, `rust set k=4`, `rust run`, `rust wait`, `rust cancel`, `rust zoom .5 1.5 -1 1`, `rust export run.csv` and `script replay.py`. The stable desktop's ordinary model controls drive C. The Rust panel accepts at most 192 parameter and state controls, 100,001 rows and one million displayed values.

## Reproduce the acceptance checks

With the experimental wheel, NumPy, pandas and the MCP SDK installed in a fresh environment, run:

```sh
python -I rust/python/check_wheel.py
python -I rust/python/check_desktop.py --app /absolute/path/to/xpplab --out validation
```

Leave `XPPLAB_RUST_LIBRARY`, `XPPLAB_RUST_CLI` and `XPPLAB_ENGINE` unset for installed-wheel checks. Run `python -I rust/python/check_native.py` to also exercise the versioned ownership contract through ctypes. Desktop acceptance enters the ordinary workspace, renders and exports the edited oscillator, verifies all 65 observations, reproduces the CSV through a separate Python process and cancels a second run.

To reproduce the Windows portable package, build the existing desktop and batch targets in Release mode, install the matching wheel into the active environment and run the packaging check. The script runs the normal CMake `app` component installation, adds the wheel's runner, builds the ZIP and validates a freshly extracted copy in a path containing a space. For this test both engine overrides are removed from the child environment and its PATH contains only the Windows system directories. The desktop therefore uses the adjacent numerical runner, while the independent Python replay uses the installed wheel.

```powershell
cmake --build build/gui --target xpplab-batch --parallel 4
python -I rust/python/portable_desktop.py --build build/gui --wheel wheelhouse/xpplab-0.3.0+rust.5-py3-none-win_amd64.whl --out build/portable-rust
```
