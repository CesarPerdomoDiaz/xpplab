# AGENTS.md

Notes for coding agents (Codex and others) working in this repository,
either to use XPP Lab for a dynamical-systems question or to change it.
`CLAUDE.md` imports this file, so Claude Code reads the same rules.
README.md has the overview and ROADMAP.md what is planned.
See `docs/development/handover.md` for the latest development baseline,
active integration work and verification results.

XPP Lab is XPPAUT 8.0, Bard Ermentrout's ODE and AUTO bifurcation tool,
rebuilt around its numerical code: a C engine with an API
(`engine/api/xppe.h`), the Python package `xpplab` (`python/`), and a
desktop app (`app/`).

The original import is preserved in Git. For periodic AUTO stability, read
[the numerical report](docs/development/planar-floquet.md) before interpreting
a changed stability flag or updating a reference.

The public backlog is for software. The maintainer retired issue #165.
Keep unpublished manuscripts, figures, correspondence and their sources outside
all worktrees, issue attachments, CI inputs and release distributions. Creating
a public manuscript issue or pull request requires a new maintainer instruction.

## Using XPP Lab for an analysis

The quickest route is the MCP server, which wraps the Python package:

```
pip install "xpplab[mcp]"  # or ".[mcp]" from this clone
python -m xpplab.mcp       # stdio; Codex starts it for you
```

For Codex, in `~/.codex/config.toml`:

```toml
[mcp_servers.xpplab]
command = "python"
args = ["-m", "xpplab.mcp"]
```

Its tools: `check_model`, `describe_model`, `find_examples`, `simulate`,
`ensemble` (use `checked=True` with an explicit seed for fixed-horizon uncertainty),
`equilibria`, `find_equilibria` (seeded Monte Carlo search from a box),
`delay_spectrum` (explicit matrices, local signs and independent positive root count),
`saddle_manifolds` (checked saddle directions, branch diagnostics and exact replay),
`equilibrium_sweep` (ordered Newton searches with row-specific checks),
`continuation` (AUTO, including read-only `action="refine-hopf"` with
the one-based ending `row` of a measured oscillatory interval and
`action="double-zero"` on a falling-frequency planar Hopf curve),
`sweep`, `sweep_path`, `sweep_study`, `sweep_grid`, `grid_study`,
`equilibrium_basins`, `basin_study`, `basin_returns`, `scientific_report`
(experimental Rust), `limit_cycle`,
`phase_response`, `asymptotic_phase`, `isochrons`, `phase_model`, `phase_locks`,
`spectrum`, `lyapunov`, `fit`, `estimate_parameters` (SciPy),
`calibrate` (SciPy with a checkpoint after each optimizer start),
`calibration_study`, `bvp`, the control-design
tools `linearize`, `place_poles`, `lqr`, `root_locus` and `sensitivity`
(pass the control parameters as `inputs`), the plots
`plot_simulation`, `plot_phase_plane`, `plot_bifurcation`, `plot_table`,
and `app_status`, `app_command`, `app_run`, which act in the XPP Lab
window the researcher has open.
`docs/agents.md` describes them; `skills/xpplab/SKILL.md` is the full
guide to the workflow and to AUTO's pitfalls. Read it before a bifurcation
analysis.

In short:

1. Write the model as an `.ode` file (`docs/manual/odefile.md`) and call
   `check_model` after every edit; errors come with line numbers.
2. `simulate`, then `equilibria`.
3. `continuation(parameter=...)` for the steady states, with `parmin` and
   `parmax` around the range of interest; then
   `continuation(from_label=<HB label>, action="periodic")` for the limit
   cycles. A negative `ds` continues the other way.
4. Check the stable branches with `sweep`; draw with `plot_bifurcation`.
5. Report in words, with the `python` snippet each result carries.

`values` in a call applies to that call only. AUTO's diagram is kept per
model until its file changes or `reset=true`.

Without MCP, use the package directly (`docs/python/`):

```python
import xpplab as xs
m = xs.load(xs.example("lecar.ode"))
m.apply_set("hopf")
d = m.auto.equilibria("iapp")
orbits = m.auto.continue_from(d.first("HB"), "periodic")
```

The example models are in `engine/xppaut/ode/`.

## Working on the code

### Layout

- `engine/xppaut/` XPPAUT 8.0's C sources; the first commit is pristine.
  Editor backups (`*~`, `*.bak`) and a compiled `a.out` that came with it
  were removed later; nothing else of upstream's tree is.
- `engine/platform/` null Xlib, Windows compatibility, the embedding layer.
- `engine/api/` the C API (`xppe.h`), one file per area (`xppe_data.c`
  analysis, `xppe_bvp.c`, `xppe_ani.c`, `xppe_auto.c`, ...).
- `python/src/xpplab/` the package (ctypes); `mcp/` is the MCP server.
- `app/` the desktop app (SDL3 + Dear ImGui + ImPlot through cimgui, in C).
- `docs/` the MkDocs site; `docs/manual/*.md` is also the app's help.
- `tests/` golden tests (`golden.py`), API and AUTO checks, sanitizer
  tools; `python/tests/` the package's.
- `examples/classics/` the classic models (Lorenz, van der Pol, the heat
  equation, ...) of the app's Models window and the documentation's gallery;
  each is checked against a known answer in `python/tests/test_classics.py`.
- `skills/`, `.claude-plugin/`, `.mcp.json` the Claude Code plugin (skill
  plus MCP server).

### Build and test

```
cmake -S . -B build -G Ninja
cmake --build build
ctest --test-dir build --output-on-failure
PYTHONPATH=python/src python -m pytest -q python/tests
python tests/golden.py check --exe build/cli/xppaut-headless
python tests/replay.py --app build/app/xpplab
```

On Windows use MSYS2 UCRT64 (`/c/msys64/ucrt64/bin` first on `PATH`) and
add `.exe`. On Linux and macOS the golden check compares with unmodified
XPPAUT built locally (`tests/build_reference.sh`, `golden.py compare`).
The MCP tests need `pip install mcp`; without it they are skipped.

`tests/replay.py` runs app sessions, saves each as a Python script (the
app's echo, `app/src/echo.c`) and checks that the script, run with the
package, writes the same CSV files bit for bit. An action added to the app
needs its line in the echo: call `echo_begin()`/`echo_end()` around it and
write the line when it succeeds.

CI runs on every push: Windows, Linux, macOS, AddressSanitizer and
valgrind. Pushes that only touch `docs/` or `*.md` skip it.

### Rules

- **The numbers do not change.** `golden.py check` must report
  `{"nooutput": 10, "ok": 187}`: every example model bit-identical to
  unmodified XPPAUT. A change that alters a golden is wrong unless it fixes
  a genuine XPPAUT bug, argued in the commit.
- **Never reimplement XPPAUT's numerics.** New features call XPPAUT's own
  routines and are tested against XPPAUT or known answers.
  The opt-in [Rust Edition](rust/README.md) has a separate experimental
  contract. Qualify its native algorithms against the C engine and
  independent references before adding a supported capability.
- **Upstream edits are minimal and marked.** Every change in
  `engine/xppaut/` carries an `XPP Lab fix:` comment (or `XPP Lab:` for
  embedding guards), and each fix gets a row in `docs/upstream-issues.md`.
- **Numbers the app and Python share are computed in the C API**, so that
  both give them bit for bit: not in a C copy of Python code or a Python
  copy of C code.
- **Keep the C API backwards compatible.** When adding functions, bump
  `XPPE_API_VERSION` and `API_VERSION` in `python/src/xpplab/_engine.py`,
  and add them to `engine/api/xpp_instance.h` and the Python signatures.
- Never commit build directories, test output (`xpplab-out/`) or secrets.
- Never start the desktop app from a script without `--screenshot` or
  `--record`: it opens a window and waits. For example
  `build/app/xpplab examples/lecar.ode --cmd run --screenshot s.png`;
  `--record DIR --frames N --script FILE` saves N frames while timed
  commands run, and `python tools/make_demo.py` re-records the README's
  GIFs.
- On a Mac over SSH, start the app through LaunchServices so it can open a
  window (someone must be logged in at the Mac):
  `open -W -n --stderr ~/err.txt build/app/xpplab.app --args "$PWD/engine/xppaut/ode/lecar.ode" --screenshot "$HOME/shot.png"`.
  Paths must be absolute; stderr has the line with the window size and
  scales.
- Docs: plain, direct sentences; no marketing language.
