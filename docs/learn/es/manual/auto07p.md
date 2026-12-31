# Si ya usas AUTO-07p { #coming-from-auto-07p }

XPPAUT 8.0 incluye una traducción a C de AUTO, el programa de E. Doedel.
XPP Lab utiliza esa versión, anterior a AUTO-07p e independiente de él.
Algunas constantes y nombres son distintos o no existen aquí, como verás en la
tabla y la lista siguientes. Si conoces AUTO-07p ya te resultarán familiares
las ramas, los puntos etiquetados, `IPS`, `ICP`, `NMX` y `DS`. Esta página
relaciona sus constantes y llamadas con la ventana de AUTO de la aplicación
y con el objeto `xpplab.Auto` de Python. También indica las funciones que
faltan y desarrolla un ejemplo al estilo de los tutoriales de AUTO-07p.
Buscaremos un pliegue y un punto de Hopf en una misma rama de equilibrios
y luego seguiremos la rama periódica que nace en el punto de Hopf.

## Diferencias principales { #the-main-differences }

- Escribe un archivo `.ode` en lugar de un archivo de ecuaciones en Fortran
  o C y otro de constantes `c.`. Incluye las ecuaciones, los parámetros y
  los valores iniciales en ese archivo. Configura las constantes de AUTO por
  su nombre con `m.auto.set(...)` o en la ventana. Los parámetros se
  identifican por nombre (`lam`) en vez de por número (`PAR(1)`).
- No hay una función `run()` que lea la solución inicial de un archivo.
  Para iniciar una rama de equilibrios, el método de Newton lleva los
  valores iniciales del modelo a un equilibrio cercano (`m.auto.equilibria`).
  Las demás ramas parten de un punto etiquetado del diagrama actual
  (`m.auto.continue_from`, equivalente a `IRS` con una etiqueta) o,
  para una órbita periódica, de la simulación actual del modelo
  (`m.auto.start("periodic", ...)`, que requiere una trayectoria próxima
  a una órbita). `m.auto.orbit(label)` convierte un punto periódico del
  diagrama en la simulación actual.
- El modelo conserva el diagrama en una sola lista de puntos,
  `m.auto.diagram`. Cada punto registra su rama, su número dentro de ella,
  su etiqueta, su tipo y su estabilidad.
- Las etiquetas 1, 2, 3, ... se asignan por orden de aparición en todo el
  diagrama, incluidas todas las ramas. El primer y el último punto de un
  recorrido se etiquetan como `EP`, igual que en AUTO-07p. Al continuar
  desde un punto se añade una rama y prosigue la numeración de las etiquetas.
- Se conserva la numeración de ramas de AUTO. La primera es la 1 y las
  ramas periódicas tienen números negativos. El número de punto dentro
  de una rama es negativo donde la solución es estable. Para consultar la
  estabilidad usa `p.stable` en lugar de interpretar estos signos.
- Los tramos estables se dibujan con línea continua y los inestables con
  línea discontinua, con los colores de XPPAUT.
- El diagrama se guarda en un único archivo `.auto` en el formato de
  XPPAUT. Usa `m.auto.save(path)` y `m.auto.load(path)` para guardarlo y
  recuperarlo. Contiene la configuración, todos los puntos y los datos
  de reinicio, por lo que podrás continuar desde sus etiquetas tras
  cargarlo. No se leen ni se escriben los archivos `b.`, `s.` y `d.`
  de AUTO-07p.

## Equivalencias entre AUTO-07p y XPP Lab { #auto-07p-and-xpp-lab-side-by-side }

| AUTO-07p | Aplicación XPP Lab (ventana de AUTO) | XPP Lab en Python | Observaciones |
|---|---|---|---|
| Archivo de ecuaciones y archivo `c.` | Archivo `.ode`, File > Open... | `m = xs.load("switch.ode")` | El modelo se escribe en el lenguaje de XPPAUT. Consulta el [formato de los archivos `.ode`](odefile.md). |
| `run(...)` para una rama de equilibrios, `IPS=1` | **Follow steady states** | `m.auto.equilibria("lam")` | Primero se aplica el método de Newton a los valores iniciales para hallar un equilibrio. |
| `IPS=2` desde un punto de Hopf, con la etiqueta en `IRS` | Selecciona el punto y elige **Periodic orbits from this Hopf point** | `m.auto.continue_from(hb, "periodic")` | `hb` es un punto o su etiqueta. |
| `IPS=2` desde una órbita | [Partir de un ciclo](../reference/auto-cycle.md) | `m.auto.start("periodic", "lam")` | La aplicación vuelve a integrar un período. Python comprueba la trayectoria actual. |
| `IPS=4` (problemas de contorno) | No disponible en la aplicación | `m.auto.start("bvp", "l")` | Las condiciones se indican en las líneas `b` del archivo `.ode`. Consulta [AUTO](auto.md). |
| `IPS=9` (HomCont) | No disponible en la aplicación | `m.auto.start("homoclinic", "a", second="b", left=[0, 0])` | También `"heteroclinic"`. |
| `ICP=['lam']` | **Parameter** | `m.auto.equilibria("lam")` | Un parámetro por su nombre. |
| `ICP=['lam', 'a']` (dos parámetros) | **2nd param.**, después una acción en dos parámetros | `m.auto.continue_from(lp, "two-parameter", second="a")` | Desde un pliegue o un punto de Hopf, de ramificación, de duplicación de período o de toro. |
| `NMX` | **Max steps** | `m.auto.set(nmax=...)` | |
| `NPR` | **Label every** | `m.auto.set(npr=...)` | Los puntos especiales siempre se etiquetan. |
| `DS` | **Step DS** | `m.auto.set(ds=...)` | Un signo negativo indica avance hacia valores menores. |
| `DSMIN`, `DSMAX` | **DS min**, **DS max** | `m.auto.set(dsmin=..., dsmax=...)` | |
| `RL0`, `RL1` | **Par min**, **Par max** | `m.auto.set(parmin=..., parmax=...)` | |
| `A0`, `A1` | No disponible en la aplicación | `m.auto.set(normmin=..., normmax=...)` | |
| `NTST` | **Mesh NTST** | `m.auto.set(ntst=...)` | |
| `NCOL`, `IAD`, `MXBF`, `IID`, `ITMX`, `ITNW`, `NWTN`, `IADS`, `EPSL`, `EPSU`, `EPSS` | No disponible en la aplicación | `m.auto.set(ncol=..., iad=..., ...)` | Los mismos nombres en minúsculas. |
| `ISP` | No disponible en la aplicación | `m.auto.set(suppbp=1)` | XPP Lab ajusta `ISP` según el tipo de cálculo. Con `suppbp=1` se fija en 0. Consulta la explicación bajo la tabla. |
| `ISW=-1` en un punto de ramificación | Selecciona el BP y elige **Switch to the other branch** | `m.auto.continue_from(bp, "switch")` | En un punto de ramificación de órbitas periódicas. En estados estacionarios, AUTO cambia de rama automáticamente (`MXBF`). |
| `ISW=2` en LP, HB, PD, TR | Selecciona el punto y elige una acción en dos parámetros | `m.auto.continue_from(pt, "two-parameter", second=...)` | |
| `IRS` con etiqueta | Selecciona el punto en la tabla o el gráfico | `m.auto.continue_from(5, ...)` | La etiqueta pertenece al diagrama actual. |
| Etiquetas `LP`, `HB`, `BP`, `PD`, `TR`, `EP`, `MX` | Columna **Type** | `p.type`, `d.special("HB")`, `d.first("LP")`, `d.label(5)` | Un punto ordinario es de tipo `""`. |
| `sv('name')`, `ld('name')` | **Save...**, **Open...**, `auto save`, `auto load` | `m.auto.save(path)`, `m.auto.load(path)` | Un único archivo `.auto`. |
| `plot('name')` | Gráfico de la ventana de AUTO | `m.auto.diagram.plot()` | `d.plot("norm")` o el nombre de una variable. `d.to_csv(path)` guarda los puntos. |
| `cl()`, iniciar otro diagrama | **Clear diagram**, `auto reset` | `m.auto.reset()` | Descarta el diagrama. No hay archivos que limpiar. |
| Órbita guardada en una etiqueta de `s.` | **Show this orbit as the run**, `auto orbit 7` | `m.auto.orbit(7)` | Un período de la órbita asociada al punto, como resultado de la simulación. |

En AUTO-07p, `ISP` determina qué puntos especiales detectar. Incluye los
de ramificación y, en órbitas periódicas, los de duplicación de período
y de toro, con los multiplicadores de Floquet necesarios. XPP Lab
configura `ISP` según el tipo de cálculo. La opción `suppbp=1` desactiva
la detección de puntos de ramificación en estados estacionarios y la de
puntos de ramificación, duplicación de período y toro en órbitas periódicas.
Se siguen detectando los pliegues y los puntos de Hopf en los estados
estacionarios. En la rama periódica del ejemplo siguiente, `p.stable`
da el mismo resultado con y sin `suppbp=1`.

`m.auto.settings` muestra el valor actual de cada ajuste.

## Funciones que no tienen equivalente aquí { #what-has-no-equivalent-here }

- Los archivos de ecuaciones en Fortran o C, los archivos `c.` y los
  archivos `r.`, `s.`, `b.` y `d.` de AUTO-07p. No hay una llamada a `run()`
  con `e=`, `c=`, `s=` e `IRS` como nombre de archivo, ni un intérprete
  de órdenes de AUTO.
- Los valores de `IPS` ajenos a los inicios de la tabla. Se admiten
  estados estacionarios, órbitas periódicas, problemas de contorno y
  órbitas homoclínicas o heteroclínicas. No hay un inicio para ecuaciones
  en derivadas parciales parabólicas ni para optimización. Para integrar
  en el tiempo usa `m.run`.
- La continuación en más de dos parámetros. Aquí `ICP` corresponde a un
  parámetro y, opcionalmente, a un segundo.
- `UZR`, `NUZR` y `UZSTOP`. Ningún ajuste permite pedir a AUTO que se
  detenga o etiquete puntos en valores concretos del parámetro. Usa
  `parmin` y `parmax` o, para etiquetas a intervalos regulares, `npr`.
- Los pesos de la norma `THL` y `THU`, las opciones `ILP` e `IPLT` y la
  selección de las magnitudes incluidas en el diagrama. El gráfico muestra
  la norma o los valores máximo y mínimo de una variable.
- La ventana de AUTO y el comando `auto set` de la aplicación solo ofrecen
  `ds`, `dsmin`, `dsmax`, `nmax`, `npr`, `ntst`, `parmin` y `parmax`.
  Para los demás ajustes usa Python.
- Los problemas de contorno y los inicios homoclínicos solo están disponibles
  en Python y se han probado en ejemplos pequeños. Consulta sus límites en
  [AUTO](auto.md).

## Ejemplo con un pliegue y un punto de Hopf en una rama { #example-a-fold-and-a-hopf-point-on-one-branch }

El modelo es un interruptor biestable con realimentación lenta.
El parámetro `lam` actúa sobre la variable `x`, que tiene una no linealidad
cúbica. La variable `y` sigue lentamente a `x`.

    x' = lam + a x - x^3 - y
    y' = eps (x - y/2)

Tomamos `a = 3` y `eps = 1`. Los estados estacionarios satisfacen
`lam = x^3 - x`. Los pliegues se encuentran donde `3 x^2 = 1`, es decir,
en `lam = +-2/(3 sqrt 3) = +-0.3849`. La traza de la matriz jacobiana
es `a - 3 x^2 - eps/2`. Se anula cuando `x^2 = 5/6`, en `lam = +-0.1521`,
y allí los autovalores son `+-i sqrt(3)/2 = +-0.866 i`.
Guarda el modelo siguiente como `switch.ode` o ábrelo con File > Open...

```ode
# a bistable switch with a slow feedback; lam is the continuation parameter
p lam=-2,a=3,eps=1
x'=lam+a*x-x^3-y
y'=eps*(x-0.5*y)
x(0)=-1
y(0)=-0.5
@ total=100,xlo=-3,xhi=3,ylo=-3,yhi=3
d
```

En AUTO-07p escribirías un archivo `c.switch` con `IPS=1`, `ICP=['lam']`,
`RL0=-2`, `RL1=2`, `DSMAX=0.05`, `NMX=500` y `NPR=500` y llamarías a
`run(...)`. En XPP Lab los ajustes se pasan como argumentos.

```python
import xpplab as xs

m = xs.load("switch.ode")
m.auto.set(parmin=-2, parmax=2, dsmax=0.05, nmax=500, npr=500)
d = m.auto.equilibria("lam")
d                              # 193 points; special: HB#2, LP#3, LP#4, HB#5
[(p.label, p.type) for p in d.labelled()]
# [(1, 'EP'), (2, 'HB'), (3, 'LP'), (4, 'LP'), (5, 'HB'), (6, 'EP')]
hb, lp = d.first("HB"), d.first("LP")
hb.value                       # 0.15211: lam at the Hopf point
lp.value                       # 0.3849: lam at the fold
hb.eigenvalues                 # 0 +/- 0.866i
```

La rama comienza en `lam = -2` con la etiqueta 1 y llega al extremo del
intervalo con la etiqueta 6. La etiqueta 2 corresponde al punto de Hopf
en `lam = 0.1521` (la continuación parte del equilibrio en `x = -1.52`
y pasa por `x = -0.91`). La etiqueta 3 marca el pliegue en `lam = 0.3849`,
la 4 el otro pliegue y la 5 el segundo punto de Hopf. Los números concuerdan
con las fórmulas anteriores dentro de las tolerancias de AUTO.

Ahora sigue la rama periódica desde el punto de Hopf. En AUTO-07p
usarías `IPS=2`, `IRS=2` e `ICP=['lam', 11]` (`PAR(11)` es el período).
En XPP Lab no tienes que especificar un segundo parámetro para el período.
`continue_from(hb, "periodic")` solo necesita `lam` porque XPP Lab añade
el período automáticamente. Las órbitas nacen con un período de
`2 pi / 0.866 = 7.26` y la rama se dirige hacia valores menores de `lam`.
La bifurcación de Hopf es subcrítica y las órbitas son inestables.
A continuación guarda el diagrama, bórralo, cárgalo de nuevo y sigue el
pliegue en dos parámetros.

```python
orb = m.auto.continue_from(hb, "periodic", nmax=30)
orb[0].period                  # 7.2553: the period at the Hopf point
orb[-1].period                 # 25.648 after 30 steps, and growing
orb[-1].label                  # 7: the end point
sol = m.auto.orbit(7)          # the orbit at label 7 as a run, one period
sol.t[-1]                      # 25.648

m.auto.save("switch.auto")
m.auto.reset()
d2 = m.auto.load("switch.auto")
len(d2)                        # 223: the points come back as they were
fold = m.auto.continue_from(d2.first("LP"), "two-parameter", second="a",
                            nmax=30)
fold[-1].value, fold[-1].value2   # lam = 1.144, a = 4.068
```

La numeración de las etiquetas continúa desde la primera rama. El punto
final de la rama periódica lleva la etiqueta 7 y el de la curva de pliegues,
la 8. El número de la rama periódica es `-2` y el de la rama de equilibrios
es `1`.

## El mismo análisis en la aplicación { #the-same-in-the-app }

Cada acción muestra en la ventana de comandos la línea de Python
correspondiente, precedida de `>>>`. Abre `switch.ode` y escribe estas
órdenes, que equivalen a usar los botones.

```commands
auto set parmin=-2 parmax=2 dsmax=0.05 nmax=500 npr=500
auto steady lam
auto set nmax=30
auto from 2 periodic
auto orbit 7
```

La ventana de comandos responde con las líneas siguientes.
`xpplab-batch switch.ode --echo
-c ...` imprime lo mismo. Solo aparecen los ajustes distintos de los
valores predeterminados.

```text
>>> m.auto.set(dsmax=0.05, parmin=-2.0, nmax=500, npr=500)
>>> m.auto.equilibria("lam")
>>> m.auto.set(nmax=30)
>>> m.auto.continue_from(2, "periodic")
>>> sol = m.auto.orbit(7)
```

Para seguir los mismos pasos en la ventana, rellena **Par min**, **Par max**,
**DS max**, **Max steps** y **Label every**. Pulsa **Follow steady states**,
selecciona la fila `2 HB` en la tabla y pulsa **Periodic orbits from this
Hopf point**. Selecciona el último punto y pulsa **Show this orbit as the run**.
Los comandos `auto save switch.auto` y `auto load switch.auto` equivalen a
**Save...** y **Open...**. El eco de esas dos órdenes incluye la ruta completa
del archivo. Con `auto from 3 two a` puedes seguir el pliegue (etiqueta 3)
en `lam` y `a`. File > Save session as Python script guarda toda la sesión
como un script que permite reproducirla con el paquete.

## Para continuar { #where-to-go-next }

- [Análisis de bifurcaciones con AUTO](auto.md) explica la ventana, la
  configuración y los límites de los inicios para problemas de contorno
  y órbitas homoclínicas.
- [Si ya usas XPPAUT](xppaut.md) presenta la versión de AUTO que incorpora
  XPPAUT y que utiliza XPP Lab.
- [Formato de los archivos `.ode`](odefile.md) explica cómo escribir el modelo.
