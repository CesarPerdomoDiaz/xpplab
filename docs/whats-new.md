# What's new

[Check the latest stable release](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest)
to compare versions and download an update. The
[release archive](https://github.com/CesarPerdomoDiaz/xpplab/releases)
has older packages and checksums. Version 0.2.0 is the public release.

## Development after the frozen 0.3.0 candidate

The development engine can compute a full Lyapunov spectrum, inspect a planar
AUTO Hopf coefficient and estimate rightmost delay roots from a supplied
linearization. The browser lab continues supported planar polynomial equilibria
and can restart periodic orbits in the qualified radial family.
[Scientific methods and validation](development/handover.md) ·
[Browser model scope](design/browser.md)

The new convergence exercise measures the error against an exact oscillator
solution and shows how to distinguish a solver stopping time from the last
stored sample. The desktop Models catalog includes contributed Hindmarsh–Rose
and Sel’kov examples. [Convergence laboratory](learn/numerical-convergence.md)
· [Model gallery](gallery/index.md)

## 0.3.0

This is the frozen, unpublished candidate.

**Solver completion and reaction events.** A failed integration reports its
cause and retains the available trajectory prefix. In the targeted frozen
candidate, a Gillespie network starts with zero elapsed event increment and
zero reaction firings. The canonical network's 1,000 later stored rows agree
with the earlier candidate. [Frozen source, checks and packages](https://github.com/CesarPerdomoDiaz/xpplab/blob/1a09863363977b0b5d2658c89dd622d23f5e2b68/docs/development/release-0.3.0-candidate.md)

**Build models in the Editor.** Start with a blank draft or one of five
templates. Add a differential equation, map, parameter, initial value,
auxiliary, fixed expression, integration option or algebraic declaration.
Undo and redo restore the source bytes. The same edits replay in Python.
Remove unreferenced declarations, rename unambiguous definitions and their
references, and edit constants and single-line function bodies.
[Model builder](https://cesarperdomodiaz.github.io/xpplab/reference/builder/)

**Compare synchronization.** Overlay the phase difference predicted by
phase reduction with a full coupled-model trajectory. Export the signed
circular phase error and two optional amplitude traces. The radial-clock
lesson measures how the approximation changes when stronger coupling
alters the orbit. The comparison uses a phase observable supplied by the
full model. Signed coupling and frequency detuning can also be used to
locate and classify isolated phase locks.
[Phase and synchronization](https://cesarperdomodiaz.github.io/xpplab/learn/phase/)

**Import SBML in the desktop app.** The File menu converts supported
Level 3 Version 2 Core reaction models to ordinary `.ode` files, ready to
inspect, edit and run. Install `xpplab[sbml]` in the Python interpreter
selected in the app. The converter preserves the input XML and validates
its supported subset before opening the result. It honors fixed model-wide
and species-specific conversion factors in reaction-driven amount derivatives.
[SBML compatibility](https://cesarperdomodiaz.github.io/xpplab/design/import/)

**Run local models in the browser.** Paste or open a bounded scalar model,
set its parameters and initial conditions, choose plot columns, and export
the ODE or CSV. The logistic-growth lesson opens directly in the lab.
The Hénon preset and local discrete maps support up to 8,000 iterations.
Source stays in the browser. The WebAssembly corpus agreed on output
status and dimensions for all 197 shipped fixtures and matched 170
numerically. Ten produced no output in either engine. Seventeen had
numerical differences that remain under investigation. AUTO runs in the
native packages. [Browser laboratory](https://cesarperdomodiaz.github.io/xpplab/lab/)

**Windows setup.** Uninstall retries transient file locks and reports the
blocking file if it cannot finish. Users can retry without reinstalling.
Production updating is disabled. Install upgrades from the published
packages. Windows offers a per-user installer and portable ZIP. Linux
x86-64 offers an AppImage and tarball. The universal macOS DMG works on
Apple silicon and Intel. Python wheels are available on all three
platforms. [Installation guide](https://cesarperdomodiaz.github.io/xpplab/install/)

**Numerical reference.** The native release checks the existing XPPAUT
8.0 reference suite and exact desktop-to-Python replay. The checksums
and source commit accompany the package artifacts.

## 0.2.0

**Phase analysis.** Python and MCP expose asymptotic phase, planar
isochrons and the phase reduction of two weakly coupled oscillators. The
desktop Analysis window can measure the phase of a point and plot
isochrons against the stored orbit. Its commands can prepare the adjoint
of a known period, export analysis tables and save reproducible Python
sessions. The [phase lesson](https://cesarperdomodiaz.github.io/xpplab/learn/phase/)
includes an interactive radial clock and a tested Jupyter notebook.
Desktop phase locking and graphical cycle selection remain in development.

**Desktop layout.** The toolbar wraps at narrow widths and the Workspace
keeps the selected section when it switches to a menu. Phase Plane
controls wrap or move into **Plot options**. The two nullclines use
different colors and stroke weights, including in SVG export.

**Website.** The searchable gallery retains existing model links. The
homepage points to each platform's installation guide, respects reduced
motion and links to the Morris–Lecar classroom sequence.

**Installation.** A per-user Windows installer can add a desktop shortcut
and register XPP Lab in the **Open with** menu for models. It upgrades the
existing installation in place. The portable ZIP remains available.
On x86-64 Linux, the desktop application also ships as one AppImage file.
Windows setup checks for locked executables and DLLs before copying files
during an upgrade. Help shows the installed version and links to the stable
downloads. Updates are installed manually.

**Reference and Help.**

- Every command of the app has a reference page: every form, worked
  examples with their numbers, each setting, the mathematics, and what to
  do when it fails. `doc NAME` in the command window opens one, as does
  the **?** beside each action and F1 over a button; `xs.doc()` opens it
  from Python.
- The Python package's reference gives every function and method its
  arguments, what it returns, an example with its output, and the command
  it matches. The examples are run by the tests.
- The manual's chapters are short guides that link the reference pages.
  The Help window typesets mathematics, as the website does.
- A glossary, whose terms are explained on hover on every page of the
  site; search finds the reference pages first.

**New in the app and in Python.**

- **The command palette** (Ctrl+Shift+P): find and run any action or
  command by name.
- **Annotations:** text, arrows and markers on the plots and on the
  panels of a figure for a paper.
- **MATLAB files:** `export` writes `.mat` files of runs, diagrams and
  tables, and `to_mat()` does so in Python.
- **A gallery of 21 classic models** (Lorenz, Chua, van der Pol, the heat
  equation, Hodgkin-Huxley, ...), in the app's **Models > Classics** and
  as `xs.example("classics/lorenz")`, and Jupyter notebooks to start
  from.
- **The Animator** draws an animation's nullclines and lets its grab points
  be dragged, as XPPAUT's does.
- **Control design** in the MCP server for coding agents: linearise, place
  poles, LQR, root locus and sensitivity.

**AUTO.**

- A second continuation numbers its labels on from the first, and the
  first run's points can still be continued from.
- `auto load` refuses a diagram saved from another model, naming its
  variables and parameters.
- Switching at a branch point of steady states says why it would only
  retrace the branch, and what to do instead.
- Heteroclinic starts are tested against a known answer.

**Mistakes are reported instead of ignored.**

- `set` refuses a value that is not a number and a name that is no
  parameter, variable or option; commands given a wrong word say so.
- An adjoint from an earlier run is refused.
- Files with names in any alphabet open.

**Fixes.**

- The Liapunov exponent with fixed-step methods such as Adams.
- The engine leaked a file stream on each load of a model, so that a
  session that loaded about 500 models stopped.

## 0.1.3

- **Control design**, in the app (the *Linearise* tool) and in Python,
  with the same numbers in both: pole placement, with the closed loop
  written as a model and run; optimal control (LQR); and the root locus
  over a gain or a parameter, with the values where a pole crosses into or
  out of stability.
- **Figures for papers:** the *Figure* window puts several plots, insets
  and labels with mathematical notation on one page, and exports it as
  PDF, SVG, EPS or PNG at any size. `xpplab.Figure` draws the same figure
  from Python.
- **Many runs and shooting:** a batch of starting points with the flag
  that stopped each run, and runs along the eigenvectors of an
  equilibrium. Auxiliary quantities at a state and along a bifurcation
  diagram, and Floquet multipliers along a branch of periodic orbits.
- **Sensitivity** to parameters along a trajectory, from the variational
  equations (`Model.sensitivity`).
- **The Liapunov exponent is fixed.** XPPAUT computes it from the stored
  run, in single precision, so long runs went wrong: Lorenz to t = 1000
  gave 7.6 for an exponent of about 0.9. XPP Lab computes it during the
  integration in double precision; XPPAUT's number is still there as
  `Model.lyapunov(stored=True)`.
- **Learn by example:** a kite on a tether, from its Lagrangian to its
  bifurcations, and the neuron tutorial with the theory behind it. A
  *Coming from MATLAB* guide.

## 0.1.2

- **The app and Python together.** Each action in the app appears in the
  command window as the line of Python that does the same, and *File >
  Save session as Python script* saves a script that repeats the session
  exactly. The command window also takes Python, and **Install Python**
  downloads one for XPP Lab on a computer without it.
- **Drive the open app from outside:** `xpplab.app.connect()` in a
  notebook or a script, or a coding agent through the MCP tools.
- **The rest of XPPAUT's interface:** equilibria over a parameter and
  every equilibrium in a box, Range over two parameters, initial values
  from a file or a formula, frozen and saved nullclines, the Kinescope,
  and statistics over many noisy runs. `xpplab-batch` is XPPAUT's
  `-silent` mode, and also runs the app's commands without a window.
- **AUTO:** diagrams save and load exactly, an orbit can be imported, and
  boundary-value and homoclinic starts are tested.
- **Linearise:** the A and B matrices at an equilibrium, the eigenvalues
  in the complex plane, and whether the inputs can steer the system.
- **Plots keep your zoom** until a double-click or *Fit*.
- **Learn by example** on the website: neuroscience, ecology, chemistry
  and mechanics.

## 0.1.1

- **A new name: XPP Lab** (it was XPP Studio). The Python package is
  `xpplab`, the MCP server `xpplab-mcp`, and the app `xpplab`.
- **AUTO no longer leaves a model broken.** After a failed continuation
  XPPAUT left the parameter at AUTO's last trial value, so every later run
  was wrong; the parameters now return to their values after every run.
- **A singular matrix ends only the continuation,** and the points
  computed so far stay.
- **The bifurcation plot** fits its axes to the window AUTO was asked to
  cover.

## 0.1.0

The first release, as XPP Studio: XPPAUT 8.0's engine, giving the same
numbers as XPPAUT, with a desktop app for Windows, macOS and Linux and a
Python package, needing no X server, compiler or terminal. The phase
plane, AUTO without the dialogs, a slider for every parameter, the 3D view
and the Animator, XPPAUT's analysis tools, and an editor whose errors
point at the line.
