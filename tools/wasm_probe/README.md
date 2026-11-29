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

This is a fixed-model test. A browser workbench would still need
additional models and solvers, resource limits for model execution,
and a design for file operations and unsupported platform features.
