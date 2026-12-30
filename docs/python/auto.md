# Bifurcations with AUTO

`model.auto` runs XPPAUT's AUTO continuation. It is the same code XPPAUT's
AUTO window uses, driven by function calls. For the concepts, see
[Bifurcation analysis with AUTO](../manual/auto.md).

![A Morris-Lecar bifurcation diagram](../images/python-diagram.png)

## Inspect a crossing between recorded rows

The total stable or unstable sign can stay the same as a second
complex pair starts growing. With API 37, inspect measured intervals
separately from AUTO's native labels.

```python
import xpplab as xs

with xs.load(xs.example("lecar.ode")).apply_set("hopf") as m:
    d = m.auto.equilibria("iapp", epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12)
    for b in d.hopf_brackets():
        print(b.first, b.last, b.values, b.label)
        h = m.auto.refine_hopf(b)
        print(h.value, h.frequency, h.slope, h.local_slope, h.scale)
```

The two currents are near 0.262453 and 0.456839. The real parts
increase at the lower crossing and decrease at the upper one. A
`HopfBracket` can have `label=None`. Its indices refer to the full
diagram, even on a slice. An unresolved local check raises `EngineError`
and leaves the recorded points available for inspection.
See [auto crossing](../reference/auto-crossing.md) for limitations.

## Trace the arms of a branch

For the pitchfork $x'=x(a-x^2)$, one parent solution $x=0$ meets
two solutions $x=\pm\sqrt{a}$ at $a=0$. XPPAUT can give both new arms
the **same branch number**. Inspect the row order as well as that number.

```python
import xpplab as xs

model = "par a=-.4\nx'=x*(a-x*x)\ninit x=0\ndone\n"
with xs.Model.from_text(model) as m:
    diagram = m.auto.equilibria("a", ds=.031, dsmax=.05, nmax=140,
                                parmin=-.6, parmax=.6)
for arm in diagram.traversals():
    print(arm[0].branch, arm[0].index, arm[-1].index,
          arm[-1].u0["X"], arm.termination)
```

The second and third traversals end at opposite signs of X. A line
joining the end of one to the start of the other would introduce a
nonexistent family of solutions. `branches()` groups by number.
`traversals()` also checks the original zero-based indices, point
counter, type of curve, active parameters and recorded stops. If rows
have been removed, a gap begins another traversal. A sliced traversal
has a stop reason only if its last row carries one.

Use [auto view](../reference/auto-view.md) to inspect the same rows
in the desktop. A command row starts at one, so `auto view 2 only`
isolates the traversal containing `diagram[1]`. To retain stability,
stops and row numbers with all values, write
`diagram.to_csv("results.csv", evidence=True)`. For a subset,
`auto_row` keeps the original row and `auto_traversal` counts the
continuous runs in the subset. For a publication figure,
`fig[0].diagram(arm, "X", stable="unknown", marker=".")` picks
unclassified points. Choose the adjacent measured pieces with
`stable=True` and `stable=False`.

A label can be reused after a reset. Pass a `Point` to
`continue_from`, `orbit`, `prepare_cycle`, `hopf_criticality` or
`double_zero` to check the original row, state and parameters against
the live diagram. After loading a checkpoint, use the points of the
loaded diagram. Continuing a row defaults to the parameter that
produced it. Set `parameter=` to override that choice.

In an MCP continuation result, `traversals` gives the indices, parameter
endpoints, counts of unclassified points and individual stop reasons
for the first 32 runs. The generated script reconstructs the full
diagram, including every row without a measured spectrum.

A diagram containing both steady states and a two-parameter Hopf curve
uses a separate panel for each pair of axes. `ax = diagram.plot()`
returns the first panel. Access the others through `ax.figure.axes`,
or use `diagram.planes()` to select the data before drawing on existing
axes. A key such as `("drive", None)` selects the one-parameter rows.
`("drive", "bias")` selects rows with bias as their second coordinate.

## Steady states

The [square-prism galloping study](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/square-prism-galloping)
follows a mechanical equilibrium through oscillatory onset and two folds of
cycles. Independent shooting and two free releases check the competing
stable amplitudes at one wind speed.

```python
m = xs.load("lecar.ode")
m.apply_set("hopf")
d = m.auto.equilibria("iapp", parmax=0.6)
```

`equilibria()` first moves the initial values onto a nearby equilibrium
with Newton's method, then follows it as `iapp` changes. It returns the new
points as a `Diagram`.

## Special points

```python
d.special()          # every labelled HB, LP, BP, PD, TR point
d.special("HB")      # only Hopf points
hb = d.first("HB")
hb.value, hb.parameter, hb.stable
d.label(3)           # the point with label 3
```

Each point carries `multipliers`, as XPPAUT's AUTO window stores them:
exp(λ) for steady states and the Floquet multipliers for periodic orbits.
For a continuous-time steady state, `point.eigenvalues` takes a complex
logarithm of the stored data. Its imaginary part is known only modulo
2π. Inspect a fresh linearization for the physical frequency. A zero
or nonfinite stored magnitude loses information about the real part too.

A smooth autonomous cycle has a neutral time-shift direction. Inspect
the **other** modes for attraction. The signed point number and
`point.stable` reproduce AUTO's flag. Use `point.stability_description`
for the checked status, which can be `"unknown"`.
`point.floquet.issues` explains a withheld cycle sign. A phase warning
is different from a transverse multiplier near the unit circle.

## Continuing from a point

```python
orbits = m.auto.continue_from(hb, "periodic")        # limit cycles
hopf2 = m.auto.continue_from(hb, "two-parameter", second="gca")
# from a fold (LP) of a model that has one:
# m.auto.continue_from(d.first("LP"), "two-parameter", second="gca")
```

The actions available depend on the point, as in XPPAUT's menus:

| Point | Actions |
|---|---|
| HB | `periodic`, `two-parameter`, `extend`, `new` |
| LP | `two-parameter` |
| BP | `switch`, `extend`, `new`, `two-parameter` |
| PD | `doubling`, `two-parameter`, `fixed-period`, `extend` |
| TR | `two-parameter`, `fixed-period`, `extend` |
| periodic point | `extend`, `fixed-period` |
| steady-state point | `extend` |

An action that does not apply raises a `ValueError` that lists the ones
that do.

## Settings

```python
m.auto.set(ds=0.01, dsmax=0.05, nmax=500, npr=50, parmin=0, parmax=2, ntst=30)
m.auto.settings          # all of them, with xs.auto.SETTINGS explaining each
```

A negative `ds` continues towards smaller parameter values. Settings can
also be passed to `equilibria()` and `continue_from()` as keyword arguments.

## The whole diagram

```python
full = m.auto.diagram       # every point computed so far
full.plot("V")              # max/min of V; full.plot("norm") also works
full.to_pandas()            # one row per point
full.branches()             # {branch number: Diagram}
m.auto.reset()              # start over
```

Plots use XPPAUT's colours: red and black for stable and unstable steady
states, green and blue for stable and unstable periodic orbits. Unstable
branches are dashed, and special points are labelled.

## Auxiliary quantities along a diagram

```python
t = m.auto.along("tension", d)  # d: a diagram, or m.auto.diagram
t.columns     # ['VW', 'min', 'max', 'stable', 'periodic', 'branch', 'label']
```

`along` gives an output column, a variable or an `aux` quantity, at every
point: its value at each steady state, and its minimum and maximum over
each periodic orbit. AUTO keeps whole orbits only at labelled points, so
the other orbit points give NaN; a smaller `npr` before the continuation
labels more of them. Each point's `u0`, `umax`, `umin` and `parameters`
are dicts whose keys ignore case, like the model's own names.

Eigenvalues along a branch of steady states, and Floquet multipliers along
a branch of orbits, are in each point:

```python
lam = [p.eigenvalues for p in d if not p.periodic]
mu = [p.multipliers for p in orbits]
for point in orbits:
    f = point.floquet
    if f and f.issues:
        print(point.index, point.label, f.issues, f.gap, f.band)
    if f and f.variation:
        v = f.variation
        print(v.difference, v.clearance, v.band)
```

In three to eight states, two independent variational integrations
test the **individual complex modes**. A tiny determinant error can
coexist with a wrong stability sign. Compare `f.gap` with `f.band` in
modulus units and `v.clearance` with `v.band` in normalized units. Refine
`ntst` and `ncol`, comparing points at the same parameter and on the
same branch. See [measurements and limitations](../development/floquet-screen.md).
The [four-state control](https://github.com/CesarPerdomoDiaz/xpplab/tree/09d019a78aeab0b6ec51e32177df7c94b4a43cc6/examples/studies/sheared-floquet)
includes neutral and weakly unstable cycles with identical waveforms.

## Saving a diagram, and its orbits

```python
m.auto.save("lecar.auto")        # settings, points and AUTO's restart data
m.auto.load("lecar.auto")        # later, or in another session: replaces the diagram
m.auto.continue_from(17, "extend")   # its labelled points carry on as before

sol = m.auto.orbit(6)            # the periodic orbit at point 6, one period
sol.plot("V")
```

The file is XPPAUT's `.auto` format (*AUTO > File > Save diagram*), so
XPPAUT and the desktop app open it too. Numbers are written in full, so a
loaded diagram is the one saved. `orbit()` is XPPAUT's *Import orbit*: the
orbit becomes the model's last run, and the analysis methods use it.

## Boundary value problems, homoclinic and heteroclinic orbits

AUTO's boundary value, homoclinic and heteroclinic starts are
`m.auto.start("bvp", ...)`, `start("homoclinic", ...)` and
`start("heteroclinic", ...)` (see [`Auto.start`](reference.md#xpplab.auto.Auto.start)),
tested against known answers in `python/tests/test_auto_bvp_homoclinic.py`.
The desktop app does not offer them yet.

**Boundary value problems.** Rescale the interval to `[0, 1]`, give one `b`
line per equation, and run the model so that AUTO starts from a solution
that satisfies the conditions. For `x'' = l x`, `x(0) = 0`, `x(1) = 1`:

```python
m.run()                      # the exact solution at l = 1
d = m.auto.start("bvp", "l", nmax=40, ds=0.05)
```

Each point agrees with `x'(0) = sqrt(l) / sinh(sqrt(l))`.

**Homoclinic orbits.** The start continues a long periodic orbit in two
parameters. Find the orbit first: continue periodic orbits from a Hopf point
until the period is large, import one with `auto.orbit(point)`, and put the
model's parameters at that point's values. Then give the saddle:

```python
m.auto.orbit(orbit_point)
m.set(a=orbit_point.value)
h = m.auto.start("homoclinic", "a", second="b", left=[0, 0],
                 unstable=1, stable=1)
```

`left=` is the saddle (and `right=` the second equilibrium of a
heteroclinic start); `unstable=` and `stable=` are the dimensions of its
manifolds. They fill the "Homoclinic info" box XPPAUT shows. The test uses
`x' = y`, `y' = x(1-x) - a y + b x y`: the curve starts where the period of
the orbits diverges and follows `a = 6b/7` for small `b`.

Limits:

- The starting orbit must be close to the homoclinic but not too long. A
  period of about 150 worked. With a period of 12 000 or more in the same
  model, and with a period of 370 in another, the first steps left the
  curve. Start from the first labelled orbit with a long period, not the
  longest.
- The first steps after the start can wobble before AUTO settles on the
  curve (a couple of per cent in the test); the test allows 1% on the
  settled points.
- Only 1-dimensional unstable and stable manifolds in the plane have been
  tested.

**Heteroclinic orbits.** A heteroclinic start continues a connection from the
saddle `left=` to the saddle `right=`. The last run is the first
approximation: a trajectory that leaves the first saddle along its unstable
manifold and arrives near the second; its length becomes the truncation
interval. The test uses the bistable front, `u'' + c u' + u(1-u)(u-a) = 0`:

```python
m.run()   # from near (1, 0) along the front to near (0, 0)
h = m.auto.start("heteroclinic", "c", second="a", left=[1, 0],
                 right=[0, 0], unstable=1, stable=1)
```

The connection from (1, 0) to (0, 0) lies exactly on `c = √2 (1/2 − a)`, and
AUTO's points agree with it to 1e-10 while both ends are saddles
(0 < a < 1), in either direction along the curve and whichever method made
the starting run. The orbit's least `v` matches the front's −1/(4√2).
Two things to watch:

- The starting run must actually leave the first saddle. Started 1e-6 from
  it, CVODE at its default tolerance stays there, and AUTO then finds
  nothing; at TOL = ATOL = 1e-10 it follows the front.
- Past a = 0 the end (0, 0) is no longer a saddle but a node, and the
  continued points drift away from the formula: a saddle-to-saddle
  connection no longer describes the front there.
