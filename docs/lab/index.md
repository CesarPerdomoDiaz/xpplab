# Browser laboratory

Run a bundled model with the XPPAUT engine on this device. Change the
initial state or a parameter, then compare the time series and phase
portrait. Download the exact model and settings to reproduce a run in
the desktop application.

<section id="xpplab-browser" aria-label="XPP Lab simulator">
  <form class="lab-controls">
    <label for="lab-model">Model</label>
    <select id="lab-model" name="model"></select>
    <div role="group" aria-label="Differential equations">
      <pre data-equations></pre>
    </div>
    <div class="lab-fields" data-model-inputs></div>
    <div class="lab-fields">
      <label>End time <input name="total" type="number" value="20" min="0.01" max="1000" step="any" required></label>
      <label>Time step <input name="dt" type="number" value="0.05" min="0.0001" max="1" step="any" required></label>
      <label>Method <select name="method"><option value="rungekutta">Runge–Kutta (RK4)</option><option value="cvode">CVODE</option></select></label>
    </div>
    <div class="lab-actions">
      <button type="submit" class="md-button md-button--primary">Run simulation</button>
      <button type="button" name="cancel" class="md-button" disabled>Cancel</button>
      <button type="button" name="ode" class="md-button">Download model</button>
      <button type="button" name="csv" class="md-button" disabled>Export CSV</button>
    </div>
  </form>
  <p role="status" data-status aria-live="polite">Choose a model and run it.</p>
  <div class="lab-plots" data-plots hidden>
    <figure><figcaption>Time series<span data-series></span></figcaption>
      <canvas data-time aria-label="Time series of both state variables" role="img"></canvas>
    </figure>
    <figure><figcaption>Phase portrait<span data-phase></span></figcaption>
      <canvas data-orbit aria-label="Phase portrait of the two state variables" role="img"></canvas>
    </figure>
  </div>
</section>
<link rel="stylesheet" href="assets/lab.css">
<script type="module" src="assets/lab.mjs"></script>

Runs are limited to 8,000 output intervals and eight seconds. CVODE chooses
its own internal steps. To resolve a fast oscillation, reduce the time step
and shorten the run. See the
[browser design](../design/browser.md) for numerical qualification and
the [learning path](../learn/index.md) for exercises using the same engine.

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
