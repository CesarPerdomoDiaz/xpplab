# Bifurcation laboratory

Follow equilibria and periodic orbits as a parameter changes. This experimental
lab runs the XPPAUT continuation engine on your device. Each lesson starts with
an equilibrium and offers the branch restarts qualified for that model.

<section id="xpplab-browser" class="continuation-lab" aria-label="Bifurcation laboratory">
  <form class="lab-controls" id="continuation-form">
    <label for="auto-model">Lesson</label><select id="auto-model" name="model"></select>
    <p id="lesson-guide"></p>
    <details data-planar-guide hidden><summary>Which planar orbits can I continue?</summary>
      <p>Every accepted planar polynomial provides equilibrium continuation. The displayed radial Hopf equations also provide periodic continuation in the growth parameter. Preserve their expression form, use a positive initial step, set the initial growth below zero and choose bounds in [−1, 1] that include positive growth. The frequency parameter can range from 0.5 to 3. The period is 2π/frequency and the cycle radius is the square root of the growth parameter.</p>
    </details>
    <fieldset data-import aria-label="Imported polynomial model" hidden disabled>
      <label data-source-label for="auto-source">Scalar model source (.ode)</label>
      <textarea id="auto-source" name="source" rows="5" maxlength="4096" spellcheck="false"></textarea>
      <p>Use <span data-dimension>one state</span> chosen from x, y, z, u, v, w and q, one <code>init</code> value per state, and up to four <code>par</code> names from a, b, c, k, r, mu, alpha, beta, gain and bias. Each right-hand side accepts decimal constants, parentheses, sums, products, differences and integer powers 1–4. End with <code>done</code>. Lines beginning with # are comments.</p>
      <label><span data-file-label>Open scalar .ode</span> <input name="modelFile" type="file" accept=".ode,text/plain"></label>
      <div class="lab-fields">
        <label>Lower parameter bound <input name="lower" type="number" step="any" min="-1000" max="1000" value="-0.5"></label>
        <label>Upper parameter bound <input name="upper" type="number" step="any" min="-1000" max="1000" value="0.5"></label>
      </div>
    </fieldset>
    <div class="lab-fields">
      <div><label for="auto-par">Continuation parameter</label><select id="auto-par" name="parameter"></select></div>
      <div><label for="auto-init">Starting equilibrium</label><select id="auto-init" name="seed"></select></div>
    </div>
    <details><summary>Numerical settings</summary>
      <label>Maximum points per branch <input name="limit" type="number" step="1" min="8" required></label>
      <label for="auto-step">Initial step</label><select name="step" id="auto-step"></select>
      <p>AUTO adapts the step as it follows the branch. Increasing the point budget can bring another bifurcation into reach. The model supplies the mesh and tolerances.</p>
    </details>
    <div class="lab-actions">
      <button type="submit" class="md-button md-button--primary">Continue equilibria</button>
      <button type="button" class="md-button" data-cancel disabled>Cancel</button>
    </div>
    <label>Reopen saved analysis <input name="analysisFile" type="file" accept=".json,application/json"></label>
  </form>
  <p role="status" aria-live="polite">Choose a lesson and continue its equilibria.</p>
  <div id="auto-results" hidden>
    <h2>Branch diagram</h2>
    <p data-seed></p>
    <label for="auto-variable">Diagram variable</label><select id="auto-variable" data-variable></select>
    <label for="auto-branch">Visible branch</label><select id="auto-branch" data-branch></select>
    <figure><figcaption data-diagram-caption></figcaption><svg data-diagram role="img" aria-label="Bifurcation diagram"></svg></figure>
    <p>Solid curves show stable samples, dashed curves show unstable samples and dotted curves have unknown or marginal stability. Periodic curves show the maximum and minimum over a cycle. The numbers identify saved points.</p>
    <div class="lab-fields">
      <div><label for="auto-special">Saved or special point</label><select id="auto-special" data-special></select></div>
      <div><label for="auto-sample">Inspect any sample</label><select id="auto-sample" data-sample></select></div>
    </div>
    <p data-detail></p>
    <p data-spectrum></p>
    <button class="md-button md-button--primary" data-restart hidden>Continue selected point</button>
    <div data-orbit-panel hidden>
      <h3>Periodic orbit</h3>
      <label for="auto-orbit-variable">Orbit variable</label><select id="auto-orbit-variable" data-orbit-variable></select>
      <figure><figcaption data-orbit-caption></figcaption><svg data-orbit role="img" aria-label="Selected orbit over one period"></svg></figure>
      <div class="lab-actions"><button class="md-button" data-download="orbit">Export orbit CSV</button></div>
    </div>
    <h2>Reproduce this diagram</h2>
    <div class="lab-actions">
      <button class="md-button" data-download="model">Download model</button>
      <button class="md-button" data-download="settings">Export settings JSON</button>
      <button class="md-button" data-download="analysis">Save replayable analysis</button>
      <button class="md-button" data-download="python">Download Python workflow</button>
      <button class="md-button" data-download="diagram">Export diagram CSV</button>
    </div>
    <details><summary>Desktop workflow</summary><p>Open the downloaded model and enter these commands in the command window. Select the corresponding physical point if the desktop build assigns a different label.</p><pre data-desktop></pre></details>
    <details><summary>Python workflow</summary><p>Run from the directory containing the downloaded model. The diagram contains every sample. The orbit uses AUTO's stored collocation mesh.</p><pre data-python></pre></details>
  </div>
</section>
<link rel="stylesheet" href="../assets/lab.css">
<link rel="stylesheet" href="../assets/continuation.css">
<script type="module" src="../assets/continuation.mjs"></script>

## Two folds in a forest outbreak

[Load the spruce budworm example](continuation.md?lesson=budworm) and press
**Continue equilibria**. Inspect the two **LP** points. Read the growth rate
at each point and multiply the vertical coordinate by ten to recover density.
Which rate triggers an outbreak and which lets the population recover?
The [ecology lesson](../learn/ecology.md#two-thresholds-for-a-spruce-budworm-outbreak)
explains the change of variables and gives the original model for simulations.

[Run a time-domain simulation](index.md) · [Read the continuation qualification](../design/browser.md)
