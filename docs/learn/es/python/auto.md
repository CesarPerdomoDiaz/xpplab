# Bifurcaciones con AUTO { #bifurcations-with-auto }

Con `model.auto` puedes seguir ramas de soluciones desde Python. Las
llamadas ejecutan el mismo código de continuación que la ventana AUTO de
XPPAUT. Para repasar los conceptos, consulta
[Análisis de bifurcaciones con AUTO](../manual/auto.md).

![Diagrama de bifurcación del modelo de Morris-Lecar](../../../images/python-diagram.png)

## Inspeccionar un cruce entre filas registradas { #inspect-a-crossing-between-recorded-rows }

Cuando un segundo par de modos complejos empieza a crecer, la clasificación
global del equilibrio como estable o inestable puede seguir siendo la misma.
A partir de la API 37 puedes examinar los intervalos en los que se ha
medido un cruce, incluso si AUTO no les ha asignado una etiqueta.

```python
import xpplab as xs

with xs.load(xs.example("lecar.ode")).apply_set("hopf") as m:
    d = m.auto.equilibria("iapp", epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12)
    for b in d.hopf_brackets():
        print(b.first, b.last, b.values, b.label)
        h = m.auto.refine_hopf(b)
        print(h.value, h.frequency, h.slope, h.local_slope, h.scale)
```

Las dos corrientes están cerca de 0,262453 y 0,456839. Las partes reales
aumentan en el cruce inferior y disminuyen en el superior. Un objeto
`HopfBracket` puede tener `label=None`. Sus índices se refieren al diagrama
completo, aunque solo selecciones un tramo. Si la comprobación local no es
concluyente, se lanza `EngineError` y los puntos registrados quedan
disponibles para que puedas inspeccionarlos. Consulta las limitaciones en
[auto crossing](../reference/auto-crossing.md).

## Seguir los brazos de una rama { #trace-the-arms-of-a-branch }

En la bifurcación de horquilla $x'=x(a-x^2)$, la solución original
$x=0$ se encuentra con las dos soluciones $x=\pm\sqrt{a}$ en $a=0$.
XPPAUT puede asignar a los dos brazos nuevos **el mismo número de rama**.
Comprueba tanto el número como el orden de las filas.

```python
import xpplab as xs

model = "par a=-.4\nx'=x*(a-x*x)\ninit x=0\ndone\n"
with xs.Model.from_text(model) as m:
    diagram = m.auto.equilibria("a", ds=.031, dsmax=.05, nmax=140,
                                parmin=-.6, parmax=.6)
for arm in diagram.traversals():
    print(arm[0].branch, arm[0].index, arm[-1].index,
          arm[-1].u0["X"], arm.termination)
```

Los recorridos segundo y tercero terminan con signos opuestos de X. Si
unieras el final de uno con el inicio del otro, dibujarías una familia
de soluciones inexistente. `branches()` agrupa las filas por número de rama.
`traversals()` comprueba además los índices originales, que empiezan en
cero, el contador de puntos, el tipo de curva, los parámetros activos y
las paradas registradas. Si se han eliminado filas, cada discontinuidad en
los índices da comienzo a otro recorrido. Al seleccionar un tramo, este
solo conserva el motivo de parada si su última fila lo registra.

Usa [auto view](../reference/auto-view.md) para examinar las mismas filas
en el escritorio. En los comandos las filas se cuentan a partir de uno,
por lo que `auto view 2 only` aísla el recorrido que contiene `diagram[1]`.
Para conservar la estabilidad, las paradas y los números de fila junto con
todos los valores, usa `diagram.to_csv("results.csv", evidence=True)`. En
un subconjunto, `auto_row` conserva el número de fila original y
`auto_traversal` enumera los recorridos continuos dentro del subconjunto.
Al preparar una figura para una publicación,
`fig[0].diagram(arm, "X", stable="unknown", marker=".")` selecciona los
puntos sin clasificar. Selecciona los tramos adyacentes con estabilidad
determinada mediante `stable=True` y `stable=False`.

Tras un reinicio se puede reutilizar una etiqueta. Pasa un objeto `Point`
a `continue_from`, `orbit`, `prepare_cycle`, `hopf_criticality` o
`double_zero` para cotejar la fila, el estado y los parámetros originales
con el diagrama activo. Si recuperas un punto de control, usa los puntos
del diagrama que acabas de cargar. Al continuar desde una fila, se usa por
defecto el parámetro con el que se obtuvo. Indica `parameter=` para elegir
otro.

En el resultado de una continuación con MCP, `traversals` proporciona los
índices, los valores del parámetro en los extremos, el número de puntos
sin clasificar y el motivo de parada de cada uno de los 32 primeros
recorridos. El script generado reconstruye el diagrama completo, incluidas
todas las filas sin espectro medido.

Un diagrama que contiene equilibrios y una curva de Hopf en dos parámetros
usa un panel distinto para cada par de ejes. `ax = diagram.plot()` devuelve
el primero. Puedes acceder a los demás con `ax.figure.axes` o seleccionar
los datos con `diagram.planes()` antes de dibujar sobre unos ejes que ya
existan. Una clave como `("drive", None)` selecciona las filas de un solo
parámetro. `("drive", "bias")` selecciona las que tienen bias como segunda
coordenada.

## Equilibrios { #steady-states }

El [estudio del galope de un prisma de sección cuadrada](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/square-prism-galloping)
sigue un equilibrio mecánico hasta el inicio de las oscilaciones y continúa
por dos pliegues de ciclos. Un cálculo independiente mediante el método de
disparo y dos ensayos en los que se suelta el prisma permiten comprobar
qué amplitudes estables coexisten a una misma velocidad del viento.

```python
m = xs.load("lecar.ode")
m.apply_set("hopf")
d = m.auto.equilibria("iapp", parmax=0.6)
```

`equilibria()` aplica primero el método de Newton a los valores iniciales
para localizar un equilibrio cercano. Después sigue ese equilibrio a
medida que cambia `iapp`. Devuelve los nuevos puntos en un objeto `Diagram`.

## Puntos especiales { #special-points }

```python
d.special()          # every labelled HB, LP, BP, PD, TR point
d.special("HB")      # only Hopf points
hb = d.first("HB")
hb.value, hb.parameter, hb.stable
d.label(3)           # the point with label 3
```

Cada punto incluye `multipliers`, tal como los almacena la ventana AUTO de
XPPAUT. Para un equilibrio contiene exp(λ) y para una órbita periódica, los
multiplicadores de Floquet. En un equilibrio de tiempo continuo,
`point.eigenvalues` calcula el logaritmo complejo de los datos guardados.
La parte imaginaria solo se conoce módulo 2π. Para obtener la frecuencia
física, vuelve a linealizar el sistema. Si el módulo almacenado es cero o
no es finito, también se pierde información sobre la parte real.

Un ciclo de un sistema autónomo suave tiene una dirección neutra asociada
al desplazamiento temporal. Para estudiar la atracción examina los
**demás** modos. El número de punto con su signo y `point.stable`
reproducen el indicador de AUTO. Consulta `point.stability_description`
para conocer el resultado de la comprobación, que puede ser `"unknown"`.
`point.floquet.issues` explica por qué se dejó sin determinar la
estabilidad de un ciclo. Una advertencia sobre la fase y un multiplicador
transversal cercano al círculo unidad indican problemas diferentes.

## Continuar desde un punto { #continuing-from-a-point }

```python
orbits = m.auto.continue_from(hb, "periodic")        # limit cycles
hopf2 = m.auto.continue_from(hb, "two-parameter", second="gca")
# from a fold (LP) of a model that has one:
# m.auto.continue_from(d.first("LP"), "two-parameter", second="gca")
```

Las acciones disponibles dependen del tipo de punto, como en los menús de
XPPAUT.

| Punto | Acciones |
|---|---|
| HB | `periodic`, `two-parameter`, `extend`, `new` |
| LP | `two-parameter` |
| BP | `switch`, `extend`, `new`, `two-parameter` |
| PD | `doubling`, `two-parameter`, `fixed-period`, `extend` |
| TR | `two-parameter`, `fixed-period`, `extend` |
| Punto de una rama de órbitas periódicas | `extend`, `fixed-period` |
| Punto de una rama de equilibrios | `extend` |

Una acción que no sea aplicable lanza `ValueError` con la lista de las
acciones válidas.

## Configuración { #settings }

```python
m.auto.set(ds=0.01, dsmax=0.05, nmax=500, npr=50, parmin=0, parmax=2, ntst=30)
m.auto.settings          # all of them, with xs.auto.SETTINGS explaining each
```

Un valor negativo de `ds` dirige la continuación hacia valores menores del
parámetro. También puedes pasar las opciones a `equilibria()` y
`continue_from()` como argumentos por nombre.

## El diagrama completo { #the-whole-diagram }

```python
full = m.auto.diagram       # every point computed so far
full.plot("V")              # max/min of V; full.plot("norm") also works
full.to_pandas()            # one row per point
full.branches()             # {branch number: Diagram}
m.auto.reset()              # start over
```

Los gráficos usan los colores de XPPAUT. Los equilibrios estables aparecen
en rojo y los inestables en negro. Las órbitas periódicas estables se
representan en verde y las inestables en azul. Las ramas inestables se
trazan con líneas discontinuas y los puntos especiales llevan etiquetas.

## Magnitudes auxiliares a lo largo de un diagrama { #auxiliary-quantities-along-a-diagram }

```python
t = m.auto.along("tension", d)  # d: a diagram, or m.auto.diagram
t.columns     # ['VW', 'min', 'max', 'stable', 'periodic', 'branch', 'label']
```

`along` devuelve una columna de salida, ya sea una variable o una magnitud
`aux`, en cada punto. Para cada equilibrio da su valor y para cada órbita
periódica, su mínimo y su máximo. AUTO solo conserva las órbitas completas
en los puntos etiquetados. Los demás puntos de la rama periódica dan NaN.
Si reduces `npr` antes de la continuación, obtendrás más puntos
etiquetados. Los atributos `u0`, `umax`, `umin` y `parameters` de cada
punto son diccionarios cuyas claves, igual que los nombres del modelo,
no distinguen mayúsculas de minúsculas.

Cada punto contiene los autovalores si pertenece a una rama de
equilibrios o los multiplicadores de Floquet si pertenece a una rama de
órbitas.

```python
lam = [p.eigenvalues for p in d if not p.periodic]
mu = [p.multipliers for p in orbits]
for point in orbits:
    f = point.floquet
    if f and f.issues:
        print(point.index, point.label, f.issues, f.gap, f.band)
    if f and f.variation:
        v = f.variation
        print(v.difference, v.clearance, v.band)
```

En sistemas de tres a ocho variables de estado, dos integraciones
independientes de las ecuaciones variacionales comprueban **cada modo
complejo por separado**. Aunque el error del determinante sea diminuto,
el signo de estabilidad puede ser incorrecto. Compara `f.gap` con `f.band`
en unidades de módulo y `v.clearance` con `v.band` en unidades normalizadas.
Refina `ntst` y `ncol` y compara puntos de la misma rama y con el mismo
valor del parámetro. Consulta las [mediciones y limitaciones](../development/floquet-screen.md).
El [caso de control con cuatro variables de estado](https://github.com/CesarPerdomoDiaz/xpplab/tree/09d019a78aeab0b6ec51e32177df7c94b4a43cc6/examples/studies/sheared-floquet)
incluye ciclos neutros y ciclos débilmente inestables con formas de onda
idénticas.

## Guardar un diagrama y sus órbitas { #saving-a-diagram-and-its-orbits }

```python
m.auto.save("lecar.auto")        # settings, points and AUTO's restart data
m.auto.load("lecar.auto")        # later, or in another session: replaces the diagram
m.auto.continue_from(17, "extend")   # its labelled points carry on as before

sol = m.auto.orbit(6)            # the periodic orbit at point 6, one period
sol.plot("V")
```

El archivo usa el formato `.auto` de XPPAUT (*AUTO > File > Save diagram*),
así que también puedes abrirlo con XPPAUT y con la aplicación de
escritorio. Los números se escriben con toda su precisión para recuperar
el mismo diagrama que se guardó. `orbit()` corresponde a *Import orbit* de
XPPAUT. La órbita pasa a ser la última simulación del modelo y los métodos
de análisis trabajan con ella.

## Problemas de contorno y órbitas homoclínicas y heteroclínicas { #boundary-value-problems-homoclinic-and-heteroclinic-orbits }

Para iniciar estos tres cálculos en AUTO usa, respectivamente,
`m.auto.start("bvp", ...)`, `start("homoclinic", ...)` y
`start("heteroclinic", ...)` (consulta [`Auto.start`](reference.md#xpplab.auto.Auto.start)).
En `python/tests/test_auto_bvp_homoclinic.py` se comprueban los tres casos
con soluciones conocidas. La aplicación de escritorio aún no ofrece estas
opciones.

**Problemas de contorno.** Reescala el intervalo a `[0, 1]`, escribe una
línea `b` por ecuación y simula el modelo para que AUTO parta de una
solución que satisfaga las condiciones de contorno. Prueba con
`x'' = l x`, `x(0) = 0` y `x(1) = 1`.

```python
m.run()                      # the exact solution at l = 1
d = m.auto.start("bvp", "l", nmax=40, ds=0.05)
```

Cada punto concuerda con `x'(0) = sqrt(l) / sinh(sqrt(l))`.

**Órbitas homoclínicas.** La continuación parte de una órbita de período
largo y varía dos parámetros. Para obtener la órbita, continúa las órbitas
periódicas desde un punto de Hopf hasta que el período sea grande. Importa
una de ellas con `auto.orbit(point)` y asigna a los parámetros del modelo
los valores de ese punto. A continuación, especifica el punto de silla.

```python
m.auto.orbit(orbit_point)
m.set(a=orbit_point.value)
h = m.auto.start("homoclinic", "a", second="b", left=[0, 0],
                 unstable=1, stable=1)
```

`left=` indica la silla. En el caso heteroclínico, `right=` indica el
segundo equilibrio. `unstable=` y `stable=` son las dimensiones de las
variedades inestable y estable. Estos datos rellenan el cuadro
«Homoclinic info» de XPPAUT. La prueba usa `x' = y`,
`y' = x(1-x) - a y + b x y`. La curva parte de donde el período de las
órbitas tiende a infinito y sigue `a = 6b/7` para valores pequeños de `b`.

Ten en cuenta las siguientes limitaciones.

- La órbita inicial debe estar cerca de la homoclínica sin tener un período
  excesivo. Un período de unos 150 funcionó. Con un período de 12 000 o
  más en el mismo modelo, y de 370 en otro, los primeros pasos se alejaron
  de la curva. Elige la primera órbita etiquetada de período largo aunque
  haya otras de período aún mayor.
- En los primeros pasos puede haber oscilaciones antes de que AUTO se
  estabilice sobre la curva (del orden de un par de puntos porcentuales en
  la prueba). Una vez estabilizados los puntos, la prueba admite un 1 %.
- Solo se han probado variedades inestables y estables de dimensión 1 en
  el plano.

**Órbitas heteroclínicas.** El inicio heteroclínico continúa una conexión
desde la silla `left=` hasta la silla `right=`. La última simulación sirve
de primera aproximación. Debe ser una trayectoria que salga de la primera
silla por su variedad inestable y llegue cerca de la segunda. Su duración
determina el intervalo de truncamiento. La prueba usa el frente biestable
`u'' + c u' + u(1-u)(u-a) = 0`.

```python
m.run()   # from near (1, 0) along the front to near (0, 0)
h = m.auto.start("heteroclinic", "c", second="a", left=[1, 0],
                 right=[0, 0], unstable=1, stable=1)
```

La conexión de (1, 0) a (0, 0) se encuentra exactamente sobre
`c = √2 (1/2 − a)`. Mientras ambos extremos sean sillas (0 < a < 1), los
puntos de AUTO concuerdan con la fórmula con una precisión de 1e-10 en
ambos sentidos de recorrido de la curva y con cualquiera de los métodos
usados para la simulación inicial. El mínimo de `v` en la órbita coincide
con el valor −1/(4√2) del frente. Hay que vigilar dos aspectos.

- La trayectoria inicial debe abandonar la primera silla. Si parte a 1e-6
  de ella, CVODE con su tolerancia predeterminada se queda allí y AUTO no
  encuentra nada. Con TOL = ATOL = 1e-10 sigue el frente.
- Al cruzar a = 0, el extremo (0, 0) pasa de silla a nodo y los puntos de
  la continuación se alejan de la fórmula. En esa región, una conexión
  entre dos sillas ya no describe el frente.
