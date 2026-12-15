# Distinguishing physical attraction from a Newton search

The model in `curved.ode` has two sinks, one saddle and a curved boundary.
It provides independent controls for equilibrium discovery, terminal
states, integration steps and the duration of a basin study.

From a checkout with the XPP Lab Python package, NumPy and C engine
available, run

```sh
python examples/studies/curved-basins/study.py --output results/curved --plot
```

Omit `--plot` to run without Matplotlib. The script starts with a
one-stage checkpoint, reopens it, completes the other two stages and
replays the search and all integrations from the saved model bytes.
Each run writes a JSON study and a CSV with one row per requested
initial state. The printed report identifies the completed files and,
when requested, the PNG. The JSON file alone suffices for a replay of
this self-contained model.

## Independent solution

Let $u=x-y^2$ and evolve

$$
x'=u-u^3-2y^2,\qquad y'=-y.
$$

Then $u'=u-u^3$. For $u_0=x_0-y_0^2$ the exact solution is

$$
y(t)=y_0 e^{-t},\qquad
u(t)=\frac{u_0}{\sqrt{u_0^2+(1-u_0^2)e^{-2t}}},\qquad
x(t)=u(t)+y(t)^2.
$$

The sign of $u_0$ selects the sink $(-1,0)$ or $(1,0)$. Both have
eigenvalues $-2,-1$. The separatrix $x_0=y_0^2$ leads to the saddle
$(0,0)$ with eigenvalues $1,-1$. A Newton solve can converge to this
saddle from a point whose physical trajectory goes to a sink.

## What counts as evidence

1. Draw 16 Newton starts uniformly in the initial-state box with
   SplitMix64 seed 17. Keep every attempt. A candidate sink must pass
   the residual, local correction and eigenvalue checks documented in
   [the Python guide](../../../docs/python/analysis.md#finite-time-attraction-basins).
2. Integrate the 17 by 9 grid on $[-1,1]^2$. Require all stored
   samples bracketing the final time unit to lie within 0.02 in both
   coordinates of the same sink.
3. Halve the step while keeping the physical output interval at 1/16.
   Next double the duration at that finer step. A positive final label
   requires the same sink at all three stages.
4. Compare every assigned label with the exact sign and every endpoint
   with the independent solution. The script also checks that halving
   the step reduces the largest error by a factor above 12, near the
   factor of 16 expected from RK4 in this regime. The remaining endpoint
   thresholds are finite checks for this particular model.

## Windows development result

On integration baseline `fb3e665`, C API 31, the 16 Newton starts located
two distinct sinks, nine repeated sinks and five unstable candidates.
All 459 trajectories reached the intended sampling times. For each
trajectory the script evaluates the exact solution at the 17 stored
times in the final dwell window, 7,803 state pairs in total. Every
label, including the unresolved windows, matched the exact sampled
criterion. The largest errors in the saved coordinate extrema matched
the endpoint errors in the table to the precision shown.

| Duration | RK4 step | Output stride | Maximum absolute endpoint error | Unresolved |
|---:|---:|---:|---:|---:|
| 5 | 1/32 | 2 | 5.95e-6 | 13 |
| 5 | 1/64 | 4 | 3.70e-7 | 13 |
| 10 | 1/64 | 4 | 5.50e-5 | 5 |

At equal duration, halving the step reduced the largest error about
sixteenfold. Errors can grow along the unstable direction near the
saddle over the longer integration. The second and third stages assigned
different labels to eight cells. Those eight remained unresolved in the
combined map along with all five exact separatrix points. Each of the
other 140 cells agreed with its analytical destination at all stages.
This is evidence for the sampled states and finite windows. A positive
label does not prove asymptotic attraction for an arbitrary system.
