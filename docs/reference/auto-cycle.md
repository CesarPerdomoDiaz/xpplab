# auto cycle

Start continuation from a simulated orbit when you have a good estimate
of one period and a point on the cycle.

## Syntax

```text
auto cycle
auto cycle PAR
```

- **In the app** choose the parameter in **Bifurcation**, then
  **Start from one cycle**.
- **In Python** call `m.run()`, inspect `m.auto.cycle_seed()` and use
  `d = m.auto.start("periodic", "PAR")`.

## Description

The app integrates from the current initial values with the current
solver settings. It checks the resulting trajectory and gives it to
XPPAUT's periodic start. The check runs before AUTO appends any rows.
A refused guess leaves the earlier diagram available. The fresh run
remains visible so you can examine why the endpoints differ.

In Python, `cycle_seed()` and `start` read the current table. You can
supply an orbit obtained with `m.limit_cycle(align=True)`. An imported
AUTO orbit is suitable only when its times are uniform. To continue
from a labelled point, use [auto from](auto-from.md) instead.

## Examples

### Does stronger nonlinear damping change the period?

The van der Pol oscillator satisfies
$\dot x=y$ and $\dot y=\mu(1-x^2)y-x$. With $\mu=1$, the outer
turn near $x=2.00862$, $y=0$ gives a convenient initial condition.
The origin is an equilibrium and would give no oscillation. The
estimated period below is rounded to make 512 equal integration steps.

```text
open classics/vanderpol.ode
set x=2.00862 y=0 mu=1
set option t0=0 trans=0 total=6.663296 dt=.01301425 nout=1
auto set ds=.02 dsmax=.02 parmin=.5 parmax=3 nmax=10 npr=3
auto set ntst=64 ncol=4 epsl=1e-9 epsu=1e-9 epss=1e-9 itnw=12 itmx=20
auto cycle mu
auto view 10
export cycles.csv auto-evidence
```

```python
import xpplab as xs

with xs.load(xs.example("classics/vanderpol.ode")) as m:
    m.set(x=2.00862, y=0, mu=1)
    m.set_options(t0=0, trans=0, total=6.663296, dt=.01301425, nout=1)
    trajectory = m.run()
    seed = m.auto.cycle_seed()
    print(seed.samples, round(seed.period, 5), round(seed.closure, 7))
    d = m.auto.start("periodic", "mu", ds=.02, dsmax=.02,
                     parmin=.5, parmax=3, nmax=10, npr=3, ntst=64,
                     ncol=4, epsl=1e-9, epsu=1e-9, epss=1e-9, itnw=12, itmx=20)
    print(len(d), d.termination, d[0].stability_description)
    print(round(d[-1].value, 5), round(d[-1].period, 5), d[-1].stability_description)
    d.to_csv("cycles.csv", evidence=True)
```

## Settings

Use a continuous model, ordinary time output, `T0=0` and `TRANS=0`.
Choose `TOTAL` close to one period. Pick `DT` and `NOUT` so the end
of the period is stored. The step size `DS` controls continuation,
while `NTST` and `NCOL` set the collocation mesh and order.

## Results

The initial row contains the guess. Its stability is unknown.
Over nine more steps $\mu$ rises to about 1.158 and the period rises
to about 6.786. The final row has a resolved stable sign on this mesh.
The run stops at the requested step limit. That endpoint has no
special dynamical significance.

## More about

For an exact planar cycle, the transverse multiplier equals
$\exp(\int_0^T \mu(1-x(t)^2)\,dt)$. The multiplier is positive and
much smaller than one here. An independent integration at the last
row gave about 0.000210. Integrate again from the corrected state
to check the return and compare on a finer mesh.

## Tips

A small endpoint gap can also occur after two turns or during slow
decay. Check the time trace and the spacing of successive maxima.
Vary the number of mesh intervals and compare at the same parameter
when checking convergence.

## Algorithms

API 37 checks the source, monotonicity and uniform spacing of the
stored times. A grid discrepancy above eight binary32 machine epsilons
relative to the full duration is refused. For each state, compare its
range with 16 binary32 epsilons times its largest absolute sample.
At least one state must move beyond that floor. In every such state
the endpoints must differ by at most 10% of its own range. This loose
test screens initial guesses. It gives no accuracy estimate for the
corrected branch. AUTO applies its own convergence tests.

## When it fails

A stationary guess needs a different initial state. If the end is far
from the start, integrate a longer transient and estimate the period
from successive maxima. Use the resulting point as the initial state,
reset the clock to zero, then try one period. A stopped integration
or a section table cannot supply the required trajectory.

## References

The [AUTO-07p comparison](../manual/auto07p.md) describes periodic starts.
The [Floquet checks](../development/floquet-screen.md) explain why a
computed orbit can still have unknown stability.

## See also

- [auto steady](auto-steady.md) locates equilibria and Hopf points.
- [auto view](auto-view.md) inspects the rows of a branch.
- [auto prepare](auto-prepare.md) integrates a suitable labelled cycle for phase analysis.

## Version history

Added in development with engine API 37.
