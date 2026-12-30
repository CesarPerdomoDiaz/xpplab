# Data analysis

![Phase response curves of Morris-Lecar in its two regimes, and a power spectrum](../images/python-analysis.png)

These are XPPAUT's *Numerics > stocHastic* and *Numerics > Averaging*
tools, run by XPPAUT's own code. The spectral-density, Fourier and histogram tools analyse the model's **last run** and preserve it. Most return a
[`Table`](reference.md#xpplab.Table): named NumPy columns, with
`.to_pandas()` and `.plot()`.

```python
import xpplab as xs
m = xs.load("lecar.ode")
m.run(total=400)
```

## Check a fixed point

```python
import xpplab as xs

with xs.load(xs.example("classics/wilson_cowan.ode")) as m:
    m.set(drive=0, bias=0, u=.25, v=.25)
    e = m.equilibrium()
    print(e.values, e.eigenvalues)
    print(e.evidence.eigenvalues, e.evidence.issues)
    assert e.stable is None and "near_neutral" in e.evidence.issues
```

For an ODE, test $f(x)=0$. For a map, test $g(x)-x=0$ and use the
spectrum of $Dg$ for stability. The desktop, Python and MCP use the
same [engine check](../reference/eq.md). A strict sign count on the
original spectrum remains available as `e.unstable_count` and in
legacy CSV files. Use `e.evidence.unstable_count` when you need a
count that can be unavailable. Require `e.stable is True` to select
attracting equilibria. The sign of a real part at zero can depend on
platform rounding.

**What gets checked.** Engine API 33 screens explicit deterministic
autonomous equations with up to 32 states. The checks reject unknown
dependencies, switches, delays, state or parameter resets, folding,
stochastic dynamics and implicit constraints. For stop-only events
(`arret`), the local verdict describes the flow before stopping. Each
condition must be autonomous, finite and farther than $10^{-10}$ from
zero at the root and on both sides of each coordinate at scaled steps
$10^{-4}$ and $5\times10^{-5}$. A sign change or a failed check leaves
stability unresolved. These samples can miss a nearby stopping surface.
A local probe cannot prove smoothness or
exclude distant roots. Earlier engines report no evidence. Use the
separate [delay spectrum](#delay-equilibrium-spectra) for supported
constant delays.

1. For each state set $s_i=\max(1,|x_i|)$. Divide residuals and the
   estimated Newton correction by $s_i$. Require both infinity norms
   at most $\sqrt{\epsilon}$ and the reciprocal infinity-norm
   condition number of the scaled root Jacobian at least
   $\sqrt{\epsilon}$, using binary64 machine epsilon.
2. Compare the original spectrum with XPPAUT's eigensolver on the
   Ridders linearization. Repeat with relative central steps $10^{-4}$
   and $5\times10^{-5}$. Match the closest remaining eigenvalue pairs
   and measure the largest absolute complex discrepancies. On the current
   engine, also propagate a first derivative at the candidate along each
   state direction through the compiled expressions. Check that the values
   agree with the engine. A state-dependent `lgamma` or a missing derivative
   leaves stability unresolved.
3. The empirical band is the largest of twice the original discrepancy,
   four times either repeat discrepancy or the scaled derivative error,
   and $8\sqrt{\epsilon}\max(1,\lVert S^{-1}AS\rVert_\infty)$,
   where $S$ is diagonal with entries $s_i$ and $A$ is the checked
   dynamics Jacobian. The derivative error includes the Ridders estimate,
   the scaled discrepancy from the local derivative plus an estimated
   roundoff contribution, and the difference between their spectra.
   The local derivative can withhold a classification. It leaves the
   reported coordinates and spectra intact.
   Require agreement in the signs of the real parts
   or of the moduli minus one, and a checked distance to the boundary
   larger than the band. If two eigenvalues lie within twice the band
   of each other, withhold their type. This is a numerical diagnostic.
   It gives no certified error bound for a nonnormal matrix.
4. On API 37, test sensitivity to a change of state units. Repeat the
   eigensolve after reversible diagonal power-of-two scaling. Start near
   $S$ and make up to four passes to bring off-diagonal row and column
   norms closer. A spectral shift exceeding the same band leaves the
   signs unresolved. For the idea behind this check see
   [LAPACK on balancing](https://netlib.org/lapack/lug/node94.html).
5. Probe the stability boundary near each mode outside the band. In a
   flow use $z=i\,\mathrm{Im}(\lambda)$ and in a map use
   $z=\lambda/|\lambda|$ for nonzero multipliers. With
   $B=S^{-1}AS-\mathrm{Re}(z)I$ and $w=|\mathrm{Im}(z)|$, check
   the reciprocal infinity-norm condition of
   $\left(\begin{smallmatrix}B&wI\\-wI&B\end{smallmatrix}\right)$
   (just $B$ when $w=0$). This uses the dynamics Jacobian before
   subtracting the identity for a map. The screen also checks the
   local derivative when it differs from the extrapolated matrix.
   Bounds from diagonal dominance or a definite symmetric part can
   save a factorization. A value at most $64\epsilon$ triggers flag 8
   (`ill_conditioned`), as can the change of units or a poorly conditioned
   root. The factor 64 is the maximum real block dimension. It sets
   a numerical warning threshold. The reported `rcond` still refers
   to the root equations alone.
6. If the original spectrum clears the stability boundary and only
   the residual or correction blocks a stability decision, consider a
   separate XPPAUT Newton solve. Keep any warning about a cluster even
   if its members appear separated at the new point. The original estimated correction and final displacement
   must each be at most $\sqrt[3]{\epsilon}$ in the scaled coordinates.
   Both residual and correction must improve. Repeat all checks at
   the nearby point and still compare to the original spectrum. A
   failed check leaves the original failure visible. The 12-field
   native request tests only the supplied point.

`e.values` and `e.eigenvalues` always describe the original solution.
`e.evidence.point`, `e.evidence.drift` and the fields starting with
`raw_` let you distinguish it from a separately checked point.
To reproduce the check in an agent investigation, retain all starting
guesses and the engine version. The `equilibria` tool records each
failure and every grouped attempt, and verifies the sequence in its
Python script. A group is a numerical convenience, not a uniqueness
proof.

For the mathematical background see [stability of equilibria](https://www.scholarpedia.org/article/Equilibrium_point)
and [LAPACK's discussion of eigenvalue sensitivity](https://netlib.org/lapack/lug/node102.html).

See the [coupled oscillators and map](https://github.com/CesarPerdomoDiaz/xpplab/tree/237fbcb1580eca3036170320b0be2ab36d822f55/examples/studies/spectral-boundary)
for 112 checks against triangular matrices with known eigenvalues. The
origin solves both equations exactly. Despite agreement between numerical
derivatives, a growing direction can be missed. These
[shifted inverse tests](https://www.cs.ox.ac.uk/pseudospectra/intro.html)
sample selected frequencies and give no assurance between them.

## Follow a root through a stability boundary

The origin of a rotating linear system can change from a stable focus
to an unstable focus. At zero growth it has two imaginary eigenvalues.
Strict attraction requires a negative real part in both directions.

```python
import xpplab as xs

source = """par a=0
x'=a*x-y
y'=x+a*y
done
"""
with xs.Model.from_text(source) as model:
    rows = model.equilibrium_sweep("a", [-.1, 0, .1, 0], checked=True)

assert rows.status == ("stable", "unresolved", "unstable", "unresolved")
print(rows.issues[1], rows["eq_margin"][1], rows["eq_band"][1])
rows.to_csv("checked.csv")
rows.raw.to_csv("original.csv")
ax = rows.plot("X")
```

The two visits to zero remain separate rows. The raw `stable` and
`unstable` columns count XPPAUT's eigenvalues on each side.
`eq_stable` and `eq_unstable` are available only after the numerical
checks pass. A repeated eigenvalue can give a warning about the type
while leaving the sign clear. For a failed search, every value after
the input is NaN. For an unresolved sign, the root is still present.

On API 34 and later each row includes the fields of the [equilibrium
check](../reference/eq.md). `rows.evidence["eq_flags"]` is the warning mask.
This view always uses the canonical check names. If a state or parameter
has the same name, the complete table and CSV prefix the computed field
with `xpplab_result_` and preserve the original model column.
MCP includes a count and the first example of each warning, including a
clustered eigenvalue with a clear stability sign.
`eq_residual`, `eq_correction` and `eq_rcond` test the root.
`eq_margin` and `eq_band` describe the spectrum. `eq_drift` gives the
scaled distance from the reported XPPAUT state to the `checked_` state.
The `eq_raw_` fields preserve the original evidence. The following
search always starts at the last uncorrected XPPAUT root. A branch
may turn or end between visits. Use [AUTO](../reference/auto-steady.md)
to examine a suspected fold.

## Save and verify an equilibrium search

The C tools `equilibria` and `find_equilibria` write a JSON `study` alongside
their existing results. The [equilibrium_study tool](../agents.md#verify-a-completed-equilibrium-search)
and [`read_equilibria`](reference.md#xpplab.equilibria.read_equilibria)
inspect the study without opening a model. Each returned candidate retains
the full state in model order, the complete original spectrum and the
stability check from API 33 or later. A null stability decision stays
unresolved. Older engines have no separate check.

```python
from contextlib import closing
from xpplab.mcp import Session
from xpplab.equilibria import read_equilibria

model = "x'=x-x^3\ny'=1.5*(y-y^3)\ndone\n"
box = {"x": [-1.5, 1.5], "y": [-1.5, 1.5]}
with closing(Session(workdir="checks")) as session:
    result = session.find_equilibria(model, guesses=200, box=box, seed=17)

study = read_equilibria(result["study"])
print(study.counts)
for root in study.roots:
    print(root.values, root.kind, root.evidence)

# Run only trusted source.
repeat = study.replay(workdir="repeat")
print(study.compare(repeat))
```

In each coordinate the scalar roots are $-1, 0, 1$. The Jacobian has
diagonal entries $1-3x^2$ and $1.5(1-3y^2)$. This gives four sinks, four
saddles and one source. Check the returned values against those nine
combinations. On a Windows API 33 run this seeded search found all
nine. The default 100 starts across $[-10,10]^2$ found eight and the
replay reproduced exactly those eight. Check coverage independently
when the equations allow it. The initial box restricts
the starting guesses, and Newton's iterates can leave the box. Reaching a
root this way tells you nothing about physical attraction from the start.
Use [basin experiments](#finite-time-attraction-basins) for that question.

The `coverage` field explains which observations are available.

* `distinct_roots_only` records the requested number of Monte Carlo
  starts, the full box, tolerance, optional seed and the distinct candidates
  XPPAUT returned. Counts of failed or grouped starts are unavailable.
  The CSV retains the original spectrum and its unstable sign count.
  `study.roots.to_csv("copy.csv")` can reproduce it from the JSON.
* `all_attempts` records the initial conditions followed by each explicit
  Newton guess. Read `study.record["attempts"]` in order. A successful
  `index` refers to `study.roots` from zero. Each grouped attempt also
  retains its own candidate. Failures retain the message and engine
  code when available.

The study records the source bytes, effective parameters, initial
conditions, options, engine identity and search inputs. `compare` reports
software changes separately and checks ordered results exactly, including
the original CSV digest when present. `first_result_difference`
identifies the first changed field by position, for example
`roots[0].evidence.repeat_difference`. Reading verifies checksums and
internal consistency. Only `replay` runs the model and checks the actual
numerical evidence. Use it with trusted, self-contained deterministic
models. A `replay_issue` such as a required include file limits the
study to inspection and comparison. A replay writes fresh files and
reports any disagreement, including a change in ordering or rounding.
These completed searches have no intermediate checkpoint.

### Interpret candidate counts near a fold

The `roots` count, the `equilibria` list and the Monte Carlo field
`roots_found` all include unresolved numerical candidates. Read
`study.candidate_note` alongside each candidate's evidence. Several
candidates can approximate a single equilibrium. A candidate can
also occur where no equilibrium exists.

For example, with constant removal $h$, the scalar model
$x'=x(1-x)-h$ has right-hand side

$$
\frac14-h-\left(x-\frac12\right)^2.
$$

At $h=0.25000001$ this expression is strictly negative. Yet with
XPPAUT's default Newton tolerance the Windows API 34 run returned
three candidates from the explicit starts 0.9, 0.1 and 0.5. Twenty
Monte Carlo starts in $[0,1]$ with seed 17 returned two candidates.
Every stability decision stayed unresolved. `large_residual` or
`large_correction` can indicate inadequate root accuracy. A
`near_neutral` warning by itself concerns the distance to the
stability boundary, even at an accurate root. Replaying a search
only tests whether it reproduces the recorded measurements.

## Spectra

```python
m.fourier("V")                  # freq, cos, sin: the Fourier series of V
m.power("V")                    # freq, amplitude, phase
m.spectrum("V", length=512)     # Welch power spectral density
m.spectrum("V", "W", kind="coherence", length=256, window="hann")
```

`fourier` and `power` treat the whole run as one period: frequencies are
mode k divided by the length of the run. `spectrum` averages the FFTs of
windows of `length` points that overlap by half (XPPAUT's *Spec.dns*).
`kind` is `"psd"`, `"cross"` (the size of the cross spectrum) or
`"coherence"`; `window` is `"square"`, `"parzen"`, `"hamming"` (the
default), `"bartlett"` or `"hann"`.

## Histograms, correlations, statistics

```python
m.histogram("V", bins=50)                    # bin (left edge), count
m.histogram("V", bins=50, condition="W>0.2") # count only where W > 0.2
m.histogram2d("V", "W", bins=(20, 20))       # x, y, fraction of points
m.correlation("V", lags=100)                 # autocorrelation: lag, correlation
m.correlation("V", "W", lags=100, fft=True)  # cross-correlation by FFT
mean, sd = m.mean("V")
```

Ranges default to the column's range in the run; pass `range=(lo, hi)` to
fix them. The correlations subtract the means (they are covariances) and
give lags in time units.

## Full Lyapunov spectrum

`m.lyapunov_spectrum(100, transient=20, interval=.25)` computes every
finite-time exponent for a smooth deterministic model from its initial
conditions. Inspect the final row and repeat at longer measurement times.
For flows, compare the sum with the mean divergence. The [worked
example](../reference/lyap_spectrum.md) includes a downloadable notebook.

## Liapunov exponent

```python
m = xs.load("lorenz.ode")
m.run(total=200)
m.lyapunov()                    # about 0.9: chaos
```

The largest exponent by XPPAUT's method. A copy of the state, moved by
`JAC_EPS` (0.001 unless set), is integrated along with it. After each
output step the logarithm of the factor by which the distance between the
two has grown is added up, and the copy is put back at the distance
`JAC_EPS`; the exponent is the sum divided by the time. `lyapunov()` does
this during an integration from the initial conditions, in double
precision, over the same times a run would cover. It stores nothing, so the
last run stays as it was, and after `m.run(...)` it follows the same
trajectory. Keyword arguments are set first, as for `run()`:
`m.lyapunov(total=1000, trans=100)`.

Use a long run that has settled onto the attractor, or skip the start with
`trans`. The result is negative for a stable equilibrium and near zero on a
limit cycle. With a fixed-step method a smaller `jac_eps` (such as 1e-6)
comes closer to the exponent of the linearised equations; with an adaptive
method keep `tol` well below `jac_eps` (CVODE at its default `tol=0.001`
gives nonsense). Models with delays, integrals or noise are refused.

`m.lyapunov(stored=True)` is XPPAUT's own routine (stocHastic > Liapunov),
along the stored last run: each output step is integrated again from a
stored point and compared with the next one. XPPAUT stores runs, times
included, in single precision (about seven digits). Once the time or a
variable is large, the rounding of the stored values and of the step
length is comparable to the perturbation, and that estimate goes wrong:

| Run | `lyapunov()` | `lyapunov(stored=True)` |
|---|---|---|
| `lorenz.ode`, `total=200` | 0.88 | 0.86 |
| `lorenz.ode`, `total=1000` | 0.88 | 7.6 |
| `vdp.ode` (a limit cycle), `total=5000` | -0.001 | -2.5 |
| Forced pendulum, 1500 periods | 0.113 | -0.185 |
| The same with `fold=th` | 0.113 | 1.47 |

The forced pendulum is `th' = p`, `p' = -0.5*p - sin(th) + 1.5*cos(Om*t)`
with `Om = 0.6666667`, `dt` a 500th of the period `2*pi/Om` and
`bound=1e6`, from `th = p = 0`. It is chaotic, with a largest exponent of
about 0.11. In 1500 periods the time reaches 14000, where single
precision keeps only three decimals, while a step is 0.019 long. With
`fold=th` the stored angle also jumps by `2*pi` at each turn.

## Delay equilibrium spectra

`xs.delay_spectrum(A0, lags, delayed)` uses the tagged XPPAUT 8.4.2
Chebyshev collocation and bordered Newton solver to estimate the
rightmost distinct characteristic roots of a supplied linearization.
For $x'(t)=A_0x(t)+\sum_k A_k x(t-\tau_k)$, pass equation rows and state
columns, with one $A_k$ per strictly positive lag in the same model time
units. Fold any zero-lag term into $A_0$. An empty lag list recovers the
ordinary matrix spectrum. Derive the matrices at the equilibrium of
interest before calling the interface. [Tagged upstream kernel](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/del_spec.c) · [Breda, Maset and Vermiglio](https://epubs.siam.org/doi/10.1137/030601600)

```python
import numpy as np
import xpplab as xs

for factor in (.9, 1, 1.1):
    k = factor*np.pi/2
    result = xs.delay_spectrum([[0]], [1], [[[-k]]], count=4, mesh=40)
    print(factor, result.positive_candidates, result.roots[:2])
```

In this scalar control, $x'=-kx(t-1)$, the roots are the branches of
$W(-k)$. At $k=\pi/2$ the leading pair is $\pm i\pi/2$. Implicit
differentiation gives $d\mathrm{Re}(\lambda)/dk=k/(1+k^2)>0$ there.
The sampled positive counts on the three sides are 0, 0 and 2, using
the upstream absolute threshold $\mathrm{Re}(\lambda)>10^{-9}$.

Each result includes Newton-polish flags, unit right null vectors of
$\Delta(\lambda)=\lambda I-A_0-\sum A_k e^{-\lambda\tau_k}$, and a
relative residual. The latter is the smallest singular value of $\Delta$
divided by $|\lambda|+\|A_0\|_2+\sum e^{-\mathrm{Re}(\lambda)\tau_k}\|A_k\|_2$.
`mesh_change` measures distance to the nearest root returned on a coarser
grid. A minimum-sized grid or an ordinary matrix has no coarser result.
Neither a small residual nor two agreeing grids certify that all
right-half-plane roots have been found. Repeated or tightly clustered
roots can merge under the tagged relative deduplication tolerance of
approximately 1e−7. Far-left roots are particularly sensitive to mesh size.

Read `result.resolution` and `result.real_part_sign` alongside the roots.
`positive_candidates` is the native count, including unverified candidates
and entries beyond `count`. For example, with $k=10^6$ a raw collocation
candidate may have real part above 300. Such a value cannot be a root of
$\lambda+k\exp(-\lambda)=0$. Taking magnitudes gives
$|\lambda|=k\exp(-\mathrm{Re}\,\lambda)$, so a real part above
$\log k$ is impossible for this $k$. Unpolished candidates keep their
numerical values in the result and receive an uncertain sign.

For unit singular vectors $u,v$ associated with the smallest singular
value $\sigma$ of $\Delta$, let $d=|u^*\Delta'(\lambda)v|$ and let $s$
be the residual denominator above. Two dimensionless screening tests
and a first-order error estimate help distinguish close roots.

- `derivative_ratio` divides $d$ by
  $1+\sum\tau_k e^{-\mathrm{Re}(\lambda)\tau_k}\|A_k\|_2$.
  The ratio and, for multiple states, the second-smallest singular value
  divided by $s$ must exceed $\sqrt{\epsilon}$ in binary64.
- `error_estimate` is $\max(\sigma,\epsilon s)/d$, in inverse time units.
  A nonfinite estimate or a relative residual above $10^{-8}$ fails
  the screen. This local estimate can understate errors near a multiple
  root. At $k=1/e$ the exact root $-1$ is double. Its computed residual
  can round to zero while the derivative check correctly flags it.
- Delayed systems also require polished roots passing both grids, within
  $10^{-7}(1+|\lambda|)$ of each other. Use `mesh` above 10 for this
  comparison. Plain matrices use the single-grid conditioning tests.
- `sign_margin` also includes a rounding allowance. Write
  $D=1+\sum\tau_k e^{-\mathrm{Re}(\lambda)\tau_k}\|A_k\|_2$,
  $\gamma=(n+m+4)\epsilon$ for $n$ states and $m$ delays.
  Require the absolute real part to exceed
  $(\sigma+\gamma(s+|\lambda|D))/d$, the error estimate and $10^{-9}$.
  The coarser-grid margin plus the distance between the two roots
  also enters the test. A coarse root shared by two close candidates
  cannot confirm both. The Hopf pair therefore has sign `uncertain`
  even on agreeing grids.

### Can two negative roots hide an unstable pair?

Yes. Consider $x'(t)=-2x(t-1)$ and $y'(t)=x(t)-0.0001y(t-1000)$.
The characteristic determinant factors into two scalar terms. The
fast term has a conjugate pair near $0.172816\pm1.673686i$. Both
candidates returned by a finite mesh can belong to the slow term.

```python
import xpplab as xs

result = xs.delay_spectrum(
    [[0., 0.], [1., 0.]], [1., 1000.],
    [[[-2., 0.], [0., 0.]], [[0., 0.], [0., -.0001]]],
    mesh=40, count=2)
print(result.roots, result.real_part_sign)
print(result.positive_candidates, result.coverage)
assert result.coverage.positive_roots == 2
```

Check `coverage` even if every returned root is well resolved.
The independent check applies the
[argument principle](https://ocw.mit.edu/courses/18-04-complex-variables-with-applications-spring-2018/44f1db513a6a17d655abe0b6ff7748fc_MIT18_04S18_topic11.pdf)
to $\det\Delta(z)/(z+B)^n$ with $B=\sum_{k\geq0}\|A_k\|_2$.
All roots in the closed right half-plane obey $|z|\leq B$. The
normalized determinant has a small phase on the outer arc of radius
$4nB$. Along the imaginary axis the method checks the least singular
value and bounds the variation between samples. It requires two
agreeing phase sums with at most 4,097 sampled frequencies and a
bisection depth of 48.

The count includes multiplicity. A difference from the raw candidate
count or the number of positive signs can reflect truncation, closely
spaced or repeated roots, unresolved signs or a missed mode. The check
leaves all computed roots available. A count of zero cannot certify
stability. `None` means the count is unresolved. Inspect
`coverage.status` and `coverage.issues` before interpreting a sign.
The [two-time-scale study](https://github.com/CesarPerdomoDiaz/xpplab/tree/dbc6fae42a2593c7b60f7ac0c643c927fc3492af/examples/studies/delay-coverage)
compares the signs to Lambert W and changes the time unit and coupling.
For a separate method based on multistep discretization and Newton
correction see the [DDE-BIFTOOL manual](https://arxiv.org/pdf/1406.7144#page=34).

Use `result.to_csv("roots.csv")` for the individual diagnostics and
the count. A missing measurement or count leaves a blank cell. An agent
can give the same matrices and mesh to
[`delay_spectrum`](../agents.md#what-the-agent-can-do). Its Python replay
checks both the count and the local signs.

### Delay histories

The independent history test in `python/tests/test_stage_delay.py` uses
$x(t)=e^{0.7t}$ from the prescribed history through $t=4$, with
$x'=ax+1.1x(t-\tau)$ and $a=0.7-1.1e^{-0.7\tau}$. For lags 0.37, 0.8
and 1.3, the maximum relative errors over all stored rows with Runge–Kutta
and `ddehist=1` decrease as follows. The finest grid approaches the
rounding scale of the binary32 output.

| Step | Lag 0.37 | Lag 0.8 | Lag 1.3 |
|---|---|---|---|
| 1/4 | 1.16e−5 | 2.86e−5 | 2.05e−5 |
| 1/8 | 2.43e−6 | 1.27e−6 | 9.24e−7 |
| 1/16 | 1.79e−7 | 1.38e−7 | 1.12e−7 |
| 1/32 | 5.59e−8 | 5.59e−8 | 5.59e−8 |

The bounded dense solver accepts 1–16 states, up to 32 constant
discrete lags, 10–40 Chebyshev intervals and up to 256 total collocation
unknowns. This operation requires engine API 30 or later. The current
Python and native loaders accept APIs 28 through 35 for the
operations those versions provide. [Python reference](reference.md#xpplab.delay_spectrum)

## Phase response curves

```python
m.apply_set("snic")
m.parameters["iapp"] = 0.09
prc = m.phase_response()
prc.plot("V")                   # against phase, 0 to 1
prc.period                      # 23.87
```

`phase_response` does what XPPAUT users do by hand:

1. Integrate past the transient onto the limit cycle (`transient=`
   defaults to the model's total time).
2. Measure the period from the upward crossings of the first variable (or
   `variable=`), or take `period=`.
3. Integrate exactly one period. This is `m.limit_cycle()`, which leaves
   that period as the run.
4. Compute XPPAUT's adjoint along it: `m.adjoint()`.

Each variable's column is the *infinitesimal phase response curve* to
perturbations of that variable: how much a small kick advances the next
event, per unit of kick, in time units. XPPAUT normalises the adjoint so
that its dot product with the vector field is 1. Divide by `prc.period` for
the phase response in cycles.

The FitzHugh–Nagumo study combines an aligned cycle and its adjoint to
recover the transverse Floquet multiplier, right direction and dual
response even in the strongly contracting regime. It includes a replay
script and independent accuracy checks. [Transverse Floquet study](../development/upstream-qualification.md#fitzhughnagumo-transverse-floquet-resolution)

In the figure, Morris-Lecar near a saddle-node on an invariant circle
(SNIC) has a type I PRC: kicks only advance it. Near a Hopf bifurcation it
has a type II PRC: early kicks delay it.

## Weakly coupled oscillators: the H function

```python
prc = m.phase_response()
h = m.h_function({"V": "V'-V", "W": "0"})   # gap-junction coupling through V
h.plot()
```

After the adjoint, `h_function` averages the coupling over one cycle to
give the interaction function H(phi) of the phase model
dθ/dt = ω + ε H(θ̂ − θ). Give one formula per variable; primed names
(`V'`) are the other oscillator's variables. For three or more columns the
table also has the odd and even parts, `Hodd` and `Heven`. For two
identical, symmetrically coupled oscillators the phase difference obeys
dφ/dt = −2ε Hodd(φ), so the zeros of `Hodd` where it slopes upward are the
stable phase-locked states.

## Asymptotic phase, isochrons and phase reduction

Prepare an autonomous stable cycle with
[`phase_response(align=True)`][xpplab.Model.phase_response]. The option
adjusts `DT` down so the output grid includes both ends of the measured
period. Leave that run, its adjoint and its integration settings in place
until the analysis finishes. When an exact period is known, pass it with
`period=...`. The [phase tutorial](../learn/phase.md) starts from a model
with a known answer.

```python
prc = m.phase_response(align=True)
cycle = m.last_run()
phase, elapsed = m.asymptotic_phase({"V": -15, "W": 0.3})
curves = m.isochrons(count=8, length=0.25, spacing=0.005)
reduced = m.phase_model({"V": "V'-V"})
```

`asymptotic_phase` reports a phase in cycles in `[0, 1)` measured from
the first stored point. `elapsed` is the approach time in the model's time
units. A point outside the basin, or one that has not approached the
cycle by `tmax`, raises `EngineError`.

`isochrons` needs exactly two ODE variables and an integration method
that can run backward. Gear and Rosenbrock cannot. Its table contains
`phase` and the two variables. A row of NaNs separates each curve.
Draw the state columns against one another, and overlay the stored cycle.
The table's `floquet_multiplier` measures transverse contraction over one
period. The length and point limits can truncate the curves.

```python
ax = cycle.plot("W", x="V")
ax.plot(curves["V"], curves["W"], color="tab:orange")
curves.to_csv("isochrons.csv")
```

`phase_model` returns a table with the stored `period`, phase in time
units, the `Z_*` adjoint columns, and the full, odd and even interaction
functions. The `locked` and `stable` columns list phase differences and
their stability for positive weak coupling. Blank slots are stored as
NaN. This first-order approximation applies to weak coupling of two
identical oscillators near their stable cycles.

```python
import numpy as np

reduced.plot("H_odd")
reduced.to_csv("phase-model.csv")
for difference, stable in zip(reduced["locked"], reduced["stable"]):
    if np.isfinite(difference):
        print(difference / reduced.period, bool(stable))  # report cycles
```

To find locks for oscillators with different natural frequencies, reuse
`reduced` in `m.phase_locks(reduced, strength=0.015, detuning=0.002865)`.
Detuning is the frequency of oscillator two minus that of oscillator one,
in cycles per time unit. The returned `locked` column gives each lag in
cycles. The [phase_locks reference](../reference/phase_locks.md) explains
the stability codes and the case where every phase difference is stationary.

## Fitting a model to data

The [nonlinear spring study](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/nonlinear-spring)
fits two stiffness coefficients from several release amplitudes using bounded
least squares and the shared engine. It includes independent exact observations,
a held-out displacement record, sensitivity diagnostics, a figure and replay.

Install SciPy (`python -m pip install scipy`) to fit several records with
known initial conditions. The [bounded estimator](reference.md#parameter-estimation)
uses SciPy's least squares with XPP Lab's forward sensitivity equations.
Supply a self-contained smooth RK4 model with measured state variables. The estimator rejects conditionals, comparisons and nonsmooth
functions such as `heav` and `abs` in the dynamics. Their branchwise
derivatives can miss how the time of a switch changes with a parameter.
All records must fit within the stored forward simulation interval. Endpoint
coverage uses XPPAUT's single-precision timestamps. Interior measurements
are interpolated at the supplied times.

```python
from xpplab.identification import Observation, estimate_parameters

# times, displacement and check_displacement are measured arrays.
training = Observation(times, {"x": displacement}, {"x": 1.0, "v": 0.0},
                       sigma={"x": 0.002})
check = Observation(times, {"x": check_displacement}, {"x": 0.65, "v": 0.0})
fit = estimate_parameters("spring.ode", [training], held_out=[check],
                          bounds={"alpha": (0.5, 4), "beta": (0.1, 3)},
                          starts=[{"alpha": 1, "beta": 0.5}, {"alpha": 3, "beta": 2}],
                          settings={"dt": 0.005, "total": 4})
residual = fit.held_out[0]["x"] - check_displacement
```

Each measured state has its own optional positive standard deviations. The
objective uses the difference divided by those deviations. The default loss is
ordinary least squares. `loss="huber"` and `loss="soft_l1"` accept `f_scale` in
standardized residual units. Inspect the result of every starting guess in
`fit.attempts`. A held-out record influences neither optimization nor selection
of the best fit. The validation run integrates the original state equations.
A large unused sensitivity cannot stop that run. If a state crosses the
integration bound or the stored data ends too early, validation fails.

### Calibration checkpoints

Use `run_calibration` when an experiment has several optimizer starts
and you need to stop, move the job or review a failure later. This
example fits two rates to independent slope measurements. The separate
check begins at $y(0)=2$. Its deliberately perturbed last measurement
tests whether the fitted model predicts a value it never saw.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from xpplab.identification import Observation
from xpplab.calibration import run_calibration, read_calibration

training = Observation([.5, 1.], {"y": [.5, 1.], "x": [1., 2.]},
                       sigma={"y": .04, "x": [.02, .01]})
check = Observation([.75, 1.5], {"y": [2.75, 5.]}, initial={"y": 2.})
with TemporaryDirectory() as folder:
    model = Path(folder) / "rates.ode"
    model.write_text("x'=a+b\ny'=a-b\npar a=1,b=1\n@ total=2,dt=.125\ndone\n")
    first = run_calibration(
        model, [training], held_out=[check], bounds={"b": (-1, 3), "a": (-2, 5)},
        starts=[{"a": 1.5, "b": .5}, {"a": 1., "b": .2}],
        max_starts=1, workdir="rates")

assert first.stop == "budget" and first.estimate is None
print(first.path, first.counts)
finished = read_calibration(first.path).resume()
assert finished.record["restored"] == 1
assert finished.stop == "completed", finished.record["failure"]
fit = finished.estimate
assert fit.parameters == {"b": .5, "a": 1.5}
assert fit.held_out[0]["y"].tolist() == [2.75, 3.5]
assert finished.compare(finished.replay())["same_results"]
```

The fitted slopes are $a+b=2$ and $a-b=1$. From $y(0)=2$ the predicted
value at time 1.5 is 3.5. Its residual is $3.5-5=-1.5$. Only the four
training observations enter the objective and local sensitivity matrix.
Each record has its own known initial state. If one trial starts at the
fitted endpoint of another, the sensitivity of that endpoint also
matters. Keep such [ordered paths](simulation.md#revisit-a-parameter)
separate when checking a prediction.

- Use 1 to 400 complete parameter guesses. `max_starts` counts all new
  attempts, including failed ones. The `cancelled` predicate runs between
  starts. Each `progress` event identifies an already saved outcome.
- The model, ordered inputs, actual engine settings and software versions
  travel in the JSON file. `read_calibration` checks it without loading
  the engine or SciPy. Resume and replay execute the archived model.
  Use only trusted sources. Resume requires the original engine binary,
  API, XPP Lab, NumPy and SciPy versions.
- A restart keeps completed starts, including their active bounds,
  and repeats the unfinished start from its original guess. Internal
  SciPy iterations are transient. If every start was saved, a restart
  needs only the final assessment. Replay independently repeats the
  archived work, including any failed starts, and checks exact agreement.
  Both actions write new files. You can also
  [inspect or resume from a terminal](simulation.md#recover-a-study-from-the-command-line).
- SciPy convergence alone cannot establish that the parameters are
  identifiable. The first minimum cost among converged starts wins.
  Check `fit.attempts`, `fit.identifiability` and any `fit.uncertainty`
  before interpreting the result. If no start converges or final
  assessment fails, `stop` is `"failed"` and `estimate` is `None`.
  The failure stage and reason stay in `record["failure"]`.

A completed JSON record includes predictions, the weighted Jacobian
and diagnostics. The training residuals from the final evaluation must
match those at the selected optimum. The CSV beside the JSON keeps
measurement and prediction together. Only training rows have derivative
columns. The explicit parameter and state order survives JSON key sorting.
When comparing fits, check `same_inputs` and `same_results` separately.
The latter includes the signed, standardized validation residuals. Two
predictions can miss measurements by equal amounts in opposite directions
and still have the same RMS error. `validation_standardized_rms` reports
both scores, with `None` for any missing assessment. The corresponding
`same_validation_residuals` check needs validation data from both fits.

The [relaxation experiment](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/ordered-calibration)
interrupts a fit during a real integration. It compares the recovered rate
with an independent solution and uses that rate to predict an ordered
sweep. The uncertainty of the return gap accounts for the shared fitted
parameter and the state carried between visits.

### Local parameter rank

Start with the noise-free model $x'=a+b$, $y'=a-b$ at the origin.
Measuring $x(1)=2$ constrains the sum. A second measurement of $y(1)$
can distinguish the two rates. Holding that measurement out shows how
well the first experiment predicts something it could not constrain.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from xpplab.identification import Observation, estimate_parameters

options = dict(bounds={"a": (0, 2), "b": (0, 2)},
               starts=[{"a": 1.5, "b": .5}, {"a": .5, "b": 1.5}])
x = Observation([1], {"x": [2]})
y = Observation([1], {"y": [-1]})
with TemporaryDirectory() as folder:
    model = Path(folder) / "rates.ode"
    model.write_text("x'=a+b\ny'=a-b\npar a=1,b=1\n@ total=1,dt=.125\ndone\n")
    first = estimate_parameters(model, [x], held_out=[y], **options)
    both = estimate_parameters(model, [x, y], **options)

assert first.identifiability["resolved_rank"] == 1
assert first.attempts[1]["cost_delta"] == 0
assert first.attempts[1]["scaled_distance"] > .7
assert first.held_out[0]["y"][0] == 1
assert both.identifiability["resolved_rank"] == 2
assert abs(both.parameters["a"] - .5) < 1e-6
```

Both starts have zero training cost in the first experiment. The
first predicts $+1$ for the held-out measurement of $-1$. The second
experiment uses both records for training, so an independent prediction
check would require new data.

`fit.weighted_jacobian` stacks training derivatives by record, state and
then time, dividing each row by the observation standard deviation
(default 1). Let $d_j$ be parameter $j$'s interval width and $A$ this
Jacobian multiplied columnwise by $d_j$. `fit.scaled_singular_values`
contains the reduced spectrum. `fit.identifiability["scaled_spectrum"]`
also includes the missing zeros when there are fewer observations than
parameters.

Read three counts in `fit.identifiability`. For $m$ measurements, $p$
parameters and largest singular value $s_1$ of $A$,

- `numerical_rank` counts singular values above
  $\tau=\max(m,p)\,\epsilon_{64}\,s_1$.
- `storage_rank` counts those above $\tau+\|E\|_F$. The matrix $E$
  estimates the effect of storing tangent samples in binary32.
- `resolved_rank` also adds `perturbation` times $s_1$ to the threshold.
  For example, `perturbation=0.01` asks which directions clear an extra
  uncertainty of 1% in operator norm. This leaves the fitted values
  unchanged.

For stored tangent samples $q_j$, let $I_i$ evaluate the same linear
interpolation as the fit at observation $i$, holding stored times fixed.
With round-to-nearest and $u=2^{-24}$, use the componentwise allowance

$$
E_{ij}=\frac{d_j}{\sigma_i}
\left[\frac{u}{1-u} I_i(|q_j|)+2^{-150}\right].
$$

The final term covers subnormal rounding. Absolute values before
interpolation account for cancellation across output samples. The
Frobenius norm bounds the operator norm of this storage perturbation,
so each singular value can shift by at most that amount from storage
alone. This conservative screen omits time rounding, integration,
interpolation and model errors. Check the step and stored output spacing
separately. Varying bounds, weights or measurement times changes the
experiment and can change these ranks.

`weak_directions` reports the poorly resolved right singular vectors
in scaled coordinates and their changes in parameter units. Signs and
bases of repeated modes can differ across platforms. `active_bounds`
reports SciPy's bound flags. `correlation` is available for an interior
linear-loss solution with full resolved rank under the assumption of
independent errors. Otherwise `correlation_withheld` gives the reasons.

These are local diagnostics of the observation map. Low rank can reflect
the data, operating point or finite precision. Full rank still allows
distant alternatives, such as opposite signs in $x'=a^2$. Inspect each
successful start's `cost_delta` and `scaled_distance` from the best fit. Compare
held-out predictions and check solver refinement before interpreting a
small residual.

### Known measurement uncertainty

Set `known_noise=True` only if the observation errors are independent,
additive and mean zero, with known absolute standard deviations. Give an
explicit `sigma` for every measured training state. Keep the default
when using relative weights, or when several samples share an unknown
calibration error. Held-out observations never enter the covariance.

Consider two independent estimates of the slopes $u=a+b$ and $v=a-b$.
The transformed parameter $a=(u+v)/2$ has variance one quarter of the
sum of the two slope variances. Known measurement noise gives a finite
uncertainty even when both residuals happen to vanish.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from xpplab.identification import Observation, estimate_parameters

data = Observation([1], {"x": [2], "y": [1]}, sigma={"x": .02, "y": .04})
with TemporaryDirectory() as folder:
    model = Path(folder) / "rates.ode"
    model.write_text("x'=a+b\ny'=a-b\npar a=1,b=1\n@ total=1,dt=.125\ndone\n")
    result = estimate_parameters(
        model, [data], bounds={"a": (0, 2), "b": (0, 2)},
        starts=[{"a": 1.5, "b": .5}], known_noise=True)

report = result.uncertainty
assert not report["withheld"]
assert report["parameter_order"] == ["a", "b"]
np.testing.assert_allclose(report["covariance"],
                           [[.0005, -.0003], [-.0003, .0005]])
assert np.isclose(report["standard_errors"]["a"], np.sqrt(.0005))
```

Write $J$ for the training Jacobian divided row by row by the known
standard deviations, and $D$ for the diagonal matrix of parameter
widths. With $JD=USV^\top$, the local covariance is $BB^\top$, where
$B=DVS^{-1}$. The diagonal gives variances in squared parameter units.
This calculation uses singular values directly and leaves out any
rescaling by the fitted residual variance. It describes uncertainty near
the selected optimum, conditional on the model, initial conditions and
measurement design. Other optima can predict different outcomes.

The report uses conservative checks before showing any standard errors.

- A robust loss, an active bound or reduced resolved rank already rules
  out the unconstrained linear calculation. The report lists the same
  reasons used for withholding the correlation.
- `ill_conditioned` means the rank threshold exceeds 5% of the smallest
  singular value. A direction can clear that threshold by too little
  for a stable reciprocal.
- `nonstationary` means the first-order correction remains above 0.05 in
  joint standard-error units, even if the optimizer stopped. Its norm is
  $\lVert U^\top r\rVert_2$ for the standardized training residuals $r$.
  `large_residual` flags $\lVert r\rVert_2/\sqrt{m-p}>10$ when $m>p$.
  This last check detects gross incompatibility with the assumed errors.
- `output_precision` means the bound on standardized error from binary32
  state storage exceeds 0.05 in Euclidean norm. The bound uses the same
  interpolation rule as the tangent check above, now applied to the
  predicted state without a parameter width. `covariance_range` means
  the covariance could not be represented as a finite positive definite
  matrix.
- `near_bounds` lists parameter limits closer than three local standard
  errors. A hard constraint can strongly distort the sampling distribution
  even at an interior optimum.

These thresholds screen numerical and modeling assumptions. They do
not establish confidence coverage or test independence. Check the
measurement procedure, integration accuracy and model choice separately.
If a check fails, `covariance` and `standard_errors` are `None` and
`withheld` identifies the blocking checks. With `known_noise=False` the
entire `uncertainty` field remains `None`.

The [known-force experiment](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/known-force-identification)
compares 24 paired noise draws on a damped oscillator. Free release alone
cannot identify mass. A 1.2 mN load restored full local rank, yet the
median error predicting an independent load was 7.44 mm. At 1.2 N the
rank stayed the same and that error fell to 0.010 mm. The study also
checks local covariance against exact derivatives and the observed
variation across repeated experiments.

### Fitting with XPPAUT

```python
fitted = m.fit("recording.dat", variables="V", parameters=["gca", "gk"])
```

Levenberg-Marquardt, as in XPPAUT's *stocHastic > fIt data*. The data are a
file or an array with time in the first column. `variables` are the model
variables to match and `columns` their columns in the data (by default 2,
3, ...). `parameters` lists the parameters, and initial conditions, to
vary. They start from their current values, end at the fitted ones, and
are returned as a dict. The model's initial conditions apply at the first
data time, and XPPAUT integrates from each data time to the next with the
current method, so the data need not be evenly spaced.

## Sensitivity to parameters

```python
m = xs.load("lecar.ode")
m.set(total=10, dt=0.05, meth="rungekutta", iapp=0.1)
s = m.sensitivity(["iapp", "gk"])
s.t               # the output times
s["gk"]           # array (time, variables): d(V, W)/d gk at each time
s["gk"][:, 0]     # d V(t) / d gk
```

The sensitivity S(t) = ∂x(t)/∂p obeys the variational equations
dS/dt = (∂f/∂x) S + ∂f/∂p, with S = 0 at the start (the initial conditions
are held fixed, even if they are written in terms of the parameter). XPP Lab
differentiates the model's formulas, including fixed variables, user
functions and `if(...)then(...)else(...)`, adds the equations to a copy of
the model as new ODEs, and integrates them with the model's own method and
options, from its current parameters and initial conditions. `params` is a
name or a list (default: every parameter). `s.trajectory` is the run of the
augmented model.

Functions that can be differentiated: `sin`, `cos`, `tan`, `exp`, `ln`,
`log` (the natural log, as in XPPAUT), `log10`, `sqrt`, `abs`, `tanh`, `sinh`,
`cosh`, `atan`, `asin`, `acos`, and
`heav`, `sign`, `flr`, `int` and `not` (derivative zero), with `+ - * / ^` and
`if(...)then(...)else(...)`.

Notes:

- With an adaptive method the step is controlled on the sensitivities too, so
  the variables can differ slightly from `m.run()`. With a fixed step the
  times are the same.
- The copy runs with `BOUND` set very high, because the sensitivities of an
  oscillator grow with time and would stop the run at the model's bound.
- Arrays (`x[1..n]'=...`), derived parameters (`!a=...`), tables, delays, maps,
  noise (`wiener`), events (`global`), boundary conditions (`bndry`) and
  functions without a derivative here (`max`, `min`, `atan2`, ...) raise a
  `ValueError` that names the feature. `only` lines are ignored.
- The engine returns single-precision output, so to check a result against
  finite differences of repeated `m.run()` calls use a relative step near
  1e-3; `python/tests/test_sensitivity.py` does this.

## Many noisy runs: the ensemble

```python
ens = m.ensemble(50, total=100)    # XPPAUT's stocHastic > Compute
ens.mean["V"], ens.variance["V"]   # at each time ens.t
ens.std                            # the standard deviation
ens.plot("V")                      # the mean with a band of one sd
ens.to_csv("ens.csv")              # T, V_mean, V_var, W_mean, W_var
```

For models with noise (`wiener`, `ran()`): the runs start from the same
initial conditions while the random numbers go on, so each is different.
The mean and variance are computed by XPPAUT, in single precision, and
equal what its batch mode writes with `@ stoch=1` and `@ stoch=2`. The
last run stays as `m.last_run()`. Inspect `ens.diagnostics` for negative
or nonfinite moments, positive values at risk of cancellation, and model
parameters left changed by events.

For a fixed-horizon uncertainty estimate, use
`result = m.estimate_ensemble(400, seed=17)`. The estimator resets
event-modified inputs after each trial. Its `sample_variance` uses the
$n-1$ denominator and `standard_error` describes the sampling error in
the mean. An `xs.EnsembleError` retains the rejected run and a separately
labelled prefix of accepted trials, if any. See the [seeded examples
and convergence study](../reference/ensemble.md#fixed-horizon-sampling-uncertainty-in-python).

## Range: many runs over a parameter

```python
runs = m.sweep("iapp", np.linspace(0, 0.2, 21))              # 21 Trajectories
peaks = m.sweep("iapp", np.linspace(0, 0.2, 21),
                measure=lambda s: s["V"].max())              # an array
lyap = m.sweep("r", np.linspace(20, 30, 31), measure=lambda s: m.lyapunov(),
               continue_runs=True)                           # chaos onset
```

`sweep` is XPPAUT's *Initial conds > Range*. The name can be a parameter or
a variable (its initial value). With `continue_runs=True` each run starts
where the last ended ("Use old ICs" = No), so a branch is followed as the
parameter moves. Each run equals XPPAUT's batch range digit for digit.
`m.ic_last()` alone is XPPAUT's *Initial conds > Last*.

## Basins of stable equilibria

The development Python interface samples independent initial conditions
for planar autonomous polynomial ODEs. Declare both state axes, supply
Newton guesses for candidate sinks and choose a proximity radius in each
coordinate's units. The example uses the two stable states of the bundled
bistable study.

```python
from xpplab.basins import equilibrium_basins
import numpy as np

axis = np.linspace(-1.5, 1.5, 17)
grid = equilibrium_basins("bistable.ode", {"x": axis, "y": axis},
                          [{"x": -1, "y": -1}, {"x": 1, "y": 1}],
                          radii=[0.02, 0.02], dwell=1, settings={"total": 10})
```

Positive labels index the supplied equilibria starting at one. A zero
means the trajectory could not be assigned within the observed time.
Inspect `grid.status` for output coverage and numerical failures. Sparse
sampling with `refine=True` leaves unvisited points at -1. The
[replayable basin study](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/bistable-basins)
compares both grids and their endpoints with a closed-form solution.

![Full and refined grids show two stable basins and an unresolved diagonal boundary](../images/bistable-basins.png)

### Finite-time attraction basins

A Newton start can converge to a saddle even when the trajectory from
that initial condition approaches a sink. Use `run_basins` to keep a
record of each Newton attempt and check physical attraction separately.
Here the substitution $u=x-y^2$ gives $u'=u-u^3$. The sign of $u(0)$
selects a sink. Initial conditions exactly on the parabola approach a
saddle instead.

```python
import numpy as np
from xpplab.basins import read_basins, run_basins

model = """u=x-y*y
x'=u-u^3-2*y*y
y'=-y
@ total=5,dt=.03125,nout=2,meth=rungekutta
done
"""
part = run_basins(model, {"x": np.linspace(-1, 1, 17), "y": np.linspace(-1, 1, 9)},
                  starts=16, seed=17, radii={"x": .02, "y": .02},
                  dwell=1, max_stages=1, workdir="curved")
assert part.stop == "budget" and part.counts["pending"] == 153
study = read_basins(part.path).resume()
print(study.counts)
assert study.counts["consistent"] == 140
assert study.counts["unresolved"] == 13
assert study.step_changed.sum() == 0
assert study.horizon_changed.sum() == 8
study.plot().figure.savefig("basins.png", bbox_inches="tight")
```

From engine API 33 onward, every returned Newton candidate carries an independent
[fixed-point check](#check-a-fixed-point). For a sink, both spectra
must have real parts below `-stability_tol`. A separate checked point must stay within
one percent of each classification radius of the original state. A
near-neutral or ill-conditioned candidate remains unresolved. Repeated
eigenvalues can leave the spectral type uncertain while the stability
counts still establish attraction.

For a second control, use two independent cubic equations. Each has
stable roots at $-1$ and $1$ and an unstable root at zero. Of the nine
planar equilibria, four are sinks, four are saddles and the origin is a
source. Each off-axis initial condition selects the quadrant's sink.
Neither invariant axis leads to any of these four sinks.

```python
from xpplab.basins import run_basins

axis = [-1.25, -.25, 0., .25, 1.25]
quadrants = run_basins(
    "x'=x-x^3\ny'=1.5*(y-y^3)\n@ total=8,dt=.0625,nout=2\ndone\n",
    {"y": axis, "x": axis}, radii=[.03, .03], dwell=1, starts=64, seed=17)
assert quadrants.counts["consistent"] == 16
assert quadrants.counts["unresolved"] == 9
targets = [r for r in quadrants.record["search"] if r["status"] == "sink"]
assert len(targets) == 4
for target in targets:
    check = target["evidence"]
    assert check["stable_count"] == 2 and check["margin"] > check["neutral_band"]
    print(target["state"], check["point"], check["issues"])
print(quadrants.equilibrium_evidence)
```

The JSON uses the horizontal and vertical axis order for `state` and
`evidence.point`, here Y then X. The original Newton spectrum is in
`evidence.raw_eigenvalues`. The independent spectrum is in
`evidence.eigenvalues`. The target's own `eigenvalues` entry keeps
the linearization at the original state.

`equilibrium_evidence` reports native stability counts for the search
and for the target checks across all completed stages. In this example
there are 64 search attempts and 12 stage checks. `unavailable` includes
failed searches with no root, older engines and archives that predate
these checks. When a study resumes, earlier stages retain their original
evidence. Replay makes new measurements. Comparisons check each piece of
evidence where both studies have it and report the two coverage summaries.

The first stage integrates at the model's RK4 step and duration.
The second halves the step and doubles `nout`, preserving the physical
interval between stored samples. The third uses this finer step and a
longer duration, twice the original by default. Each completed trajectory
must reach its requested time at stored precision. For a positive final
label, every stored sample bracketing the final `dwell` interval must
belong to the same sink box at all three stages. Short excursions between
stored samples can go undetected.

The longer run resolves eight additional cells. Their final classification
remains `unresolved` because the earlier windows give a different result.
All five sampled points on the exact boundary also remain unresolved.
Use `step_checked` and `horizon_checked` to select paired completed
integrations before interpreting the corresponding `*_changed` flags.
A missing comparison is blank in the all-cell CSV.

For each completed trajectory, the JSON and CSV keep a count of the
samples in the final window, the two timestamps bracketing its left
edge, and the minimum and maximum of each coordinate. A point may end
inside the sink box yet fail the dwell test. Reopening checks both
extrema against the box, along with the times and counts. This check
covers the stored samples. It cannot exclude an excursion between them.

`study.dwell_evidence` counts completed trajectories over all stages.
Earlier records without these bounds report `unavailable`. A resume
preserves each earlier stage. A replay recomputes all recorded stages
and saves new bounds for the completed trajectories.

| Status | Label | Interpretation |
|---|---:|---|
| `consistent` | Positive | Same candidate sink in all three windows |
| `unresolved` | 0 | No common assignment, including insufficient dwell |
| `failed` or `incomplete_output` | 0 | An integration failed or the stored data cannot support a classification |
| `unsampled` | -1 | Spatial refinement omitted this point in at least one stage |
| `pending` | -1 | Further stages are required |
| `no_targets` | -1 | The supplied search located no qualifying sinks |

**Finding targets.** Provide full starting states in `guesses` or sample
a box uniformly using `starts` and a SplitMix64 `seed`. By default the
search uses 32 draws when there are no guesses and zero extra draws when
there are guesses. The search accepts at most 400 starts. Inspect
`record["search"]` for the initial states, failed Newton solves, unstable
and unresolved candidates, repeated roots, eigenvalues and residuals.
The Newton tolerance is $10^{-10}$. A candidate needs a residual infinity
norm at most that small, every eigenvalue's real part below
`-stability_tol`, and a local Newton correction of at most one percent
of the smallest classification radius in infinity norm. In each
coordinate the duplicate tolerance is the smaller of one thousandth of
the radius and $10^{-8}\max(1,|x|)$. Distinct sink boxes must be disjoint.
The default `stability_tol` is $10^{-6}$ in inverse model time.

The model must be a self-contained, planar, autonomous polynomial ODE.
The axes contain at most 400 initial states per stage. With `refine=True`
both lengths must be odd. Each stage refines mixed or unresolved corners
independently. A homogeneous set of corners can miss a small basin.
A search can also miss sinks. In particular, `no_targets` cannot rule
out a periodic attractor. This experiment assesses only attraction to
the selected equilibria within the observed windows.

**Recovery and comparison.** You can also [inspect or resume a study from the command line](simulation.md#recover-a-study-from-the-command-line).
Every completed stage publishes a verified
JSON checkpoint. On interruption `resume()` repeats the unfinished stage.
Each new file preserves its predecessor. Inspect and compare with
`read_basins` without executing the model. Resume and replay require
trusted source. Resuming requires the same effective settings, engine
binary, API, XPP Lab and NumPy versions. `replay()` repeats the recorded
search and stages and checks the shared outcomes exactly, including
dwell bounds when both stages contain them. `compare()` counts changes
to numeric labels only among `classified_pairs` with consistent
assignments and identical ordered targets. Use `changed_status` to
check changes in coverage separately.

The [curved-boundary example](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/curved-basins)
checks every endpoint and label against the closed form.
The [MCP tools](../agents.md#explore-attraction-to-equilibria) read and
write the same archives.

### Return visits to a section

A trajectory outside the selected sink boxes can revisit a section at
similar intervals. Use `run_returns` to examine only cells marked
`unresolved` after three complete basin integrations. It retains the
original basin record and writes a separate archive. A `repeatable`
result describes a finite set of crossings under stated tolerances.
It cannot establish that an orbit is periodic or attracting.

```python
from xpplab.basins import run_basins
from xpplab.recurrence import run_returns, read_returns

model = """s=x*x+y*y
g=(s-.25)*(1-s)
x'=g*x-y
y'=g*y+x
@ total=64,dt=.03125,maxstor=10000
done
"""
basins = run_basins(model, {"x": [0, 1], "y": [0, .125]},
                    guesses=[{"x": 0, "y": 0}], radii=[.005, .005], dwell=1)
first = run_returns(basins, "y", level=0, direction="rising", intervals=4,
                    min_speed=.2, min_excursion=.1, time_tolerance=.001,
                    state_tolerance={"x": .001, "y": .001}, max_cells=1)
assert first.counts["unrun"] == 1
visits = read_returns(first.path).resume()
assert visits.counts["repeatable"] == 2
assert visits.record["basins"] == basins.record
assert visits.compare(visits.replay())["same_results"]
```

Here the outer circle rotates with angular speed one. A positive
crossing of $y=0$ occurs once per turn, so the exact interval is $2\pi$.
Other systems can have multiple oriented crossings per cycle. The
reported `mean_return_time` averages the tested intervals and makes no
claim about a fundamental period.

For each eligible initial state the C engine runs the original three
step and duration settings twice, with output every step. The ordinary
trace must reach the original stored endpoint. XPPAUT section output
must match the independently counted oriented brackets. The archive
retains the last `intervals + 1` hits with both coordinates, adjacent
ordinary samples, the transverse derivative and each interval's
section-axis extrema.

- Each final half must contain all requested intervals. A return must
  recur within one observed interval plus the time tolerance of the end.
  Each interval needs at least eight integration steps and an excursion
  of at least `min_excursion` on both sides of the plane.
- Both the signed right-hand side and the bracket slope must reach
  `min_speed` in the chosen direction. An exact endpoint hit needs a
  following sample strictly on the other side. The recorded crossing
  must agree with linear interpolation of the time and both states
  within one quarter of their tolerances, with margin for binary32 storage.
- The total spread across all checked intervals must fit
  `time_tolerance`. Each coordinate's total spread across the hits must
  fit the corresponding `state_tolerance` in that state's units. Inspect
  `summary.reasons` for individual stages and `summary.disagreement` for
  step or duration dependence.

[Check the saved cell counts from the command line](simulation.md#recover-a-study-from-the-command-line)
or use the Python reader. Both inspect the data without running the model.
Execute `run_returns`,
`resume` and `replay` only on trusted sources. Resume requires the same
engine binary, API, XPP Lab and NumPy versions. The first three completed
cells, every eighth cell and the end of each batch publish checkpoints.
An interruption can leave recent work to repeat. The CSV includes all
original cells, marking skipped cells `excluded` and eligible unfinished
ones `unrun`. `no_targets` means no eligible complete trajectories.

The [finite-returns experiment](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/finite-returns)
shows an unstable circle and a slowly decaying spiral that can pass
every finite return check. The [MCP tool](../agents.md#check-late-returns)
shares these archives and thresholds.

## Boundary-value problems

```python
m = xs.load("cable.ode")    # v'' = v, with bndry v-1 and bndry v'
sol = m.bvp()               # shooting from the initial values as a guess
m.get("VX")                 # the initial slope that solves it
```

For models with `bndry` statements, `bvp()` runs XPPAUT's shooting method
over [T0, T0 + total]. On success the initial conditions hold the solution's
and the solution is returned.

## Animations and 3D

```python
m = xs.load("pend.ode")
m.run(total=20)
ani = m.animation("pend.ani")   # parsed and evaluated by XPPAUT
ani.frame(100)                  # the shapes at row 100: lines, ellipses, ...
ani.plot(100)                   # one frame with matplotlib
ani.save_gif("pend.gif")        # an animated GIF (needs Pillow)
ani.nullclines("u", "v")        # what the file's xnull and ynull lines draw
ani.grab(.5, .5, .2, .8)        # drag a grab point; runs if the file says runnow=1

xs.load("lorenz.ode").run().plot3d("X", "Y", "Z")
```

Each shape has its coordinates in the animation's window
(`ani.window`, 0..1 unless the file says `dimension`) and a matplotlib
colour.
