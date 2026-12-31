---
hide:
  - navigation
  - toc
title: Home
---

<div class="xl-hero" markdown>

![XPP Lab](images/logo.png){ .xl-logo }

<h1>XPP Lab</h1>

<p class="xl-tagline">Simulate differential equations and explore bifurcations
with XPPAUT and AUTO in your browser, on the desktop or from Python.</p>

<!-- xpplab-paths -->

<nav class="xl-start" aria-label="Browser labs and lessons" markdown>

- [Simulation lab](lab/index.md)
- [Bifurcation lab](lab/continuation.md)
- [Build your first model](learn/first-model.md)
- [Classroom sequence](learn/index.md#classroom-sequence)

</nav>

<link rel="stylesheet" href="learn/files/harvest.css">

[<span><span class="eyebrow">Interactive lesson</span><strong>Will the fish population recover?</strong><span class="steps">Make a prediction, change the quota and discover a fold.</span><span class="go">Explore stability →</span></span>![](learn/files/fold.svg)](learn/explore.md){ .xl-field-guide }

<nav class="xl-experiments" aria-label="More interactive lessons" markdown>

[<span>Phase plane</span>When does a spring stop oscillating? →](learn/damping.md)
[<span>Two attractors</span>Which equilibrium will you reach? →](learn/pitchfork.md)

</nav>

[Video course](learn/video-course.md){ .md-button }
[Download](install.md){ .md-button .md-button--primary }
[Get started in 5 minutes](manual/welcome.md){ .md-button }
[Reference](reference/reference.md){ .md-button }

[Windows](install.md#windows) · [macOS](install.md#macos) ·
[Linux](install.md#linux) · [Python quick start](python/quickstart.md) · [Release notes](whats-new.md)

[Documentation index](documentation-index.md) · [Your first simulation](learn/first-simulation.md)

<!-- xpplab-videos -->

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="images/demo-still.webp">
  <img class="xl-demo" src="images/demo.gif" width="1100" height="620"
       alt="XPP Lab showing the Morris–Lecar model with parameter controls, voltage and recovery time series, and the phase plane.">
</picture>

</div>

## What do you want to do?

<div class="grid cards" markdown>

-   **Simulate a model**

    ---

    Write the equations, press Run, and drag a parameter's slider while the
    solution follows.

    [Tutorial: your first model](manual/tutorial.md)

-   **Understand a phase plane**

    ---

    Nullclines, the flow, equilibria and their manifolds, on a model of a
    neuron.

    [Tutorial: why does a neuron fire?](manual/neuron-tutorial.md)

-   **Compute a bifurcation diagram**

    ---

    Follow steady states and periodic orbits with AUTO, and read the
    special points.

    [Bifurcation analysis with AUTO](manual/auto.md)

-   **Use it from Python**

    ---

    The same engine, AUTO included, in scripts and notebooks:
    `pip install xpplab`.

    [Python quick start](python/quickstart.md)

-   **Start from a classic**

    ---

    The Lorenz attractor, Chua's circuit, the van der Pol oscillator,
    predator and prey, the heat equation: twenty-one familiar systems, ready to
    run. Then worked examples by field, from neurons to a kite.

    [Gallery](gallery/index.md) · [Learn by example](learn/index.md) ·
    [Classroom sequence](learn/index.md#classroom-sequence)

-   **Look something up**

    ---

    A page for each command and action, with worked examples: `doc NAME`
    in the app. Also the `.ode` file format, the numerical methods and the
    Python API.

    [Reference](reference/reference.md)

</div>

## Coming from another tool?

<div class="grid cards" markdown>

-   **XPPAUT**

    ---

    Open an existing `.ode` file in the desktop app and use the familiar
    two-key commands.

    [Coming from XPPAUT](manual/xppaut.md)

-   **MATLAB**

    ---

    A workbench with a command window, a workspace and figures, and `.mat`
    files to take your results back.

    [Coming from MATLAB](manual/matlab.md)

-   **AUTO-07p**

    ---

    The same continuation code, without Fortran or constants files.

    [Coming from AUTO-07p](manual/auto07p.md)

</div>

## Why XPP Lab

- **Bring your own model.** Open XPPAUT `.ode` files directly in the desktop app.
- **Check the numbers.** The native regression suite reproduces 187 trajectory
  outputs from unmodified XPPAUT 8.0 bit for bit. Ten other fixtures produce
  no output. The WebAssembly build has a separate
  [browser trajectory comparison](design/browser.md#full-corpus-on-node).
- **AUTO without the pain.** No Fortran, no build: continuation runs inside
  the app and from Python.
- **Made to be learned.** Tutorials, a full reference, and a
  [gallery](gallery/index.md) of classic models, from the Lorenz attractor
  to the heat equation, each ready to run.

```python
import xpplab as xs

m = xs.load(xs.example("lecar.ode"))  # or the path of any .ode file
sol = m.run(total=200)
d = m.auto.equilibria("iapp")
m.auto.continue_from(d.first("HB"), "periodic")
m.auto.diagram.plot("V")
```

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="images/bifurcation.png">
  <img src="images/bifurcation.gif" loading="lazy"
       alt="AUTO continuation of the Morris–Lecar model, showing steady states, Hopf points and a branch of periodic orbits.">
</picture>
