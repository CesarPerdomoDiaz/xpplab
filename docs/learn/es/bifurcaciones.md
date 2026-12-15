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
[Descargar el cuaderno](../../gallery/notebooks/budworm.ipynb){ download="budworm.ipynb" } ·
[Simular en el tiempo](laboratorio.md?lesson=budworm)
