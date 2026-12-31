# Four experiments in dynamics

[Video library](../videos.md)

Predict what changes, run the experiment, then check one number. The
videos open on YouTube. You can do all four experiments without watching.

## 1. How long do predictions agree? {#part-1}

[Watch the double pendulum on YouTube · English audio](https://www.youtube.com/watch?v=NZEV180gMWU)

Two angles describe the pendulum's position. Predicting its motion
also requires both angular velocities. Try the same question about
initial states in a different system, [Lorenz convection](lorenz.md).

1. [Open Lorenz in the browser](../lab/index.md?lesson=lorenz). Use
   $(1,1,1)$, RK4, step 0.01 and end time 40. Export the CSV.
2. Change only the initial **X** to 1.00001. Run again and export.
3. At equal times compute the distance
   $d=\sqrt{(\Delta X)^2+(\Delta Y)^2+(\Delta Z)^2}$.

**Check.** The initial $d$ is about $10^{-5}$. At $t=20$ expect about
$0.011$, roughly a thousand times larger. Repeat with step 0.005.
Late values can depend on rounding and step size. One separating pair
alone cannot establish chaos.

## 2. Which way does a pencil fall? {#part-2}

[Watch the balancing pencil on YouTube · English audio](https://www.youtube.com/watch?v=PW4pZIWf0oU)

For a uniform rod of length $L=0.19$ m pivoted at one end without
friction, a small angle $u$ from upright obeys
$\ddot u\approx 3gu/(2L)$. With $g=9.81$ m/s², the growth rate is
$\sqrt{3g/(2L)}\approx8.80$ per second. The other rate is $-8.80$.
A displacement can shrink if the initial velocity is chosen just right.

[Open the saddle experiment](../lab/index.md#saddle). Select
**Tilted saddle** and **Trace branches**. This simpler linear model
uses $X'=X+4Y$, $Y'=-2Y$. Before moving **Saved sample**, predict
whether the stable branch will move inward or outward.

**Check.** The trace is $1-2=-1$ and the determinant is $-2$.
The eigenvalues have opposite signs. On $3X+4Y=0$ the state decays
as $e^{-2t}$ in forward time. The saved stable trace moves outward
because it runs backward. Read the times in reverse to see decay.

[Start on opposite sides of a basin boundary](pitchfork.md) to see
how two small displacements can lead to different attractors.

## 3. Can two stable systems produce growth? {#part-3}

[Watch the switching lesson on YouTube · English audio](https://www.youtube.com/watch?v=4UH9TljcPI0)

For $\dot z=Az$ or $\dot z=Bz$ with $z=(x,y)^T$, take

$$
\begin{aligned}
A&=\begin{pmatrix}-0.1&1\\-4&-0.1\end{pmatrix},\\[4pt]
B&=\begin{pmatrix}-0.1&4\\-1&-0.1\end{pmatrix}.
\end{aligned}
$$

Try Lyapunov's direct method. Differentiate $V_A=4x^2+y^2$ under
$A$ and $V_B=x^2+4y^2$ under $B$. Each gives $\dot V=-0.2V$.
What happens to the value of $V$ when you switch formulas?

[Download the two modes](files/course-switch.ode){ download="course-switch.ode" }
and [open the lab](../lab/index.md). Choose **Local .ode file or source**,
open the file, **Inspect model** and **Apply file settings**. One
displayed time unit equals $\pi/4$ in the equations above.

1. Run $A$ (`k=1`) from $(1,0)$ until the displayed time is 1.
   Here $xy<0$ between the axes. Expect $(0,-2e^{-\pi/40})$.
2. At this axis crossing, edit the source to read `par k=4` and
   `init x=0,y=-1.84893`. Run $B$ for another displayed unit.
   Now $xy>0$ between axes.

**Check.** You should reach $(-4e^{-\pi/20},0)\approx(-3.41854,0)$.
Every switch multiplies the active quadratic form by four. Repeating
the two stages multiplies the distance from the origin by 3.41854
each time, even though each fixed mode decays.

## 4. Does the rhythm return? {#part-4}

[Watch the limit cycle on YouTube · English audio](https://www.youtube.com/watch?v=cxIJp0ttWbE)

[Download the oscillator](files/course-cycle.ode){ download="course-cycle.ode" }
and [open it in the lab](../lab/index.md) as in part 3. It follows
$\dot x=4(x-x^3/3-w)$ and $\dot w=(x+0.8)/4$.

1. Run from $(0,0)$ to time 72 with step 0.01. Export the CSV.
   For each upward crossing of $X=0$, record the first positive sample.
2. Edit the source to read `init x=2,w=0` and run again. Compare the phase portraits and
   the times between successive upward crossings.

**Check.** The last two crossings occur near 47.52 and 60.89 for the
first start, 52.25 and 65.62 for the second. Both differences are
13.37. The orbits approach the same loop with different timing.
[Explore the radial clock](phase.md#explore-the-radial-clock) to see
this distinction in a system with an exact solution.
Compare this sustained rhythm with a [damped spring](damping.md).
Which phase portrait shrinks towards a point?
