# Does a return gap establish hysteresis?

A parameter visits the same values twice, increasing and then decreasing.
At the same parameter, two distinct endpoints can reflect coexisting
attracting states or merely a slow response to changing inputs. This
experiment separates those explanations for two scalar problems with
independent analytical solutions.

```sh
python examples/studies/ordered-sweep/study.py --output results/ordered-sweep --plot
```

Run from the checkout with NumPy, the XPP Lab Python package and the C
engine available. Omit `--plot` to run without Matplotlib. The script prints
a fresh `record.json` path. Its directory contains both model files, a
copy of the script, each study and all requested visits in CSV. Run the
copied script with a new output directory to repeat the experiment. The
manifest includes SHA-256 hashes of the files beside it. The optional
figure shows the analytical bistable interval in gray.

## Protocol

Each simulation holds the parameter $a$ constant for a duration $T$.
One trial's full-precision final state initializes the next. The clock
returns to zero at every trial. The first leg runs from $-0.5$ to $0.5$
in increments of $0.025$. The second visits the same values in reverse,
excluding the shared turnaround. This gives 81 simulations and 40 pairs.
For each repeated coordinate the plotted gap is

$$
g(a)=x_{\rm return}(T;a)-x_{\rm outbound}(T;a).
$$

The paired differences use the stored binary32 values. Each JSON record
also includes the binary64 solver endpoint, the actual parameter and
the next initial state, so the state chain can be checked without
rounding it through the output table. The principal experiment pauses
after 43 visits. Recovery recomputes and compares all 43 before adding
the final 38. A separate exact replay checks the entire path.

Reopen a trusted folder from Python by replacing the path below.

```python
from pathlib import Path
import json
from xpplab.sweeps import read_sweep

report = Path("path/to/record.json")
data = json.loads(report.read_bytes())
def saved(name):
    return read_sweep(report.parent / data["results"][name]["study"])

held = saved("held")
print(held.counts, held.return_gaps)
print(held.compare(saved("reset")))
assert held.record["verified"] == 43
assert held.compare(held.replay())["same_results"]
```

Reading and comparing are passive. Explicit replay and resume execute
the saved model. A failed trial stops the path, and the remaining visits
remain unrun. A requested period can remain unresolved even when a
trajectory completes. A later visit still carries the trajectory's end
state in that case.

## Cubic control

The first model has $x'=a+x-x^3$. Equilibria satisfy $x^3-x=a$, and the
derivative $1-3x^2$ is negative at the outer roots. Simultaneously
setting the velocity and derivative to zero gives the fold magnitudes
$A=2/(3\sqrt 3)\simeq 0.38490018$. For $|a|<A$, let
$\theta=\arccos(a/A)/3$. The high and low attracting roots are
$2\cos(\theta)/\sqrt3$ and $2\cos(\theta+2\pi/3)/\sqrt3$. For $|a|>A$
there is one attracting root,

$$
x_*=\operatorname{sign}(a)\frac{2}{\sqrt3}
     \cosh\!\left(\frac{\operatorname{arcosh}(|a|/A)}{3}\right).
$$

No coordinate is exactly a fold. The initial state is $-1.25$. On a
sufficiently slow ascent the trajectory should follow the lower root
while it exists. On the way down it should follow the upper root. The
program checks those targets independently of the integration and
also evaluates the residual $|a+x-x^3|$ at every solver endpoint.
The tests independently find the attracting polynomial roots using
`numpy.roots`.

| Duration $T$ | Step $h$ | Increment in $a$ | Positive sign switch | Max distance to static target | Max residual |
|---:|---:|---:|:---|---:|---:|
| 2 | 1/16 | 0.025 | [0.450, 0.475] | 1.793 | 0.797 |
| 10 | 1/16 | 0.025 | [0.400, 0.425] | 1.614 | 0.0394 |
| 80 | 1/16 | 0.025 | [0.375, 0.400] | 1.42e−11 | 3.87e−12 |
| 80 | 1/32 | 0.025 | [0.375, 0.400] | 1.42e−11 | 3.87e−12 |
| 160 | 1/32 | 0.025 | [0.375, 0.400] | 1.98e−14 | 1.11e−14 |
| 80 | 1/32 | 0.0125 | [0.375, 0.3875] | 9.46e−12 | 2.58e−12 |

The short holds switch beyond the true fold. Their large distances to
the static branch measure finite-time lag. They do not measure solver
error. At $T=80$, halving the step with fixed output spacing $1/4$
and then doubling the duration left the stored values unchanged.
Halving the parameter increment narrowed the bracket containing the
analytic fold. The largest stored error in the long-hold cases was
$5.79\times10^{-8}$ or less. The long-hold acceptance criteria are
$10^{-9}$ each for endpoint distance and residual, with one binary32
machine epsilon for the stored values.

The descending-first experiment starts from $+1.25$ and produces the
sign-reflected path. The return gap at zero changes from $+2$ to $-2$.
Resetting to $-1.25$ at **every** visit makes all paired gaps vanish.
Reset can hide coexisting stable states.

## Unique-equilibrium control

The second model has $x'=a-x$. Its unique equilibrium $x=a$ attracts
every solution. Use the exact map

$$
x_{\rm next}=a+(x_{\rm previous}-a)e^{-T}
$$

at each visit, starting again from $-1.25$. A shorter hold leaves a
visible dependence on the previous parameter.

| Duration $T$ | Gap at $a=0$ | Largest absolute gap | Maximum solver endpoint error |
|---:|---:|---:|---:|
| 1/8 | 0.383351 | 0.847081 | 2.74e−9 |
| 1 | 0.029099 | 0.290459 | 2.25e−9 |
| 8 | 1.68e−5 | 2.60e−4 | 1.64e−11 |
| 32 | 6.33e−16 | 6.33e−16 | 2.39e−15 |

At step $h=1/32$ the RK4 contraction is
$q=1-h+h^2/2-h^3/6+h^4/24$. The interval $[-1.25,0.5]$ is invariant
for the exact and numerical updates. Hence $|x-a|\le1.75$. The one-step
exponential Taylor remainder is at most $1.75h^5/120$. Summing previous
errors with weights $1,q,q^2,\ldots$ bounds the exact-arithmetic global
error by $1.75h^5/(120(1-q))$ even as the parameter changes.
The script adds $64N$ binary64 machine epsilons over $N$ steps as a
regression allowance for rounding, plus one binary32 machine epsilon
for stored observations. The tests also sum all earlier forcing
contributions directly with their exact exponential weights.

The measured gap becomes comparable with floating-point error at
$T=32$. Evidence of a gap alone does not establish equilibrium
multiplicity. Check the duration, step, parameter spacing and reset
protocol, and use an independent equilibrium calculation.

## Reproduction

The Windows development run used Python 3.12.10, NumPy 2.5.5, XPP Lab
0.3.0 and the C engine at API 31. The 12 complete studies contain 1,052
visits. The copied script and models reproduced every accepted state,
measurement, diagnostic and CSV table. Random output names and paths
are outside the numerical comparison. The script and model digests
below identify the executed files with LF line endings.

| File | SHA-256 |
|---|---|
| Engine DLL | `e64cc8f9a0e4e46eb3c94f6977c456f20a73869df9254fce6b1545a80b8c31ad` |
| cubic.ode | `abb9f9c534d996a4073572b5205d147e518291a919eeeec401c7ab8ba146a966` |
| lag.ode | `a125a7fb48538dbc9cefbc12f9a533e4877c40df3b45479ff7f99422793e3405` |
| study.py | `1590043b0caac6f8c549f2b49e4d416ece36c1e402a729ccce1488fb8e395d2c` |
