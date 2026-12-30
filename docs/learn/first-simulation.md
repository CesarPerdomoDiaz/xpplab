# Your first simulation

A population starts at 1 and has the resources to grow to 3. Use your browser
to see how its trajectory changes with the growth rate and starting population.

[Open the simulation](../lab/index.md?lesson=first-model){ .md-button .md-button--primary }
[Download the model](files/logistic.ode){ .md-button download="logistic.ode" }

## Read the first curve

The lab runs **Logistic growth** with `rate = 0.5`, `carrying = 3` and `X = 1`.
The message **201 samples** indicates that the run finished. By $t=2$, the
population has reached about **1.73**. Select **Export CSV** and read the
last row to see the computed value.

## Change the growth rate

1. Set **rate** to 1.25 and **X at t=0** to 0.75.
2. Select **Run simulation**. The population starts lower but reaches **2.41**
   in the same interval.
3. Check against the exact solution for this run, $x(t)=3/(1+3e^{-1.25t})$.

What if the initial population is 4? Predict the direction of change from
the sign of $dx/dt=\mathrm{rate}\,x(1-x/\mathrm{carrying})$, then try it.

[Install XPP Lab](../install.md) to [repeat the experiment on the desktop
and in Python](desktop-python.md). To edit the equation, [build a first
model](first-model.md). The [neuroscience lesson](neuroscience.md) goes
from a passive membrane to a neuron's bifurcation diagram.
