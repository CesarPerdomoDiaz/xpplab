# Cycle III source compatibility and numerical evidence

The native engine completed a 32-step comparison on **101 of 206 unmodified shipped model files**, up from 65 in Cycle II. All 101 matched the C engine at its binary32 storage precision on every timestamp, state and auxiliary column. The grid uses a binary step no larger than the source step or 1/128, and a unit step for maps. The 65 previously qualified files also pass the original metadata, pointwise RHS, override and trajectory tests. The 11 four-implementation fixtures remain separate controls.

| Shipped directory | Files | Short-grid matches |
|---|---:|---:|
| `examples/classics` | 25 | 25 |
| `engine/xppaut/ode` | 153 | 56 |
| `engine/xppaut/tstauto` | 28 | 20 |

Every accepted file also ran with its own time step, duration and output settings. **83 matched binary32 throughout and completed.** For nine more the C engine grew its output buffer while Rust reported its explicit storage limit. Repeating those full-duration runs with only the storage cap raised gave nine more complete binary32 matches. Six event models completed on both engines with different trajectories. The largest differences occurred in long chaotic runs with repeated resets. `lecwave` reached the same bound at the same time with an identical stored prefix. In `bnn` and `wcbiwave`, an overflowing intermediate exponential stopped Rust's checked evaluation before C's sigmoid evaluation finished or hit the state bound. The per-file report records both outcomes, solver times and errors. [All 206 files](cycle-iii-source-corpus.json)

## Declarations and external resources

The compiler binds derived parameters written as `!name=expression` to parameters, constants and earlier derived values. Parameter overrides take effect on the next evaluation. Named `set name {k=2,x=3}` groups apply literal parameter and initial-state overrides to one experiment. The parser accepts additional historical aliases and a single indexed declaration range, plus statically bounded `sum(lo,hi)of(...i'...)` and `shift(base,offset)` inside an existing state or fixed-variable group. A model can declare up to 1,024 states and 1,024 fixed expressions. A sum may expand to 512 terms. Finite, adjacent literal arithmetic is folded at compile time. Conditional branches preserve their evaluation order.

The source subset retains the historical ten-character identifier limit. Forward references to ordinary state names and declared functions are resolved after collecting declarations. Recursive functions and reads from a later fixed slot are refused. Older C evaluation orders can observe a previous stage's fixed value on such a read. Nested ranges and sums, ambiguous shifts, arbitrary parameter-set commands, stochastic table generation, table formulas depending on editable parameters, and nonliteral variable delays receive a diagnostic. The first refusal on a file is evidence about that statement only. Solver selection, export, table, boundary-value and Volterra statements remain significant refusal groups. Export can affect external output or invoke additional code and is never executed by these paths.

The core accepts `Model::parse_with_resources(source, &[(String,String)])`. A bundle supplies UTF-8 content by logical name. Includes and uniform, linear tables use only supplied resources. The core records the SHA-256 of each resource actually read. It bounds resource size to 64 KiB per item, 32 items, 512 KiB per bundle, eight nested includes, and 4,096 samples per table. Absolute names, traversal components, cyclic includes and duplicate bundle keys fail. File tables hold a point count, lower bound and upper bound on the first three lines, followed by one sample per line. Formula tables accept `table name % n lo hi f(t)`. Both modes reproduce linear extrapolation beyond the tabulated range. A shared include and a file table matched the C API and both upstream executables on a 33-row extrapolation test.

The native CLI resolves files only when its caller supplies an absolute `XPPLAB_RUST_RESOURCE_DIR`. It opens regular, non-link children of that directory. Applications may use nested logical names in an in-memory bundle. Network URLs, external processes and arbitrary model-selected system paths have no loader in the core.

## Hybrid events

Source `global direction guard {assignments}` supports rising, falling and either-direction crossings, named state targets, and `arret=1`. The native fixed-step RK4 locator tests endpoint signs and bisects by rerunning RK4 from the left state. It records both sides of each event. Tied guards run in declaration order. Source assignments read earlier assignments in the same guard, as in XPPAUT's `flags.c`. The explicit `source_hybrid_simultaneous` Rust API evaluates every right-hand side from one immutable pre-reset state. A fresh run replays the experiment's initial state. The separate C backend retains XPPAUT's endpoint interpolation, crossing tests and reset cascading.

The reset-clock control fired 27 times by time 10. Its final phase error was below 8e-15. The gallery bouncing ball's first and subsequent impact times agree with the analytical geometric sequence to within 2e-12 through the original duration 3.9. Its largest stored-state difference versus C was 0.000726. Two roots in a step and grazing contacts with equal-sign endpoints can be missed. The solver bounds recorded hits, per-step splits and RHS work. The native source execution has no adaptive crossing or reset-induced guard cascade. [Grid comparisons](cycle-iii-source-scenarios.json)

The original drinking duck selects `qualrk` and retains its solver refusal. A separate experiment replaced that setting with RK4, added an observational dip counter, and kept the original total duration of 1,000. At step 0.01, both engines recorded three dips, first at output time 93.5 and last at 798.1. The maximum state or counter difference was 3.80e-6. At step 0.02 the last recorded dip was at 777.0 versus 776.8, and a single observation differed by one dip. The strong shift between the two step sizes limits any claim about late dip times.

## Stochastic dynamics

The discrete source `special z=gill(0,r1,r2,...)` consumes named propensities. `z(0)` returns the waiting time and the other channels are one-hot reaction indicators. The initial observation has zero increments. Zero total propensity leaves time and reaction counts unchanged. Negative or nonfinite propensities stop the run. The shipped stochastic Brusselator completed all 1,000,000 iterations and matched C on all 1,001 stored rows.

In the rate-1/rate-3 experiment, 20,000 firings produced a first-channel fraction of 0.25245 versus 0.25, mean wait 0.249734 versus 0.25, and wait variance 0.062185 versus 0.0625. The summed channel counts equaled the number of firings on every row. The time and state arrays matched C after rounding to binary32.

Declared Wiener processes use a forward Euler update, a shuffled Park–Miller generator and paired polar normal draws. The source seed defaults to 12345678. Each run starts a private stream and accepts a seed in 1 through 2147483646. The original Ornstein–Uhlenbeck trajectory matched the C storage grid. Over seeds 1 through 512, the mean and variance at time 5 were 0.013042 and 0.121820. The exact Euler-grid moments are 0.013141 and 0.125623. Tests replay seeds concurrently in reversed order and compare individual outputs. General Markov declarations, mixed stochastic/event/delay systems and adaptive stochastic integration remain outside this subset. [Stochastic controls](cycle-iii-source-scenarios.json)

## Constant retarded delays

Forward RK4 accepts up to 16 distinct positive literal or parameter lags and requires a declared `@ delay` history bound. A source may prescribe `x(0)=f(t)` from time, parameters and constants, followed by an explicit initial value. Without a history expression, negative-time values are zero as in the reference implementation. The ring stores a bounded history for all states. A fresh run recreates it from the prescribed history. Resuming a previously computed ring, variable delays, characteristic roots and periodic delay continuation require additional work.

The default historical mode `ddehist=0` reproduces the 8.0 grid, including its duplicate initial point, duplicated interpolation ordinate and fixed lag coordinate across RK stages. `ddehist=1` uses the later stage-relative cubic Lagrange rule, including extrapolation for a positive lag shorter than a step. Each mode tracks the corresponding C setting. Stock 8.0 and 8.4.2 reflect their respective built-in conventions. The separate programmatic Hermite solver remains available.

| Step | Maximum exponential error, historical | Maximum exponential error, stage-relative |
|---:|---:|---:|
| 0.25 | 1.44775 | 0.00194907 |
| 0.125 | 0.76102 | 0.000121736 |
| 0.0625 | 0.38921 | 0.00000760703 |

The manufactured problem uses `x'=exp(1)*delay(x,1)`, history `exp(t)` and endpoint 3. Coupled tests use two lags, including a substep lag, with independent parameter overrides. A discontinuous initial history gives a maximum error of 0.01575 at step 1/32 against a piecewise-linear method-of-steps solution. Smooth-history convergence rates cannot be carried across that discontinuity. The unmodified Mackey–Glass gallery model ran through time 600 and matched C at storage precision. [Delay refinement and reference controls](cycle-iii-source-scenarios.json)

## Reproduction

Build the dependency-free CLI in release mode. Use the Python environment for the repository's C API and NumPy. Supply the actual C shared library and the two independently built upstream executables. Their hashes, upstream revisions and fixture identities are recorded in the receipts. The stock text exporter rounds values to eight significant digits.

```sh
python rust/qualification/source_corpus.py --rust "$RUST_CLI" --engine "$C_LIBRARY" --output corpus.json
python rust/qualification/source_scenarios.py --rust "$RUST_CLI" --engine "$C_LIBRARY" --stock80 "$STOCK80" --stock842 "$STOCK842" --output scenarios.json
python rust/qualification/compare.py --rust "$RUST_CLI" --engine "$C_LIBRARY" --stock80 "$STOCK80" --stock842 "$STOCK842" --shipped
cargo test --manifest-path rust/Cargo.toml -p xpplab-core --locked
```
