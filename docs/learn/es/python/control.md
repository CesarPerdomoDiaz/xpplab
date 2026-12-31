# Diseño de sistemas de control { #control-design }

## Linealización y controlabilidad { #linearisation-and-controllability }

`m.linearize(at=None, inputs=[...])` linealiza el modelo en torno a un
punto y comprueba si puedes controlar el sistema mediante los parámetros
elegidos.

- `at` es un diccionario de valores de estado. Las demás variables conservan
  sus valores iniciales. Por defecto, se usa el equilibrio que encuentra
  `m.equilibrium()` a partir de las condiciones iniciales actuales, junto con
  los autovalores que el motor calcula en ese punto.
- `inputs` enumera los parámetros que actúan como entradas de control.

`A` es la matriz jacobiana del lado derecho de las ecuaciones con respecto
al estado. `B` contiene las derivadas con respecto a las entradas, una
columna por entrada.
El motor calcula ambas matrices por diferencias centrales del miembro
derecho (`xppe_linearize` en la API de C). La opción *Linearise* de la
aplicación de escritorio llama a la misma rutina, por lo que la aplicación
y Python dan resultados idénticos bit a bit. No tienes que elegir el tamaño
del paso. El motor calcula diferencias con pasos cada vez menores y
extrapola al límite de paso cero (método de Ridders). Prueba tres tamaños
de paso iniciales y elige la estimación de menor error. Así, `A` y `B`
conservan una precisión que suele ser de 1e-9 o mejor, incluso en modelos
con oscilaciones rápidas, exponenciales de gran pendiente o variables de
estado muy grandes o muy pequeñas. Las matrices `lin.A_error` y
`lin.B_error` contienen una estimación del error de cada elemento.
Consúltalas si el modelo no es suave. Con `step=1e-6` se usa una sola diferencia
central con ese paso relativo. Al terminar, se restablecen los parámetros.
En un mapa (`meth=discrete`), `A` y `B` contienen las derivadas del propio
mapa.

La linealización solo es válida cerca del punto elegido. La calidad del
controlador diseñado con `A` y `B` depende de la precisión de esa aproximación.
Puedes medirla con los métodos del objeto que devuelve la linealización.

```python
lin.valid_radius(tol=0.05)    # size of a perturbation the linear model holds for
lin.error(dx=[0.2, 0.0], du=[1.0])   # relative error for one perturbation
```

`error` compara el cambio del miembro derecho del modelo al perturbar el
estado y la entrada con la predicción `A dx + B du`. `valid_radius`
explora distancias crecientes en 32 direcciones aleatorias fijas del
espacio de estados y entradas. Devuelve la mayor distancia a la que el
error sigue por debajo de `tol` en todas ellas (`inf` en un sistema lineal).
El radio es una estimación basada en las direcciones ensayadas. Diseña
el controlador dentro de ese radio y comprueba el comportamiento en lazo
cerrado mediante simulaciones del modelo no lineal, especialmente si vas
a sobrepasarlo. Si hay incertidumbre en las propias derivadas, por ejemplo por un
cambio brusco de pendiente o un salto en el miembro derecho, aparece una
advertencia y `A_error` indica qué elementos se ven afectados.

La linealización se calcula en torno a un equilibrio o a cualquier punto
que indiques en `at`. Para linealizar en torno a una órbita periódica,
donde la linealización depende del tiempo, usa las herramientas de Floquet.

El resultado incluye `A`, `B`, `eigenvalues`, `controllability` (la matriz
[B, AB, ..., A^(n-1) B]), `singular_values` (los valores singulares de esa
matriz, de mayor a menor), `rank`, `controllable` (el rango coincide con el
número de variables de estado) y `residual` (el mayor |f| en el punto,
cercano a cero en un equilibrio, o |F(x) - x| en un mapa). El rango cuenta
los valores singulares que superan un umbral de max(n, n m) * 1e-8 veces
el mayor de ellos. Puedes modificar el umbral con `tol=`. Si el modelo
tiene muchas variables de estado, A^(n-1) B puede desbordar la capacidad
numérica. En ese caso `rank` vale -1 y aparece una advertencia. Si indicas
un punto en `at`, obtendrás los autovalores de `A` calculados por la rutina
de XPPAUT que usa *Sing pts*.

```python
lin.plot()               # the eigenvalues in the complex plane
lin.to_csv("lin.csv")    # one row per state: the point, A, B, an eigenvalue
```

`plot()` dibuja lo mismo que la vista *Linearise* de la aplicación.
Muestra los autovalores y sombrea la región estable (el semiplano izquierdo
o, en un mapa, el interior del círculo unidad). `to_csv()` genera el mismo
archivo que el comando `export lin.csv analysis` de la aplicación. Contiene
`state`, `at`, `A_<state>` ..., `B_<input>` ..., `eig_re`, `eig_im` y, en
la primera fila, `rank` y `residual`.

### Ejemplo de un oscilador amortiguado sometido a una fuerza { #example-a-damped-oscillator-pushed-by-a-force }

```python
import xpplab as xs

m = xs.Model.from_text("""
par c=0.5, k=4, u=0
x'=v
v'=-k*x-c*v+u
init x=0.1, v=0
""")

lin = m.linearize(inputs=["u"])
lin.A              # [[ 0. ,  1. ], [-4. , -0.5]]
lin.B              # [[0.], [1.]]
lin.eigenvalues    # -0.25 +- 1.98j
lin.rank           # 2
lin.controllable   # True
```

Si la fuerza no puede actuar sobre una de las variables de estado, el
rango disminuye. En `x' = -x + u, y' = -2y` la segunda variable es
independiente de `u`. Por tanto, `rank` vale 1 y `controllable` es `False`.

## Asignación de polos { #pole-placement }

`lin.place_poles(poles)` devuelve la ganancia de realimentación `K` (una
fila por entrada y una columna por variable de estado) que hace que
`A - B K` tenga los autovalores solicitados. La ley de control es
`u = u0 - K (x - x*)`. A la entrada nominal se le resta el producto de la
ganancia por la desviación respecto al punto de linealización.

- Con una entrada se usa la fórmula de Ackermann y la matriz de
  controlabilidad.
- Con varias entradas se usa el método de Kautsky, Nichols y Van Dooren,
  en el que se basa `scipy.signal.place_poles`. Aprovecha los grados de
  libertad que aportan las entradas adicionales para mantener bien
  condicionados los autovectores del sistema en lazo cerrado.
- El motor calcula la ganancia. Por eso la asignación de polos de la
  aplicación de escritorio (herramienta **Linearise** o comando `poles`)
  da la misma `K` hasta el último bit. La opción *Simulate the closed loop*
  genera el mismo modelo que `closed_loop`.
- `poles` contiene un número por variable de estado. Los polos complejos
  deben aparecer en pares conjugados. En un mapa (`meth=discrete`) los
  polos deben quedar dentro del círculo unidad.
- Se lanza `ValueError` si el par de matrices no es controlable, si el
  modelo carece de entradas, si el número de polos es incorrecto o si la
  multiplicidad de algún polo supera el número de entradas. Una ganancia
  muy grande produce una advertencia porque indica que el par está cerca
  de perder la controlabilidad.
- Si el punto no es un equilibrio (`lin.residual` está lejos de cero), una
  advertencia indica que el lazo cerrado no se estabilizará en `x*`. El
  modelo sigue evolucionando en ese punto incluso sin realimentación.
- Si hay tantas entradas como variables de estado o más y se puede actuar
  de forma independiente sobre todas ellas, puedes asignar cualquier
  conjunto de polos, incluso repetir un polo tantas veces como variables de
  estado haya. Las entradas adicionales o duplicadas se reparten el esfuerzo.
  Se usa la ganancia más pequeña que produce el lazo cerrado elegido.

`lin.closed_loop(K)` escribe el modelo en lazo cerrado en un archivo `.ode`
y lo carga. Cada entrada se elimina de la línea de parámetros del modelo
y se define como una variable fija que contiene la ley de realimentación.
El resto del texto permanece intacto, por lo que se conserva el modelo no
lineal completo. El nuevo modelo se carga con las mismas opciones que el
original y hereda los valores actuales de los parámetros, las condiciones
iniciales y las opciones numéricas, salvo las entradas sustituidas. El
archivo se guarda en una carpeta temporal a menos que indiques `path=`.

XPPAUT evalúa las variables fijas en el orden en que aparecen. Una
variable fija puede usar una entrada antes de la línea que la declara
como parámetro. Como las leyes de realimentación solo dependen del estado,
se colocan al principio, tras los comentarios iniciales del archivo. Así,
cualquier variable fija que use una entrada recibe el valor realimentado.
XPPAUT lee líneas de hasta 1023 caracteres. Una ley más larga (a partir
de unas 20 variables de estado) se escribe como sumas parciales en
variables fijas llamadas `kf1a1`, `kf1a2`, etc., que se suman en la línea
de la entrada. Cada entrada debe declararse en una línea que empiece por
`p`, `par`, `param` o `parameters` y que no termine en barra invertida.
De lo contrario, `closed_loop` lanza `ValueError`. Las demás líneas de
parámetros permanecen intactas.

### Ejemplo de estabilización de un péndulo invertido { #example-balancing-a-pendulum-upright }

```python
import xpplab as xs

m = xs.Model.from_text("""
par g=9.8, l=1, u=0
th'=w
w'=g/l*sin(th)-0.2*w+u
init th=0, w=0
@ total=20, dt=0.01
""")

lin = m.linearize(at={"th": 0, "w": 0}, inputs=["u"])
lin.eigenvalues                       # 3.03, -3.23 : the upright position is unstable
K = lin.place_poles([-2 + 1j, -2 - 1j])
cl = lin.closed_loop(K)               # a new Model with u = -K (x - x*)
cl.ics["th"] = 0.3                    # start well away from upright
sol = cl.run()
sol["th"][-1]                         # ~ 0: the loop settles
```

Desde la misma posición inicial, sin realimentación
(`m.ics["th"] = 0.3; m.run()`), el péndulo cae. Consulta
`lin.valid_radius()` para saber a qué distancia del punto puedes confiar
en el diseño lineal. La simulación del modelo en lazo cerrado anterior
sirve para comprobarlo porque incluye la dinámica no lineal.

## Control óptimo (LQR) { #optimal-control-lqr }

`lin.lqr(Q=None, R=None)` devuelve la ganancia que minimiza la integral de
`dx^T Q dx + du^T R du` (en un mapa, la suma a lo largo de los pasos) con
`du = -K dx`. Reúne las funciones `lqr` y `dlqr` de MATLAB.

- `Q` pondera las variables de estado y `R` las entradas. Cada una admite
  un número (que multiplica a la identidad), un número por variable o
  entrada (una matriz diagonal) o una matriz simétrica completa. Ambas
  usan la identidad por defecto. `R` debe ser definida positiva.
- El resultado contiene `K` (entradas × variables de estado), `P`, la
  solución de la ecuación de Riccati (el coste a partir de `dx` es
  `dx^T P dx`), y `poles`, los autovalores de `A - B K`.
- El motor resuelve la ecuación de Riccati (`xppe_lqr`). Para un modelo
  continuo usa la función signo de la matriz hamiltoniana con refinamiento
  mediante pasos de Newton. Para un mapa usa el algoritmo de duplicación.
  En sistemas aleatorios, los resultados concuerdan con los de
  `solve_continuous_are` y `solve_discrete_are` de SciPy con una precisión
  de 1e-8 o mejor. La excepción son los sistemas mal condicionados, donde
  ninguno de los dos métodos es exacto y los residuos tienen magnitudes
  similares.
- Se lanza `ValueError` si no se puede obtener una ganancia estabilizadora,
  por ejemplo cuando hay un modo inestable sobre el que las entradas no
  pueden actuar o que `Q` no detecta.

```python
lin = m.linearize(at={"th": 0, "w": 0}, inputs=["u"])   # the pendulum above
res = lin.lqr(Q=[10, 1], R=0.1)
res.K       # [[23.80, 7.392]]
res.poles   # -3.156, -4.436
cl = lin.closed_loop(res.K)
```

La sección **Optimal control** de la aplicación de escritorio (o el
comando `lqr`) da la misma ganancia y genera la línea
`K = lin.lqr(Q=[...], R=[...]).K`.

## Lugar de las raíces { #root-locus }

`lin.root_locus(K, gain=(lo, hi), steps=201)` devuelve un objeto
`RootLocus` con los autovalores de `A - g B K` para `steps` valores de la
ganancia g distribuidos uniformemente de `lo` a `hi` (el último es
exactamente `hi`). Con la `K` obtenida mediante `place_poles`, g = 0
corresponde al lazo abierto y g = 1 a los polos asignados. `K` también
permite realimentar una sola variable de estado a través de una entrada.
Por ejemplo, `[[1, 0]]` corresponde a `u = -g * (first state)`.

`m.root_locus("iapp", (0.1, 0.3), steps=101)` sigue el equilibrio cuando
varía un parámetro y guarda sus autovalores. Igual que en
`m.equilibrium_sweep()`, el método de Newton parte de las condiciones
iniciales (o de `guess=`) y después del último equilibrio hallado.

- `rl.values` contiene las ganancias o los valores del parámetro. `rl.poles`
  tiene una fila por valor y una columna por rama. En cada paso, el motor
  empareja los autovalores con los del paso anterior empezando por los
  pares más cercanos. Así, cada columna sigue un autovalor. Al variar un
  parámetro, `rl.x` contiene los equilibrios (NaN donde falló el método de
  Newton).
- `rl.crossings()` enumera los pares `(value, pole)` en los que una rama
  cruza la frontera de estabilidad (el eje imaginario o, en un mapa, el
  círculo unidad). Los calcula por interpolación entre los dos pasos que
  delimitan el cruce. Al variar un parámetro de un sistema continuo, el
  cruce de un par complejo señala una bifurcación de Hopf si se cumplen
  las condiciones de transversalidad y no degeneración.
- `rl.plot()` dibuja las ramas en el plano complejo, cada una desde una x
  (primer valor) hasta una o (último valor). `rl.to_csv(path)` escribe
  en cada fila el valor, el equilibrio y `re1, im1, re2, ...`. Es el mismo
  archivo que genera `export F.csv locus` en la aplicación de escritorio.

```python
m = xs.load("lecar.ode")
m.set(iapp=0.1)
rl = m.root_locus("iapp", (0.1, 0.3))
rl.crossings()   # [(0.2037, 1.26j), (0.2037, -1.26j)]: the Hopf point
rl.plot()
```

El motor calcula ambos lugares de las raíces (`xppe_gain_locus`,
`xppe_parameter_locus`), de modo que la sección **Root locus** de la
aplicación da los mismos valores.
