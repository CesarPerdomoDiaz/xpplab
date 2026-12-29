# Can the Rust equilibrium solver resolve stability?

The opt-in Rust `equilibrium` command classifies a local Newton candidate in
an autonomous continuous model with one through eight states. The same
check applies at each equilibrium on a Rust branch. The C engine remains
the default. Rust rejects discrete maps here, including the six-state
negative-multiplier control in the [tests](../crates/core/tests/equilibrium_stability.rs).

Read `stability` before interpreting the raw `eigenvalues`. A value of
`nonhyperbolic_or_unresolved` means the calculation cannot distinguish
a marginal mode from a numerical ambiguity. The returned state,
residual, iterations, measured Jacobian and modes remain available.
The Python Rust backend reports `stable is None` in this case.

## Exact controls

Take an upper triangular real matrix $T$ of order $k$ with diagonal
$a+jb$ for $j=0,\ldots,k-1$ and ones immediately above the diagonal.
Let $S=I+s\,e_k e_1^T$ and $B=STS^{-1}$. The real block matrix

$$
A=\begin{pmatrix} B&-2I\\2I&B\end{pmatrix}
$$

has eigenvalues $a+jb\pm 2i$. With $k=4$, $s=1$, $a=2^{-17}$
and $b=-2^{-12}$, the complex state $(1,0,0,1)$ rotates at angular
frequency two and grows at rate $a$. The previous Rust calculation
reported a saddle but found only one growing mode. A real system
requires the conjugate mode as well. Interleaving real and imaginary
coordinates and setting $a=-2^{-17}$ produced a false saddle on a
decaying system. At $a=0$ the exactly neutral pair could also give a
resolved verdict.

The [reproduction](../crates/core/tests/equilibrium_stability.rs) compares
against the known diagonal of $T$, including the number of growing modes.
These are Windows x86-64 results from Rust 1.90.0, using the same driver
against revision `dd4ff7a` and the guarded build. The difficult cases are
deliberately overrepresented. The counts measure this grid only.
A native Python comparison packed the residual, iteration count,
state, row-major Jacobian, real parts and imaginary parts for all
803 cases. All 422,864 bytes matched the earlier build.

| Family | Cases | Earlier wrong categories | Earlier withheld | Guarded resolved | Guarded withheld |
|---|---:|---:|---:|---:|---:|
| Closely spaced complex pairs, 6 or 8 states | 432 | 103 | 49 | 30 | 402 |
| Closely spaced real modes, 4, 6 or 8 states | 120 | 35 | 21 | 16 | 104 |
| Separated from the axis, 4, 6 or 8 states | 216 | 0 | 0 | 216 | 0 |
| Repeated real eigenvalues with unit superdiagonal, 2–8 states | 35 | 0 | 0 | 35 | 0 |
| Total | 803 | 138 | 70 | 297 | 506 |

The earlier verdicts included 15 false stable labels on saddles and 72
resolved labels on neutral systems. Another 27 rows had the correct
category and an incorrect count of growing modes. All 297 guarded
verdicts matched both checks. This conservative test also
withheld 271 cases whose previous category and count were
correct. The complex grid changes the state order, shear and clock
scale, including factors $1/256$ and $256$.

An additional check mixed all eight coordinates using $DHAH^T D^{-1}/8$.
Here $H$ is the third Kronecker power of the two by two matrix with
rows $(1,1)$ and $(1,-1)$. The diagonal entries of $D$ are powers of
two with exponents $w(0,1,-1,2,-2,0,1,-1)$. For each $w$ in
$\{0,1,6\}$, use all combinations of $a\in\{-1,\pm1/8,\pm2^{-17},0\}$,
$b\in\{-1/4,-2^{-12}\}$, $s\in\{0,1,16\}$ and clock factors
$1/256,1,256$. Of 108 cases per width the guard resolved 72, 66 and
zero respectively, with no error among those 138 verdicts. Extreme
coordinate scaling can remove useful resolution.

## How the check works

1. Preserve the existing one-sided slope checks and the centered Jacobian
   $J$ at the finer of two perturbations. Compare with the coarser Jacobian
   $J_c$ and a separate forward-mode derivative $J_d$. Unsupported
   automatic differentiation withholds the stability verdict.
2. While forming derivatives, track how large the opposing terms in
   each sum are. For example, at zero, `x'=(1e15+2*x)-1e15-x` gives
   a numerical slope of $-1$ and a dual derivative of $+1$. Both
   methods can give $-1$ for `x'=(2^60*x+2*x)-2^60*x-x` despite the
   real-arithmetic derivative $+1$. Folding `2^60+2-2^60` into one
   literal can hide the same loss. The compiler records that scale
   separately and propagates it through called functions. The original
   stack instructions and register plans are unchanged.

   A unit-scale cancellation can also hide a large error under subsequent
   rescaling. For example, `2^60*((x+2^(-60)*x)-x)-.5*x` has exact rate
   $+0.5$ but both slopes can give $-0.5$. In the opposite direction,
   `2^60*(sqrt(2)^2-2)*x-.5*x` has exact rate $-0.5$. On this host the
   folded coefficient gave $+511.5$. The check estimates how much
   multiplication or division can amplify the cancellation before
   testing stability of the complete matrix.
3. Write $M=\max(1,\max |J_{ij}|)$, $n$ for the state count and
   $\varepsilon$ for binary64 machine epsilon. The estimated perturbation
   in maximum absolute row sum is
   $$
   \delta=\|J-J_c\|_\infty+\|J-J_d\|_\infty
      +64n\varepsilon(M+CG).
   $$
   For every pair of opposing summands, take the smaller absolute
   value. $C$ is the maximum of these values after scaling.
   Runtime value terms use the scale $\max(1,\|x\|_\infty)$
   as divisor. Derivatives and folded literals use their measured
   magnitudes. For multiplication $uv$ use the local factor
   $\max(|u|,|v|)$ and for division $u/v$ use $\max(1,|u/v|)/|v|$.
   Treat each factor as at least one. Multiply consecutive factors
   in instruction order, starting over at each explicit addition,
   subtraction or new equation. Use the largest observed product in
   each of two passes, literal folding and runtime differentiation.
   $G$ is the product of those two maxima. This catches losses amplified
   by two successive factors of $2^{30}$ as well as a single $2^{60}$.
   Keep the existing exclusion band
   $2\varepsilon^{2/3}M$ on the real parts.
4. For three or more states reuse the computed complex triangular
   Schur form $H$ and basis $Q$. For the scaled input matrix $A_s$,
   include the residual $A_sQ-QH$ and estimate the inverse basis norm
   from $\|Q^*\|_\infty/(1-\|I-Q^*Q\|_\infty)$. A nonpositive
   denominator or nonfinite bound withholds the verdict. Using
   $L=\max|J_{ij}|$ (or one for a zero matrix), $A_s=J/L$ and
   $g=\|I-Q^*Q\|_\infty$, the radius used in step 5 is
   $$
   \rho = \frac{\|Q^*\|_\infty}{1-g}
       \left(\|A_sQ-QH\|_\infty + \|Q\|_\infty\frac{\delta}{L}\right).
   $$
5. On each half of the imaginary axis, bound the absolute row sums of
   $(iyI-H)^{-1}$ by back substitution. Starting at the last row, use
   $r_j=(1+\sum_{l>j}|H_{jl}|r_l)/d_j$. The distance lower bound
   $d_j$ is $|\Re H_{jj}|$ or, for a diagonal value on the opposite
   half-axis, $|H_{jj}|$. Require the product of the transformed
   perturbation estimate and every row bound to be strictly below one.
   Within this estimated perturbation no eigenvalue can cross the
   imaginary axis. One and two states keep their closed-form spectra
   and use the scalar or two-row form of the same test.

This is a numerical screen. The observed derivative spread cannot bound
all truncation and rounding errors. A small residual alone does not
prove existence, uniqueness or proximity to an exact equilibrium.
An ill-conditioned basis or a large cancellation later attenuated by
another operation can withhold a valid classification. The estimates
$C$ and $G$ can combine unrelated operations. The estimated gain
can miss amplification across functions or intervening sums. This
calculation does not propagate an interval through each operation.
Individual mode values can be inaccurate even when the count is reliable.
The check does not classify nonlinear dynamics on a center manifold.

## Branches and saved reports

Adaptive branch tracing now requires resolved signs on both sides
before refining an oscillatory crossing or a real zero candidate.
One unresolved sample can lie between the resolved neighbors. The
reported `after_step` still identifies an adjacent pair. Longer
unresolved stretches or a missing flank can hide a genuine crossing.
Tangent-based fold detection remains separate. All seven comparison
runs retained their crossing coordinates. The complete fold, oscillator and
transcritical branch reports were byte-identical. Two Goodwin runs,
Morris–Lecar and the square prism changed only the stability label
at the localized crossing, which now reads as unresolved.

The switch routine checks the same verdict on each corrected regular
daughter, including each initial probe. For example, with
`x'=(2^60+2-2^60)*x+x*(a-x*x)`, the true rate at zero is $2+a$.
Constant folding can make the rate appear to be $a$. Near $a=0$
the old calculation reported a real zero candidate and produced a
pitchfork-like family. The guarded branch keeps the raw measurements,
withholds the crossing label and refuses to publish the daughter arms
when asked to switch directly.

The Python `extend_equilibrium_switch` check reproduces work counts
as well as numerical values. An earlier report with four points per arm from
`dd4ff7a` on [the pitchfork](../fixtures/equilibrium-switch.ode)
recorded 2,205 work units. The new build recorded 2,289. Replaying
the old report failed the strict prefix check. A new report
extended to ten points in either transport direction. Recompute the
initial switch with the same build before extending an older analysis.

## Work and reproducibility

Each equilibrium reserves one extra forward derivative pass per state.
The cost is `n * model.rhs_work_units()` in the existing analysis
budget, including when a derivative proves unavailable. The same
operation may exhaust that budget sooner. Source and evaluation caps,
the work charged per ordinary RHS call and Newton tolerances are unchanged.
The compiler retains two binary64 magnitudes per model and uses temporary
summaries for up to 64 user functions, the existing limit.
The 84 trials in [the switch experiment](equilibrium-switch.md) matched
their earlier scientific results, including the 24 refusals. The maximum
work count rose from 18,225 to 18,825.

All 206 original sources plus Goodwin matched the earlier inspection
and acceptance records. All 135 accepted originals and Goodwin
produced byte-identical short-grid stack CSV. All 106 register-eligible
originals and Goodwin also matched their stored CSV fingerprints.
Using source defaults on all 136 accepted models in each mode reproduced
the earlier exit status, standard output and diagnostics byte for byte.
Those runs included refusals, storage limits and state bounds. The two
modes both completed 94 cases and returned identical CSV for each.
The five [register benchmark](../bench/registers.py) models matched
all 1,010 archived binary64 RHS vectors and all five 301-row trajectories
in both modes. The full 10,001-row Goodwin and square-prism trajectories
also matched. Converting those seven trajectories to binary32 reproduced
their stored C fingerprints.

A separate check asked for an equilibrium from each of the 136 accepted
sources using its initial conditions. Both versions returned 71 candidates.
The earlier build classified 63 and withheld eight. The guarded build
classified 59 and withheld 12. The four additional refusals involved
unsupported or undefined derivatives (`chua`, `ecofilip`, `bob`, `brper`).
A small individual derivative need not make stability uncertain.
For example, one diagonal entry in `pp.ode` was about
$6.66\times10^{-16}$ at the computed candidate. The guarded result
was stable as expected from the full Jacobian at $(1/3,2)$ with
eigenvalues $(-1\pm i\sqrt{7})/2$. This corpus check measures coverage.
The analytic tests above measure correctness.

### Measured cost

Each release run times 10,000 scalar solves, 10,000 planar solves, 4,000
Lorenz solves and 300 solves for each eight-state flow after 20 warmups
per model. The driver uses precompiled models and times equilibrium
search, linearization and classification together. This Windows x86-64
host was shared. The bracketed values are inclusive quartiles. The first
ratio compares guarded to earlier times over 17 pairs in alternating
order. The last column compares two runs of the guarded binary over
seven pairs to show the timing variation.

| Model | Earlier median µs | Guarded median µs | Paired median [Q1, Q3] | Same binary [Q1, Q3] |
|---|---:|---:|---:|---:|
| Scalar Newton solve | 11.772 | 12.641 | 1.13 [1.05, 1.14] | 0.96 [0.80, 1.03] |
| Two-state oscillator | 4.549 | 5.078 | 1.11 [1.02, 1.29] | 1.06 [0.97, 1.08] |
| Lorenz at the origin | 11.052 | 11.919 | 1.10 [0.95, 1.20] | 1.02 [0.90, 1.19] |
| Separated eight-state flow | 75.885 | 91.491 | 1.33 [1.01, 1.45] | 0.95 [0.92, 1.03] |
| Clustered eight-state flow | 94.769 | 113.603 | 1.15 [1.00, 1.33] | 0.98 [0.90, 1.01] |

All five paired medians suggest extra cost. Large same-binary variation
prevents a precise estimate. The apparent overhead of about 33% on
the separated eight-state example has a particularly wide spread.

### Running the checks

From `rust/`, run

```sh
cargo build --locked --offline --release -p xpplab-core -p xpplab-cli -p xpplab-native
cargo test --locked --offline --release -p xpplab-core --test equilibrium_stability -- --include-ignored --nocapture --test-threads=1
```

For a side-by-side comparison, first save a release library and CLI
from `dd4ff7a`. To run the same driver against either library, set
`CORE` to that build's `libxpplab_core.rlib` path. The earlier library
prints the sign failures, then stops at the expected failed assertion.

```sh
rustc --edition 2021 --test -C opt-level=3 --extern "xpplab_core=$CORE" crates/core/tests/equilibrium_stability.rs -o eq-test
./eq-test compare_signs_with_analytic_controls --nocapture
./eq-test time_equilibrium --ignored --nocapture --test-threads=1
```

From the repository root, with `PREVIOUS` set to the older CLI, run

```sh
python rust/qualification/register_corpus.py --cli rust/target/release/xpplab-rs --previous "$PREVIOUS" --out register-check.json
python rust/qualification/equilibrium_switch.py --cli rust/target/release/xpplab-rs --out switch-check.json
```

Append `.exe` to Windows executable paths. Use temporary output paths
to keep the frozen receipts unchanged.
