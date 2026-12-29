# Keeping the two turns of a doubled cycle distinct

A mesh can have a small closure residual and satisfy its interpolation
defect limit even when its two turns nearly coincide. For a known
two-turn family, use an optional lower bound on the distance between
opposite nodes. The first point below that bound stays out of the
branch, the table and the checkpoint. Its measured distances remain in
the report. C remains the default engine.

[Guía en español](#guía-en-español)

## A reproducible loss of separation

Run this example at the repository root with the experimental Rust
backend. The [four-state model](../../tools/wasm_probe/fixtures/period_doubling.ode)
has a parent of period $2\pi$ at $a=0.16$. For the exact daughter,
$x+iy=(0.4+A^2)e^{it}$ and $u+iv=Ae^{it/2}$. The state after $2\pi$
differs by $2A$ in Euclidean distance. The period is $4\pi$.

```python
import math
import xpplab

with xpplab.load("tools/wasm_probe/fixtures/period_doubling.ode", backend="rust") as m:
    m.set(a=.16, x=.4)
    A = .00025
    d = m.switch_period_doubling("a", math.tau, A, grid=512, tol=1e-12)
    m.set(a=d["orbit_parameter"], **dict(zip(m.variables, d["state"])))
    for n in (32, 64):
        result = m.periodic_mesh_branch(
            "a", d["period"], -A/5, 8, grid=512, tol=1e-12, segments=n,
            nodes=d["samples"][:-1:512//n], min_half_period_separation=A,
        )
        print(n, result["termination"], len(result["points"]))
        print(result["half_period_guard"]["checks"][-1])
    assert len(result["points"]) == 3
    retry = m.periodic_mesh_branch(
        checkpoint=result["checkpoint"], points=2, min_half_period_separation=A,
    )
    assert retry["termination"] == "half_period_limit"
    assert retry["checkpoint"] == result["checkpoint"]
```

The example deliberately uses the original amplitude corrector to study
small parameter errors. For a new investigation, first
[verify the parent crossing and the daughter scaling](verify-doubling.md).
The two smallest amplitudes here remain unresolved in that check.
The choice of $A$ as the lower bound means that
we want to keep at least half the nominal separation. Choose a physically
meaningful bound for your model. If the branch approaches the parent,
the true separation also tends to zero. A stop alone cannot distinguish
that approach from numerical collapse.

## How to read the result

- Use an even number $m$ of uniform intervals with either multiple
  shooting or collocation. Omit `knots` and redistribution. Explicit
  fractions must equal the stored binary64 values of $i/m$. A time
  offset on a fast orbit can look like a state difference.
- The check uses all distances $\|X_j-X_{j+m/2}\|_2$ for
  $0\le j<m/2$, in the supplied state units. Scale the model first
  if the components use incomparable units. Each record gives the
  phase-section value `at_section`, the `minimum`, the `maximum` and the
  zero-based `minimum_node` in the first half. A minimum equal to the
  requested target passes.
- The [defect guard](mesh-restart.md) runs first. Only its accepted
  candidates reach the separation check. A `half_period_limit` stop
  retains the last valid oriented checkpoint. If the corrected anchor
  fails, there are no accepted points or checkpoint. On restart, repeat
  the desired limits for the new segment. The first check is on the
  corrected mesh after any requested mesh change.
- With `turn_tol`, the same check applies to each final corrected turn.
  Look for `turn_localization.half_period_checks` and
  `unresolved_bracket`. A failing turn is omitted and termination is
  `turn_unresolved`, even when `trace_termination` is `completed`.
- This is a sampled distance check. It cannot certify the fundamental
  period, detect a missed crossing between successive branch points,
  bound errors between nodes or classify a bifurcation.

In the Rust CLI, add `--min-half-period-separation S` to `mesh-branch`.
The Rust API accepts `SegmentGuards` through `continue_mesh_guarded`,
`resume_with_guards` and `resume_from_bytes_with_guards`. In MCP use
`scientific_report` with operation `periodic_mesh_branch` and the same
option names as in Python. In the Rust browser, **Minimum half-period
gap** sets the bound and **Prepare restart** copies it to the next
segment. The CSV has one minimum per accepted point. Save the experiment
JSON to retain rejected measurements.

## Independent checks

Build the release Rust CLI and set `PYTHONPATH=python/src`. Add the
executable suffix on Windows.

```sh
python rust/qualification/half_period.py --cli rust/target/release/xpplab-rs --out half-period.json
cargo test --release --locked --offline --manifest-path rust/Cargo.toml -p xpplab-core --test half_period
```

The [script](half_period.py) uses the returned parameter $a$ and
compares each corrected starting mesh against the exact gap
$2\sqrt{\sqrt a-0.4}$. It also computes every minimum directly from
the unguarded node arrays. The following Windows measurements used
Rust 1.90.0, grid 512, tolerance $10^{-12}$ and eight requested points.
All nine unguarded traces reported completion. Each guarded trace
stopped with `half_period_limit` and kept the indicated prefix.

| Prescribed $A$ | Exact gap at returned $a$ | Initial gap, 32 collocation | Initial gap, 64 collocation | Initial gap, 16 shooting | Accepted points in that order |
|---:|---:|---:|---:|---:|:---|
| 0.005 | 0.01000017 | 0.00998462 | 0.00999993 | 0.01000000 | 3, 3, 3 |
| 0.00025 | 0.00050336 | 0.00016944 | 0.00049983 | 0.00050000 | 0, 3, 3 |
| 0.00004 | 0.00009887 | 0.00000164 | 0.00007997 | 0.00008000 | 0, 3, 3 |

At the smallest amplitude the switch returns $a=0.16000000195520525$.
The 64-interval mesh agrees closely with the nominal gap of 0.00008,
but its error against the true gap at that parameter is **19.1%**.
Refine the original switch as well as the continuation mesh.

The [Rust tests](../crates/core/tests/half_period.rs) separately supply
the analytic daughter at its exact parameter. They also continue ellipses
with semiaxes $2\sqrt{1+a}$ and $\sqrt{1+a}$ alongside $z'=a-z^2$.
The smallest gap occurs a quarter cycle after the section. A bound of
2.0003 admits both endpoints of the bracket but excludes the corrected
turn at $a=0$, where the exact minimum is 2. Both mesh methods keep the
bracket unresolved and the original checkpoint intact.

## Guía en español

En una rama de periodo doble, las dos vueltas pueden llegar a coincidir
aunque el residuo de cierre sea pequeño. Usa una malla uniforme con un
número par de intervalos. Indica en `min_half_period_separation` la
distancia mínima admisible entre cada par de nodos separados por medio
periodo. El cálculo usa la distancia euclídea en las unidades del modelo.

Si aparece `half_period_limit`, revisa la última medición de
`half_period_guard`. Se conservan los puntos válidos y el último punto
de reinicio verificado. Si falla el punto inicial, la rama queda vacía.
Repite el límite al reanudar. Un extremo corregido que incumple el
límite queda sin resolver con `turn_unresolved`.

El ejemplo muestra que una malla de 64 intervalos puede superar la
prueba y aun así tener un error del 19,1 % en la separación al parámetro
calculado. Refina también el cálculo de la órbita de partida. La prueba
por sí sola no determina el periodo fundamental ni la estabilidad.
[Comprueba también el cruce y la nueva rama](verify-doubling.md#guía-en-español).
