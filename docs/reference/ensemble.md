# ensemble

Run a noisy model many times and keep the mean and the variance of every
column at each time.

## Syntax

```
ensemble
ensemble N
```

- **In the app:** Run > Analyse the run > **Ensemble of noisy runs** (XPPAUT's
  *Numerics > stocHastic > Compute*).
- **In Python:** `ens = m.ensemble(400)`; `ens.mean`, `ens.variance` and
  `ens.std` are runs. For checked fixed-horizon sampling, use
  `result = m.estimate_ensemble(400, seed=17)`.

## Description

A model with noise (`wiener`, `ran()`) gives a different run each time.
`ensemble N` runs it `N` times from the same initial values, the random
numbers going on from one run to the next, and keeps the mean and the
variance of every column at each output time, as XPPAUT's batch mode does
with `@ stoch=1`. The last of the runs stays as the current run.

In the app the result is a table of `T`, then `X_mean` and `X_var` for
each column `X`; the Analysis window draws a mean with a band of one
standard deviation.

## Examples

### The Ornstein-Uhlenbeck process

The Ornstein-Uhlenbeck process, dx = −θx dt + σ dW with θ = 1 and
σ = 0.5, starts at x = 2. Its mean decays as 2e^(−t), and its variance
grows to σ²/(2θ) = 0.125.

1. [Open the Ornstein-Uhlenbeck process](example:classics/ornstein_uhlenbeck.ode).
2. [Run it 400 times](cmd:ensemble 400), and write the table with
   `export ens.csv analysis`.

```
ensemble 400
export ens.csv analysis
```

```python
import numpy as np
import xpplab as xs

m = xs.load(xs.example("classics/ornstein_uhlenbeck"))
m.run()                       # as the app does on opening the model
ens = m.ensemble(400)
t, mean, var = ens.mean.t, ens.mean["X"], ens.variance["X"]
```

The command window says "Ensemble of 400 runs: 501 times." Against the
formulas:

| t | mean | 2e^(−t) | variance | 0.125 (1 − e^(−2t)) |
|---|---|---|---|---|
| 1 | 0.753 | 0.736 | 0.1204 | 0.1081 |
| 2 | 0.288 | 0.271 | 0.1224 | 0.1227 |
| 5 | 0.026 | 0.013 | 0.1387 | 0.125 |

How to read it. The averages follow the formulas within what 400 runs can
show: the standard error of the mean is √(0.125/400) ≈ 0.018, and the
largest difference in the mean, 0.045, is about two and a half of those.
The variance after t = 3 averages 0.131, 5% above 0.125. More runs bring
both closer, as one over the square root of their number.

The Python block gives the app's table exactly, number for number: it
runs the model once first, as the app does when it opens a model, so the
random numbers are at the same place when the ensemble starts.

## Settings

| Setting | Where | Meaning | Advice |
|---|---|---|---|
| `N` | the command; `trials` in Python | The number of runs (at least 2). | 50 in the app at first, then the number given last. Hundreds for a smooth mean, thousands for a variance to a few per cent. |
| **The method and step** | `set meth=... dt=...` | How each run is integrated. | Euler with a small step, as XPPAUT's noise needs. |

## Results

- **The Analysis window** draws each column's mean with a band of one
  standard deviation; *Show* switches to another column, or to a
  variance. The other windows keep the last of the runs. The mean and the
  variance equal what XPPAUT's batch mode writes with `@ stoch=1` and
  `@ stoch=2`.
- **The table** has `T`, `X_mean` and `X_var` for each column;
  `export FILE.csv analysis` writes it.
- **In Python** `m.ensemble()` returns an `Ensemble`: `mean` and
  `variance` as runs, and `std`.

## More about

**Noise in XPPAUT.** A `wiener w` statement makes `w` a normal random
number divided by √dt at each step, so that `sigma*w` in an equation with
Euler's method gives the increments of a Wiener process. Each run draws
new numbers; the sequence starts from the same seed when the model is
opened, so a session repeats exactly.

**Single precision.** XPPAUT computes the population variance by
subtracting the squared mean from the mean square in single precision.
Cancellation can remove every meaningful digit. For example, 30 identical
runs of $x'=0$ starting at 1000, 100000 and $10^{20}$ yielded raw
variances −0.0625, 2048 and NaN respectively on a Windows release build.
All three exact values are zero. `m.ensemble` preserves the raw results,
warns on invalid moments and returns NaN for an invalid standard deviation.
`ens.diagnostics` also flags small positive variances no larger than
$n\epsilon_{32}$ times the squared mean. This screen can miss errors,
including spurious zeros. A positive flag warrants a separate calculation.

**Parameter changes.** A global event can change a parameter between
runs of the native batch range. The engine reports differences at the
end of the range. A parameter that changes and changes back can escape
that check. Use `estimate_ensemble` to reset inputs after each run.

### Fixed-horizon sampling uncertainty in Python

Use `estimate_ensemble` with an explicit integer seed and engine API 32
or later when you need the sampling uncertainty of the mean. Every run
uses the model's parameter values and initial conditions from the start
of the experiment. The random generator is initialized once and advances
between trials. Explicitly reseeding discards the spare Box–Muller
Gaussian from the earlier stream, even after an odd number of draws.
Valid seeds run from 0 to 2147483646. Zero and one select the same
stream. Invalid options raise an error at model load, on explicit
assignment or when applying the named set. A model parameter or state named `seed` retains its ordinary
meaning when set directly. Rename that input to use this estimator.

```python
import xpplab as xs

source = "x'=-x+.25*w\nwiener w\ninit x=2\n@ meth=euler,total=1,dt=.0625\ndone"
with xs.Model.from_text(source) as model:
    result = model.estimate_ensemble(2048, seed=17)
    print(result.mean["X"][-1], result.standard_error["X"][-1])
    table = result.to_table()
    table.to_csv("ou-sampling.csv")
```

Each output row gives the accepted and requested counts, the mean, the
sample variance with denominator $n-1$, and the standard error
$\sqrt{s^2/n}$. Welford's online updates use binary64 on XPPAUT's
binary32 samples. This avoids subtracting two large nearly equal raw
moments. It cannot recover digits already lost in storage. The standard
error assumes independent trials and measures Monte Carlo sampling
variability. It excludes time-stepping bias, uncertain model inputs and
correlations between different output times.

Only complete finite ordinary runs at the requested horizon, with
identical strictly ordered output grids, enter the estimator. The
solver must advance. Clock differences must agree within a binary64
roundoff allowance capped at one eighth of the step. Choose a
duration compatible with the method, step and output stride. Poincaré
samples and terminal events need a statistic appropriate to the
stopping rule. If one trial fails, inspect the stopped run separately.

```python
source = "x'=ran(1)\n@ meth=discrete,total=1\ndone"
with xs.Model.from_text(source) as model:
    try:
        result = model.estimate_ensemble(200, seed=17, bound=.99)
    except xs.EnsembleError as exc:
        print(exc.trial, exc.kind)       # 76 bound
        print(exc.partial.trials)        # 75
        print(exc.partial.complete)      # False
        print(exc.trajectory["X"])       # rejected run, initial value only
```

`partial` is `None` before the first accepted trial. A single accepted
trial has a mean and no variance or standard error. A stopped prefix
can be biased by the stopping condition. Report the reason and the trial
counts, then correct the model or settings and rerun the full experiment.

#### Separating sampling error from step error

For the example above with $\sigma=0.25$ and time step $h$, the Euler
recursion is $X_{j+1}=(1-h)X_j+\sigma\sqrt h Z_j$. At $t=1$ the mean
is $2r^{1/h}$ and the variance is
$\sigma^2h(1-r^{2/h})/(1-r^2)$ with $r=1-h$. Compare the sampled values
with these finite-step expectations first. The exact continuous-time
mean is $2/e\approx0.73576$.

| Step | Mean | Euler mean | Standard error | Sample variance | Euler variance |
|---|---|---|---|---|---|
| 1/4 | 0.63560 | 0.63281 | 0.00399 | 0.03260 | 0.03214 |
| 1/8 | 0.68642 | 0.68722 | 0.00387 | 0.03064 | 0.02940 |
| 1/16 | 0.71099 | 0.71215 | 0.00371 | 0.02818 | 0.02817 |

These results use 2,048 trials starting at seed 17 at each resolution.
The finest mean still differs from the continuous-time limit by nearly
seven sampling standard errors. Reducing the step addresses that bias.
`python/tests/test_stochastic.py` checks each moment against its analytic
Euler sampling uncertainty and compares the online estimates with a
separate two-pass calculation.

## Tips

- Check one run first, to see the noise is of the size you meant.
- Compare the mean with the model without noise (`sigma=0`): for a linear
  model they agree; for a nonlinear one the noise can shift the mean.

## Algorithms

XPPAUT's stocHastic > Compute: a range over the first parameter from its
value to the same value, `N` runs, each added to running sums, and the
mean and the variance taken from them.

## When it fails

| Message | Why | What to do |
|---|---|---|
| `an ensemble needs at least 2 runs` | `N` is less than 2. | Give 2 or more. |
| `Ensemble accumulated ...` | The native range failed or produced different time grids. | Inspect the stopped trial and verify the bound, events and integration settings. |
| `Ensemble trial ... failed` | A checked trial failed, stopped early or missed the requested end. | Inspect the error diagnostics, the rejected trajectory and the accepted count. |

## References

- Gardiner, C. (2009). *Stochastic Methods*, 4th edition. Springer.
  Chapter 3 (the Ornstein-Uhlenbeck process).
- Ermentrout, B. (2002). *Simulating, Analyzing, and Animating Dynamical
  Systems: A Guide to XPPAUT for Researchers and Students*. SIAM.

## See also

- [many](many.md): many runs from different starts.
- [mean](mean.md): the mean of one run over time.

## Version history

Introduced in 0.1.0.
