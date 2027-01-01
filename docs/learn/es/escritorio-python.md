---
title: Simular en el escritorio y en Python
description: Ejecuta el modelo logístico con dos conjuntos de parámetros y compara los resultados en un CSV.
---

<div lang="es" markdown>

# Simular en el escritorio y en Python

<span class="xl-availability">Escritorio y Python</span> Para vincular gráficas y guardar proyectos, sigue [Compara y comparte simulaciones](proyectos.md) con la versión de desarrollo.

[Descarga logistic.ode](../files/logistic.ode){ .md-button download="logistic.ode" }

Guarda el archivo en una carpeta para la práctica. La variable `X`
representa una población, `rate` es su tasa de crecimiento y `carrying`
es la capacidad de carga del medio. Partirás de una población de tamaño 1,
con una tasa de crecimiento de 0,5 y una capacidad de carga de 3. Si necesitas
instalar el programa, consulta [Instalar XPP Lab](instalacion.md).

## En la aplicación de escritorio

1. En **File > Open**, abre el archivo descargado. Escribe `run` en la
   **Command Window** y pulsa Intro. Verás la población en **Time Series**.
2. Escribe `export inicial.csv` para guardar las columnas `T` y `X` en la
   carpeta del modelo. La última fila corresponde a $t=2$, con $X\approx1{,}72835$.
3. En la misma ventana, ejecuta las líneas siguientes, una a una. Usa el
   punto como separador decimal en todos los comandos.

```text
set rate=1.25 x=0.75
run
export rapido.csv
```

Compara la última fila de ambos archivos CSV. Con la tasa más alta, la
población llega a **2,40721** aunque su tamaño inicial era menor.

## En Python

Guarda este script como `poblacion.py` en la carpeta de `logistic.ode`.
El script escribe archivos CSV con los mismos nombres que los del ejercicio
anterior. Si quieres compararlos, guarda antes una copia de esos archivos.
Desde la carpeta del modelo, ejecuta `python poblacion.py`.

```python
import xpplab as xs

with xs.load("logistic.ode") as modelo:
    inicial = modelo.run()
    inicial.to_csv("inicial.csv")
    rapido = modelo.run(rate=1.25, x=0.75)
    rapido.to_csv("rapido.csv")
    print(f"{inicial['X'][-1]:.5f}", f"{rapido['X'][-1]:.5f}")
```

El programa muestra los dos valores finales. Las condiciones del segundo
ensayo dan la solución exacta $x(t)=3/(1+3e^{-1.25t})$. ¿Qué observarías
al repetirlo con una población inicial superior a 3? Puedes probarlo también
en la [simulación del navegador](primera-simulacion.md).

</div>
