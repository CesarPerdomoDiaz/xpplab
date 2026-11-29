---
title: "XPP Lab: reproducible simulation and continuation with the XPPAUT engine"
tags:
  - dynamical systems
  - ordinary differential equations
  - bifurcation analysis
  - numerical continuation
authors:
  - name: César Eduardo Perdomo Díaz
    affiliation: 1
affiliations:
  - name: Affiliation to confirm during maintainer review
    index: 1
date: 29 November 2026
bibliography: paper.bib
---

Draft for maintainer review. Confirm authorship, affiliation, research-use
evidence and the AI disclosure before preparing a submission.

# Summary

XPP Lab is an independent open-source project that makes the XPPAUT 8.0
numerical engine available through a native desktop application, a Python
package and a headless command line [@ermentrout2002; @xpplab020]. It reads
XPPAUT `.ode` models and uses the existing integration and AUTO continuation
routines. Users can investigate trajectories, equilibria, periodic orbits
and bifurcations in the desktop application, then save a Python script that
repeats the analysis. Binary distributions for Windows, Linux and macOS and
Python wheels allow exercises and research scripts to use the same model
and solver on the supported platforms.

# Statement of need

Many published dynamical-system models and teaching exercises are expressed
in the XPPAUT file format. A learner may explore such a model visually,
varying the parameters and inspecting a phase portrait. A subsequent
report or research analysis needs a record of the starting model, solver
settings, continuation actions and exported numerical data. When the
graphical and script-based parts use different implementations, differences
in syntax, defaults and integration methods can obscure a comparison.

XPP Lab supports this transition using the original model file and a
shared numerical engine. The desktop app provides access to the same
models as the Python package. Its command window displays the Python
operations that affect a numerical result, and the session export writes
those operations into a runnable script. The documentation includes
examples for use in the graphical interface and in a notebook. Instructors
can give students one model and use a saved script to reproduce its plots
or compare an observed bifurcation with a continuation result.

# State of the field

The original XPPAUT combines interactive simulation with a connection to
AUTO. Its modeling language covers differential equations, maps, delays
and several forms of boundary-value problems [@ermentrout2002]. AUTO-07P
is a separate continuation and bifurcation package with an extensive
command and file interface [@auto07p]. XPP Lab builds on those projects
and preserves the desktop workflow for existing XPPAUT models while
adding direct Python access and session export.

PyDSTool provides a programmable Python environment with support for
hybrid models and reduction workflows [@clewley2012]. BifurcationKit
provides numerical continuation and bifurcation analysis in Julia
[@bifurcationkit]. MatCont provides MATLAB tools for equilibrium and
periodic-orbit continuation [@matcont2003]. These projects have different
model interfaces and scientific priorities. XPP Lab addresses the use
case in which an existing XPPAUT model must move between exploration,
continuation and an executable record with the same numerical settings.

# Software design

The project separates the XPPAUT sources, the platform embedding layer
and the public C interface. The embedding layer allows the solver to
run without X11 and turns engine output into diagnostics available to
the front ends. The app uses SDL, Dear ImGui and ImPlot for its windows
and plots. Python calls the C interface through `ctypes`. A Python
`Model` opens a private engine instance because XPPAUT maintains solver
and model state in global variables. This allows a script to keep
independent models and parameter sets in the same process.

The headless command line preserves the batch entry point used for the
numerical regression. The desktop and Python front ends share the C
interface for continuation and analysis. A continuation uses the same
AUTO routines as XPPAUT, with the continuation parameter and numerical
options passed through that interface. A saved session records settings
and compound actions in the order they were applied. Continuous
integration runs each saved script and compares its exported numerical
data with the corresponding desktop files. This tests a complete
workflow, including the correspondence between a user action and its
programmatic equivalent.

# Research impact statement

The published 0.2.0 source and distribution records identify the exact
source commit and package checksums [@xpplab020]. For the bundled
example regression, the validation recorded 187 trajectories identical
to unmodified XPPAUT and ten cases that produced no output. The result
applies to the models and configurations exercised by the suite. The
desktop acceptance workflow also opened the Morris–Lecar model from
the public packages and computed a 42-point AUTO diagram. The release
records link the underlying checks so these results can be independently
examined and reproduced.

The educational examples include an analysis of a radial oscillator
whose phase and isochrons have a known solution. The exercise links the
equations, graphical steps and Python analysis so students can compare
a computed phase value with the formula. A lesson on coupled clocks
uses a full nonlinear trajectory alongside a phase prediction. These
examples establish reproducible uses of the software for teaching and
analysis. Evidence of independent research adoption is a separate item
for the maintainer to document before submission.

# AI usage disclosure

OpenAI Codex (GPT-6 family) assisted with implementation, tests,
documentation and drafting this paper. Claude and The Limit Cyclist
also assisted earlier software development. Software claims in this
draft were traced to the reference documentation, executable regression
tests and identified release records. The maintainer will confirm tool
versions where available and review the implementation choices and
manuscript before making an author statement.

# Acknowledgements

We credit Bard Ermentrout for XPPAUT and Eusebius Doedel, Bart Oldeman
and the AUTO contributors for the continuation software. We thank the
contributors who maintain the model examples, tests and documentation.

# References
