# Simulate on the desktop and in Python

<span class="xl-availability">Desktop and Python</span> For linked plots and portable runs, follow [Compare and share runs](projects.md) with the development build.

[Download logistic.ode](files/logistic.ode){ .md-button download="logistic.ode" }

Save the file in a new folder. The population `X` starts at 1, the growth rate
`rate` is 0.5 and the carrying capacity `carrying` is 3.
[Install XPP Lab](../install.md) if needed.

## Desktop app

1. Open the file with **File > Open**. Enter `run` in the **Command Window**.
   Watch the population in **Time Series**.
2. Enter `export inicial.csv` to save `T` and `X` in the model folder.
   At $t=2$ the last row gives $X\approx1.72835$.
3. Enter each of the following commands in turn.

```text
set rate=1.25 x=0.75
run
export rapido.csv
```

Compare the final rows. With faster growth, the population reaches **2.40721**
despite starting smaller.

## Python

Save this script as `poblacion.py` next to `logistic.ode` and run
`python poblacion.py` from that folder. This recreates both CSVs.

```python
import xpplab as xs

with xs.load("logistic.ode") as modelo:
    inicial = modelo.run()
    inicial.to_csv("inicial.csv")
    rapido = modelo.run(rate=1.25, x=0.75)
    rapido.to_csv("rapido.csv")
    print(f"{inicial['X'][-1]:.5f}", f"{rapido['X'][-1]:.5f}")
```

Compare the two printed values with the last rows. The exact solution for
the second run is $x(t)=3/(1+3e^{-1.25t})$. What happens if you start above 3?
Try it in the [browser simulation](first-simulation.md).
