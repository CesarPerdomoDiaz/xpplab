---
template: classroom.html
experiment: pitchfork
hide:
  - toc
---

# Can the same system have two destinations?

Start at $x_0=0.10$ and then at $-0.10$. In both trials the rule is
$\dot x=ax-x^3$. **Will the trajectories meet in the long run?**
Predict what happens for $a=1$, then compare with $a=-1$.

## Compare opposite starting points { #experiment }

<!-- interactive investigation -->

The first plot shows possible equilibria as the parameter changes.
The moving point is the **current state** at the selected time. It
can lie between the branches. In the second plot, time moves along the
horizontal axis and $a$ stays fixed.

1. With $a=1$, move the initial state from $0.05$ through zero to $-0.05$.
   What changes when you cross zero?
2. Leave $x_0=0.10$. Move $a$ from $1$ down to $0$ and then to $-1$.
   Compare the two curves at $t=4$ and $t=12$.

??? success "Check the three cases"
    At $a=1$ the sign of the initial state determines which of the two
    stable equilibria the solution approaches. Starting exactly at zero
    leaves it there. With $a=-1$ both solutions approach zero rapidly.
    With $a=0$ they also approach zero, but so slowly that the positive
    solution is still about $0.08980$ at $t=12$.

## Why the branches split { #branches }

Set $f(x)=x(a-x^2)=0$. The origin is always an equilibrium.
For $a>0$, two more equilibria appear at $x=\pm\sqrt a$.
Use $f'(x)=a-3x^2$ to test what happens after a small displacement.

| Parameter | At the origin | At the other equilibria |
| --- | --- | --- |
| $a<0$ | Negative slope, attracting | None |
| $a=0$ | Zero slope, inspect the cubic term | None |
| $a>0$ | Positive slope, repelling | Slope $-2a$, both attracting |

This is a **supercritical pitchfork bifurcation**. For $a>0$, the
positive and negative half-lines are two **basins of attraction**.
The unstable origin separates them. Compare the
[balancing pencil experiment](video-course.md#part-2) for another
example of sensitivity to the starting state.

## Test a difficult case in XPP Lab { #verify }

1. Set $a=0$, $x_0=0.10$, $t=12$. Choose **Run in XPP Lab**.
   The lab integrates the solid trajectory from $0$ to $12$.
2. Select **Export CSV**. Check the last position against
   $x(t)=x_0/\sqrt{1+2x_0^2t}$. Why does a zero derivative at the
   origin fail to decide stability?
3. Set `par a=1.00` in the editor. Choose **Run simulation** and
   export the CSV. Change `init x=0.10` to `init x=-0.10` and repeat.
   Compare both runs at $t=4$.

??? success "Explain the results"
    At $a=0$, the term $-x^3$ points towards zero on both sides.
    The exact solution decays algebraically. At $a=1$, the two
    positions at $t=4$ are about $0.98380$ and $-0.98380$.
    The equation is odd in $x$, so the two solutions are mirror images
    at every time. A single simulation starting at zero misses both attractors.

### Reproduce the original experiment { #model }

Save this as `pitchfork.ode`. **Download model** uses your current
parameter and starting state instead. In either case the simulation
uses RK4 and 64 steps per time unit.

```ode
par a=1.00
x'=a*x-x^3
init x=0.10
@ total=12,dt=0.015625,meth=rungekutta
done
```

Compare this split with the [fold in the fish population](explore.md)
or [explore bistability in a genetic switch](genes.md).
