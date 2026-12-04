# Proposal for Python toolboxes

A toolbox is a pip-installable distribution with one entry in the
`xpplab.toolbox` group. Its first supported extensions are Python
analysis functions, an Analysis menu action, an equivalent command,
and bundled model examples. Existing C engine routines remain the
source of simulation and continuation data.

## Discovery and activation

The desktop uses the Python runtime that serves its existing console.
After an explicit `python install PACKAGE`, refresh the list of installed
distributions. Discover the entry points using Python distribution
metadata. Read a package-owned JSON manifest before importing Python
code. A manifest declares a stable identifier, the toolbox API version,
compatible XPP Lab versions, typed input fields, result columns and
paths to example models. Duplicate identifiers and incompatible
versions are reported in the list.

The experimental `xpplab._toolboxes` discovery reads
`extra_metadata/xpplab-toolbox.json` inside the distribution's
`.dist-info` directory.
Each manifest declares `api`, `id`, `xpplab_min`, `xpplab_before`,
`inputs` and `columns`. The minimum is inclusive and the upper bound is
exclusive. Input values can describe numbers, integers, booleans and
stored column names. The runner reserves the input names `model` and `self`.
Discovery does not import an entry point. Explicit
activation imports it into the current Python process. Incompatible or
duplicate entries remain visible with diagnostics and refuse activation.

Show the distribution name, version and project URL when enabling a
new toolbox. The user explicitly enables the locally installed package.
Activation runs third-party code with the permissions of the console
process. A separate worker can provide cancellation and protect the
desktop from a crashing toolbox. Security isolation would require a
separate design and threat model.

## Compatibility and results

Version the Python toolbox contract independently of `XPPE_API_VERSION`.
The console reports both versions. The ordinary toolbox interface takes
an `xpplab.Model` and uses its public Python methods. A future extension
that directly calls native APIs also declares the supported C API
revisions. A package that needs an incompatible revision is displayed
with a diagnostic and its commands stay unavailable.

An action returns an `xpplab.Table` with named columns. The desktop
uses its shared analysis-table representation to plot and export those
columns. The saved session records the package version, Python import,
action and typed argument values. Replay uses a pinned toolbox version
and verifies the original CSV against the saved session. Extensions that
depend on external services need an explicit reproducibility contract
before they can add replayable actions.

## Example

The `xpplab-example-toolbox` package in
`examples/toolboxes/trajectory-excursion` registers one analysis. Its
Hatchling configuration ships the JSON manifest as wheel metadata.
[Wheel builder documentation](https://hatch.pypa.io/latest/plugins/builder/wheel/)

Install the example explicitly in a development environment that has this
branch of XPP Lab and Matplotlib. Build the wheel with
`python -m pip wheel --no-deps examples/toolboxes/trajectory-excursion`.
Install the resulting local wheel and run the example's `demo.py` in a
scratch directory. Run the generated `excursion-replay.py` in a new
process to repeat the calculation.

The reference action measures the running maximum minus minimum for a
stored trajectory column. For an oscillator started at unit displacement,
the final excursion is two within `2e-5`. The installed Windows wheel
returned 701 rows, exported a plot and reproduced the CSV byte for byte
in a new process. Discovery read the manifest before importing the module.
The runner validates inputs and the named numerical table. Replay
checks both the XPP Lab and the toolbox distribution versions.

An installed package can declare `"trajectory_only": true` to accept a
snapshot exposing `last_run()`. The desktop discovers those analyses in the
selected console interpreter, displays package versions and compatibility
diagnostics, and activates the chosen action in a cancellable worker. A
completed native table uses the existing Analysis plot and CSV export.
Every activation is explicit. Full-model analyses can use the CLI.

The second reference, **oscillator-returns**, interpolates crossings of an
oriented section and reports the time between returns. Its regression
compares both directions with the analytic period and section times of
`x'' = -4x`, and covers sampled tangencies, exact hits and plateaus.
See the [desktop and CLI workflow](../reference/toolbox.md).

The [reference index](https://cesarperdomodiaz.github.io/xpplab/toolboxes/index.json)
ships with the documentation as a copy of `examples/toolboxes/index.json`.
**Reference packages** opens its manual entry in the app. Each entry names a
specific version, repository, licence, source, documentation and compatible
toolbox and XPP Lab versions.

## Index and development order

### Measuring mechanical damping

`vibration-ringdown` estimates damping from adjacent positive displacement
maxima relative to a supplied equilibrium. Three neighbouring samples locate
each peak by quadratic interpolation in physical time. With peak separation
$T$ and log amplitude ratio $d$, the returned damping ratio is
$d/\sqrt{4\pi^2+d^2}$ and the undamped natural frequency is
$\sqrt{4\pi^2+d^2}/T$ rad/s. These modal interpretations require free,
underdamped single-mode motion and time in seconds. Growing oscillations
give a negative decrement. A noise floor and explicit refusal of unresolved
flat peaks help identify records unsuitable for this calculation.
[Derivation and assumptions](https://ocw.mit.edu/courses/18-03-differential-equations-spring-2010/d48ecf2076cc72288ff8d35c859d7551_MIT18_03S10_chapter_13.pdf)

Install the reviewed source explicitly, then run the bundled damped oscillator.
Its unit mass, unit stiffness and damping coefficient 0.2 give a damping
ratio of 0.1 and natural frequency of 1 rad/s.

```sh
python -m pip install --no-deps ./examples/toolboxes/vibration-ringdown
python -m xpplab.toolbox run vibration-ringdown --model examples/classics/oscillator.ode --arg displacement=X --arg equilibrium=0 --arg minimum_amplitude=0.005 --csv damping.csv --replay damping.py
```

In the desktop, the same explicitly activated toolbox receives the stored
trajectory and runs in a cancellable worker. Passing a separately saved
self-contained model to the CLI opens a fresh engine. That snapshot represents
the declarations and settings in the saved file. Unsaved desktop parameter
edits require a session replay or the actual exported trajectory. A full
model action that mutates its input should run in its own model instance.
Installed toolbox code runs with the user's permissions.

To propose or update an entry, open a software PR changing the source index.
Include a reproducible installation, an analytic or independently verified
result, and a fresh-process replay. Reviewers check those artifacts, the
wheel's manifest, licence, public source and advertised compatibility before
merging. When a listing is broken or withdrawn, open a PR removing its entry
and document the affected version. The next documentation build carries the
change. Local installation and activation are explicit user actions.

1. Define and test manifest discovery in the console. Test missing,
   disabled, duplicated and incompatible entries without importing them.
2. Implement activation and a typed table response. Test the small
   excursion package and a package that reports an error.
3. Add the Analysis action, export and session replay. Test clean
   Python runtimes, a saved script and exact CSV reproduction.
4. The documentation build exports the static index. Future work can add
   third-party entries through the review process and additional native
   adapters for full-model actions.
