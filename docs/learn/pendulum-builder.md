# Build a nonlinear pendulum

The pendulum angle `theta` is measured in radians. The second state is its
angular velocity `omega`. Gravity supplies a restoring torque and drag
dissipates energy.

$$
\dot\theta=\omega,\qquad
\dot\omega=-k\sin\theta-c\omega.
$$

In the model, `strength` is $k$ and `drag` is $c$. Record a phase portrait
and test a prediction about the three equilibria visible in the chosen
plot. [Download the model](files/pendulum-builder.ode){ download="pendulum-builder.ode" } or try changing a
pendulum in the [browser laboratory](../lab/index.md).

## Build it in the desktop app

<!-- worked comparison: pendulum-builder -->

1. Choose **File → New from template → Blank model**. In the Editor,
   choose **Model builder → Add declaration**.
2. Add two **Differential equation** entries. Give `theta` the formula
   `omega` and give `omega` the formula `-strength*sin(theta)-drag*omega`.
3. Add **Parameter** entries `strength=1` and `drag=0.2`. Add
   **Initial value** entries `theta=1.1` and `omega=0`. Enter each one
   as a separate declaration.
4. Use **Integration setting** to add each of the settings below. Save
   the source, then press **Apply**. Change `strength` to `1.5` in the
   Workspace and run the model.
5. Open **Phase Plane**. Enable **Nullclines** and choose **All
   equilibria**. Export the SVG from **Phase Plane → Export** and the
   trajectory from **File → Export data as CSV or MAT**.
6. Save the session using **File → Save session as Python script**.

## Repeat it with commands

Run the following in the command window. Use a folder of your choice for
the model, session and exports by giving each filename a full path.

```text
new blank
builder insert theta'=omega
builder insert omega'=-strength*sin(theta)-drag*omega
builder insert par strength=1
builder insert par drag=0.2
builder insert init theta=1.1
builder insert init omega=0
builder insert @ total=18
builder insert @ dt=0.05
builder insert @ xp=theta
builder insert @ yp=omega
builder insert @ xlo=-4
builder insert @ xhi=4
builder insert @ ylo=-2
builder insert @ yhi=2
builder write pendulum-builder.ode
open pendulum-builder.ode
set strength=1.5
run
show phase
nullclines
eq all 100
export pendulum-run.csv
export pendulum-equilibria.csv equilibria
export pendulum-phase.svg phase
script pendulum-session.py
```

The visible equilibria have $\omega=0$ and angles $-\pi$, $0$ and $\pi$.
The two outer points are saddles. The center is a stable focus, and the
plotted trajectory spirals towards it. **All equilibria** starts Newton's
method in the plot's box. Iterates can converge to additional equilibria
outside the box, which also appear in the table.

## Repeat it in Python

Run this from the folder containing the downloadable model. It uses the
same engine to run the pendulum and check the visible equilibria.

```python
import xpplab as xs

with xs.load("pendulum-builder.ode") as m:
    m.parameters["strength"] = 1.5
    run = m.run()
    run.to_csv("pendulum-run.csv")
    box = {"THETA": (-4, 4), "OMEGA": (-2, 2)}
    equilibria = m.find_equilibria(guesses=100, box=box)
    equilibria.to_csv("pendulum-equilibria.csv")
    visible = sorted(
        (eq for eq in equilibria if abs(eq["THETA"]) <= 4),
        key=lambda eq: eq["THETA"],
    )
    assert [eq.kind for eq in visible] == ["saddle", "stable focus", "saddle"]
    ax = m.phase_plane("THETA", "OMEGA", xlim=(-4, 4), ylim=(-2, 2),
                      field=False, equilibrium=False)
    for eq in visible:
        ax.scatter(eq["THETA"], eq["OMEGA"], edgecolors="black",
                   facecolors="white" if eq.kind == "saddle" else "black")
    ax.figure.savefig("pendulum-phase.svg")
```

## Exercise

Double `strength` and compare the time between peaks near the stable
focus. Linearizing about $\theta=0$ gives the complex eigenvalues
$-c/2\pm i\sqrt{k-c^2/4}$. Use the imaginary part to predict the small
amplitude period. Compare it with the first two peaks and the last two
peaks. The prediction should improve as the amplitude decays.
