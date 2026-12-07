# Build a first model

[Construye tu primer modelo en español](es/primer-modelo.md){ lang=es hreflang=es }

The logistic growth model has one state, population \(x\), a growth rate \(r\) and a
carrying capacity \(K\). Its equation is
\(\dot x = r x (1-x/K)\).

[Run in the browser](../lab/index.md?lesson=first-model){ .md-button .md-button--primary }
[Download logistic.ode](files/logistic.ode){ .md-button download="logistic.ode" }
[Download lesson notebook](../gallery/notebooks/first-model.ipynb){ .md-button download="first-model.ipynb" }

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

## Change the growth rate and starting population

Use the downloaded model to compare the original population with a second
run that starts at 0.75 and grows at rate 1.25. The desktop source-editing
steps use the development app. The Python example and the notebook also
run with the published 0.2.0 package.

=== "In the app"

    Open **Model builder** above the source. Set `rate` to `1.25` and
    `x(0)` to `.75`, pressing Enter after each edit. Try **Undo source
    edit** and **Redo source edit**, then choose **Apply**. Read the new
    endpoint in **Time Series**. Use **File > Save session as Python
    script** to keep a record of the changes.

=== "Command"

    With `logistic.ode` open, enter these commands in the desktop command
    window. The last line saves all 201 samples beside the model.

    ```text
    builder par rate 1.25
    builder init x .75
    builder write logistic-edited.ode
    open logistic-edited.ode
    export logistic-edited.csv
    ```

=== "Python"

    Run this code from the folder containing `logistic.ode`. The assertion
    compares every stored population with the exact solution.

    ```python
    import numpy as np
    import xpplab as xs

    with xs.load("logistic.ode") as model:
        run = model.run(rate=1.25, x=.75)
        expected = 3 / (1 + 3 * np.exp(-1.25 * run.t))
        np.testing.assert_allclose(run["X"], expected, rtol=0, atol=2e-5)
    ```

    To save these changes in the model source with the development package,
    use [ModelBuilder](../reference/builder.md#change-the-growth-rate-of-a-logistic-model).

The faster-growing population starts below the original and overtakes it
before \(t=1\). Its exact solution is \(x(t)=3/(1+3\exp(-1.25t))\).

| Time | Original population | Edited population |
| ---: | ---: | ---: |
| 0 | 1.000000 | 0.750000 |
| 1 | 1.355588 | 1.613324 |
| 2 | 1.728351 | 2.407212 |

[Model builder command reference](../reference/builder.md)

Try a starting population of `4`. Predict whether the population rises
or falls, then run the model and inspect what happens as it approaches
the carrying capacity.
