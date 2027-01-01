# Research

<span class="xl-availability">Browser</span> <span class="xl-availability">Python 0.2.0</span>

**Does a change in the shape of a trajectory mean a loss of stability?**
Take a spring from a prediction to a reproducible parameter study.
You can [skip to the full sweep](#replay) or [choose a workflow for your own model](#next).

## Check a trajectory { #experiment }

Release the mass from rest at $x=1$ in the dimensionless system
$\dot x=v$, $\dot v=-x-2\zeta v$. The eigenvalues at the origin are
$\lambda_\pm=-\zeta\pm\sqrt{\zeta^2-1}$. Compare $\zeta=0.95$, $1$ and
$1.05$. What happens to the **real parts** when the imaginary parts vanish?

The graph shows the analytical prediction. Select **Check with XPPAUT**
to integrate the selected case in your browser and compare all 769 samples
with the exact solution. The observation time selects a row of that run.

<link rel="stylesheet" href="../files/research.css">

<section class="xl-research" hidden data-research aria-label="Trajectory check">
  <div class="research-grid">
    <div>
      <label>Damping ratio ζ <span aria-hidden="true"></span>
        <input type="range" name="zeta">
      </label>
      <label>Observation time t <span aria-hidden="true"></span>
        <input type="range" name="time">
      </label>
      <div aria-live="polite" aria-atomic="true">
        <p>Exact eigenvalues<strong data-roots></strong></p>
        <p>Exact solution<strong data-state></strong></p>
      </div>
    </div>
    <svg viewBox="0 0 350 194" role="img" aria-label="Eigenvalues in the complex plane for 41 damping ratios. Rings mark the selected pair.">
      <path d="M12 92H336 M302 7V173 M22 87v10 M92 87v10 M162 87v10 M232 87v10 M297 22h10 M297 162h10"/>
      <text x="12" y="115">−4</text><text x="82" y="115">−3</text>
      <text x="152" y="115">−2</text><text x="222" y="115">−1</text>
      <text x="309" y="115">0</text><text x="314" y="26">1</text><text x="314" y="166">−1</text>
      <text x="195" y="19">Im λ</text><text x="12" y="81">Re λ</text>
      <g></g>
    </svg>
  </div>
  <p>Rings mark the two eigenvalues. At the repeated root the rings coincide.</p>
  <div class="research-actions">
    <button type="button">Check with XPPAUT</button>
    <a download="damping.ode" data-model>Download damping.ode</a>
    <a download="spring.csv" data-csv hidden>Download CSV</a>
  </div>
  <p role="status" aria-atomic="true"></p>
</section>
<script type="module" src="../files/research.mjs"></script>

[See the motion](discover.md?lesson=damping#experiment){ data-spring-link="yes" } ·
[Follow the phase portrait](damping.md#experiment){ data-spring-link="yes" } ·
[Open the model in XPP Lab](../lab/index.md?lesson=damping){ data-spring-link="yes" }

For every positive damping ratio both real parts are negative.
At $\zeta=1$ the focus becomes a node through a repeated eigenvalue at
$-1$. The origin remains attracting. At zero damping the linear system
conserves energy and the origin is a center. **A finite trace alone cannot
establish stability.** Copy the page address after moving a slider to
share your settings.

## Reproduce the full sweep { #replay }

[Download research.py with defaults (ζ = 0.25, t = 4)](files/research.py){ .md-button download="research.py" data-replay="yes" }

Inspect this self-contained script. In a fresh Python environment, run
these commands in the download directory. The study uses the **stable
0.2.0** Python package with Matplotlib. The browser check needs no installation.

~~~sh
python -m pip install "xpplab[plot]==0.2.0"
python research.py
~~~

The script runs the C engine at 41 ratios from 0 to 2 in steps of 0.05.
It computes the equilibrium and eigenvalues at each ratio and integrates
from 0 to 12 with fourth-order Runge–Kutta and step $1/64$. The two
selected settings determine the highlighted case and the observation row.
Each replay creates a new folder. It only creates **spring.zip** after
checking every run.

### Review the evidence { #evidence }

- **sweep.csv** records the sampled state, both numerical eigenvalues and
  the maximum errors for each ratio. At $t=4$ and $\zeta=1$, compare with
  $x=5e^{-4}$ and $v=-4e^{-4}$. The exact repeated root is sensitive to
  perturbations. Compare both eigenvalues, allowing their order to change.
- **trajectories.csv** contains every stored sample. The study requires
  a complete time grid and maximum absolute error at most $10^{-6}$ across
  both coordinates. The eigenvalue limit is $10^{-7}$. These are checks
  for this model and step size. Single-precision storage limits the
  accuracy of the trajectory.
- **spring.pdf** is a vector figure. The vertical line marks the observation
  time and the rings identify the selected eigenvalues. The archive also
  includes the selected **damping.ode** and the **research.py** used.
- **manifest.json** records versions, settings, errors and file checksums.
  Use the distribution version to identify the installed package. The 0.2.0
  wheel can report 0.1.3 inside the Python module.

Send the ZIP to a colleague. They can inspect the contents, rerun the
script in a separate environment and compare the errors and sampled
states. Checksums identify the original files. Different platforms or
figure libraries can produce different bytes.

<section class="xl-research" data-copies hidden aria-label="Local file comparison">
  <label>Choose the six extracted files together
    <input type="file" multiple aria-describedby="copy-note">
  </label>
  <p id="copy-note">Your browser compares five SHA-256 checksums with manifest.json. Files stay on this device. Choose a manifest up to 64 KiB and five files up to 8 MiB each.</p>
  <p>A match checks consistency only. Anyone can replace the files and manifest together. Verify the source and inspect the script before running it. This check cannot establish authorship, safety or scientific validity.</p>
  <p role="status" aria-atomic="true"></p>
</section>

## Investigate your own model { #next }

- **Keep a single run.** [Compare runs and save a project](projects.md)
  in the development desktop app. The spring ZIP above still works with the stable package.
- **Track a branch.** [Continue equilibria with AUTO](../python/auto.md)
  and [trace a two-parameter curve](../manual/codim2.md). Inspect the
  special points and check stability on both sides.
- **Quantify uncertainty.** [Study sensitivities and noisy ensembles](../python/analysis.md).
  Record the input distributions, seed, observation time and incomplete trials.
- **Audit numerical error.** On a development build, [refine the step](numerical-convergence.md)
  and [save a study](../reference/study.md) for recovery. Check the
  [validation results and limitations](../development/scientific-validation.md)
  before generalizing.
- **Publish the comparison.** [Build a figure in Python](../python/figures.md)
  or [export it from the desktop](../manual/figures.md). Include the model,
  settings and data needed to regenerate it.
