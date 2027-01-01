# Measure numerical convergence on a spring oscillator

Start with the [numerical methods lab](methods.md) in your browser or [check a single step refinement](projects.md#check) on the desktop.

In this 35-minute lab, choose an integration step that predicts the displacement of a mass on a spring to within $10^{-5}$ length units at 17 specified observation times. You will need the development version of XPP Lab with `xpplab.verification`, NumPy and Matplotlib.

[Download the exercise notebook](../gallery/notebooks/06_step_refinement.ipynb){ .md-button download="06_step_refinement.ipynb" }
[Download the oscillator model](../gallery/models/oscillator.ode){ .md-button download="oscillator.ode" }

## Predict what refinement will change

Set the damping coefficient to zero and leave the mass and stiffness at one. With the mass released from rest at displacement one, $x(t)=\cos t$. Predict what will happen to the error at time 8 when you halve the integration step. Make a separate prediction for doubling the number of stored samples with the step held fixed.

In the desktop command window, open the downloaded model and enter these commands. Repeat with `dt=.125 nout=4` and export under a second filename. In both runs the stored times are 0, 0.5, …, 8.

```text
set c=0 total=8 meth=rungekutta dt=.25 nout=2
run
export oscillator-quarter.csv
```

## Estimate the order and inspect a failed run

1. Run the notebook through the error plot. For each method, find the largest tested step meeting the displacement target. Estimate the observed order by taking the base-two logarithm of the error ratio for adjacent steps.
2. Hold the RK4 step at 0.125 and halve the storage interval. Compare the displacements at the original 17 times. Explain the difference between integration step and output interval using your two CSV files.
3. Run Euler with step 0.25 and bound 1.15. Read the requested end, solver stopping time and last stored time. Compare the exact solution with the bound and account for the early termination. Submit the error CSV and the plot with your explanation.

??? example "Instructor checks"

    For RK4 the maximum position errors at steps 0.25, 0.125 and 0.0625 are approximately $2.60\times10^{-4}$, $1.63\times10^{-5}$ and $1.01\times10^{-6}$. The observed order is close to four here. At the two finest settings the maximum error is approximately $2.93\times10^{-8}$. Float32 trajectory storage limits what the table can resolve. Euler approaches order one and misses the target across the tested steps.

    Doubling the number of output intervals yields 33 samples and reproduces all 17 shared displacements exactly. The bounded Euler job requests time 8, stops at time 1.5 and stores its final row at time 1. The notebook independently compares the discrete update formula for each method with every stored displacement and velocity.

For event-driven, neuronal and delayed systems, select an observable that answers the physical question. The [worked convergence study](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/numerical-convergence) compares spike waveforms at common times, reset events, and time-averaged optical power.
