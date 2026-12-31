---
template: classroom.html
experiment: damping
hide:
  - toc
---

# Can a spring return without overshooting?

Pull a mass one unit to the right and release it from rest. **Will it
cross the center?** Try damping ratios $\zeta=0.25$, $1$ and $2$.
Before moving the slider, predict which case will be closest to the
center at $t=4$.

## Follow one point in two views { #experiment }

<!-- interactive investigation -->

The position graph tells you **when** the mass passes a point. The
phase plane tells you **which way** it is moving. Move the time slider
with the arrow keys. At the first crossing of $x=0$, is the velocity
$v$ positive or negative?

??? success "Check your prediction"
    With $\zeta=0.25$ the mass first crosses the center at about $t=1.88$.
    It is moving left, so $v<0$. At $t=4$ the three positions are
    $-0.33723$, $0.09158$ and $0.36888$. The middle case is closest.
    Adding more damping can slow the return.

## Read the phase portrait { #portrait }

In dimensionless units, the equations are
$\dot x=v$ and $\dot v=-x-2\zeta v$. The rates are
$\lambda_\pm=-\zeta\pm\sqrt{\zeta^2-1}$.

| Set $\zeta$ to | Look for | Reason |
| --- | --- | --- |
| 0 | A closed circle | The energy $(x^2+v^2)/2$ stays constant. |
| 0.25 | An inward spiral | The rates have negative real parts and nonzero imaginary parts. |
| 1 | A return without a crossing | The repeated rate is $-1$. Here $x=(1+t)e^{-t}$. |
| 2 | A slower final approach | The slow rate is $-2+\sqrt 3$, closer to zero. |

Try $\zeta=0.95$. A short observation can miss the first crossing.
The explorer uses the exact solution for **this release from rest**.
With a large enough initial push towards the center, even an overdamped
spring can cross it.

## Test the prediction in XPP Lab { #verify }

1. Set $\zeta=1$ and $t=4$. Choose **Run in XPP Lab**. The editor runs
   the same model from $t=0$ to $12$ with the fourth-order Runge–Kutta
   method. The time slider only selects a point to inspect.
2. Select **Export CSV**. Check the row at $t=4$ against $5e^{-4}$ for
   position and $-4e^{-4}$ for velocity. Expect about $0.09158$ and
   $-0.07326$.
3. In the source, change `init x=1,v=0` to `init x=1,v=-2`.
   Choose **Run simulation**. Does the mass cross the center now?

??? success "Explain the changed trajectory"
    The rates are unchanged. The new initial velocity gives
    $x(t)=(1-t)e^{-t}$, so the mass crosses at $t=1$.
    The equilibrium is still stable. A crossing and an instability
    are different observations.

### Reproduce the original experiment { #model }

Save this as `damping.ode` or use **Download model** to keep your
current damping ratio. The code below uses the starting value.

```ode
par zeta=0.25
x'=v
v'=-x-2*zeta*v
init x=1,v=0
@ total=12,dt=0.015625,meth=rungekutta
done
```

Next, [measure the integration error](numerical-convergence.md),
[compare with a sustained oscillation](video-course.md#part-4) or
[try a system with two attractors](pitchfork.md).
