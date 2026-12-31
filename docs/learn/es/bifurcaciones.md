---
template: continuation.html
---

# Laboratorio de bifurcaciones

Sigue equilibrios y órbitas periódicas al variar un parámetro. Este laboratorio
experimental ejecuta el motor de continuación de XPPAUT en tu dispositivo.
Parte de un equilibrio o [prueba con un ciclo medido](bifurcaciones.md?lesson=vanderpol).
Los reinicios disponibles dependen del modelo.

<!-- continuation panel -->

## Del equilibrio a la oscilación

[Abre el ejemplo plano](bifurcaciones.md?lesson=planar) y pulsa
**Continuar equilibrios**. El equilibrio en el origen tiene autovalores
$\mu\pm 2i$. Cuando $\mu$ aumenta y cruza el cero, una pequeña perturbación
empieza a crecer. Selecciona **HB** y pulsa **Continuar órbitas periódicas
desde HB**.

En coordenadas polares las ecuaciones se reducen a
$\dot r=r(\mu-r^2)$ y $\dot\theta=2$. Para $\mu>0$, predice el radio
y el periodo antes de examinar una órbita.

1. Elige la última órbita guardada y lee el valor del parámetro. El máximo
   de **X** debe aproximarse a $\sqrt{\mu}$ y el periodo a $\pi$.
2. Selecciona **Periodo** como variable del diagrama. Cambia de muestra
   para comprobar que al variar $\mu$ cambia el radio y se mantiene el
   periodo. El eje horizontal representa el parámetro de continuación.
3. Deriva el lado derecho de la ecuación radial con respecto a $r$ y
   evalúa la derivada en el radio del ciclo. Obtendrás $-2\mu$. En cada
   vuelta, una pequeña perturbación radial se multiplica, a primer orden,
   por $\exp(-2\mu\pi)$.
   Compara este factor con el multiplicador transversal de Floquet. El otro
   multiplicador vale uno porque un cambio de fase solo desplaza la solución
   a lo largo del mismo ciclo.

Al reiniciar una rama puede faltar el espectro. Examina las muestras cercanas
con datos. Una marca como **HB** identifica un cruce. Para clasificar las
órbitas hace falta más información, como la ecuación radial del ejemplo.

## ¿Una vuelta permite predecir una rama entera?

[Abre la práctica de van der Pol](bifurcaciones.md?lesson=vanderpol).
Para $\dot x=y$ y $\dot y=\mu(1-x^2)y-x$, ¿crece el periodo al aumentar
$\mu$ a partir de 1? Empieza cerca de un máximo en $x=2.00862$, $y=0$.

1. Elige **Una vuelta**, conserva **64** intervalos de malla y pulsa
   **Empezar desde un ciclo**. RK4 da 512 pasos de 0.01301425. Las
   513 muestras guardadas incluyen ambos extremos. Examina la curva
   y compara los extremos. La mayor diferencia es de alrededor
   del 0.000335% del rango de **Y**.
2. Selecciona la primera muestra. AUTO usa la trayectoria casi cerrada
   como **estimación inicial**. Aún no se han medido los multiplicadores.
   Aunque el indicador original sea `stable = 0`, la estabilidad de
   esa estimación queda **sin determinar**. Pasa a la muestra siguiente para examinar un
   ciclo corregido.
3. En el paso 10, lee $\mu$, el periodo y las **Comprobaciones de
   Floquet**. Se obtienen valores cercanos a 1.158 y 6.786 y un multiplicador
   transversal de módulo cercano a 0.000210. ¿Qué ocurre con una pequeña
   perturbación transversal en una vuelta? En esta malla el ciclo es
   estable. El cálculo termina al alcanzar el máximo de puntos.
4. Prueba **Media vuelta**. La diferencia entre extremos abarca todo el
   rango de **X**. Con **En reposo**, el origen permanece inmóvil. AUTO
   rechaza ambas pruebas y conserva el último diagrama aceptado.
   **Descargar prueba en CSV** guarda la última trayectoria de prueba.
   **Exportar órbita en CSV** guarda el ciclo seleccionado en la rama
   aceptada.

La prueba de cierre admite una diferencia entre extremos de hasta el
10 % del rango de cada variable de estado que cambia. Dos vueltas también
podrían pasar la prueba. Comprueba en la gráfica que solo haya una
oscilación. Una diferencia pequeña por sí sola no permite determinar el
periodo ni la estabilidad. Como referencia, dos integraciones independientes
en $\mu=1$ dan un periodo de unas 6.663287 unidades. ¿Cuánto se desvía tu
estimación inicial?

Repite **Una vuelta** con 16 y 32 intervalos. Compara el número de filas
del CSV de la última órbita con $4\,\mathrm{NTST}+1$. El valor final
de $\mu$ cambia un poco con la malla. Para comprobar la precisión, elige
una fila corregida del diagrama e integra desde `start_X` y `start_Y`
con el valor de $\mu$ **de esa fila** durante el periodo indicado. ¿A
qué distancia del inicio acaba la trayectoria? En un ciclo plano exacto
el multiplicador transversal vale $\exp(\int_0^T \mu(1-x(t)^2)\,dt)$.

[Descargar el oscilador](../../gallery/models/vanderpol.ode){ download="vanderpol.ode" } ·
[Repetir con auto cycle](reference/auto-cycle.md) ·
[Comparar errores de malla](design/browser.md#van-der-pol-from-a-measured-period)

## ¿Cuándo se puede determinar la estabilidad de un ciclo?

[Abre Morris–Lecar](bifurcaciones.md?lesson=lecar), continúa los
equilibrios y sigue las órbitas periódicas desde el primer **HB**.
Elige el primer **LP**, cerca de `iapp = 0.2484`. Pulsa Intro para abrir
**Comprobaciones de Floquet**. AUTO señala aquí un pliegue. La estabilidad
del ciclo etiquetado queda **sin determinar**. Usa **Muestra anterior**
y **Muestra siguiente** para comparar ambos lados.

Ve al paso 10 de la rama periódica. Con la malla predeterminada el primer
multiplicador vale aproximadamente 1.0153. Representa un desplazamiento
a lo largo de la órbita, por lo que debería valer +1. Su error, cercano
a 0.0153, supera el límite de 0.0001 del laboratorio. El indicador
original sugiere inestabilidad, pero falla la comprobación de fase.

Los demás multiplicadores miden el crecimiento transversal en cada
vuelta. Un módulo mayor que uno indica crecimiento. Cerca de la
circunferencia unidad, compara la distancia mínima a la circunferencia
con la banda de aviso. Si la distancia es menor o igual que la banda,
el signo queda sin determinar. Compara los resultados con una malla
más fina en la aplicación de escritorio antes de sacar conclusiones.

El CSV del diagrama conserva el indicador original `stable`, la lectura
del motor `native_stability` y la estabilidad tras las comprobaciones
en `stability`. Si la máscara `floquet_flags` es distinta de cero, la
estabilidad queda sin determinar. Consulta los motivos en `floquet_issues`.
Una medición en blanco se distingue de un cero medido.

En la [práctica del toro](bifurcaciones.md?lesson=torus), continúa
desde **HB** hasta **TR**. Abre **Comprobaciones de Floquet** y
**Comprobaciones independientes**. El segundo panel compara dos
integraciones con DOP853 y el resultado de AUTO. En **TR** un par de
multiplicadores conjugados se acerca a la circunferencia unidad.
Compara la distancia normalizada con su banda de aviso. Usa **Muestra
anterior** y **Muestra siguiente** para examinar el lado estable y
el inestable. En la propia marca la estabilidad queda sin determinar.

## ¿Cuándo oscilan las poblaciones?

[Abre la práctica de Wilson y Cowan](bifurcaciones.md?lesson=wilson_cowan)
y pulsa **Continuar equilibrios**. El parámetro `drive` parte de $-0.08$
con sesgo nulo. Lee **U** y **V** en el **HB** seleccionado y compara
las etiquetas de estabilidad de los puntos vecinos.

Ambas tasas deberían valer $1/4$ para `drive` igual a cero. Aquí el
jacobiano tiene traza nula y determinante $11/16$. Sus autovalores son
$\pm i\sqrt{11}/4$. Predice el periodo de una oscilación muy pequeña.

Antes del reinicio, abre **Comprobar un cruce oscilatorio**. Examina
las filas 14 y 16. La tasa de crecimiento es la parte real común a los dos
autovalores complejos conjugados. ¿Cómo cambia su signo al pasar por el HB de la fila 15? La
comprobación calcula nuevos equilibrios entre esas filas. Compara la
frecuencia angular con $\sqrt{11}/4$. Aquí la tasa es la mitad de la
traza y su pendiente a lo largo de la rama para `drive` igual a cero
es $39/44$. Abre **Medidas del cruce** y compara las pendientes con
pasos $h$ y $2h$ con la que se obtiene de las ecuaciones. Las dos
estimaciones de `drive` distan de cero menos que la resolución indicada.
El redondeo puede cambiar el indicador original de estabilidad de AUTO
en HB. Usa las filas vecinas para determinar el sentido del cruce.
Vuelve a seleccionar **HB** para seguir la rama periódica.

1. Compara $8\pi/\sqrt{11}$ con el **periodo lineal** en HB. AUTO
   estima este periodo a partir de la linealización en el equilibrio.
2. Pulsa **Continuar órbitas periódicas desde HB**. Elige **Periodo**
   e inspecciona la última órbita guardada. ¿Cambia el periodo al
   crecer la oscilación? Lee el valor final de `drive`. AUTO se
   detiene justo después de rebasar 0.084.
3. Alterna la variable de la órbita entre **U** y **V**. El multiplicador
   próximo a uno refleja un pequeño desfase temporal. El otro mide el
   factor de cambio de una pequeña perturbación transversal en un
   periodo. Elévalo al cubo para estimar la fracción que queda al
   cabo de tres periodos.

En la [práctica sobre poblaciones](neurociencia.md#donde-deja-de-cambiar-cada-poblacion) puedes comparar el
mismo equilibrio con las nulclinas. Para repetir el análisis en tu equipo,
guarda juntos el modelo y el programa en Python. El archivo de simulación
parte de un valor positivo de `drive`. El programa fija el valor
negativo que usa la continuación.

[Descargar el cuaderno del plano de fases](cuadernos/wilson_cowan.ipynb){ download="wilson_cowan.ipynb" } ·
[Videoteca](videoteca.md) ·
[Strange Lab en YouTube](https://www.youtube.com/channel/UCnzxBLkkjnatAy6deQ9wr2Q)

## ¿Puede empezar a crecer un par sin una etiqueta HB?

[Abre los dos osciladores](bifurcaciones.md?lesson=sheared) y pulsa
**Continuar equilibrios**. El equilibrio permanece en el origen.
Cambia la variable del diagrama. ¿Qué puedes deducir sobre la
estabilidad a partir de una curva horizontal?

1. Con `sense = -0.03`, abre **Comprobar un cruce oscilatorio**.
   Examina las filas 7 y 8. Ambos equilibrios son inestables. En el
   origen los pares de autovalores son $a\pm i$ y
   $-\mathrm{sense}/4\pm i\sqrt{2}/4$. ¿Cuál cambia de signo en su
   parte real? ¿Cuál tiene ya una tasa de crecimiento positiva de 0.0075?
2. Compara la estimación local con $a=0$, frecuencia angular 1 y
   pendiente 1. AUTO no asignó una etiqueta HB. La comprobación no
   añade ningún punto de reinicio.
3. Elige `sense = 0` y vuelve a calcular. El segundo par es ahora
   neutro. El intervalo observado sigue visible, pero la comprobación
   no puede aislar un único cruce. Examina el diagnóstico y el
   espectro original.

El [comando de escritorio `auto crossing 8`](reference/auto-crossing.md)
usa la última fila del
intervalo. El programa en Python usa `steady.hopf_brackets()[0]`.
Ambos aplican la misma comprobación. Guarda el análisis para conservar
los datos del cruce. Las [notas numéricas](design/browser.md#local-oscillatory-crossings)
explican la diferencia entre las comprobaciones locales y las etiquetas
de AUTO.

## Guarda y comprueba el resultado

**Guardar análisis reproducible** conserva el modelo, los ajustes, el
identificador del motor y la secuencia de reinicios. **Reabrir análisis
guardado** vuelve a ejecutar AUTO y comprueba el resultado antes de
sustituir el diagrama. Para conservar las tablas numéricas, guarda los
archivos CSV por separado. Para repetir el cálculo en tu equipo, descarga
el modelo y el programa en Python en la misma carpeta.

El máximo de puntos se aplica a cada rama. AUTO puede aceptar un paso que
rebase el límite del parámetro. **MX** indica que el corrector no ha
convergido. Es una marca de parada. Examina las muestras anteriores y
vuelve a intentarlo con un paso menor. Al cancelar, se descarta el cálculo
en curso.

## Dos pliegues en una plaga forestal

[Abre el ejemplo de la plaga forestal](bifurcaciones.md?lesson=budworm) y
pulsa **Continuar equilibrios**. Inspecciona los dos puntos **LP**.
Lee la tasa de crecimiento en cada uno y multiplica la coordenada vertical
por diez para recuperar la densidad. ¿Qué tasa desencadena la plaga y
cuál permite que la población vuelva al nivel bajo?
La [práctica de ecología](ecologia.md#dos-umbrales-en-una-plaga-forestal)
explica el cambio de variables. Para simular trayectorias usa la escala
temporal original.

[Descargar el modelo físico](../../gallery/models/budworm.ode){ download="budworm.ode" } ·
[Descargar el cuaderno](cuadernos/budworm.ipynb){ download="budworm.ipynb" } ·
[Simular en el tiempo](laboratorio.md?lesson=budworm)
