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

The demonstration covers the Python workflow. The desktop Analysis menu,
worker process and settings integration remain open. The draft index
in `examples/toolboxes/index.json` lists the source example. It is a
review record for developers and has no install or activation behavior.

## Index and development order

Host an optional, reviewed list on GitHub Pages. An entry supplies the
distribution name, repository, documentation, licence, and compatible
toolbox and XPP Lab versions. The app displays the list for discovery.
Installation uses the existing explicit package command.

1. Define and test manifest discovery in the console. Test missing,
   disabled, duplicated and incompatible entries without importing them.
2. Implement activation and a typed table response. Test the small
   excursion package and a package that reports an error.
3. Add the Analysis action, export and session replay. Test clean
   Python runtimes, a saved script and exact CSV reproduction.
4. Publish the static index after documenting review and removal of
   entries. Test that the app still uses installed toolboxes offline.
