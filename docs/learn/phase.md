# Phase and synchronization

A stable limit cycle attracts nearby trajectories. Their distance from
the cycle shrinks, but they can approach different points at any given
time. The **asymptotic phase** of an initial state says where it ends up
relative to a reference trajectory on the cycle. An **isochron** is a
curve of initial states with the same asymptotic phase.

![The phase plane with equal-phase rays and spirals, and the odd interaction function of the coupled pair](../images/phase-tutorial.png)

## A clock with a known answer

In this system the radius follows $\dot r=r(1-r^2)$, so the circle $r=1$
is a stable cycle. The angle follows $\dot\theta=w+q(1-r^2)$, so a point
inside or outside the cycle can move at a different angular speed.
Since $d(\theta-q\log r)/dt=w$, the phase in cycles is
$(\theta-q\log r-\theta_0)/(2\pi)$ modulo 1. The reference angle
$\theta_0$ is the angle at the first saved point of the one-period run.
For $q=0$ the isochrons are rays. For $q=1.5$ they are logarithmic spirals.

### Explore the radial clock

Change the shear $q$ to straighten or bend the isochron. Advance the
elapsed time and compare the state with the point on the unit cycle that
has the same phase. The demonstration evaluates the exact solution with
$w=1.5$ and reference angle zero.

<section class="phase-clock" data-phase-clock hidden aria-label="Interactive radial clock">
  <div class="phase-clock__controls">
    <label>Shear <i>q</i> <span data-value="shear" aria-hidden="true"></span>
      <input data-clock="shear" type="range" min="-2" max="2" step="0.1" value="1.5">
    </label>
    <label>Initial radius <span data-value="radius" aria-hidden="true"></span>
      <input data-clock="radius" type="range" min="0.25" max="1.65" step="0.05" value="1.5">
    </label>
    <label>Initial angle (degrees) <span data-value="angle" aria-hidden="true"></span>
      <input data-clock="angle" type="range" min="0" max="360" step="5" value="90">
    </label>
    <label>Elapsed time (periods) <span data-value="elapsed" aria-hidden="true"></span>
      <input data-clock="elapsed" type="range" min="0" max="1" step="0.02" value="0">
    </label>
  </div>
  <p class="phase-clock__legend">
    <span class="phase-clock__orbit">Unit cycle</span>
    <span class="phase-clock__isochron">Isochron</span>
    <span class="phase-clock__state">State</span>
    <span class="phase-clock__match">Same-phase point on cycle</span>
  </p>
  <canvas width="560" height="390" role="img" aria-label="Phase plane of the radial clock"></canvas>
  <output aria-live="polite"></output>
</section>

## Run the clock in XPP Lab

<!-- worked comparison: lambda -->

Copy this model into the desktop editor and press **Apply**, or use it
as the text of `xs.Model.from_text` in Python.

```ode
# lambda.ode
par w=1.5,q=1.5
g=1-x^2-y^2
om=w+q*g
x'=x*g-y*om
y'=y*g+x*om
init x=1,y=0
@ meth=rungekutta,dt=0.005,total=40,xp=x,yp=y
done
```

In the desktop app, open the phase plane and run the model. Change the
initial radius to see a trajectory converge to the unit circle. Run
[`prc 20`](../reference/prc.md) to compute the phase response after
settling for 20 time units. Then run
[`hfun X'-X; Y'-Y`](../reference/hfun.md) to explore diffusive coupling
across both variables.

With the initial conditions `x=1,y=0` from the example, the model is
already on the unit circle. Run the following commands to store a full
period of $2\pi/1.5$ before measuring [phase](../reference/phase.md) or
plotting [isochrons](../reference/isochrons.md).

```
set x=1 y=0 total=4.1887902047863905 dt=0.0069813170079773175 nout=1 trans=0
run
prc stored
phase 0.7 0.5
isochrons 8 0.5
```

The command window reports about 0.135 cycles. The Analysis window
draws the isochrons together with the stored run.

## Measure phase and draw isochrons

In Python, run `import xpplab as xs` and `m = xs.load("lambda.ode")` first.

```python
import numpy as np

period = 2 * np.pi / m.get("w")
prc = m.phase_response(period=period, transient=20, align=True)
cycle = m.last_run()
curves = m.isochrons(count=8, length=0.5)
phase, elapsed = m.asymptotic_phase([0.7, 0.5])

ax = cycle.plot("Y", x="X", color="black")
ax.plot(curves["X"], curves["Y"], color="tab:blue")
ax.set_aspect("equal")
```

The alignment option adjusts the time step so the stored orbit includes
both ends of one period. Keep that run and its adjoint while measuring
phase. The approach time reports how long XPPAUT integrated before coming
within the chosen distance of the cycle. Points outside the basin may
have no asymptotic phase. The transverse Floquet multiplier
`curves.floquet_multiplier` is about $\exp(-2T)$ here, with $T=2\pi/w$.
It gives the factor by which a small radial displacement contracts in
one period.

The **infinitesimal phase response curve** is the gradient of time
phase on the orbit. A small kick $\Delta x$ makes a time shift of about
$Z\cdot\Delta x$. XPPAUT normalises $Z$ so $Z\cdot f=1$. Divide by the
period to convert that shift to cycles. Plot `prc.plot("X", "Y")` and
compare the sensitivity to the two kick directions around the cycle.

## Predict phase locking

For a weakly coupled pair of identical clocks, the phase reduction
describes how the two phases interact. The averaged interaction
function $H(\phi)$ uses the adjoint and the coupling evaluated along the
cycle. The phase difference $\phi=\theta_2-\theta_1$, here measured in
**time units**, obeys $\dot\phi=-2\epsilon H_{\rm odd}(\phi)$ to first
order in coupling strength $\epsilon$.

```python
reduced = m.phase_model({"X": "X'-X", "Y": "Y'-Y"})
reduced.plot("H_odd")
found = np.isfinite(reduced["locked"])
list(zip(reduced["locked"][found] / reduced.period,
         reduced["stable"][found].astype(bool)))
```

The odd interaction is $H_{\rm odd}(\phi)=\sin(w\phi)/w$ for this
coupling. A positive slope at a zero gives a stable lock for positive
coupling. The outputs are therefore close to `(0.0, True)` and
`(0.5, False)` in cycles. Reverse both coupling formulas to swap
their stability. Near a zero with very small slope the first-order
prediction is sensitive to numerical error and to higher-order effects.

Try setting `q=0` and recomputing the full cycle and adjoint. The
isochrons straighten while the odd interaction of this pair stays the
same. The [phase notebook](files/04_phase.ipynb){ download="04_phase.ipynb" }
checks both predictions and produces the plots above. You can also
[read it on GitHub](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/notebooks/04_phase.ipynb). See the
[Python analysis guide](../python/analysis.md#asymptotic-phase-isochrons-and-phase-reduction)
for method and export options.

## When the clocks have different frequencies

Let \(\delta\) be the angle of the second clock minus the angle of the
first, in radians. If the uncoupled frequencies differ by
\(\Delta\omega\), weak symmetric diffusion of strength \(\kappa\) gives
\(\dot\delta=\Delta\omega-2\kappa\sin\delta\). A stable lock has zero
drift with a negative slope. For \(0\le\Delta\omega<2\kappa\) it is at
\(\arcsin(\Delta\omega/(2\kappa))\). At \(\Delta\omega=2\kappa\) the
stable and unstable locks meet. Above that threshold the phase drifts.

<section class="phase-clock" data-phase-lock hidden aria-label="Interactive phase locking">
  <div class="phase-clock__controls">
    <label>Frequency difference <span data-lock-value="detuning" aria-hidden="true"></span>
      <input data-lock="detuning" type="range" min="0" max="0.05" step="0.001" value="0.018">
    </label>
    <label>Coupling strength <span data-lock-value="coupling" aria-hidden="true"></span>
      <input data-lock="coupling" type="range" min="0.005" max="0.03" step="0.001" value="0.015">
    </label>
  </div>
  <canvas width="560" height="260" role="img" aria-label="Angular drift against phase difference. A filled point marks a stable lock. An open point marks an unstable lock."></canvas>
  <output aria-live="polite"></output>
</section>

Download [coupled-clocks.ode](files/coupled-clocks.ode){ download="coupled-clocks.ode" } and open it in
XPP Lab. This model integrates all four Cartesian states. The auxiliary
`lag` wraps the angular difference into cycles from −0.5 to 0.5.

1. Press **Run** and open **Time Series**. Plot `LAG` against time.
   With `DW=0.018` and `KAPPA=0.015`, the clocks approach a constant
   difference of about 0.102 cycles.
2. Set `DW=0.036` in **Workspace > Parameters** and run again. The jumps in
   `LAG` mark crossings of the wrap boundary. The second clock continues
   gaining phase.
3. With `DW=0.036`, increase `KAPPA` until a stable lock returns. Compare
   the threshold in the full run with \(\Delta\omega/2\).

```python
import xpplab as xs

with xs.load("coupled-clocks.ode") as pair:
    locked = pair.run(dw=0.018)
    drifting = pair.run(dw=0.036)

print(locked["LAG"][-1])  # about 0.102 cycles
drifting.plot("LAG")
```

### Measure the threshold

To locate the roots directly, run [phase_locks](../reference/phase_locks.md)
on the prepared single clock with `STRENGTH=KAPPA` and `DETUNING=DW/(2*pi)`.
The result gives each isolated lag in cycles and its stability.

Keep `KAPPA=0.015` and compare `DW=0.029` and `DW=0.031`.
The full model with the smaller frequency difference settles at
0.20879136 cycles. Starting 0.005 cycles either side of the predicted
unstable lock at 0.29120864 gives the same final wrapped lag. The
trajectory started above the unstable lock makes one additional turn.

Above the threshold, one turn takes the time integral of the reciprocal
angular drift. This gives a mean rate of
$\sqrt{\Delta\omega^2-(2\kappa)^2}/(2\pi)$ cycles per time unit.
Both the reduced and full runs measured 0.00124304 for `DW=0.031`.

The two curves can agree on mean drift while their long transients differ.
Over 6,000 time units the largest circular error was `2.2e-4` cycles
with a 600-point interaction grid and a full-model RK4 step of `0.05`.
Increasing the grid to 1,800 points alone gave `7.1e-5`. Halving the
RK4 step alone gave `1.3e-4`. Doing both gave `3.5e-6`, which met the
`1e-5` transient target for this symmetric model.

Download the [threshold script](files/detuned-threshold.py){ download="detuned-threshold.py" } and save it
alongside [coupled-clocks.ode](files/coupled-clocks.ode){ download="coupled-clocks.ode" } to reproduce
the checks.

### Compare phase and amplitude in the full model

The two locked runs below have the same frequency-difference-to-coupling
ratio, \(\Delta\omega/(2\kappa)=0.75\). The phase equation predicts a lag
of 0.134973 cycles in both runs. A full XPPAUT integration gives that lag
and also shows how diffusion changes each clock's radius.

| Coupling `KAPPA` | Frequency difference `DW` | Final `LAG` in cycles | Final radius of clock 1 |
| ---: | ---: | ---: | ---: |
| 0.024 | 0.036 | 0.1349734 | 0.995929 |
| 0.400 | 0.600 | 0.1349733 | 0.929825 |

In the desktop app, enter those two parameter pairs in turn and plot
`LAG` in **Time Series**. The lag converges to the same value. Change
the axes to `X1` and `Y1` in **Phase Plane** to see the smaller orbit
under stronger coupling. The phase equation describes relative timing
and the full system is needed for orbit shape and amplitude. This lag
agreement is specific to the symmetric pair. Check the full model when
the coupling is strong or the phase drift has a shallow zero.

To overlay the reduced and observed lag, use
[Synchronization comparison](../reference/phase_compare.md) on the
single clock and choose the coupled model. For the two runs above,
enter `DW/(2*pi)` as a number in **Detuning**, `LAG` as the lag column,
and `RADIUS1` and `RADIUS2` as the amplitude columns. The largest
circular error over either saved transient is less than `7e-8` cycles.

For a comparison with coupling through `X` alone, remove the two
diffusion terms from the coupled `Y` equations, set `DW=0`, and give
`X'-X` and `0` as the coupling expressions for the single oscillator.
With `KAPPA=0.024` the largest circular error over the run is about
0.0040 cycles and clock 1 reaches a minimum radius of 0.990. With
`KAPPA=0.4` the error grows to about 0.0503 cycles and the radius falls
to 0.881. These errors use the full model's geometric lag, whose
relationship to asymptotic phase changes as the radii depart from one.

```python
import numpy as np
import xpplab as xs

with xs.load("coupled-clocks.ode") as pair:
    for kappa, dw in [(0.024, 0.036), (0.4, 0.6)]:
        run = pair.run(kappa=kappa, dw=dw)
        lag = run["LAG"][-1]
        radius = np.hypot(run["X1"][-1], run["Y1"][-1])
        print(f"{kappa:.3f}  {lag:.7f} cycles  radius {radius:.6f}")
```

### Couple two van der Pol oscillators

The [van der Pol comparison script](files/coupled-vanderpol.py){ download="coupled-vanderpol.py" } starts two
identical oscillators one fifth of a cycle apart and couples their `Y`
equations. It uses each full trajectory's asymptotic phase as the lag
observable. Using a measured period of 6.6633 time units, the largest
circular error over 90 time units increased from 0.00351 cycles at
strength 0.03 to 0.03123 cycles at strength 0.3. The strong case ends
in phase in both trajectories, while its transient shows a larger error.

### Detune two FitzHugh–Nagumo oscillators

Download and run the [reproducible comparison](files/coupled-fhn.py){ download="coupled-fhn.py" } with
NumPy, SciPy and XPP Lab. It uses the shipped FitzHugh–Nagumo model, which
has an isolated period of 39.4744 time units. The exercise scales the second
oscillator's vector field to give a known frequency difference and couples
the voltages by diffusion. XPPAUT computes the phase response and predicted
locks. A separate DOP853 integration measures the lag of the full
four-state system at upward voltage crossings. This section-based lag has
a direct timing interpretation even when coupling changes the orbit shape.

| Coupling | Detuning (cycles/time) | Predicted stable lag (cycles) | Observed lag (cycles) | Voltage range of oscillator 1 |
| ---: | ---: | ---: | ---: | ---: |
| 0.004 | 0.00025 | 0.08707 | 0.08600 | 3.8218 |
| 0.04 | 0.0025 | 0.08707 | 0.07842 | 3.8131 |

Both experiments have the same detuning-to-coupling ratio. Doubling the
cycle sampling step from 0.025 to 0.05 changes the predicted lag by under
0.00005 cycles. Stronger coupling changes the full system's lag by much
more than this discretization difference. The isolated voltage range is
3.8224. Initialize the weak pair on either side of the predicted unstable
lock (0.45058 cycles) and observe the opposite directions of drift.

Finally hold the weak coupling fixed and increase detuning to 0.0008.
The reduced drift has no zero. Integrating its reciprocal around one cycle
predicts 0.00059065 slips per time unit. Four complete slips in the full
simulation give 0.00059009. These comparisons concern the measured section,
parameter choices and first-order reduction used in this exercise.
