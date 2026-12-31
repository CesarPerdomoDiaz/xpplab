# Introducción a XPP Lab: mapas y diagramas de telaraña

En esta práctica de 30 minutos usarás XPP Lab desde el navegador para estudiar
una población que cambia de una generación a la siguiente. Necesitarás
resolver una ecuación de segundo grado y derivar una función cuadrática. Puedes
descargar los datos y repetir la simulación con Python o con la aplicación
de escritorio.

## Calcula las dos primeras generaciones

El mapa logístico viene dado por $x_{n+1}=r x_n(1-x_n)$. Para $r=2.5$ y
$x_0=0.1$, calcula las dos primeras iteraciones. Abre el
[laboratorio interactivo](laboratorio.md?lesson=cobweb). El selector
**Modelo** muestra *Mapa logístico*. En **Diagrama de telaraña**, escribe 2 en
**Pasos visibles**. El eje horizontal indica el estado actual y el vertical,
el siguiente.

Empieza en $(x_0,x_0)$, sube hasta la curva en $(x_0,x_1)$ y sigue
horizontalmente hasta la diagonal en $(x_1,x_1)$. Repite para la segunda
generación. Los dos valores esperados son $0.225$ y $0.4359375$. Cada punto
sobre la curva representa un par de valores consecutivos calculados por XPPAUT.

## Comprueba la estabilidad

1. Resuelve $x=r x(1-x)$. Evalúa la pendiente $r(1-2x)$ en los dos puntos
   fijos para $r=2.5$.
2. Muestra 12 pasos desde la iteración 0 y después desde la 16 con **Primera
   iteración**. Explica por qué los pasos cambian de lado y se acortan.
3. Pulsa **Exportar CSV**. Calcula el cociente entre dos errores consecutivos
   respecto al punto fijo, $(x_{n+1}-x^*)/(x_n-x^*)$. Elige dos filas consecutivas
   en las que el redondeo aún permita distinguir ambos valores del punto fijo.

**Resultado esperado.** Los puntos fijos son 0 y $1-1/r=0.6$. Las pendientes del mapa
en esos puntos son 2.5 y $-0.5$, respectivamente. Una perturbación pequeña
cerca de 0.6 cambia de signo en cada paso y su magnitud se reduce
aproximadamente a la mitad.

## Busca un ciclo de dos generaciones

Cambia **r** a 3.2, **X en t=0** a 0.688 e **Iteraciones** a 100. Pulsa
**Simular**. Predice cómo cambiarán el signo y la magnitud de los errores
iniciales respecto a $x^*=0.6875$. Compara los primeros ocho pasos con los que empiezan
en la iteración 90. Guarda tu predicción, las dos ventanas escogidas y dos
valores consecutivos del régimen final.

**Resultado esperado.** La pendiente del mapa en $x^*=0.6875$ es $2-r=-1.2$.
Al principio las perturbaciones alternan y crecen. Al final se alternan
valores próximos a 0.51304 y 0.79946. Comprueba en el CSV que $x_{n+2}$ queda
cerca de $x_n$ mientras que $x_{n+1}$ queda lejos.

## Repite el cálculo

[Descargar el modelo original](../../gallery/models/logistic_map.ode){ .md-button download="logistic_map.ode" }
[Descargar el cuaderno de telarañas](cuadernos/05_map_cobweb.ipynb){ .md-button download="05_map_cobweb.ipynb" }

Usa el modelo descargado con los valores siguientes para reproducir el
segundo experimento del navegador. El cuaderno inicia ambas trayectorias
en 0.1. Para \(r=3.2\) se alcanza el mismo ciclo, pero el orden se invierte
en las iteraciones 99 y 100. Parte de 0.688 para reproducir el transitorio
y la fase de la tabla.

=== "En la aplicación"

    Abre **logistic_map.ode**. En el área de trabajo, fija **r** en **3.2**,
    la **X** inicial en **0.688** y **Total** en **100**. Pulsa **Run** y
    lee las iteraciones 99 y 100 en **Data**.

=== "Comandos"

    Con el modelo abierto, introduce estos comandos para guardar los 101 estados.

    ```text { #telarana-comandos }
    set r=3.2 x=.688 total=100
    run
    export logistic-two-cycle.csv
    ```

=== "Python"

    Ejecuta este código en la carpeta del modelo descargado.

    ```python { #telarana-python }
    import xpplab

    with xpplab.load("logistic_map.ode") as modelo:
        datos = modelo.run(r=3.2, x=.688, total=100)
        datos.to_csv("logistic-two-cycle.csv")
        print(list(zip(datos["T"][-4:], datos["X"][-4:])))
    ```

| Iteración | \(r=2.5,\;x_0=0.1\) | \(r=3.2,\;x_0=0.688\) |
| ---: | ---: | ---: |
| 0 | 0.100000 | 0.688000 |
| 1 | 0.225000 | 0.686899 |
| 2 | 0.4359375 | 0.688220 |
| 99 | 0.600000 | 0.513045 |
| 100 | 0.600000 | 0.799455 |

Para seguir estudiando, consulta el [itinerario de prácticas](practicas.md)
o abre el [laboratorio de bifurcaciones](bifurcaciones.md).
