# Build a first model

[Primera simulación en español](es/primera-simulacion.md){ lang=es hreflang=es }

The logistic growth model has one state, population \(x\), a growth rate \(r\) and a
carrying capacity \(K\). Its equation is
\(\dot x = r x (1-x/K)\).

[Run in the browser](../lab/index.md?lesson=first-model){ .md-button .md-button--primary }
[Download logistic.ode](files/logistic.ode){ .md-button download="logistic.ode" }

The browser opens with the population starting at 1. Read the curve at
\(t=2\), then set `rate` to `1.25` and the initial population to `0.75`.
Choose **Run simulation** and compare the endpoint with the exact solution below.

## Enter the equation

1. Choose **New** in the desktop app to open a model draft.
2. In the **Editor**, replace the template's text with this model.
3. Choose **Apply** to save the model and run it. Open **Time Series** to
   see the population approach the carrying capacity.

```ode
--8<-- "logistic.ode"
```

The `init` line sets the starting population. The `@` line sets the
integration step and the end time. Change either in the source editor.

## Edit values in the form

Open **Model builder** above the source. Set `rate` to `1.25` and
`x(0)` to `.75`, pressing Enter after each edit. The text below the
form shows what changed. Try **Undo source edit** and **Redo source
edit** before choosing **Apply** again.

The exact solution for the edited model is
\(x(t)=3/(1+3\exp(-1.25t))\). At \(t=2\) the curve should be near 2.41.
Use **File > Save session as Python script** to keep a record of the
desktop actions. [Model builder command reference](../reference/builder.md)

## Repeat it in Python

Save the downloadable `logistic.ode` and run this script from the same
folder.

```python
import math
import xpplab as xs

with xs.ModelBuilder.from_file("logistic.ode") as draft:
    draft.par(rate=1.25)
    draft.init(x=.75)
    with draft.model() as model:
        run = model.run()
        expected = 3 / (1 + 3 * math.exp(-2.5))
        assert abs(run["X"][-1] - expected) < 2e-5
```

Try a starting population of `4`. Predict whether the population rises
or falls, then run the model and inspect what happens as it approaches
the carrying capacity.
