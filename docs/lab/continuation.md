---
template: continuation.html
---

# Bifurcation laboratory

Follow equilibria and periodic orbits as a parameter changes. This experimental
lab runs the XPPAUT continuation engine on your device. Start from an
equilibrium or [try a measured cycle](continuation.md?lesson=vanderpol).
The available restarts depend on the model.

<!-- continuation panel -->

## From equilibrium to oscillation

[Open the planar example](continuation.md?lesson=planar) and press
**Continue equilibria**. The equilibrium at the origin has eigenvalues
$\mu \pm 2i$. As $\mu$ increases through zero, a small displacement starts
to grow. Select **HB** and choose **Continue periodic orbits from HB**.

In polar coordinates the equations reduce to
$\dot r = r(\mu-r^2)$ and $\dot\theta=2$. For $\mu>0$, predict the
radius and period before inspecting an orbit.

1. Choose the last saved orbit and read its parameter value. The maximum
   of **X** should be close to $\sqrt{\mu}$ and the period to $\pi$.
2. Select **Period** as the diagram variable. Move between samples to
   check that changing $\mu$ affects the radius while leaving the period
   unchanged. The horizontal axis is the continuation parameter.
3. At the cycle radius the radial derivative is $-2\mu$. A small radial
   displacement changes by a factor $\exp(-2\mu\pi)$ per turn. Compare
   this with the transverse Floquet multiplier. The other multiplier is
   one because changing the phase moves you along the same cycle.

At a restart the spectrum can be missing. Check nearby measured samples.
A marker such as **HB** identifies a crossing. Classifying the resulting
orbits requires more evidence, such as the radial equation above.

## Can one turn predict a whole branch?

[Open the van der Pol lesson](continuation.md?lesson=vanderpol). For
$\dot x=y$ and $\dot y=\mu(1-x^2)y-x$, does the period increase as
$\mu$ grows from 1? Start near a maximum at $x=2.00862$, $y=0$.

1. Choose **One turn**, keep **64** mesh intervals and press **Start
   from one cycle**. RK4 takes 512 steps of 0.01301425. The 513 stored
   samples include both endpoints. Examine the trace and compare the
   endpoints. The largest gap is about 0.000335% of the range of **Y**.
2. Select the first sample. AUTO takes the nearly closed trajectory as
   an **initial guess**. It has no measured multipliers. Read both the
   raw flag `stable = 0` and the checked result **unknown**.
   Move to the next sample to inspect a corrected cycle.
3. At step 10, read $\mu$, the period and **Floquet checks**. Expect
   about 1.158, 6.786 and a transverse modulus near 0.000210. What
   happens to a small transverse displacement over a turn? On this mesh
   the cycle is stable. The point limit ends the run.
4. Try **Half turn**. The endpoints differ by the entire range of **X**.
   With **Stationary** the origin never moves. AUTO refuses both and
   keeps the last accepted diagram. **Download trial CSV** gives the
   latest attempted trajectory. **Export orbit CSV** gives the selected
   saved cycle on the accepted branch.

XPPAUT permits an endpoint gap of at most 10% of each moving
state’s range. Two turns could also pass. Check the trace for a single
oscillation. A small gap alone cannot establish the period or stability.
For comparison, two independent integrations at $\mu=1$ give a period
of about 6.663287. How far is your guess from that estimate?

Repeat **One turn** with 16 and 32 intervals. Check the number of rows
in the final orbit CSV against $4\,\mathrm{NTST}+1$. The last values
of $\mu$ shift slightly with the mesh. To check accuracy, integrate
from `start_X` and `start_Y` in a corrected diagram row at **that
row’s** $\mu$ for its reported period. How close is the return? For
an exact planar cycle the transverse multiplier equals
$\exp(\int_0^T \mu(1-x(t)^2)\,dt)$.

[Download the oscillator](../gallery/models/vanderpol.ode){ download="vanderpol.ode" } ·
[Repeat with auto cycle](../reference/auto-cycle.md) ·
[Compare the mesh errors](../design/browser.md#van-der-pol-from-a-measured-period)

## When does a cycle have a clear stability result?

[Open Morris–Lecar](continuation.md?lesson=lecar), continue equilibria
and start periodic orbits from the first **HB**. Select the first **LP**
near `iapp = 0.2484`. Open **Floquet checks** with Enter. AUTO marks a
fold here. The checked result is **unknown** at the labelled cycle.
Use **Previous sample** and **Next sample** to compare the two sides.

Move to step 10 on the periodic branch. On the default mesh the first
multiplier is about 1.0153. It represents a shift along the orbit, so
it should equal +1. Its error of about 0.0153 exceeds the lab’s limit of
0.0001. The raw flag suggests instability, but the phase check fails.

The other multipliers measure transverse growth per turn. A modulus
above one means growth. Near the unit circle, compare the smallest
distance to the circle with the warning band. A distance at or below
the band leaves the sign unresolved. Compare a finer mesh on the
desktop before drawing a conclusion.

The diagram CSV keeps the original `stable` bit, the engine reading
`native_stability` and the checked `stability` result. A nonzero
`floquet_flags` mask always withholds a verdict. Read `floquet_issues`
for the reasons. Blank measurements differ from a measured zero.

In the [torus lesson](continuation.md?lesson=torus), continue from
**HB** to **TR**. Open **Floquet checks** and **Independent checks**.
The second panel compares two DOP853 integrations with AUTO. At **TR**
a conjugate pair approaches the unit circle. Compare the normalized
gap with its warning band, then use **Previous sample** and **Next
sample** to examine the stable and unstable sides. The marker itself
has no checked sign.

## When do the populations oscillate?

[Open the Wilson–Cowan lesson](continuation.md?lesson=wilson_cowan) and
press **Continue equilibria**. The drive starts at $-0.08$ with zero
bias. Read **U** and **V** at the selected **HB** and compare the
neighboring stability labels.

Both rates should be $1/4$ at zero drive. Here the Jacobian has trace
zero and determinant $11/16$, so the eigenvalues are
$\pm i\sqrt{11}/4$. Predict the period of a very small oscillation.

Before restarting, open **Check an oscillatory crossing**. Inspect
rows 14 and 16. The growth rate is the real part of a complex pair.
How does its sign change across the HB at row 15? The check solves for
fresh equilibria between the rows. Compare the angular frequency with
$\sqrt{11}/4$. The growth rate is half the trace here, so its slope
along the branch at zero drive is $39/44$. Open **Crossing measurements**
and compare the slopes at $h$ and $2h$ with the slope from the equations.
The two drive estimates differ from zero by less than the displayed
resolution. Rounding can change AUTO’s raw stability flag at HB. Use
the adjacent rows to determine the direction of the crossing. Select
**HB** again for the periodic branch.

1. Compare $8\pi/\sqrt{11}$ with **linear period** at HB. AUTO
   estimates this period from the linearization at the equilibrium.
2. Choose **Continue periodic orbits from HB**. Select **Period**
   and inspect the last saved orbit. Does the period change as the
   oscillation grows? Read the final drive. AUTO stops just past 0.084.
3. Switch the orbit variable between **U** and **V**. The multiplier
   near one reflects a small shift in time. The other gives the factor
   by which a small transverse displacement changes in one period.
   Estimate the remaining fraction after three periods by cubing it.

The [population experiment](../learn/neuroscience.md#where-does-each-population-stop-changing)
lets you compare the same equilibrium with the nullclines. For the
desktop replay, save the model and the Python workflow together. The
model's simulation default is a positive drive. The workflow explicitly
sets the negative starting drive used for continuation.

[Download the phase-plane notebook](../gallery/notebooks/wilson_cowan.ipynb){ download="wilson_cowan.ipynb" } ·
[Video Library](../videos.md) ·
[Strange Lab on YouTube](https://www.youtube.com/channel/UCnzxBLkkjnatAy6deQ9wr2Q)

## Can a pair start growing without an HB label?

[Open the two oscillators](continuation.md?lesson=sheared) and choose
**Continue equilibria**. The equilibrium stays at the origin. Change
the diagram variable to see why a flat curve alone tells you little
about stability.

1. With `sense = -0.03`, open **Check an oscillatory crossing**.
   Inspect rows 7 and 8. Both equilibria are unstable. The two
   eigenvalue pairs at the origin are $a\pm i$ and
   $-\mathrm{sense}/4\pm i\sqrt{2}/4$. Which pair changes its growth
   sign? Which one already has a positive growth rate of 0.0075?
2. Compare the local estimate with $a=0$, angular frequency 1 and
   slope 1. AUTO has no HB label here. The check adds no restart.
3. Choose `sense = 0` and run again. The second pair is now neutral.
   The observed interval remains visible, but the check cannot isolate
   a single crossing. Inspect the diagnostic and the raw spectrum.

The [desktop command `auto crossing 8`](../reference/auto-crossing.md)
uses the interval’s last row.
The Python workflow uses `steady.hopf_brackets()[0]`. Both use the
same underlying check. Save the analysis for the checks and the diagram
CSV for the original rows. The [numerical notes](../design/browser.md#local-oscillatory-crossings)
explain how the local checks differ from AUTO’s labels.

## Save and check a result

**Save replayable analysis** stores the model, settings, engine identifier
and restart sequence. **Reopen saved analysis** runs AUTO again and checks
the result before replacing the diagram. Save the CSV files separately to
keep the numerical tables. For a native replay, download the model and
Python workflow to the same folder.

The point limit applies to each branch. AUTO can take one accepted step
past a parameter bound. **MX** means the corrector failed to converge.
Treat that row as a stop marker and check the preceding samples before
retrying with a smaller step. A cancellation discards the running worker.

## Two folds in a forest outbreak

[Load the spruce budworm example](continuation.md?lesson=budworm) and press
**Continue equilibria**. Inspect the two **LP** points. Read the growth rate
at each point and multiply the vertical coordinate by ten to recover density.
Which rate triggers an outbreak and which lets the population recover?
The [ecology lesson](../learn/ecology.md#two-thresholds-for-a-spruce-budworm-outbreak)
explains the change of variables. Use the original time scale for simulations.

[Download the physical model](../gallery/models/budworm.ode){ download="budworm.ode" } ·
[Download the notebook](../gallery/notebooks/budworm.ipynb){ download="budworm.ipynb" } ·
[Run a time-domain simulation](index.md?lesson=budworm) ·
[Read the continuation qualification](../design/browser.md)
