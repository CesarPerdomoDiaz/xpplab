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
Early Windows Emscripten 3.1.74 and 4.0.20 builds encountered compiler
crashes. The current Ninja build also runs on Windows with Emscripten
4.0.20.

The stateful seed replay check runs against the qualification module.
It uses direct modular multiplication, the shuffle table and the paired
polar transform to predict uniform, normal and Wiener samples independently.
It compares uninterrupted runs with odd-length runs that leave a spare
Gaussian. Explicit reseeding through the C API or a named set must
discard that spare. Invalid seeds must leave the sequence intact. A model
parameter or initial condition named `seed` must keep its usual meaning.

```sh
node tools/wasm_probe/check_seed_replay.mjs build/web/engine_probe.mjs
```

This separate Node check uses only trusted fixtures. It adds no exports
to either public laboratory worker.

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

The `probe_auto` dispatch option and relevant pull requests run the
Morris–Lecar `hopf` set in native XPPAUT and in a fresh WebAssembly build.
Each must finish 49 equilibrium points and 2,000 periodic points. The
report retains the original nine-column diagrams, spectra and raw
differences by ordinal, including signs, types and label numbers.

The original Windows and WebAssembly runs first disagreed on stability at
periodic point 225. In a controlled build of the original engine, replacing
just native `tanh` and `cosh` with the SDK's implementations made the first
759 periodic rows identical. Also matching `pow_dd` in AUTO's adaptive mesh
calculation (`eqdf`) made all 2,049 state and spectrum rows identical at
binary64 precision. Last-bit library differences change where the solver
samples the branch. This control used UCRT64 and Emscripten 4.0.20. Both
production builds continue to use their normal math libraries.

There was also a stability error on an individual orbit. The original
Linux row 224 had a transverse multiplier of 0.999837. Reconstructing
that cycle gives 1.001657. The original WebAssembly row 224 was a larger
cycle with a multiplier of about 1.03975. For smooth planar autonomous
cycles the corrected engine integrates the Jacobian trace on the accepted
orbit. Initial points carry an unavailable spectrum. The corresponding
Windows and WebAssembly runs now both classify the resolved inner cycle
at current 0.26 as unstable and the outer cycle as stable.
[Original Linux/Wasm diagrams and spectra](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965359136)

To repeat the comparisons, use the native and WebAssembly `auto_probe`
targets, NumPy, SciPy, Chrome Stable and Playwright's Firefox. Run from
the repository root with an existing `build` directory.

```sh
node tools/wasm_probe/compare_auto.mjs build/native/auto_probe build/web/auto_probe.mjs engine/xppaut/ode/lecar.ode build/auto-qualification.json
python tools/wasm_probe/check_orbit_stability.py build --output build/auto-orbits.json
npm install --prefix build/auto-browsers playwright@1.58.0
build/auto-browsers/node_modules/.bin/playwright install --with-deps firefox
node tools/wasm_probe/check_auto_workers.mjs build/web/auto_probe.mjs engine/xppaut/ode/lecar.ode build build/auto-browsers build/auto-browser-check
```

The independent boundary-value solve compares physical cycles using
current, voltage extrema and period. The fold check uses period to
separate nearby cycles whose currents are nearly identical. Within
3 × 10⁻⁷ of a unit transverse multiplier, the near-Hopf reference leaves
stability unresolved. For those samples, a separate integration at the
recorded current, peak and period checks the divergence integral, return
to the starting state and minimum voltage. Each real browser worker
must reproduce the Node WebAssembly diagram and spectrum
files exactly. An ordinal difference can persist when the two engines
sample different sides of a fold. The probe remains experimental.

## Period doubling and torus bifurcations

Two four-state fixtures exercise the general Floquet solver, starting from
the first Hopf point. Both have a circular primary orbit with $T=2\pi$,
radius $r=\sqrt a$, and phase and radial multipliers $1$ and $e^{-2aT}$.

- In `fixtures/period_doubling.ode` a rotating transverse frame reverses
  after one clock period. Its two multipliers are $-e^{(-0.4\pm r)T}$.
  At `a = 0.16` one crosses −1. The probe switches branches at AUTO's PD
  label and imports the endpoint orbit through XPPAUT. The check compares
  its time series with the predicted half-frequency motion and its
  transverse radius $\sqrt{r-0.4}$.
- In `fixtures/torus.ode` the transverse multipliers are
  $e^{(a-0.2\pm i(\sqrt{2}-1))T}$. At `a = 0.20` they cross the unit
  circle together. Native and WebAssembly time integrations sample the
  same clock section below and above this event. Above it, the secondary
  oscillator settles to the predicted radius and advances by
  $\sqrt{2}-1$ turns on each return.

With the same builds and browser dependencies as above, run:

```sh
for fixture in period_doubling torus; do
  model="tools/wasm_probe/fixtures/$fixture.ode"
  out="build/auto-secondary/$fixture"
  node tools/wasm_probe/compare_auto.mjs build/native/auto_probe build/web/auto_probe.mjs "$model" "$out/auto-qualification.json" "$fixture"
  node tools/wasm_probe/check_auto_workers.mjs build/web/auto_probe.mjs "$model" "$out" build/auto-browsers "$out" "$fixture"
done
python tools/wasm_probe/check_secondary_orbits.py build/auto-secondary \
  --native-cli build/native-cli/cli/xppaut-headless --wasm-cli build/web/xppaut-node.mjs \
  --output build/auto-secondary/validation.json
```

The report records the crossing, the adjacent ordinary samples and the
largest multiplier error on each branch. The browser outputs must match
Node's WebAssembly diagram, spectra and any stored doubled orbit byte for
byte. Each platform's measured spectra are checked separately against the
analytic model. At the bifurcation itself the critical multiplier is
marginal, so the sign check uses the ordinary samples on both sides.
