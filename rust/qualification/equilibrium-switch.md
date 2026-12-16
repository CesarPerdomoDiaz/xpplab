# Follow both daughter branches at a simple equilibrium crossing

[Guía en español](#guía-en-español)

The experimental Rust command tests a proposed equilibrium family, then
follows two signed departures from it. C remains the default. Use this on
a smooth autonomous ODE with one to eight state variables when you know
an **affine** parent equilibrium. General branch switching, periodic branch
points, folds, multiple critical modes and curved parent families remain
outside this operation.

## Start with a pitchfork

Use the development build and run these commands from the repository root.
The model `x' = x(a − x²)` has parent `x = 0` for every `a` and two
daughters `x = ±√a` when `a > 0`.

```sh
(cd rust && cargo build --locked --offline --release -p xpplab-cli -p xpplab-native)
rust/target/release/xpplab-rs switch-equilibrium rust/fixtures/equilibrium-switch.ode \
  --vary a --candidate 0 --radius .01 --amplitude .04 --ds .025 --steps 10 --tol 1e-10
```

Look for `termination="completed"`, `family="pitchfork_like"` and two arms
with `sign=-1` and `sign=1`. Both have `parameter_direction=1`. Both first
corrected points have `a≈0.0016` and one has `x≈−0.04`, the other
`x≈0.04`. At the crossing itself the unit tangents in `(x,a)` order
are `(−1,0)` and `(1,0)`. The sign encodes displacement along the
oriented state kernel relative to the parent. The parameter direction
describes the first displacement in the parameter from the crossing.
It does not set the subsequent tracing direction.

Use the [development Python package and matching library](../python/README.md)
to save the complete evidence and reproduce it on a longer trace.

```python
import json
from pathlib import Path
import xpplab as xs

path = "rust/fixtures/equilibrium-switch.ode"
with xs.load(path, backend="rust") as model:
    result = model.switch_equilibrium("a", 0, points=4)
    if result["termination"] != "completed":
        raise RuntimeError(result["stage"], result["message"])
    Path("switch.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")

with xs.load(path, backend="rust", transport="cli") as model:
    saved = json.loads(Path("switch.json").read_text(encoding="utf-8"))
    longer = model.extend_equilibrium_switch(saved, 6)
    for arm in longer["arms"]:
        first = arm["points"][0]
        print(arm["sign"], arm["parameter_direction"], first["state"],
              first["parameter"], arm["termination"], arm["message"])
```

The Python extension performs **one fresh solve** from the original controls.
It compares the full numerical prefix, metadata, work, kernel, coefficients,
probes, corrected states, spectra and tangents with the saved report. The
transport may change. Repeat any original `at` override and supply the same
source bytes, resources, parameters and evaluator. A changed numerical prefix
raises an error. Reproduction checks consistency. It gives no cryptographic
authentication of the author's identity. A failure during the new suffix
retains its valid prefix. The MCP `scientific_report` tool accepts
`operation="switch_equilibrium"` with `options={"parameter":"a","candidate":0}`
or `operation="extend_equilibrium_switch"` with the decoded `report` and
`additional_points`.

To start a **regular one-arm solve** after the switch, set the parameter and
state to one chosen regular point, pass its complete state-then-parameter
`tangent` to `branch_report`, and use positive `ds`. This solves the
ordinary continuation equations afresh. Its adaptation and special-point
tests are independent of the switch guards. Find possible crossings on a
parent with `branch_report` first if needed. A `real_zero_candidate` by
itself does not establish a bifurcation type.

## Moving parents and numerical checks

The supplied initial state `x0` at parameter `p0` defines
`P(p) = x0 + s (p − p0)`. Set `--parent-slope` to a comma-separated
vector of physical derivatives `s = dx/dp` in state order. Its default
is the zero vector. It is not a unit tangent. For example, a transcritical
crossing of `x' = x(a − x)` can be approached along `x=a`. Its daughter
`x=0` runs in the opposite parameter direction from each signed displacement.

```python
source = "par a=-.4\nx'=x*(a-x)\ninit x=-.4\ndone"
with xs.Model.from_text(source, backend="rust") as model:
    report = model.switch_equilibrium("a", 0, parent_slope=[1])
    assert report["family"] == "transcritical_like"
    assert all(arm["parameter_direction"] == -arm["sign"] for arm in report["arms"])
```

The approach uses a local scalar reduction followed by a bordered corrector.
For background, see [Kuznetsov on switching branches](https://www.ma.imperial.ac.uk/~dturaev/kuznetsov.pdf#page=521)
and [BifurcationKit on simple branch points](https://bifurcationkit.github.io/BifurcationKitDocs.jl/dev/simplebp/).
The empirical checks and thresholds below describe this implementation.

1. Check parent residuals at the anchor, seven points in the proposed
   bracket, each refinement, the probes and all accepted daughter parameters.
   The maximum residual is bounded by the smallest of the requested tolerance,
   `1e−12` and `32 ε max(1, ‖P‖∞)` for binary64 machine epsilon `ε = 2⁻⁵²`.
   Inspect the sampled parent eigenvalues and residuals under `parent.samples`.
2. Require a strictly changing, monotone isolated real eigenvalue with a
   hyperbolic complement and a constant number of unstable complementary
   modes at the checked points. Bisect its zero in the central half of the
   bracket. Test left and right kernels of the automatic state Jacobian,
   residuals, overlap and the eigenvalue slope `α` at half, quarter and
   eighth radius. The right kernel `q` has unit length and a positive largest
   coordinate. The left kernel is normalized to pair to one with `q`.
3. With the parameter fixed at the crossing `p*`, solve
   `F(x,p*) = q g(u)`, `qᵀ (x − P(p*)) = u` for
   `u = ±A/4, ±A/2, ±A`, where `A` is the requested amplitude.
   A bordered derivative solve gives `g′(u)`. Check the quadratic and cubic
   estimates against symmetric secants of `g`. Require consistency within
   10% at all three scales for the leading nonlinear coefficient. A resolved
   quadratic term `β` predicts `p − p* ≈ −β u/α`. A negligible quadratic
   term and resolved cubic term `γ` predict `p − p* ≈ −γ u²/α`.
4. Correct all six probes against the full equations and the displacement
   constraint relative to the moving parent. Require a consistent tangent,
   complementary modes, parameter shift within 15% of prediction and isolated
   mode within 25% of `−k α (p − p*)` for order `k = 1` or `2`.
   Inspect `coefficients`, `probes` and `critical`. The two outer probes
   are the first reported arm points. No arm is published if either side fails.
5. Advance alternately by positive physical pseudo-arclength. Accept only
   regular corrected points with consistent automatic and finite-difference
   Jacobians, unchanged unstable dimension and increasing signed separation
   from the parent. Retry a failed step at most six times by halving `ds`.
   A single failed arm preserves its previous points and the other arm can
   continue. `paired_work` records cumulative charges through completed pairs.
   `work_units` also includes unsuccessful work.

Use finite positive `radius`, `amplitude` and `ds`. Native `points` is 1–128
per arm including the first seed. The tolerance range is `1e−14` to `1e−6`.
The regular corrector uses at most `1e−10`, and the scaled probe corrector
at most `1e−11`. The original 128 million RHS instruction budget covers the
whole operation including both arms, Newton searches, finite differences and
state derivative columns. It measures charged model work, excluding the cost of
linear algebra. Check `stage`, `message`, global `termination` and each arm's
status. Scientific stops include `unresolved`, `partial`, `work_limit` and
`cancelled`. A CLI stop returns nonzero with the evidence on standard output.
Malformed options and excluded dynamics raise errors.

A family label is a numerical observation at sampled scales. An imperfection
or additional crossing below resolution can be missed. Rescale ill-conditioned
equations and repeat with smaller step and amplitude. Non-smooth expressions,
resets, time-dependent fields, unsupported table derivatives and unresolved
or simultaneous critical modes do not qualify. The name `pitchfork_like`
does not assert symmetry or physical stability away from sampled points.

## Reproduce the qualification

Run from the root with a release Rust executable. The first command needs
only Python's standard library. The second requires a matching Python XPP Lab
package and an absolute `XPPLAB_ENGINE` path to the C engine. Use an
absolute `PYTHONPATH` if running from source. Each C call gets a fresh process.

```sh
python rust/qualification/equilibrium_switch.py \
  --cli rust/target/release/xpplab-rs --out switch.json
python rust/qualification/equilibrium_switch.py \
  --cli rust/target/release/xpplab-rs --auto --out switch-auto.json
```

[Measured Windows evidence](equilibrium-switch-windows.json) includes
the model sources, binary hashes, controls, original candidate parameters,
work, coefficient estimates, signed counts, errors and C traversal metadata.
The local Rust build used 1.90.0 and MSVC. The C engine was the API 31
Windows library from integration baseline #357. The engines use different
algorithms, grids and stopping criteria. These observations measure accuracy
against known curves, without a timing or general parity claim.

- **Rust** used the existing `branch-report` candidate from each parent
  direction, then tested amplitudes 0.02, 0.04 and 0.08 with step 0.025,
  tolerance `1e−12` and 18 points per arm. Sixty simple switches produced
  2,160 regular daughter points across ten equations. The largest errors were
  `5.52e−12` in the parameter relation, `2.32e−15` in the secondary state
  and `4.53e−11` in the eigenvalues. All 1,620 stable and 540 unstable
  classifications agreed with the analytical spectra. The largest original
  crossing offset was `1.57e−8`. All 60 re-localized crossings were within
  `1e−13` of zero.
- **C AUTO** used signed `ds = ±0.031`, `dsmax = 0.05`,
  `parmin = −0.6`, `parmax = 0.6`, `nmax = 140` and otherwise the
  baseline defaults. Both signs appeared in all 20 simple runs. Excluding
  the repeated crossings, 830 of 870 points have a numerical spectrum.
  All 830 stability signs agreed. The first regular point on each arm had
  an unavailable spectrum. The largest errors were `3.15e−7` in the
  parameter relation, `1.38e−8` in the second state and `3.15e−7` in
  the available eigenvalues.
- **Independent curves** cover both pitchfork directions, reversed parameter
  orientation, both signs of a transcritical slope, moving parents, a
  nonorthogonal left kernel, a nonlinear range equation and a sine
  nonlinearity. For `x' = x(a − y), y' = −y + x²`, the daughter obeys
  `y = a = x²` and its eigenvalues solve `λ² + λ + 2a = 0`.
  Matching minimizes the largest pairwise spectral distance over both
  possible orderings. For `x' = x(a − sin² x)`, the largest probe
  parameter-ratio errors are 0.001910, 0.000478 and 0.000120 as amplitude
  halves from 0.08. All calculations evaluate each method at its own points.
  AUTO comparisons omit `|x − P(a)| < 1e−5`, which removes the duplicated
  crossing records. Missing measurements remain unclassified.
- **Negative controls** were repeated in both parent directions and at
  all three amplitudes. The switch withheld arms in all 24 trials. The
  quintic `x(a − x⁴)` has genuine daughters but no resolved cubic term.
  C AUTO found the branch in both directions. Its largest discrepancy in
  `a = x⁴` was `9.25e−7`. A touching eigenvalue `x(a² − x²)`, a weak
  crossing `x(a³ − x²)` and a simultaneous double zero produced no C BP.
  The original Rust real-zero test on the weak case located a candidate
  around `0.00020931`. The new nested crossing check refused to switch.

### C tolerance sensitivity and traversal boundaries

Tightening `epss`, `epsu` and `epsl` to `1e−9` with `itmx=20`
and `itnw=12` produced both signs in **nine of ten** selected C runs.
The largest successful parameter-relation error was `7.17e−13`. The
remaining run stopped at a corrector failure on the moving parent
`x=2a` of `x' = (x−2a)(a−(x−2a)²)`. Reducing both step settings and
increasing the point budget did not recover this direction.

| Step divisor | Start at a = −0.4, x = −0.8 | Start at a = 0.4, x = 0.8 |
|---|---|---|
| 1 | MX at −7.840e−8 after 19 points | BP at −8.003e−8, reached parameter maximum after 111 points |
| 2 | MX at −7.904e−8 after 37 points | BP at −7.993e−8, reached parameter maximum after 216 points |
| 4 | MX at −7.942e−8 after 73 points | BP at −7.981e−8, reached parameter maximum after 426 points |

Here the divisor applies to both `ds` and `dsmax`, and multiplies
`nmax`. These data show direction sensitivity. They do not identify
the cause. They give no reason to change the global defaults.

A single C branch number can contain two traversals. In the first
pitchfork run, records 21–43 and 44–66 (zero-based) both have branch
number 2. Record 43 is endpoint 4 with point counter −23, followed by
a new counter 1 and a return to the branch origin. Their separation
in `(a,x)` is 1.01664. Use separate paths at the traversal boundary.
The historical point counters 2 and −2 on the first regular records
carry opposite signs even though both spectra are missing. The evidence
retains these raw counters separately from stability classifications.

## Guía en español

En el motor experimental de Rust, la orden `switch-equilibrium` verifica
una familia afín de equilibrios y sigue los dos lados de una rama nueva.
El motor predeterminado sigue siendo C. El primer ejemplo de esta página
usa `x' = x(a − x²)`. La familia inicial es `x = 0` y los dos lados
nacen en `a = 0`. Ambos avanzan hacia valores positivos de `a`.

El signo `sign` mide el desplazamiento del estado respecto a la familia
inicial. El campo `parameter_direction` indica el sentido de la primera
variación del parámetro. Para una familia móvil, especifica la pendiente
`dx/dp` de cada estado mediante `parent_slope`. En el ejemplo transcrítico
de arriba, la familia inicial es `x = a` y la nueva rama es `x = 0`.

Revisa `termination`, `stage`, `message`, los seis puntos de prueba
en `probes` y el resultado de cada lado en `arms`. Si aparece
`unresolved`, el cálculo no ha confirmado ambos lados. Si aparece
`partial`, conserva los puntos aceptados y revisa el motivo de parada.
La clasificación describe las escalas ensayadas. Repite el cálculo con
menor amplitud y menor paso antes de interpretar una bifurcación sensible.

En Python, `extend_equilibrium_switch` repite el cálculo desde los datos
originales, compara todos los puntos y tangentes guardados y devuelve
la traza ampliada. Usa el mismo modelo, recursos, valores iniciales y
parámetros. La tabla anterior muestra un caso en el que AUTO falla en
un sentido incluso al reducir el paso. La comparación conserva ese
fallo y distingue los espectros ausentes de los puntos estables.
