# Rust through Python, MCP and the desktop

The experimental wheel contains the existing C reference engine and the Rust numerical executable. Python selects the backend when it loads a model. The desktop selects Rust in a separate experiment window. The numerical source, parameters, initial conditions, method and backend are recorded in the desktop replay.

## Install an experimental wheel

Download and unpack the wheel artifact for your OS and architecture from the **Experimental Rust Python wheels** workflow. Install the wheel in a separate virtual environment. For example, on Windows x86-64:

```powershell
python -m venv .venv-rust
.venv-rust/Scripts/python -m pip install .\xpplab-0.3.0+rust.2-py3-none-win_amd64.whl pandas "mcp>=1.25,<2"
```

To build a local wheel from the checkout, install the ordinary project C build prerequisites, Python's `build` module, Ninja and a native Rust toolchain, then run:

```sh
python rust/python/build_wheel.py --out wheelhouse
```

The script builds the locked local Rust workspace offline, then builds the C engine with the project's wheel configuration. It adds the platform executable and the `+rust.2` version in a temporary build tree. These artifacts are specific to their build platform. The workflow retains them as nonpublishing CI artifacts. Ordinary release packaging continues to use the base version.

For development, a source installation can set `XPPLAB_RUST_CLI` to an absolute path to the native `xpplab-rs` executable. A model can also specify `rust_executable=...`. An explicit argument takes precedence over the environment variable, which takes precedence over the packaged executable. Select a trusted executable that implements protocol 2.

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

Required Python operations are implemented over the native inspect, RHS and run commands. Local equilibria use the native Newton solver. A near-zero real eigenvalue can give an unresolved stability classification and `eq.stable is None`. Time, state and algebraic output columns use binary64. pandas is optional. Fixed methods are `discrete`, `euler`, `modeuler` and `rk4`. `bs32` uses adaptive Bogacki–Shampine with configurable absolute and relative tolerances.

After cancellation, a bound violation, or another numerical termination, the thrown `xpplab.EngineError` contains `.diagnostics` and `.trajectory`. The latter contains the complete stored rows up to that stopping point and may be empty. Inspect `achieved_time` and `last_stored_time` independently. Syntax and unsupported-feature errors occur before integration. No result or partial numerical prefix exists in that case. To cancel from a Python worker thread, call `model.cancel()` from another thread. The return value indicates whether an active operation received a cancellation request. The calling thread can subsequently inspect and reuse the model.

The process bridge gives each independent calculation its own native process. The waiting Python thread releases the GIL, and a per-model lock serializes changes to one instance. The subprocess startup, repeated model parsing and CSV conversion add overhead, especially for repeated small RHS evaluations. PyO3 would support direct NumPy buffers with Rust-managed Python references. A narrow, versioned C ABI could serve Python and the desktop with one opaque Rust model handle, owned result buffers and an explicit destroy function. Both require lifecycle, panic-boundary and concurrency tests. Protocol 2 supplies integration today with the platform wheel and leaves those optimizations measurable.

## MCP

Use the optional JSON argument `"backend": "rust"` with `describe_model`, `simulate` and `equilibria`. The existing default is `"c"`. The server keys cached models by source and backend, restores overrides between calls, and includes the backend selection in generated Python. Simulation produces a CSV plus the numerical diagnostics. Selection errors and unsupported source are reported directly.

## Desktop experiment

On Windows x86-64, download the **experimental-xpplab-rust-portable-windows-x86_64** artifact from the same workflow as the wheel. Unpack its inner `xpplab-rust-experimental-windows-x86_64.zip` and launch `xpplab.exe` from the extracted folder. The portable folder includes the reference engine, SDL runtime, licenses, examples, normal desktop and batch programs, and the same Rust executable as the Windows wheel. The Run menu finds this adjacent executable automatically. Keep the folder together when moving the application. Install the matching experimental wheel in a Python environment to replay a saved Python session.

Build the usual desktop with SDL3 and its data target. Put `xpplab-rs` beside the application executable, or set `XPPLAB_RUST_CLI` to its absolute path. On Windows, its filename is `xpplab-rs.exe`. Python session replay needs the experimental package or the development source installation with the same executable.

1. Open a saved supported model in XPP Lab and choose **Run → Rust experiment…**. The window identifies the active native backend and source file. Initial values come from the current desktop controls.
2. Edit the parameters, initial conditions, method, step size and duration. For BS32, the window also accepts absolute and relative tolerances. Choose **Run with Rust**. The interface remains available during the worker calculation and **Cancel Rust run** requests cancellation.
3. Use the time-series and phase-plane selectors to inspect the returned columns. Open **Run diagnostics** for the selected and executed backend, source SHA-256, attained and stored endpoints, output precision, method and work counts.
4. Enter a CSV path and choose **Export Rust CSV** after a complete run. The ordinary session-script command saves the model path, source fingerprint, Rust selection, overrides and export path for replay. A partial termination exposes its diagnostic and available prefix in the window.

The commands `rust open`, `rust set k=4`, `rust run`, `rust wait`, `rust cancel`, `rust export run.csv`, and `script replay.py` also work in the desktop command window. The window retains the existing Dear ImGui/ImPlot renderer. It accepts a saved model opened in the existing desktop, at most 192 parameter and state controls, an output file of up to 64 MiB, 100,001 rows and one million displayed values. The native engine enforces its own source, storage and numerical bounds. The stable desktop's ordinary model controls still drive C.

## Reproduce the acceptance checks

With the experimental wheel, NumPy, pandas and the MCP SDK installed in a fresh environment, run:

```sh
python -I rust/python/check_wheel.py
python -I rust/python/check_desktop.py --app /absolute/path/to/xpplab --out validation
```

Leave `XPPLAB_RUST_CLI` and `XPPLAB_ENGINE` unset for the installed-wheel check. It exercises both bundled backends, NumPy/pandas, the actual MCP SDK schemas, replay, independent parallel models, immutable sources, adaptive integration, stability, cancellation, partial output and recovery. The desktop check automates a harmonic oscillator in the real graphical application. It saves PNGs, logs, the session and CSVs, compares all 65 trajectory rows to the analytic solution, checks byte-for-byte Python replay, then cancels a second run.

To reproduce the Windows portable package, build the existing desktop and batch targets in Release mode, install the matching wheel into the active environment and run the packaging check. The script runs the normal CMake `app` component installation, adds the wheel's runner, builds the ZIP and validates a freshly extracted copy in a path containing a space. For this test both engine overrides are removed from the child environment and its PATH contains only the Windows system directories. The desktop therefore uses the adjacent numerical runner, while the independent Python replay uses the installed wheel.

```powershell
cmake --build build/gui --target xpplab-batch --parallel 4
python -I rust/python/portable_desktop.py --build build/gui --wheel wheelhouse/xpplab-0.3.0+rust.2-py3-none-win_amd64.whl --out build/portable-rust
```
