# Compare and share runs

<span class="xl-availability">Development desktop and Python</span> About 15 minutes

**Does a spring cross the center before it stops moving?** Compare two
runs, check the effect of the time step and send someone enough information
to reproduce a result. The new controls require a [development build](../install.md)
and its matching Python package with NumPy. If you have version 0.2.0,
try the [spring study](research.md#replay) or the [browser lab](methods.md) instead.

[Download project-spring.ode](files/project-spring.ode){ .md-button .md-button--primary download="project-spring.ode" }

## Pin a prediction { #pin }

Open the model and press **Run**. The spring starts at $x=1$ with $v=0$.
Its equation is $x''+2\zeta x'+x=0$. The parameter `damping` is $\zeta$.

1. In **File > Projects and checks…** or **Workspace > Projects**, name the
   first run **light** and choose **Pin run**. This keeps the plotted inputs
   even if you have since typed a different value.
2. Set `damping` to 1 in **Parameters** and run again. Predict which
   trajectory crosses $x=0$ before $t=4$.
3. In **Projects**, choose **Compare inputs** for **light**. Only the
   damping should change, from 0.25 to 1. If your list is longer, check
   the initial conditions and solver options.

Start with an empty set of frozen curves and automatic curve keeping off
to follow the same steps in the command window.

```text
run
study pin light
set damping=1
run
study diff 1
```

## Read both plots at one instant { #cursor }

Set **Time Series** to $x$ and **Phase Plane** to $x$ against $v$ with
$x$ horizontal. Enable **Link samples** in either panel. Move over a curve
and look for the circles at the same stored row. Focus the plot and press
**Ctrl + Space** to hold the row. Step with **Ctrl + Left** or **Ctrl + Right**.

Choose **Compare...** and the frozen curve **light**. At $t=4$, open
**Values...**. The square marks the earlier run. The difference is
**current minus frozen**. Which spring has already crossed the center?

??? success "Check your prediction"
    The lightly damped spring has negative displacement. The critically
    damped spring has $x(t)=(1+t)e^{-t}$, so $x(4)=5e^{-4}\approx0.09158$.
    Both approach rest. The sign of the position at one instant does not determine stability.

The cursor uses stored samples only. If the time is missing or repeated,
the sections differ or you have return intervals, the app explains why
it cannot pair the rows. It never interpolates. At a self-intersection,
step through rows to distinguish visits to the same point.

## Test the step size { #check }

Choose **Restore and run** for **light**. This replaces the current inputs.
Select **Check step** or type `study check`. A separate process checks
exact replay, halves the RK4 step from 0.125 to 0.0625 and saves every
second step. The original plot stays in place.

Expect 33 matching times and two states. A reference run gave a maximum
absolute change of about $2.98\times10^{-6}$ in $x$ at $t=3.875$.
That change measures sensitivity to the step. It cannot certify accuracy.
Compare the two methods in the [cooling experiment](methods.md#experiment)
or [measure convergence against an exact solution](numerical-convergence.md).

## Save one result { #share }

Choose **Save project...** and a new filename such as `light.xpplab`.
The app checks the local model and replays the plotted run before saving
its source, supported local dependencies, parameters, initial values,
solver settings, versions, diagnostics and CSV. Review the files for
private material before sharing. The archive holds one run. Pins share
the frozen-curve list and disappear when you erase curves or change models.
Use **Save session as Python script** to keep the sequence of actions.

```text
study restore 1
study check
study save light.xpplab
study inspect light.xpplab
```

**Inspect project...** checks the archive and displays a summary without
running its model. A checksum detects changes but cannot identify an author.
In a terminal, inspect or export to a new directory for review.

```sh
python -m xpplab.project inspect light.xpplab
python -m xpplab.project export light.xpplab reviewed
```

Only replay a model you trust. Replay executes model code and requires
the same recorded inputs, samples and diagnostics.

```python
from xpplab.project import read_project

project = read_project("light.xpplab")
print(project.manifest["settings"])
print(project.trajectory.columns)
# Only for a trusted project
run = project.replay(trusted=True)
```

## When a check stops { #limits }

- Save edits and run again. Use one completed forward ODE run with
  Euler, modified Euler or RK4 and ordinary time output. Choose a duration
  divisible by the step times the output stride. If the two time grids
  differ, the check stops.
- Keep each run within two million integration steps and one million
  stored values. Refinement doubles the step count. Use **Cancel task**
  to stop the worker.
- For random models, delays, sections, adaptive solvers, partial or
  joined trajectories, keep your usual CSV and session script. For
  two-parameter grids and basin studies, use [Workspace > Studies](../reference/study.md).
