# auto view

Find the parameter axes of a saved AUTO run, inspect a row or isolate a
single continuous part of a branch.

## Syntax

```text
auto view
auto view ROW
auto view ROW only
```

- **In the app** open **Bifurcation**, choose a traversal above the plot,
  then use **Isolate** or **All on axes**. Click either edge of a periodic
  orbit envelope, or use the row slider and arrow keys to inspect neighbours.
- **In Python** use `m.auto.diagram.traversals()` for continuous runs and
  `m.auto.diagram.planes()` to group points by parameter axes.

## Description

For a labelled point, **Fixed parameters** lists recorded parameters
outside AUTO's eight slots and marks any mismatch with the model.
The batch log also shows these values. During the start of a periodic
fold, AUTO can use an internal coordinate for its second variable.
Inspect those rows against the primary parameter. The two-parameter
panel begins when both axes represent model parameters.

For a periodic point, expand **Floquet evidence**. The signed AUTO
point retains the original flag. The checked status can read `unknown`
even if that flag is stable. Compare the phase error, transverse
distance to the unit circle and warning band. When available, the
independent return checks give a second, normalized comparison.
Use `auto_point.floquet` in a saved Python session. See
[checking Floquet spectra](../development/floquet-screen.md) for all
mask values, the mesh study and the limits of these checks.

An AUTO branch number can cover two arms that leave the same branch
point in opposite directions. A **traversal** is one sequence of
consecutive points. A new counter, a change of branch, curve type or
axes, a recorded stop or a gap starts another sequence. A change of
stability alone keeps the curve connected.

`auto view` lists the original row ranges, their parameters, how many
rows lack a stability classification and how each run stopped. Choose
a **row** counting from one in the complete diagram. Only a **label**
can start [another computation](auto-from.md). The selected row can
also be an ordinary sample with no label. Viewing it leaves the model
and continuation settings alone. In Python the first index is zero.

By default the plot shows all traversals with the selected axes.
`only` isolates the selected traversal. A new run or a reload returns
the plot to the latest parameter axes. The SVG export and **Add to the
Figure window** use the displayed axes and filter. The CSV exports
always include the complete diagram. Choose **Export > Diagram with
stability and stops (CSV)** to retain row numbers, traversals, unknown
stability and the recorded reasons for stopping.

## Examples

### Damping and stiffness have different units

For a mass on a damped spring, every positive stiffness and damping
coefficient gives the equilibrium $x=v=0$. Follow it first in stiffness
$k$, then in damping $c$. The two curves both lie on the horizontal
axis. Combining them on one scale would mix two physical quantities.

```text
open classics/oscillator.ode
auto set ds=.02 dsmax=.04 parmin=-2 parmax=3 nmax=6
auto steady k
auto steady c
auto view
auto view 2 only
export spring.csv auto-evidence
```

```python
import xpplab as xs

with xs.load(xs.example("classics/oscillator.ode")) as m:
    m.auto.set(ds=.02, dsmax=.04, parmin=-2, parmax=3, nmax=6)
    m.auto.equilibria("k")
    m.auto.equilibria("c")
    diagram = m.auto.diagram
    first, second = diagram.traversals()
    print(first[0].parameter, second[0].parameter, len(diagram))
    print(first.termination, second.termination)
    print(first[1].stability_description, round(first[1].u0["X"], 6))
    diagram.to_csv("spring.csv", evidence=True)
    ax = first.plot("X")
```

The selection displays stiffness even though the last run varied
damping. The two step limits describe the requested length of the
runs. They give no evidence for a fold or a loss of stability.

## Settings

Choose a row to select its parameter axes. Add `only` to hide the other
traversals on those axes. Selecting the row again without `only` restores
them. The one- and two-parameter plots have separate selections.

## Results

In the spring example, rows 1–6 belong to the stiffness run and rows
7–12 to damping. The selected point is the second point in the first
run. The exported table still has twelve data rows.

## More about

A fold reverses the direction of motion along a parameter axis. Two
points can therefore have the same parameter value and different
states. Inspect the row and its neighbours before choosing a restart.

## Tips

Use `auto view` after opening a saved diagram to locate each run. Zoom
in on one traversal for a figure. Keep the full evidence CSV alongside
it so another reader can identify which rows are visible.

## Algorithms

The viewer reads points in storage order. Within a traversal the
absolute point number increases by one at each step. The sign of a
point number can change on crossing a stability boundary. Sorting
by the parameter or drawing across a reset would create false lines.

## When it fails

Open or compute a diagram first. A row outside the listed range leaves
the selection unchanged. An older archive may lack stopping reasons.
An unknown stop or unresolved stability gives no evidence that the
last sample is a bifurcation.

## References

The [AUTO manual](../manual/auto.md) explains the branch, point and
label numbers used for continuation and restart.

## See also

- [auto steady](auto-steady.md) starts a new branch.
- [auto save](auto-save.md) saves the solutions needed for a restart.
- [export](export.md) describes the two CSV formats.

## Version history

Added in development alongside the extended diagram CSV.
