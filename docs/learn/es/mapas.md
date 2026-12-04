# Introducción a XPP Lab: mapas y diagramas de telaraña

[English version](../cobweb.md)

En esta práctica de 30 minutos usarás XPP Lab desde el navegador para estudiar
una población que cambia de una generación a la siguiente. Necesitarás
resolver una ecuación de segundo grado y calcular su derivada. Puedes
descargar los datos y repetir la simulación con Python o con la aplicación
de escritorio.

## Calcula las dos primeras generaciones

El mapa logístico viene dado por $x_{n+1}=r x_n(1-x_n)$. Para $r=2.5$ y
$x_0=0.1$, calcula las dos primeras iteraciones. Abre el
[laboratorio interactivo](../../lab/index.md?lesson=cobweb). El selector
**Model** muestra *Logistic map*. En **Map cobweb**, escribe 2 en
**Steps to show**. El eje horizontal indica el estado actual y el vertical,
el siguiente.

Empieza en $(x_0,x_0)$, sube hasta la curva en $(x_0,x_1)$ y sigue
horizontalmente hasta la diagonal en $(x_1,x_1)$. Repite para la segunda
generación. Los dos valores esperados son $0.225$ y $0.4359375$. Cada punto
representa un par de valores consecutivos calculados por XPPAUT.

## Comprueba la estabilidad

1. Resuelve $x=r x(1-x)$. Evalúa la pendiente $r(1-2x)$ en los dos puntos
   fijos para $r=2.5$.
2. Muestra 12 pasos desde la iteración 0 y después desde la 16 con **First
   iteration**. Explica por qué los pasos cambian de lado y se acortan.
3. Pulsa **Export CSV**. Antes de que los valores coincidan por redondeo,
   calcula el cociente entre dos errores consecutivos respecto al punto fijo.

**Resultado esperado.** Los puntos fijos son 0 y 0.6. Sus pendientes son
2.5 y $-0.5$. Una perturbación pequeña cerca de 0.6 cambia de signo en cada
paso y su magnitud se reduce aproximadamente a la mitad.

## Busca un ciclo de dos generaciones

Cambia **r** a 3.2, **X at t=0** a 0.688 e **Iterations** a 100. Pulsa
**Run simulation**. Compara los primeros ocho pasos con los ocho que empiezan
en la iteración 90. Guarda tu predicción, las dos ventanas escogidas y dos
valores consecutivos del régimen final.

**Resultado esperado.** El punto fijo $x^*=0.6875$ tiene pendiente $-1.2$.
Al principio las perturbaciones alternan y crecen. Al final se alternan
valores próximos a 0.51304 y 0.79946. Comprueba en el CSV que $x_{n+2}$ queda
cerca de $x_n$ mientras que $x_{n+1}$ queda lejos.

## Repite el cálculo

Pulsa **Download model**. Abre el archivo en la aplicación de escritorio o
ejecuta este código en su carpeta con XPP Lab instalado:

```python
import xpplab

with xpplab.load("logistic_map.ode") as modelo:
    datos = modelo.run()
    print(list(zip(datos["T"][-4:], datos["X"][-4:])))
```

Para seguir estudiando, consulta el [itinerario de prácticas en inglés](../index.md)
o abre el [laboratorio de bifurcaciones](../../lab/continuation.md).
