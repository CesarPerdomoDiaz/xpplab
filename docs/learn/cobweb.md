# One-dimensional maps and cobwebs

[Abrir la práctica en español](es/mapas.md)

In this 30-minute lab, predict the stability of a fixed point, trace the first
two iterations by hand, and compare the predictions with a numerical orbit.
You need only basic algebra and the derivative of a quadratic.

## Trace two returns

The logistic map updates a population once per generation:

\[
x_{n+1}=f(x_n)=r x_n(1-x_n).
\]

Set $r=2.5$ and $x_0=0.1$. Compute $x_1$ and $x_2$ before opening the
[interactive map](../lab/index.md?lesson=cobweb). In **Map cobweb**, set
**Steps to show** to 2. Starting at $(x_0,x_0)$, move vertically to the curve
at $(x_0,x_1)$, then horizontally to $(x_1,x_1)$. Repeat this for $x_2$.
Read the first and final returns under the graph.

**Checkpoint.** You should get $x_1=0.225$ and $x_2=0.4359375$.
The curve is the loaded XPPAUT map evaluated on a grid. The dots are the
values XPPAUT stored during iteration. The trajectory CSV includes the initial
state in row zero.

## Predict attraction

1. Solve $f(x)=x$ and find $f'(x)=r(1-2x)$. At which fixed point does
   $|f'(x)|<1$ for $r=2.5$?
2. Set **Steps to show** to 12. Compare the early staircase with one starting
   at iteration 16. Why do the late steps switch sides of the fixed point?
3. Use **Export CSV** to estimate $(x_{n+1}-x^*)/(x_n-x^*)$ near the fixed
   point. Use a sample before rounding makes the denominator vanish.

**Checkpoint.** The fixed points are 0 and $1-1/r=0.6$. Their slopes are
2.5 and $-0.5$. The latter gives alternating errors of decreasing magnitude.

## Observe loss of stability

Change **r** to 3.2, **X at t=0** to 0.688, and **Iterations** to 100. Run the
simulation. Compare the first eight steps to eight starting at iteration 90.
Predict the signs and sizes of the initial errors around $x^*=0.6875$.

**Checkpoint.** The slope at $x^*$ is $2-r=-1.2$, so nearby errors initially
alternate and grow. Late iterates alternate near 0.51304 and 0.79946.
Check in the CSV that the two-step return is small while the one-step change
is appreciable. Submit your prediction, both plots' iteration windows and two
consecutive late values.

## Reproduce the trajectory

[Download the original model](../gallery/models/logistic_map.ode){ .md-button download="logistic_map.ode" }
[Download the cobweb notebook](../gallery/notebooks/05_map_cobweb.ipynb){ .md-button download="05_map_cobweb.ipynb" }

Use the downloaded model with the settings below to reproduce the second
browser experiment. The notebook starts both trajectories at 0.1. For
\(r=3.2\), this reaches the same two-cycle in the opposite order at iterations
99 and 100. Start at 0.688 to reproduce the transient and phase in the table.

=== "In the app"

    Open **logistic_map.ode**. In the workspace set **r** to **3.2**, the
    initial **X** to **0.688** and **Total** to **100**. Choose **Run** and
    read iterations 99 and 100 in **Data**.

=== "Command"

    With the model open, enter these commands to save all 101 states.

    ```text { #cobweb-command }
    set r=3.2 x=.688 total=100
    run
    export logistic-two-cycle.csv
    ```

=== "Python"

    Run this code in the folder containing the downloaded model.

    ```python { #cobweb-python }
    import xpplab

    with xpplab.load("logistic_map.ode") as model:
        trajectory = model.run(r=3.2, x=.688, total=100)
        trajectory.to_csv("logistic-two-cycle.csv")
        print(list(zip(trajectory["T"][-4:], trajectory["X"][-4:])))
    ```

| Iteration | \(r=2.5,\;x_0=0.1\) | \(r=3.2,\;x_0=0.688\) |
| ---: | ---: | ---: |
| 0 | 0.100000 | 0.688000 |
| 1 | 0.225000 | 0.686899 |
| 2 | 0.4359375 | 0.688220 |
| 99 | 0.600000 | 0.513045 |
| 100 | 0.600000 | 0.799455 |

To reproduce a late window in Matplotlib, construct the plotted vertices from
the recorded states:

```python
import matplotlib.pyplot as plt

states = trajectory["X"]
start = min(90, max(0, len(states) - 9))
x = states[start:start + 9]
vertices = [(x[0], x[0])]
for current, following in zip(x, x[1:]):
    vertices.extend([(current, following), (following, following)])
plt.plot([0, 1], [0, 1], "--", color="gray")
plt.plot(*zip(*vertices))
plt.xlabel("Current state")
plt.ylabel("Next state")
plt.axis("equal")
plt.show()
```

For another one-state map, open a local discrete model in the browser lab.
Its cobweb draws the observed return pairs directly from the trajectory.
