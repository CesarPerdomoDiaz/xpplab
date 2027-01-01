# Learn with twelve experiments

Choose a prediction to see the reasoning. Then use XPP Lab to check it. Keep
your first guess and one measurement, even when they disagree. Allow about
20–30 minutes per module. The questions work without installing anything.

- **New to equations?** Start with [states and rates](#start). Read a graph and multiply numbers.
- **Know derivatives?** Try [phase portraits](#plane), then [bifurcations and cycles](#changes). Eigenvalues help with module 7.
- **Ready to investigate?** Try [chaos, synchronization and memory](#advanced). Use the [desktop app](../install.md) for the final model files.

[Quick glossary](#glossary) · [Printable lab](#assignment) · [Instructor notes](#teaching) · [All lessons](index.md)

<link rel="stylesheet" href="../files/course.css">

<section class="course-progress" hidden aria-label="Prediction progress">
  <strong id="course-count"></strong>
  <progress aria-labelledby="course-count"></progress>
  <a data-resume></a>
  <label><input type="checkbox"> Remember progress on this device</label>
  <button type="button" data-clear>Clear progress</button>
  <p>Only solved question numbers are saved, shared across both languages. Turn off saving to remove the stored copy.</p>
  <p role="status"></p>
</section>

## States and rates { #start }

### 1. States and parameters { #module-1 }

A population follows $\dot x=0.5x(1-x/3)$. Set its starting value to 4, above the carrying capacity of 3.
**Which way will the curve move first?**{ #q1 }

<div class="course-choices" role="group" aria-labelledby="q1">
  <details><summary>Up</summary><p>Try again. The positive coefficient multiplies a negative factor when the population exceeds 3.</p></details>
  <details data-correct><summary>Down</summary><p>Correct. At 4 the rate is −2/3. The state changes while the carrying capacity stays fixed.</p></details>
  <details><summary>Flat</summary><p>Try again. The rate vanishes at 0 and 3. A population can start above capacity.</p></details>
</div>

**Test it.** Open [your first simulation](first-simulation.md). Compare starts of 1 and 4 at the same growth rate. Export both CSVs and label the state and the parameter.

### 2. Rates of change { #module-2 }

A passive membrane obeys $10\dot v=5-v$ and starts at zero. Its remaining gap to equilibrium shrinks by a factor of $e$ every ten time units.
**What is the voltage at time 10?**{ #q2 }

<div class="course-choices" role="group" aria-labelledby="q2">
  <details><summary>About 1.84</summary><p>Try again. That is the remaining gap, 5/e. Subtract it from the equilibrium voltage.</p></details>
  <details><summary>Exactly 5</summary><p>Try again. At 5 the rate is zero. Starting below it, the voltage approaches 5 gradually.</p></details>
  <details data-correct><summary>About 3.16</summary><p>Correct. 5 × (1 − 1/e) is about 63% of the final voltage. The rise slows as the gap closes.</p></details>
</div>

**Test it.** Run the [passive membrane](neuroscience.md#example-1-the-passive-membrane) with its default settings. Double the time constant from 10 to 20. At what time does the second curve reach the same voltage?

### 3. Equilibria and stability { #module-3 }

A lake follows $\dot x=x(1-x)-h$ with catch quota $h=0.21$. At $x=0.30$ the stock is steady. A storm leaves $0.29$.
**What happens next?**{ #q3 }

<div class="course-choices" role="group" aria-labelledby="q3">
  <details data-correct><summary>The stock falls</summary><p>Correct. Growth is 0.2059, below the catch. A small drop pushes the stock further away from the lower equilibrium.</p></details>
  <details><summary>It returns to 0.30</summary><p>Try again. A steady state can repel nearby trajectories. Compare 0.29 × 0.71 with the quota.</p></details>
  <details><summary>It stays at 0.29</summary><p>Try again. Only 0.30 and 0.70 balance the quota. Try substituting 0.29.</p></details>
</div>

**Test it.** Set [the fishing quota](explore.md#experiment) to 0.21. Compare starts of 0.29 and 0.31. Stop interpreting the model once the population reaches zero.

## Phase portraits { #plane }

Try the [numerical methods lab](methods.md#experiment) to see how a solver can produce oscillations in a system that cools steadily.

### 4. Linear systems and damping { #module-4 }

Release a spring from rest at $x=1$ with critical damping. The displacement is $x(t)=(1+t)e^{-t}$.
**Will it cross the center for positive time?**{ #q4 }

<div class="course-choices" role="group" aria-labelledby="q4">
  <details data-correct><summary>No, it approaches from the right</summary><p>Correct. Both factors stay positive. Velocity is −t exp(−t), so the mass keeps moving toward the center.</p></details>
  <details><summary>Yes, at time 1</summary><p>Try again. At time 1 the displacement is 2/e. Check the sign of each factor.</p></details>
  <details><summary>It stays still</summary><p>Try again. Starting at rest fixes the initial velocity only. The spring pulls immediately.</p></details>
</div>

**Test it.** Use the [spring explorer](damping.md#experiment) at damping ratio 1. Read position and velocity at time 4 and compare with the CSV. Then [measure integration error](numerical-convergence.md) with the development package.

### 5. Direction in the phase plane { #module-5 }

Prey and predators obey $\dot x=x(1-y)$ and $\dot y=y(x-1)$. Plot prey horizontally and predators vertically.
**Where does the vector point at (1.5, 1)?**{ #q5 }

<div class="course-choices" role="group" aria-labelledby="q5">
  <details><summary>Right</summary><p>Try again. The prey growth rate is zero when y = 1. Look at predator growth too.</p></details>
  <details><summary>Nowhere</summary><p>Try again. One zero derivative puts the state on a nullcline. Both must vanish at an equilibrium.</p></details>
  <details data-correct><summary>Up</summary><p>Correct. The velocity is (0, 0.5). The trajectory has a vertical tangent here.</p></details>
</div>

**Test it.** Follow [Lotka–Volterra in ecology](ecology.md#example-2-lotka-volterra-a-centre). Draw both positive nullclines and mark the first turn. Repeat from (1, 1.5) and explain the new direction.

### 6. Basins of attraction { #module-6 }

In $\dot x=x-x^3$, equilibria lie at −1, 0 and 1. Start at −0.10.
**Which equilibrium does the solution approach?**{ #q6 }

<div class="course-choices" role="group" aria-labelledby="q6">
  <details><summary>0</summary><p>Try again. The closest equilibrium can repel. Evaluate the derivative at −0.10.</p></details>
  <details data-correct><summary>−1</summary><p>Correct. Between −1 and 0 the derivative is negative. The solution moves left and cannot pass through −1.</p></details>
  <details><summary>1</summary><p>Try again. To get there the trajectory would need to cross another solution, the equilibrium at zero.</p></details>
</div>

**Test it.** Compare opposite starts in [the two-attractor experiment](pitchfork.md#experiment), then release exactly at zero. Sketch the boundary separating the two basins.

## Bifurcations and cycles { #changes }

### 7. Bifurcations { #module-7 }

A bead on a rotating hoop has positive drag. Near the bottom its characteristic polynomial is $\lambda^2+c\lambda+1-s$ with $c>0$. Increase the spin parameter $s$ from 0.5 to 2.
**What becomes of the bottom equilibrium?**{ #q7 }

<div class="course-choices" role="group" aria-labelledby="q7">
  <details data-correct><summary>It becomes a saddle</summary><p>Correct. At 2 the roots have opposite signs. The bottom persists as two attracting positions emerge in a pitchfork.</p></details>
  <details><summary>It disappears</summary><p>Try again. A bead placed exactly at rest at the bottom still stays there. Test nearby starts.</p></details>
  <details><summary>It still attracts</summary><p>Try again. Positive drag alone is insufficient. Check the product of the two roots, 1 − s.</p></details>
</div>

**Test it.** Run [the hoop](hoop.md) from angles −0.1, 0 and 0.1. Compare the diagram with the [fold](explore.md), the [transcritical crossing](epidemics.md) and a [Hopf point](../lab/continuation.md?lesson=planar). Mark where each equilibrium branch continues.

### 8. Limit cycles { #module-8 }

Two runs approach the same loop. Consecutive upward crossings in one run occur at 47.52 and 60.89, in the other at 52.25 and 65.62.
**Which period do both runs suggest?**{ #q8 }

<div class="course-choices" role="group" aria-labelledby="q8">
  <details><summary>4.73</summary><p>Try again. This subtracts times from different runs. It measures their timing offset at these crossings.</p></details>
  <details><summary>26.74</summary><p>Try again. That spans two turns. Consecutive crossings in the same direction here mark one full turn.</p></details>
  <details data-correct><summary>13.37</summary><p>Correct. Subtract the two times within each run. The same period can coexist with different phases.</p></details>
</div>

**Test it.** Repeat [the oscillator experiment and video](video-course.md#part-4). Mark two consecutive returns in each CSV. Use [the planar AUTO example](../lab/continuation.md?lesson=planar) to investigate how a transverse Floquet multiplier tests local attraction.

### 9. Discrete maps { #module-9 }

In the logistic map $x_{n+1}=r x_n(1-x_n)$ the slope at the nonzero fixed point is $2-r$. Set $r=3.2$ and start just off that point.
**How do small errors change at first?**{ #q9 }

<div class="course-choices" role="group" aria-labelledby="q9">
  <details><summary>They alternate and shrink</summary><p>Try again. A negative slope reverses the sign. Its absolute value must be below one for linear contraction.</p></details>
  <details data-correct><summary>They alternate and grow</summary><p>Correct. The slope is −1.2. It flips the sign and initially scales the magnitude by about 1.2 per step.</p></details>
  <details><summary>They grow on one side</summary><p>Try again. Record signed differences from the fixed point. Each step initially multiplies by a negative number.</p></details>
</div>

**Test it.** Start at 0.688 in [the cobweb lab](cobweb.md). Compare the first eight steps and eight near iteration 90. Why does the local linear estimate eventually fail?

## Chaos, synchronization and memory { #advanced }

### 10. Sensitivity and chaos { #module-10 }

Two Lorenz runs begin about 0.00001 apart. By time 20 the distance is about 0.011.
**What does this observation establish?**{ #q10 }

<div class="course-choices" role="group" aria-labelledby="q10">
  <details><summary>Chaos is proved</summary><p>Try again. A pair can separate even near a simple unstable equilibrium. A longer study needs additional evidence.</p></details>
  <details data-correct><summary>Separation grew about 1,100 times</summary><p>Correct. The ratio compares two measured distances. It describes this pair over a finite interval.</p></details>
  <details><summary>The solver must be wrong</summary><p>Try again. Sensitive dynamics can amplify an initial difference. Compare runs at finer steps before blaming integration error.</p></details>
</div>

**Test it.** Repeat [the Lorenz experiment](lorenz.md) with half the step. Compare distances at the same times. Relate the result to [the double pendulum video](video-course.md#part-1).

### 11. Synchronization { #module-11 }

For two weakly coupled clocks the phase difference satisfies $\dot\delta=0.036-2\kappa\sin\delta$. Start with coupling $\kappa=0.015$.
**Can the phase difference settle to a constant?**{ #q11 }

<div class="course-choices" role="group" aria-labelledby="q11">
  <details data-correct><summary>No, it keeps drifting</summary><p>Correct. The drift is at least 0.006. Stable locking becomes possible above a coupling of 0.018 in this phase equation.</p></details>
  <details><summary>Yes, at zero</summary><p>Try again. At zero the coupling term vanishes, leaving a drift of 0.036.</p></details>
  <details><summary>Yes, at a quarter turn</summary><p>Try again. Even at peak coupling, the correction is only 0.030. Subtract it from 0.036.</p></details>
</div>

**Test it.** Vary coupling in [the phase experiment](phase.md#when-the-clocks-have-different-frequencies). Compare 0.015 with 0.020 at the same frequency difference of 0.036. Distinguish a constant offset from identical phases.

### 12. Delay, noise and space { #module-12 }

A delay equation uses the value $x(t-17)$ to determine the current rate. You know $x(0)=1.2$.
**What input lets you evaluate that delayed term throughout the first 17 time units?**{ #q12 }

<div class="course-choices" role="group" aria-labelledby="q12">
  <details><summary>Only the initial value</summary><p>Try again. Two histories can agree at zero and differ at −17, giving different initial rates.</p></details>
  <details><summary>A smaller time step</summary><p>Try again. Refinement samples more points. It cannot supply missing past values.</p></details>
  <details data-correct><summary>The history from −17 to 0</summary><p>Correct. As time runs from 0 to 17, the delayed argument runs from −17 to 0. A constant history is one possible choice.</p></details>
</div>

**Test it.** In the [desktop app](../install.md) inspect [Mackey–Glass](../gallery/models/mackey_glass.ode){ download="mackey_glass.ode" }. Locate the history. Compare the inputs needed for [a noisy process](../gallery/models/ornstein_uhlenbeck.ode){ download="ornstein_uhlenbeck.ode" } and [heat diffusion](../gallery/models/heat.ode){ download="heat.ode" }. Which comparison needs repeated runs, and which needs a spatial profile?

## Quick glossary { #glossary }

??? question "State or parameter?"
    The state describes the system now. A parameter sets a rule for how it changes.
    In [module 1](#module-1), the population is the state and the carrying capacity is a parameter.

??? question "Equilibrium or attractor?"
    At an equilibrium all rates vanish. An attractor draws nearby trajectories.
    A steady state can repel, as in [module 3](#module-3). An attracting loop can keep moving, as in [module 8](#module-8).

??? question "Flow or map?"
    A flow evolves continuously in time. A map advances in steps.
    For the [map](#module-9), compare a slope's magnitude with one.
    For the [linear flow](#module-4), compare the real parts of its eigenvalues with zero.

See the [mathematical glossary](../glossary.md) for more terms.

<div class="course-sheet" markdown>

## Lab sheet · Two sides of a threshold { #assignment }

<button type="button" class="md-button" data-sheet hidden>Print this sheet</button>

**Name** ____________________ **Date** ____________ **Time** 30 minutes

Use [the fish experiment](explore.md#experiment) in XPP Lab.
Keep the quota at 0.21. The population follows $\dot x=x(1-x)-0.21$.
Record the starting population, method, step and end time with each file.

1. Before running, compute the sign of the initial rate at each starting value.
2. [Download fish.ode](worked/fish/fish.ode){ download="fish.ode" } and open it in [the simulation lab](../lab/index.md).
   Set `par h=0.21`, replace `total=60` with `total=5` and change the `init` line for each run.
   Inspect the model, apply the file settings and run. Save separate CSVs.
   Record the value at time 5 or document any early stop.
3. Sketch the two curves on the same axes. Mark both equilibria and explain
   how a difference of 0.02 changes the outcome. State where the model stops making physical sense.
4. Exchange files. Can a partner reproduce the signs and values from your settings?

| Initial population | Predicted sign | Population at 5 | CSV file |
| --- | --- | --- | --- |
| 0.29 | | | |
| 0.31 | | | |

**Submit** the table, both CSVs, model settings and annotated sketch.

</div>

## Instructor notes { #teaching }

Allow five minutes for individual predictions, fifteen for paired runs and
ten for explanation and replay. Ask the two partners to swap roles on the
second run. If a trajectory ends early, grade the documented diagnosis.

??? success "Worked check and marking guide · 10 points"
    Award 2 points for the initial rates, −0.0041 and +0.0039.
    Award 3 for reproducible settings, two CSVs and readings near 0.212 and 0.364
    at time 5. Award 3 for the sketch and a sign argument on both sides of
    0.30, which repels, and 0.70, which attracts. Award 2 for identifying zero
    as the physical limit and reporting the independent replay.

    A student who predicts recovery from both starts may be comparing the
    quota with the maximum growth of 0.25. Ask them to calculate the actual
    growth at each start. For an extension, keep the stock at 0.30 and vary the quota.

Continue with [the classroom sequence](index.md#classroom-sequence) or
[the four video experiments](video-course.md).

<script type="module" src="../files/course.mjs"></script>
