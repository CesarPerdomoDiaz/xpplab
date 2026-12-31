---
title: Tu primera simulación
description: Simula el crecimiento de una población y comprueba el resultado con la solución exacta del modelo logístico.
---

<div lang="es" markdown>

# Tu primera simulación

Una población de tamaño inicial 1 crece en un medio cuya capacidad de
carga es 3. En esta práctica, que puedes hacer en el navegador, comprobarás
cómo cambia la curva al variar la población inicial y la tasa de crecimiento.

[Abrir la simulación](laboratorio.md?lesson=first-model){ .md-button .md-button--primary }
[Descargar el modelo](../files/logistic.ode){ .md-button download="logistic.ode" }

## Lee la primera curva

Al abrir el laboratorio se ejecuta el modelo **Crecimiento logístico** con
`rate = 0.5`, `carrying = 3` y la población inicial `X = 1`. El mensaje
**201 muestras** indica que la simulación ha terminado. La población crece
hacia 3. En el instante final, $t=2$, alcanza aproximadamente **1,73**.
Pulsa **Exportar CSV** y consulta la última fila para ver el valor numérico
que guardó el programa.

## Cambia la tasa de crecimiento

1. Escribe `1.25` en **rate** y `0.75` en **X en t=0** (población inicial).
   Usa un punto como separador decimal en los dos campos.
2. Pulsa **Simular**. Aunque la población parte de un valor menor,
   la nueva curva llega a **2,41** en el mismo intervalo.
3. Contrasta el resultado con la solución de la ecuación logística.
   Para estos parámetros, $x(t)=3/(1+3e^{-1.25t})$.

¿Qué cambiará si la población empieza en 4? Haz una predicción, modifica
**X** y repite la simulación. El signo de la derivada
$dx/dt=\mathrm{rate}\,x(1-x/\mathrm{carrying})$ te indica si la población
crece o disminuye.

Para repetir el ejercicio en tu equipo, sigue la guía de
[instalación](instalacion.md) y la práctica
[Simular en el escritorio y en Python](escritorio-python.md).
En [Construye tu primer modelo](primer-modelo.md) escribirás la ecuación
y editarás su código. Después, [la práctica de neurociencia](neurociencia.md)
te guiará desde una membrana pasiva hasta el diagrama de bifurcación de una neurona.

En [Epidemiología](epidemias.md) comprobarás cuándo cambia la estabilidad de un equilibrio del modelo SIR.

</div>
