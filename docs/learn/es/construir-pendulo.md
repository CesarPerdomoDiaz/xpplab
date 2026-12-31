# Construye un péndulo no lineal

¿A qué equilibrio se acerca un péndulo cuando pierde energía? Llama
`theta` al ángulo en radianes y `omega` a la velocidad angular.
La gravedad ejerce un par restaurador y el rozamiento disipa energía.

$$
\dot\theta=\omega,\qquad
\dot\omega=-k\sin\theta-c\omega.
$$

En el modelo, `strength` representa $k$ y `drag` representa $c$. Predice
qué tres equilibrios verás en la ventana del plano de fases. Guarda una
figura para comprobarlo. Puedes
[descargar el modelo](../files/pendulum-builder.ode){ download="pendulum-builder.ode" }
o modificar el péndulo en el [laboratorio del navegador](laboratorio.md).
El cuaderno de la comparación contiene las instrucciones en español y
conserva los nombres de las variables y las etiquetas de las figuras en inglés.

## Construye el modelo en la aplicación de escritorio

<!-- worked comparison: pendulum-builder -->

1. Elige **File → New from template → Blank model**. En el editor,
   abre **Model builder → Add declaration**.
2. Añade dos entradas **Differential equation**. Para `theta` escribe
   `omega` y para `omega` escribe `-strength*sin(theta)-drag*omega`.
3. En **Parameter** añade `strength=1` y `drag=0.2`. En **Initial value**
   introduce `theta=1.1` y `omega=0`. Crea una declaración por entrada.
4. Añade cada ajuste que aparece después de `@` en los comandos de abajo
   con **Integration setting**. Guarda el código y pulsa **Apply**.
   En **Workspace**, cambia `strength` a `1.5` y pulsa **Run**.
5. Abre **Phase Plane**, activa **Nullclines** y elige **All equilibria**.
   Guarda el SVG desde **Phase Plane → Export** y la trayectoria desde
   **File → Export data as CSV or MAT**.
6. Guarda la sesión con **File → Save session as Python script**.

## Repite la práctica con comandos

Ejecuta estas líneas en la ventana de comandos. Para trabajar en una
carpeta concreta, indica la ruta completa de cada archivo del modelo,
de la sesión y de las exportaciones.

<!-- lesson block: text -->

En los tres equilibrios visibles se cumple $\omega=0$. Los ángulos
$-\pi$ y $\pi$ corresponden a puntos de silla. En $\theta=0$ hay un
foco estable. La trayectoria se aproxima a él en espiral.
**All equilibria** inicia el método de Newton dentro del rectángulo
visible. Aunque los puntos de partida estén dentro, el método puede
converger a equilibrios situados fuera del rectángulo.
Estos puntos también aparecen en la tabla.

## Repite la práctica en Python

Ejecuta este código en la carpeta del modelo descargado. Usa el mismo
motor para simular y comprobar los equilibrios visibles. Compara los
archivos `pendulum-run.csv`, `pendulum-equilibria.csv` y
`pendulum-phase.svg` con los anteriores. Guarda cada ensayo en una
carpeta distinta para conservar los dos.

<!-- lesson block: python -->

## Ejercicio

Duplica `strength` y compara el tiempo entre máximos cerca del foco
estable. Los autovalores al linealizar alrededor de $\theta=0$ son
$-c/2\pm i\sqrt{k-c^2/4}$. Usa la parte imaginaria para predecir el
periodo de las oscilaciones pequeñas.

??? example "Comprueba la predicción"

    El periodo lineal es $2\pi/\sqrt{k-c^2/4}$. Compara el intervalo
    entre los dos primeros máximos con el de los dos últimos. A medida
    que decrece la amplitud, $\sin\theta$ se aproxima mejor a $\theta$
    y el periodo se acerca a la predicción lineal.

Continúa con la [mecánica del péndulo](mecanica.md#el-pendulo) para
medir cómo depende el periodo de la amplitud.
