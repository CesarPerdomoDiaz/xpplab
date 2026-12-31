# Neurociencia. De la membrana pasiva a la neurona que dispara

Una neurona en reposo se encuentra en un equilibrio. Si se le inyecta suficiente
corriente, puede empezar a generar potenciales de acción uno tras otro.
¿Cuándo pierde estabilidad el estado de reposo y qué determina la frecuencia
inicial de disparo?
Siguiendo a Izhikevich en *Dynamical Systems in Neuroscience* [DSN], vamos a
examinar tres modelos.

1. La **membrana pasiva** tiene un solo equilibrio [DSN §2.1].
2. La **neurona theta** puede empezar a disparar con una frecuencia arbitrariamente baja [DSN §3.3, §6.1.2].
3. El modelo de **FitzHugh y Nagumo** describe la excitabilidad, una bifurcación de Hopf y las oscilaciones de relajación con dos variables [DSN §4.2.6, §6.3.4].

Guarda cada bloque de modelo en un archivo con el nombre que figura en su
primera línea. Ejecuta los bloques de Python en orden, en la misma sesión y desde
la carpeta de los modelos. Las referencias al final dan los datos bibliográficos.
El [tutorial de Morris y Lecar](../../manual/neuron-tutorial.md) aplica este
análisis a un modelo con conductancias iónicas.

## La neurona como sistema dinámico

**Balance de corrientes.** Un segmento de membrana se comporta como un condensador
en paralelo con conductancias iónicas. Según la ley de Kirchhoff, la corriente
capacitiva $C\dot V$ es la corriente inyectada menos la suma de las corrientes
iónicas [DSN §2.1.3, ec. (2.3)]. Cuando las conductancias dependen del voltaje y
de variables de apertura de los canales, el estado es un vector $x$ que satisface
$\dot x=f(x)$. En un equilibrio $f(x^*)=0$. En reposo, las corrientes entrantes y
salientes se compensan [DSN §2.1.4].

**Estabilidad y plano de fases.** Cerca del equilibrio, la perturbación
$u=x-x^*$ satisface aproximadamente $\dot u=Ju$, donde $J$ es la matriz jacobiana
de $f$ en $x^*$. Si todos los autovalores tienen parte real negativa, el
equilibrio es estable. Basta uno con parte real positiva para hacerlo inestable.
En el plano, la traza y el determinante permiten distinguir nodos, focos y
puntos de silla [DSN §4.2.2–4.2.5]. Las *nulclinas* son las curvas donde se
anula una de las dos derivadas. Sus intersecciones son los equilibrios
[DSN §4.1.1].

**Bifurcaciones del reposo.** Al aumentar la corriente, un equilibrio estable
puede unirse a uno inestable y desaparecer en una bifurcación de
*silla-nodo* o *pliegue*. En ese punto se anula un autovalor real [DSN §3.3.4].
También puede cruzar el eje imaginario un par de autovalores complejos
conjugados. En esa bifurcación de *Andronov-Hopf*, que puede ser supercrítica o
subcrítica, nace o desaparece una pequeña órbita periódica [DSN §6.1.3–6.1.4].
Si la bifurcación de silla-nodo se produce sobre un círculo invariante (SNIC),
el período de la órbita de disparo puede ser arbitrariamente largo [DSN §6.1.2].

**Clases de Hodgkin.** Al aplicar una corriente constante, una neurona de clase 1
puede empezar a disparar a una frecuencia arbitrariamente baja. En la clase 2
hay una frecuencia mínima de disparo mayor que cero [DSN §7.1.2]. Izhikevich
relaciona la clase 1 con la SNIC y la clase 2 con una bifurcación de silla-nodo
fuera del círculo invariante o con una bifurcación de Hopf [DSN §7.1.3, p. 222].
Estas clases también se denominan tipos I y II.

**Umbrales de disparo.** Cerca de una bifurcación de silla-nodo, la variedad estable de la
silla puede separar las condiciones iniciales que producen un disparo de las
que vuelven directamente al reposo [DSN §7.2.5, p. 240]. Cerca de una
bifurcación de Hopf subcrítica, un ciclo inestable puede cumplir esa función. En el ejemplo de
FitzHugh y Nagumo la respuesta crece de forma continua, aunque muy abrupta.
FitzHugh lo llamó *cuasiumbral*. Una trayectoria *canard* sigue durante un
tramo la rama intermedia inestable de la nulclina cúbica [DSN §7.2.5, p. 241].

## 1. La membrana pasiva

Una membrana sin canales dependientes del voltaje tiene una conductancia de fuga.
Si $v$ se mide respecto al potencial de reposo, satisface

$$
\tau \frac{dv}{dt}=-v+RI .
$$

$R$ es la resistencia de entrada y $\tau=CR$ la **constante de tiempo** de la
membrana [DSN §2.1.4].

```ode
# leak.ode
v' = (-v + R*I)/tau
par tau=10, R=1, I=5
init v=0
@ total=50, dt=0.01
done
```

Para $v(0)=0$, la solución exacta es $v(t)=RI(1-e^{-t/\tau})$. El único
equilibrio es $v^*=RI$ y su autovalor es $-1/\tau$. Con $R,C>0$ es estable.
Una resistencia mayor da una respuesta final mayor a la misma corriente.
Al cabo de una constante de tiempo se ha recorrido aproximadamente el 63 %
del cambio total. Una membrana pasiva filtra la entrada y carece del mecanismo
regenerativo que genera un potencial de acción. El modelo de integración
y disparo con fuga añade un reinicio a esa ecuación [DSN §3.3.8, p. 80].

```python
import numpy as np
import xpplab as xs

leak = xs.load("leak.ode")
sol = leak.run()
exact = 5 * (1 - np.exp(-sol.t / 10))
err = abs(sol["v"] - exact).max()      # about 1e-7: the integrator is accurate

eq = leak.equilibrium()
eq.kind, eq.eigenvalues                # 'stable node', [-0.1]
```

Abre el archivo en la aplicación, pulsa **Run** y mueve el control de `tau`.
Al aumentar $\tau$ se tarda más en llegar al mismo valor final.

### Ejercicios de la membrana pasiva

1. Deduce cuánto se tarda en alcanzar el 95 % del voltaje final tras un escalón de corriente. Comprueba el tiempo en la simulación.
2. Sustituye la corriente constante por `I*sin(2*pi*f*t)` en `v' = (-v + R*I*sin(2*pi*f*t))/tau`. ¿Cómo depende la amplitud de $v$ de la frecuencia $f$? Usa `leak.sweep` con `f` entre 0.001 y 0.5.

### Soluciones de la membrana pasiva

1. De $1-e^{-t/\tau}=0.95$ se obtiene $t=\tau\ln 20=29.96$, unas tres constantes de tiempo. `sol.t[np.argmax(sol["v"] >= 0.95 * 5)]` da 29.96 con la resolución del paso de integración.
2. La amplitud en régimen permanente es $RI/\sqrt{1+(2\pi f\tau)^2}$. La membrana es un filtro paso bajo. Para $f\ll 1/(2\pi\tau)$, con frecuencia de corte cercana a 0.016, la amplitud es aproximadamente $RI$. Por encima del corte acaba decreciendo como $1/f$. Declara `f` como parámetro del modelo y usa `leak.sweep("f", freqs, measure=lambda s: s["v"][len(s.t)//2:].max())` con `total=500`. Para las frecuencias más bajas, alarga la integración hasta observar varios períodos completos.

## 2. La neurona theta y el inicio lento del disparo

Cerca de una bifurcación de silla-nodo, la forma normal unidimensional es
$\dot V=I+V^2$ [DSN §3.3.4, p. 75]. Para $I<0$ hay un estado de reposo en
$V=-\sqrt{|I|}$ y un umbral en $V=+\sqrt{|I|}$. Para $I>0$, el voltaje
diverge en tiempo finito, lo que representa el ascenso de un potencial de acción.
Reiniciar $V$ tras cada disparo da el modelo cuadrático de integración y disparo
[DSN §3.3.8]. El cambio $V=\tan(\theta/2)$ transforma la recta real, incluido
el infinito, en un círculo. Así se obtiene la neurona theta de Ermentrout y
Kopell [DSN cap. 8, ejercicio 7 y solución en p. 462].

$$
\dot\theta=(1-\cos\theta)+(1+\cos\theta)I .
$$

Cada paso por $\pi$ módulo $2\pi$ representa un disparo. Izhikevich presenta
esta ecuación como modelo canónico de excitabilidad de clase 1 [DSN p. 469].

```ode
# theta.ode
th' = (1-cos(th)) + (1+cos(th))*I
par I=-0.2
init th=-1
@ total=200, dt=0.01, bound=100000
done
```

Conserva la opción `bound`. El límite habitual de XPPAUT es $[-100,100]$ y
el ángulo sin envolver sigue creciendo al disparar repetidamente.

**Para $I<0$**, el lado derecho se anula en los dos ángulos que cumplen
$\cos\theta=(1+I)/(1-I)$. El nodo estable representa el reposo y el nodo
inestable, el umbral. Una perturbación que sobrepasa el umbral da una vuelta
al círculo.

**En $I=0$**, ambos equilibrios se unen en $\theta=0$. El círculo invariante
convierte el encuentro en una SNIC [DSN §6.1.2].

**Para $I>0$**, $\theta$ recorre el círculo con período exacto $\pi/\sqrt I$.
Por tanto, la frecuencia de disparo es

$$
f(I)=\frac{\sqrt I}{\pi}.
$$

La frecuencia parte de cero con pendiente infinita. La trayectoria pasa gran
parte del período cerca de $\theta=0$, donde el flujo sigue siendo muy lento
tras la desaparición de los equilibrios [DSN §3.3.5, p. 75].

```python
th = xs.load("theta.ode")

# below threshold: rest state and threshold
th.parameters["I"] = -0.2
rest = th.equilibrium({"th": -1.0})
thr = th.equilibrium({"th": 1.0})
rest.kind, thr.kind                    # 'stable node', 'unstable node'
rest["th"], thr["th"]                  # -0.8411, +0.8411 (cos = 2/3)

# above threshold: count turns of theta per unit time
th.set(total=200)
currents = [0.05, 0.1, 0.25, 0.5, 1.0, 2.0]
rates = th.sweep("I", currents,
                 measure=lambda s: (s["th"][-1] - s["th"][0]) / (2 * np.pi * 200))
exact_rates = np.sqrt(currents) / np.pi
```

En `rates` se obtiene 0.3183 para $I=1$. Para $I=0.05$, la ventana solo
contiene unas pocas vueltas y la última queda incompleta. La frecuencia estimada es 0.0706,
mientras que la fórmula exacta da aproximadamente 0.0712. Representa la
frecuencia en función de $I$ y luego de $\sqrt I$. En la segunda gráfica,
los valores teóricos se alinean en una recta. Esta dependencia con la raíz
cuadrada aparece cerca de una SNIC [DSN §6.1.2, p. 168].

Sigue con AUTO el equilibrio de reposo al aumentar $I$. El punto límite (LP)
se encuentra en $I=0$.

```python
th.parameters["I"] = -0.5
th.initial_conditions["th"] = -1.0
th.equilibrium(set_initial=True)
d = th.auto.equilibria("I", parmin=-1, parmax=0.5)
d.special("LP")                        # the saddle-node, at I = 0
```

### Ejercicios de la neurona theta

1. Deduce $\cos\theta^*=(1+I)/(1-I)$ para $I<0$ y comprueba el ángulo 0.8411 con $I=-0.2$.
2. Calcula el período para $I=0.001$ y compáralo con $\pi/\sqrt I$.
3. Con $I=-0.2$, compara la evolución desde `th = 0.8` y desde `th = 0.9`.

### Soluciones de la neurona theta

1. En un equilibrio $1-\cos\theta^*+I(1+\cos\theta^*)=0$, de donde $(I-1)\cos\theta^*=-(1+I)$. Con $I=-0.2$ se obtiene $\cos\theta^*=2/3$. Los ángulos son $\pm\arccos(2/3)$, aproximadamente $-0.8411$ en el reposo estable y $+0.8411$ en el umbral inestable.
2. El período es $\pi/\sqrt{0.001}$, unas 99.3 unidades de tiempo. Para `total=1000` se observan unas diez vueltas y `th[-1] / (2*np.pi)` vale aproximadamente 10.00 si `th` designa la serie de ángulos iniciada en cero.
3. Desde 0.8 la trayectoria retrocede hasta $-0.8411$. Desde 0.9 da una vuelta completa y se acerca al mismo punto del círculo con ángulo acumulado $-0.8411+2\pi=5.4421$. En este modelo unidimensional el equilibrio inestable es el umbral.

## 3. FitzHugh y Nagumo. Excitabilidad y bifurcación de Hopf

El modelo reduce el mecanismo de disparo de los modelos de Hodgkin y Huxley
a dos variables. El voltaje rápido $v$ tiene una nulclina cúbica. La variable
lenta $w$ representa la activación de una corriente saliente [DSN §4.2.6,
p. 106].

```ode
# fhn.ode
v' = v - v^3/3 - w + I
w' = eps*(v + a - b*w)
par I=0, a=0.7, b=0.8, eps=0.08
init v=-1.2, w=-0.6
@ total=200, dt=0.1, xp=v, yp=w, xlo=-2.5, xhi=2.5, ylo=-1.5, yhi=2
done
```

**Nulclinas.** La nulclina de $v$ es $w=v-v^3/3+I$. Al recorrerla de
izquierda a derecha, desciende hasta $v=-1$, asciende hasta $v=1$ y vuelve
a descender. Su pendiente es $1-v^2$. La de $w$ es la recta $w=(v+a)/b$.
Aumentar $I$ desplaza la cúbica hacia arriba. Observa su intersección en el
plano de fases o con `m.phase_plane("v", "w")`.

**Régimen excitable.** Para $I=0$, la recta corta la rama izquierda en
$v^*=-1.1994$, $w^*=-0.6243$. Los autovalores $-0.251\pm0.213i$
corresponden a un foco estable. Desplaza $v$ a $-0.4$ manteniendo $w$ en
su valor de reposo. El voltaje salta hasta cerca de $v=1.8$ en la rama
derecha y regresa tras un único disparo. Con un desplazamiento hasta $-0.8$
vuelve directamente al reposo.

```python
fhn = xs.load("fhn.ode")
eq = fhn.equilibrium()
eq.kind, eq.eigenvalues, eq["v"]       # 'stable focus', -0.25 ± 0.21i, -1.1994

fhn.set(total=150)
small = fhn.run(v=-0.8, w=eq["w"])     # returns to rest
big = fhn.run(v=-0.4, w=eq["w"])       # one spike
small["v"].max(), big["v"].max()       # -0.8 (no spike), 1.77 (a spike)
```

Aquí no hay una silla cuya variedad estable defina un umbral. Entre las dos
perturbaciones, el máximo de la respuesta crece de forma continua en un
intervalo muy estrecho. El ejercicio 2 explora este cuasiumbral [DSN §7.2.5,
p. 241].

**Inicio del disparo.** Al elevar $I$, el equilibrio se acerca al pliegue
izquierdo de la cúbica. La traza del jacobiano,
$1-(v^*)^2-\varepsilon b$, se anula un poco a la derecha del pliegue
$v^*=-1$, cuando $|v^*|=\sqrt{1-\varepsilon b}=0.9675$. La variable lenta
desplaza el punto de Hopf en una cantidad de orden $\varepsilon$
[DSN §4.2.6, p. 107 y §6.3.4, p. 199]. El primer Hopf ocurre cerca de
$I=0.3313$, donde el equilibrio pierde la estabilidad. La recupera en la
rama derecha en $I=1.4187$. Entre ambos puntos la neurona oscila. La
frecuencia al inicio es finita, como corresponde a la clase 2.

```python
fhn.parameters["I"] = 0
d = fhn.auto.equilibria("I", parmax=2)
hb = d.special("HB")
[round(p.value, 4) for p in hb]        # [0.3313, 1.4187]
hb[0].stable, hb[1].stable             # False, True: the flag is for the point itself

# simulate on both sides of the first Hopf point
fhn.set(total=400)
def late_range(I):
    s = fhn.run(I=I)
    v = s["v"][len(s.t) // 2:]
    return v.max() - v.min()
late_range(0.30), late_range(0.35)     # about 0.005 (rest) and 3.8 (spiking)

# the periodic orbits that leave the first Hopf point
orbits = fhn.auto.continue_from(hb[0], "periodic")
orbits.special("LP")[0].value          # 0.3241: the cycles turn back at a fold
```

El primer Hopf es **subcrítico**. Los ciclos pequeños e inestables salen
hacia valores menores de $I$ y se encuentran con los ciclos estables de gran
amplitud en un pliegue de órbitas periódicas cerca de $I=0.3241$
[DSN §6.1.4, §6.2.3]. Entre 0.3241 y 0.3313 coexisten un reposo estable
y un ciclo de disparo estable. Izhikevich analiza esta coexistencia en modelos
de conductancias de dos dimensiones [DSN §6.1.4, pp. 174–175].

Desde los valores iniciales del archivo, el rango de $v$ observado en la
segunda mitad de la simulación es 0.11 para $I=0.32$ y 3.7 para $I=0.33$.
Los ciclos nacidos cerca del pliegue pueden seguir durante un tramo la rama
intermedia inestable. Estos ciclos *canard* ocupan un intervalo de parámetros
exponencialmente estrecho y la amplitud parece saltar en la simulación. Es
la **explosión canard** [DSN §6.3.4, pp. 198–199].

**Oscilaciones de relajación.** Ralentiza la recuperación con `eps = 0.01`.
El voltaje pasa gran parte del tiempo cerca de las ramas exteriores y salta
rápidamente entre ellas. La señal presenta mesetas largas y transiciones
bruscas [DSN §4.1.4, p. 98]. Al reducir `eps`, el período crece porque el
tiempo de recorrido lento es del orden de $1/\varepsilon$.

```python
fhn.parameters["I"] = 0.5
fhn.set(total=2000)
periods = {}
for eps in (0.08, 0.04, 0.02, 0.01):
    s = fhn.run(eps=eps)
    t, v = s.t, s["v"]
    up = t[1:][(v[:-1] < 0) & (v[1:] >= 0)]
    periods[eps] = np.diff(up)[-3:].mean()
# periods: about 39.5, 68, 122 and 227 for eps = 0.08, 0.04, 0.02, 0.01
```

### Ejercicios de FitzHugh y Nagumo

1. Calcula el jacobiano en $(v^*,w^*)$, su traza y su determinante. Deduce la corriente del primer Hopf y compárala con 0.3313 de AUTO.
2. Para $I=0$, parte de $w$ en reposo, varía $v_0$ entre $-0.8$ y $-0.5$ y mide el máximo de $v$.
3. Con $I=0.5$, añade un pulso de corriente sustituyendo `I` en la ecuación de `v'` por `(I + 2*heav(t-100)*heav(110-t))`. ¿Qué ocurre con el tren de disparos?
4. Abre `fhn.ode`, pulsa **Nullclines** y arrastra el control `I`. ¿Con qué corriente pasa la intersección por el pliegue de la cúbica? Compárala con la corriente del primer Hopf.

### Soluciones de FitzHugh y Nagumo

1. El jacobiano es $J=\begin{pmatrix}1-(v^*)^2&-1\\\varepsilon&-\varepsilon b\end{pmatrix}$. La traza es $1-(v^*)^2-\varepsilon b$ y el determinante es $\varepsilon(1-b(1-(v^*)^2))$. Al anular la traza resulta $(v^*)^2=1-\varepsilon b=0.936$. En la rama izquierda, $v^*=-0.9675$. La intersección de las nulclinas exige $I=(v^*+a)/b-v^*+(v^*)^3/3=0.3313$.
2. Ejecuta `fhn.run(v=v0, w=eq["w"])` y lee el máximo de $v$. Es aproximadamente $-0.67$ para $v_0=-0.7$ y $1.71$ para $v_0=-0.6$. La bisección da máximos intermedios en un intervalo estrecho. El valor observado del umbral depende del criterio elegido para contar un disparo.
3. El pulso aparta la trayectoria del ciclo. El tren de disparos vuelve a él con un desplazamiento temporal que depende de la fase de llegada del pulso. La curva de respuesta de fase describe esa dependencia [DSN cap. 10].
4. El pliegue izquierdo es un mínimo de la cúbica en $v=-1$. La intersección llega allí con $I=(-1+0.7)/0.8+1-1/3=0.2917$. En ese punto la traza aún es negativa. Se anula a $I=0.3313$, cuando $(v^*)^2$ ha disminuido hasta $1-\varepsilon b$.

## Ampliación · Cómo generan un ritmo dos poblaciones

La interacción de dos poblaciones puede producir un ritmo. En este
[modelo de tipo Wilson y Cowan](https://pmc.ncbi.nlm.nih.gov/articles/PMC6682846/),
las tasas adimensionales $u$ y $v$ representan la actividad excitadora e
inhibidora. Al subir $u$ se activan los dos grupos. El aumento posterior
de $v$ frena a ambos y permite que se repita el ciclo. Los coeficientes
se han elegido para que puedas comprobar el cálculo a mano.

1. [Simula las dos poblaciones](laboratorio.md?lesson=wilson-cowan).
   Mantén `bias` en cero. Con `drive = 0.08`, descarga el CSV y examina
   las últimas 50 unidades de tiempo. La tasa excitadora oscila entre 0,148 y 0,459
   aproximadamente. Mide el intervalo entre dos cruces **ascendentes**
   consecutivos de $u=0.25$. El periodo ronda las 7,41 unidades de tiempo.
2. Cambia `drive` a `-0.08` y vuelve a simular. Las oscilaciones se
   amortiguan y el punto final se acerca a $(0.22137,0.21694)$.
   Fija el tiempo final en 100 y compara los puntos finales para pasos
   de 0,03125 y 0,015625. Ambas simulaciones caben en el límite de 8000 pasos.
   Una espiral amortiguada puede parecer periódica si la observas poco tiempo.
3. Predice el periodo al comenzar la oscilación. Cada tasa tiende a una
   función sigmoide $S(z)=1/(1+3e^{-z})$ de sus entradas ponderadas.
   Con `drive` y `bias` nulos, ambas entradas se anulan en $u=v=1/4$.
   La pendiente $S'(0)=3/16$ da las filas $(5/4,-3/2)$ y $(3/2,-5/4)$
   del jacobiano. La traza es cero y el determinante vale $11/16$.
   El periodo para amplitudes pequeñas es $8\pi/\sqrt{11}$, unas 7,58
   unidades de tiempo. ¿Por qué difiere del que has medido? Has medido
   una oscilación de amplitud finita a cierta distancia del punto de Hopf.

### ¿Dónde deja de cambiar cada población?

[Muestra las dos nulclinas](laboratorio.md?lesson=wilson-nullclines).
En la línea continua, la tasa excitadora permanece constante en ese
instante y el movimiento es vertical. En la línea con rombos, la tasa
inhibidora permanece constante y el movimiento es horizontal. En un
cero común, ambas tasas son estacionarias.

Invierte la sigmoide mediante $L(q)=\log(3q/(1-q))$ para $0<q<1$.
Llama $d$ a `drive` y $b$ a `bias`. Así puedes comprobar cada nulclina
sin recurrir a un cálculo numérico de contornos.

$$
\begin{aligned}
u'=0 &\quad\Rightarrow\quad v=\tfrac14+\frac{12(u-1/4)+d-L(u)}{8},\\
v'=0 &\quad\Rightarrow\quad u=\tfrac14+\frac{(4/3)(v-1/4)-b+L(v)}{8}.
\end{aligned}
$$

Con $b=0$, prueba primero $d=0.08$ y después $d=0$. La primera curva
baja 0,01 y la segunda queda fija. Con entrada nula sustituye
$u=v=1/4$ para comprobar el cruce. Compara las mallas **31 × 31** y
**95 × 95** con el **CSV de nulclinas**. Comprueba la derivada a lo
largo de cada segmento. Las líneas dibujadas aproximan una curva
continua y sus intersecciones pueden cambiar al variar la malla.

Con `drive` y `bias` nulos, enfoca la gráfica, pulsa **Inicio** y
después cuatro veces **Izquierda** y cuatro veces **Abajo** para
seleccionar $(1/4,1/4)$. Pulsa **Comprobar equilibrio** y abre
**Evidencia numérica**. El espectro original de Newton puede indicar
una parte real ligeramente positiva incluso con residuo nulo. La parte
real exacta es cero. Compárala con el espectro comprobado y la banda
de neutralidad. En este valor del parámetro, la linealización por sí
sola no determina la estabilidad no lineal.

[Descarga el modelo para el navegador](../files/wilson-cowan-browser.ode){ download="wilson-cowan-browser.ode" }

Los enlaces siguientes llevan al mapa de estímulo y sesgo, al modelo de
escritorio con ajustes de AUTO y al cuaderno que reproduce la figura.

<!-- xpplab-study -->

Los dos modelos usan la misma función de respuesta. El archivo para el
navegador la escribe dentro de cada ecuación y guarda 6401 muestras
desde 0 hasta 200 a intervalos de 0,03125. Ábrelo como modelo local y
pulsa **Aplicar ajustes del archivo** para repetir el primer experimento.
El archivo de escritorio llega a 120 con 12 000 pasos de 0,01. Esa cifra
supera el límite del navegador.

[Continuar equilibrios de Wilson y Cowan](bifurcaciones.md?lesson=wilson_cowan)
en el navegador. En HB compara el periodo lineal con tu predicción.
Continúa las órbitas periódicas y mide cuánto disminuye una perturbación
transversal pequeña en un ciclo.

En la aplicación de escritorio, inicia la rama de equilibrios con
`drive = -0.08` y aumenta este parámetro en [AUTO](../../manual/auto.md).
Compara la primera etiqueta HB con tu predicción.

## Para continuar

El [tutorial de Morris y Lecar](../../manual/neuron-tutorial.md) estudia un modelo
de conductancias, su Hopf y la biestabilidad. Prueba los archivos `ml1.ode`,
`hhred.ode` e `iaf.ode` de la aplicación para comparar los mecanismos de disparo.
La [guía de AUTO](../../manual/auto.md) explica cómo leer un diagrama y continuar
sus puntos especiales en dos parámetros. El oscilador de Van der Pol comparte
la no linealidad cúbica del modelo de FitzHugh y Nagumo [DSN §4.1.4].

## Referencias

- **[DSN]** Izhikevich, E. M. (2007). *Dynamical Systems in Neuroscience: The Geometry of Excitability and Bursting*. MIT Press. ISBN 978-0-262-09043-8. El autor ofrece el libro en izhikevich.org. Los capítulos 9 y 10 tratan las ráfagas y la sincronización.
- Ermentrout, G. B. y Terman, D. H. (2010). *Mathematical Foundations of Neuroscience*. Interdisciplinary Applied Mathematics 35, Springer. ISBN 978-0-387-87707-5.
- Sanz Recio, F. J. y Sánchez Arriaga, G. (2019). *Mecánica analítica: lagrangiana, hamiltoniana y sistemas dinámicos*. McGraw-Hill/Interamericana de España. ISBN 978-84-486-1539-0.
