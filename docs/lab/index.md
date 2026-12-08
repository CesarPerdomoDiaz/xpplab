# Browser laboratory

Run a bundled or local model with the XPPAUT engine on this device. Change the
initial state or a parameter, then compare the time series and phase
portrait. Download the exact model and settings to reproduce a run in
the desktop application.

To follow equilibria or periodic orbits as a parameter changes, open the
[bifurcation laboratory](continuation.md).

<section id="xpplab-browser" aria-label="XPP Lab simulator">
  <form class="lab-controls">
    <label for="lab-model">Model</label>
    <select id="lab-model" name="model"></select>
    <div data-model-equations role="group" aria-label="Model equations">
      <pre data-equations></pre>
    </div>
    <div class="lab-editor" data-model-editor hidden>
      <label for="lab-model-file">Open a local ODE file</label>
      <input id="lab-model-file" name="model_file" type="file" accept=".ode,text/plain">
      <label for="lab-model-source">ODE source</label>
      <textarea id="lab-model-source" name="source" rows="10" maxlength="16384" spellcheck="false" aria-describedby="lab-local-policy"></textarea>
      <p id="lab-local-policy">Use a self-contained model. The controls below set the integration time or number of map iterations for the run and the exported source.</p>
      <button type="button" name="inspect" class="md-button">Inspect model</button>
      <dl data-model-values hidden></dl>
    </div>
    <div class="lab-fields" data-model-inputs></div>
    <fieldset class="lab-fields" name="ode_settings" aria-label="Integration settings">
      <label>End time <input name="total" type="number" value="20" min="0.01" max="1000" step="any" required></label>
      <label>Time step <input name="dt" type="number" value="0.05" min="0.0001" max="1" step="any" required></label>
      <label>Method <select name="method"><option value="rungekutta">Runge–Kutta (RK4)</option><option value="cvode">CVODE</option></select></label>
    </fieldset>
    <fieldset class="lab-fields" name="map_settings" aria-label="Map settings" hidden disabled>
      <label>Iterations <input name="iterations" type="number" value="100" min="1" max="8000" step="1" required></label>
    </fieldset>
    <div class="lab-actions">
      <button type="submit" class="md-button md-button--primary">Run simulation</button>
      <button type="button" name="cancel" class="md-button" disabled>Cancel</button>
      <button type="button" name="ode" class="md-button">Download model</button>
      <button type="button" name="csv" class="md-button" disabled>Export CSV</button>
    </div>
  </form>
  <p role="status" data-status aria-live="polite">Choose a model and run it.</p>
  <div class="lab-plots" data-plots hidden>
    <figure><figcaption>Time series<span id="lab-series" data-series></span></figcaption>
      <div class="lab-axes" data-series-controls>
        <label>First time series <select data-first></select></label>
        <label>Second time series <select data-second></select></label>
      </div>
      <canvas data-time aria-label="Time series" aria-describedby="lab-series" role="img"></canvas>
    </figure>
    <figure><figcaption>Phase portrait<span id="lab-phase" data-phase></span></figcaption>
      <div class="lab-axes">
        <label>Horizontal axis <select data-horizontal></select></label>
        <label>Vertical axis <select data-vertical></select></label>
      </div>
      <canvas data-orbit aria-label="Phase portrait" aria-describedby="lab-phase" role="img"></canvas>
    </figure>
    <figure data-cobweb hidden>
      <figcaption>Map cobweb<span>Horizontal axis: current state. Vertical axis: next state. Dashed line: equal states.</span></figcaption>
      <div class="lab-axes">
        <label>First iteration <input data-web-start type="number" step="1" min="0" value="0"></label>
        <label>Steps to show <input data-web-count type="number" step="1" min="1" max="64" value="12"></label>
      </div>
      <svg data-web-plot viewBox="0 0 320 320" role="img" aria-label="Map cobweb diagram" aria-describedby="web-readout"></svg>
      <p id="web-readout" data-web-readout></p>
    </figure>
  </div>
</section>
<link rel="stylesheet" href="assets/lab.css">
<script type="module" src="assets/lab.mjs"></script>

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
behavior. [One-dimensional maps laboratory](../learn/cobweb.md) ·
[Introducción en español](../learn/es/mapas.md)

## Open your own model

Choose **Local .ode file or source** and open a UTF-8 `.ode` file or paste source.
Choose **Inspect model** to read the parameters and initial conditions
with XPPAUT, then run the simulation. Use the form to set integration time
and method for ODEs or the iteration count for maps.
The downloaded model includes those settings, and the CSV includes all
output columns.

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
