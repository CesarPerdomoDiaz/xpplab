# Can a parallel parameter map reproduce a serial experiment?

This study times complete two-axis Range calls with one or two C processes.
The comparison includes loading the models, starting and stopping workers,
checkpointing, exporting CSV and reopening the JSON. It also checks the
numerical result independently. Parallel execution is opt-in.

From a checkout with the XPP Lab Python package, NumPy and C engine
available, run

```sh
python examples/studies/recoverable-grid/study.py --workers 2 --repeats 3
```

Use `--case short --repeats 1` for a quick check. To keep the files, add
`--output results/grid`. The script prints a JSON report with the processor
count, software versions, exact engine and model SHA-256 digests, individual
times, median ratios, maximum errors and cancellation counts. The script
alternates serial-first and parallel-first order within each case. Timing
excludes analytical checking and the later cancellation and replay exercise.

## Independent calculation

For $x''=-w^2 x$ with $x(0)=a$ and $x'(0)=0$, displacement at time $T$
is $a\cos(wT)$. The grid combines seven angular frequencies from 0.5 to 2
with five initial displacements from -1 to 1. The exact final time lies on
every output schedule. The program checks the C solver time, the last stored
time and the expected sample count for every trial before using its last
observation. It also requires exact agreement of cell values, statuses,
diagnostics and failures with the serial study.

In the scaled coordinates $(x,x'/w)$, one exact step rotates by
$\theta=wh$. Classical RK4 uses the degree-four Taylor polynomial $R$ of
the exponential. The integral remainder on the imaginary axis bounds the
one-step error by $|\theta|^5/120$ for these initial amplitudes. Direct
expansion gives

$$
|R(i\theta)|^2=1-\theta^6/72+\theta^8/576.
$$

All tested steps have $|\theta|<\sqrt{8}$, so previous errors do not grow
under this linear numerical map in exact arithmetic. The accumulated
truncation allowance is $N|\theta_{\max}|^5/120$ for $N$ steps. The test
adds one binary32 machine epsilon for stored observations and
$64N$ binary64 machine epsilons as a roundoff allowance. The latter is a
regression threshold for this experiment. It does not certify arbitrary
floating-point calculations.

## Measured development run

On 15 December 2026 the example ran on Windows 11 build 26300 with
12 logical processors, Python 3.12.10, NumPy 2.5.5, XPP Lab 0.3.0
and the Windows C engine from integration baseline `fb3e665`, API 31.
The OpenBLAS, MKL and OpenMP thread limits were each 1. This was a
shared development machine. Compare medians on your hardware before
choosing the worker count.

| Steps per cell | End time | Output stride | Serial seconds | Two-process seconds | Median serial / parallel | Maximum absolute error | Error limit |
|---:|---:|---:|:---|:---|---:|---:|---:|
| 512 | 8 | 8 | 1.610, 1.627, 2.094 | 6.691, 6.005, 7.767 | 0.24 | 6.88e-8 | 2.46e-7 |
| 524,288 | 512 | 256 | 10.366, 9.225, 13.105 | 10.196, 13.075, 17.630 | 0.79 | 2.55e-8 | 1.27e-7 |
| 2,097,152 | 2,048 | 1,024 | 24.872, 18.590, 28.065 | 13.762, 13.713, 21.826 | 1.81 | 2.27e-8 | 1.50e-7 |

The two shorter cases slowed down with two workers. For the longest
integrations the median time fell from 24.872 s to 13.762 s. Startup
costs, competing workloads and the small sample count limit how far
these ratios can be generalized. All 630 timed observations agreed
exactly with the serial control for their case.

A separate run cancelled after ten accepted cells. Eleven had been
submitted. The later result was discarded. After copying just the JSON
file into another directory, a serial resume restored ten and computed
the other 25. A fresh serial rerun and an exact replay agreed, including
the trial diagnostics. The example fails if any of these checks fail.

The engine SHA-256 was
`e64cc8f9a0e4e46eb3c94f6977c456f20a73869df9254fce6b1545a80b8c31ad`.
The model SHA-256 was
`e0b89c084db546b3a5be8d2c5f90e848efe176b55b6b8bfa1ee6234e56874931`.

## Measuring startup separately

The extended report distinguishes end-to-end wall time, time to the
first accepted cell, time between the first and last accepted cells,
and final cleanup. The first-cell measurement includes the first
integration, model setup and any earlier checkpoint work. The cleanup
interval includes file publication and worker shutdown. All times use
a monotonic clock in the parent process.

```sh
python examples/studies/recoverable-grid/study.py --workers 2 --repeats 6 --warmup --probe-startup --host-load --output results/grid32 --report results/grid32/benchmark.json
```

Set `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS` and `MKL_NUM_THREADS` to
1 for this comparison. `--host-load` uses optional `psutil` to record
system-wide processor utilization during each run. Omit it to run
without that package. `--report` writes to a new file, preserving any
existing report. Each run includes its study filename, record hash
and a digest of the ordered axes, statuses, values and full solver
diagnostics. Retaining the files allows independent reopening.

`--warmup` runs a separate short pair before the timed trials. Each
timed call still creates its own fresh pool. `--probe-startup` launches
additional pools after the workloads. It uses the grid worker's actual
initializer to import the package, load the engine and model, and verify
the effective configuration. All workers must reach a barrier. The
readiness interval begins before pool construction and ends when the
barrier releases. A trivial task triggers lazy process creation.
The probe measures shutdown separately and integrates no trajectories.
This is a diagnostic of the current implementation. Its timings cannot
simply be subtracted from the grid measurements because worker startup
and calculation can overlap.

## API 32 comparison

The run started on 15 December 2026 at 23:56 UTC and finished at
00:00 UTC on 16 December. The Windows 11 build 26300 development
machine used an AMD Ryzen 5 5500 with six physical cores and twelve
logical processors.
The Python package was XPP Lab 0.3.0 from `8f41a68333c2`, with Python
3.12.10, NumPy 2.5.5 and psutil 7.2.2. All three math-library thread
limits were 1. The host was shared. System-wide utilization during the
timed trials ranged from 49.5% to 99.4%, with a median of 65.95%,
including the study itself. Two-second samples just before and after the
experiment measured 51.2% and 57.5%.

Six pairs per workload balanced three serial-first and three
parallel-first trials. The table gives end-to-end medians and median
absolute deviations (MAD) in seconds. The ratio divides the serial
median by the two-worker median. The final column compares the range
of individual paired ratios.

| Steps per cell | Serial median | MAD | Two workers median | MAD | Ratio | Paired range |
|---:|---:|---:|---:|---:|---:|---:|
| 512 | 0.268 | 0.021 | 1.007 | 0.045 | 0.27 | 0.23–0.29 |
| 524,288 | 4.257 | 0.078 | 2.893 | 0.053 | 1.47 | 1.35–1.52 |
| 2,097,152 | 18.187 | 2.473 | 10.374 | 0.995 | 1.75 | 1.41–2.33 |

| Steps per cell | Serial runs (s) | Two-worker runs (s) |
|---:|:---|:---|
| 512 | 0.341, 0.273, 0.263, 0.239, 0.243, 0.285 | 1.383, 1.017, 0.944, 0.997, 1.072, 0.981 |
| 524,288 | 4.382, 4.066, 4.287, 4.251, 3.921, 4.264 | 2.931, 2.806, 2.824, 3.031, 2.908, 2.879 |
| 2,097,152 | 16.471, 24.172, 21.416, 18.606, 17.769, 13.212 | 9.649, 10.370, 12.452, 13.225, 10.378, 9.109 |

The six separate two-worker readiness measurements had median
0.692 s (range 0.656–0.830 s) and median shutdown 0.061 s.
Time to the first accepted cell in the actual grids depended on
integration length as well as startup.

| Steps per cell | Serial first cell median (s) | Two-worker first cell median (s) | Maximum absolute error |
|---:|---:|---:|---:|
| 512 | 0.093 | 0.746 | 6.88e-8 |
| 524,288 | 0.208 | 0.862 | 2.55e-8 |
| 2,097,152 | 0.657 | 1.663 | 2.27e-8 |

Two workers took longer in every short pair. Even the shortest
two-worker readiness probe exceeded the entire slowest serial short
run. The two longer workloads finished sooner with two workers in
every pair. For the middle workload this reverses the earlier result.
The two runs used different binaries and model line endings. Neither
controlled for host load, so the cause of the reversal is uncertain. The long pair with ratio 2.33 combined the slowest serial
trial with a near-median parallel trial. Six pairs on a shared machine
cannot establish a general speedup or a crossover point.

All 1,260 timed observations and solver diagnostics matched the serial
control for their workload exactly. Reopening the timed records and
comparing them with the earlier API 31 controls also gave identical
measurements and diagnostics. The software comparison identified the
change in API and engine digest. The source digests also differed. The
older Windows cache used CRLF line endings and the new inline cache
preserved LF. The archived model bytes were identical after that single
normalization.

Cancellation preserved 10 accepted cells of 11 submitted. The serial
resume computed the other 25 and matched a fresh serial study and a
separate replay.

| SHA-256 input or observation set | Digest |
|---|---|
| Engine DLL | `be187f0db1aa74d0ce8ac0f0b3322b658c2596e0233eb16ddfb6d58bab85834f` |
| Benchmark script | `3b0510043aa89c6a3ddc93390e7842657e9c2790aaf66343198afd452bb6f8bb` |
| Model | `3843a7b3d42c7c1412823515e22479d6ce3dde64b7153a953876626f15236a4d` |
| 512 steps | `d50f8010b5ef91ef619076b39a6f511721b3c906195cba6c18c96a8c916022cb` |
| 524,288 steps | `5103a76870b5d313c972119bd6b5d4b691a002698cbaa657c8975b16332bfdb4` |
| 2,097,152 steps | `163774798fb9a006b52c63b1307c94d55280de69c564e6291f9bebbfbd839c20` |

## Check the integrator assumption

```sh
python examples/studies/recoverable-grid/check_methods.py
```

This second example compares a serial study, a two-process study and
a resume after three trials. It verifies all eight outcomes per method,
checks the selected integrator in the diagnostics and prints the error
against the exact solution at each last stored time. The ODE control
uses $x'=y$, $y'=-r^2x$ with zero initial velocity and two units of
integration time. The discrete control uses $x_{k+1}=r x_k$ for five
iterations. For both, four rates from 0.5 to 1.5 are crossed with two
initial displacements, 0.5 and 1.

XPPAUT's symplectic rule (`ymp`) advances each position using the next
component as its velocity. A preliminary check on API 31 used the
equivalent oscillator coordinates $x'=r y$, $y'=-r x$, which violate
that assumption for $r\ne 1$. The three scheduling modes agreed with
each other while the displacement error reached 0.384. With explicit
position and velocity pairs, the largest symplectic error fell from
6.29e-5 to 7.84e-6 to 9.83e-7 as the step halved from 1/8 through 1/32.
This illustrates why the scheduling comparisons need an independent
analytical control.

On the same Windows engine, all eight measurements and diagnostics
agreed in each of 14 methods. With the default solver tolerances and
ODE step 1/32, maximum displacement errors ranged from 2.93e-8 for
several adaptive methods to 7.17e-2 for forward Euler. CVODE gave
5.67e-3 and Gear 5.57e-4. The discrete example reached iteration 5
with maximum absolute error 8.63e-8. These errors describe the stated
control problems and settings. The check makes no accuracy claim for
other equations or tolerances. Models with delay history and Volterra
memory are outside this worker path.
