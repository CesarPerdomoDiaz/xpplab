# XPPAUT in WebAssembly

This probe compiles the existing headless C engine with Emscripten.
A local test page supplies the bundled Morris–Lecar file to the C API
through Emscripten's in-memory filesystem, integrates the model, and
compares every stored value with native XPPAUT. The browser runs the
same model loader and integrator as the desktop. The reference file
includes the row and column counts and the exact single-precision
stored values in little-endian column order.

Run **WebAssembly engine probe** in GitHub Actions to build the Linux
reference and WebAssembly module and check the result in headless Chrome.
The workflow artifact includes the reference data and the browser result.
The first successful Linux run used Emscripten 4.0.20. It matched all
601 rows and seven columns bit for bit. [Probe run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46273134623)

The probe reuses the existing compatibility header for the C library
names that collide with XPPAUT's string routines. WebAssembly linking
uses LLVM link-time optimization to resolve the legacy tentative global
definitions. Building with ordinary object archives failed at link time.
The Windows Emscripten 3.1.74 and 4.0.20 builds hit compiler crashes
before that linking stage. The native Windows reference did build.

The same workflow builds `xppaut-node`, a Node wrapper around XPPAUT's
existing batch entry point. It copies test fixtures into an in-memory
filesystem and copies back only the requested output. Compare it with
the native executable using `qualify.py`. The default report covers
five bundled models, four methods on an analytic decay model, an
external table and an invalid expression. The eleven cases matched
exit or output status, dimensions and exact parsed numerical values on
Linux. The unchanged `golden.py compare` also matched Morris–Lecar with
unmodified XPPAUT. [Node qualification run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46281492075)

```sh
python tools/wasm_probe/qualify.py --native build/native-cli/cli/xppaut-headless \
  --node build/web/xppaut-node --report build/qualification.json
```

Use `--all` to measure the broader golden corpus. Each report includes
status, dimensions, exact numerical digests and the largest scaled
difference for each case. When digests differ, the trace record contains
the first differing row per column, the two time coordinates and values
in hexadecimal, and the number of rows with changed time coordinates.
The browser smoke test separately checks the raw stored
trajectory bytes. This testing uses trusted local fixtures. The public
lab implements its own worker, cancellation and input limits.

## AUTO comparison

The optional `probe_auto` job runs Morris–Lecar continuation in the native
engine and in Node with a fresh WebAssembly build. It saves both nine-column
diagrams and compares equilibrium and periodic runs separately. The sign of
AUTO's point number gives stability. The report records its first mismatch
independently of branch number, point number, special-point type and label.
It also compares the continuation parameter, norm, voltage extrema and period
at corresponding continuation steps, even when labels differ.

With Windows UCRT64 and Emscripten 4.0.20, both engines computed 49 steady
points and 2,000 periodic points. The steady-point metadata agreed. At periodic
point 225, both found LP label 17 near current 0.26245344, but native marked it
unstable and WebAssembly marked it stable. The two stored real Floquet
multipliers were 1.00000059 and 1.00000095 on native, and 0.999999982
and 0.999999981 on WebAssembly. Both orbits lie close to the unit-multiplier
boundary. The type and label first differed at
point 346. Stability differed at 594 step indices. By then the adaptive paths
can have different spacing. Pointwise differences alone cannot establish
different orbit families. Refine the step and mesh on matched orbits near
the first disagreement before exposing browser
continuation. The experimental target is separate from the public lab.

The Linux comparison first differed in stability at periodic point 224.
The native multiplier magnitudes were 0.999956 and 0.999837, versus
1.000002 and 1.039747 in WebAssembly. Their currents already differed
by 0.0002363. Comparing these two adaptive points as though the
parameters were identical would overstate what the test establishes.
[Raw diagrams, spectra and comparison](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46948742588)
