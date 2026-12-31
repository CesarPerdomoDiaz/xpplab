# Análisis de datos { #data-analysis }

La ventana **Analysis** (botón *Analysis* de la barra de herramientas o
*Run > Analyse the run*) reúne las herramientas de *Numerics > stocHastic*
y *Numerics > Averaging* de XPPAUT. Las herramientas de Fourier, histogramas
y correlación analizan la **última simulación** con el código de XPPAUT.
El cálculo del [espectro completo de Lyapunov](../reference/lyap_spectrum.md)
parte de las condiciones iniciales actuales. Elige una herramienta a la
izquierda, ajusta sus opciones y pulsa **Compute**. El resultado se dibuja
a la derecha. Arrastra para desplazar la vista, gira la rueda del ratón
para ampliar o reducir la escala y haz clic con el botón derecho en el
gráfico para ver más opciones.

Cada herramienta cuenta con un comando y una página de referencia con
ajustes, ejemplos resueltos y soluciones a posibles problemas. Para abrirla,
pulsa el **?** junto al botón *Compute* de la herramienta o escribe
`doc NAME`. Este capítulo te ayudará a elegir la herramienta adecuada
para cada pregunta. Las últimas, dedicadas al diseño de control, trabajan
en un equilibrio y no requieren una simulación previa.

## ¿Qué frecuencias contiene la señal? Espectros { #what-is-in-the-signal-spectra }

**Spectrum** estima la densidad espectral de potencia mediante el método
de Welch y compara dos columnas con el espectro cruzado o la coherencia.
**Fourier series** interpreta la simulación entera como un período.
Las frecuencias se expresan en ciclos por unidad de tiempo del modelo.
Si la unidad de tiempo es el milisegundo, una neurona que dispara cada
18 ms presenta un pico cerca de 0.055 ciclos por milisegundo y otros en
sus armónicos.

Consulta [spectrum](../reference/spectrum.md), [fourier](../reference/fourier.md)
y [power](../reference/power.md).

## ¿Dónde pasa más tiempo la trayectoria? Histogramas y correlaciones { #where-the-run-spends-its-time-histograms-and-correlations }

**Histogram** cuenta los puntos de una columna que caen en cada intervalo.
Puedes limitar el recuento a los que cumplan una condición.
**2-D histogram** hace lo mismo para dos columnas. **Correlation** calcula
la autocorrelación de una columna o la correlación cruzada entre dos.
En una oscilación, el primer pico de la autocorrelación después de cero
indica el período.

Consulta [hist](../reference/hist.md), [hist2d](../reference/hist2d.md) y
[xcorr](../reference/xcorr.md).

## ¿Hay caos? Estadística y exponente de Lyapunov { #is-it-chaotic-statistics-and-the-liapunov-exponent }

**Statistics** muestra la media y la desviación estándar de una columna,
así como una estimación del mayor exponente de Lyapunov. En un flujo
continuo, este exponente es negativo en un equilibrio con estabilidad
exponencial, nulo en un ciclo límite estable y positivo en un atractor
caótico (alrededor de 0.9 para el de Lorenz). Una estimación positiva en
un intervalo finito no demuestra por sí sola que haya caos. Usa una
simulación larga y descarta el transitorio. XPP Lab
calcula el exponente durante una segunda integración en doble precisión.
En simulaciones largas, la estimación de XPPAUT a partir de los datos
almacenados en precisión simple puede fallar. En el sistema de Lorenz
hasta t = 1000 se obtiene 7.6 en lugar de 0.9.

Consulta [mean](../reference/mean.md).

## ¿Cómo afecta un impulso al ritmo? Curvas de respuesta de fase { #how-a-kick-shifts-a-rhythm-phase-response-curves }

**Phase response** trabaja con modelos que tienen un ciclo límite estable.
Automatiza los pasos que los usuarios de XPPAUT realizan a mano antes
de *Averaging > New adjoint*. Primero deja que la trayectoria se acerque al
ciclo, luego mide su período, integra exactamente un período y calcula
la solución adjunta de XPPAUT a lo largo del ciclo. Cada columna contiene
la curva de respuesta de fase a pequeños impulsos en esa variable.

[Abre Morris-Lecar](example:lecar.ode), escribe `use snic` y
`set iapp=0.09` y [calcula la respuesta de fase](cmd:prc).
Cerca de esta bifurcación de silla-nodo cada impulso adelanta el disparo
de la neurona (curva de tipo I). Con `use hopf` y `set iapp=0.26`, los
impulsos al principio del ciclo retrasan el disparo (tipo II).

Consulta [prc](../reference/prc.md).

## ¿Se sincronizarán dos osciladores? La función H { #will-two-oscillators-lock-the-h-function }

**H function** calcula la función de interacción H(φ) de dos copias
del oscilador débilmente acopladas a partir del acoplamiento y la
solución adjunta. En un par simétrico, los estados estables con diferencia
de fase constante corresponden a los ceros de *Hodd* con pendiente positiva.
Para un acoplamiento por uniones comunicantes a través de V, escribe
`V'-V` para V y `0` para las demás variables.

Consulta [hfun](../reference/hfun.md).

## ¿Qué puntos se acercan a la misma fase? { #which-points-approach-the-same-phase }

Una isócrona une puntos que se acercan a la misma fase de un ciclo
estable. La fase asintótica asigna una fase a cada punto. La reducción
de fase utiliza la solución adjunta y la función H para predecir si dos
osciladores débilmente acoplados mantendrán una diferencia de fase
constante. El [tutorial de fase](../fase.md) explica estas ideas y enseña
a realizar los cálculos en Python y en la ventana de comandos.
Usa **Phase response** y **H function** en Analysis para inspeccionar la
solución adjunta y la función de interacción. **Phase of a point** mide
la fase de un par de coordenadas respecto al ciclo plano almacenado.
Usa **Isochrons** para representar las curvas de fase constante. Consulta
los comandos correspondientes en [phase](../reference/phase.md) e
[isochrons](../reference/isochrons.md).

## ¿Qué parámetros explican los datos? Ajuste { #which-parameters-explain-the-data-fitting }

**Fit to data** ajusta los parámetros y las condiciones iniciales para
que el modelo reproduzca los datos medidos mediante el método de
Levenberg-Marquardt de XPPAUT. El archivo de datos contiene filas de
números con el tiempo en la primera columna. Las condiciones iniciales
del modelo se aplican en el primer instante del archivo.

Consulta [fitdata](../reference/fitdata.md).

## ¿Qué efecto tiene el ruido en promedio? Conjuntos de simulaciones { #what-noise-does-on-average-the-ensemble }

Un modelo con ruido (variables `wiener` o `ran()` en las fórmulas) produce
una trayectoria distinta en cada ejecución. **Ensemble of noisy runs**
repite la simulación muchas veces desde los mismos valores iniciales y
representa la media de cada columna con una banda de una desviación
estándar a cada lado.

Prueba el [modelo de FitzHugh-Nagumo con ruido](example:fhn_noise.ode).
Fija el tiempo total en 100 y calcula 50 simulaciones. Los picos aparecen
en instantes algo distintos en cada simulación. A medida que las trayectorias
pierden la sincronía, las oscilaciones de la media se atenúan.

Consulta [ensemble](../reference/ensemble.md).

## ¿Se puede controlar el sistema? Linealización y controlabilidad { #can-it-be-controlled-linearisation-and-controllability }

Cerca de un equilibrio, el modelo se comporta como el sistema lineal

$$\dot{\delta x} = A\,\delta x + B\,\delta u$$

donde $\delta x$ es la desviación respecto al equilibrio, $A$ es la
matriz jacobiana del lado derecho de las ecuaciones y $B$ contiene sus
derivadas respecto a las **entradas** $u$. Las entradas son los parámetros
que usas para controlar el sistema, como una corriente inyectada, una
fuerza o un empuje. **Linearise** (*Run > Linearise...*) calcula esas
matrices, indica si el equilibrio es estable y si las entradas permiten
controlar todos los estados (la matriz de controlabilidad tiene rango
completo).

[Abre Morris-Lecar](example:lecar.ode) y escribe `linearize inputs iapp`.
El equilibrio que se encuentra a partir de los valores iniciales es una
silla (un autovalor próximo a 1.03 y el otro a -0.30). La corriente solo
aparece en la ecuación de V, pero W sigue a V, de modo que basta `iapp`
para controlar ambas variables. El rango es 2.

Consulta [linearize](../reference/linearize.md) y el capítulo
[Diseño de control](../python/control.md) de la guía de Python.

## Cómo estabilizar el sistema con asignación de polos y LQR { #making-it-stable-pole-placement-and-lqr }

Cuando las entradas permiten controlar todos los estados, la realimentación
$u = u_0 - K\,(x - x^*)$ transforma el sistema lineal en
$\dot{\delta x} = (A - BK)\,\delta x$. **Pole placement** elige $K$ para
situar los autovalores de $A - BK$, los polos del lazo cerrado, en las
posiciones deseadas. El **regulador lineal cuadrático** utiliza pesos.
$Q$ pondera la desviación de cada estado y $R$ el coste de cada entrada.
El regulador busca la ganancia que minimiza

$$J = \int_0^\infty \left(\delta x^T Q\,\delta x + \delta u^T R\,\delta u\right) dt$$

**Simulate the closed loop** escribe el modelo con la realimentación
incorporada y simula el sistema no lineal completo. Así puedes comprobar
hasta qué distancia del equilibrio sigue funcionando el diseño lineal.

Pruébalo con el péndulo invertido definido por `th' = w` y
`w' = g/l*sin(th) - 0.2*w + u`. Escribe `linearize inputs u` y después
`poles -2+1i -2-1i`. La ganancia es `K = [14.8, 3.8]`.
Ejecuta `closedloop`, luego `set th=0.3` y `run`. El péndulo parte de
una desviación de 0.3 rad respecto a la vertical y vuelve a ella en
unos tres segundos. Con `lqr Q 10 1 R 0.1` se obtiene `K = [23.80, 7.392]`,
con polos en -3.156 y -4.436. En Python obtendrás los mismos números
con `K = lin.place_poles([-2+1j, -2-1j])`, `lin.closed_loop(K)` y
`lin.lqr(Q=[10, 1], R=[0.1])`.

Consulta [poles](../reference/poles.md), [lqr](../reference/lqr.md) y
[closedloop](../reference/closedloop.md).

## ¿Cuánto margen hay? El lugar de las raíces { #how-much-margin-the-root-locus }

El lugar de las raíces muestra cómo se desplazan los polos al cambiar
un valor. Puedes variar la ganancia anterior (g = 0 corresponde al lazo
abierto y g = 1 a los polos elegidos), realimentar un estado por una
entrada o variar un parámetro y seguir el equilibrio mientras cambia.
La herramienta enumera los valores en los que una rama cruza el límite
de estabilidad. Al variar un parámetro, el cruce de un par complejo puede
indicar una bifurcación de Hopf.

Pruébalo con [Morris-Lecar](example:lecar.ode). Ejecuta `set iapp=0.1`,
`linearize` y después `locus par iapp 0.1 0.3`. El par de autovalores del
estado de reposo entra en el semiplano izquierdo en iapp = 0.2037, a
±1.26i. Allí el equilibrio recupera la estabilidad en una bifurcación de
Hopf. Para el péndulo anterior, `locus gain 0 2` muestra que el polo
inestable entra en el semiplano izquierdo cuando $g = 0.662$, donde
$9.8 - 14.8\,g = 0$.

Consulta [locus](../reference/locus.md).
