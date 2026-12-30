---
template: simulation.html
---

# Browser laboratory

Run a bundled or local model with the XPPAUT engine on this device. Change the
initial state or a parameter, then compare the time series and phase
portrait. Download the exact model and settings to reproduce a run in
the desktop application.

To follow equilibria or periodic orbits as a parameter changes, open the
[bifurcation laboratory](continuation.md). For two inputs at once,
[compare a grid of trajectories](parameter-maps.md).

<!-- simulation panel -->

Runs are limited to 8,000 output intervals and eight seconds. CVODE chooses
its own internal steps. To resolve a fast oscillation, reduce the time step
and shorten the run. The [logistic growth lesson](../learn/first-model.md)
compares a population curve with its exact solution. See the
[learning path](../learn/index.md) for other exercises and the
[browser design](../design/browser.md) for numerical qualification.

For a local CVODE model, an option line such as `@ tol=1e-6,atol=1e-9` sets the scalar relative and absolute tolerances. Add `cvodeold=1` to reproduce the historical reversed binding. The status shows the effective pair for the run.

After a run, select any state or auxiliary output for the time series.
Choose **None** for the second time series to plot a single curve. With
two or more outputs, you can also choose both axes of the phase portrait.
Changing a plot redraws the saved trajectory. If you change a parameter
and run the model again, the plots keep your selections.

For a map with one state, the cobweb draws each measured return as a vertical
step to $(x_n,x_{n+1})$ followed by a horizontal step to the diagonal.
Set the first iteration and the number of steps to inspect early or late
behavior. [One-dimensional maps laboratory](../learn/cobweb.md)

## Read a direction field

[Open the harmonic oscillator with its field](index.md?lesson=direction-field).
The equations are $X'=Y$ and $Y'=-\omega^2 X$. With $\omega=1$, the
arrows at $(1,0)$ and $(0,1)$ should point down and right. Tap the
portrait to check the derivatives. You can also focus the plot and press
**Home**, then press **Right** or **Up** four times.

1. Select $(0,1)$, choose **Use as start** and set `omega` to 2.
2. Run the model. The quantity $\omega^2 X^2+Y^2$ is constant because
   the two terms in its derivative cancel. Predict the largest $|X|$
   and $|Y|$ and check the trajectory. You should find $1/2$ and $1$.
3. Compare the derivatives at $(0,1)$ and $(1,0)$. Their magnitudes are
   now 1 and 4. Arrows have equal length so you can read the direction.
   Use **Field CSV** for all 289 sampled velocities in model order.

You can also turn on **Show direction field** for the pendulum, rotating
hoop, radial clock and Wilson–Cowan models. Choose distinct axes.
A small derivative at one grid point cannot establish stability.
**Show nullclines** adds the curves where one derivative vanishes.
Compare two meshes in the [Wilson–Cowan exercise](../learn/neuroscience.md#where-does-each-population-stop-changing).

### Check a candidate equilibrium

Select a field sample and choose **Check equilibrium**. XPPAUT starts
Newton's method at that sample. It may converge to a distant point
or fail. The numerical evidence compares the returned eigenvalues
with an independent calculation. Moving the sample clears the result.

1. Choose **Nonlinear pendulum**, set `damping` to 0.2 and run.
   Show the field, focus the portrait and press **Home**. Check the
   origin. Its eigenvalues are $-0.1 \pm i\sqrt{0.99}$, so small
   disturbances decay.
2. Set `damping` to 2 and repeat. Both eigenvalues are $-1$. The decay
   is clear even when roundoff prevents the numerical check from
   resolving the eigenvalue pair.
3. Choose **Bead on a rotating hoop**, set `spin` to 1 and `drag` to 0.8,
   then run and show the field. Press **Home** and **Right** twice
   to start at $(\pi/4,0)$. Check the candidate, select **Refine once** and
   repeat the refinement. Near zero, $\sin\theta(\cos\theta-1)$ behaves like
   $-\theta^3/2$. A tiny residual can coexist with a much larger
   error in $\theta$. Inspect the scaled correction before deciding
   how much confidence to place in the candidate.

**Download evidence JSON** saves the model, starting sample, each
Newton result and the checks. Each refinement starts a fresh Newton
solve at the preceding candidate. **Use candidate** copies a resolved
in-range state into the controls. Run again to trace a new trajectory.

## Trace a saddle in both time directions {#saddle}

At a saddle, a small displacement can grow or shrink depending on its
direction. Predict which line leads back to the origin. This exercise runs
a separate model and keeps the simulation above intact.

<!-- saddle panel -->

1. Choose **Tilted saddle** and **Trace branches**. The system is
   $X'=X+4Y$, $Y'=-2Y$. Its Jacobian sends $(1,0)$ to itself and
   $(-4,3)$ to $-2(-4,3)$. These **right eigenvectors** give the two
   lines of motion. The initial offsets on each line point opposite ways.
   Use the arrow keys on **Saved sample**, or press **Home** and **End**.
2. On $Y=0$, the displacement grows as $e^t$. On $3X+4Y=0$, it varies
   as $e^{-2t}$. Why do both traces move outward? The solver follows
   the stable line **backwards** from a small offset. Read those samples
   in reverse to see the motion towards the origin in forward time.
3. Switch to **Sign-flipping map**. In each iteration $X$ halves and
   $Y$ becomes $-2Y$. Predict the sign of the third iterate. Magnitudes
   below and above one make this fixed point a saddle. Following its stable
   line outwards would require an inverse map. A negative step cannot supply one.
4. Try the **amplitude limit**. Compare the last saved time, the solver's
   stop and the requested end. An early stop leaves a partial trace.
   The **undamped oscillator** has purely imaginary eigenvalues.
   A linear stability check cannot establish a saddle there.

The CSV contains the retained samples in integration order. The ODE file
contains the equations. The JSON also records the amplitude limit, the
starting guess, the raw and checked spectra, and the engine diagnostics.
Use the Python script with your own JSON and XPP Lab engine API 37 or later.
A finite trace describes this run only. Explore how the local directions
relate to [the pendulum's separatrices](../learn/mechanics.md).

## Open your own model

Choose **Local .ode file or source** and open a UTF-8 `.ode` file or paste source.
Choose **Inspect model** to read the parameters and initial conditions
with XPPAUT, then run the simulation. Use the form to set integration time
and method for ODEs or the iteration count for maps.
The downloaded model includes those settings, and the CSV includes all
output columns.

If a file is empty, oversized, unreadable or has invalid UTF-8, the editor
keeps your source and the last available CSV. A later edit takes priority
over a pending read. You can reopen the same file to discard your edits.
Check the model after opening it. The lab rejects numeric constants that
overflow or round a nonzero coefficient to zero. Use only one spelling
of each tolerance setting, such as `tol` or `toler`.

To repeat a downloaded run, open the file and press **Apply file settings**.
This copies its `total`, `dt` and `meth` options into the controls. For maps,
`total` sets the number of iterations and `dt` must be one. Missing options
keep their current values. Check the controls before running. A repeated
option, an unsupported directive or a run outside the limits leaves the
settings unchanged. For example, try saving a harmonic oscillator run with
a time step of 0.02 and an end time of 10. Reopen it as a local model and
compare all 501 CSV rows.

Try the [damped oscillator](../gallery/models/oscillator.ode){ download="oscillator.ode" }
with **Apply file settings**. The simulation runs to 50 at steps of 0.01
and stores 5,001 samples. Desktop plot options `xp`, `yp`, `xlo`, `xhi`,
`ylo` and `yhi` describe the view only. The status identifies which ones
the lab omits from the run and its download. Choose the axes in the plots.
For [Wilson–Cowan](../learn/neuroscience.md), use the
[browser file](../learn/files/wilson-cowan-browser.ode){ download="wilson-cowan-browser.ode" }
to stay within the step limit.

Local models support scalar differential equations or discrete maps, numeric `par` and
`init` declarations, fixed quantities and `aux` outputs. Finish the
source with `done`. The worker uses a fresh in-memory filesystem for
each model and reads no supporting files. Includes, tables, arrays,
events and other XPPAUT directives are refused. The page does not
send model source or results to a server. Limits are 16 KiB, 160 lines,
480 characters per line, eight states, 32 parameters and 16 model
output columns in addition to time.

## Explore the Lorenz attractor

Choose **Lorenz attractor**, set **End time** to `40` and **Time step** to
`0.01`, then run the model.
In the phase portrait, keep **X** on the horizontal axis and choose **Z**
on the vertical axis to see the two lobes. Switch the vertical axis back
to **Y** to view the same trajectory from another direction. To follow
the height of the trajectory over time, choose **Z** as the first time
series and **None** as the second.

## Measure a period

Keep the harmonic oscillator's initial values at \(X=1\) and \(Y=0\).
The solution has \(X(t)=\cos(\omega t)\), so the time between successive
peaks is \(2\pi/\omega\). Double `omega` and estimate the new period
from the time series or the CSV. Then try CVODE at the same time step.

To repeat the experiment in Python, set the lab back to the harmonic
oscillator and save its `.ode` file alongside your script.

```python
import xpplab as xs

with xs.load("harmonic.ode") as model:
    run = model.run()
    run.to_csv("harmonic-python.csv")
```

## Iterate a map

Choose **Hénon map** and run two iterations. From \((0,0)\), the first
point is \((1,0)\) and the next is \((-0.4,0.3)\). Increase **Iterations**
to 1,000 to see the points form the attractor in the phase portrait.
The CSV starts with the initial state at `T=0` and includes one row per iteration.

For a local map, write each update as `x(t+1)=...`. XPPAUT computes all
updates from the previous state. The browser uses the iteration count in
the form and exports the run with `meth=discrete` and `dt=1`.
