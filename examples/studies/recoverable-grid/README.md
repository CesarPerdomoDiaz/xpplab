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
