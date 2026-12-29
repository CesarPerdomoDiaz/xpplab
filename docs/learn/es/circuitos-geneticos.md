# Circuitos genéticos

¿Cómo puede la represión generar memoria en un modelo y oscilaciones en
otro? Compara dos sistemas adimensionales de ecuaciones diferenciales.
Cada variable representa una actividad no negativa. La producción
disminuye al aumentar la entrada y la pérdida es proporcional a la
actividad. Los parámetros definen ejemplos matemáticos sin calibración
para un organismo concreto.

[Descarga el interruptor](../../gallery/models/toggle_switch.ode){ .md-button download="toggle_switch.ode" }
[Descarga el represilador](../../gallery/models/repressilator.ode){ .md-button download="repressilator.ode" }
[Descarga el experimento en Python](../files/gene-circuits.py){ .md-button download="gene-circuits.py" }

Los cuadernos de las comparaciones incluyen el modelo y las instrucciones
en español. Las figuras y la salida de Python conservan las etiquetas en inglés.

## ¿Puede el interruptor recordar dos estados iniciales?

<!-- worked comparison: toggle_switch -->

Las actividades se inhiben mutuamente.

$$
\dot x=\frac{a}{1+y^2}-x,\qquad \dot y=\frac{b}{1+x^2}-y.
$$

Con $a=b=4$, parte de $(0.2,3)$ e intercambia después las condiciones
iniciales. ¿Qué actividad domina en cada caso? En el
[laboratorio del navegador](laboratorio.md), elige **Archivo .ode local o código**,
abre `toggle_switch.ode`, inspecciónalo y simula hasta 30 con paso 0.02.
Compara las dos trayectorias en el plano $(x,y)$. En el escritorio, abre
**Models > Classics**, carga el ejemplo y muestra las nulclinas.

Los valores finales bajo y alto de $x$ son aproximadamente 0.268 y 3.732.
La reflexión respecto a $x=y$ intercambia los dos equilibrios atractores.
En la diagonal hay otro equilibrio, cerca de $(1.379,1.379)$. Es un punto
de silla. Una trayectoria iniciada exactamente en la diagonal puede
acercarse a él.

Fija $b=4$ y varía $a$. En equilibrio, $y=b/(1+x^2)$ y
$a=x[1+b^2/(1+x^2)^2]$. Hay un pliegue donde se anula la derivada de
esta última expresión respecto a $x$. Continúa los equilibrios en $a$
y representa $x$ en el eje vertical. AUTO detecta dos pliegues, cerca
de 3.229 y 5.796. Entre ambos hay dos atractores y un punto de silla.
Si aumentas $a$ desde la rama baja, el salto tiene lugar en un pliegue
distinto del que encuentras al disminuir $a$ desde la rama alta.

<!-- lesson block: python -->

En el escritorio, fija $a=0.05$, $x=0.01$ e $y=4$. Busca el equilibrio
más cercano y comienza la continuación en `a` con los límites y los
pasos del código. Examina los dos puntos `LP`. En Python,
`switch_branch.plot("X")` muestra el mismo diagrama.

## ¿Cuándo empieza a oscilar un anillo de represión?

<!-- worked comparison: repressilator -->

Define $h(s)=a/(1+s^3)$ y conecta los tres niveles en un anillo.

$$
\dot x=h(z)-x,\qquad \dot y=h(x)-y,\qquad \dot z=h(y)-z.
$$

El equilibrio simétrico $x=y=z=q$ cumple $a=q(1+q^3)$. Si
$k=-h'(q)=3q^3/(1+q^3)$, el autovalor real es $-1-k$ y el par complejo
es $-1+k/2\pm i\sqrt{3}k/2$. La parte real del par cambia de signo
cuando $k=2$. Se predice una bifurcación de Hopf en
$a=3\sqrt[3]{2}\approx3.780$ con periodo inicial
$2\pi/\sqrt{3}\approx3.628$.

Abre `repressilator.ode` en el navegador. Simula primero con $a=2$ y
después con $a=5$. Conserva los valores iniciales asimétricos del
archivo, el tiempo final 150 y el paso 0.02. ¿Se atenúan los máximos
sucesivos o se mantienen? Si partes de tres niveles idénticos, la
solución permanece en el subespacio simétrico y puede ocultar la
inestabilidad. La comparación de la tabla usa $a=4.6$ para el segundo
ensayo. Distingue ese valor de los dos que pruebas en el navegador.

<!-- lesson block: python -->

En AUTO, parte del equilibrio simétrico para $a=2$, continúa en `a`,
elige el punto `HB` y sigue las órbitas periódicas. Representa el
máximo y el mínimo de $x$ al crecer la amplitud. La rama periódica
estable nace hacia valores mayores de $a$. En Python, compara
`cycle.period` y los extremos del ciclo con las últimas oscilaciones de
`trajectory` al mismo valor del parámetro.

## Ejercicio

Cambia el tiempo final a 75. Estima el periodo a partir de los últimos
máximos consecutivos del CSV del navegador. Repite con paso 0.01 y usa la
misma ventana de observación. ¿Cuánto cambia la estimación? Para el
interruptor, predice qué atractor sobrevive al salir del intervalo de
biestabilidad por cada extremo. Prueba las dos condiciones iniciales y
guarda los ajustes, los CSV y tus predicciones.
