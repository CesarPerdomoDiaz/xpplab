# Valores iniciales, barridos, problemas de contorno, 3D, animaciones y Kinescope { #initial-values-range-boundary-value-problems-3d-animations-and-the-kinescope }

Estas herramientas complementan la simulación habitual. Permiten elegir
el punto de partida, estudiar cómo cambia la solución con un parámetro,
explorar el plano de fases y mostrar una trayectoria como curva en 3D,
animación o película. Cada herramienta tiene un comando y una página de
referencia con sus ajustes, ejemplos resueltos y soluciones a posibles
problemas. Para abrirla, escribe `doc NAME` en la ventana de comandos.
Este capítulo te orienta sobre qué herramienta usar para cada pregunta.

## ¿Dónde empieza la simulación? Valores iniciales { #where-a-run-starts-initial-values }

**Workspace > Initial values** muestra el valor de cada variable
al inicio de la simulación. Puedes escribir un valor o fijarlos todos
a la vez, como en el menú *Initial conds* de XPPAUT. Usa el final de
la última simulación (con o sin avance del tiempo), el último equilibrio
hallado, un archivo o una fórmula que dependa de los parámetros.
Si las variables están numeradas, una sola fórmula puede dar forma al
perfil inicial de toda una fila de celdas. En Phase Plane, **Click to start**
inicia una simulación donde hagas clic. Con **Keep each** puedes esbozar
el retrato de fases en unos pocos clics.

[Abre el modelo de Amari](example:amari.ode) y escribe
`ic u[0..199] = 0.8*exp(-([j]-100)^2/50)`. El símbolo `[j]` representa el
índice. La expresión genera una elevación en el centro de la fila de
200 celdas.

Consulta [ic last](../reference/ic-last.md), [ic shift](../reference/ic-shift.md),
[ic read](../reference/ic-read.md), [ic write](../reference/ic-write.md),
[ic](../reference/ic.md), [click](../reference/click.md) y, para el último
equilibrio, [eq](../reference/eq.md).

## ¿Cómo cambia la dinámica con un parámetro? Barridos con Range { #how-the-behaviour-changes-with-a-parameter-range }

**Workspace > Range** (*Initial conds > Range* en XPPAUT) simula el modelo
una vez por cada valor de un parámetro o de la condición inicial de una
variable. Puedes conservar las trayectorias, los máximos y mínimos de
una variable o el exponente de Lyapunov de cada simulación. Los extremos
forman un diagrama de bifurcación por simulación directa que se superpone
al de AUTO cuando coinciden los parámetros. También puedes calcular el
equilibrio y su estabilidad para cada valor sin simular trayectorias.
Comenzar cada simulación donde terminó la anterior puede revelar histéresis.
Repite el barrido permaneciendo más tiempo en cada valor para comprobar
si la separación se debe a un retraso en la respuesta. **Vary a second value
too** permite variar dos valores sobre una malla (representada con un mapa
de colores) o simultáneamente a lo largo de una recta.

[Abre Morris-Lecar](example:lecar.ode) y escribe
`range iapp 0 0.5 21 gca 0.8 1.4 13 V`. Se obtiene una malla de 21 por
13 celdas. El color representa la amplitud de pico a pico de `V`
(máximo − mínimo). Una amplitud pequeña puede indicar que el voltaje se ha
estabilizado o que el transitorio aún no ha terminado. Selecciona una celda en
**Range results** o escribe `range inspect 137` para examinar el ensayo
central. Verás las dos coordenadas y los extremos medidos.
`export grid.csv range` escribe una fila por ensayo completado.
Una cruz señala una integración fallida. Las celdas posteriores quedan
en blanco. `show range` recupera el gráfico sin repetir el barrido.

Consulta [range](../reference/range.md).

## Busca varios equilibrios a la vez { #every-equilibrium-at-once }

**All equilibria** en Phase Plane (o **Run > Find all equilibria**) equivale
a *Sing pts > Monte Carlo* de XPPAUT. Aplica el método de Newton a partir
de 100 puntos aleatorios de la región visible del plano de fases y conserva
cada equilibrio distinto que encuentra. Es útil cuando las nulclinas se
cortan varias veces. La búsqueda puede pasar por alto algún equilibrio,
por lo que conviene repetirla desde otros puntos de partida.

[Abre Morris-Lecar](example:lecar.ode) con los valores predeterminados y
[busca todos los equilibrios](cmd:eq all). Encontrarás los tres que indican
los cruces de las nulclinas, un nodo estable, una silla y un foco inestable.
Los puntos aleatorios proceden del generador de XPPAUT, cuya secuencia
se repite de una sesión a otra. Así, la misma búsqueda encuentra cada vez
los mismos equilibrios.

Consulta [eq all](../reference/eq-all.md).

## ¿Adónde van las trayectorias? Simulaciones múltiples y disparos { #where-runs-go-many-runs-and-shooting }

**Workspace > Many runs** simula el modelo desde numerosos estados
iniciales elegidos al azar dentro de los intervalos que especifiques. Conserva todas las
trayectorias y les asigna un color según el evento global del modelo
que las detuvo o según si alcanzaron el tiempo final. Esto ayuda a estimar
cuántos atractores hay y dónde se tocan sus cuencas de atracción.
**Shoot from an equilibrium** inicia trayectorias cerca de un equilibrio en
ambos sentidos de cada autovector real. Así puedes explorar el comienzo de
sus variedades invariantes tanto en un nodo como en una silla.

Prueba `many 100 seed 1 V -0.5 0.5 W 0 1` y
`shoot eps 1e-5 time 50 unstable` en la ventana de comandos.
`export runs.csv many` guarda cada trayectoria junto con su forma de
terminación. La [ventana Figure](figures.md) permite dibujarlas para
una publicación.

Consulta [many](../reference/many.md) y [shoot](../reference/shoot.md).

## ¿Cómo se desplazan las nulclinas? Nulclinas fijas { #how-the-nullclines-move-frozen-nullclines }

**Freeze...** en Phase Plane (*Nullcline > Freeze* en XPPAUT) conserva
las nulclinas en el gráfico en tonos atenuados mientras las actuales se
adaptan a los cambios. Fíjalas y mueve un deslizador para ver cómo se
desplazan y adónde van los equilibrios. Si las fijas para varios valores
de un parámetro, podrás mostrarlas una a una o reproducirlas como una
película.

En el modelo de Morris-Lecar, `nullclines freeze iapp 0 0.4 6` eleva
paso a paso la nulclina de V mientras la de W permanece en su sitio.
Prueba después `nullclines play`.

Consulta [nullclines freeze](../reference/nullclines-freeze.md),
[nullclines play](../reference/nullclines-play.md) y
[nullclines unfreeze](../reference/nullclines-unfreeze.md).
Para guardarlas, usa `export nc.csv
nullclines` ([export](../reference/export.md)).

## Condiciones en los dos extremos y problemas de contorno { #conditions-at-both-ends-boundary-value-problems }

Un modelo con instrucciones `bndry` plantea un problema de contorno.
En vez de especificar todos los valores iniciales, se imponen tantas
condiciones como ecuaciones haya. Pueden referirse al principio (nombres
sin prima) o al final (nombres con prima) del intervalo de T0 a T0 + Total.
Elige *Run > Boundary-value problem*, pulsa **Solve BVP** en la barra de
herramientas o usa `bvp` para resolverlo por el método de disparo de XPPAUT.
Los valores iniciales actuales sirven como primera estimación. Este es
un ejemplo con la ecuación del cable.

```
v'=vx
vx'=v/lam2
b v-1        # v = 1 at the start
b v'         # v = 0 at the end
```

[Abre el modelo del cable](example:cable.ode) y pulsa *Solve BVP*.
Si el método no converge, prueba con una mejor estimación de los valores
iniciales.

Consulta [bvp](../reference/bvp.md).

## Trayectorias en tres dimensiones { #a-run-in-three-dimensions-the-3d-view }

**View > 3D View** muestra tres columnas de la simulación y las curvas
que hayas conservado en una caja que puedes rotar con el ratón o dejar
girando. Si el modelo solicita un gráfico tridimensional, se abre con su
propia vista, como en XPPAUT. Úsala con modelos de tres o más variables,
después de examinar las proyecciones en Time Series y Phase Plane.

Prueba el [modelo de Lorenz](example:lorenz.ode) con `view3d X Y Z` y
`view3d spin`.

Consulta [view3d](../reference/view3d.md).

## Representa la simulación con una animación { #a-run-as-a-picture-animations }

Las animaciones de XPPAUT se definen en archivos `.ani` mediante líneas,
círculos, rectángulos, textos y cometas cuyas posiciones y colores
dependen de las variables a través de fórmulas. **Animator**
(*View > Animator*) reproduce la animación a lo largo de la simulación.
Si el modelo tiene al lado una animación del mismo nombre, XPP Lab la
carga y muestra el botón **Animate**. La animación también puede dibujar
las nulclinas del plano de fases y definir puntos que, al arrastrarlos,
fijan valores iniciales o parámetros.

[Abre el péndulo doble](example:doubpend.ode),
[ejecuta la simulación](cmd:run) y pulsa *Animate*.

Consulta [ani](../reference/ani.md), donde se describe también el formato
del archivo.

## Crea una película de una figura con Kinescope { #a-film-of-a-figure-the-kinescope }

**Kinescope** (*View > Kinescope* o *Run > Kinescope...*) funciona como la
tira de fotogramas de XPPAUT. Captura una figura tal como aparece en la
pantalla, reproduce las imágenes y permite guardarlas en un GIF animado
para una presentación, una página web o el material complementario de un
artículo. Captura manualmente las imágenes que quieras conservar o usa
**Workspace > Range > Film it in the Kinescope** para simular cada valor
del barrido y capturar la figura después de cada ejecución. La figura debe
estar visible porque se captura lo que aparece en la pantalla.

En el modelo de Morris-Lecar, activa las nulclinas y graba el barrido
de `iapp` de 0 a 0.3 (`range iapp 0 0.3 10 film`). La nulclina de V
sube y la trayectoria pasa del reposo a un ciclo límite y vuelve al
reposo conforme aumenta la corriente. Guarda la película con
`kinescope save film.gif 200`.

Consulta [kinescope capture](../reference/kinescope-capture.md),
[kinescope play](../reference/kinescope-play.md) y
[kinescope clear](../reference/kinescope-clear.md).
