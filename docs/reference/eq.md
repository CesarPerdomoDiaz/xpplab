# eq

Find an equilibrium near the initial values, with its eigenvalues and its
stability.

## Syntax

```
eq
eq inspect [N]
```

- **In the app:** the **Equilibrium** button, or XPPAUT's keys `S G`.
- **In Python:** `e = m.equilibrium()`, or from a guess:
  `m.equilibrium({"V": -0.4, "W": 0})`.

## Description

`eq` looks for a point where the model stands still, where every derivative
is zero. It starts from the initial values shown in the Workspace and
improves them with Newton's method until the point stops moving. It prints
the point, the eigenvalues of the model's Jacobian there, and the kind of
equilibrium they make it: a stable or unstable node, a stable or unstable
focus, or a saddle.

For a resolved planar saddle in a flow, `eq` can also draw four branches
in the Phase Plane. Two approach the saddle in forward time. The other
two depart. These curves can form boundaries between different outcomes.

Which equilibrium `eq` finds depends on where it starts. A model may have
several, and `eq` finds the one Newton's method reaches from the initial
values, usually the nearest. To find all of them, use
[eq all](eq-all.md).

### Check the result

Choose **Equilibrium checks** in the Phase Plane, or type `eq inspect`
after a solve. Use `eq inspect 2` for the second displayed point. The
window shows the original spectrum, the checked spectrum, residuals and
the estimated size of another correction. The commands work in batch
mode too. A diamond means unresolved stability. A square marks a result
computed with earlier parameters or a different map setting.

A zero residual establishes that the evaluated right-hand side vanishes.
It cannot distinguish a center from a spiral. At the Wilson–Cowan onset,
set `drive=0 bias=0 u=.25 v=.25`. XPPAUT's default forward difference
gives a real part near +0.000854. The exact real part is zero. Central
differences return a value close to rounding error. The numerical
evidence withholds both stability counts here. For a critically damped
oscillator the repeated eigenvalue can leave the type unresolved while
both directions are clearly stable.

The [verification procedure](../python/analysis.md#check-a-fixed-point)
keeps the original coordinates and spectrum. It can verify a nearby
point when only the residual or correction prevents a stability
decision. A cluster still leaves the spectral type unresolved. Inspect the reported
displacement and repeat with tighter solver settings before using a
sensitive result. A finite random search can miss roots.

An excellent residual and agreeing finite differences can still give
the wrong sign. Consider $x'=x(s^2-x^2)/(s^2+x^2)$ at $x=0$ with
$s=10^{-8}$. The exact slope is $+1$, but a centered difference with
step $h$ gives $(s^2-h^2)/(s^2+h^2)$, close to $-1$ for $h\gg s$.
Both samples can lie beyond the attracting equilibria at $\pm s$.
The engine compares against a local derivative through the compiled
equations and marks this result unresolved. A change of state units
can help separate the scales before repeating the analysis.

The reciprocal condition shown in the window concerns the equations
for the root. A well-conditioned root can have a sensitive spectrum.
API 37 also checks changes of units and probes the imaginary axis or unit
circle near the computed modes. The conditioning warning can come from
either test. Keep the original spectrum and treat the sign as unresolved.

A stop-only event such as `global -1 tension {arret=1}` can leave the
local flow near a kite equilibrium unchanged. The check samples the
stopping condition around the point. A zero or crossing near the root,
a reset or a time-dependent condition leaves stability unresolved.

## Examples

### Three equilibria, three starts

The Morris-Lecar model, as it opens, has three equilibria. From its own
initial values:

1. [Open the Morris-Lecar model](example:lecar.ode).
2. [Find the equilibrium](cmd:eq).

```
eq
```

```python
import xpplab as xs

m = xs.load(xs.example("lecar.ode"))
e = m.equilibrium()
print(e.kind, e["V"], e["W"], e.eigenvalues)
```

The command window answers:

```
Equilibrium (saddle): V=-0.142535 W=0.034049
  eigenvalues: 1.03+0i -0.30101+0i
  4 branches of its stable and unstable manifolds drawn in the phase plane.
```

Now start from two other points:

```
set v=-0.4 w=0
eq
set v=0.1 w=0.3
eq
```

```python
low = m.equilibrium({"V": -0.4, "W": 0})
high = m.equilibrium({"V": 0.1, "W": 0.3})
```

| Start | Kind | V | W | Eigenvalues |
|---|---|---|---|---|
| the initial values (−0.144, 0.03) | saddle | −0.142535 | 0.034049 | 1.03, −0.30101 |
| (−0.4, 0) | stable node | −0.382505 | 0.001286 | −0.40276, −0.89036 |
| (0.1, 0.3) | unstable focus | 0.027610 | 0.269240 | 0.52042 ± 0.7811 i |

How to read it. The stable node is the neuron at rest: two negative real
eigenvalues, so every small disturbance dies away without oscillating. The
saddle is the threshold: one positive and one negative eigenvalue, and its
stable manifold is the line in the phase plane that separates a disturbance
that dies away from one that fires a spike. The unstable focus sits inside
the loop that a spike traces: complex eigenvalues with positive real part,
so trajectories spiral away from it.

### Where the starting point ends up depends on the start

The [run](run.md) page shows the same model firing one spike and coming to
rest at `V` = −0.3825. That is the stable node in the table above: a run
from the initial values ends there, and `eq` from the same initial values
finds the saddle instead. Newton's method looks for the nearest point where
the derivatives vanish, whether or not trajectories go there; a run follows
the trajectories.

## Settings

| Setting | Name | Meaning | Advice |
|---|---|---|---|
| **Initial values** | the variables' names | Where Newton's method starts. | Set them near the equilibrium you want: `set v=-0.4 w=0`. |
| **Newton tolerance** | `newt_tol` | The search stops when its step is smaller than this. | The default 0.001 is enough to classify; lower it (1e-8) when the digits matter. |
| **Newton iterations** | `newt_iter` | The search gives up after this many steps. | The default is 100. Raise it only if the search fails close to an equilibrium. |
| **Jacobian step** | `jac_eps` | The step of the finite differences that form the Jacobian. | The default 0.001 suits variables of order one; scale it with the model's variables. |
| **Bound** | `bound` | The search gives up if a value grows past this. | As for a run. |

## Results

- **The command window** prints the kind, the point and the eigenvalues,
  and for a saddle how many manifold branches were drawn.
- **The Phase Plane** marks the equilibrium, and for a saddle draws its
  manifolds.
- **Workspace > Initial values > From equilibrium** makes the last
  equilibrium found the initial values.
- **In Python** `m.equilibrium()` returns an `Equilibrium`: `e["V"]` is a
  value, `e.eigenvalues` the original spectrum, `e.stable` the verdict
  (`True`, `False` or `None` if unresolved),
  `e.kind` the words above. With `set_initial=True` the equilibrium becomes
  the initial values, which is where [auto steady](auto-steady.md) starts.
  `m.manifolds()` returns the equilibrium and a list of `(kind, run)`
  pairs for the one-dimensional sides of a saddle. With engine API 37,
  inspect `run.diagnostics["status"]` and `last_sample_time`. A run
  stopped by `BOUND` keeps its prefix. A false `pair_visible` means
  that binary32 output cannot represent the starting displacements
  accurately. From engine API 38, `pair_error` measures the larger
  relative error of the two offsets, before and after scaling each
  coordinate by the larger of one and its absolute root value.
  `root_ratio` compares the scaled Newton correction with the scaled
  offset. Inspect the paths only when the sample times advance.

## More about

**Equilibria.** A point x* where f(x*) = 0, so that the model x' = f(x)
does not move. Near it the model behaves like its linearisation,
d' = J d, where J is the Jacobian of f at x* (the matrix of the partial
derivatives of each component of f with respect to each variable) and
d = x - x* is the distance from the equilibrium.

**Stability from the eigenvalues of J.** Each eigenvalue is a rate: a
disturbance along its eigenvector grows or decays like exp(eigenvalue × t).
The equilibrium is stable when every eigenvalue has a negative real part.
In the plane that gives five kinds:

| Eigenvalues | Kind | Trajectories nearby |
|---|---|---|
| both real and negative | stable node | come straight in |
| both real and positive | unstable node | go straight out |
| real, of opposite signs | saddle | come in along one direction, leave along the other |
| complex, negative real part | stable focus | spiral in |
| complex, positive real part | unstable focus | spiral out |

A pair of complex eigenvalues on the imaginary axis is a *centre* in the
linearisation; the nonlinear terms decide whether it is stable.

**Manifolds of a saddle.** The *stable manifold* is the set of points whose
trajectories end at the saddle, the *unstable manifold* the set of points
whose trajectories started there. In the plane each is a pair of curves
leaving the saddle along the eigenvectors. They organise the whole phase
plane.

**Newton's method** solves f(x) = 0 by repeating the step: replace x by
the point where the linearisation of f at x is zero. It converges fast once
close, but from far away it can go to any root, or to none.

**Maps.** For a map, x(n+1) = F(x(n)), an equilibrium is a fixed point,
and it is stable when every eigenvalue of the Jacobian of F lies inside the
unit circle. `eq` can also report an unresolved sign. It only traces a
map's forward unstable branches. An incoming branch needs an inverse
map. Changing the sign of the clock still applies the forward rule.

## Tips

- If `eq` finds an equilibrium you did not expect, set the initial values
  close to the one you want and try again.
- To see all the equilibria, draw the nullclines (`nullclines`): every
  crossing of two nullclines is an equilibrium.
- Before [auto steady](auto-steady.md), use `eq` to put the model on the
  equilibrium you want to follow.

## Algorithms

`eq` calls XPPAUT's own routine for *Sing pts > Go*: Newton's method with
a Jacobian formed by finite differences, then the eigenvalues of that
Jacobian, and for a saddle the integration of its manifolds from points a
small distance along the right eigenvectors. The default displacement is
one tenth of the absolute time step with the largest vector component
normalized to one. API 38 uses the checked equilibrium, extrapolated
Jacobian and a separate comparison against the compiled derivative.
A loose one-sided Jacobian can give correct eigenvalues and incorrect
directions. Earlier libraries can also center the pair on the uncorrected
root. Reduce the step and compare the paths, or set a
separate offset with [shoot](shoot.md). A failed direction check leaves
the equilibrium available. The settings are XPPAUT's own:
`NEWT_TOL` (0.001), `NEWT_ITER` (100) and `JAC_EPS` (0.001) by default.

## When it fails

| Message | Why | What to do |
|---|---|---|
| `No equilibrium found near that point (Newton's method did not converge).` | Newton's method did not converge from the initial values, or the model has no equilibrium. | Start closer: draw the nullclines and set the initial values near a crossing. A model such as x' = x² + 1 has none. |
| An equilibrium far outside the region of interest | Newton's method went to another root. | Start closer, or use [eq all](eq-all.md) with the Phase Plane's window around the region. |
| `No model loaded.` | There is no model. | Open one first. |

## References

- Strogatz, S. H. (2015). *Nonlinear Dynamics and Chaos*, 2nd edition.
  Westview Press. Chapters 5 and 6 (linear systems and the phase plane).
- Kuznetsov, Y. A. (2004). *Elements of Applied Bifurcation Theory*, 3rd
  edition. Springer. Chapter 2.
- Ermentrout, B. (2002). *Simulating, Analyzing, and Animating Dynamical
  Systems: A Guide to XPPAUT for Researchers and Students*. SIAM.

## See also

- [eq all](eq-all.md): every equilibrium in a region.
- [auto steady](auto-steady.md): following an equilibrium as a parameter
  changes.
- [Tutorial: why does a neuron fire?](../manual/neuron-tutorial.md), which
  uses these three equilibria.

## Version history

Introduced in 0.1.0. API 33 adds numerical evidence and `eq inspect`.
