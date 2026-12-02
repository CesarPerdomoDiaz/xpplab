# Running XPP Lab in the browser

The [browser laboratory](../lab/index.md) implements the bounded worker
for bundled models. The Node wrapper qualifies representative batch
runs, and the Pages build tests the laboratory in Chrome and Firefox.
The full golden-corpus inventory below records the native and WebAssembly
differences. Local models and AUTO have separate acceptance criteria.

## First-model lesson

The [logistic growth lesson](../learn/first-model.md) opens the lab with the
lesson's parameters and starts a two-time-unit RK4 run. The same page
provides the desktop `.ode` file. Chrome and Firefox acceptance tests follow
both links and compare the original and edited trajectories with the exact
logistic solution. In local tests, both browsers matched the native engine
at all 201 stored times in each run, with a maximum population error below
\(1.6\times10^{-7}\) against the exact solution.

On a locally served build under `/xpplab/dev/`, two first visits from the
lesson to the completed run took 0.4–2.8 s in Chrome and 0.52–0.54 s in
Firefox. The browser check prints this timing for each run.
The engine module was 952,310 bytes and its JavaScript loader was 68,077
bytes. With gzip level 9 their sizes were 368,586 and 18,885 bytes,
respectively. Repeat the lesson check against Pages after deployment.

## Full corpus on Node

Emscripten 4.0.20 and the native Linux headless executable ran all 197
shipped golden fixtures and six additional method, table and error
fixtures. Exit status and dimensions agreed in every case. Of the 197
shipped fixtures, 170 produced identical values, ten produced no output
in either runtime, and 17 had numerical differences. The five positive
additional fixtures matched exactly. The additional invalid expression
produced no output in either runtime. The unchanged 11-case gate and
the original XPPAUT Morris–Lecar comparison also passed.
[Full per-model report and timings](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46310634358)

The differing fixtures are `cuplamdif`, `doubpend`, `duck`, `duckx`,
`fr`, `geisel`, `hhred`, `idoubpend`, `itoy`, `nf3`, `r3b`,
`sine-circel`, `toy_ok`, `waterwheel`, `wcring`, and the canonical
`fp` and `sine-circle` fixtures. The reported maximum scaled differences
range from about `6e-14` for `wcring` to `2` for `geisel`.
The largest difference in `cuplamdif` is in a phase column reduced
modulo \(2\pi\), with one value near \(2\pi\) and the other at zero.
That observation identifies a branch-cut difference at that row. The
causes and acceptable bounds of the other discrepancies remain open.

Use the **full_corpus** workflow input or pass `--all --inventory` to
`tools/wasm_probe/qualify.py` for a diagnostic report. The report includes
each executable's elapsed time, including process startup. It does not
measure peak memory. The full inventory does not qualify arbitrary
models for bitwise use, and the native golden gate stays unchanged.

A lesson page can run a small `.ode` model with the existing C engine.
Start with a single lesson and a fixed set of bundled models. Let the
page adjust parameters, plot the trajectory and download the model and
the data. This keeps the initial interface small enough to use alongside
an explanation, on a phone or with a keyboard.

## What the build proves

The Linux Emscripten 4.0.20 build compiles `engine/xppaut`,
`engine/platform` and `engine/api`. The existing null Xlib layer
satisfies XPPAUT's display calls. A small C entry point loads and runs
Morris–Lecar through the public C API. Headless Chrome matched all 601
rows and seven columns of the native Linux run bit for bit. The release
mode probe module was 951,227 bytes uncompressed and its JavaScript
loader was 69,285 bytes. These are the probe's sizes, before adding an
interface or more fixtures. [Probe source and build instructions](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/tools/wasm_probe) ·
[Verified run and artifacts](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46273406599)

LLVM link-time optimization resolves the legacy tentative definitions
in this build. The Windows Emscripten builds tried so far hit frontend
compiler crashes, so use Linux for the reproducible browser build. The
engine source includes the C translation of AUTO and its file handling.
The browser test only exercises integration, and AUTO continuation and
its scratch files would require a separate test.

## Front end and hosting

| Option | Fit for the first lesson |
| --- | --- |
| Compile SDL3, ImGui and ImPlot | Reuses desktop controls and plots. A browser build would also have to adapt the event loop, graphics, file dialogs, font assets and the Python console. Its download size and keyboard behavior need separate measurements. |
| Use HTML controls and call the C API from a web worker | Keeps the article and controls accessible together. The worker can load the existing module and return a trajectory array. We would maintain a small plot and parameter form for this lesson. |

Use HTML and a dedicated worker for the first lesson. Keep integration
single-threaded inside the worker and terminate the worker to cancel a
run. Use a fresh worker after cancellation. WebAssembly pthreads need
cross-origin isolation, which this design avoids. Package the pinned
module, loader and lesson files together in the regular GitHub Pages
build so the page can use same-origin URLs. Check file types and sizes
against the deployed site before linking it publicly. [Emscripten pthread constraints](https://emscripten.org/docs/porting/pthreads.html)

Put bundled models into Emscripten's in-memory filesystem. Read and
write only within that filesystem, with downloads handed back to the
page. Defer local file imports, includes from user files, native file
dialogs, AUTO and the Python console until their separate workflows
have tests. Include limits for model size, trajectory length and run
time before accepting arbitrary model text. [Emscripten filesystems](https://emscripten.org/docs/porting/files/file_systems_overview.html)

## Development order

1. Add a Node wrapper that accepts the headless command's model and
   output arguments. Give it an isolated virtual working directory and
   the fixture's supporting files. Use `golden.py compare` against the
   unmodified native XPPAUT executable where it runs the same command.
   First test a single explicit ODE and Morris–Lecar, then add the full
   fixture set, matching exit status, output shape and values with
   `--rtol 0`. Record the reason for each unsupported fixture and keep
   the native regression count unchanged. Keep the browser binary
   comparison as a separate smoke test of the actual page runtime.
2. Add the worker, runtime limits and cancellation to a local lesson
   prototype. Exercise parameter changes, invalid values, downloading
   a CSV and restarting the worker after an interrupted run. Compare
   the exported data with the native API for the same settings.
3. Package the module for the static site and add an optional run
   button to one lesson. Record raw and compressed download sizes and
   timings, check the actual deployed lesson in multiple browsers, and
   keep the desktop model link available from the same page.
