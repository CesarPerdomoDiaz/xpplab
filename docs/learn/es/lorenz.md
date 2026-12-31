# Las dos alas del atractor de Lorenz

Un modelo idealizado de convección describe la intensidad de la circulación
$x$ y dos modos de temperatura $y,z$. Sus ecuaciones son

$$
\dot x=\sigma(y-x),\quad \dot y=x(r-z)-y,\quad \dot z=xy-bz.
$$

Con $\sigma=10$, $r=28$ y $b=8/3$, los equilibrios no nulos son
$(\pm\sqrt{72},\pm\sqrt{72},27)$, con signos iguales. La simetría
$(x,y,z)\mapsto(-x,-y,z)$ intercambia ambos equilibrios. La trayectoria
da varias vueltas en un lóbulo antes de pasar al otro. La simetría explica
por qué los lóbulos forman una pareja. La forma de la gráfica por sí sola
no demuestra que haya caos.

## Reproduce la proyección

1. Abre la simulación del enlace inferior. Parte de $(1,1,1)$ con
   Runge–Kutta de cuarto orden, paso 0.01 y tiempo final 40. Representa
   **X** en el eje horizontal y **Z** en el vertical.
2. Repite con el valor inicial de **X** igual a 1.00001. Exporta los dos archivos CSV.
   Compara primero las muestras iniciales y después el orden en que se
   visitan los lóbulos.
3. Para reproducir la figura de la galería, descarga el modelo y el cuaderno.
   Ejecuta el cuaderno desde la primera celda. En ese caso, la integración
   dura 60 unidades de tiempo y el paso es 0.005. Compara la geometría, ya que las
   trayectorias con distintas discretizaciones pueden separarse con el tiempo.

[Edward N. Lorenz, Deterministic Nonperiodic Flow (1963)](https://doi.org/10.1175/1520-0469%281963%29020%3C0130%3ADNF%3E2.0.CO%3B2)

<!-- xpplab-study -->
