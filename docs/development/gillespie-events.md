# Gillespie event observations

XPPAUT's direct method accepts nonnegative reaction propensities as fixed
variables. With positive total propensity $a$, it samples a waiting
increment $-\log(U_1)/a$ and selects one channel using $aU_2$ and
the cumulative rates. In a discrete model, `z(0)` contributes the sampled
increment to the event clock, and `z(1)..z(m)` contribute the firing
counts to the population update. Each auxiliary in a stored row describes
the transition that produced that row. The map iteration counter `T` can
advance even when the event clock does not.

The initial row has elapsed increment zero and zero firings. Initial
propensities can still be positive. Drawing a future event just to populate
the initial row would consume two random numbers before the first map
iteration. At zero total propensity there is no next firing. For the
accumulator `tr'=tr+z(0)`, the applied increment is zero, so the clock
remains at the last event. The expected waiting time to a *future* event
in an absorbing state is infinite.

## Reproduce the two observations

Run [the original model](https://github.com/CesarPerdomoDiaz/xpplab/blob/f48ffdb26936aee638d6720cb3ab865f51af9df8/engine/xppaut/canonical/gb_wnet.ode)
in fresh processes. Inspect its five `W` auxiliaries at row zero.
Across twelve fresh Windows processes per archived wheel, the original
API 26 builds produced nonfinite values in 4, 5 and 7 runs respectively.
The [historical qualification](release-0.3.0-candidate.md) retains the
individual candidates. All subsequent rows agreed.

Run the [one-molecule model](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/tests/fixtures/gill_observation.ode)
to see a deterministic second symptom. Its initial channel propensities
are 2 and 0. Only the first channel can fire, exactly once. With the
default seed on Windows, both unmodified stocks produced a first event at
0.13329354 and a clock of 0.53317416 after four iterations. The corrected
clock remains 0.13329354 through iteration four.

```sh
xppaut gill_observation.ode -silent -outfile events.dat
python tests/gillespie_check.py build/cli/xppaut-headless
python -m pytest -q python/tests/test_gillespie.py
```

The native check starts twelve processes, alternating model-default and
explicit seeds. The Python controls compare sampled intervals, reaction
selection and molecule counts with an independently formulated uniform
map. They also exercise repeated model loads and runs, ensemble
initialization, split trajectories and a cached MCP simulation.

## Upstream patch and numerical references

The isolated implementation is commit `3282c5babd8158616f2b8b0ed4fa18234e7609fd`.
From the XPP Lab checkout, export its four engine files. In a separate
stock source checkout, check and apply the result.

```sh
git diff --output=/tmp/gillespie.patch 3282c5b^ 3282c5b -- engine/xppaut
git -C /path/to/stock apply -p3 --check /tmp/gillespie.patch
git -C /path/to/stock apply -p3 /tmp/gillespie.patch
```

The patch applied cleanly to the November 2023 stock 8.0 sources and tag
`v8.4.2` at `497bf97671fed6fcee85ba1f425bda145dc61f5c`. Both patched
stocks were compiled with the existing Windows batch adapters and passed
the twelve-process check. XPPAUT's reaction sampler and random generator
are upstream code. XPP Lab defines the initial record, clears it at a fresh
trajectory start and clears the increment in the existing no-firing return.

Both patched stocks, both unmodified stocks and the corrected Windows
development build agreed on every stored cell of the two shipped
million-iteration models in the comparison runs. Historical whole-table
numeric SHA-256 values were preserved. Twelve fresh corrected processes
also reproduced the full canonical digest independently.

| Model | Shape | Historical numeric SHA-256 |
|---|---:|---|
| `canonical/gb_wnet` | 1,001 × 9 | `0f9016ec9cef7a7a8e9095cd69761e8ea3b6f635338f3cc1d14015acad8dee8c` |
| `ode/gill_bruss` | 1,001 × 4 | `e45497c15403855fd69b607a8b8e3806ad547ff0fb714ebdf0da1b4894db4c90` |

Stock comparisons tolerate differing values only in stock's five
historically undefined initial auxiliaries. They require a zero initial
event record from the corrected executable and exact agreement for every
subsequent cell in the canonical model. The correction qualifies for a
targeted API 26 backport because the observed defect affects shipped
stochastic results and the patch changes four engine files without
changing the API. Candidate package qualification is tracked separately
in the [release record](release-0.3.0-candidate.md).
