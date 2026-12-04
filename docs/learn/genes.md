# Gene circuits

How can repression produce memory in one model and sustained oscillation in another?
Compare two dimensionless systems. Each variable describes a nonnegative activity
level. Production decreases with its input, and turnover removes activity at a
rate proportional to its level. The parameter values define mathematical
examples. They have no calibration to a particular organism.

[Download the toggle switch](../gallery/models/toggle_switch.ode){ .md-button download="toggle_switch.ode" }
[Download the repressilator](../gallery/models/repressilator.ode){ .md-button download="repressilator.ode" }
[Download the Python experiment](files/gene-circuits.py){ .md-button download="gene-circuits.py" }

## Can the same switch remember two different starts?

<!-- worked comparison: toggle_switch -->

The switch satisfies

$$
\dot x=\frac{a}{1+y^2}-x,\qquad \dot y=\frac{b}{1+x^2}-y.
$$

With \(a=b=4\), start at \((0.2,3)\), then exchange the initial values.
Which state wins? Open the downloaded file in the [browser lab](../lab/index.md)
under **Local .ode file or source**, inspect it, and run with end time 30 and
step 0.02. Compare both trajectories in the \((x,y)\) plane. In the desktop
app, open **Models > Classics**, load the same example and display its nullclines.
The low and high final values of \(x\) are about 0.268 and 3.732. Reflection
across \(x=y\) exchanges the two attracting equilibria. On the diagonal a
third equilibrium, near \((1.379,1.379)\), is a saddle. A trajectory started
exactly on the diagonal can approach it.

Now hold \(b=4\) and vary \(a\). At equilibrium,
\(y=b/(1+x^2)\) and \(a=x[1+b^2/(1+x^2)^2]\).
A fold occurs when this last expression has zero derivative with respect to
\(x\). Continue the equilibria in \(a\) and plot \(x\) vertically.
AUTO finds folds at approximately 3.229 and 5.796. Between them there are
two attracting states and one saddle. Starting on the low branch and
increasing \(a\) crosses a different fold from starting high and decreasing it.

```python
import xpplab as xs

--8<-- "gene-circuits.py:toggle"
```

In the desktop app set \(a=0.05\) with \(x=0.01,y=4\), find the nearby
equilibrium, then start **equilibrium continuation** in `a` with the bounds and
steps above. Inspect both `LP` entries. In Python, `switch_branch.plot("X")`
shows the same diagram.

## When does a ring start oscillating?

<!-- worked comparison: repressilator -->

Take \(h(s)=a/(1+s^3)\) and couple the three levels cyclically:

$$
\dot x=h(z)-x,\qquad \dot y=h(x)-y,\qquad \dot z=h(y)-z.
$$

At the symmetric equilibrium \(x=y=z=q\), \(a=q(1+q^3)\).
Writing \(k=-h'(q)=3q^3/(1+q^3)\), the real eigenvalue is \(-1-k\)
and the complex pair is \(-1+k/2\pm i\sqrt{3}k/2\).
Their real part crosses zero at \(k=2\). The predicted Hopf parameter is
\(3\sqrt[3]{2}\approx 3.780\), with onset period
\(2\pi/\sqrt{3}\approx 3.628\).

Run the repressilator in the browser at \(a=2\) and then at \(a=5\) with
the file's asymmetric initial levels, end time 150 and step 0.02. Observe
whether successive peaks decay or persist. Starting with three identical
levels keeps the solution on the symmetric subspace and can hide the instability.

```python
--8<-- "gene-circuits.py:ring"
```

In desktop AUTO start from the symmetric equilibrium at \(a=2\), continue in
`a`, select the `HB` point and continue periodic orbits. Plot the maximum and
minimum of \(x\) as the amplitude grows. The stable periodic branch emerges
towards larger \(a\). In Python, compare `cycle.period` and the extrema with
the last oscillations of `trajectory` at that same parameter.

**Exercise.** Set the end time to 75. Estimate the period from the last
consecutive maxima in the browser's trajectory CSV. Repeat with a step of
0.01 and use the same observation window. How much does the estimate move? For the switch,
predict which attractor survives just outside each fold, then test both
initial conditions. Save the settings and CSVs with your predictions.
