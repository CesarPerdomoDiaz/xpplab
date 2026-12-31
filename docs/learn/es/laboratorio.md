---
template: simulation.html
---

# Laboratorio de simulación

Elige un modelo, cambia un parámetro o el estado inicial y pulsa **Simular**.
XPPAUT calcula la trayectoria en este dispositivo. Descarga el modelo con
los ajustes de la simulación para repetirla en el escritorio o en Python.

Para variar dos entradas a la vez,
[compara las trayectorias de un mapa de parámetros](mapas-de-parametros.md).

<!-- simulation panel -->

## Compara trayectorias

En la [práctica de crecimiento logístico](primer-modelo.md), compara los
valores del CSV en $t=0$, $1$ y $2$ con la tabla de la solución exacta.
Elige otro modelo en la [lista de prácticas](practicas.md).

La primera gráfica muestra la evolución temporal. Elige **Ninguna** en la
segunda serie para ver una sola curva. Si hay dos o más variables de salida,
puedes elegir los ejes del retrato de fases. Los selectores cambian la vista
sin volver a integrar. **Exportar CSV** guarda todas las columnas.

Prueba el [atractor de Lorenz](lorenz.md). Fija el tiempo final en 40 y el
paso en 0.01. Elige **X** en el eje horizontal y **Z** en el vertical. Cambia el eje
vertical a **Y** para observar la misma trayectoria desde otra dirección.
En la [práctica de ecología](ecologia.md#dos-umbrales-en-una-plaga-forestal),
compara tres densidades iniciales cercanas a un equilibrio inestable.
¿Cuál permanece allí? ¿Hacia qué equilibrio evoluciona cada una de las otras dos?

Cada ejecución admite hasta 8000 intervalos de salida y ocho segundos de
cálculo. CVODE elige sus propios pasos internos. Para resolver una oscilación
rápida, reduce el paso de salida y acorta el intervalo. En un modelo local,
`@ tol=1e-6,atol=1e-9` fija las tolerancias relativa y absoluta. La opción
`cvodeold=1` reproduce la asignación histórica invertida. Comprueba los
valores efectivos en el mensaje de la simulación.

## Lee un campo de direcciones

[Abre el oscilador armónico con su campo](laboratorio.md?lesson=direction-field).
Sus ecuaciones son $X'=Y$ e $Y'=-\omega^2 X$. Con $\omega=1$, las flechas
en $(1,0)$ y $(0,1)$ deben apuntar hacia abajo y hacia la derecha,
respectivamente. Toca la gráfica para comprobar las derivadas. También
puedes enfocar la gráfica, pulsar **Inicio** y después pulsar cuatro
veces **Derecha** o **Arriba**.

1. Selecciona $(0,1)$, pulsa **Usar como inicio** y fija `omega` en 2.
2. Pulsa **Simular**. La cantidad $\omega^2 X^2+Y^2$ se conserva porque
   los dos términos de su derivada se cancelan. Predice los máximos de
   $|X|$ e $|Y|$ y compruébalos en la trayectoria. Deben ser $1/2$ y $1$.
3. Compara las derivadas en $(0,1)$ y $(1,0)$. Sus magnitudes son ahora
   1 y 4. Las flechas tienen igual longitud para mostrar la dirección.
   **CSV del campo** guarda las 289 velocidades en el orden del modelo.

También puedes activar **Mostrar campo de direcciones** en el péndulo,
el aro giratorio, el oscilador radial y el modelo de Wilson y Cowan.
Elige dos ejes distintos. Una derivada pequeña en un punto de la malla
no basta para determinar la estabilidad.
**Mostrar nulclinas** añade las curvas donde se anula una derivada.
Compara dos mallas en la [práctica de Wilson y Cowan](neurociencia.md#donde-deja-de-cambiar-cada-poblacion).

### Comprueba un candidato a equilibrio

Selecciona un punto del campo y pulsa **Comprobar equilibrio**. XPPAUT
inicia el método de Newton en ese punto. Puede converger a un punto
lejano o fallar. La evidencia numérica compara los autovalores obtenidos
con un cálculo independiente. Al mover la selección se borra el resultado.

1. Elige **Péndulo no lineal**, fija `damping` en 0.2 y pulsa **Simular**.
   Muestra el campo, enfoca la gráfica y pulsa **Inicio**. Comprueba el
   origen. Sus autovalores son $-0.1 \pm i\sqrt{0.99}$, por lo que las
   perturbaciones pequeñas se amortiguan.
2. Fija `damping` en 2 y repite. Ambos autovalores valen $-1$. El
   decaimiento es claro incluso si el redondeo impide distinguir
   numéricamente el tipo de par.
3. Elige **Cuenta en un aro giratorio**, fija `spin` en 1 y `drag` en 0.8,
   simula y muestra el campo. Pulsa **Inicio** y dos veces **Derecha**
   para partir de $(\pi/4,0)$. Comprueba el candidato, pulsa
   **Refinar una vez** y repite el refinamiento. Cerca de cero,
   $\sin\theta(\cos\theta-1)$ se comporta como $-\theta^3/2$. Un residuo
   diminuto puede coexistir con un error mucho mayor en $\theta$.
   Examina la corrección escalada antes de confiar en el candidato.

**Descargar evidencia JSON** guarda el modelo, la muestra de partida,
los resultados de Newton y las comprobaciones numéricas. Cada
refinamiento parte del candidato anterior. **Usar candidato** copia
el estado verificado dentro del intervalo permitido a los controles.
Vuelve a simular para trazar una nueva trayectoria.

## Sigue una silla en ambos sentidos del tiempo {#saddle}

Cerca de un punto de silla, una perturbación puede crecer o reducirse según
su dirección. ¿Qué recta conduce al origen? Esta práctica usa otro modelo y
conserva la simulación anterior.

<!-- saddle panel -->

1. Elige **Silla inclinada** y pulsa **Calcular ramas**. El sistema es
   $X'=X+4Y$, $Y'=-2Y$. Su jacobiano transforma $(1,0)$ en el mismo vector
   y $(-4,3)$ en $-2(-4,3)$. Estos **autovectores derechos** dan las dos
   rectas de movimiento. En cada recta las dos perturbaciones iniciales
   tienen sentidos opuestos. Usa las flechas en **Muestra guardada** o
   pulsa **Inicio** y **Fin**.
2. En $Y=0$ la perturbación crece como $e^t$. En $3X+4Y=0$ varía como
   $e^{-2t}$. ¿Por qué se alejan del origen ambas trazas? El integrador
   recorre la recta estable **hacia atrás en el tiempo** desde una pequeña
   perturbación. Lee esas muestras en orden inverso para observar cómo
   se acerca al origen al avanzar el tiempo.
3. Cambia a **Mapa con cambio de signo**. En cada iteración $X$ se reduce
   a la mitad e $Y$ pasa a ser $-2Y$. Predice el signo de cada variable en la tercera
   iteración. El punto fijo es una silla porque un multiplicador tiene
   módulo menor que uno y el otro mayor que uno. Para alejarse del origen
   por la recta estable haría falta el mapa inverso. Un paso negativo no
   invierte el mapa.
4. Prueba el **límite de amplitud**. Compara el último tiempo guardado,
   la parada del integrador y el final solicitado. Si se detiene antes,
   la traza es parcial. El **oscilador sin amortiguamiento** tiene
   autovalores imaginarios puros. La comprobación lineal de estabilidad
   no permite afirmar que sea un punto de silla.

El CSV guarda las muestras en el orden de integración. El modelo ODE
contiene las ecuaciones. El JSON también recoge el límite de amplitud,
el punto de partida, los espectros original y verificado y los diagnósticos
del motor. Usa el programa de Python con tu propio JSON y la API 37 o
posterior del motor de XPP Lab. Cada traza finita describe solo esa
ejecución. Relaciona las direcciones locales con
[las separatrices del péndulo](mecanica.md).

## Mide un periodo

En el oscilador armónico, con $X(0)=1$ e $Y(0)=0$, la solución es
$X(t)=\cos(\omega t)$. El tiempo entre dos máximos es $2\pi/\omega$.
Duplica `omega`, estima el periodo en el CSV y comprueba la predicción.
Repite con CVODE. Descarga el modelo junto a este programa para repetir
el cálculo en Python.

```python
import xpplab as xs

with xs.load("harmonic.ode") as modelo:
    modelo.run().to_csv("harmonic-python.csv")
```

## Itera un mapa

En el mapa de Hénon, dos iteraciones desde $(0,0)$ dan $(1,0)$ y
$(-0.4,0.3)$. Prueba con 1000 iteraciones. El CSV incluye el estado
inicial en `T=0` y una fila por iteración. Para mapas de una variable,
practica con el [diagrama de telaraña](mapas.md).

## Abre tu propio modelo

Selecciona **Archivo .ode local o código**, abre un archivo UTF-8 o pega
el código y pulsa **Inspeccionar modelo**. Comprueba las condiciones
iniciales y los parámetros. Ajusta el tiempo de integración y el método o
el número de iteraciones y pulsa **Simular**.

Si el archivo está vacío, supera el límite, no se puede leer o contiene
texto UTF-8 no válido, se conservan el código y el último CSV disponible.
Si editas el código durante la lectura, se conserva tu edición. Para
descartar los cambios puedes volver a abrir el mismo archivo. Comprueba
el modelo después de abrirlo. El laboratorio rechaza constantes numéricas
que se desbordan o que redondean a cero un coeficiente no nulo. Usa una
sola variante de cada tolerancia, por ejemplo `tol` o `toler`.

Para repetir una simulación descargada, abre el archivo y pulsa **Aplicar
ajustes del archivo**. Se copian las opciones `total`, `dt` y `meth` en los
controles. En mapas, `total` indica el número de iteraciones y `dt` debe
valer uno. Los ajustes ausentes conservan su valor actual. Revisa los
controles antes de simular. Si una opción está repetida, se excede un
límite o aparece una directiva no admitida, los ajustes no cambian.
Prueba a guardar el oscilador armónico con un paso de 0.02 y un tiempo
final de 10. Ábrelo como modelo local y compara las 501 filas del CSV.

Prueba el [oscilador amortiguado](../../gallery/models/oscillator.ode){ download="oscillator.ode" }
con **Aplicar ajustes del archivo**. La simulación llega a 50 con un paso
de 0,01 y guarda 5001 muestras. Las opciones de escritorio `xp`, `yp`,
`xlo`, `xhi`, `ylo` e `yhi` solo definen la vista. El mensaje indica
cuáles se omiten en la simulación y el archivo descargado. Elige los
ejes en las gráficas. Para [Wilson y Cowan](neurociencia.md), usa el
[archivo para el navegador](../files/wilson-cowan-browser.ode){ download="wilson-cowan-browser.ode" }
para respetar el límite de pasos.

Usa ecuaciones diferenciales explícitas o mapas discretos, declaraciones
numéricas `par` e `init`, cantidades fijas y salidas `aux`. Termina con
`done`. En mapas, escribe cada actualización como `x(t+1)=...`. Todas
usan el estado anterior. El archivo exportado indica `meth=discrete` y
`dt=1`. No se admiten archivos auxiliares, inclusiones, tablas, matrices
ni eventos. El límite es de 16 KiB, 160 líneas, 480 caracteres por línea,
ocho estados, 32 parámetros y 16 columnas de salida además del tiempo.
Si falla el cálculo, consulta el mensaje en español y despliega el
diagnóstico original de XPPAUT para ver los detalles del motor.

Para seguir equilibrios u órbitas periódicas al variar un parámetro,
abre el [laboratorio de bifurcaciones](bifurcaciones.md).
