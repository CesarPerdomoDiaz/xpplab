---
title: Construye tu primer modelo
description: Escribe una ecuación logística, cambia su población inicial y contrasta la trayectoria con la solución exacta.
---

<div lang="es" markdown>

# Construye tu primer modelo

Una población $x$ crece con tasa $r$ y capacidad de carga $K$ según la
ecuación logística $\dot x=rx(1-x/K)$. Vas a escribir esa ecuación,
modificar el modelo y comparar los resultados numéricos con la solución
exacta.

[Abrir en el navegador](laboratorio.md?lesson=first-model){ .md-button .md-button--primary }
[Descargar logistic.ode](../files/logistic.ode){ .md-button download="logistic.ode" }
[Descargar el cuaderno](cuadernos/first-model.ipynb){ .md-button download="first-model.ipynb" }

En el navegador la población inicial vale 1. Lee la curva en $t=2$,
cambia `rate` a `1.25` y la población inicial a `0.75`. Pulsa
**Simular** y compara el último valor con la tabla de abajo.
Usa un punto como separador decimal en la aplicación y en el código.
El cuaderno incluye el modelo y las instrucciones en español. En la tabla,
*Original* y *Edited* indican la población original y la modificada.

## Escribe la ecuación

1. Pulsa **New** en la aplicación de escritorio para crear un modelo.
2. En **Editor**, sustituye el texto de la plantilla por el siguiente modelo.
3. Pulsa **Apply** para ejecutar el modelo con los cambios. En **Time Series**
   verás cómo la población se acerca a la capacidad de carga.

```ode
--8<-- "logistic.ode"
```

La línea `init` fija la población inicial. En la línea `@` se establecen
el paso de integración y el tiempo final. Puedes cambiarlos en el editor.

## Cambia la tasa de crecimiento y la población inicial

Compara la trayectoria original con la de una población de tamaño inicial
0,75 y tasa de crecimiento 1,25. Los pasos de edición en **Model builder** requieren
la versión de desarrollo de la aplicación. El ejemplo de Python y el
cuaderno también funcionan con el paquete publicado 0.2.0.

=== "En la aplicación"

    Abre **Model builder**, encima del código. Cambia `rate` a `1.25` y
    `x(0)` a `.75`. Pulsa Intro después de cada cambio. Prueba **Undo source
    edit** y **Redo source edit** y pulsa **Apply**. Lee el valor final en
    **Time Series**. Con **File > Save session as Python script** puedes
    guardar cómo has obtenido esos resultados.

=== "Comandos"

    Abre `logistic.ode` e introduce estos comandos en la ventana de
    comandos. La última línea guarda las 201 muestras junto al modelo.

    ```text
    builder par rate 1.25
    builder init x .75
    builder write logistic-edited.ode
    open logistic-edited.ode
    export logistic-edited.csv
    ```

=== "Python"

    Ejecuta este código en la carpeta que contiene `logistic.ode`.
    La última línea contrasta cada muestra con la solución exacta.

    ```python
    import numpy as np
    import xpplab as xs

    with xs.load("logistic.ode") as model:
        run = model.run(rate=1.25, x=.75)
        expected = 3 / (1 + 3 * np.exp(-1.25 * run.t))
        np.testing.assert_allclose(run["X"], expected, rtol=0, atol=2e-5)
    ```

    Para guardar los cambios en el código del modelo con el paquete de
    desarrollo, consulta la [referencia de ModelBuilder](reference/builder.md#change-the-growth-rate-of-a-logistic-model).

La población con mayor tasa de crecimiento empieza siendo menor que la
original, pero la supera antes de $t=1$. Su solución exacta es $x(t)=3/(1+3e^{-1.25t})$.

| Tiempo | Población original | Población modificada |
| ---: | ---: | ---: |
| 0 | 1,000000 | 0,750000 |
| 1 | 1,355588 | 1,613324 |
| 2 | 1,728351 | 2,407212 |

¿Qué ocurrirá si la población empieza en 4? Haz una predicción, ejecuta el
modelo y comprueba desde qué lado se acerca a la capacidad de carga.

[Referencia de los comandos de edición](reference/builder.md) ·
[Práctica de neurociencia](neurociencia.md)

</div>
