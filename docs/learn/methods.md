# Can a cooling object get hotter in a simulation?

<span class="xl-availability">Browser · no installation</span> <span class="xl-availability">Desktop and Python follow-up</span>

A hot object cools in a room at constant temperature. Let $x$ be its excess
temperature divided by the initial excess. A simple model gives
$\dot x=-kx$ with $x(0)=1$. For $k>0$ the exact solution $x(t)=e^{-kt}$
stays positive and decreases toward zero.

**Predict what the computer will show.** Can a simulation reach the
requested end time and still get the direction of change wrong?

## Compare numerical methods { #experiment }

Start with $k=3$ and $h=1$. The browser runs XPPAUT five times.
Classical fourth-order Runge–Kutta (RK4) takes fixed steps of $h$, $h/2$
and $h/4$. CVODE picks its own internal steps. It reports every $h$ time
units, once with both tolerances set to $10^{-3}$ and again with $10^{-8}$.

<link rel="stylesheet" href="../files/methods.css">

<section class="xl-methods" hidden data-methods lang="en" aria-label="Compare integration methods">
  <div class="methods-inputs">
    <label>Cooling rate k
      <select name="k">
        <option>3</option>
        <option>2</option>
        <option>1</option>
      </select>
    </label>
    <label>Base step h
      <select name="h">
        <option>1</option>
        <option value="0.5">1/2</option>
        <option value="0.25">1/4</option>
        <option value="0.125">1/8</option>
        <option value="0.0625">1/16</option>
      </select>
    </label>
    <button type="button">Compare five runs</button>
  </div>
  <p role="status" aria-atomic="true"></p>
  <div data-results hidden>
    <div class="methods-grid">
      <div>
        <label>Trace to inspect
          <select name="curve"></select>
        </label>
        <svg viewBox="0 0 376 190" role="img" aria-labelledby="methods-key" aria-describedby="methods-readout"></svg>
        <p id="methods-key"><span>XPPAUT samples</span><span>Exact cooling</span></p>
        <label>Inspect a sample <span data-time aria-hidden="true"></span>
          <input type="range" min="0" step="1" name="sample">
        </label>
        <p id="methods-readout" data-readout aria-live="polite" aria-atomic="true"></p>
      </div>
      <div>
        <table class="methods-table">
          <caption>Error at the five shared times</caption>
          <thead><tr>
            <th scope="col">Run</th>
            <th scope="col">x(4)</th>
            <th scope="col">Max. error E</th>
          </tr></thead>
          <tbody></tbody>
        </table>
        <p>RK4 labels give the step. CVODE labels give both tolerances. The ring marks the selected time.</p>
        <p data-ratio></p>
      </div>
    </div>
    <div class="methods-files">
      <a data-model download="methods.ode">Download selected model (.ode)</a>
      <a data-csv download="methods.csv">Download all five runs (.csv)</a>
    </div>
  </div>
</section>
<script type="module" src="../files/methods.mjs"></script>

Choose a trace and move the time slider to inspect the actual samples.
The solid segments join stored values. The filled dots mark the five
times shared by every run. Compare the curves with the dashed exact solution.
Copy the page address after changing $k$ or $h$ to share those settings.

The CSV contains **all** stored rows. Use the rows with `common_time=1`
to compare at $t=0,1,2,3,4$. For each run, $E$ is the largest absolute
error at those five times. A larger error between them can go unnoticed.
If you cannot run the browser controls, [use the desktop exercise](#desktop).

## Investigate three surprises { #interpret }

1. **False growth.** At the starting settings, compare the result of the
   first RK4 step with the exact value at $t=1$. Keep $h=1$ and
   change $k$ to 2. Why should the product $kh$ matter?
2. **Step refinement.** Set $k=3$ and $h=1/4$. Which is the largest
   tested RK4 step with $E<10^{-4}$? Repeat at $h=1/8$ and compare the
   error ratio with 16.
3. **A negative temperature difference.** Return to $k=3$ and $h=1$.
   Compare both CVODE values at $t=4$. What is the size of the exact
   signal relative to the absolute tolerance in each run?

??? success "Why a finished run can predict warming"
    For this equation a single RK4 step multiplies the current state by
    $R(z)=1+z+z^2/2+z^3/6+z^4/24$ with $z=-kh$.
    At $z=-3$, $R=1.375$. After four steps, $x$ is about **3.57446**
    instead of $e^{-12}\approx 0.00000614$. The numerical update amplifies
    the state. At $z=-2$, the multiplier is $1/3$. It damps the state,
    although the exact multiplier is only $e^{-2}\approx 0.13534$.

??? success "Estimate the order only after checking stability"
    At $k=3$ the errors for steps $1/4$, $1/8$ and $1/16$ are about
    $7.44\times10^{-4}$, $3.37\times10^{-5}$ and $1.80\times10^{-6}$.
    The largest qualifying step is **1/8**. When the error scales as
    $Ch^p$, halving the step reduces the error by a factor of $2^p$.
    Take $\log_2(E_{h/2}/E_{h/4})$ to estimate $p$. Expect a value near
    four only in the convergence range. Coarse steps and the engine's
    single-precision output can both distort the estimate. Try $k=1$ and
    $h=1/16$. The two finest steps give the same measured maximum error.
    At this scale the saved values can hide further improvement.

??? success "Why CVODE can cross zero"
    With both tolerances at $10^{-3}$, the exact final value is much
    smaller than the absolute error scale. A small negative result is
    possible. At $10^{-8}$ the final value is positive and close to
    $e^{-12}$ in this test. Tolerances control estimates of local error.
    They do not guarantee positivity or bound the global error. The number
    of output rows alone tells you little about computational cost.

**Which method would you choose?** For this smooth problem, RK4 at
$h=1/8$ meets the $10^{-4}$ target at the five times. If you also care
about the sign of the tiny final value, the looser CVODE settings are a
poor choice even though the absolute error at $t=4$ is less than $10^{-4}$.
For a new problem, decide which quantity matters, refine the RK4 step
or tighten the CVODE tolerances, then check whether your conclusion
changes at the same observation times.

## Reproduce the experiment on the desktop { #desktop }

On the development desktop you can also [link samples and check the step](projects.md#cursor).

Open the selected download, or save this text as `methods.ode`.
The [browser lab](../lab/index.md) also accepts the file. Inspect it and
apply the file settings before running.

~~~ode
par k=3
x'=-k*x
init x=1
@ total=4,dt=1,meth=rungekutta,nout=1
done
~~~

In the desktop command window, keep the coarse curve and overlay the
refined one. Set the vertical range to include 0 through 4 if needed.

~~~text
set k=3 total=4 dt=1 meth=rungekutta nout=1
run
show diagnostics
freeze
set dt=.125
run
show diagnostics
~~~

Read the [run diagnostics](../reference/run.md) after each run.
Both should reach $t=4$. Look for 5 stored samples, then 33.
Next, try `set meth=cvode dt=1 tol=1e-8 atol=1e-8` and run again.
Check both tolerances and the sample times before comparing results
between versions.

## Check the five shared times in Python { #python }

Run this in the directory containing `methods.ode` with the development
version of XPP Lab and NumPy. The script checks the full output grid
before taking one sample per time unit.

~~~python
import numpy as np
import xpplab as xs

with xs.load("methods.ode") as m:
    for dt in (1, 0.5, 0.25, 0.125, 0.0625):
        m.set(k=3, meth="rungekutta", total=4, dt=dt, nout=1)
        run = m.run()
        if run.diagnostics["status"] != "completed":
            raise ValueError(run.diagnostics)
        grid = np.arange(int(4 / dt) + 1) * dt
        if not np.array_equal(run.t, grid) or not np.isfinite(run["X"]).all():
            raise ValueError("Check the output grid and values")
        x = run["X"][::int(1 / dt)]
        error = np.max(np.abs(x - np.exp(-3 * np.arange(5))))
        print(dt, x[-1], error)
~~~

For a second problem, [measure the error in a spring oscillator](numerical-convergence.md).
Does halving the step still produce the expected reduction in error?
