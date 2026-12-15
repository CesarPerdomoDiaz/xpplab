<p align="center">
  <img src="app/resources/icon.png" width="128" alt="XPP Lab logo">
</p>

<h1 align="center">XPP Lab</h1>

<p align="center">
  <b>XPPAUT, modernized.</b><br>
  The trusted XPPAUT and AUTO engine, now a friendly, native app for Windows,
  macOS and Linux, and a Python package.
</p>

<p align="center"><sub>Called XPP Studio until version 0.1.1.</sub></p>

<p align="center">
  <a href="https://github.com/CesarPerdomoDiaz/xpplab/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/CesarPerdomoDiaz/xpplab?include_prereleases&label=download&color=1d2b53"></a>
  <a href="https://github.com/CesarPerdomoDiaz/xpplab/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/CesarPerdomoDiaz/xpplab/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://cesarperdomodiaz.github.io/xpplab/"><img alt="Documentation" src="https://img.shields.io/badge/docs-online-3b5bdb"></a>
  <img alt="Engine" src="https://img.shields.io/badge/engine-XPPAUT%208.0%20%2B%20AUTO-ffd43b">
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/license-GPL--2.0--or--later-51cf66"></a>
</p>

<p align="center">
  <img src="docs/images/demo.gif" width="900"
       alt="The Morris-Lecar model as the current iapp rises and falls: the parameter slider, the nullclines, the trajectory and the time series all follow at once">
  <br><sub>The Morris-Lecar neuron as the injected current <i>iapp</i> rises and
  falls. Everything follows at once, with no re-running or restarting: the
  nullclines move, the rest state gives way to repetitive firing, and back.</sub>
</p>

[Explore XPP Lab on YouTube](https://www.youtube.com/channel/UCnzxBLkkjnatAy6deQ9wr2Q)
for visual explanations of dynamical systems, applied mathematics and physics.
Try the [Lorenz experiment](docs/learn/lorenz.md) alongside the equations.

## Download

| Your computer | Download | Then |
|---|---|---|
| **Windows** 10 or 11, 64-bit | [Installer](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Windows-x64.exe) or [portable ZIP](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Windows-x64.zip) | Run the installer, or unzip the archive and run `xpplab.exe` |
| **macOS** 11 or later, Apple silicon or Intel | [XPPLab-macOS.dmg](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-macOS.dmg) | Open it and drag the app to *Applications* |
| **Linux**, x86-64 | [AppImage](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Linux-x86_64.AppImage) or [tarball](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Linux-x86_64.tar.gz) | Open the executable AppImage, or unpack the tarball and run `xpplab` |
| **Python** 3.9 or later | `pip install xpplab` | `import xpplab` |

Nothing else is needed: no X server, no compiler, no Terminal. The apps are
not yet signed with a paid certificate, so the first time Windows or macOS
asks you to confirm that you want to open them;
[the install guide](docs/install.md) shows how, and how to check a download.
Every release, with its notes and checksums, is on the
[releases page](https://github.com/CesarPerdomoDiaz/xpplab/releases).

**First steps:** the Morris-Lecar model opens. Press **Run**, open the
**Phase Plane** tab, tick **Nullclines** and drag the `iapp` slider. Then
press **F1** for the manual and its tutorial.

---

## If you know XPPAUT, you already know XPP Lab

XPP Lab runs **XPPAUT 8.0's own numerical code**: the same
`.ode` files, the same fifteen integrators, the same AUTO with its HB, LP,
BP, PD and TR labels in the same colours. Even the two-key commands still
work: `I G` integrates, `N N` draws nullclines, `S G` finds an equilibrium.

Everything around the engine is new:

| You want to... | Classic XPPAUT | XPP Lab |
|---|---|---|
| Install it on Windows | Install an X server (Xming), Cygwin DLLs, batch files | Unzip and double-click |
| Run it on a Mac | XQuartz, then Gatekeeper workarounds in the terminal | A native app for Apple Silicon and Intel |
| Change a parameter | Open the Parameters window, type, re-run | Drag its slider; the solution updates live |
| Fix a typo in a model | "Illegal syntax", and XPPAUT exits | The editor points at the line and explains |
| Read a model file | Plain text, any editor | Syntax colouring that knows your parameters and variables |
| Follow a bifurcation | AUTO window, nested dialogs, Grab with the mouse | One panel: a table of special points and the continuations that make sense from each |
| Get a phase response curve | Find the period, integrate exactly one cycle, then *Averaging > New adjoint* | Press *Compute*: the cycle, its period and the adjoint are found for you |
| Look at spectra and statistics | One *stocHastic* dialog at a time; the result replaces your data | An Analysis window with every tool beside its plot; your run stays as it was |
| Watch a model move | The Viewer, if your X server cooperates | The Animator plays the model's `.ani` file; the 3D view turns with the mouse |
| Make a figure for a paper | PostScript, then replot elsewhere | PNG as shown, or a vector SVG, in one click |
| Automate an analysis | Batch mode only (no AUTO) | A command window, `xpplab-batch` for scripts and jobs, and Python with AUTO included; every action is shown as Python, and a session saves as a script |
| Learn it | A book and old web pages | A built-in manual with live examples, and tooltips everywhere |

## Made for teaching

Learning XPPAUT and AUTO has always meant fighting the interface before
the mathematics. XPP Lab removes that first wall:

- **Nothing to install** on Windows. The first start opens a classic model
  (Morris-Lecar) so there is something to explore at once.
- **A guided tutorial inside the app.** Its links open the models and run the
  steps ("draw the nullclines", "find the equilibrium") as you read.
- **Every setting explains itself.** Hover over DS, NTST or Par max in the
  bifurcation panel to see what it does and when to change it.
- **Plain words.** Special points read "Hopf bifurcation" or "fold of limit
  cycles", and from each point you choose an action such as "Periodic orbits
  from this Hopf point".
- **Simulation and continuation side by side.** A parameter sweep (XPPAUT's
  *Range*) drops brute-force simulation results right onto AUTO's
  diagram, so students can see that the stable branches are what the
  system actually does.
- **Twenty classics ready to run**: the Lorenz attractor, Chua's circuit,
  the van der Pol oscillator, predator and prey, the heat equation and more,
  each with its figure in the
  [gallery](https://cesarperdomodiaz.github.io/xpplab/gallery/), and each
  checked against a known answer.
- **More than 150 of XPPAUT's own example models** from neuroscience,
  ecology, chemistry and mechanics, each with its description.

## A look around

<table>
  <tr>
    <td><img src="docs/images/phase-plane.gif" alt="Trajectories started one after another fill in the phase portrait of the Duffing oscillator; then the saddle, its stable and unstable manifolds, and the flow"></td>
    <td><img src="docs/images/bifurcation.gif" alt="AUTO in the Morris-Lecar model: the steady states and their Hopf points, then the branch of periodic orbits, dark theme"></td>
  </tr>
  <tr>
    <td align="center"><sub>Phase plane: start trajectories anywhere, then find the saddle and its manifolds</sub></td>
    <td align="center"><sub>AUTO: steady states and Hopf points, then the periodic orbits (dark theme)</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/editor.png" alt="The model editor with syntax colouring"></td>
    <td><img src="docs/images/help.png" alt="The built-in tutorial"></td>
  </tr>
  <tr>
    <td align="center"><sub>The editor colours your parameters and variables</sub></td>
    <td align="center"><sub>The built-in manual and tutorial</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/analysis.png" alt="The Analysis window showing the phase response curve of the Morris-Lecar model"></td>
    <td><img src="docs/images/python-analysis.png" alt="Type I and type II phase response curves and a power spectrum from Python"></td>
  </tr>
  <tr>
    <td align="center"><sub>Analysis: phase response curves, spectra, histograms, Liapunov exponents, curve fitting</sub></td>
    <td align="center"><sub>The same tools from Python: <code>m.phase_response()</code>, <code>m.spectrum("V")</code></sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/view3d.gif" alt="The Lorenz attractor turning in the 3D view"></td>
    <td><img src="docs/images/animator.gif" alt="The double pendulum in the Animator"></td>
  </tr>
  <tr>
    <td align="center"><sub>The 3D view: drag to turn it, or let it spin; models' own 3D settings are honoured</sub></td>
    <td align="center"><sub>The Animator plays XPPAUT's <code>.ani</code> files</sub></td>
  </tr>
</table>

## Python

```python
import xpplab as xs

m = xs.load(xs.example("lecar.ode"))  # or the path of any .ode file
m.parameters["iapp"] = 0.1           # parameters are a live dictionary
sol = m.run(total=200)               # NumPy arrays: sol.t, sol["V"]
m.phase_plane("V", "W")              # nullclines, flow, equilibria

m.apply_set("hopf")
d = m.auto.equilibria("iapp")        # AUTO: steady states vs. iapp
orbits = m.auto.continue_from(d.first("HB"), "periodic")
m.auto.diagram.plot("V")             # matplotlib, in XPPAUT's colours

m.parameters["iapp"] = 0.26
prc = m.phase_response()             # one period, the adjoint: the PRC
m.run(total=2000)
m.spectrum("V").plot()               # power spectral density of the run
```

The desktop app writes each action as this kind of code in its command
window, and **File > Save session as Python script** saves a session as a
script that repeats it, number for number.

The wheel includes the compiled engine, so nothing is compiled on your
machine and AUTO works out of the box. Install it with the `pip` line under
[Download](#download), then see the [Python guide](docs/python/quickstart.md).

## Use it with a coding agent

XPP Lab includes an MCP server, so coding agents such as Claude Code,
Codex and Claude Desktop can use it: the agent writes the `.ode` file, has
it checked (errors come with line numbers), simulates it, runs AUTO from the
rest state to the limit cycles, and looks at the figures. Every result
includes the Python code that reproduces it.

```bash
pip install "xpplab[mcp]"
claude mcp add xpplab -- python -m xpplab.mcp
```

For Claude Code there is also a plugin, which adds a skill that teaches the
workflow and AUTO's pitfalls:

```
/plugin install xpplab --marketplace CesarPerdomoDiaz/xpplab
```

Codex and Claude Desktop setup, the list of tools and an example session
are in [docs/agents.md](docs/agents.md).

## Same numbers as XPPAUT

The test suite runs every example model that ships with XPPAUT (197 files)
and checks the output **bit for bit** against unmodified XPPAUT 8.0. On
Linux and macOS, CI builds the original XPPAUT with X11 and compares the
two side by side.

CI also runs every model under AddressSanitizer and Valgrind. The few
changes to XPPAUT's code fix the genuine bugs found that way and while
porting it. Each is commented in the source and listed in
[docs/upstream-issues.md](docs/upstream-issues.md). They explain, among
other things, why continuing AUTO from a labelled point never worked on
Windows, why `delmmult` networks coupled to the wrong variable, and why
`mlvolt.ode` now and then gave a different answer.

## Documentation

The manual, the Python guide and the developer notes are online at
**[cesarperdomodiaz.github.io/xpplab](https://cesarperdomodiaz.github.io/xpplab/)**.

- **In the app:** press F1.
- **Installing:** [the install guide](docs/install.md), for each system.
- **Getting started:** [Welcome](docs/manual/welcome.md),
  [tutorial](docs/manual/tutorial.md), and
  [bifurcation analysis with AUTO](docs/manual/auto.md).
- **Reference:** [the .ode file format](docs/manual/odefile.md),
  [numerical methods](docs/manual/numerics.md), and
  [commands and keyboard shortcuts](docs/manual/commands.md).
- **For XPPAUT users:** [Coming from XPPAUT](docs/manual/xppaut.md).
- **Python:** the [Python guide](docs/python/quickstart.md).
- **Coding agents:** the [MCP server and Claude Code plugin](docs/agents.md).
- **How it works:** [architecture](docs/development/architecture.md).
- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md). Some issues are
  worked on by the project's
  [maintainer agent](docs/development/maintainer-agent.md), which takes work
  only from the maintainer and opens pull requests for review.

## Building from source

You need a C compiler and CMake 3.20 or later, plus SDL3 for the app.

**Windows** (MSYS2 UCRT64):

```bash
pacman -S mingw-w64-ucrt-x86_64-{gcc,cmake,ninja,sdl3,python-numpy}
cmake -S . -B build -G Ninja && cmake --build build
ctest --test-dir build
build/app/xpplab.exe
```

**macOS:** run `brew install cmake ninja sdl3`, then the same CMake commands.

**Linux:** install CMake and a C compiler. For the app, either install SDL3
or configure with `-DXPPS_FETCH_SDL3=ON` to build it from source.

**Python:** run `pip install .` from the repository root. On Windows,
XPPAUT's C code needs GCC or Clang, so put MinGW-w64 on `PATH` and set
`CC=gcc` and `CMAKE_GENERATOR=Ninja` first.

**Packages:** `cpack` in the build folder makes the zip, `.dmg` or tarball.

## Help test it

Found a problem, or a model that works in XPPAUT but not here? Please
[open an issue](https://github.com/CesarPerdomoDiaz/xpplab/issues/new/choose).
[Trying XPP Lab](docs/testing.md) has a short list of things to try.

## Credits and licence

XPP Lab is an independent rebuild of **XPPAUT** by G. Bard Ermentrout
and contributors (GPL-2.0-or-later), and is not endorsed by him. It also
contains **AUTO** by E. J. Doedel and collaborators, as translated to C
inside XPPAUT. The interface uses Dear ImGui, ImPlot, cimgui and cimplot
(MIT), SDL (zlib), stb_image_write (MIT) and the Roboto and Cousine fonts
(Apache 2.0); [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) has their
licences.

If XPPAUT's methods help your research, please cite G. B. Ermentrout,
*Simulating, Analyzing, and Animating Dynamical Systems: A Guide to XPPAUT
for Researchers and Students*, SIAM, 2002.

XPP Lab is free software under the GNU General Public License, version 2
or later. See [LICENSE](LICENSE).
