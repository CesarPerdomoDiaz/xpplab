# Can a fitted relaxation rate predict a return gap?

A first-order system relaxes toward a prescribed drive. Fit its rate
from independent releases at zero drive, then predict the response to
a drive that rises and falls. The carried state creates a visible loop
even though there is exactly one attracting equilibrium at every drive.

## Reproduce the experiment

Use the XPP Lab Python package, the default C engine, NumPy and SciPy.
From the checkout run

```sh
python examples/studies/ordered-calibration/study.py --interrupt --plot
```

`--interrupt` asks a disposable child process to exit abruptly after
a real integration during the second optimizer start. The main process
keeps the first checkpoint and a trace of that unfinished solve. Only
the copied JSON supplies the restart state. Omit the flag for a planned
pause after the first start. `--plot` adds `prediction.png` and requires
Matplotlib. Omit it for a data-only run. Set `--output` to select a
different parent directory.

The script prints the location of `record.json` in a fresh directory.
The report names the interrupted study, both replays, the resumed fit,
the validation control and all ordered paths. It also lists software
versions, the engine and source digests and SHA-256 checksums of the
other files beside it. Keep the directory together. Run its copy of
`study.py` with a new `--output` directory to repeat the experiment.

Inspect a directory of saved studies with
`python -m xpplab.recover "<run directory>"`. Inspection reads the
archives without executing the model. Resume and replay require trusted
source. A calibration restart requires the original software versions
and engine binary. The MCP tools `calibration_study` and `sweep_study`
can inspect, compare, resume and replay their respective JSON files.

## The inverse problem

Use dimensionless time and state $x$ with fixed drive $a$ on each
interval. The governing equation and exact solution are

$$
\dot x=b(a-x),\qquad x(t)=a+(x_0-a)e^{-bt}.
$$

Generate measurements from the exact solution with $b=1.25$ and $a=0$.
Each record has eight observations at $t=0.25,0.5,\ldots,2$. Add
independent zero-mean Gaussian errors with the absolute standard deviations
in the table. Draw them in row order from NumPy PCG64 with seed `20261229`.

| Use | Known initial state | Standard deviation |
|---|---:|---:|
| Training | 1 | 0.004 |
| Training | −1.25 | 0.006 |
| Validation | 0.75 | 0.005 |

Fit $b$ over $[0.25,3]$ from guesses 0.4, 2.5 and 1. Each optimizer
evaluation uses RK4 with step $1/32$. Saved samples are spaced by 0.125,
so observation times lie on the stored grid. For a training measurement $y_i$, let
$p_i=x_{0i}e^{-bt_i}$. Minimize the half sum of squared standardized
errors. The exact gradient is

$$
F'(b)=\sum_i \frac{-t_i p_i (p_i-y_i)}{\sigma_i^2}.
$$

For this draw each observation has the sign of its initial state.
The individual preferred rates $r_i=-\log(y_i/x_{0i})/t_i$ lie between
1.2100 and 1.3207. Below this bracket the gradient is negative, above
it the gradient is positive. Throughout the bracket,
$\max_i t_i(\max_j r_j-\min_j r_j)<\log 2$ implies
$2|p_i|>|y_i|$. Each curvature term
$t_i^2p_i(2p_i-y_i)/\sigma_i^2$ is therefore positive. Bisection gives
the unique optimum of the continuous problem for these measurements.

The script compares the fitted rate and the weighted sensitivity
$-t_i p_i/\sigma_i$ with this independent calculation. Known independent
errors give the local linearized variance
$[\sum_i (t_i p_i/\sigma_i)^2]^{-1}$. This describes the fitted rate
under the stated noise assumptions. A single draw cannot establish
repeated-sample coverage.

## Check the prediction

The held-out release starts from its own known state. The negative
control increases every validation measurement by 0.25, or 50 standard
deviations. This must change the validation score while preserving all
optimizer attempts, predictions, sensitivities and fitted parameters.

For the ordered test start at $x=-0.5$. Hold each drive from $-0.5$
to $0.5$ in steps of $0.125$ for $T=0.5$, then return without repeating
the turnaround. These 17 visits form one prediction. They never enter
the fit. Use the full-precision endpoint of each hold as the initial
state of the next. With $q=e^{-bT}$ the exact state and derivative
$D_j=\partial x_j/\partial b$ obey

$$
x_j=a_j+q(x_{j-1}-a_j),\qquad
D_j=q[D_{j-1}-T(x_{j-1}-a_j)],\quad D_0=0.
$$

At zero drive subtract the outbound endpoint from the return endpoint.
Both depend on one fitted rate. The local standard error of their
difference is $|D_{\rm return}-D_{\rm out}|\operatorname{se}(b)$.
It excludes future measurement noise and model error. Two additional
sweeps at $b\pm10^{-4}$ check the derivative by central differences.

`prediction.csv` records both exact predictions, the binary64 solver
endpoint, binary32 stored value, derivative and local standard error.
To check RK4, set $z=b\,\Delta t$ and
$R=1-z+z^2/2-z^3/6+z^4/24$. Here $0<R<1$ and $|x-a|\le1$.
The exponential remainder bounds the local error by $z^5/120$.
Accumulating it under contraction bounds the global discretization
error by $z^5/[120(1-R)]$. The script adds a floating-point allowance
and checks sample storage separately.

## Observed results

| Quantity | Value |
|---|---:|
| Fitted rate | 1.24747589 |
| Continuous optimum | 1.24747601 |
| Local standard error of rate | 0.00451644 |
| Held-out standardized RMS error | 1.00639 |
| Shifted validation RMS error | 50.29907 |
| Exact center gap at the fitted rate | 0.25307213 |
| Exact center gap at the generating rate | 0.25256353 |
| Local standard error of the center gap | 0.00091096 |
| Largest sensitivity discrepancy | $9.12\times10^{-9}$ or less |

The center gap fell to 0.00171324 with a four-unit hold and below
$10^{-8}$ with a sixteen-unit hold. Resetting the state to $-0.5$ at
every visit gave exactly zero gap. These controls identify finite-time
lag. For any fixed drive and positive rate, the only equilibrium is
$x=a$ with derivative $-b<0$.

Halving the step from $1/8$ to $1/16$ to $1/32$ reduced the largest
endpoint error by factors of 17.08 and 16.53. The final error was
$3.74\times10^{-9}$ or less. The fine sweep paused after visit 11,
verified its prefix and completed the return leg. Independent replays
matched the interrupted calibration prefix, the full resumed fit and
the resumed sweep. Repeating the copied script with a planned pause
produced the same final fit and sweep.

The Windows run used Python 3.12.10, XPP Lab 0.3.0, NumPy 2.5.5,
SciPy 1.18.1 and the C engine at API 33. The following SHA-256 digests
identify the executed files with LF line endings for the source.

| File | SHA-256 |
|---|---|
| Engine DLL | `f2dd13d28905fe45d8467fc8c49a668dbf605acfe94e8905e2a6afe9b1c77de3` |
| relax.ode | `80344d027942589204d00c62205f8695e84320e47106df8fba682eb93a4e8818` |
| study.py | `b9f3035915571cf0461cb152cba4d6baa9af007253034f2bcf0832b93dc8e89c` |
