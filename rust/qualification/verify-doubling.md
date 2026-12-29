# Verifying a period-doubling switch

A small closure residual can describe a pair of identical turns. Even
two distinct turns can belong to a continuous family at a single
parameter. To investigate a proposed flip, ask the experimental Rust
backend to check both the parent crossing and the scaling of the doubled
orbits. It returns an orbit only after all checks pass. The original
one-grid correction is still available by omitting `verify_radius`.
C remains the default.

[Guía en español](#guía-en-español)

## Locate, switch and restart

Run this example at the repository root with a development build. It
finds the crossing on the parent branch before switching. Each method
uses the current parameter and state from the model. The switch leaves
both intact. Move to the corrected daughter explicitly before starting
a new mesh branch.

```python
import math
import xpplab

with xpplab.load("tools/wasm_probe/fixtures/period_doubling.ode", backend="rust") as m:
    m.set(a=.12, x=math.sqrt(.12))
    parent = m.periodic_branch("a", math.tau, .007, 25, grid=128)
    flip, = parent["special_points"]
    assert parent["termination"] == "completed"
    assert flip["kind"] == "period_doubling" and flip["status"] == "localized"
    p = flip["refined"]
    m.set(a=p["parameter"], **dict(zip(m.variables, p["state"])))
    d = m.switch_period_doubling("a", p["period"], .05,
                                 grid=512, tol=1e-11, verify_radius=.01)
    if d["termination"] != "completed":
        raise RuntimeError(d["stage"], d["message"])
    print(d["family"], d["stability"], d["orbit_parameter"], d["period"])
    m.set(a=d["orbit_parameter"], **dict(zip(m.variables, d["state"])))
    step = math.copysign(.005, d["orbit_parameter"]-p["parameter"])
    prefix = m.periodic_mesh_branch(
        "a", d["period"], step, 4, method="multiple", segments=32,
        grid=512, tol=1e-11, nodes=d["samples"][:-1:16],
        min_half_period_separation=.05,
    )
    assert prefix["termination"] == "completed"
    tail = m.periodic_mesh_branch(checkpoint=prefix["checkpoint"], points=4,
                                  min_half_period_separation=.05)
    assert tail["termination"] == "completed"
    assert tail["points"][0] == prefix["points"][-1]
    print([p["parameter"] for p in prefix["points"] + tail["points"][1:]])
```

Repeat with [the subcritical model](period-doubling-sub.ode). The parent
is the same. The doubled orbit lies on the other side of the crossing and
is unstable. The step sign above follows the initial parameter change.
For both examples the minimum distance between opposite nodes is close
to 0.1 at the first point. The [half-period guard](half-period.md)
rejects a candidate with less than half that separation. Set this
threshold in meaningful state units and repeat it for each restart.

For a parent already located at $a=0.16$, the same verification is
available on the command line.

```sh
xpplab-rs periodic-double tools/wasm_probe/fixtures/period_doubling.ode --param a=.16 --initial x=.4 --period 6.283185307179586 --vary a --amplitude .05 --verify-radius .01 --grid 512 --tol 1e-11
```

In MCP, call `scientific_report` with operation `switch_period_doubling`,
`values={"a":0.16,"x":0.4}` and
`options={"parameter":"a","period":6.283185307179586,"amplitude":0.05,"verify_radius":0.01,"grid":512,"tol":1e-11}`.
The tool saves JSON and produces a Python replay. The native Rust entry
point is [`doubling::switch_verified`](../crates/core/src/analysis/periodic/doubling/verification.rs).
The [browser example](../browser/README.md#verify-a-period-doubling-switch)
also prepares the doubled samples as a mesh guess.

## What the family label means

An isolated transverse multiplier $\lambda$ passing through $-1$ can
create a period-two cycle of the [local return map](https://www.ma.ic.ac.uk/`dturaev/kuznetsov.pdf#page=184).
Write $\delta=p-p_*$ for parameter change from the supplied crossing and
$s$ for $d\lambda/dp$ there. In a scalar [flip normal form](https://www.ma.ic.ac.uk/`dturaev/kuznetsov.pdf#page=140)
the leading terms are $f(z)=(-1+s\delta)z+cz^3$. For opposite points
$z$ and $-z$, solving $f(z)=-z$ gives $cz^2=-s\delta$. Each derivative
is then $-1-2s\delta$ to leading order. Thus the two-return multiplier
$\mu$ satisfies $\log\mu\approx4s\delta$.

The corrector uses a unit flip direction $q$ projected onto the phase
plane and solves for state, period $T_d$ and parameter together. The
displacement constraint is
$A=q^\mathsf{T}(X(0)-X(T_d/2))/2$.
A smooth change of amplitude coordinate changes the limiting ratio
$\delta/A^2$. The prediction for $\log\mu$ still uses the measured
parameter shift.

- `supercritical_like` means $s\delta<0$ and contraction in the flip mode.
- `subcritical_like` means $s\delta>0$ and expansion in that mode.
- `stability` describes the entire transverse spectrum. Adding the
  uncoupled equation $w'=0.12w$ leaves the first family supercritical-like
  while making its orbits unstable.

These are finite-grid consistency tests. They cannot establish uniqueness,
prove nondegeneracy or supply a [periodic normal form coefficient](https://epubs.siam.org/doi/abs/10.1137/040611306).

## Resolution and incomplete results

Use a smooth autonomous ODE with two to eight states. Give a positive
radius $H$ in parameter units. Both half steps must be distinguishable
from the center and outer probes in binary64. The fine daughter grid
$G$ must be divisible by four, from 128 through 8192 steps. In the
browser it is limited to 1024. Use $A>256\tau$ where $\tau$ is the
correction tolerance in $[10^{-14},10^{-3}]$. The innermost correction
then exceeds the original $64\tau$ cutoff.

The following empirical criteria limit the region in which the checks
report a result. The numbers are screens for inconsistency, with no
guaranteed error bound.

1. **Parent.** For daughter grids $G/2$ and $G$, correct the parent with
   half as many RK4 steps at $p_*$ and at $p_*\pm H,p_*\pm H/2$ on the
   same local phase section. The center must supply a single resolved
   real flip eigenvector within $10^{-3}$ of $-1$. Compare the phase
   state with returns at $T/k$ for $k=2,\ldots,8$, then at prime
   divisors above 8 up to one eighth of each parent grid size. A return
   within $10^{-4}$ of the maximum excursion or $64\tau$ in absolute
   distance flags a possible repetition. `shortest_return_ratio` covers
   the first seven probes and `higher_returns` lists each extra probe.
   A finite list cannot certify the fundamental period.
2. **Isolation.** For each orbit, estimate multiplier resolution $R$
   from the largest of 32 times the neutral and tangent transport errors,
   $8\tau$ and $128\epsilon$ times the maximum absolute monodromy entry
   with scale at least one. Require $R<10^{-3}$. Excluding the autonomous
   phase mode, choose the multiplier closest to $-1$ on the parent or
   $+1$ on a daughter. Require distance $d<0.3$ and imaginary part at
   most $10^{-9}$ in magnitude. All other transverse moduli must lie
   farther than $\max(2d,10^{-3},8R)$ from unity. The number of other
   expanding modes must stay fixed.
3. **Crossing.** The fine central multiplier must fall within its
   resolution plus one quarter of the measured grid change from $-1$.
   Let $E$ be the largest parent resolution or multiplier change between
   grids. Both parameter radii must straddle $-1$ by more than $4E$.
   Slopes at both radii on both grids must agree with the fine inner
   slope $s$ to within 12.5%. The projected directions must agree up
   to sign with absolute dot product at least 0.99.
4. **Daughter.** Align the directions and correct at $A,A/2,A/4$ on
   both grids. The maximum state disagreement at common normalized times
   and $64\tau$ must each be below one eighth of the minimum distance
   between opposite nodes on either grid. The periods must agree within
   0.1%. Each daughter period must be within 10% of twice its parent.
5. **Scaling.** Require $|\delta|\le H$ and $|\delta|$ above
   $8\max(\max(E,2\tau/A)/|s|,128\epsilon(1+|p_*|))$ for every
   displacement. Here $\epsilon$ denotes binary64 machine epsilon. The
   factor $2\tau/A$ estimates the residual divided by twice the
   innermost amplitude. Each `parameter_ratio` must agree within 12.5%
   with the ratio for the smallest displacement on the fine grid.
6. **Stability.** The daughter’s critical multiplier must differ from
   unity by more than $\max(R,10^{-6})$. Require resolved orbit
   stability and `multiplier_ratio` $=\log\mu/(4s\delta)$ within 25%
   of one, using the inner slope of that grid. The two grids must
   agree on $\log\mu$ to within 12.5%.

Check `termination` even when the CLI produced valid JSON. An incomplete
verification gives a nonzero CLI exit status and writes its numerical
report to standard output. To request cancellation, add
`--cancel-file PATH` and create the file. On
`unresolved`, `work_limit` or `cancelled`, the top-level orbit fields
are empty or null and `family` is null. The corrected probes in
`verification.grids` are diagnostic evidence only. Inspect `stage`,
`message`, `center_margin`, `minimum_shift` and `waveform_errors`.
Every probe shares one 128-million-instruction analysis budget.
A legal grid can still exhaust this budget. With $G=4096$ on the
saturation model, the shared budget ran out during the daughter probes.
The partial report kept both parent grids and the first coarse daughter.
No orbit was published.

The [Rust controls](../crates/core/tests/verify_doubling.rs) cover a
parameter offset of $10^{-4}$, a neutral linear family, quintic
saturation, a tangential contact, a cubic crossing with zero slope,
repeated and nearly neutral multipliers, repeated traversals and
amplitudes below the numerical resolution. They produce no verified
orbit. Decreasing the radius can improve locality but reduce the
observed crossing. Increasing the grid can improve resolution but use
the available work. If the evidence remains inconclusive, retain the
unresolved result.

## Independent evidence

Build the release Rust CLI and the production C engine from the same
source checkout. Set `PYTHONPATH=python/src`. With NumPy and SciPy
available, run the following at the repository root. Adjust executable
and library suffixes for your platform.

```sh
python -W error rust/qualification/verify_doubling.py --cli rust/target/release/xpplab-rs --engine build/c/engine/libxppe.so --trials 5 --out verify-doubling.json
cargo test --locked --offline --release --manifest-path rust/Cargo.toml -p xpplab-core --test verify_doubling
```

The [qualification script](verify_doubling.py) records source and binary
hashes, grids, solver settings, measured errors and wall times. Omitting
`--engine` skips the C AUTO comparisons. The following Windows run used
Rust 1.90.0, NumPy 2.5.5 and SciPy 1.18.1 with $G=512$, $A=0.05$,
$\tau=10^{-11}$ and $H=0.01$ unless stated otherwise.

### Exact orbits and independent section returns

Let $\sigma=1$ for [cubic saturation](../../tools/wasm_probe/fixtures/period_doubling.ode)
and $\sigma=-1$ for [cubic growth](period-doubling-sub.ode).
On the parent $x+iy=r e^{it}$ with $r=\sqrt a$ and $u=v=0$.
In the frame $u+iv=(P+iQ)e^{it/2}$ the transverse equations reduce to

$$
P'=(r-0.4-\sigma(P^2+Q^2))P,\qquad
Q'=(-r-0.4-\sigma(P^2+Q^2))Q.
$$

The frame reverses after $2\pi$. The critical parent multiplier is
$-\exp(2\pi(r-0.4))$, with derivative $-\pi/0.4$ at $a=0.16$.
At $P=A$, $Q=0$ the daughter satisfies $a=(0.4+\sigma A^2)^2$
and $T_d=4\pi$. Its four Floquet multipliers are $1$,
$\exp(-2aT_d)$, $\exp(-2rT_d)$ and $\exp(-2\sigma A^2T_d)$.

| Quantity | Cubic saturation | Cubic growth |
|---|---:|---:|
| Predicted parameter at $A=0.05$ | 0.16200625 | 0.15800625 |
| Corrected parameter | 0.162006250680 | 0.158006250670 |
| Fine inner parent slope | −7.8545494 | −7.8545494 |
| Fine $\delta/A^2$ from largest to smallest amplitude | 0.802500, 0.800626, 0.800161 | −0.797500, −0.799374, −0.799839 |
| Fine $\log\mu/(4s\delta)$ in that order | 0.996812, 0.999146, 0.999727 | 1.003063, 1.000711, 1.000128 |
| Independent two-return derivative at $A=0.05$ | 0.93910138 | 1.06484779 |
| Orbit stability | Stable | Unstable |

DOP853 independently integrates the physical equations with relative
tolerance $3\cdot10^{-13}$, absolute tolerance $2\cdot10^{-15}$ and
maximum step 0.15. Events locate positive crossings of the ray through
$(x_0,y_0)$, including its small numerical phase offset. The first
return reverses $u$, and the second returns near the initial state.
Centered perturbations of $u$ by $10^{-4}$ and $5\cdot10^{-5}$
give two estimates of the return derivative. Extrapolating in squared
spacing removes the leading finite-difference error. On the ten fine
parent and six fine daughter probes, the largest derivative error
against the exact critical multiplier was $3.99\cdot10^{-8}$ and the
largest section closure error was $1.49\cdot10^{-9}$.

C AUTO independently continued from a labelled Hopf point, located PD
and switched to each doubled family. Both parent parameters were within
$1.2\cdot10^{-13}$ of 0.16. The repeated starting point had unknown
stability. For each family, daughter indices 1, 4 and 8 supplied
amplitudes from 0.012 to 0.0952. Rust used these amplitudes to perform
fresh switches. On the six comparisons the largest parameter discrepancy
was below $7\cdot10^{-10}$, the period discrepancy below
$3.8\cdot10^{-8}$ and the matched spectral discrepancy below
$5.81\cdot10^{-10}$. Stability agreed at all six points.

### Refinement and cost

These are the largest absolute errors over both families. The waveform
error uses all states at every returned time. A work unit is an internal
instruction charge. The timings are median wall times for five launches
of the release CLI including process startup and JSON transfer on a
shared Windows machine. The two values in each timing column correspond
to saturation and growth respectively.

| $G$ | Parameter error | Period error | Waveform error | Verified work | One correction, ms | Verification, ms |
|---:|---:|---:|---:|---:|---:|---:|
| 256 | 1.21 × 10⁻⁸ | 6.08 × 10⁻⁷ | 2.45 × 10⁻⁷ | 15,052,160 | 75.9 / 55.5 | 201.5 / 211.4 |
| 512 | 6.81 × 10⁻¹⁰ | 3.80 × 10⁻⁸ | 1.54 × 10⁻⁸ | 30,076,944 | 121.9 / 112.9 | 358.7 / 374.1 |
| 1024 | 4.04 × 10⁻¹¹ | 2.38 × 10⁻⁹ | 9.58 × 10⁻¹⁰ | 60,158,528 | 238.0 / 152.8 | 958.2 / 538.0 |

### Restart and a failed waveform target

For both models the localized parent was at $a=0.16000000067468$.
Each four-point prefix plus four-point restart, counting the common
anchor once, matched all seven uninterrupted points and the final
checkpoint exactly. At every mesh point the script compares against
the analytic orbit at the **returned** parameter, aligned to the
initial phase.

| Method | Largest period error | Largest gap error | Largest node error | Meets $5\cdot10^{-8}$ node target |
|---|---:|---:|---:|---|
| 32 shooting segments | 3.80 × 10⁻⁸ | 1.70 × 10⁻⁸ | 8.46 × 10⁻⁹ | Yes |
| 64 collocation intervals | 2.59 × 10⁻⁵ | 4.10 × 10⁻⁸ | 1.05 × 10⁻⁶ | **No** |
| Fresh shooting from each collocation mesh | 3.81 × 10⁻⁸ | — | 8.40 × 10⁻⁹ | Yes |

The collocation case passes its defect and separation checks but misses
the waveform target on all 14 points. The radial bias follows from the
[Hermite–Simpson midpoint](../crates/core/src/analysis/periodic/collocation.rs).
Write $h=4\pi/64$ and place adjacent circular nodes symmetrically at
angles $\pm h/2$ with radius $R$. To leading order the midpoint radius
divided by $R$ is $\cos(h/2)+(h/4)\sin(h/2)=1-h^4/384+O(h^6)$.
The midpoint carries two thirds of the radial balance. Expanding
$a-|x+iy|^2$ in that balance gives $R\approx\sqrt a(1+h^4/576)$.
The largest discrepancy from this prediction was $5.03\cdot10^{-9}$.

To recover the target, the script takes every second node and makes
a fresh 32-segment multiple-shooting correction at the same parameter
with grid 512. It evaluates all 64 original phases and preserves the
raw collocation errors alongside the corrected ones. This result is
specific to the two test families. Multiple shooting also costs more
here, about 21.4 million work units for the seven-point trace compared
with 3.6 million for collocation.

## Guía en español

En una duplicación de periodo, un multiplicador de la órbita inicial
cruza $-1$. Una perturbación cambia de signo tras una vuelta y puede
regresar a su posición inicial tras dos vueltas. Una órbita que cierra
bien después de dos vueltas también podría estar repitiendo el mismo
recorrido.

En el [ejemplo de Python](#locate-switch-and-restart), primero se
localiza el cruce al variar `a`. El valor teórico es 0,16. La opción
`verify_radius=.01` corrige la órbita inicial en el centro y a ambos
lados del cruce con dos radios y dos mallas. En cada malla también
corrige tres órbitas de periodo doble con amplitudes 0,05, 0,025 y
0,0125. La separación entre el parámetro de la nueva órbita y el valor
crítico debe variar aproximadamente como el cuadrado de la amplitud.

Con el [modelo de saturación](../../tools/wasm_probe/fixtures/period_doubling.ode)
se espera una rama de tipo supercrítico con $a\approx0.16200625$.
El [modelo subcrítico](period-doubling-sub.ode) da una órbita inestable
con $a\approx0.15800625$. Ambas tienen periodo $4\pi$. `family`
describe el modo que cruza $-1$. Revisa `stability` para conocer la
estabilidad de la órbita completa.

Antes de continuar exige `termination="completed"`. Si aparece
`unresolved`, `work_limit` o `cancelled`, conserva el informe y revisa
`stage`, `message` y `verification.grids`. Los puntos de prueba no
constituyen una órbita verificada. Un radio excesivo puede salir del
entorno local y uno demasiado pequeño puede ocultar el cruce. Una
amplitud minúscula también puede producir un cambio de parámetro menor
que el error numérico.

En el navegador selecciona **Period doubling** y después **Español**.
Prueba `sat=-1` para el caso subcrítico y `sat=0` para una familia
neutra que debe quedar sin resolver. Si el cálculo termina bien, puedes
preparar una malla de disparo múltiple y revisar los ajustes antes de
ejecutarla. En las dos familias de prueba, el disparo múltiple con 32
segmentos cumplió el objetivo de error de $5\cdot10^{-8}$ en los nodos.
La colocación con 64 intervalos superó ese error aun cuando la
separación a medio periodo era correcta. Conservar ambos diagnósticos
permite detectar esta diferencia.
