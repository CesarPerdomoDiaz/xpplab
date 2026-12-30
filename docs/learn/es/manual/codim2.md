# Bifurcaciones de codimensión dos { #codimension-two-bifurcations }

Un diagrama de bifurcación en un parámetro muestra dónde pierde estabilidad
o desaparece un estado estacionario, en un pliegue (LP, punto límite) o
en un punto de Hopf (HB). Al variar un segundo parámetro, estos puntos se
desplazan. Si reunimos los puntos de todos los diagramas, obtenemos curvas
en el plano de los dos parámetros. Aquí veremos qué representan,
las calcularemos para un modelo en la aplicación y en Python y examinaremos
qué indica AUTO donde se encuentran. Para profundizar, consulta Kuznetsov,
*Elements of Applied Bifurcation Theory* (capítulos 3, 4 y 8) y, para las
bifurcaciones en un parámetro, Strogatz, *Nonlinear Dynamics and Chaos*
(capítulos 3 y 8).

## Qué es una curva en dos parámetros { #what-a-two-parameter-curve-is }

Los pliegues y los puntos de Hopf son bifurcaciones de codimensión uno.
Aparecen para valores aislados de un parámetro. Si dejamos libre otro
parámetro, aparecen a lo largo de una curva.

- La **curva de pliegues** reúne los pares de parámetros para los que
  nacen dos equilibrios juntos (la matriz jacobiana tiene un autovalor nulo).
- La **curva de Hopf** reúne los pares de parámetros para los que un
  equilibrio tiene dos autovalores imaginarios puros, `+- i w` con `w > 0`,
  y nace una órbita periódica.

Las curvas dividen el plano en regiones. Dentro de cada región se conservan
el número de equilibrios y su estabilidad, de modo que el retrato de fases
mantiene el mismo tipo de elementos. Al cruzar una curva de pliegues,
el número de equilibrios cambia en dos. Al cruzar una curva de Hopf,
cambia la estabilidad de uno de ellos y puede nacer una órbita periódica.

Una **bifurcación de codimensión dos** es un punto en el que se cumplen
dos condiciones a la vez. Para encontrarlo hacen falta dos parámetros.
Puede estar sobre una curva o en la confluencia de varias. En este ejemplo
nos interesan dos tipos.

- En una **cúspide** se unen dos curvas de pliegues con una tangente común.
  A un lado de la cúspide hay tres equilibrios y al otro, uno.
- En un **punto de Bogdanov-Takens (BT)** una curva de Hopf termina en
  una curva de pliegues. La matriz jacobiana tiene allí un autovalor doble
  nulo. La frecuencia `w` de la curva de Hopf tiende a cero al acercarse
  al punto.

Hay otros tipos, como un autovalor nulo junto con un par imaginario,
un punto de Hopf degenerado o las resonancias. El capítulo 8 de Kuznetsov
los enumera junto con las curvas que nacen en cada uno.

## El modelo de ejemplo { #the-example }

Usaremos el interruptor biestable de [Si ya usas AUTO-07p](auto07p.md).
El segundo parámetro será `b`, que interviene en la realimentación lenta.

    x' = lam + a x - x^3 - y
    y' = x - b y

Fijamos `a = 3`. Todo lo que sigue puede deducirse a mano. Los equilibrios
cumplen `y = x/b` y `lam = x^3 - (3 - 1/b) x`. La matriz jacobiana es

    [ 3 - 3x^2   -1 ]
    [ 1          -b ]

con traza `3 - 3x^2 - b` y determinante `1 - b (3 - 3x^2)`.

- En la **curva de pliegues** el determinante se anula y se cumple
  `x^2 = 1 - 1/(3b)`. Allí `lam = -2 x^3`. La curva existe para `b > 1/3`.
- En la **curva de Hopf** la traza se anula y el determinante es positivo.
  Se cumplen `x^2 = 1 - b/3` y `b < 1`. Los autovalores son
  `+- i sqrt(1 - b^2)`. Para `b = 1/2` valen `+- 0.866 i`, como en la
  página de AUTO-07p.
- La **cúspide** corresponde a `x = 0` en la curva de pliegues, con
  `b = 1/3` y `lam = 0`.
- El **punto BT** es el encuentro de la curva de Hopf con la de pliegues,
  en `b = 1`, donde `x^2 = 2/3` y `lam = +-2 (2/3)^(3/2) = +-1.0887`.

El modelo presenta la simetría `(lam, x, y) -> (-lam, -x, -y)`. Por eso
verás dos copias simétricas al cambiar el signo de `lam`. Guarda el modelo
siguiente como `codim2.ode` o ábrelo con File > Open...

```ode
# the bistable switch with a slow feedback; lam and b are the two parameters
p lam=-2,a=3,b=0.5
x'=lam+a*x-x^3-y
y'=x-b*y
x(0)=-1
y(0)=-0.5
@ total=100,xlo=-3,xhi=3,ylo=-3,yhi=3
d
```

## Paso 1. Sigue la rama en un parámetro { #step-1-one-parameter }

Para `b = 0.5` sigue los equilibrios al variar `lam`, como en la página
de AUTO-07p.

```python
import xpplab as xs

m = xs.load("codim2.ode")
m.auto.set(parmin=-2, parmax=2, dsmax=0.05, nmax=500, npr=500)
d = m.auto.equilibria("lam")
[(p.label, p.type) for p in d.labelled()]
# [(1, 'EP'), (2, 'HB'), (3, 'LP'), (4, 'LP'), (5, 'HB'), (6, 'EP')]
d.first("HB").value, d.first("LP").value      # 0.1521, 0.3849
```

La etiqueta 2 identifica un punto de Hopf en `lam = 0.1521` y la 3,
un pliegue en `lam = 0.3849`. Las etiquetas 4 y 5 corresponden a sus
imágenes simétricas en `-0.3849` y `-0.1521`. Estos cuatro puntos sirven
de partida para las curvas que calcularemos a continuación.

Repite el barrido para otros dos valores de `b`. Verás por qué no basta
una sola curva. Para `b = 0.2` la rama no tiene pliegues y sus puntos de
Hopf se encuentran en `lam = +-2.834`, fuera del intervalo de -2 a 2.
Para `b = 1.5` hay dos pliegues y ningún punto de Hopf.

```python
for b in (0.2, 1.5):
    other = xs.load("codim2.ode")
    other.set(b=b)
    other.auto.set(parmin=-2, parmax=2, dsmax=0.05, nmax=500, npr=500)
    print(b, [(p.type, round(p.value, 4))
              for p in other.auto.equilibria("lam").labelled()])
    other.close()
# 0.2 [('EP', -2.0), ('EP', 2.0177)]
# 1.5 [('EP', -2.0), ('LP', 1.3719), ('LP', -1.3719), ('EP', 2.0095)]
```

Solo hay pliegues si `b > 1/3`, donde 1/3 es el valor de `b` en la cúspide.
Solo hay puntos de Hopf si `b < 1`, donde 1 es el valor en el punto BT.
Para `b = 0.2`, los puntos de Hopf cumplen `x^2 = 1 - b/3`, por lo que
`lam = x^3 - (3 - 1/b) x = +-2.834`.

## Paso 2. Sigue las curvas de pliegues y de puntos de Hopf { #step-2-the-curves-of-folds-and-of-hopf-points }

Selecciona un pliegue o un punto de Hopf y síguelo al variar `lam` y `b`.
La continuación avanza en un solo sentido desde ese punto. Para recorrer
la curva en el otro sentido, vuelve a empezar desde el mismo punto con el
signo opuesto de `ds`. En este caso, con `ds > 0` aumenta `b` en ambas curvas.

```python
m.auto.set(nmax=100)
fold_up = m.auto.continue_from(3, "two-parameter", second="b")
m.auto.set(ds=-0.02)
fold_down = m.auto.continue_from(3, "two-parameter", second="b")
m.auto.set(ds=0.02, nmax=400)
hopf_up = m.auto.continue_from(2, "two-parameter", second="b")
m.auto.set(ds=-0.02, nmax=100)
hopf_down = m.auto.continue_from(2, "two-parameter", second="b")
```

Cada curva se incorpora como una nueva rama del diagrama y las etiquetas
continúan la numeración de la primera rama. `fold_up` termina con la
etiqueta 7, `fold_down` con la 8, `hopf_up` con la 9 y `hopf_down` con la
10. Cada punto de una curva contiene `p.value` (`lam`) y `p.value2` (`b`).

## Representación gráfica { #the-figure }

```python
import numpy as np
import matplotlib.pyplot as plt

def curve(c):
    return np.array([(p.value, p.value2) for p in c])

fig, ax = plt.subplots(figsize=(5.5, 4.5))
for c in (fold_up, fold_down):
    ax.plot(*curve(c).T, "k-", label="folds" if c is fold_up else None)
    ax.plot(*(curve(c) * [-1, 1]).T, "k-")
for c in (hopf_up, hopf_down):
    ax.plot(*curve(c).T, "k--", label="Hopf points" if c is hopf_up else None)
    ax.plot(*(curve(c) * [-1, 1]).T, "k--")
ax.axhline(0.5, color="0.6", linestyle=":")
ax.plot([0, 1.0887, -1.0887], [1/3, 1, 1], "ko", mfc="none")
ax.set(xlim=(-2, 2), ylim=(0, 3), xlabel="lam", ylabel="b")
ax.legend(loc="upper center")
fig.savefig("codim2.png", dpi=150)
```

![Curvas de pliegues (continuas) y de Hopf (discontinuas) del interruptor en el plano lam-b. Los círculos indican la cúspide y los dos puntos de Bogdanov-Takens. La línea de puntos muestra el barrido en b = 0.5.](../../../images/codim2.png)

Las curvas continuas representan los pliegues. Forman una cuña que se
abre hacia arriba desde la cúspide situada en la parte inferior
(`lam = 0`, `b = 1/3`). Dentro de la cuña hay tres equilibrios y fuera,
uno. Las curvas discontinuas representan los puntos de Hopf.
La curva que pasa por el punto de Hopf en `lam = 0.1521` cruza allí
la línea de puntos `b = 0.5`, sube hacia la derecha y termina sobre la
curva de pliegues derecha en el punto BT (`lam = 1.0887`, `b = 1`).
La otra curva es su imagen especular. Ambas se cruzan en `lam = 0`,
`b = 0.464`. Por simetría hay un punto de Hopf en `x` y otro en `-x`
para los mismos parámetros. El cruce corresponde a dos equilibrios
distintos, por lo que no representa una bifurcación de codimensión dos
de un solo equilibrio.

## Qué indica AUTO en los puntos de codimensión dos { #what-auto-reports-at-the-codimension-two-points }

La versión de AUTO que incorpora XPPAUT solo asigna las etiquetas `LP`,
`HB`, `BP`, `PD`, `TR`, `EP`, `UZ` y `MX`. No busca ni etiqueta cúspides,
puntos BT u otros puntos de codimensión dos. En las cuatro curvas
anteriores solo aparecen las etiquetas de los puntos finales, `EP`.
Para localizar los puntos de codimensión dos hay que examinar la forma
de las curvas y los valores numéricos.

```python
fu, fd = curve(fold_up), curve(fold_down)
fd[fd[:, 1].argmin()]               # the cusp: lam = 0.000, b = 0.333
np.interp(1.0, fu[:, 1], fu[:, 0])  # lam of the fold curve at b = 1: 1.089
hopf_up[-1].value, hopf_up[-1].value2   # (1.0877, 0.9988) after 400 steps
hd = curve(hopf_down)[::-1]
np.interp(0.0, hd[:, 0], hd[:, 1])  # b where the Hopf curves cross: 0.464
```

- **Cúspide**. La curva `fold_down` parte del pliegue, desciende hacia
  valores menores de `b`, gira en la cúspide y continúa por la otra curva
  de pliegues hacia valores negativos de `lam`. Para AUTO es una sola
  curva suave. La cúspide representa un giro de la curva en `(lam, b)`
  sin singularidad en el cálculo de continuación. El valor mínimo de `b`,
  0.333, y el de `lam` en ese punto, 0, concuerdan con `(0, 1/3)` dentro
  de la precisión que permiten los pasos de AUTO.
- **Bogdanov-Takens**. La curva de Hopf se aproxima a `(1.0887, 1)`
  sin detenerse ni recibir una etiqueta. Tras 400 pasos llega a
  `lam = 1.0877`, `b = 0.9988`. Cada paso avanza menos (tras 3000 pasos
  `b` sigue por debajo de 1). Al seguir la curva desde el pliegue, se
  cruza `b = 1` en `lam = 1.089`. Las dos curvas se unen donde termina
  la de Hopf. Lo muestran la figura y las fórmulas, aunque no haya una
  etiqueta que lo indique. Usa `nmax` para detener la continuación de
  Hopf cuando se acerque al punto.

Aquí no calculamos las otras curvas que parten de un punto BT, como la
de órbitas homoclínicas y la de pliegues de órbitas periódicas (Kuznetsov,
capítulo 8). Estas curvas no son puntos de codimensión dos de los
equilibrios. XPP Lab no las sigue desde el punto BT. Consulta en
[AUTO](auto.md) las herramientas para seguir una órbita homoclínica.

## Recomendaciones a partir del ejemplo { #advice-from-the-example }

- **Elige un segundo parámetro que permita satisfacer ambas condiciones
  a la vez.** El pliegue requiere `3 - 3x^2 = 1/b` y el punto de Hopf
  requiere `3 - 3x^2 = b`. Si cambias `a` en lugar de `b`, ambas condiciones
  cambian mediante `a - 3x^2`. Con `b = 0.5` esos valores nunca coinciden
  y no se obtiene un punto BT. Busca un parámetro que influya de forma
  distinta en los equilibrios y en la traza. Empieza por hacer barridos
  en un parámetro para varios valores del segundo, como en este ejemplo.
  La aparición o desaparición de un pliegue o punto de Hopf puede indicar
  la proximidad de un punto de codimensión dos.
- **Elige el sentido con `ds`.** Cada cálculo avanza en un sentido desde
  el punto de partida. Para invertirlo vuelve a empezar en la misma etiqueta
  con el signo opuesto de `ds`. El signo que hace subir la curva depende
  de ella. Comprueba los primeros puntos.
- **`parmin` y `parmax` solo limitan el primer parámetro.** El recorrido
  `hopf_down` termina antes de completar 100 pasos porque `lam` alcanza
  el límite -2 (en `lam = -2.002`, `b = 0.240`). El segundo parámetro no
  tiene límite y las curvas de pliegues podrían avanzar hasta valores
  grandes de `b`. Usa `nmax` para detenerlas.
- **Localiza los puntos en los datos.** Utiliza `p.value` y `p.value2` de
  la curva y las fórmulas para localizar los puntos que AUTO no etiqueta,
  como acabamos de hacer.

## El mismo análisis en la aplicación { #the-same-in-the-app }

Cada acción muestra en la ventana de comandos su línea de Python,
precedida de `>>>`. Abre `codim2.ode` y escribe estas órdenes, que
equivalen a usar los botones.

```commands
auto set parmin=-2 parmax=2 dsmax=0.05 nmax=500 npr=500
auto steady lam
auto set nmax=100
auto from 3 two b
auto set ds=-0.02
auto from 3 two b
auto set ds=0.02 nmax=400
auto from 2 two b
auto set ds=-0.02 nmax=100
auto from 2 two b
```

La ventana de comandos responde con las líneas siguientes.
`xpplab-batch codim2.ode --echo
-c ...` imprime lo mismo.

```text
>>> m.auto.set(dsmax=0.05, parmin=-2.0, nmax=500, npr=500)
>>> m.auto.equilibria("lam")
>>> m.auto.parameters("lam", "b")
>>> m.auto.set(nmax=100)
>>> m.auto.continue_from(3, "two-parameter", parameter="lam", second="b")
>>> m.auto.set(ds=-0.02)
>>> m.auto.continue_from(3, "two-parameter", parameter="lam", second="b")
>>> m.auto.set(ds=0.02, nmax=400)
>>> m.auto.continue_from(2, "two-parameter", parameter="lam", second="b")
>>> m.auto.set(ds=-0.02, nmax=100)
>>> m.auto.continue_from(2, "two-parameter", parameter="lam", second="b")
```

La línea `m.auto.parameters("lam", "b")` registra que `auto from 3 two b`
ha elegido `b` como segundo parámetro, algo que el motor aún no tenía
configurado. En el código Python anterior se indica con `second="b"`
en la llamada. Las llamadas del eco también incluyen `parameter="lam"`.

En la ventana, rellena **Par min**, **Par max**, **DS max**, **Max steps**
y **Label every**. Pulsa **Follow steady states**, elige `b` en **2nd param.**,
selecciona la fila `3 LP` y pulsa la acción de dos parámetros. Cambia
**Step DS** a `-0.02` y repite la acción. Haz lo mismo desde la fila `2 HB`
con los pasos y signos de las órdenes anteriores. Las curvas aparecen en
la pestaña **Two parameters**. En una fila `LP`, la ventana solo ofrece
la curva en dos parámetros, tal como se explica en la
[página de AUTO](auto.md). Una fila `HB` también ofrece las órbitas
periódicas.

## Para continuar { #where-to-go-next }

- [Análisis de bifurcaciones con AUTO](auto.md) explica la ventana y los ajustes.
- [Si ya usas AUTO-07p](auto07p.md) sigue el mismo modelo en un parámetro
  y estudia las órbitas periódicas que nacen en el punto de Hopf.
- Kuznetsov, *Elements of Applied Bifurcation Theory*, capítulo 8, para la
  cúspide y las bifurcaciones de Bogdanov-Takens.
- Strogatz, *Nonlinear Dynamics and Chaos*, capítulos 3 y 8, para los
  pliegues, la catástrofe de cúspide y las bifurcaciones de Hopf.
