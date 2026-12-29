# Química. Cinética, biestabilidad y relojes químicos

La velocidad de cambio de una concentración se obtiene sumando las
contribuciones de las reacciones que producen la sustancia y restando
las de las que la consumen. La ley de acción de masas convierte los
esquemas de reacción en ecuaciones diferenciales polinómicas. ¿Cuándo
se alcanza un único equilibrio? ¿Qué permite que coexistan dos estados
estables o que aparezcan oscilaciones?

Sigue cuatro ejemplos en orden.

1. En las **reacciones consecutivas** $A\to B\to C$, compara la simulación
   con una solución exacta.
2. En la **cinética de Michaelis y Menten**, usa dos escalas de tiempo
   para reducir el modelo.
3. En el **modelo de Schlögl**, localiza dos pliegues y mide la histéresis.
4. En el **modelo de Bruselas** o *Brusselator*, sigue el nacimiento de
   una oscilación en un punto de Hopf.

Epstein y Pojman [EP] estudian la dinámica química no lineal. La cinética
enzimática y el estado cuasiestacionario se tratan en Murray [MB] y en
Keener y Sneyd [KS]. Para la cinética elemental, consulta Atkins [A].
Repasa la [teoría de los sistemas mecánicos](mecanica.md#teoria-de-los-sistemas-mecanicos)
para los equilibrios, la estabilidad y las bifurcaciones de silla-nodo
y de Hopf [MA]. Al final encontrarás las [referencias](#referencias).

Abre la pregunta de cada ejemplo para descargar los modelos y el
cuaderno. Guarda los modelos con los nombres de sus primeras líneas.
Ejecuta los fragmentos de Python en orden, en una misma sesión. Cada
cuaderno lleva instrucciones en español. Las figuras y la salida del
código conservan las etiquetas en inglés.

## De las reacciones a las ecuaciones

**Acción de masas.** La velocidad de una etapa elemental es proporcional
al producto de las concentraciones de las moléculas que intervienen. Para
$A+B\to C$ con constante $k$ es $k[A][B]$. Para $2A\to\dots$ es $k[A]^2$.
Cada especie se consume o se forma según su coeficiente estequiométrico.
En la segunda etapa se consumen dos moléculas de $A$ por reacción
[A, tema 17] y [KS, cap. 1].

**Conservación.** En muchas redes existe una combinación lineal de
concentraciones que permanece constante, por ejemplo la cantidad total
de enzima libre y ligada. Puedes eliminar una ecuación usando esa
relación. Comprueba también si la simulación conserva la cantidad
prevista.

**Escalas de tiempo.** Si las constantes de velocidad difieren en varios
órdenes de magnitud, tras un transitorio rápido puede quedar una evolución
mucho más lenta. Un intermediario que se forma y se consume deprisa
permanece cerca del valor que anula su derivada. Al igualar la derivada a
cero, sustituyes una ecuación diferencial por una algebraica. Es la
aproximación de **estado cuasiestacionario** [A, tema 17], [MB, cap. 6] y
[KS, cap. 1]. La separación de escalas puede producir rigidez numérica.
En el archivo `.ode`, `meth=stiff` selecciona el método implícito
de XPPAUT para sistemas rígidos.

**Sistemas abiertos.** En un sistema químico cerrado que alcanza el
equilibrio termodinámico no se mantienen las oscilaciones. Un flujo de
materia puede mantener el sistema lejos del equilibrio, como en un
reactor continuo de tanque agitado [EP, caps. 1 y 3]. En las ecuaciones
aparecen términos de alimentación o concentraciones fijas de especies
en depósitos externos.

**Realimentación y bifurcaciones.** En una reacción autocatalítica un
producto acelera su propia formación. En un sistema abierto pueden
coexistir dos estados estacionarios estables para una misma alimentación.
Al variar esta se pueden encontrar pliegues o bifurcaciones de
silla-nodo, en los que desaparece uno de los estados, e histéresis
entre los pliegues. Una realimentación negativa más lenta puede dar
lugar a oscilaciones a través de una bifurcación de Hopf [EP, caps. 2
y 4], [MA, apartado 9.1.1] y [S, cap. 8].

## Ejemplo 1. Reacciones consecutivas

<!-- worked comparison: abc -->

El intermediario $B$ se forma a partir de $A$ y se convierte en $C$.
Cada etapa es de primer orden [A, tema 17].

<!-- lesson block: abc.ode -->

La primera ecuación se resuelve por separado y da $a(t)=e^{-k_1t}$.
Al sustituir en la segunda, para $k_1\ne k_2$ resulta

$$
b(t)=\frac{k_1}{k_2-k_1}\left(e^{-k_1t}-e^{-k_2t}\right),
\qquad c(t)=1-a(t)-b(t).
$$

La concentración de $B$ crece, alcanza un máximo y disminuye.
El máximo se alcanza en

$$
t_{\max}=\frac{\ln(k_1/k_2)}{k_1-k_2}.
$$

Con $k_1=1$ y $k_2=0.3$ se obtiene $t_{\max}\approx1.72$ y
$b(t_{\max})\approx0.5969$. La línea `aux total` guarda $a+b+c$
para comprobar que la suma permanece en uno.

<!-- lesson block: python -->

!!! note "Ejercicios"
    1. Deduce $t_{\max}$ imponiendo $\dot b=0$. ¿Qué pasa cuando las
       constantes son iguales? Mide el instante del máximo para
       $k_1=k_2=1$.
    2. Acelera la segunda etapa con $k_2=30$. Compara $b$ con
       $(k_1/k_2)a$ después del transitorio.
    3. Invierte las escalas con $k_1=30$ y $k_2=1$. ¿Cuánto tarda $a$ en
       caer al 1 %? ¿Qué limita la formación de $C$?

??? success "Soluciones"
    1. En el máximo $k_1a=k_2b$. Sustituye las soluciones exactas para
       obtener $t_{\max}=\ln(k_1/k_2)/(k_1-k_2)$. Para $k_1=k_2=k$ la
       expresión da $0/0$. En ese caso $b=kt\,e^{-kt}$ y el máximo
       está en $t=1/k$, que vale uno para $k=1$.
    2. Tras un transitorio breve, $\dot b\approx0$ y $b\approx a/30$.
       La primera etapa determina entonces la velocidad de formación
       de $C$.
    3. El tiempo es $\ln(100)/30\approx0.15$. La segunda etapa, más
       lenta, limita la formación de $C$. Salvo un breve retraso,
       $c$ se aproxima a uno como $1-e^{-k_2t}$.

## Ejemplo 2. Una enzima y dos escalas de tiempo

<!-- worked comparison: mm -->

Una enzima $E$ se une reversiblemente a un sustrato $S$ para formar un
complejo $C$. El complejo libera el producto $P$ y la enzima [MB, cap. 6] y
[KS, cap. 1].

$$
E+S\rightleftharpoons C\to E+P.
$$

Llama $k_1$ a la constante de asociación, $k_{-1}$ a la de disociación y
$k_2$ a la de formación del producto. Elimina la concentración de enzima
libre con la ley de conservación $e=e_0-c$.

<!-- lesson block: mm.ode -->

En todo instante $s+c+p=1$. Si hay poca enzima en relación con el
sustrato, $c$ es pequeña y evoluciona despacio tras su formación inicial.
Al poner $\dot c=0$ se obtiene la aproximación de estado
cuasiestacionario

$$
c=\frac{e_0s}{K_m+s},\qquad K_m=\frac{k_{-1}+k_2}{k_1}.
$$

La velocidad de formación del producto sigue la ley de Michaelis y Menten,

$$
\dot p=k_2c=\frac{V_{\max}s}{K_m+s},\qquad V_{\max}=k_2e_0.
$$

Si $s\ll K_m$, la velocidad es aproximadamente proporcional a $s$.
Si $s\gg K_m$, se aproxima a $V_{\max}$. Aquí $K_m=0.2$.

El modelo reducido tiene una sola ecuación. La aproximación funciona bien
cuando $e_0/(K_m+s_0)\ll1$. Segel y Slemrod (1989) analizan esta condición
mediante teoría de perturbaciones.

<!-- lesson block: mmreduced.ode -->

<!-- lesson block: python -->

Compara el producto del modelo completo con $1-s$ del modelo reducido.
Para $e_0=0.01$, $0.05$, $0.1$ y $0.5$, los máximos errores rondan
0.0015, 0.013, 0.027 y 0.14, respectivamente. El error aumenta con
$e_0/(K_m+s_0)$. Cuando hay tanta enzima que el complejo retiene una
fracción apreciable del sustrato, la aproximación pierde precisión.

!!! note "Ejercicios"
    1. Ejecuta `mm.ode` con `k1=1000, km1=100, k2=100` y `dt=0.01`.
       Compara `meth=stiff` y `meth=rungekutta`. Después repite con los
       valores originales, incluido `k1=10`.
    2. En el modelo reducido, `red.rhs({"s": s0})` da $\dot s$. Antes
       de tabular valores de $s_0$ entre 0.05 y 5, restablece `e0=0.1`
       tras el barrido. ¿Cuánto vale $V_{\max}$? ¿Dónde se alcanza el
       50 % y el 90 % de ese valor?
    3. Añade al modelo una unión competitiva $E+I\rightleftharpoons EI$.
       Escribe las ecuaciones y la conservación de la enzima. ¿Cómo
       cambian el $K_m$ aparente y $V_{\max}$?

??? success "Soluciones"
    1. El método implícito termina con 6001 muestras y producto final
       1.0. El método explícito de Runge y Kutta falla al comienzo. Con
       $k_1=1000$ la tasa rápida es del orden de $k_1s=1000$. El paso
       0.01 resulta demasiado grande para su estabilidad. Con los
       valores originales, el método explícito completa la integración.
    2. $\dot s=-V_{\max}s_0/(K_m+s_0)$ con $V_{\max}=k_2e_0=0.1$.
       La magnitud de la velocidad vale 0.0833 para $s_0=1$ y 0.0962
       para $s_0=5$. Vale la mitad del máximo en $s_0=K_m=0.2$ y el
       90 % en $s_0=9K_m=1.8$.
    3. Si $c_i$ representa el complejo $EI$, entonces
       $\dot c_i=k_i e i-k_{-i}c_i$, $\dot i=-\dot c_i$ y
       $e=e_0-c-c_i$. Con $K_i=k_{-i}/k_i$, en estado
       cuasiestacionario se mantiene $V_{\max}$ y el $K_m$ aparente
       es $K_m(1+i/K_i)$.

## Ejemplo 3. El interruptor de Schlögl

<!-- worked comparison: schlogl -->

Schlögl (1972) estudió $A+2X\rightleftharpoons3X$ y
$B\rightleftharpoons X$. La especie $X$ cataliza su propia formación
y dos depósitos mantienen constantes las concentraciones de $A$ y $B$.
Por acción de masas,

$$
\dot x=k_1ax^2-k_2x^3-k_3x+k_4b.
$$

Al cambiar las escalas de concentración y tiempo se llega a

$$
\dot x=\mu-f(x),\qquad f(x)=x^3-3x^2+cx.
$$

El parámetro positivo $\mu$ representa el aporte desde el depósito
$B$ y $c$ mide la velocidad de la etapa inversa $X\to B$. Toma $c=2.5$.

<!-- lesson block: schlogl.ode -->

Los equilibrios satisfacen $f(x)=\mu$. La cúbica tiene un máximo local
en $x=1-1/\sqrt6\approx0.5918$ y un mínimo local en
$x=1+1/\sqrt6\approx1.4082$. Los valores de $f$ en esos puntos son
0.6361 y 0.3639. Entre ambos valores de $\mu$ hay tres equilibrios.
Los exteriores son estables y el intermedio es inestable. Fuera del
intervalo hay uno. En los extremos se producen bifurcaciones de
silla-nodo o pliegues [MA, apartado 9.1.1] y [DSN, apartado 3.3.4].

<!-- lesson block: python -->

**Histéresis.** Aumenta la alimentación por pasos y después redúcela.
Con `continue_runs=True` cada ensayo de un barrido empieza donde
terminó el anterior.

<!-- lesson block: python -->

Al aumentar $\mu$, la trayectoria sigue la rama baja hasta sobrepasar
0.6361. El salto se observa en `up`, que pasa de 0.430 para $\mu=0.6$
a 1.826 para $\mu=0.65$. Al disminuir $\mu$, la rama alta persiste hasta
bajar de 0.3639. La serie `down` pasa de 1.570 para $\mu=0.4$ a 0.174
para $\mu=0.35$. Entre los pliegues, el estado depende de la historia.
Esa memoria de dos estados aparece en reactores de flujo [EP, cap. 4].

!!! note "Ejercicios"
    1. Resuelve $f'(x)=0$ y evalúa $f$ para comprobar los pliegues.
       Cambia $c$ a 3. ¿Cuántos equilibrios hay para $\mu=0.5$? ¿Qué
       ocurre con los pliegues?
    2. Con $\mu=0.45$, ¿a dónde llega una trayectoria desde $x=0.5$?
       ¿Y desde $x=1.2$? Localiza el equilibrio que separa ambas cuencas.
    3. Para $c$ general los pliegues están en $x=1\pm\sqrt{1-c/3}$.
       ¿Dónde se unen? Prueba que ambos corresponden a alimentación
       positiva solo si $c>9/4$.

??? success "Soluciones"
    1. $3x^2-6x+2.5=0$ da $x=1\pm1/\sqrt6$. Los valores de $f$ son
       0.6361 y 0.3639. Para $c=3$ se cumple $f(x)=(x-1)^3+1$ y
       $f'(x)=3(x-1)^2\ge0$. Hay un único equilibrio para cada $\mu$.
       Si $\mu=0.5$, $x=1-0.5^{1/3}\approx0.2063$.
    2. Los equilibrios estables son 0.2474 y 1.6505. El inestable es
       1.1021. Desde 0.5 se llega a 0.2474 y desde 1.2 a 1.6505.
       El punto inicial 0.9 también pertenece a la primera cuenca.
    3. Los pliegues coinciden para $c=3$ en $x=1$, $\mu=f(1)=1$.
       En $(c,\mu)=(3,1)$ hay una **cúspide**. Para $c<3$ existe
       un intervalo de biestabilidad y para $c>3$ desaparece
       [DSN, apartado 6.3.2, págs. 192–193]. Si $s=\sqrt{1-c/3}$,
       el pliegue inferior cumple $\mu=f(1+s)=1-3s^2-2s^3$.
       Es positivo para $s<1/2$, equivalente a $c>9/4$. Con un
       $c$ menor, para abandonar la rama alta por ese pliegue haría
       falta una alimentación negativa.

## Ejemplo 4. El modelo de Bruselas como reloj químico

<!-- worked comparison: bruss -->

El *Brusselator* de Prigogine y Lefever (1968) es un esquema idealizado
de acción de masas que produce oscilaciones. La etapa autocatalítica
$2X+Y\to3X$ requeriría el encuentro simultáneo de tres moléculas, poco
frecuente en una etapa elemental real. Fija los depósitos $A$ y $B$ en
el modelo adimensional.

<!-- lesson block: bruss.ode -->

El único equilibrio es $(x,y)=(A,B/A)$. Su jacobiano es

$$
J=\begin{pmatrix}B-1&A^2\\-B&-A^2\end{pmatrix}.
$$

La traza es $B-1-A^2$ y el determinante es $A^2>0$. El equilibrio
es estable por debajo de $B=1+A^2$ e inestable por encima. En el umbral,
la traza se anula y los autovalores son $\pm iA$. Allí se produce una
bifurcación de Hopf con periodo inicial $2\pi/A$ [MA, apartado 9.1.1] y
[S, cap. 8]. Para $A=1$ se predicen $B=2$ y un periodo de 6.283.

<!-- lesson block: python -->

Continúa las órbitas periódicas que nacen en el punto de Hopf.

<!-- lesson block: python -->

La rama avanza hacia valores crecientes de $B$. La bifurcación de Hopf
es **supercrítica**. Cerca de $B=2$ la amplitud crece como la raíz
cuadrada de la distancia al umbral, igual que en la forma normal
$\dot r=r(a-r^2)$, cuyo ciclo tiene radio $\sqrt a$ [MA, apartado
9.1.1, ejemplo 4, pág. 225]. Contrasta la continuación con simulaciones.

<!-- lesson block: python -->

Al aumentar $B$, la concentración de $X$ muestra una subida lenta y
un pico rápido, como en una oscilación de relajación. El periodo crece
hasta unas 7.15 unidades para $B=3$. El flujo entra como $A$ y $B$ y sale
en forma de productos. Epstein y Pojman [EP, caps. 1 y 5] describen la
historia y el análisis de relojes químicos reales como el de Belousov y
Zhabotinsky.

!!! note "Ejercicios"
    1. Deduce el equilibrio y su jacobiano. Verifica que para $A=2$ el
       punto de Hopf está en $B=5$ y que el periodo inicial es $\pi$.
    2. Sigue el punto de Hopf en dos parámetros con
       `br.auto.continue_from(hb, "two-parameter", second="A")`.
       Compara $B$ sobre la curva con $1+A^2$.
    3. Toma $A=1$ y $B=3$. Usa `br.limit_cycle(variable="x")` para
       obtener el periodo y una vuelta de la órbita. Representa la
       curva en el plano $(x,y)$. ¿Encierra el equilibrio $(1,3)$?

??? success "Soluciones"
    1. Al sumar las dos ecuaciones en equilibrio resulta $x=A$, y
       después $y=B/A$. La traza de $J$ se anula en $B=1+A^2$.
       La frecuencia angular es $\sqrt{\det J}=A$. Para $A=2$ se
       obtiene $B=5$ y un periodo de 3.14.
    2. La curva es la parábola $B=1+A^2$. Los valores calculados
       difieren en menos de `1e-3`. En el escritorio selecciona
       el punto `HB` en **Bifurcation** y pulsa **Two-parameter**.
    3. El periodo es 7.157. La coordenada $x$ oscila entre 0.371 y
       3.751, y $y$ entre 0.853 y 4.722. En el retrato de fases se ve
       que el ciclo rodea a $(1,3)$. Es un foco inestable y las
       trayectorias cercanas se alejan de él en espiral.

## Para continuar

- Compara la oscilación determinista con la simulación estocástica
  `gill_bruss.ode` de la carpeta de ejemplos. Usa `lo.ode` para
  estudiar la forma normal de Hopf.
- La [guía de AUTO](../../manual/auto.md) en inglés explica los
  diagramas, los puntos especiales y la continuación de pliegues
  y puntos de Hopf en dos parámetros.
- La [guía de análisis de datos](../../python/analysis.md) en inglés
  trata la transformada de Fourier y el periodo de los ciclos límite.
- En la [práctica de control](control.md) puedes estabilizar el
  régimen intermedio de un reactor.

## Referencias

- **[EP]** Epstein, I. R. y Pojman, J. A. (1998). *An Introduction to
  Nonlinear Chemical Dynamics: Oscillations, Waves, Patterns, and Chaos*.
  Oxford University Press. ISBN 978-0-19-509670-5. Capítulos 1 a 5
  sobre historia, fundamentos, equipos, síntesis y análisis de oscilaciones.
- **[MB]** Murray, J. D. (2002). *Mathematical Biology I: An Introduction*,
  3.ª edición. Springer. ISBN 978-0-387-95223-9. Capítulo 6 sobre cinética
  enzimática y estado cuasiestacionario.
- **[KS]** Keener, J. y Sneyd, J. (2009). *Mathematical Physiology I:
  Cellular Physiology*, 2.ª edición. Springer. ISBN 978-0-387-75846-6.
  Capítulo 1 sobre reacciones bioquímicas.
- **[A]** Atkins, P., de Paula, J. y Keeler, J. (2018). *Atkins' Physical
  Chemistry*, 11.ª edición. Oxford University Press.
  ISBN 978-0-19-876986-6. Tema 17 sobre cinética química.
- **[S]** Strogatz, S. H. (2024). *Nonlinear Dynamics and Chaos: With
  Applications to Physics, Biology, Chemistry, and Engineering*,
  3.ª edición. CRC Press. ISBN 978-0-367-02650-9. Capítulo 8 sobre
  bifurcaciones de Hopf y oscilaciones químicas.
- **[MA]** Sanz Recio, F. J. y Sánchez Arriaga, G. (2019). *Mecánica
  analítica: lagrangiana, hamiltoniana y sistemas dinámicos*.
  McGraw-Hill/Interamericana de España. ISBN 978-84-486-1539-0.
  Bifurcaciones de silla-nodo y Hopf y sus formas normales.
- **[DSN]** Izhikevich, E. M. (2007). *Dynamical Systems in Neuroscience:
  The Geometry of Excitability and Bursting*. MIT Press.
  ISBN 978-0-262-09043-8. Bifurcaciones de silla-nodo y cúspide.
- Prigogine, I. y Lefever, R. (1968). Symmetry breaking instabilities in
  dissipative systems. II. *The Journal of Chemical Physics* 48,
  1695–1700.
- Schlögl, F. (1972). Chemical reaction models for non-equilibrium phase
  transitions. *Zeitschrift für Physik* 253, 147–161.
- Segel, L. A. y Slemrod, M. (1989). The quasi-steady-state assumption:
  a case study in perturbation. *SIAM Review* 31, 446–477.
