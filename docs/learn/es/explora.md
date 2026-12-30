---
hide:
  - toc
---

# ¿Se recuperará la población de peces?

Tras una tormenta queda en un lago el **30 %** de los peces que puede
albergar. En cada unidad de tiempo se sigue pescando una cantidad fija
igual al **20 % de la capacidad del lago**. ¿Podrá la población reponer
esas capturas?

Llamamos $x$ a la fracción de la capacidad del lago que ocupan los peces
y $h$ a la cuota de pesca. Sin pesca, la población crece a un ritmo
$x(1-x)$. Al restar las capturas obtenemos la tasa de cambio.

$$
\frac{dx}{dt} = x(1-x)-h
$$

## Predice el cambio { #experiment }

Elige una respuesta para ver las dos gráficas. Después, mueve un control
para explorar otros casos. Las flechas del teclado permiten dar pasos de 0,01.

<link rel="stylesheet" href="../../files/harvest.css">

<section class="xl-harvest" data-harvest hidden lang="es" aria-label="Experimento de pesca">
  <div data-sliders>
    <label>Población inicial <i>x</i>₀ <span data-stock aria-hidden="true"></span>
      <input type="range" min="0.01" max="1" step="0.01" value="0.30" name="stock">
    </label>
    <label>Cuota de pesca <i>h</i> <span data-quota aria-hidden="true"></span>
      <input type="range" min="0" max="0.30" step="0.01" value="0.20" name="quota">
    </label>
  </div>
  <p id="fish-question"><strong>¿Qué le ocurre a la población al principio?</strong></p>
  <div data-choices role="group" aria-labelledby="fish-question">
    <button type="button" data-guess="1">Crece</button>
    <button type="button" data-guess="0">Se mantiene</button>
    <button type="button" data-guess="-1">Disminuye</button>
    <button type="button" data-reset>Reiniciar</button>
  </div>
  <p role="status" aria-atomic="true"></p>
  <div data-answer hidden>
    <div data-graphs>
      <figure>
        <figcaption id="fish-branch">Equilibrios para cada cuota</figcaption>
        <svg data-branch role="img" aria-labelledby="fish-branch" aria-describedby="fish-key" viewBox="0 0 310 214"></svg>
      </figure>
      <figure>
        <figcaption id="fish-series">Evolución de la población</figcaption>
        <svg data-series role="img" aria-labelledby="fish-series" aria-describedby="fish-key" viewBox="0 0 310 214"></svg>
      </figure>
    </div>
    <p id="fish-key" class="key">El cuadrado marca el estado inicial. En la primera gráfica, la línea de puntos indica tu cuota y los círculos señalan los equilibrios. La rama continua atrae y la discontinua repele. La segunda gráfica muestra la solución exacta durante 30 unidades de tiempo o hasta que la población llega a cero.</p>
  </div>
</section>
<script type="module" src="../../files/harvest.mjs"></script>

## Por qué importa un punto porcentual

En $x=0{,}30$ la tasa de crecimiento es $0{,}30 \times 0{,}70=0{,}21$.
Mantén esa población inicial y prueba tres cuotas.

| Cuota $h$ | Tasa inicial | ¿Qué ocurre? |
| ---: | ---: | --- |
| 0,20 | +0,01 | La población crece y se acerca a 0,7236. |
| 0,21 | 0 | Permanece en 0,30 si parte exactamente de ese valor. |
| 0,22 | −0,01 | Llega a cero en $t\approx 5{,}52$. |

Con $h=0{,}21$, compara los estados iniciales **0,29** y **0,31**.
La primera población disminuye y la segunda crece. Ambas se alejan de
0,30. Es un **equilibrio inestable**. Prueba ahora con 0,69 y 0,71.
Ambas poblaciones se acercan a 0,70, un **equilibrio estable**.
El equilibrio indica dónde puede mantenerse la población. La estabilidad
nos dice qué ocurre tras una pequeña perturbación.

## Localiza el pliegue

Para que haya equilibrio debe cumplirse $x(1-x)=h$. La primera gráfica
muestra todos esos puntos. Al completar el cuadrado vemos por qué se
unen las dos ramas.

$$
\frac{dx}{dt} = \left(\frac14-h\right)-\left(x-\frac12\right)^2
$$

1. Fija la población inicial en **0,70**. Aumenta la cuota hasta **0,25**.
   Las raíces $x_\pm=0{,}5\pm\sqrt{0{,}25-h}$ se acercan.
2. En **0,25** se juntan en 0,50. En cualquier otro estado la tasa
   es negativa. Desde arriba la población puede acercarse a 0,50.
   Si parte justo por debajo, se aleja. Esta atracción por un solo lado
   ocurre en un **pliegue**, también llamado bifurcación silla-nodo.
3. Vuelve a empezar en **0,70** con una cuota de **0,26**. Cerca de
   $t=10$ la curva parece casi horizontal. Síguela hasta $t\approx24{,}81$.
   ¿Qué habrías pasado por alto con una observación más corta?

El modelo supone una captura fija aunque escaseen los peces. Cuando la
población llega a cero, ese supuesto deja de ser válido. Un valor negativo
carece de sentido biológico.

## Comprueba la evolución temporal en XPP Lab

[Descargar fish.ode](../worked/fish/fish.ode){ .md-button download="fish.ode" }
[Abrir el laboratorio de simulación](laboratorio.md){ .md-button .md-button--primary }

1. Elige **Archivo .ode local o código**. Abre el archivo descargado.
   La población inicial es 0,5. Cambia la línea a `init x=0.30` y
   conserva `par h=0.2`. En el código se usa el punto decimal.
2. Pulsa **Inspeccionar modelo**, **Aplicar ajustes del archivo** y **Simular**.
3. Pulsa **Exportar CSV** y busca la fila cercana a $t=10$. Deberías
   obtener $x\approx0{,}64753$. Compara el resultado con la gráfica en
   $t=30$, donde $x\approx0{,}72359$.

## Traza las ramas con AUTO

Abre [tu modelo escalar](bifurcaciones.md?lesson=scalar) y sustituye el
ejemplo por estas cuatro líneas. El editor escalar admite el parámetro
`a`, que aquí representa la cuota $h$.

```ode
par a=0.21
x'=x*(1-x)-a
init x=0.70
done
```

Pulsa **Continuar equilibrios**. Selecciona **LP** en el diagrama y compara
sus coordenadas con las del pliegue en $a=0{,}25$, $x=0{,}50$. AUTO sigue
las dos ramas, incluidos los estados inestables de los que se aleja una
población tras una perturbación.

[Explora los ejemplos de ecología](ecologia.md#ejemplo-1-una-poblacion-sometida-a-capturas)
o [descarga el cuaderno de Python](cuadernos/fish.ipynb){ download="fish.ipynb" }.
Prueba el [modelo de crecimiento sin pesca](laboratorio.md?lesson=first-model)
para ver cómo afecta la tasa de crecimiento a la recuperación.
