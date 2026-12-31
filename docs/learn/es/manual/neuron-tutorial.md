# ¿Por qué dispara una neurona? { #tutorial-why-does-a-neuron-fire }

Una neurona en reposo mantiene un voltaje constante. Si le inyectamos
una corriente continua que supere cierto valor, empieza a disparar.
El voltaje presenta picos una y otra vez. ¿Qué cambia en las ecuaciones
al alcanzar ese valor? En este tutorial responderás a la pregunta con
el modelo de Morris-Lecar, que describe mediante dos variables una membrana
con corrientes de calcio, de potasio y de fuga. Simularás el modelo,
dibujarás el plano de fases y las nulclinas, buscarás el equilibrio y
construirás un diagrama de bifurcación en función de la corriente aplicada.
Verás dónde empiezan y terminan los disparos. Al final cambiarás algunos
parámetros y observarás cómo el mismo modelo empieza a disparar de otra
manera. La práctica dura alrededor de media hora.

La teoría sigue el libro *Dynamical Systems in Neuroscience* de Izhikevich.
Usaremos la abreviatura [DSN] junto con el apartado y la página,
por ejemplo [DSN §6.1.4, p. 174]. El libro estudia el inicio de los
disparos como un problema de bifurcaciones, precisamente las que puedes
calcular con la aplicación. La referencia completa figura al final de
la página. El autor ofrece el libro en PDF en su sitio web.

En cada paso verás qué hacer en la aplicación y cómo reproducirlo en
Python. Cada orden muestra también la línea de Python correspondiente
en la ventana de comandos (las líneas que empiezan por `>>>`). Así puedes
comparar las dos formas de trabajar. Los fragmentos de Python se ejecutan
uno tras otro en un único script.

## 0. El modelo { #0-the-model }

[Abre el modelo de Morris-Lecar](example:lecar.ode) o selecciónalo
en la ventana Models. Sus dos variables son el voltaje `v` y la fracción
`w` de canales de potasio abiertos. La corriente aplicada es `iapp`.

```
v' = iapp + gl*(vl-v) + gk*w*(vk-v) - gca*minf(v)*(v-1)
w' = lamn(v)*(ninf(v)-w)
```

**¿De dónde sale la primera ecuación?** Desde el punto de vista eléctrico,
una porción de membrana es un condensador con canales iónicos en paralelo.
La corriente que carga el condensador, `C v'`, es la corriente inyectada
menos las corrientes que circulan por los canales. Cada una es el producto
de una conductancia por la diferencia entre el voltaje y el potencial de
inversión de su ion [DSN §2.1.3, ec. (2.3), p. 28]. La primera línea
expresa este balance con `C = 1` y tres corrientes. La de fuga tiene
conductancia `gl` y potencial de inversión `vl`, la de potasio tiene
conductancia `gk*w` y potencial de inversión `vk`, y la de calcio tiene
conductancia `gca*minf(v)` y potencial de inversión 1. Entre los potenciales
de inversión del potasio y del calcio, la corriente de calcio entra y
eleva el voltaje, mientras que la de potasio sale y lo reduce
[DSN §2.1.3, p. 29]. El archivo usa unidades reescaladas y fija el potencial
de inversión del calcio en 1. Por tanto, los voltajes y tiempos que verás
aquí no están expresados en milivoltios y milisegundos.

**Una corriente rápida y otra lenta**. Las dos corrientes reguladas
por la apertura de canales actúan en sentidos opuestos. Cuando aumenta
el voltaje, se abren los canales de calcio, entra más corriente y el
voltaje aumenta aún más. Es una realimentación positiva. Izhikevich
llama a la variable que regula esa apertura *variable amplificadora*.
Los canales de potasio también se abren al aumentar el voltaje, pero la
corriente saliente vuelve a reducirlo. Aquí hay realimentación negativa
y una *variable resonante*. Para generar picos, el modelo necesita
una variable de cada tipo y la realimentación positiva debe actuar antes
que la negativa [DSN §5.1.1, pp. 129-130]. En este caso suponemos que
los canales de calcio se abren al instante, de modo que la fracción
abierta es simplemente `minf(v)` y no necesita ecuación propia.
La fracción `w` de canales de potasio abiertos responde con retraso y
tiende hacia `ninf(v)` a una tasa `lamn(v)` [DSN §5.1.1, p. 131].

**El modelo en el libro**. Morris y Lecar lo propusieron en 1981 para
describir las oscilaciones del voltaje de la fibra muscular gigante del
percebe. Izhikevich utiliza a lo largo del libro un modelo casi idéntico,
el INa,p+IK, con una corriente persistente de sodio en lugar de la de calcio.
Señala que ambos se comportan de forma parecida en muchos aspectos
[DSN cap. 4, p. 89, §5.1.2, p. 132]. Rinzel y Ermentrout usaron el modelo
de Morris-Lecar para explicar las clases de excitabilidad de Hodgkin en
un influyente capítulo de libro [DSN cap. 5, Bibliographical Notes,
p. 157]. El encabezado de `lecar.ode` indica que el archivo sigue ese capítulo.

**Dos tipos de corriente de potasio**. El archivo guarda varios conjuntos
de parámetros. Sus valores predeterminados (también guardados como `snic`)
y los del conjunto `hopf` difieren sobre todo en la curva de activación
del potasio `ninf(v)`. El parámetro `v3` es el voltaje al que está abierta
la mitad de los canales y `v4` determina lo gradual que es la apertura
(`hopf` también modifica ligeramente `gca` y `phi`). Con `hopf`, `v3`
baja de 0.1 a 0 y la curva se ensancha. Así, parte de la corriente de
potasio ya está activa en reposo. Con `iapp` = 0.1 están abiertos alrededor
del 8% de los canales, frente al 0.1% con los valores predeterminados y
`iapp` = 0.05. Izhikevich compara en su modelo una corriente de potasio
de umbral bajo con otra de umbral alto y muestra que basta desplazar
la curva de activación para cambiar la forma en que dispara la neurona
[DSN §1.1.3, p. 6, fig. 4.1, p. 90]. Empezaremos con `hopf` y volveremos
a los valores del archivo en el paso 7. Aplica el conjunto desde
**Workspace > Sets** o con el comando [use hopf](cmd:use hopf).

En Python se hace así.

```python
import xpplab as xs

m = xs.load("lecar.ode")      # the file is in the app's examples folder
m.apply_set("hopf")
m.parameters["iapp"]          # 0.05
```

## 1. Simula el reposo y el disparo { #1-simulate-rest-and-firing }

Fija la corriente en 0.1 y el tiempo total en 200 en la barra de herramientas
(o en Workspace > Parameters) y pulsa **Run**.

```commands
set iapp=0.1 total=200
run
```

En la pestaña **Time Series** verás que `v` baja hasta aproximadamente
-0.375 y se mantiene ahí. La neurona está en reposo. Ahora aumenta
la corriente.

```commands
set iapp=0.3
run
```

El voltaje `v` oscila una y otra vez entre aproximadamente -0.37 y 0.27.
La neurona dispara. Con **Live** activado, también puedes mover el
deslizador `iapp` de Workspace > Parameters y observar cómo cambia la curva.

```python
m.set(total=200)
m.parameters["iapp"] = 0.1
rest = m.run()
rest["v"][-1]                 # -0.375: the steady voltage

m.parameters["iapp"] = 0.3
sol = m.run()
late = sol["v"][len(sol.t) // 2:]      # drop the transient
late.min(), late.max()                 # about -0.37 and 0.27
```

En el lenguaje de los sistemas dinámicos, las dos trayectorias se acercan
a objetos de distinta naturaleza. El reposo es un **equilibrio**, un estado
que permanece constante porque las corrientes entrantes y salientes se
compensan [DSN §2.1.4, p. 29]. El disparo repetitivo corresponde a un
**ciclo límite**, en este caso una órbita cerrada aislada a la que se
acercan las trayectorias vecinas [DSN §4.1.3, pp. 96-97]. Ahora podemos
reformular la pregunta «¿dispara la neurona?». ¿Cómo da paso el equilibrio
a un ciclo límite al aumentar `iapp`? Un cambio de ese tipo es una
**bifurcación** [DSN cap. 6, p. 159]. Para localizarla, examina el espacio
de estados.

## 2. El plano de fases y las nulclinas { #2-the-phase-plane-and-the-nullclines }

Abre la pestaña **Phase Plane**. La trayectoria se dibuja en el plano
(v, w). Dibuja las nulclinas y el campo de direcciones.

```commands
nullclines
dirfield
```

También puedes pulsar **Nullclines** y **Flow** en la barra de herramientas.
La **nulclina de v** es la curva donde dv/dt = 0 y la **nulclina de w**
es aquella donde dw/dt = 0. En la primera, las flechas son verticales
(solo cambia `w`). En la segunda son horizontales (solo cambia `v`).
En el cruce se anulan ambas derivadas y tenemos un **equilibrio**,
un voltaje constante [DSN §4.1.1, p. 92].

Las dos curvas tienen formas características. La nulclina de w es la propia
curva de activación del potasio `ninf(v)`, con forma de S. La nulclina
de v tiene forma de N, como una cúbica. Desciende, asciende entre dos
codos y vuelve a descender. Izhikevich describe las mismas formas en
su modelo y observa que las cuatro regiones en que se divide el plano
corresponden a las fases de un pico. Primero sube el voltaje, después baja
mientras siguen abriéndose los canales de potasio. Durante el período
refractario descienden ambas variables y, por último, el sistema retorna
hacia el siguiente pico [DSN §4.1.1, p. 93].

Con **Click to start** activado, haz clic en el gráfico para iniciar
trayectorias desde otros puntos. Usa **Keep curves** para conservarlas.
Para `iapp` = 0.3 las trayectorias se alejan en espiral del cruce y se
acercan a un lazo cerrado que representa el disparo. Una órbita cerrada
en el plano debe encerrar al menos un equilibrio [DSN §4.1.3, p. 97].
En este caso encierra el cruce. Para `iapp` = 0.1 todas las trayectorias
se acercan al cruce.

```python
ax = m.phase_plane("v", "w", xlim=(-0.6, 1.2), ylim=(-0.25, 1.2))

xn, yn = m.nullclines("v", "w", (-0.6, 1.2), (-0.25, 1.2))
xn.shape, yn.shape            # line segments: x1, y1, x2, y2
```

Al cambiar `iapp`, la nulclina de v se desplaza y la de w permanece fija,
pues la corriente solo aparece en la ecuación del voltaje. El cruce se
mueve a lo largo de la nulclina de w. La clave es averiguar qué tipo de
equilibrio representa. Para ver simultáneamente las nulclinas de varios
valores, usa [nullclines freeze iapp 0 0.4 5](cmd:nullclines freeze iapp 0 0.4 5).
Para quitarlas usa `nullclines unfreeze`.

## 3. El equilibrio y su estabilidad { #3-the-equilibrium-and-its-stability }

Pulsa **Equilibrium** en la barra de herramientas o escribe `eq`.
El método de Newton busca un equilibrio a partir de los valores iniciales.
La ventana de comandos muestra sus autovalores. En el plano de fases,
un símbolo relleno indica estabilidad y uno hueco, inestabilidad. Si ves
un rombo, la estabilidad sigue sin determinarse. Consulta `eq inspect`
antes de interpretar el resultado.

```commands
set iapp=0.1
eq
set iapp=0.3
eq
```

**¿Qué indican los autovalores?** Cerca de un equilibrio, la dinámica de
las pequeñas perturbaciones se aproxima mediante un sistema lineal. Su
matriz es la jacobiana `J` del lado derecho de las ecuaciones evaluada en
ese punto. Si todos los autovalores de `J` tienen parte real negativa,
las perturbaciones pequeñas se atenúan y el equilibrio es estable.
Si alguno tiene parte real positiva, el equilibrio es inestable
[DSN §4.2.2-4.2.3, pp. 101-103]. En el plano se distinguen tres tipos
principales. Un **nodo** tiene dos autovalores
reales del mismo signo, una **silla** tiene dos reales de signos opuestos
y un **foco** tiene un par complejo conjugado con parte real no nula.
Las trayectorias próximas a un foco giran a su alrededor. En la aproximación
lineal, la frecuencia angular es el valor absoluto de la parte imaginaria.
El signo de la parte real indica si la espiral se acerca al foco o se
aleja de él [DSN §4.2.5, pp. 103-104].

Para `iapp` = 0.1 los autovalores son -0.37 ± 0.23i. La parte real es
negativa y el equilibrio es un **foco estable**. La neurona está en reposo
y, tras una pequeña perturbación, vuelve en espiral. Para `iapp` = 0.3 los
autovalores son +0.27 ± 0.26i y el equilibrio es un **foco inestable**.
Las trayectorias que parten de sus proximidades se alejan en espiral y
se aproximan a un ciclo límite. Cada vuelta corresponde a un disparo.

```python
m.parameters["iapp"] = 0.1
eq = m.equilibrium()
eq.kind, eq.eigenvalues       # 'stable focus', -0.37 +/- 0.23i

m.parameters["iapp"] = 0.3
eq = m.equilibrium()
eq.kind, eq.eigenvalues       # 'unstable focus', +0.27 +/- 0.26i
```

Si el estado de reposo es un foco, tras un estímulo breve el voltaje
presenta una oscilación amortiguada por debajo del umbral de disparo.
Izhikevich llama **resonadoras** a las neuronas con esta propiedad e
**integradoras** a las que tienen un nodo en reposo y regresan sin
oscilar [DSN §7.2, p. 229, §7.2.1, p. 230]. Para `iapp` = 0.1 el
amortiguamiento es tan fuerte que apenas se aprecia la oscilación.
Más cerca del disparo se ve claramente, como muestra el paso 5.

En algún punto entre 0.1 y 0.3 la parte real de los autovalores cruza
el cero. En ese instante, un par de autovalores se encuentra sobre el
eje imaginario. Es una **bifurcación de Hopf**, a la que Izhikevich se
refiere por su nombre completo, Andronov-Hopf. Al variar un parámetro,
un equilibrio estable solo puede perder la estabilidad de dos maneras
genéricas. En la primera, un autovalor real llega a cero y el equilibrio
se une a otro y desaparece (bifurcación de **silla-nodo**). En la segunda,
un par complejo cruza el eje imaginario y el equilibrio persiste, pero
se vuelve inestable (Andronov-Hopf) [DSN §6.1, p. 159].

¿Por qué no hay aquí una silla-nodo? Cada equilibrio corresponde a un
voltaje `v` en el que la corriente aplicada compensa exactamente la
corriente iónica estacionaria, con `w = ninf(v)`. Si representas esa
corriente en función de `v`, obtendrás la **curva I-V estacionaria**.
Con los parámetros de `hopf` es creciente en todo el dominio, por lo
que a cada valor de `iapp` le corresponde un único equilibrio. No hay
otro equilibrio con el que pueda unirse el estado de reposo. Solo
puede perder estabilidad [DSN §6.1, pp. 161-162, §6.1.3, p. 168].

```python
import numpy as np

def steady_current(model, v):
    """The ionic current at rest at voltage v (w = ninf(v))."""
    p = model.parameters
    minf = 0.5 * (1 + np.tanh((v - p["v1"]) / p["v2"]))
    ninf = 0.5 * (1 + np.tanh((v - p["v3"]) / p["v4"]))
    return (p["gl"] * (v - p["vl"]) + p["gk"] * ninf * (v - p["vk"])
            + p["gca"] * minf * (v - 1))

v = np.linspace(-0.6, 1.2, 1801)
(np.diff(steady_current(m, v)) > 0).all()    # True: one equilibrium for each iapp
```

En el siguiente paso localizaremos el punto de Hopf con precisión.

## 4. El diagrama de bifurcación en función de la corriente aplicada { #4-the-bifurcation-diagram-over-the-applied-current }

Devuelve el modelo al reposo y deja que AUTO siga el equilibrio mientras
aumenta `iapp`. En la ventana **Bifurcation**, **Par min** y **Par max**
definen el intervalo del parámetro en el diagrama.

1. Fija `iapp` en 0.1 y pulsa **Run** para que el estado se acerque al reposo.
2. Abre la ventana **Bifurcation**. Elige `iapp` como parámetro,
   fija **Par max** en 0.6 y pulsa **Follow steady states**.

```commands
set iapp=0.1
run
auto set parmax=0.6
auto steady iapp
```

El diagrama representa el voltaje del equilibrio en función de `iapp`.
La línea roja indica estabilidad y la negra discontinua, inestabilidad.
Las etiquetas naranjas señalan dos puntos especiales **HB**, en
`iapp` = 0.2625 y 0.4569. Por debajo del primero el equilibrio es estable,
entre ambos es inestable y por encima del segundo recupera la estabilidad
a un voltaje elevado. Cuando la neurona permanece a ese voltaje constante
y despolarizado, deja de disparar. Este fenómeno se llama bloqueo de
la excitación [DSN §6.2, fig. 6.19, p. 179].

```python
m.parameters["iapp"] = 0.1
m.run()
d = m.auto.equilibria("iapp", parmax=0.6)
d.special("HB")               # [<HB #2: ... iapp=0.262468 ...>, <HB #3: ...>]
hb = d.first("HB")
hb.value, hb.stable           # 0.2625, False (one pair of eigenvalues is on the axis)
hb.eigenvalues                # about +/- 0.435i: on the imaginary axis
```

El valor absoluto de la parte imaginaria, 0.435, da la frecuencia angular
de las oscilaciones que nacen en el punto de Hopf. Por tanto, su período
inicial es de aproximadamente 2 pi / 0.435 = 14.4 [DSN §6.1.3, p. 170].

## 5. Las oscilaciones que nacen en el punto de Hopf { #5-the-oscillations-born-at-the-hopf-point }

El punto de Hopf indica dónde nacen las oscilaciones. Para saber su
amplitud y estabilidad hay que seguir la rama periódica. Fija **Max steps**
en 55 (con los 2000 pasos del archivo, AUTO recorre la misma rama de ida
y vuelta y vuelve a etiquetar los mismos puntos). Selecciona el primer HB
de la tabla de puntos especiales o del gráfico y pulsa **Periodic orbits
from this Hopf point**. En la ventana de comandos usa la etiqueta que
aparece en la tabla.

```commands
auto set nmax=55
auto from 2 periodic
```

AUTO sigue el ciclo límite al cambiar `iapp`. El diagrama muestra ahora
el máximo y el mínimo de `v` en cada órbita. El verde indica una órbita
estable y el azul discontinuo, una inestable. Lee el diagrama desde
la izquierda.

- Los ciclos que parten del primer punto de Hopf son **inestables** y se
  dirigen hacia valores **menores** de `iapp`. La bifurcación de Hopf es,
  por tanto, **subcrítica**. Al aumentar `iapp`, el ciclo inestable se
  contrae hasta coincidir con el estado de reposo estable, que queda
  inestable [DSN §6.1.3, p. 169, §6.1.4, p. 174].
- En `iapp` = 0.2484 la rama cambia de dirección en un pliegue (LP).
  Allí el ciclo inestable se une al ciclo estable de picos grandes.
  Por debajo de ese valor ambos desaparecen. Es una bifurcación de
  **pliegue de ciclos límite** [DSN §6.2.3, pp. 181-182].
- El ciclo estable, que corresponde al tren de disparos, continúa hacia
  la derecha, pasa el segundo punto de Hopf y llega a un segundo pliegue
  en `iapp` = 0.4657. Allí se une a la rama de ciclos inestables que nace
  en el segundo punto de Hopf, también subcrítico.

Se distinguen así cinco intervalos de corriente.

| `iapp` | Comportamientos posibles de la neurona |
|---|---|
| Menor que 0.2484 | Solo reposo |
| De 0.2484 a 0.2625 | Reposo o disparos (biestabilidad) |
| De 0.2625 a 0.4569 | Solo disparos |
| De 0.4569 a 0.4657 | Disparos o voltaje elevado constante (biestabilidad) |
| Mayor que 0.4657 | Solo voltaje elevado constante |

Izhikevich señala que, en los modelos bidimensionales basados en
conductancias, un punto de Hopf subcrítico siempre va acompañado de
un segundo atractor que coexiste con el reposo [DSN §6.1.4, pp. 174-175].
Aquí ese atractor es el tren de disparos.

```python
orbits = m.auto.continue_from(hb, "periodic", nmax=55)
orbits.special("LP")          # the two folds: iapp = 0.2484 and 0.4657
m.auto.diagram.plot("V")      # the whole diagram, max and min of V
m.auto.diagram.to_pandas().tail()
```

**¿De qué tipo son los disparos?** Los disparos aparecen con amplitud
plena y una frecuencia apreciable. El período del ciclo es de unas 26
unidades en el primer pliegue y se mantiene aproximadamente entre 14 y
26 en todo el intervalo de disparo. Hodgkin clasificó las neuronas según
cómo empiezan a disparar. En la **clase 1**, al reducir la corriente se
puede hacer que la frecuencia de disparo sea tan baja como se quiera.
En la **clase 2** empieza con una frecuencia claramente distinta de cero y
varía poco [DSN §7.1.2, p. 218]. Izhikevich asocia la clase 2 con un
estado de reposo que pierde estabilidad en una bifurcación de Andronov-Hopf
subcrítica o supercrítica, o que desaparece en una silla-nodo alejada
de la órbita de disparo [DSN §7.1.3, p. 222]. Esta neurona es de clase 2.

**¿Dónde está el umbral?** En el primer intervalo de biestabilidad,
el ciclo inestable que rodea el reposo constituye el umbral. Tras un impulso
breve que deja el estado dentro del ciclo, la neurona vuelve al reposo.
Un impulso que lo sitúa fuera inicia el tren de disparos. El umbral es
una curva cerrada en el plano de fases. Por tanto, tanto un impulso que
reduzca el voltaje como uno que lo aumente pueden iniciar los disparos
[DSN §7.2.5, p. 241, §7.1.6, pp. 226-227]. Compruébalo con `iapp` = 0.255,
donde el estado de reposo está cerca de (v, w) = (-0.207, 0.201).

```commands
set iapp=0.255 total=300
click keep
click -0.24 0.2
click -0.1 0.2
click -0.35 0.2
```

La primera trayectoria vuelve al reposo en espiral tras unas cuantas
oscilaciones (allí los autovalores son -0.038 ± 0.44i). Amplía la zona del
reposo o mira la pestaña Time Series para observarlas. La segunda trayectoria
parte algo más arriba y la tercera más abajo. Ambas se acercan al lazo de
disparo. Cerca de un punto de Hopf supercrítico no hay un ciclo inestable
ni un umbral nítido de este tipo [DSN §7.2.5, p. 241].

```python
m.parameters["iapp"] = 0.255
m.set(total=300)

def fires(v0, w0=0.2):
    s = m.run(v=v0, w=w0)
    return s["v"][len(s.t) // 2:].max() > 0

[fires(v0) for v0 in (-0.24, -0.1, -0.35)]   # [False, True, True]
```

**La historia importa**. Si aumentas lentamente la corriente desde el
reposo, los disparos empiezan al llegar a 0.2625, donde el reposo pierde
estabilidad. En una simulación empiezan incluso algo después, pues el
sistema sigue un tiempo cerca del equilibrio que acaba de volverse
inestable. Es una pérdida de estabilidad retardada [DSN §6.1.4, p. 175].
Si reduces lentamente la corriente mientras la neurona dispara, los picos
persisten hasta 0.2484. Izhikevich clasifica esta transición descendente
por separado, como clase de disparo, y observa que puede diferir de la
clase de excitabilidad si la neurona es biestable [DSN §7.1.7, p. 228].
Aquí ambas corresponden a la clase 2. El ciclo todavía tiene un período
de unas 26 unidades al desaparecer en el pliegue. Usa **Workspace > Range**
(consulta [Análisis de bifurcaciones con AUTO](auto.md)) para contrastar el
diagrama con las simulaciones. Los puntos grises del barrido se sitúan en
las ramas estables.

`m.auto.reset()` (o `auto reset` en la aplicación) borra el diagrama.

## 6. Qué has descubierto { #6-what-you-found }

Con estos parámetros, el estado de reposo persiste y pierde estabilidad en
una bifurcación de Andronov-Hopf subcrítica, en `iapp` = 0.2625.
Al ser subcrítica, el tren de disparos ya existe por debajo de ese valor,
desde el pliegue de ciclos situado en 0.2484. Entre ambos valores la
neurona es biestable y un impulso adecuado puede hacer que empiece a
disparar. Los disparos aparecen con gran amplitud y frecuencia finita,
como corresponde a la clase 2. Para corrientes altas ocurre lo inverso.
El equilibrio recupera la estabilidad en el segundo punto de Hopf, 0.4569,
pero los disparos persisten hasta el segundo pliegue, 0.4657.

## 7. Otra forma de empezar a disparar { #7-the-other-way-to-start-firing }

Recupera los parámetros originales del archivo con el conjunto `snic`,
cuya corriente de potasio tiene un umbral alto. Parte del reposo en
`iapp` = 0.05 y sigue el equilibrio con AUTO.

```commands
use snic
set iapp=0.05 v=-0.4 w=0
eq
auto reset
auto set nmax=2000
auto steady iapp
```

Ahora el reposo es un **nodo estable**, por lo que la neurona es
integradora. El diagrama tiene forma de S. Entre `iapp` = -0.0207 y
0.0833 hay tres equilibrios, el reposo, una silla y un estado de voltaje
elevado. La curva I-V estacionaria ya no es monótona. En `iapp` = 0.0833
(un punto **LP**), el reposo se une a la silla y ambos desaparecen en una
bifurcación de silla-nodo [DSN §6.1.1, p. 162]. Por debajo de ese valor,
el umbral es la variedad estable de la silla, la curva de puntos cuyas
trayectorias se acercan a ella [DSN §7.2.5, p. 240].

```python
m2 = xs.load("lecar.ode")     # the file's own values: the set snic
m2.parameters["iapp"] = 0.05
rest2 = m2.equilibrium({"v": -0.4, "w": 0.0}, set_initial=True)
rest2.kind                    # 'stable node'

d2 = m2.auto.equilibria("iapp", parmax=0.6)
[(p.type, round(p.value, 4)) for p in d2.special()]
# [('LP', 0.0833), ('LP', -0.0207), ('HB', 0.2038)]
(np.diff(steady_current(m2, v)) > 0).all()   # False: the I-V curve has an N shape
```

En este caso la silla-nodo aparece en el lazo de disparo. Por debajo
de 0.0833 el reposo y la silla se encuentran sobre una curva cerrada
formada por las trayectorias que los unen. Cuando se fusionan, esa curva
se convierte en el ciclo límite, con período infinito justo en la
bifurcación. Es una **silla-nodo sobre un círculo invariante** (SNIC)
[DSN §6.1.2, pp. 164-165]. Justo por encima, el sistema avanza muy
lentamente por la zona donde estaban los equilibrios, de modo que el
período es largo y la frecuencia de disparo parte de cero y crece como
la raíz cuadrada de la distancia a la bifurcación [DSN §6.2.1, p. 180].
Es la clase 1 [DSN §7.1.3, p. 222]. Mide el período mediante simulaciones.

```python
def period(sol):
    t, x = sol.t, sol["v"]
    up = t[1:][(x[:-1] < 0) & (x[1:] >= 0)]     # upward crossings of v = 0
    return np.diff(up)[-3:].mean()

sn = d2.first("LP")
m2.set(total=2000)
above = np.array([0.0005, 0.001, 0.002, 0.005, 0.01])
periods = m2.sweep("iapp", sn.value + above, measure=period)
periods                       # about 77, 56, 41, 27, 20
periods * np.sqrt(above)      # about 1.7 to 2.0: period ~ 1/sqrt(distance)
```

En la aplicación, selecciona el punto HB en 0.2038 (etiqueta 4) y pulsa
**Periodic orbits from this Hopf point**.

```commands
auto from 4 periodic
```

La rama que parte del punto de Hopf es inestable (también es subcrítico).
Cambia de dirección en un pliegue cerca de 0.2420 y regresa como una
rama de disparos estables hasta 0.0833. El período llega a miles de
unidades. AUTO se detiene allí con la etiqueta MX porque la órbita
se ha convertido en un lazo que pasa por la silla-nodo y la continuación
no puede proseguir.

Otro conjunto muestra una ruta distinta hacia la clase 2.
[use hom](cmd:use hom) acelera la corriente de potasio (`phi` = 1.15
en vez de 0.333). Los equilibrios no se desplazan porque `phi` solo
reescala `w'`. El reposo desaparece en la misma silla-nodo, 0.0833.
Sin embargo, el lazo de disparo ya no pasa por ella. Para `iapp` = 0.084
la neurona dispara con un período de unas 4.6 unidades, frente a unas
64 con los valores originales. Es una **silla-nodo fuera del círculo
invariante**. Izhikevich muestra el mismo cambio en su modelo al modificar
solo la constante de tiempo de la corriente de potasio [DSN §6.1.2,
p. 165, fig. 6.7, p. 166]. Con este conjunto, los disparos solo persisten
hasta aproximadamente 0.0846. Por encima de ese valor el voltaje se
estabiliza en un nivel alto.

```python
m2.apply_set("hom")
period(m2.run(iapp=0.084))    # about 4.6: the rate does not start from zero
```

La respuesta a la pregunta del título depende, por tanto, de la neurona.
Una neurona dispara cuando el reposo desaparece o pierde estabilidad.
El tipo de bifurcación determina cómo dispara [DSN cap. 7, p. 215].

## Para continuar { #where-to-go-next }

- Sigue un punto de Hopf en dos parámetros. Elige un **2nd param.**
  en la ventana Bifurcation y la acción de dos parámetros del punto HB.
  En Python usa `m.auto.continue_from(hb, "two-parameter", second="gca")`.
- Guarda toda la sesión con **File > Save session as Python script**.
  El script la reproduce número por número.
- La [práctica de neurociencia](../neurociencia.md) desarrolla los ejemplos
  de la membrana pasiva, la neurona theta y el modelo de FitzHugh-Nagumo
  con el mismo libro.
- El capítulo 7 de [DSN] profundiza en las diferencias entre neuronas
  integradoras y resonadoras. El capítulo 9 estudia los disparos en ráfagas.

## Referencias { #references }

- [DSN] Izhikevich, E. M. (2007). Dynamical Systems in Neuroscience: The
  Geometry of Excitability and Bursting. Cambridge, MA: MIT Press.
  ISBN 978-0-262-09043-8. El autor ofrece el libro en PDF en su sitio web
  (izhikevich.org).
