---
template: continuation.html
---

# Laboratorio de bifurcaciones

Sigue equilibrios y órbitas periódicas al variar un parámetro. Este laboratorio
experimental ejecuta el motor de continuación de XPPAUT en tu dispositivo.
Cada práctica parte de un equilibrio y ofrece los reinicios de rama que se
han comprobado para ese modelo.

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
3. En el radio del ciclo, la derivada radial es $-2\mu$. En cada vuelta,
   una pequeña perturbación radial se multiplica por $\exp(-2\mu\pi)$.
   Compara este factor con el multiplicador transversal de Floquet. El otro
   multiplicador vale uno porque un cambio de fase solo desplaza la solución
   a lo largo del mismo ciclo.

Al reiniciar una rama puede faltar el espectro. Examina las muestras cercanas
con datos. Una marca como **HB** identifica un cruce. Para clasificar las
órbitas hace falta más información, como la ecuación radial del ejemplo.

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
[Canal de XPP Lab](https://www.youtube.com/channel/UCnzxBLkkjnatAy6deQ9wr2Q)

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
