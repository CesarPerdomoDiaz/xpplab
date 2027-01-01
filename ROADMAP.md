# XPP Lab roadmap

XPP Lab is XPPAUT, the dynamical-systems and bifurcation tool by Bard
Ermentrout, rebuilt around XPPAUT 8.0's C engine and bundled AUTO.
The native reference suite compares numerical output with unmodified
XPPAUT. The project adds Windows, macOS and Linux packages, a Python API
and a desktop app.

The [development handover](docs/development/handover.md) identifies the
published release, the qualified development source and its test results.
The [project vision](docs/vision.md) describes the longer-term goals.

## Desktop investigations after #364

| Workflow | Acceptance on the integration revision | Next boundary |
|---|---|---|
| Compare and restore | `run_projects` checks name, parameter, initial value, method, step, byte-identical CSV and Python session replay. | Pins use the current frozen list. Preserve separate run histories across model revisions only with explicit source matching. |
| Compare plots | `app_plot_cursor` checks unique times, missing columns, ties, map iterations and section compatibility. | Keep interpolation out of row comparisons. Introduce a separate resampling analysis if needed. |
| Share one result | `python/tests/test_project.py` checks local dependencies, checksums, archive structure, trust, refusal paths and exact re-execution. | Qualify multi-run studies and AUTO restarts separately. |
| Numerical sensitivity | Compare 33 stored spring samples against the analytical solution. Measure divergence on Lorenz independently of exact replay. | Adaptive tolerance studies need matched outputs and solver diagnostics. Stochastic results need distributional tests. |
| English and Spanish | Build both manuals strictly, traverse every paired route and test the cooling experiment in Chrome and Firefox. | Extend the lessons to stability of periodic orbits with an independent multiplier check. |

See the [desktop exercise](docs/learn/projects.md), [práctica de escritorio](docs/learn/es/proyectos.md),
[numerical methods lab](docs/learn/methods.md) and [laboratorio de métodos](docs/learn/es/metodos.md).
The development source retains engine API 38. The frozen candidate and published packages are separate.

## Scientific integration for 0.4.0 and later, 30 December 2026

[Integration #359](https://github.com/CesarPerdomoDiaz/xpplab/pull/359)
includes the #357 history and is now on main. The
[feature matrix and measurements](docs/development/scientific-validation.md)
and [development log](docs/development/scientific-integration.md)
record the implemented scope, numerical controls and failed experiments.
The [handover](docs/development/handover.md) describes the final checks.

The C engine remains the default. API 38 shares checked saddle starts and
corrected map contours across clients. Reusable studies, independent
stability checks, AUTO traversal and restart tools, desktop replay and the
English and Spanish browser experiments are integrated.
The [Video Library](docs/videos.md) and [Videoteca](docs/learn/es/videoteca.md)
connect four public Strange Lab recordings with bilingual experiments.
The current manual pairs 188 routes in English and Spanish. The 154 new
translations cover the app and Python guides, the gallery, the command and
API references, and the development reports. Language changes preserve the
selected exercise, recording or model when both pages support it.

Start with the [fish population investigation](docs/learn/explore.md)
or [la práctica de pesca](docs/learn/es/explora.md). A learner predicts
the initial change, compares a simulation against the exact solution and
uses AUTO to find the fold at a harvest rate of 0.25. The bilingual audit
checks article links, assets, shared examples and 292 notebook pairs.
See [how to maintain the Spanish edition](tools/spanish/README.md).

### Interactive lessons and Spanish review, 31 December 2026

The [damped spring](docs/learn/damping.md) connects a phase portrait
to a time series. The [pitchfork](docs/learn/pitchfork.md) connects
equilibrium branches to two basins of attraction. Both lessons carry
the selected settings into the browser lab. Test a change of language,
download the model, edit its initial conditions and compare all 769
samples of each exported run against an independent exact solution.
The [editorial checks](tools/spanish/README.md) include scientific
terminology, desktop labels, rendered equations and Python transcripts.

The versioned release manuals remain historical snapshots.

### Three ways to investigate the same system

The [English](docs/index.md) and [Spanish](docs/learn/es/index.md) home
pages offer parallel routes. All previous links still work. The documentation
uses the same color and keyboard controls for each route.

| Route | Task | Acceptance check |
| --- | --- | --- |
| [Discover](docs/learn/discover.md) | Compare a moving mass or bead with its time series. | Reopen a paused state in either language and compare positions with the analytic solution. |
| [Learn](docs/learn/course.md) | Make predictions in 12 modules, then reproduce a harvest experiment. | Check feedback, optional local progress and the printed worksheet against XPPAUT. |
| [Research](docs/learn/research.md) | Check motion and eigenvalues over a range of damping ratios. | Replay 41 runs, each with 769 samples, save the PDF and inspect the evidence files locally. |

Run `tools/wasm_probe/check_home_paths.mjs` as in the browser acceptance
action for both languages, both color schemes, navigation and model
transfers. Run `python -m pytest python/tests/test_research_replay.py`
with Matplotlib for the downloadable Python study. These checks cover
the spring project. They do not establish accuracy for arbitrary models.

| Priority | Next investigation | Evidence required to extend the current scope |
| --- | --- | --- |
| 1 | Resolve more difficult spectra and distinguish multiple returns. | Retain every difficult and neutral control. Reduce withheld cases without adding an incorrect resolved sign. Independently verify the minimal period. |
| 2 | Extend curve switching and mesh selection. | Verify branch identity through a moving parent and reverse traversal. Compare local errors, waveform and transverse modes before and after each mesh change. |
| 3 | Improve phase and experiment archives. | Preserve source dependencies and distinguish finite-time from asymptotic evidence. Reopen on another supported platform and reproduce numerical arrays and diagnostics. |
| 4 | Improve the experimental evaluator where loaded calls regressed. | Repeat the paired and identical-binary measurements with equivalent trajectory output and no expansion of unsupported language semantics. |
| 5 | Expand exchange and classroom coverage. | Add a checked external model profile with refusal tests and matching bilingual executable lessons. Include a recording only after public availability is verified. |

## Integration baseline, 13 December 2026

[Integration review #357](https://github.com/CesarPerdomoDiaz/xpplab/pull/357)
combines #356 and #346. Keep C as the default. The
[Cycle V matrix](rust/cycle-v.md) records measured Rust coverage and
remaining C dependencies. See the [handover](docs/development/handover.md)
for test revisions, qualification gaps and the frozen candidate boundary.

| Area | In review | Next acceptance test |
| --- | --- | --- |
| Scientific outreach | [Video Library](docs/videos.md) and [Videoteca](docs/learn/es/videoteca.md) share eleven topics and three reproducible studies. The catalogue was empty on 13 December. | After a recording is verified, [add it once](CONTRIBUTING.md) and check the matching guide, direct watch link, captions and keyboard-operated player in its audio language. |
| Bilingual laboratory | Fifteen paired pages, language-scoped search and shared simulation controls. Lorenz, the rotating hoop and the physical budworm equation link to model and notebook downloads. | Extend localization to the continuation interface and technical errors. Preserve lesson URLs on phones and desktops, with storage refused and with scripts disabled where applicable. |
| Computational studies | Python and MCP can save, reopen and plot two-axis studies. Partial runs distinguish failed, unresolved and unrun cells. | Reuse the same archive for desktop maps. Check cancellation and ordered progress before adding adaptive sampling. Compare attractors using independent long integrations. |
| Native AUTO | API 31 reports why a run ended while preserving the original diagram and labels. | Check each endpoint of multi-branch runs separately and the behavior of process cancellation. Keep MX markers distinct from new converged points. |
| Periodic orbits | [Defect-based redistribution](rust/qualification/redistribution.md) and full-node restarts use fixed counts. The benefit varies across models. | Compare refinement, coarsening and portable checkpoints across a fold against AUTO and independent trajectories at equal work. |
| Bifurcations | [Forced delay response](rust/qualification/delay-forced.md) and scalar crossing controls reproduce numerical false positives. | Qualify delayed branch switching with a known daughter and a separate spectrum. Require independent criticality and crossing tests before generalizing higher-dimensional or codimension-two methods. |

## Release boundary and development milestones

The original 0.3.0 candidate `48ac4a0d908f27327d9ae20e6369e2bb4f51d74a`
passed all 13 rehearsal jobs and its eight packages still match the archive.
A reproduced premature-success report in its Gear solver justified the
audited numerical backport at `d94a024bea05a964507ffc43d18298f7401bfc67`.
The frozen source `ca04491235882df3b8ed9de4fdb9583750264531`
also corrects a desktop command-window failure found while running the
reference notebooks. Its targeted Gillespie backport is
`f55bd0807698e9caa9a1a6c567a1c6fb4ea38b95`. All earlier archives remain
available. The subsequent [CVODE-corrected C-only candidate](https://github.com/CesarPerdomoDiaz/xpplab/pull/343) is under separate release qualification. The maintainer decides whether to publish. Routine work on main targets
0.4.0 or later and includes development API 30. See the
[candidate record](docs/development/release-0.3.0-candidate.md).

M6 still requires signing, notarization, production updater custody and
maintainer decisions on outreach. M11 tracks four open product areas:
compiled execution, source-preserving model construction, interoperability
and browser coverage. The following milestones give those areas and the
scientific workflows independently testable completion criteria.

| Milestone | Acceptance criteria |
|---|---|
| M12. Upstream and numerical reliability | Pin and build stock 8.0 and 8.4.2 separately from the embedded engine. Compare solver settings, completion and data across the applicable corpus. Retain the 187 matching original trajectories and ten expected no-output cases. Qualify new spectrum and bifurcation methods against independent analytical controls before exposing them. Report early termination with requested and achieved time wherever simulations are exposed. |
| M13. Reproducible computational studies | Reproduce a seeded multistart equilibrium search from an MCP call in Python. Recover known mechanical parameters from independently generated observations and report residuals and sensitivity to the measurements. Replay a study from its model, inputs, settings, dependency versions and output tables. Measure cold and warm eligible compiled-model runs against the interpreter, including fallback. |
| M14. Browser, interoperability and teaching | Run a bounded imported scalar model through continuation, inspect both sides of a fold in physical coordinates, export and reopen its analysis in Chrome and Firefox. Qualify each additional SBML or NeuroML subset against pinned independent simulations and explicit refusals. Reproduce a classroom exercise with downloadable model, instructor checks and keyboard-accessible views. |
| M15. Desktop acceptance | Exercise loading a model, editing a parameter, running a simulation, inspecting its result, and restoring a session with enlarged text at 1024 × 768. Capture evidence on Windows and Linux with the packaged resources loaded, and record physical Mac Retina checks separately. |

The Windows and Linux desktop CI runs save a 1024 × 768 time plot and a
run report at 200% text. The Morris–Lecar study saves its session as
Python and compares all 601 × 7 replayed values with the native output.
The oscillator report checks the solver stopping
time, last crossing time and stored return interval against the native table.
The Linux job uses Xvfb. The local Windows capture uses SDL's Direct3D 11
renderer. Physical display scaling, native file dialogs and a physical
Mac Retina session remain separate acceptance checks.

## Strategy: one engine, three front ends

```
             +--------------------------------------------+
             |  libxpp: XPPAUT 8.0 engine + stable C API   |
             |  parser, integrators, equilibria, AUTO, ... |
             +--------------------------------------------+
               |                    |                    |
       xpp (command line)   xpplab (Python)    XPP Lab (app)
       drop-in for          pip wheels, NumPy,    MATLAB-style desktop,
       xppaut -silent       Jupyter, plotting     docs, XPP hotkeys
```

The order is chosen so something useful ships early:

1. **Engine library with a C API.** Headless AUTO comes first, because nobody
   has it.
2. **Python package.** Smallest interface surface, largest unmet demand.
3. **Desktop app.** Built on the same API, for teaching and interactive
   exploration.

## Principles

- **The numbers do not change.** Every example model must keep giving
  bit-identical output to unmodified XPPAUT 8.0 (`tests/golden.py`, run by
  CTest). Upstream files are edited only where a build requires it, and each
  edit is commented.
- **Every existing `.ode`, `.set` and `.ani` file works unchanged.**
- **Everything the GUI does can also be done from a script**, and the app
  shows the equivalent command for each action.
- **Classic XPP keyboard shortcuts stay available.**
- **License:** GPL-2.0-or-later, as XPPAUT is. AUTO's parts are BSD-3.
  Upstream authors are credited everywhere.

## The main path

The milestones in the order the work follows. The engine and the two front
ends came first; then XPPAUT parity, so that its users lose nothing; then
the app and Python as one environment; then analysis beyond XPPAUT; then
scale. The other milestones (documentation, releases, coding agents) run
alongside. Work continues on analysis and on the model-builder,
interchange and browser features in M11.

Path: M0 → M1 → M2 → M3 → M4 → M10 → M9 → M7 → M11

## Milestones

### M0 Foundation: done
- [x] XPPAUT 8.0 imported unmodified (the first commit)
- [x] No-op Xlib and MinGW compatibility layer; native Windows build
- [x] CMake build: `xppengine` library and `xppaut-headless`
- [x] Golden regression suite: 187 of 197 example models produce output and
      match bit for bit; the other 10 have errors in the files themselves
- [x] CI on GitHub Actions: Windows, macOS and Linux, each compared with
      unmodified XPPAUT; every model also runs under AddressSanitizer and
      the API, AUTO and Python tests under Valgrind

### M1 Engine API (`libxpp`)
- [x] Load a model from a file or a string, with the parser's error message
      (the line number when it can be found)
- [x] Query and set variables, parameters, initial conditions, numerical
      options and auxiliaries
- [x] Integrate, returning the trajectory as arrays: all methods, named sets
- [x] Parameter sweeps and `.set` files; Range (as `Model.sweep` in Python and
      the `range` command in the app, built from repeated runs, there is no
      single `xppe_` call for it)
- [x] Equilibria with eigenvalues and stability, nullclines, vector field
- [x] Stable/unstable manifolds of saddles
- [x] Data analysis: Fourier series, spectral densities, histograms,
      correlations, Liapunov exponents, curve fitting, adjoints, phase
      response curves and H functions (checked against XPPAUT's batch
      post-processing and against known answers)
- [x] Poincaré sections (as numerical options)
- [x] Boundary value problems (shooting): `xppe_bvp`
- [x] **Headless AUTO:** equilibria, periodic orbits, two-parameter curves,
      branch switching. Branches and labelled special points (HB, LP, PD,
      TR, BP, UZ) are returned as data
- [x] AUTO: BVPs and homoclinics (`start("bvp")` and `start("homoclinic")`
      are tested against closed-form and Melnikov answers, and
      `start("heteroclinic")` against the bistable front's c = √2 (1/2 − a);
      see `docs/manual/auto.md` for the limits)
- [x] Shared library build with an exported, versioned C API
- [x] A command-line tool built on the API: `xpplab-batch` (XPPAUT's
      `-silent`, and the app's commands with AUTO); `xppaut-headless` stays
      XPPAUT's own `main` for the golden tests

### M2 Python package `xpplab`
- [x] `ctypes` bindings to the shared library (no Python C-API dependency)
- [x] `xs.load("lecar.ode")`, `m.run()` returning NumPy arrays or pandas
      DataFrames, `m.equilibrium()`, `m.auto.equilibria()`, `m.auto.continue_from()`
- [x] Bifurcation diagrams in matplotlib: stable branches solid, unstable
      dashed, special points labelled
- [x] Jupyter: interactive parameter sliders (`Model.interact`)
- [x] Jupyter: rich display (`_repr_html_`) for models, runs, equilibria and
      AUTO diagrams
- [x] Wheels: py3-none wheels via scikit-build-core (Windows wheel built and
      tested locally); cibuildwheel for all platforms in CI
- [x] Publish on PyPI (`pip install xpplab`, from 0.1.1)
- [x] Documentation site with a tutorial and a gallery (`mkdocs.yml`; built by
      the docs workflow; field tutorials are in M5)

### M3 Desktop app, shell: done
- [x] SDL3 + Dear ImGui (docking) + ImPlot, driven from C
- [x] MATLAB-style layout: model browser, workspace (parameters, initial
      conditions, numerics, sets), `.ode` editor with errors, plot tabs,
      command window, help browser
- [x] Syntax highlighting in the editor (parameters and variables too)
- [x] Open, edit and run a model; time series and phase plane; parameter
      sliders with live re-integration
- [x] Portable Windows zip, tested on a clean PATH
- [x] First public release (0.1.0, on GitHub and PyPI)

### M4 Desktop app, full XPPAUT parity
Done:
- [x] Initial conds (Go, Last, Mouse), Continue, Nullclines, Dir field,
      Window/zoom (mouse), Numerics (all methods and options, Poincare
      maps), Parameters, Erase, Sing pts (with stability), invariant
      manifolds of saddles, Xi vs t, phase plane, Data browser, array plots,
      freeze (keep) curves, sets
- [x] AUTO window: interactive diagram, grab and continue, two-parameter
      continuation, point labels explained
- [x] Classic XPP hotkeys
- [x] Export: PNG (as shown) and SVG (vector) figures; CSV data

- [x] Animator (`.ani` files), evaluated by XPPAUT's own animator code;
      comets, text, permanent and transient objects
- [x] 3D view with XPPAUT's theta/phi rotation and the model's 3D options
- [x] Boundary value problems (Bndryval, shooting) and Range (Initial conds
      > Range: parameters or initial values, "use old ICs", max/min and
      Liapunov modes), checked against XPPAUT's batch range
- [x] Curve fitting, spectra and histograms, correlations, Liapunov
      exponents, adjoints, phase response curves, H functions

- [x] Nullclines and grab points in animations
- [x] Several plots in one figure, with insets (the Figure window, `figure`)
- [x] Text, Make window, Graphic stuff (free labels and arrows: text, arrows and markers on plots, `annotate`)
- [x] PDF, SVG and EPS figures at any size and resolution (the Figure window)
- [x] Command palette (Ctrl+Shift+P: every menu action and command, by name)
- [x] MATLAB `.mat` export (runs, diagrams and tables: `to_mat` and `export FILE.mat`)

### M5 Documentation and examples
- [x] Getting started, tutorial, full `.ode` language reference, numerics
      and AUTO guides, command reference (in the app and on the website)
- [x] Python guide and API reference (mkdocstrings)
- [x] Gallery of the example models with thumbnails (generated at build)
- [x] "Coming from XPPAUT" guide
- [x] Field tutorials, "Learn by example" on the website (neuroscience,
      ecology, chemistry, mechanics); their Python is run by the tests
- [x] "Coming from MATLAB" guide; its Python is run by the tests
- [x] "Coming from AUTO-07p" guide; its Python is run by the tests
- [x] Jupyter notebooks (`notebooks/`: first steps, bifurcations, control;
      run from a clean kernel by the tests)

### M6 Release and community
- [x] Windows portable zip, macOS `.dmg` bundle, Linux tarball (CPack),
      built and tested by the release workflow from a pinned source revision
- [x] Universal macOS app (Apple Silicon and Intel, macOS 11+), checked
      from the mounted `.dmg` in CI and published in v0.2.0
- [ ] macOS notarization and Windows code signing (need developer accounts)
- [x] Windows installer (CPack's NSIS, per user, no administrator rights):
      Start menu entry, optional desktop shortcut, optional **Open with**
      registration, silent install, upgrade and uninstall. The release
      workflow stages the installer alongside the ZIP. Both are in v0.2.0.
- [x] Linux AppImage published in v0.2.0. Tested with FUSE on Ubuntu 22.04
      and with extraction on Ubuntu, Debian, Fedora and Arch Linux.
- [ ] Production authenticated application updates. The experimental Windows
      path stages an authenticated installer, hands off after an explicit
      restart decision, and checks the installed version. Production trust
      requires signing keys and an approved custody policy.
- [x] Publish on GitHub and PyPI
- [ ] Contact Bard Ermentrout; announce on the xppaut-l list, comp-neuro
      and SIAM DS
- [ ] Journal of Open Source Software paper

### M7 Beyond XPPAUT: analysis and control
- [x] Linearise a model at an equilibrium with chosen inputs (the A and B
      matrices), in the C API (`xppe_linearize`), Python (`Model.linearize`)
      and the app (*Run > Linearise*, `linearize`), with the same numbers
- [x] Eigenvalues in the complex plane, with a controllability check
- [x] Pole placement: the feedback gain for the poles asked for, in the C API
      (`xppe_place_poles`), Python (`Linearization.place_poles`) and the app
      (drag the poles in the complex plane, or `poles`); the closed loop
      written and run as an `.ode` model (`closed_loop`, `closedloop`)
- [x] Root locus over a gain (the eigenvalues of A - g B K) or a parameter (along
      the equilibrium), with the crossings of the edge of stability, in the C
      API, Python (`root_locus`) and the app (`locus`)
- [x] Optimal control (LQR): the gain from the Riccati equation (continuous
      or discrete) for the weights Q and R, in the C API (`xppe_lqr`), Python
      (`Linearization.lqr`) and the app (`lqr`)
- [x] Floquet multipliers along a branch of periodic orbits: plotted against the
      parameter or in the complex plane (the Figure window, `xpplab.Figure`)
- [x] Sensitivity of trajectories to parameters (`Model.sensitivity`, by
      variational equations)
- [x] Isochrons and phase reduction. The C API, Python and MCP expose
      asymptotic phase, planar isochrons and a phase model for two weakly
      coupled oscillators. The tutorial and notebook cover these workflows.
      The desktop and batch command windows can measure planar phase
      and plot isochrons of a stored cycle, with exact Python replay.
      The Phase Plane offers direct access to both tools and point picking.
      The native `phase_model` command plots interaction functions,
      classifies phase locks and supports CSV export and Python replay.
      [AUTO cycle preparation](docs/reference/auto-prepare.md) uses a stable
      labelled orbit's state and parameters to sample one uniform period.
      The native [synchronization comparison](docs/reference/phase_compare.md)
      overlays reduced and full-model lags, and exports phase errors and
      amplitudes. The [phase lesson](docs/learn/phase.md) gives weak and strong
      coupling measurements. The [phase_locks command](docs/reference/phase_locks.md)
      classifies isolated locks for signed coupling and frequency differences.
      The phase lesson compares radial clocks, van der Pol and detuned
      FitzHugh–Nagumo pairs. The latter uses an independent four-state
      integration to measure locking, loss of locking and amplitude changes.
      See the [design note](docs/design/isochrons.md).
- [x] Codimension-two bifurcations through AUTO, explained in the manual

### M8 Working with coding agents
- [x] An MCP server and a Claude Code skill (`python -m xpplab.mcp`)
- [x] A coding agent drives the running app while the researcher watches:
      the MCP tools `app_status`, `app_command`, `app_run`

### M10 XPPAUT parity sprint: the features the interface still lacked: done
- [x] Equilibria over a parameter (Sing pts > Range) and every equilibrium
      in a box (Sing pts > Monte Carlo), in the C API, Python and the app
- [x] Save and reload AUTO diagrams (exactly, unlike XPPAUT's 6 digits); import an orbit
- [x] Range over two parameters, on a grid (a colour map) or along a line
- [x] Initial values from a file, a formula, Shift, several clicks
- [x] Freeze and save nullclines
- [x] Kinescope: capture a figure, play the frames, an animated GIF; film
      the Range (XPPAUT's Movie)
- [x] A batch command-line tool (XPPAUT's -silent, with AUTO): `xpplab-batch`
- [x] Ensemble statistics over noisy runs (stocHastic > Compute), equal to XPPAUT's batch @ stoch=1 and 2

### M9 The app and Python together: done
- [x] Each action in the app written in the command window as the Python
      that does the same; File > Save session as Python script
- [x] The saved script repeats the session bit for bit (`tests/replay.py`)
- [x] Exact CSV exports: runs, bifurcation diagrams, Ranges, Analysis results
- [x] A local channel through which Python (a notebook, a script, a coding
      agent) drives the running app: `xpplab.app.connect()`
- [x] A Python console inside the app, its objects listed in the Workspace:
      the command window takes Python, run in a process of its own
- [x] A Python runtime fetched the first time the console is used
      (Install Python in the command window, or `python fetch`), and
      `python install PACKAGE` for more

### M11 Scale and reach
- [ ] A compiled engine for large models. The
      [interpreter and solver benchmarks](docs/development/engine-benchmarks.md)
      provide reproducible profiling and raw numerical comparisons.
      The [compiled-engine design](docs/design/compiled-engine.md) defines
      an isolated batch experiment. It compares diffusion, rational and
      forced oscillator dynamics, reaction–diffusion, advection, user functions
      and a parameter-identification sweep. It checks fallback and fingerprints
      session-local kernels before reuse.
      Public entry points continue to use the interpreter.
- [ ] A model builder that writes the `.ode` file. The desktop Editor,
      public C source handle and Python `ModelBuilder` support existing
      parameter, initial-condition, numeric constant, single-line function
      body and supported expression edits with exact
      source undo and redo.
      The desktop offers five [named templates and a blank draft](docs/reference/new.md).
      Structural insertion, guarded removal and whole-token renaming share
      the same undo history. Removal lists dependent source lines. Parameters
      can be replaced by their declared value in checked expressions and
      removed as a single undoable edit. Renaming
      refuses ambiguous or opaque references. A state's explicit initial
      condition changes with its declaration in the same undo step.
      The [first-model tutorial](docs/learn/first-model.md) demonstrates
      the workflow. See the
      [model-builder design](docs/design/model-builder.md) for later slices.
- [ ] SBML and NeuroML import. The desktop, Python, command-line and MCP
      entry points support fixed-compartment SBML reaction models, including
      model-wide and species-specific conversion factors. See the
      [compatibility matrix and conformance results](docs/design/import.md).
      The experimental NeuroML converter compares `iafCell`, `iafRefCell` and
      the regular-spiking `izhikevich2007Cell` profile against jLEMS, including
      refractory intervals, recovery current and spike times. General NeuroML
      import remains open.
- [ ] XPP Lab in the browser, with nothing to install. The
      [browser laboratory](docs/lab/index.md) runs bundled models in a worker
      and exports `.ode` and CSV files. The [first-model lesson](docs/learn/first-model.md)
      opens its logistic growth experiment directly in the lab.
      The WebAssembly probe matches
      the native Morris–Lecar stored values bit for bit.
      The Node harness matched eleven representative cases across methods,
      a delay system, an external table and invalid input. Local source
      import supports scalar ODEs and discrete maps. The lab includes a Hénon
      map and can plot and export up to 8,000 iterations. The full corpus recorded
      17 numerical differences. The [bifurcation laboratory](docs/lab/continuation.md)
      qualifies five bundled continuation examples. User-model continuation
      and the numerical differences have separate checks under M14 and M12.
      The [browser design](docs/design/browser.md) records the next checks.
- [x] An index of toolboxes that install with pip and appear in the app.
      The experimental Python toolbox contract supports explicit activation,
      typed inputs and version-pinned table replay. The desktop discovers
      installed trajectory analyses, runs them in a cancellable worker and
      plots or exports their results. See the [toolbox design](docs/design/toolboxes.md)
      and [workflow](docs/reference/toolbox.md). The documentation build ships
      the source-reviewed index and its entry review and removal procedure.
