# Can repeated returns distinguish a periodic orbit from a transient?

This experiment deliberately tests two failure modes. A true periodic
orbit can be numerically unstable. A decaying spiral can revisit almost
the same points many times. The independent
[return check](../../../docs/python/analysis.md#return-visits-to-a-section)
measures agreement over finite windows. It preserves the input basin
labels throughout.

With the XPP Lab Python package, NumPy and C engine available, run

```sh
python examples/studies/finite-returns/study.py --output results/returns --plot
```

Omit `--plot` to run without Matplotlib. The printed path leads to
`record.json` in a new directory. That record identifies the original
basin study, the seven-cell checkpoint, the resumed return study and
its replay. It also contains measured errors, timings, file hashes and
the names of three control studies. The output includes copies of this
script and both models. File names include unique identifiers.

## A sink and two periodic orbits

In `radial.ode`, let $s=x^2+y^2$ and $g(s)=(s-1/4)(1-s)$. Then

$$
x'=g(s)x-y,\qquad y'=g(s)y+x.
$$

In polar coordinates this gives $\theta'=1$ and $r'=r g(r^2)$.
The origin is a sink. The circle $r=1/2$ repels on both sides, while
$r=1$ attracts every trajectory with $r(0)>1/2$. For the section $y=0$
with positive derivative, the exact intervals are $2\pi$. The initial
angle also determines the exact time of each crossing.

The starting grid has 81 states at quarter-unit spacing in $[-1,1]^2$.
The basin search starts at the known origin and verifies a sink box of
radius 0.005 in each coordinate over a final dwell of one time unit.
RK4 uses step $1/32$ and duration 64, then half the step, then the
finer step to duration 128. The return study checks only the 72 cells
left unresolved by this initial test.

Each return run uses the last four complete intervals in the final
half of its trajectory. Both states and the interval lengths have
absolute spread tolerance 0.001. The minimum positive crossing speed
is 0.2, with an observed excursion of at least 0.1 to each side per
interval. The engine is run twice per stage, once for ordinary output
at every step and once with XPPAUT section output. The original
endpoint, crossing brackets, interpolated states and observed slope
provide independent consistency checks.

### Exact radial error bound

For an exterior initial state $s_0>1/4$, separation of
$s'=2s(s-1/4)(1-s)$ gives

$$
|1-s(t)|=|1-s_0|\left(\frac{s_0}{s(t)}\right)^3
\left(\frac{s(t)-1/4}{s_0-1/4}\right)^4 e^{-3t/2}.
$$

The nearest exterior grid point has $s_0=5/16$. For
$5/16\le s_0 < 1$, $s(t)$ increases to one, so the two ratios are at
most 1 and 12. For $1\le s_0\le 2$, they are at most 2 and 1.
Thus at every checked crossing after time 32, the exact positive
$x$ coordinate differs from 1 by less than $2.1\times10^{-17}$.
The script compares every accepted crossing to that reference.

## A transient that looks periodic

For `spiral.ode` the exact solution satisfies
$r(t)=r(0)e^{-at}$ and $\theta'=1$. All three positive damping
coefficients eventually drive the state to the origin. Each test
starts at four points in $[0.75,1]\times[0,0.125]$ and retains the
same timing and spread criteria as the radial experiment. Minimum
speed and excursion both drop to 0.001 to expose slow drift.

| Damping $a$ | Observation in the four checks |
|---:|---|
| 0.01 | Crossing states drift within each window. |
| 0.00002 | Each window passes separately, but the longer duration reveals a change. |
| 0.000005 | All four traces pass every finite return check despite exact exponential decay. |

Even the direction and speed at a section do not resolve this last case.
A longer experiment, tighter tolerances supported by finer observations
or independent stability analysis may be needed. Repeatability is not
evidence of asymptotic attraction by itself.

## Windows development result

On integration baseline `fb3e665`, C API 31, the basin study found
the expected nine initial states inside the unstable circle. The
follow-up observed repeatable returns in all 68 exterior cells. All
four states on the exact unstable orbit remained unresolved. Starting
at $(1/2,0)$, the exact value of $x$ at every positive crossing is
$1/2$, yet small numerical errors grew until the computed trajectory
moved toward the origin. The time intervals alone gave little warning.

| Duration | Step | Maximum exterior error in crossing $x$ | Maximum interval error |
|---:|---:|---:|---:|
| 64 | 1/32 | 1.2213e−4 | 2.56e−6 |
| 64 | 1/64 | 3.0518e−5 | 2.56e−6 |
| 128 | 1/64 | 3.0518e−5 | 5.08e−6 |

The maximum error in the reported mean return interval was below
6.52e−7. Halving the integration step reduced the crossing-state
error by a factor of about four, consistent with linear interpolation.
The longer horizon also illustrates the limits of binary32 timestamps.
The largest spiral crossing discrepancy against the exact envelope was
below 1.23e−4 across the three damping controls.

The measured wall times in one Windows run were 8.52 s for the
initial basin study and 46.33 s for the 432 ordinary and section
integrations plus checkpoint, resume and CSV work. Repeating the checks
in a fresh engine reproduced the return evidence exactly. Timing
depends on the machine, filesystem and workload.
