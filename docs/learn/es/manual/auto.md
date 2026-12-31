# Análisis de bifurcaciones con AUTO { #bifurcation-analysis-with-auto }

Un **diagrama de bifurcación** muestra cómo cambia el comportamiento de
un sistema a largo plazo al variar un parámetro. Permite ver dónde
aparecen, desaparecen o pierden estabilidad los equilibrios y dónde
nacen las oscilaciones. XPP Lab calcula estos diagramas con **AUTO**
(E. Doedel), el mismo código de continuación que incorpora XPPAUT.

## La idea en pocas palabras { #the-idea-in-brief }

Elige un parámetro, por ejemplo una corriente `I`. AUTO parte de un
equilibrio y lo sigue paso a paso a medida que varía `I`. En cada paso
calcula el equilibrio y comprueba su estabilidad. Cuando detecta un
cambio cualitativo, marca un **punto especial**.

| Etiqueta | Nombre | Qué ocurre |
|---|---|---|
| LP | Punto límite (pliegue, silla-nodo) | Dos equilibrios se unen y desaparecen. La rama cambia de dirección. |
| HB | Bifurcación de Hopf | Un par de autovalores complejos conjugados cruza el eje imaginario y aparece una rama de órbitas periódicas. |
| BP | Punto de ramificación | Dos ramas se cruzan, algo habitual en sistemas con simetría. |
| PD | Duplicación de período | Una órbita pierde estabilidad y aparece otra de período doble. |
| TR | Toro (Neimark-Sacker) | Una órbita pierde estabilidad y puede aparecer un movimiento cuasiperiódico. |
| LP (en órbitas) | Pliegue de ciclos límite | Dos órbitas periódicas se unen y desaparecen. |
| EP | Punto final | Lugar donde se detuvo el cálculo. |

Los tramos estables se dibujan con línea continua y los inestables con
línea discontinua. Los colores siguen la convención de XPPAUT. Los estados
estacionarios aparecen en rojo (estables) y negro (inestables), y las órbitas
periódicas en verde (estables) y azul (inestables). Las páginas de referencia
explican cómo interpretar cada parte de la ventana. Consulta
[auto steady](../reference/auto-steady.md) para los estados estacionarios
y [auto from](../reference/auto-from.md) para las continuaciones posibles
desde cada tipo de punto.

## Una sesión típica { #a-typical-session }

1. **Parte de un equilibrio.** Simula el modelo hasta que se estabilice
   o pulsa **Equilibrium**. **Follow steady states** también refina el punto
   inicial con el método de Newton, pero AUTO necesita empezar cerca de un
   equilibrio.
2. **Elige el parámetro** y su intervalo (**Par min** y **Par max**).
3. **Pulsa Follow steady states.** Los puntos especiales aparecen en la
   tabla y en el gráfico. Las etiquetas mantienen suficiente espacio para
   que se puedan leer al cambiar la escala. Sitúa el puntero sobre un
   marcador para ver el número de punto, el tipo y el valor del parámetro.
4. **Selecciona un punto especial** en la tabla o el gráfico y elige
   cómo continuar.
    - Desde **HB**, pulsa *Periodic orbits from this Hopf point* o sigue
      una curva de puntos de Hopf en dos parámetros.
    - Desde **LP**, sigue una curva de pliegues en dos parámetros.
    - Desde **BP**, elige *Switch to the other branch*.
    - Desde **PD**, sigue la rama de período doble.
5. Para las curvas en dos parámetros, elige primero **2nd param.**.
   El resultado aparece en la pestaña **Two parameters**.
   [Bifurcaciones de codimensión dos](codim2.md) desarrolla un ejemplo con
   los puntos de cúspide y de Bogdanov-Takens donde se unen las curvas.

Pruébalo. [Abre el modelo de Morris-Lecar](example:lecar.ode), aplica
el conjunto `hopf` (Workspace > Sets) y
[sigue los estados estacionarios al variar iapp](cmd:auto steady iapp).

## Comprueba el diagrama con simulaciones { #check-the-diagram-with-simulations }

Conviene contrastar el diagrama calculado con simulaciones directas.
En el modo *Max / min*, **Workspace > Range** ejecuta el modelo una vez
por cada valor del parámetro y registra el máximo y el mínimo de una
variable. Si el parámetro y la variable coinciden con los de la ventana
Bifurcation, estos extremos aparecen como puntos grises en el diagrama de
AUTO. Si la simulación dura lo suficiente y has descartado el transitorio,
los extremos deberían acercarse a las ramas estables. Una discrepancia
puede indicar que la trayectoria aún no ha alcanzado el régimen final.
Consulta [range](../reference/range.md).

## Ajustes numéricos { #the-numerical-settings }

Hay tres ajustes especialmente importantes. Fija primero **Par min** y
**Par max**, los límites del intervalo del parámetro. AUTO los comprueba
al terminar cada paso, por lo que el último punto puede quedar fuera.
El signo de **Step DS** indica el sentido de avance. Usa un valor negativo
para empezar hacia valores menores. **DS max** controla la calidad del
trazado. Un valor menor da una curva más suave y reduce la posibilidad de
pasar por alto puntos especiales. Para órbitas periódicas con picos
pronunciados, como los potenciales de acción, aumenta **Mesh NTST** a
50 o 100. Mantén **Max steps** bajo, pues las ramas de órbitas a menudo
forman un lazo cerrado que AUTO vuelve a recorrer. Todos los ajustes
se describen en [auto set](../reference/auto-set.md).

## Guarda un diagrama y retoma el trabajo { #saving-a-diagram-and-coming-back-to-it }

**Save...**, debajo de los botones, guarda el diagrama en un archivo
`.auto` con el formato de *AUTO > File > Save diagram* de XPPAUT.
**Open...** lo recupera. Al día siguiente puedes elegir un punto
etiquetado y continuar. **Show this orbit as the run** convierte un período
de una órbita periódica en la simulación actual para utilizarlo en el
plano de fases, las series temporales y las herramientas de Analysis.
Consulta [auto save](../reference/auto-save.md),
[auto load](../reference/auto-load.md) y
[auto orbit](../reference/auto-orbit.md).

## Problemas de contorno y órbitas homoclínicas y heteroclínicas { #boundary-value-problems-homoclinic-and-heteroclinic-orbits }

Desde Python puedes iniciar la continuación de AUTO para problemas de
contorno con `m.auto.start("bvp", ...)` y para órbitas homoclínicas
o heteroclínicas con `"homoclinic"` y `"heteroclinic"`. La aplicación
de escritorio aún no ofrece estos tipos de inicio. El apartado
[Bifurcaciones con AUTO](../python/auto.md#boundary-value-problems-homoclinic-and-heteroclinic-orbits)
de la guía de Python explica cómo iniciar cada cálculo con ejemplos
probados y sus limitaciones.

## Cómo resolver problemas { #when-things-go-wrong }

- **«AUTO computed no points»**. Es probable que el punto de partida
  no sea un equilibrio. Simula el modelo hasta que alcance el estado
  estacionario o pulsa Equilibrium.
- **La rama se interrumpe antes de tiempo**. Revisa Par min y Par max
  y después prueba con un DS max menor.
- **No se pueden seguir las órbitas periódicas desde un punto de Hopf**.
  Aumenta NTST o reduce DS.
- **La curva tiene un aspecto dentado**. Reduce DS max.

Al final de cada página de referencia encontrarás una tabla de errores
(*When it fails*) con los posibles mensajes del comando, sus causas y las
acciones recomendadas.

## Automatiza el mismo análisis { #scripting-the-same-analysis }

Puedes ejecutar todos los pasos en la ventana de comandos.

```
use hopf
auto set ds=0.02 dsmax=0.05 parmax=0.6
auto steady iapp
auto from 2 periodic
```

También puedes hacerlo desde Python.

```
import xpplab as xs
m = xs.load("lecar.ode")
m.apply_set("hopf")
d = m.auto.equilibria("iapp")
orbits = m.auto.continue_from(d.first("HB"), "periodic")
m.auto.diagram.plot()
```
