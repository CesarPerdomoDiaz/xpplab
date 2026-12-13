---
title: Tu primera simulación
description: Simula el crecimiento de una población y comprueba el resultado con la solución exacta del modelo logístico.
---

<div lang="es" markdown>

# Tu primera simulación

Una población empieza en 1 y dispone de recursos para llegar a 3. En esta
práctica probarás cómo cambia su crecimiento al variar las condiciones
iniciales. Puedes hacerla desde el navegador.

[Abrir la simulación](../../lab/index.md?lesson=first-model){ .md-button .md-button--primary }
[Descargar el modelo](../files/logistic.ode){ .md-button download="logistic.ode" }

## Lee la primera curva

Al abrir el laboratorio se ejecuta el modelo **Logistic growth** con
`rate = 0.5`, `carrying = 3` y la población inicial `X = 1`. El mensaje
**201 samples** indica que la simulación ha terminado. La población crece
hacia 3. En el instante final, $t=2$, alcanza aproximadamente **1,73**.
Con **Export CSV** puedes consultar el valor exacto que calculó el programa
en la última fila.

## Cambia la tasa de crecimiento

1. En el campo **rate**, introduce `1.25`. Para la población inicial **X at t=0**,
   introduce `0.75`. Usa un punto decimal en estos campos.
2. Pulsa **Run simulation**. Aunque la población parte de un valor menor,
   la nueva curva llega a **2,41** en el mismo intervalo.
3. Contrasta el resultado con la solución de la ecuación logística.
   Para estos parámetros, $x(t)=3/(1+3e^{-1.25t})$.

¿Qué cambiará si la población empieza en 4? Haz una predicción, modifica
**X** y repite la simulación. El signo de
$dx/dt=\mathrm{rate}\,x(1-x/\mathrm{carrying})$ te permite comprobar la
dirección de la curva.

Para repetir el ejercicio en tu equipo, sigue la guía de
[instalación](instalacion.md) y la práctica
[Simular en el escritorio y en Python](escritorio-python.md).
En [Construye tu primer modelo](primer-modelo.md) escribirás la ecuación
y editarás su código. Después, [la práctica de neurociencia](neurociencia.md)
te guiará desde una membrana pasiva hasta el diagrama de bifurcación de una neurona.

En [Epidemiología](epidemias.md) comprobarás cuándo cambia la estabilidad de un equilibrio del modelo SIR.

</div>
