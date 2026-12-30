# Rust Edition browser experiment

The browser loads the Rust model compiler and numerical core into a fresh bounded WebAssembly worker. Source-defined fixed-step methods, explicit Euler, modified Euler, RK4, simultaneous discrete maps and adaptive BS3(2) have separate controls. Auxiliary columns, parameter overrides, phase plots, cobwebs, local equilibria, step refinement and experiment JSON share this execution path. Eligible RK4 models and maps can also run through the existing C worker for a measured comparison. The C worker must be available at `../lab/assets/worker.mjs`, as on the published development site. Standalone Rust workers run independently.

From the `rust` workspace, install the pinned toolchain's WebAssembly standard library and build the module.

```sh
rustup target add wasm32-unknown-unknown
cargo build --locked --release --target wasm32-unknown-unknown -p xpplab-web
python -c "from shutil import copyfile; copyfile('target/wasm32-unknown-unknown/release/xpplab_web.wasm', 'browser/xpplab_web.wasm')"
python -m http.server --bind 127.0.0.1 --directory browser 8765
```

Open [the local experiment](http://127.0.0.1:8765). The controls support up to 16 KiB of UTF-8 source, eight states, 32 parameters, 16 columns including time and 8,000 steps. The core also enforces its computation and storage limits, including the model's `maxstor`. The workspace's default stores 5,000 samples. Increase the model's `@ maxstor` to request more. The module has a 32 MiB linear-memory maximum. The page terminates its worker on cancellation or after ten seconds. An error clears the old result.

## Verify a period-doubling switch

Select **Period doubling** and run the example. The plot starts with
the state having the largest change after one turn. For this model,
`u` reverses after one turn and returns after two. **Inspect the
corrected orbits** shows the critical multipliers, parameter shifts
and opposite-node distances for both grids. The JSON includes every
probe. Set **Parameter overrides** to `sat=-1` for an unstable daughter
or `sat=0` for a neutral family. The latter remains unresolved and
offers no trajectory. A blank verification radius gives the original
single correction without these checks.

After a successful verification, **Use the doubled orbit as a mesh
guess** copies the parameter and exact sample subset, retaining the
other overrides and the original source phase section. The action
uses the largest even divisor of the grid from 16 through 32 that
fits the seed field. It is unavailable when no such mesh fits.
The initial guess uses multiple shooting, a signed step of one tenth
of the amplitude toward the new branch and a minimum gap of half
the smallest measured separation on the fine outer orbit. Review
these choices before running. See the [two model checks and a
comparison with collocation](../qualification/verify-doubling.md).

**En español** selecciona **Period doubling** y elige **Español**.
En **Ver las órbitas corregidas** compara los resultados de las dos
mallas. Con `sat=-1` la órbita doble es inestable. Con `sat=0` el
resultado queda sin resolver. Si se verifica el cambio de rama,
**Usar la órbita doble como aproximación en malla** prepara el
disparo múltiple. Revisa el parámetro, el paso, la sección de fase
y la separación mínima antes de continuar.

## Keep two turns distinct

On an even uniform periodic mesh, set **Minimum half-period gap** to
check the distance between every pair of opposite nodes. **Prepare
restart** copies this setting. The CSV contains the smallest separation
per accepted point and the JSON includes the rejected measurement. See
the [period-doubling example](../qualification/half-period.md).

## Switch equilibrium branches

Select **Equilibrium pitchfork** and run the example. For `x′ = x(a − x²)`,
the positive and negative departures from `x = 0` both increase `a`.
Squares and a dashed line mark the negative arm, while filled circles
and a solid line mark the positive arm. The chart keeps the two paths
separate. On physical axes it also shows the sampled parent and the
crossing. **Inspect the corrected points** gives the signed arm, state,
parameter tangent, local stability and residual at each point. The CSV
preserves the arm sign. The experiment JSON also contains the critical
mode, three scales of nonlinear checks and the outcome on each arm.

The browser accepts up to 12 points per arm including the corrected seed.
Enter one derivative `dx/dp` per state if the initial equilibrium moves
linearly with the parameter. Check the stage and reason if the switch is
unresolved. A failure during continuation can preserve a shorter arm.
The [analytic examples and C AUTO comparison](../qualification/equilibrium-switch.md)
explain what the family labels mean and how to repeat the checks.

**En español** selecciona **Equilibrium pitchfork** y elige **Español**
en el selector de idioma de este análisis. Los cuadrados representan el
lado negativo y los círculos llenos el positivo. El parámetro puede
aumentar en ambos lados. En **Ver los puntos corregidos** consulta la
tangente, la estabilidad y el residuo. Se admiten hasta 12 puntos por lado.
Si el cruce queda sin resolver, descarga el JSON para consultar el detalle.
Cambiar de idioma conserva los valores y el último resultado.

## Periodic orbits and adaptive events

After a successful **Multiple shooting** or **Periodic collocation** solve
with a model parameter, choose **Use orbit as a branch guess** to fill
the node fields for a new solve. Check the parameter and initial state
before running. With supplied collocation nodes the segment defect limit
defaults to 0.001. The [orbit samples guide](../qualification/mesh-seed.md)
shows the data layout and the limits of this screen.

For a full-state branch, choose **Hopf normal form**, then **Periodic
continuation on a corrected mesh**. Run with the defaults and download
the experiment JSON. **Prepare restart** copies the last oriented point
into the restart form. You can also choose **Restart a periodic mesh**
and load the JSON after reopening the original model and its inputs.
Loading the file only fills the checkpoint field. The next run validates
it against the model, resources, parameters and evaluator.

Leave both mesh fields blank for a replay of the saved point and a new
segment. For collocation, try **New intervals** of 32 or an **Anchor
defect target** of 1e-6. Check the change in period and parameter before
combining segments. The anchor target applies at the corrected first
point only. **Segment defect limit** checks every traced point and stops
before accepting a candidate above the limit. **Prepare restart** retains
this limit and suggests a finer mesh when one fits. Review the suggestion
and run to correct the last accepted point. If even the first candidate
fails, keep the input checkpoint. It remains usable for a new attempt.
A segment includes its initial point and allows up to twelve points.
Use at most 64 intervals and a compatible grid of at most 1,024 steps.
The [restart guide](../qualification/mesh-restart.md) explains the
diagnostics, refusal conditions and independent checks.

Enter a **Turn bracket width** such as 1e-6 to correct detected parameter
reversals on the full mesh. A successful result lists the period,
parameter and final bracket width. This geometric test alone gives no
stability classification. Repeat on a finer mesh and check the reported
residuals before interpreting a turning value.

For two-state smooth autonomous models, try **Planar stability grid**
of 512. The solver compares 256 and 512 RK4 steps over the same period
and reports counts of stable, unstable and unresolved points. Each
corrected turn has a separate diagnostic. **Inspect stability by point**
lists individual estimates and reasons for withholding a classification.
If every traced point has a finite log estimate and margin, the plot
and CSV include both columns. The plot initially shows log multiplier
against parameter, with open circles for unresolved points. A dashed
line marks zero when estimates straddle it. Inspect the exported JSON
for both grids, the resolution margin and individual reasons. The
[planar guide](../qualification/mesh-stability.md) explains the limits.
Choose a fine grid up to 1,024, divisible by twice the interval count
and with at least four steps per interval.

Select **Hopf normal form** to correct a period guess with phase-fixed RK4 shooting. The phase plane opens with the two state axes selected. The experiment JSON records source hashes, period, residual, monodromy, Floquet multipliers and the neutral index. Select **Periodic orbit continuation** to follow the sustained oscillation in a parameter. Its plot can show period or state extrema against the parameter. The worker allows 32 to 1024 shooting intervals and up to 64 periodic branch points. The existing worker deadline and cancellation controls apply.

For a source-defined crossing or reset, **Dormand–Prince 5(4)** produces adaptive integration diagnostics including the event count. A terminal event exports its retained prefix and achieved time. Under **Events, random seed and local resources**, select **Historical XPPAUT 8.0 RK4** for a qualified directed nonterminal event model. The JSON reports `xppaut8_secant` and reset count. Refined runs identify `rk4_refined` or `dopri5_dense`. All three conventions preserve the chosen integrator's identity. Browser runs always enforce the bounded observation capacity.

## Cycle III experiments

Select **Equilibrium fold** to follow a three-state equilibrium curve and inspect its localized turning point. In continuation mode the signed step is arclength and the browser allows up to 128 steps. The experiment JSON records states, tangents and spectral candidates. The ordinary trajectory controls also accept Dormand–Prince 5(4), model-file events and compatible stochastic or delay sources. The resource picker supplies up to eight named UTF-8 files of 16 KiB each to that worker. The engine records the hashes of dependencies it used. For shared RK4 or map comparisons, both engines must report compatible requested and achieved endpoints and termination status.

## Verification

```sh
node browser/smoke.mjs target/wasm32-unknown-unknown/release/xpplab_web.wasm
node browser/acceptance.mjs target/wasm32-unknown-unknown/release/xpplab_web.wasm
```

The smoke check runs the compiled module in Node and verifies the analytic logistic solution, RK4 diagnostics, memory ceiling, input validation and reuse after failure. The browser check serves the actual page over loopback and drives it with Playwright, including editing the model, reading its complete CSV, cancelling a run and submitting unsupported syntax. Use the repository's Playwright 1.58.0 acceptance environment or set `PLAYWRIGHT_MODULE` to an installed Playwright module. Set `BROWSER_EXECUTABLE` for a specific Chromium binary or `BROWSER_ENGINE=firefox` for Playwright Firefox.

Pass the existing C lab's built `lab/assets` directory as the second argument to the browser check to compare both workers at every sample of two logistic runs. The test requires all C output cells to match the Rust output rounded to the C storage precision. For separate build and source directories, pass the directory containing `lab_engine.mjs` and `lab_engine.wasm` as the second argument and `docs/lab/assets` as the third. The same test server checks and serves the production worker and its dependencies in both layouts.

Set `BROWSER_BENCH_TRIALS=15` to time each worker after the numerical comparisons. This measures a full worker request from creation to receipt of the trajectory, including module loading, parsing, integration and output preparation. Rust returns CSV and C returns typed arrays.

## Cycle I Windows browser measurements

Chrome 158.0.8127.89 ran the first-model lesson at step 0.01 to time 2 on Windows build 26300, AMD Ryzen 7 8840HS, 16 logical processors and 15.3 GiB usable RAM. The C module was the retained first-model browser acceptance build (952,310 bytes, SHA-256 `b7ec09f34cf2653b762087c07eac6e7c72f7c1c5b40cc4405e8b0ec296c3d3c6`). The binary identifies the tested reference. These measurements cover the logistic lesson and the specified browser.

| Rate | Initial value | Samples | Max Rust error against analytic solution | Max absolute Rust–C cell difference |
|---:|---:|---:|---:|---:|
| 0.5 | 1 | 201 | 3.13e-13 | 5.87e-8 |
| 1.25 | 0.75 | 201 | 3.45e-11 | 1.19e-7 |

All 804 time and state values agreed after rounding to the C trajectory's binary32 storage precision. The largest timestamp error against the requested mesh was 1.56e-15 in Rust. On the first case, a fresh browser context made one request to each engine, followed by 15 requests per engine with alternating order and a new worker each time.

| Worker | First request in fresh context | Warm median | Warm median absolute deviation |
|---|---:|---:|---:|
| Rust | 18.3 ms | 11.8 ms | 0.4 ms |
| C | 36.1 ms | 29.7 ms | 1.4 ms |

Both timings include startup and data transfer. The production C worker loads a broader numerical runtime. Isolating arithmetic throughput would require timing the numerical loop inside each module.
