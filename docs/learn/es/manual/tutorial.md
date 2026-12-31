# Tu primer modelo paso a paso { #tutorial-your-first-model }

En unos quince minutos construirás el modelo de FitzHugh-Nagumo de una
neurona excitable, lo simularás, explorarás el plano de fases y hallarás
la corriente a partir de la cual la neurona empieza a oscilar.

## 1. Escribe las ecuaciones { #1-write-the-equations }

Elige **File > New model**. El editor se abre con este modelo.

```
v' = v - v^3/3 - w + I
w' = eps*(v + a - b*w)

par I=0.5, a=0.7, b=0.8, eps=0.08
init v=-1, w=1

@ total=200, dt=0.05, xp=v, yp=w
@ xlo=-2.5, xhi=2.5, ylo=-1, yhi=2.5
done
```

Estas son las instrucciones del modelo.

- `v' = ...` define la derivada de `v` con respecto al tiempo. También
  puedes escribir `dv/dt = ...`.
- `par` declara los **parámetros**, los números que irás cambiando al
  explorar el modelo.
- `init` asigna los **valores iniciales** de las variables.
- Las líneas que empiezan por `@` definen **opciones**. Aquí se fijan
  el tiempo de integración (`total`), el paso temporal (`dt`) y las
  variables que se muestran en el plano de fases.
- `done` marca el final del archivo.

Pulsa **Ctrl+Enter** o el botón **Apply** del editor para cargarlo.
Si hay un error, un recuadro rojo encima del texto indica de qué se
trata y en qué línea se encuentra.

## 2. Simula el modelo { #2-simulate }

La simulación empieza en cuanto se carga el modelo. La pestaña
**Time Series** muestra v y w durante 200 unidades de tiempo. Arrastra
para desplazar la vista, gira la rueda del ratón para cambiar la escala
y haz doble clic para ajustar la vista a los datos. Si cambias la escala,
la vista se conserva en las siguientes simulaciones. Haz doble clic
o pulsa **Fit** para volver a ver la solución completa.

Para repetir la simulación después de un cambio, pulsa **Run** en la
barra de herramientas o F5. Si está activada la opción **Live** (como
ocurre por defecto), la simulación se repite automáticamente cada vez
que modificas un parámetro.

## 3. Explora el plano de fases { #3-the-phase-plane }

Abre la pestaña **Phase Plane**. La trayectoria se dibuja en el plano (v, w).
En ventanas estrechas, **Plot options...** agrupa los controles de las
capas superpuestas y de las acciones del ratón.

- Activa **Nullclines**. La curva dorada más gruesa indica dónde dv/dt = 0
  y la de color ciruela, dónde dw/dt = 0. En su intersección se encuentra
  un **equilibrio** del sistema.
- Activa **Flow** para ver el campo de direcciones, que indica hacia
  dónde se mueve el estado desde cada punto.
- Con **Click to start** activado, haz clic en el gráfico para iniciar una
  trayectoria en ese punto. Marca **Keep curves** en la barra de herramientas
  para conservar las anteriores.

## 4. Comprueba la estabilidad del equilibrio { #4-stability-of-the-equilibrium }

Pulsa **Equilibrium** en la barra de herramientas. El método de Newton
busca un equilibrio a partir de los valores iniciales actuales. La ventana
de comandos muestra sus coordenadas y sus autovalores. En el plano de
fases, un símbolo relleno indica estabilidad y uno hueco, inestabilidad.
Si aparece un rombo, la estabilidad sigue sin determinarse. Escribe
`eq inspect` para consultar las comprobaciones numéricas.

Con I = 0.5 el equilibrio es inestable y la neurona dispara repetidamente.
Cambia `I` a 0 en **Workspace > Parameters**. Ahora la trayectoria converge
a un equilibrio estable. La neurona está en reposo.

## 5. ¿Cuándo empieza a disparar? El diagrama de bifurcación { #5-where-does-firing-start-a-bifurcation-diagram }

Entre I = 0 e I = 0.5 el estado de reposo pierde estabilidad. Usa AUTO
para localizar el punto en que ocurre.

1. Fija `I` = 0 y pulsa **Run** para que el sistema se acerque al reposo.
2. Abre la ventana **Bifurcation**. Elige `I` como parámetro, fija
   **Par max** en 2 y pulsa **Follow steady states**.
3. El diagrama muestra cómo cambia el equilibrio con I. La línea roja
   indica estabilidad y la negra discontinua, inestabilidad. Las etiquetas
   naranjas **HB** señalan las **bifurcaciones de Hopf**, donde nacen las
   oscilaciones.
4. Selecciona el primer HB de la tabla o del gráfico y pulsa **Periodic orbits
   from this Hopf point**. AUTO sigue las oscilaciones. El verde indica
   estabilidad y el azul discontinuo, inestabilidad. Las curvas muestran el
   máximo y el mínimo de cada órbita.

Acabas de calcular el diagrama clásico del inicio de la actividad de una
neurona. Puedes seguir estos mismos pasos con otros modelos.

## Para continuar { #what-next }

- [Análisis de bifurcaciones con AUTO](auto.md) explica en detalle el
  diagrama y su configuración.
- La [referencia del formato .ode](odefile.md) describe todo lo que admite
  un archivo de modelo, desde funciones y salidas auxiliares hasta retardos,
  ruido y mapas.
- En la ventana **Models** encontrarás más de cien modelos de ejemplo
  para explorar.
