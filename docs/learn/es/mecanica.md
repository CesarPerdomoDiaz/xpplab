# Mecánica del péndulo y otros osciladores

¿Cómo se distingue una oscilación de una vuelta completa? ¿Puede una
vibración estabilizar un péndulo invertido? Sigue cinco ejemplos de
*Mecánica analítica* de F. J. Sanz Recio y G. Sánchez Arriaga [MA].
Usaremos la notación del libro. Las indicaciones de apartado y página
remiten a los desarrollos, las figuras y los problemas originales.
Encontrarás las [referencias](#referencias) al final.

1. En [el péndulo](#el-pendulo) con y sin rozamiento, relaciona la
   energía con los centros, los puntos de silla, las separatrices y
   el periodo [MA, apartados 6.6.1 y 8.2].
2. En [el aro giratorio](#el-aro-giratorio), sigue una bifurcación
   de horquilla [MA, apartados 6.6.1 y 9.1.1].
3. En [el péndulo con soporte vibrante](#el-pendulo-con-soporte-vibrante),
   estudia la estabilidad de la posición superior y la resonancia
   paramétrica [MA, apartados 9.2.1 y 8.4.3].
4. Con [el oscilador de van der Pol](#el-oscilador-de-van-der-pol),
   modela el flameo, localiza una bifurcación de Hopf y aplica el
   método del promediado [MA, apartados 9.1.1 y 9.2.3].
5. En [el péndulo forzado y amortiguado](#el-pendulo-forzado-y-amortiguado),
   busca duplicaciones de periodo y movimiento caótico [MA, apartados
   8.1, 10.1 y 10.3].

Abre la pregunta de cada ejemplo para descargar su modelo y su cuaderno.
Guarda cada archivo con el nombre de la primera línea del modelo.
Ejecuta los fragmentos de Python en orden, en la misma sesión. Las
instrucciones de los cuadernos están en español y las figuras y la
salida del código conservan las etiquetas en inglés.

## Teoría de los sistemas mecánicos

**De las ecuaciones de Lagrange al sistema dinámico.** Para $n$ grados
de libertad hay $n$ ecuaciones de segundo orden en las coordenadas
generalizadas $q$. Toma como estado $x=(q,\dot q)$. Se obtienen $2n$
ecuaciones de primer orden, $\dot x=f(x,t)$, la forma que usa XPPAUT.
El sistema es *autónomo* si $t$ no aparece de forma explícita en $f$
[MA, apartado 8.1, pág. 190]. El péndulo con rozamiento viscoso y
fuerza periódica satisface [MA, ec. (8.2), pág. 191]

$$
\ddot\theta+2\gamma\dot\theta+\omega_0^2\sin\theta=a_0\cos\Omega t.
$$

Medimos $\theta$ desde la vertical hacia abajo. La frecuencia angular
de las pequeñas oscilaciones es $\omega_0=\sqrt{g/\ell}$. El parámetro
$\gamma$ describe el rozamiento y $a_0$ y $\Omega$ son la amplitud y la
frecuencia angular de la fuerza. El estado es $(\theta,\dot\theta)$.

**Integrales primeras y función energía.** Una *integral primera* es una
función del estado que se mantiene constante a lo largo de cada
movimiento [MA, apartado 1.4.1, pág. 22]. Para las ecuaciones de Lagrange
sin fuerzas no conservativas adicionales, si el lagrangiano no depende
explícitamente del tiempo, se conserva la función energía

$$
E=\sum_i\dot q_i\,\frac{\partial L}{\partial\dot q_i}-L.
$$

Si la energía cinética es una forma cuadrática en las velocidades
y $L=T-U(q)$, entonces $E=T+U$ [MA, apartados 1.4.2 y 1.4.3,
págs. 22–23]. El aro giratorio ilustra qué cambia cuando aparece un
término cinético independiente de las velocidades generalizadas. Con
un grado de libertad, las órbitas siguen las curvas de nivel de la
integral primera en el plano de fases. El tiempo que se tarda en
recorrerlas se obtiene mediante una integral o *cuadratura*
[MA, apartado 6.6.1, pág. 133].

**Volumen en el espacio de estados.** Sigue la evolución de una pequeña
región de condiciones iniciales. La divergencia $\nabla\cdot f$ mide la
tasa de cambio de volumen por unidad de volumen [MA, apartado 8.1.3,
pág. 193]. El flujo hamiltoniano conserva el volumen [MA, apartado 6.6.4,
pág. 139]. El rozamiento del péndulo lo contrae, pues
$\nabla\cdot f=-2\gamma$. En sistemas disipativos con movimientos
acotados podemos encontrar distintos atractores, desde equilibrios y
ciclos límite hasta atractores extraños.

**Equilibrios y estabilidad.** Un equilibrio $x_e$ de un sistema
autónomo cumple $f(x_e)=0$. Una perturbación pequeña $y$ satisface
a primer orden $\dot y=Ay$, donde $A$ es el jacobiano de $f$ en $x_e$.
Los modos propios evolucionan como $e^{\lambda t}$, con $\lambda$ un
autovalor de $A$. Si todos tienen parte real negativa, el equilibrio
es asintóticamente estable. Si alguno tiene parte real positiva, es
inestable [MA, apartado 8.2.1, págs. 195–196]. En el plano se resuelve

$$
\lambda^2-\operatorname{tr}(A)\lambda+\det A=0.
$$

El signo de las partes reales y el del discriminante permiten distinguir
nodos, puntos de silla, focos y centros del sistema lineal [MA,
apartado 8.2.2 y recuadro 8.6, pág. 197]. Un sistema hamiltoniano con
un grado de libertad conserva áreas. Sus equilibrios no degenerados
son centros o puntos de silla, pues los nodos y los focos requerirían
contracción o expansión de áreas [MA, págs. 134 y 198].

**Teorema de Lagrange.** Si los autovalores son imaginarios puros,
los términos no lineales pueden decidir la estabilidad. Una integral
primera con mínimo o máximo estricto en el equilibrio confina las
trayectorias cercanas en sus superficies de nivel. El equilibrio es
estable [MA, apartado 8.2.3, pág. 199]. En el caso mecánico habitual
$L=T-U(q)$, un mínimo estricto del potencial da un equilibrio estable.

**Bifurcaciones.** Al variar un parámetro, un autovalor real que cruza
cero puede indicar una bifurcación de silla-nodo, de horquilla o
transcrítica. Si cruza el eje imaginario un par complejo conjugado,
puede aparecer una bifurcación de Hopf con una rama de órbitas
periódicas [MA, apartado 9.1.1, págs. 223–224]. La estabilidad de un
ciclo depende de sus multiplicadores de Floquet, los autovalores de la
evolución linealizada durante un periodo. Si el ciclo era estable y un
multiplicador transversal pasa a tener módulo mayor que uno, el ciclo
pierde estabilidad [MA,
apartados 8.4.2 y 9.1.2]. AUTO sigue las ramas y marca puntos especiales
como BP, LP, HB y PD.

**Caos.** Una trayectoria caótica típica es acotada, no se repite y se
separa de sus vecinas a un ritmo exponencial durante la fase inicial
de separación. Si el mayor exponente de Lyapunov es $\lambda_L>0$
(denotado por $\mu$ en [MA]), entonces

$$
\lvert\delta x(t)\rvert\approx\lvert\delta x_0\rvert e^{\lambda_L t}.
$$

Con un error inicial $\delta x_0$ y un atractor de tamaño $L$, el
horizonte de predicción se estima mediante
$\ln(L/\lvert\delta x_0\rvert)/\lambda_L$ [MA, apartado 10.1,
págs. 248–249]. Para que aparezca caos en un flujo autónomo continuo
y regular hacen falta al menos tres dimensiones. Un sistema con
forzamiento periódico, como el péndulo, puede presentar caos con solo
dos variables de estado [MA, pág. 250].

## El péndulo

<!-- worked comparison: pend -->

¿Quieres escribir las ecuaciones paso a paso? Empieza por
[construir un péndulo no lineal](construir-pendulo.md). Aquí medimos el
ángulo desde la vertical inferior. Usa una carpeta distinta de la del
[ejemplo de control](control.md), que también llama `pend.ode` a su modelo
y mide el ángulo desde la posición superior.

Divide el lagrangiano de un péndulo de masa $m$ y longitud $\ell$ entre
$m\ell^2$. Resultan $L=\dot\theta^2/2+\omega_0^2\cos\theta$, momento
$p=\dot\theta$ y energía $E=p^2/2-\omega_0^2\cos\theta$
[MA, apartado 6.6.1, pág. 134]. Toma $a_0=0$.

<!-- lesson block: pend.ode -->

En el archivo, `th` es $\theta$, `p` es $\dot\theta$, `gam` es $\gamma$
y `w0` es $\omega_0$. Con `w0=1` se mide el tiempo en unidades de
$1/\omega_0$.

**Sin rozamiento**, $\gamma=0$, se conserva la energía. Su mínimo
$E_0=-\omega_0^2$ corresponde al péndulo colgante en reposo. Hay
equilibrios en $\theta=0$ y $\theta=\pi$, y copias de ambos cada
$2\pi$. Los jacobianos inferior y superior son, respectivamente,

$$
A_0=\begin{pmatrix}0&1\\-\omega_0^2&0\end{pmatrix},
\qquad A_\pi=\begin{pmatrix}0&1\\\omega_0^2&0\end{pmatrix}.
$$

En el primero los autovalores son $\pm i\omega_0$ y en el segundo
$\pm\omega_0$. En el plano de fases hay un centro abajo y un punto
de silla arriba. Las órbitas pequeñas alrededor del centro son casi
elípticas. Al aumentar $E_0$ se alargan. Para $E_0=\omega_0^2$ aparecen
las *separatrices*, que tardan un tiempo infinito en alcanzar los
puntos de silla. Separan las oscilaciones de las rotaciones, que se
producen para energías mayores [MA, apartado 6.6.1, págs. 134–135,
fig. 6.5 y apartado 7.6.1].

<!-- lesson block: python -->

¿Por qué `bottom.kind` indica `'unresolved'`? Las partes reales de los
autovalores son cero salvo redondeo. La linealización por sí sola no
distingue un centro de un foco débilmente atractivo o repulsivo. La
energía tiene un mínimo estricto en el equilibrio inferior y el teorema
de Lagrange demuestra su estabilidad. Al conservarse la energía, las
órbitas cercanas permanecen alrededor del centro sin converger a él.
Por tanto, el equilibrio carece de estabilidad asintótica
[MA, apartado 8.2.3, pág. 199].

**El periodo depende de la amplitud.** Solo para ángulos pequeños es
casi constante [MA, recuadro 8.7, pág. 198]. El periodo de una oscilación
de amplitud $a$ es cuatro veces el tiempo entre $\theta=0$ y $\theta=a$.
En ese tramo $p=\sqrt{2\omega_0^2(\cos\theta-\cos a)}$. En la cuadratura
de [MA, ec. (6.63)] haz el cambio $\sin(\theta/2)=k\sin\varphi$ con
$k=\sin(a/2)$. Desaparece la singularidad del integrando en el punto
de retorno y resulta la integral elíptica completa de primera especie

$$
T(a)=\frac{4}{\omega_0}\int_0^{\pi/2}
\frac{d\varphi}{\sqrt{1-k^2\sin^2\varphi}}.
$$

El periodo crece sin límite cuando $a\to\pi$, al acercarnos a la
separatriz.

<!-- lesson block: python -->

**Con rozamiento**, $\gamma>0$, la divergencia es $-2\gamma$ y
$\dot E=-2\gamma p^2\le0$. El jacobiano inferior pasa a ser

$$
A_0=\begin{pmatrix}0&1\\-\omega_0^2&-2\gamma\end{pmatrix},
\qquad \lambda=-\gamma\pm\sqrt{\gamma^2-\omega_0^2}.
$$

Para $\gamma<\omega_0$ es un foco estable y se amortiguan las
oscilaciones. Para $\gamma>\omega_0$ es un nodo estable y el péndulo
vuelve sin oscilar [MA, apartado 8.2.2, ejemplo 1, pág. 198]. Arriba,
los autovalores $-\gamma\pm\sqrt{\gamma^2+\omega_0^2}$ son reales
de signo opuesto. La posición invertida sigue siendo un punto de silla.

<!-- lesson block: python -->

¿En qué copia $\theta=2\pi k$ termina el péndulo? Lánzalo desde abajo
con velocidad $p_0$. Sin rozamiento y con $\omega_0=1$, la energía
$E_0=p_0^2/2-1$ llega al umbral de la separatriz en $p_0=2$. Para
superar la posición superior en tiempo finito hace falta un valor mayor.
Con rozamiento también se pierde energía durante la subida.

<!-- lesson block: python -->

Las fronteras entre los resultados son las variedades estables de los
puntos de silla en $\theta=\pi+2\pi k$. Las trayectorias que parten
en ellas tienden a la posición invertida [MA, apartado 8.2.1, pág. 196].
En la aplicación dibújalas en **Phase Plane**. En Python,
`pend.manifolds({"th": 3.14, "p": 0})` devuelve el punto de silla y
sus cuatro ramas, dos estables y dos inestables.

!!! note "Ejercicios"
    1. Demuestra que $\dot E=-2\gamma p^2$.
    2. ¿Cuándo pasa el equilibrio inferior de foco a nodo? Compruébalo
       con `pend.equilibrium` para `gam=0.9` y `gam=1.1`.
    3. Para oscilaciones pequeñas de
       $\ddot x+\omega_0^2x=-\alpha x^2-\beta x^3$, el método de
       Lindstedt y Poincaré [MA, apartado 9.2.2, págs. 235–236] da
       $\omega\approx\omega_0+(9\beta\omega_0^2-10\alpha^2)a^2/(24\omega_0^3)$.
       Desarrolla $\sin\theta$ hasta orden tres y comprueba que
       $\omega\approx\omega_0(1-a^2/16)$. Compara los periodos previstos
       y medidos para $a=0.5$, $1$ y $2$.
    4. Con `gam=0.1`, calcula por bisección el umbral de $p_0$ para
       superar la posición superior.

??? success "Soluciones"
    1. $\dot E=p\dot p+\omega_0^2\sin\theta\,\dot\theta
       =p(-2\gamma p-\omega_0^2\sin\theta)+\omega_0^2\sin\theta\,p
       =-2\gamma p^2$.
    2. El discriminante cambia de signo cuando $\gamma=\omega_0=1$.
       Con `gam=0.9` aparece `'stable focus'` con autovalores
       $-0.9\pm0.436i$. Con `gam=1.1` aparece `'stable node'` con
       autovalores $-0.642$ y $-1.558$.
    3. Al aproximar $\sin\theta\approx\theta-\theta^3/6$ se obtiene
       $\alpha=0$ y $\beta=-\omega_0^2/6$. La frecuencia queda
       $\omega\approx\omega_0(1-a^2/16)$. Para $\omega_0=1$,
       $2\pi/(1-a^2/16)$ predice 6.383, 6.702 y 8.378. Se miden 6.38,
       6.70 y 8.35. Para $a=2$ el error ronda el 0.3 %.
    4. Aplica la bisección entre 1 y 3 y comprueba si
       `abs(th[-1]) > pi` tras una integración larga. Se obtiene un
       umbral próximo a 2.4149.

## El aro giratorio

<!-- worked comparison: hoop -->

Una cuenta desliza sin rozamiento sobre un aro vertical de radio $\ell$
que gira alrededor de su diámetro vertical a velocidad angular constante
$\Omega_0$. Es equivalente a un péndulo cuyo plano de oscilación gira
alrededor de la vertical [MA, apartado 6.6.1, pág. 137 y apartado 9.1.1,
ejemplo 2, pág. 224]. Si medimos $\theta$ desde abajo y dividimos por
$m\ell^2$, se obtiene

$$
L=\frac{\dot\theta^2}{2}+\frac{\Omega_0^2}{2}\sin^2\theta+
\omega_0^2\cos\theta.
$$

La ecuación de movimiento es [MA, ec. (9.2)]

$$
\ddot\theta=\sin\theta\,(\Omega_0^2\cos\theta-\omega_0^2).
$$

El término $(\Omega_0^2/2)\sin^2\theta$ es energía cinética de rotación,
pero no contiene $\dot\theta$. Como el lagrangiano es independiente del
tiempo, se conserva la función energía

$$
E=\frac{\dot\theta^2}{2}+U_{\mathrm{ef}}(\theta),\qquad
U_{\mathrm{ef}}=-\omega_0^2\cos\theta-\frac{\Omega_0^2}{2}\sin^2\theta.
$$

Así, el movimiento equivale al de una partícula en el *potencial
efectivo* $U_{\mathrm{ef}}$. La suma física de energías cinética y
potencial sí varía. El motor que mantiene el giro hace trabajo sobre la
cuenta [MA, apartados 1.4.2 y 1.4.3].

**Equilibrios.** Impón $\dot\theta=0$ y
$\sin\theta\,(\Omega_0^2\cos\theta-\omega_0^2)=0$.

- Abajo, $\theta=0$, la ecuación linealizada es
  $\ddot\theta=(\Omega_0^2-\omega_0^2)\theta$. Para $\Omega_0<\omega_0$,
  la posición es un mínimo del potencial efectivo y un centro estable
  por el teorema de Lagrange. Para $\Omega_0>\omega_0$ es una silla.
- Arriba, $\theta=\pi$, resulta
  $\ddot\theta=(\Omega_0^2+\omega_0^2)(\theta-\pi)$. Es un punto de
  silla a cualquier velocidad.
- Si $\Omega_0>\omega_0$, aparecen dos posiciones laterales
  $\theta=\pm\theta^*$ con $\cos\theta^*=\omega_0^2/\Omega_0^2$.
  Son mínimos de $U_{\mathrm{ef}}$. Cerca de ellos la cuenta oscila
  con frecuencia angular $\Omega_0\sin\theta^*$ [MA, apartado 9.1.1,
  ejemplo 2].

Al atravesar $\Omega_0=\omega_0$ se produce una **bifurcación de
horquilla supercrítica**. La posición inferior pierde estabilidad y
nacen dos equilibrios estables simétricos [MA, apartado 9.1.1, pág. 223].
Una pequeña asimetría inicial puede decidir a qué lado sube la cuenta.

Añade rozamiento viscoso $2\gamma\dot\theta$ para que las trayectorias
se aproximen a una posición de reposo. En la
[práctica interactiva del aro](aro.md), las variables correspondientes
son `spin` y `drag`. Para comparar con este archivo, usa
$\mathrm{spin}=(\Omega_0/\omega_0)^2$ y
$\mathrm{drag}=2\gamma/\omega_0$. Aquí `w0=1`.

<!-- lesson block: hoop.ode -->

<!-- lesson block: python -->

Con AUTO, sigue los equilibrios al aumentar la velocidad del aro.
Empieza en la posición inferior. Después toma una solución lateral y
disminuye `Om`.

<!-- lesson block: python -->

En la rama inferior AUTO marca un punto de ramificación (BP) donde se
cruzan las ramas. Si partes de la solución inclinada, al disminuir
$\theta^*$ hasta cero, $\Omega_0$ alcanza el mínimo $\omega_0$ y vuelve
a crecer sobre la rama simétrica $-\theta^*$. AUTO marca el giro como
punto límite (LP). Los dos indicadores se refieren a la misma horquilla
recorrida por ramas diferentes.

Por último, elimina el rozamiento. Compara $E$ con $T+U$ a lo largo de
la misma trayectoria.

<!-- lesson block: python -->

!!! note "Ejercicios"
    1. Con rozamiento, demuestra que los autovalores abajo son
       $-\gamma\pm\sqrt{\gamma^2+\Omega_0^2-\omega_0^2}$. Para
       $\gamma=0.1$, ¿a qué velocidad pasa el foco a nodo? ¿Cuándo
       pasa el nodo a silla?
    2. Sin rozamiento y con `Om=1.5`, parte de $\theta^*+0.01$ y mide el
       periodo de las pequeñas oscilaciones. Compáralo con
       $2\pi/(\Omega_0\sin\theta^*)$.
    3. Desarrolla hasta orden tres en $\theta$. Cerca del umbral
       $\Omega_0=\omega_0$ se obtiene
       $\ddot\theta\approx(\Omega_0^2-\omega_0^2)\theta-(\omega_0^2/2)\theta^3$.
       Para `Om=1.05`, compara la predicción de $\theta^*$ con
       $\arccos(\omega_0^2/\Omega_0^2)$.
    4. Con `gam=0.1` sigue la rama inclinada de `Om=1.1` a `Om=2.5`
       mediante `hoop.equilibrium_sweep` y compara con la fórmula exacta.

??? success "Soluciones"
    1. El jacobiano inferior tiene primera fila $(0,1)$, segunda fila
       $(\Omega_0^2-\omega_0^2,-2\gamma)$, traza $-2\gamma$ y
       determinante $\omega_0^2-\Omega_0^2$. Los autovalores pasan a
       ser reales en $\Omega_0=\sqrt{\omega_0^2-\gamma^2}\approx0.995$.
       Hay un foco estable por debajo de ese valor, un nodo estable
       entre ese umbral y 1 y una silla por encima de 1.
    2. $\theta^*=1.1102$ y $\Omega_0\sin\theta^*=1.3437$. El periodo
       previsto es 4.676 y la simulación da 4.677.
    3. Usa $\sin\theta\cos\theta\approx\theta-2\theta^3/3$ y
       $\sin\theta\approx\theta-\theta^3/6$. El coeficiente de
       $-\theta^3$ es $2\Omega_0^2/3-\omega_0^2/6$, que en el umbral
       vale $\omega_0^2/2$. Así,
       $(\theta^*)^2\approx2(\Omega_0^2-\omega_0^2)/\omega_0^2$.
       Se predicen 0.453 radianes frente a 0.435 exactos. El error
       disminuye al acercarse al umbral. Esta cúbica es la forma
       normal de la horquilla.
    4. Restablece `hoop.parameters["gam"] = 0.1`. Define
       `Oms = np.linspace(1.1, 2.5, 8)` y calcula
       `tab = hoop.equilibrium_sweep("Om", Oms, guess={"th": 1, "p": 0})`.
       El máximo `np.abs(tab["th"] - np.arccos(1 / Oms**2)).max()`
       queda por debajo de `1e-5`.

## El péndulo con soporte vibrante

<!-- worked comparison: vibpend -->

Desplaza el punto de suspensión verticalmente como $\Delta\cos\omega t$,
con frecuencia alta $\omega\gg\omega_0$ y amplitud pequeña
$\Delta\ll\ell$. En el sistema de referencia del soporte, a la gravedad
se suma la fuerza de inercia debida a su movimiento.

$$
\ddot\theta+2\gamma\dot\theta+
\left(\omega_0^2-\frac{\Delta}{\ell}\omega^2\cos\omega t\right)
\sin\theta=0.
$$

El movimiento se descompone en una parte lenta y una oscilación rápida
pequeña de frecuencia angular $\omega$. Al promediar el movimiento
rápido, su energía cinética media se suma al potencial del péndulo.
Por unidad de $m\ell^2$ se obtiene [MA, apartado 9.2.1, ejemplo 10,
págs. 234–235]

$$
U_{\mathrm{ef}}(\theta)=-\omega_0^2\cos\theta+
\frac{\Delta^2\omega^2}{4\ell^2}\sin^2\theta.
$$

El nuevo término tiene mínimos en $\theta=0$ y $\theta=\pi$. Abajo se
mantiene el mínimo. Arriba, el máximo del potencial gravitatorio se
convierte en un mínimo del potencial efectivo cuando
$\Delta^2\omega^2>2g\ell$. Por tanto, en esta aproximación, la posición
invertida se estabiliza. Las pequeñas oscilaciones lentas alrededor de
ella tienen frecuencia angular
$\sqrt{\Delta^2\omega^2/(2\ell^2)-\omega_0^2}$. Este sistema se conoce
como péndulo de Kapitza.

<!-- lesson block: vibpend.ode -->

Aquí `d` representa $\Delta/\ell$. El paso tiene que resolver la
oscilación rápida. Con `w=30` y `dt=0.002` hay
$2\pi/(30\cdot0.002)\approx105$ pasos por periodo del soporte.

<!-- lesson block: python -->

El periodo lento medido, 3.343, difiere en menos del 0.5 % del valor
promediado, 3.359. La diferencia disminuye al crecer $\omega/\omega_0$.

**Resonancia paramétrica.** Cerca de la posición inferior,
$\sin\theta\approx\theta$. Sin rozamiento, se obtiene la ecuación de
Mathieu

$$
\ddot\theta+(\omega_0^2-\varepsilon\cos\omega t)\theta=0,
\qquad \varepsilon=\Delta\omega^2/\ell.
$$

El reposo puede perder estabilidad para frecuencias de excitación
próximas a $2\omega_0/n$, con $n$ entero positivo. La resonancia más
intensa ocurre cerca de $2\omega_0$. Al variar periódicamente un
parámetro se transfiere energía a la oscilación [MA, apartado 8.4.3,
págs. 207–208 y recuadro 8.14].

!!! note "Ejercicios"
    1. Demuestra que
       $U_{\mathrm{ef}}''(\pi)=\Delta^2\omega^2/(2\ell^2)-\omega_0^2$.
       Deduce la condición de estabilidad y la frecuencia del movimiento
       lento.
    2. Fija `w=30` y vuelve a `gam=0.02`. Reduce `d` partiendo de
       `th=pi-0.1`. ¿Para qué valores se mantiene arriba? Compara el
       producto `d*w` en el umbral con $\sqrt2$.
    3. Con `d=0.1`, `gam=0`, `dt=0.01` y `total=100`, parte de
       `th=0.01`. Compara el máximo de `|th|` para `w=2`, `w=1.5` y
       `w=1`.

??? success "Soluciones"
    1. La primera derivada es
       $\omega_0^2\sin\theta+(\Delta^2\omega^2/(4\ell^2))\sin2\theta$
       y la segunda es
       $\omega_0^2\cos\theta+(\Delta^2\omega^2/(2\ell^2))\cos2\theta$.
       En $\pi$ la segunda es positiva si
       $\Delta^2\omega^2>2\omega_0^2\ell^2=2g\ell$. La frecuencia
       angular es la raíz cuadrada de esa segunda derivada.
    2. Con `d=0.0475` se mantiene arriba y `d*w=1.425`. Con `d=0.045`
       cae y `d*w=1.35`. La teoría sitúa el umbral en
       $d\,w=\sqrt2\approx1.414$.
    3. Para $w=2=2\omega_0$ la amplitud crece de 0.01 a 1.73. Para
       `w=1.5` permanece en torno a 0.01. Para `w=1`, con $n=2$,
       crece muy lentamente. Las resonancias de orden superior son
       mucho más débiles para $\varepsilon$ pequeño, aquí 0.1.

## El oscilador de van der Pol

<!-- worked comparison: vdp -->

Un ala en una corriente de aire puede empezar a vibrar por sí sola al
extraer energía del flujo. Este fenómeno se llama *flameo* (*flutter*).
El oscilador de van der Pol da un modelo sencillo [MA, cap. 9, ejercicio
E2, pág. 245].

$$
\dot u=v,\qquad \dot v=(\mu-u^2)v-u.
$$

Para $u$ pequeño y $\mu>0$, el término $\mu v$ aporta energía. Cuando
la amplitud es grande, $-u^2v$ la disipa. El equilibrio entre ambos
efectos permite una oscilación autosostenida, un ciclo límite.

**Bifurcación de Hopf.** El único equilibrio es el origen. Su jacobiano

$$
A=\begin{pmatrix}0&1\\-1&\mu\end{pmatrix}
$$

tiene traza $\mu$, determinante uno y autovalores
$\mu/2\pm i\sqrt{1-\mu^2/4}$. Para $-2<\mu<0$ hay un foco estable y
para $0<\mu<2$, uno inestable. Si $\lvert\mu\rvert>2$, los autovalores
son reales. En $\mu=0$ un par complejo conjugado cruza el eje imaginario
y se produce una bifurcación de Hopf [MA, apartado 9.1.1, pág. 224].

**Promediado.** Cerca de $\mu=0$ y para amplitudes pequeñas, la órbita
es casi circular y su radio varía despacio. Escribe
$u=a\cos(t+\varphi)$ y $v=-a\sin(t+\varphi)$ con $a$ y $\varphi$ de
variación lenta. Promedia sus ecuaciones sobre una vuelta, como en
el ejemplo del oscilador de Rayleigh [MA, apartado 9.2.3, págs. 237–238].
En este caso queda

$$
\dot a=\frac a2\left(\mu-\frac{a^2}{4}\right),\qquad \dot\varphi=0.
$$

Para $\mu<0$ toda amplitud positiva disminuye. Para $\mu>0$, la amplitud
crece si $0<a<2\sqrt\mu$ y disminuye si $a>2\sqrt\mu$. Se predice un
ciclo estable de amplitud $2\sqrt\mu$ con periodo próximo a $2\pi$.
El ciclo estable nace hacia el lado en el que el equilibrio es inestable.
La bifurcación de Hopf es *supercrítica* [MA, apartado 9.1.1,
págs. 223–224].

<!-- lesson block: vdp.ode -->

<!-- lesson block: python -->

En la rama que calcula AUTO, para $0<\mu<0.2$ la discrepancia con
$2\sqrt\mu$ es inferior a `1e-3`. Al aumentar $\mu$ se pierde precisión
porque la órbita deja de ser casi circular.

Para $\mu$ grande, la trayectoria avanza despacio cerca de la curva
$\dot v=0$ y salta deprisa entre sus ramas. Aparece una *oscilación de
relajación* cuyo periodo crece proporcionalmente a $\mu$. Este régimen
requiere otro análisis [Strogatz, cap. 7]. Con $u=\sqrt\mu\,x$ para
$\mu>0$, se obtiene la forma habitual
$\ddot x-\mu(1-x^2)\dot x+x=0$, con ciclo de amplitud próxima a dos.

Para $\mu>0$, toma también $v=\sqrt{\mu}\,y$.
[Empezar van der Pol desde un ciclo](bifurcaciones.md?lesson=vanderpol)
permite trabajar con estas coordenadas $x,y$. Puedes comparar los periodos
directamente porque el cambio de variables conserva el tiempo. Multiplica
la amplitud de $x$ por $\sqrt{\mu}$ antes de compararla con la de $u$ en
`vdp.ode`.

!!! note "Ejercicios"
    1. Deduce la ecuación promediada de $a$. Usa
       $\langle\sin^2\theta\rangle=1/2$ y
       $\langle\sin^2\theta\cos^2\theta\rangle=1/8$.
    2. Para `mu=0.1`, parte de `u=0.1` y de `u=3`. ¿A dónde llegan
       ambas trayectorias?
    3. En [MA, apartado 9.2.3], el oscilador de Rayleigh
       $\ddot x+\omega_0^2x=\varepsilon(\dot x-\dot x^3)$ tiene, en
       la aproximación promediada, amplitud $2/(\sqrt3\,\omega_0)$.
       Escribe un archivo `.ode` y contrasta el valor para
       $\omega_0=1$, $\varepsilon=0.1$.
    4. Mide el periodo del ciclo para `mu=10` con `meth="stiff"` en
       una simulación larga. Compáralo con $2\pi$.

??? success "Soluciones"
    1. Para $\theta=t+\varphi$, la condición $\dot u=v$ exige
       $\dot a\cos\theta-a\dot\varphi\sin\theta=0$. Al combinarla
       con la ecuación de $v$ resulta
       $\dot a=a(\mu-a^2\cos^2\theta)\sin^2\theta$. Su promedio es
       $a(\mu/2-a^2/8)$.
    2. Las dos trayectorias se acercan al mismo ciclo, de amplitud
       $2\sqrt{0.1}\approx0.632$, una desde dentro y otra desde fuera.
    3. Escribe `x'=y` e `y'=-w0^2*x+eps*(y-y^3)`. Una simulación de
       300 unidades de tiempo desde `x=0.1` termina con amplitud 1.156,
       frente a $2/\sqrt3\approx1.1547$.
    4. Se obtiene un periodo de unas 19.08 unidades, cerca de tres
       veces $2\pi$. La oscilación de relajación es mucho más lenta
       que el ciclo pequeño cercano al punto de Hopf.

## El péndulo forzado y amortiguado

<!-- worked comparison: forced -->

Activa la fuerza en la ecuación
$\ddot\theta+2\gamma\dot\theta+\omega_0^2\sin\theta=a_0\cos\Omega t$.
El sistema depende del tiempo. Para hacerlo autónomo se añade al
estado $(\theta,\dot\theta)$ la fase de la excitación. Esta tercera
dimensión permite el caos [MA, apartado 10.1, pág. 250]. Con una fuerza
débil, el péndulo se aproxima a una oscilación que se repite con el
periodo de la fuerza [MA, recuadro 8.8, pág. 199].

Observa el estado una vez por periodo $T=2\pi/\Omega$. El *mapa
estroboscópico* corresponde a una sección de Poincaré
[MA, apartados 6.6.2 y 8.4, págs. 138 y 203]. Una órbita de periodo
$T$ da un punto y otra de periodo $2T$ da dos. Una órbita caótica
produce una nube de puntos sin repetición periódica.

<!-- lesson block: forced.ode -->

Cuando el péndulo da vueltas, el ángulo sin reducir puede crecer en
valor absoluto. Con `bound=1e6` se evita que XPPAUT detenga la
integración al superar `th` el límite predeterminado de 100.

**Mide el mayor exponente de Lyapunov.** Parte de dos estados separados
por una distancia pequeña $d_0$. Tras un periodo de la fuerza mide el
factor de crecimiento de la distancia. Devuelve el segundo estado a la
distancia $d_0$ conservando la dirección de la separación y repite.
La suma de los logaritmos de esos factores dividida por el tiempo total
estima el mayor exponente [MA, apartado 10.1, pág. 249].

<!-- lesson block: python -->

Al aumentar la fuerza, la órbita de periodo $T$ pierde estabilidad y
aparece una de periodo $2T$. En esa duplicación de periodo un
multiplicador de Floquet pasa por $-1$ [MA, apartado 9.1.2, pág. 227].
Las duplicaciones se suceden a intervalos cada vez menores hasta
alcanzar un régimen caótico. Es la *cascada de Feigenbaum*
[MA, apartado 10.3.1, págs. 266–267]. El exponente estimado para las
órbitas periódicas atractoras es negativo y para las caóticas es positivo.

**Qué cifras comparar.** Diferentes bibliotecas matemáticas pueden
redondear el último bit del seno de forma distinta. En las órbitas
caóticas esa pequeña diferencia se amplifica. En las filas periódicas
se reproduce el número de puntos. En las caóticas puede variar, aunque
se mantiene una nube de unos 80 a 100 y un exponente positivo cercano
a 0.1. Los valores del comentario corresponden al equipo en que se
preparó la práctica. Para comparar equipos, examina magnitudes promediadas
como el exponente de Lyapunov [MA, apartado 10.1, pág. 250].

XPPAUT ofrece también `forced.lyapunov()`, que sigue una perturbación
pequeña a lo largo de la trayectoria guardada. Aquí `th` puede acumular
miles de radianes. El redondeo del almacenamiento en precisión simple
puede alcanzar el tamaño de la perturbación y distorsionar el resultado.
Por eso el código recupera el estado final con toda su precisión tras
cada periodo. Con variables de tamaño moderado, como las de
[las ecuaciones de Lorenz](lorenz.md), puede usarse el estimador de XPPAUT.

**Dependencia sensible.** Parte del atractor y simula dos veces el
caso caótico cambiando el ángulo inicial en $10^{-6}$ radianes.

<!-- lesson block: python -->

En la ejecución de referencia la separación llegó a un radián en
$t=114$, cerca de la predicción $\ln(1/10^{-6})/\lambda_L\approx118$.
Al cambiar solo el redondeo se observaron tiempos entre 100 y 170.
Una pareja concreta se separa a una tasa que varía a lo largo de la
órbita. Tras ese intervalo, el carácter determinista de las ecuaciones
ya no basta para predecir una trayectoria a partir de la otra
[MA, apartado 10.1, pág. 249].

!!! note "Ejercicios"
    1. Construye un diagrama al aumentar lentamente la fuerza.
       Para `a0` de 1.0 a 1.5 en pasos de 0.01, simula 200 periodos
       desde el último estado del ensayo anterior. Representa las
       muestras estroboscópicas de `p` de los últimos 100 periodos
       frente a `a0`. Busca duplicaciones y ventanas periódicas.
    2. Para `a0=1.35`, ¿cuántos puntos estroboscópicos hay? ¿Cuánto
       vale el exponente de Lyapunov? ¿Qué hace `th`?
    3. Si la diferencia inicial es diez veces menor, ¿cuánto más
       tardará la separación en alcanzar un radián? Compruébalo con
       `b = forced.run(th=th + 1e-7, p=p, total=300)`.

??? success "Soluciones"
    1. Cada integración comienza al final de la anterior.

        <!-- lesson block: python -->

        En el barrido de referencia aparece un punto hasta 1.06, dos
        en 1.07 y cuatro en 1.08. Son dos duplicaciones de periodo.
        Desde 1.09 aparece una nube, con una ventana de periodo tres
        entre 1.12 y 1.14. El caos vuelve de 1.15 hasta cerca de 1.28.
        De 1.30 a 1.42 hay un punto, de 1.43 a 1.45 se observa periodo
        dos y cerca de 1.5 se recupera el caos. Para ciertas fuerzas
        coexisten varios atractores. La figura depende de los puntos
        de partida.
    2. Se observa un punto y un exponente de −0.25. Es una órbita
       periódica estable. El ángulo `th` decrece $2\pi$ en cada periodo
       de la fuerza. Hay una vuelta por periodo.
    3. Se esperan $\ln(10)/0.117\approx20$ unidades de tiempo más.
       Aquí se midieron 147 frente a 114, una diferencia de 33.
       Con cambios de redondeo se observan retrasos de unas 5 a 50
       unidades. Solo el promedio a largo plazo de la tasa de
       crecimiento da $\lambda_L$.

## Para continuar

- Explora el péndulo doble con `doubpend.ode`. En este sistema
  hamiltoniano las secciones de Poincaré muestran más caos al aumentar
  la energía [MA, apartado 10.2.4, págs. 258–265]. Compara con el
  caos disipativo de `lorenz.ode` y con `waterwheel.ode`, una rueda
  hidráulica de recipientes con fugas descrita por las mismas ecuaciones
  [MA, recuadro 8.2, pág. 191 y apartado 10.1, pág. 252] y [Strogatz, cap. 9].
- Los ejemplos `pend.ode`, `invpend.ode` y `forcpend.ode` permiten
  visualizar el movimiento con archivos `.ani`.
- La editorial de [MA] ofrece programas de MATLAB para los capítulos
  8 a 10 sobre estos ejemplos.
- La [guía de AUTO](manual/auto.md) explica los puntos
  de ramificación, los de Hopf y la continuación de órbitas periódicas.
  La [guía de análisis](python/analysis.md) trata los espectros,
  el exponente de Lyapunov y el periodo de los ciclos límite.
- Usa estas ideas para analizar el [vuelo de una cometa](cometa.md).

## Referencias

- **[MA]** Sanz Recio, F. J. y Sánchez Arriaga, G. (2019). *Mecánica
  analítica: lagrangiana, hamiltoniana y sistemas dinámicos*. McGraw-Hill/
  Interamericana de España. ISBN 978-84-486-1539-0 (papel),
  978-84-486-1541-3 (electrónico). Capítulos 8 sobre soluciones regulares,
  9 sobre bifurcaciones y métodos aproximados y 10 sobre caos determinista.
- Landau, L. D. y Lifshitz, E. M. (1976). *Mechanics*, 3.ª edición
  (*Course of Theoretical Physics*, vol. 1). Butterworth-Heinemann.
  ISBN 978-0-7506-2896-9. El capítulo V incluye resonancia paramétrica,
  oscilaciones no lineales y movimiento en un campo que oscila rápidamente.
- Strogatz, S. H. (2024). *Nonlinear Dynamics and Chaos: With Applications
  to Physics, Biology, Chemistry, and Engineering*, 3.ª edición. CRC Press.
  ISBN 978-0-367-02650-9. Capítulo 3 sobre la cuenta en el aro con fuerte
  amortiguamiento, capítulo 7 sobre oscilaciones de relajación y capítulo
  9 sobre las ecuaciones de Lorenz y la rueda hidráulica caótica.
