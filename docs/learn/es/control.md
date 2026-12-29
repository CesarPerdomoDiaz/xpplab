# Control de un equilibrio inestable

¿Cómo mantener un péndulo en la posición invertida? ¿Cómo conservar un
régimen de un reactor químico del que el sistema se aleja espontáneamente?
En ambos casos se desea estabilizar un equilibrio mediante una entrada,
el par aplicado al péndulo o la temperatura del refrigerante. El reto es
decidir qué valor debe tomar la entrada según el estado que medimos.

La **realimentación de estados** permite diseñar esa ley a partir del
modelo linealizado [AM, cap. 7] y [FPE, cap. 7]. En ambos ejemplos vas a
linealizar, comprobar la controlabilidad, asignar los polos, calcular la
ganancia óptima del regulador lineal cuadrático (LQR) y probar el lazo
cerrado en el modelo no lineal.

Abre la pregunta de cada ejemplo para descargar el modelo y el cuaderno.
Guarda cada fichero con el nombre que figura en su primera línea.
Ejecuta los fragmentos de Python en orden, en una misma sesión. Las
instrucciones de los cuadernos están en español. Los comandos, las
etiquetas de las figuras y los comentarios del código se conservan en
inglés. Los números de los comentarios sirven de referencia.

## Teoría de la realimentación de estados

**Linealización.** Considera $\dot x=f(x,u)$, con equilibrio $x^*$ para
la entrada nominal $u_0$. Escribe $x=x^*+\delta x$ y $u=u_0+\delta u$.
Cerca del equilibrio se cumple, a primer orden,

$$
\delta\dot x=A\,\delta x+B\,\delta u.
$$

La matriz $A$ es el jacobiano de $f$ respecto al estado y $B$ es la
derivada respecto a las entradas. En XPP Lab eliges como entradas uno o
varios parámetros del modelo por su nombre.

**Controlabilidad.** En un sistema lineal de $n$ estados, las entradas
permiten alcanzar cualquier estado si la matriz
$[B, AB, \dots, A^{n-1}B]$ tiene rango $n$ [AM, cap. 7]. Si el rango es
menor, hay polos que no se pueden mover con realimentación de estados.

**Asignación de polos.** La ley $\delta u=-K\,\delta x$ da el lazo
cerrado $\delta\dot x=(A-BK)\,\delta x$. Si el par $(A,B)$ es
controlable, puedes elegir $K$ para asignar los autovalores de $A-BK$.
Los complejos han de aparecer por pares conjugados. El equilibrio
lineal es asintóticamente estable si todos los autovalores tienen parte
real negativa [AM, cap. 7].

**LQR.** Otra forma de hallar $K$ consiste en penalizar las desviaciones
del estado y el esfuerzo de control con el coste

$$
\int_0^\infty \left(\delta x^T Q\,\delta x+\delta u^T R\,\delta u\right)\,dt.
$$

En estos ejemplos la ley óptima $\delta u=-K\,\delta x$ se obtiene de
la ecuación algebraica de Riccati [AM, cap. 7] y [FPE, cap. 7]. Un peso
mayor en $Q$ penaliza más el error de estado. Un $R$ grande encarece la
entrada.

**Validez local.** La ganancia se calcula con el modelo lineal y se
aplica al no lineal. La estabilidad local solo garantiza la convergencia
cerca de $x^*$. El método `valid_radius` estima la región en la que la
aproximación lineal resulta precisa. Para un estado inicial más alejado,
comprueba la respuesta con el modelo completo.

## Ejemplo 1. Un péndulo invertido

<!-- worked comparison: upright -->

Usa un péndulo de longitud y masa unidad con rozamiento `c` y un motor que
aplica un par `u` en el punto de suspensión. El ángulo `th` vale cero
cuando el péndulo está invertido y la gravedad lo aleja de esa posición.
Guarda este `pend.ode` en una carpeta distinta de la que uses para el
[péndulo de mecánica](mecanica.md#el-pendulo). Los dos ejemplos miden
el ángulo desde posiciones opuestas.

<!-- lesson block: pend.ode -->

Sin par, la posición invertida es un punto de silla. Si sueltas el
péndulo desde `th=0.5`, cae y termina cerca de la posición colgante,
con `th` próximo a $\pi$.

<!-- lesson block: python -->

**Linealiza** en la posición invertida y toma el par como entrada.

<!-- lesson block: python -->

El autovalor positivo determina el crecimiento de una inclinación pequeña
en la dirección inestable, aproximadamente $e^{0.905t}$. En la aplicación
abre `pend.ode`, fija `th=0` y `w=0` y ejecuta `linearize at ic inputs u`.
Verás $A$, $B$, los autovalores en el plano complejo y el resultado de
la prueba de controlabilidad.

**Comprueba el rango** de $[B,AB]$.

<!-- lesson block: python -->

El rango vale dos. El par permite controlar ambos estados y asignar
los dos polos.

**Elige los polos** $-2+i$ y $-2-i$. La respuesta lineal oscilará
con una envolvente proporcional a $e^{-2t}$.

<!-- lesson block: python -->

Comprueba la ganancia a mano. Si
$\delta u=-(k_1\,\delta x_1+k_2\,\delta x_2)$, el polinomio característico
de $A-BK$ es $s^2+(c+k_2)s+(k_1-1)$. El par elegido da $s^2+4s+5$.
Por tanto, $k_2=4-c=3.8$ y $k_1=6$. En el escritorio ejecuta
`poles -2+1i -2-1i`.

**Prueba LQR.** Da al ángulo un peso diez veces mayor que a la velocidad
angular y al par un peso unidad.

<!-- lesson block: python -->

En el escritorio, ejecuta `lqr Q 10 1 R 1`. En este ejemplo LQR pide
una ganancia menor que la del diseño anterior. Los polos resultan de
los pesos elegidos.

**Cierra el lazo.** El método `closed_loop` sustituye el par por
$u=u_0-K(x-x^*)$, escribe el modelo modificado y lo carga. Conserva las
condiciones iniciales, los ajustes y la dinámica no lineal completa.

<!-- lesson block: python -->

En la aplicación, `closedloop` usa la última ganancia calculada. Si has
seguido el orden anterior, será la de LQR. El fragmento de Python usa
`K`, la ganancia de la asignación de polos. Para comparar exactamente
ambos recorridos, vuelve a ejecutar `poles -2+1i -2-1i` antes de
`closedloop`. La curva continua muestra el ángulo que decae hacia cero.

¿Funciona la ganancia diseñada para inclinaciones pequeñas si se parte
de `th=3`, cerca de la posición colgante? Compruébalo con el modelo
no lineal.

<!-- lesson block: python -->

El péndulo vuelve a la posición invertida. Al inicio se exige un par
de magnitud $3k_1=18$. Este modelo no incluye saturación del motor.

!!! note "Ejercicios"
    1. Asigna los polos reales $-1$ y $-1.5$ y después el par
       $-4+4i$, $-4-4i$. ¿Cómo cambian las ganancias y el par máximo
       para `th=0.5`? ¿Qué exige del motor una respuesta más rápida?
    2. Usa `Q=[10, 1]` y calcula LQR para `R=0.01`, `1` y `100`.
       ¿Qué diseño pide la actuación más suave?
    3. Fija `u=0`, `th=0.001` y `w=0`. Simula en lazo abierto. ¿Cuánto
       tarda el ángulo en crecer de 0.01 a 0.1? Compara el intervalo
       con $\ln(10)$ dividido por el autovalor positivo.

??? success "Soluciones"
    1. El par real da $s^2+2.5s+1.5$ y requiere $k_1=2.5$, $k_2=2.3$.
       El par rápido exige $k_1=33$ y $k_2=7.8$. Los pares máximos al
       partir de `th=0.5` son 1.25 para los polos reales, 3.0 para el
       par del ejemplo y 16.5 para el rápido. La rapidez se paga con
       un par mayor.
    2. Para `R=0.01` se obtiene `K=[32.64, 12.66]`. Para `R=1`,
       `[4.317, 2.910]`. Para `R=100`, `[2.049, 1.837]`. El último
       controlador es el más suave y sus polos son más lentos.
    3. Se miden 2.55 unidades de tiempo frente a
       $\ln(10)/0.905\approx2.54$.

## Ejemplo 2. Un reactor inestable

<!-- worked comparison: cstr -->

En un reactor continuo de tanque agitado tiene lugar una reacción
exotérmica de primer orden. Usa el modelo adimensional de Uppal, Ray y
Poore [UR] con parámetros elegidos para que haya tres estados
estacionarios. El estado contiene la conversión `x1` y la temperatura
`x2` respecto a la alimentación. La entrada `uc` es la desviación de la
temperatura del refrigerante respecto a su valor nominal.

<!-- lesson block: cstr.ode -->

Los estados de temperatura más baja y más alta son estables. El estado
intermedio es un punto de silla, con conversión próxima al 45 %. Busca
esa solución con el método de Newton a partir de una estimación cercana.

<!-- lesson block: python -->

Repite desde dos puntos próximos a los estados frío y caliente.
Calcula la distancia de cada equilibrio al punto de silla.

<!-- lesson block: python -->

Sin control, al partir de $(0.5,3.0)$ la trayectoria se aleja del estado
intermedio y alcanza el caliente, con `x2` próximo a 4.7.

<!-- lesson block: python -->

Linealiza respecto a la temperatura del refrigerante y verifica la
controlabilidad.

<!-- lesson block: python -->

El refrigerante actúa directamente sobre la temperatura y esta afecta a
la conversión. De ese modo la entrada alcanza ambos estados. El radio de
validez estimado, cerca de 0.06, es mucho menor que las distancias a los
otros puntos estacionarios.

Asigna primero los polos $-1$ y $-1.5$. Calcula después la ganancia LQR
con los mismos pesos que en el ejemplo del péndulo. Simula en lazo
cerrado desde el mismo estado inicial del ensayo sin control.

<!-- lesson block: python -->

Desde $(0.5,3.0)$ se alcanza ahora el estado intermedio $(0.4472,2.7517)$.
En la aplicación, carga `cstr.ode` e introduce 0.45 y 2.7 como valores
iniciales. Ejecuta `eq`, `linearize at eq inputs uc`, `lqr Q 10 1 R 1`
y `closedloop`.

El archivo de lazo cerrado se encuentra en `closed.path`. La entrada
deja de figurar entre los parámetros. Una línea la define en función
del estado.

<!-- lesson block: python -->

El archivo guarda los coeficientes con toda su precisión. El comentario
los redondea para mostrar la ley $\mathrm{uc}=0-K(x-x^*)$. Observa el
signo de la ganancia. Si aumenta la temperatura y mantenemos fija la
conversión, `uc` disminuye. El refrigerante más frío tiende a corregir
esa subida.

!!! note "Ejercicios"
    1. Parte de $(0.2,1.0)$ y después de $(0.9,8.0)$. En lazo abierto,
       el primer punto pertenece a la cuenca fría y el segundo a la
       caliente. ¿Se alcanza el estado intermedio en lazo cerrado?
    2. Cambia los pesos a `Q=[1000, 1]`. ¿Qué ocurre con la ganancia y
       los polos?
    3. Ejecuta `linearize` sin `inputs`. ¿Qué sucede al llamar después a
       `place_poles`?

??? success "Soluciones"
    1. Las dos trayectorias llegan al estado intermedio. El radio 0.06
       estima la región de precisión de la aproximación lineal. En estas
       simulaciones la realimentación funciona desde mucho más lejos.
    2. La ganancia sobre la conversión pasa de −10.56 a −6.22 y la de
       temperatura sube de 4.17 a 8.12. Los polos $-1.39\pm1.19i$ dan
       una respuesta más rápida y oscilatoria que con `Q=[10, 1]`. La
       corrección depende más de la temperatura medida. El refrigerante
       modifica esa variable, que a su vez afecta a la conversión por
       medio de `A[0, 1]=0.346`.
    3. Aparece un `ValueError`. Sin entradas elegidas no se pueden
       asignar los polos.

## Para continuar

- Explora la biestabilidad en [química](quimica.md) y el péndulo en
  [mecánica](mecanica.md).
- [Descarga el cuaderno de control de Morris y Lecar](cuadernos/03_control.ipynb){ download="03_control.ipynb" }
  para usar la corriente aplicada como entrada.
- La [referencia de comandos](../../manual/commands.md) en inglés explica
  `linearize`, `poles`, `lqr`, `locus gain` y `closedloop`. Usa `locus gain`
  para ver cómo se desplazan los polos al aumentar la ganancia.
- Consulta en la [API de Python](../../python/reference.md) en inglés
  `Linearization`, `place_poles`, `lqr`, `closed_loop` y `root_locus`.

## Referencias

- **[AM]** Åström, K. J. y Murray, R. M. (2021). *Feedback Systems: An
  Introduction for Scientists and Engineers*, 2.ª edición. Princeton
  University Press. Capítulo 7 sobre alcanzabilidad, realimentación de
  estados, asignación de polos y regulador lineal cuadrático.
- **[FPE]** Franklin, G. F., Powell, J. D. y Emami-Naeini, A. (2019).
  *Feedback Control of Dynamic Systems*, 8.ª edición. Pearson. Capítulo 7
  sobre diseño en el espacio de estados.
- **[UR]** Uppal, A., Ray, W. H. y Poore, A. B. (1974). On the dynamic
  behavior of continuous stirred tank reactors. *Chemical Engineering
  Science* 29, 967–985.
