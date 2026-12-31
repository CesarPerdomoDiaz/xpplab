# Cuatro experimentos de dinámica

[Videoteca](videoteca.md)

Haz una predicción, simula y comprueba un resultado. Los vídeos se abren
en YouTube. Puedes hacer los cuatro experimentos sin verlos.

## 1. ¿Hasta cuándo coinciden las predicciones? {#part-1}

[Ver el péndulo doble en YouTube · Audio en inglés](https://www.youtube.com/watch?v=NZEV180gMWU)

Dos ángulos describen la posición del péndulo. Para predecir su movimiento
también hacen falta las dos velocidades angulares. Investiga el efecto del
estado inicial en otro sistema, el [modelo de convección de Lorenz](lorenz.md).

1. [Abre Lorenz en el navegador](laboratorio.md?lesson=lorenz). Parte de
   $(1,1,1)$ con RK4, paso 0.01 y tiempo final 40. Exporta el CSV.
2. Cambia solo el valor inicial de **X** a 1.00001. Vuelve a simular y exporta.
3. Para un mismo instante calcula la distancia
   $d=\sqrt{(\Delta X)^2+(\Delta Y)^2+(\Delta Z)^2}$.

**Comprueba el resultado.** La distancia inicial $d$ es de unos $10^{-5}$.
En $t=20$ vale aproximadamente $0.011$, unas mil veces más. Repite con
paso 0.005. A largo plazo influyen el redondeo y el paso. La separación
de dos trayectorias por sí sola no demuestra el caos.

## 2. ¿Hacia dónde cae el lápiz? {#part-2}

[Ver el lápiz en equilibrio en YouTube · Audio en inglés](https://www.youtube.com/watch?v=PW4pZIWf0oU)

Una varilla homogénea de longitud $L=0.19$ m gira sin rozamiento alrededor
de un extremo. Para ángulos pequeños $u$ respecto a la vertical invertida,
$\ddot u\approx 3gu/(2L)$. Con $g=9.81$ m/s², la tasa de crecimiento es
$\sqrt{3g/(2L)}\approx8.80$ por segundo. La otra tasa es $-8.80$.
Con la velocidad inicial adecuada, la desviación puede disminuir.

[Abre el experimento de la silla](laboratorio.md#saddle). Elige
**Silla inclinada** y pulsa **Calcular ramas**. Este modelo lineal más
sencillo usa $X'=X+4Y$, $Y'=-2Y$. Antes de mover **Muestra guardada**,
predice si la rama estable se acercará al origen o se alejará.

**Comprueba el resultado.** La traza es $1-2=-1$ y el determinante es
$-2$. Los autovalores tienen signos opuestos. En la recta $3X+4Y=0$, la distancia al
origen disminuye como $e^{-2t}$ al avanzar el tiempo. En la gráfica, la rama
estable se aleja porque la integración se realiza hacia atrás. Recorre
las muestras en orden inverso para ver cómo se acerca.

[Prueba dos estados iniciales a ambos lados de una frontera entre cuencas](horquilla.md).
Observa cómo dos pequeñas perturbaciones pueden llevar a atractores distintos.

## 3. ¿Pueden dos sistemas estables producir crecimiento? {#part-3}

[Ver la conmutación en YouTube · Audio en inglés](https://www.youtube.com/watch?v=4UH9TljcPI0)

Para $\dot z=Az$ o $\dot z=Bz$ con $z=(x,y)^T$, toma

$$
\begin{aligned}
A&=\begin{pmatrix}-0.1&1\\-4&-0.1\end{pmatrix},\\[4pt]
B&=\begin{pmatrix}-0.1&4\\-1&-0.1\end{pmatrix}.
\end{aligned}
$$

Prueba el método directo de Lyapunov. Deriva $V_A=4x^2+y^2$ en el
modo $A$ y $V_B=x^2+4y^2$ en el modo $B$. En cada caso se obtiene
$\dot V=-0.2V$. ¿Cómo cambia el valor de $V$ al pasar de un modo al otro?

[Descarga los dos modos](../files/course-switch.ode){ download="course-switch.ode" }
y [abre el laboratorio](laboratorio.md). Elige **Archivo .ode local o código**,
abre el archivo y pulsa **Inspeccionar modelo** y **Aplicar ajustes del archivo**.
Una unidad de tiempo en pantalla equivale a $\pi/4$ en las ecuaciones anteriores.

1. Simula $A$ (`k=1`) desde $(1,0)$ hasta el tiempo 1 en pantalla.
   Entre los ejes se cumple $xy<0$. Debes llegar a $(0,-2e^{-\pi/40})$.
2. Al cruzar el eje, cambia dos líneas del código a `par k=4` e
   `init x=0,y=-1.84893`. Simula $B$ otra unidad. Ahora $xy>0$ entre los ejes.

**Comprueba el resultado.** Llegarás a $(-4e^{-\pi/20},0)\approx(-3.41854,0)$.
Al cambiar de modo en esos cruces, el valor de la nueva forma cuadrática
es cuatro veces el de la anterior. Cada par de etapas multiplica la distancia
al origen por 3.41854, aunque el movimiento decae en cada modo por separado.

## 4. ¿Se recupera el ritmo? {#part-4}

[Ver el ciclo límite en YouTube · Audio en inglés](https://www.youtube.com/watch?v=cxIJp0ttWbE)

[Descarga el oscilador](../files/course-cycle.ode){ download="course-cycle.ode" }
y [ábrelo en el laboratorio](laboratorio.md) como en la parte 3. Sus ecuaciones
son $\dot x=4(x-x^3/3-w)$ y $\dot w=(x+0.8)/4$.

1. Simula desde $(0,0)$ hasta el tiempo 72 con paso 0.01. Exporta el CSV.
   En cada cruce ascendente de $X=0$, anota el tiempo de la primera muestra positiva.
2. En el código, escribe `init x=2,w=0` y vuelve a simular. Compara los retratos de fases y los
   intervalos entre cruces ascendentes consecutivos.

**Comprueba el resultado.** Los dos últimos cruces se producen cerca de
47.52 y 60.89 en el primer caso, y de 52.25 y 65.62 en el segundo.
Ambas diferencias valen 13.37. Las trayectorias se acercan a la misma
curva cerrada con un desfase. [Explora el reloj radial](fase.md#explora-el-reloj-radial)
para ver esta diferencia en un sistema con solución exacta.
Compara este ritmo sostenido con las [oscilaciones de un resorte amortiguado](amortiguamiento.md).
¿En qué retrato de fases se acerca la trayectoria a un punto?
