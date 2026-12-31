# Descubre

Una masa sujeta a un resorte puede cruzar el punto de equilibrio.
Un pequeño desplazamiento puede decidir en qué valle acaba una cuenta.
**¿Puedes predecir cómo se moverán?**

## Prueba con un resorte o una cuenta { #experiment }

<link rel="stylesheet" href="../../files/discover.css">

<section class="xl-discovery" hidden lang="es" aria-label="Movimiento y posición">
  <div class="discovery-row" role="group" aria-label="Elige un sistema">
    <button type="button" data-system="damping">Resorte</button>
    <button type="button" data-system="pitchfork">Cuenta</button>
  </div>
  <p data-prompt="damping">Avanza en el tiempo para soltar la masa desde el reposo. Prueba con un amortiguamiento de 0 y luego de 1. ¿Cruza la línea discontinua?</p>
  <p data-prompt="pitchfork">Mantén la forma en 1. Parte justo a la izquierda de cero y repite justo a la derecha. ¿Llega la cuenta al mismo valle?</p>
  <div class="discovery-plots">
    <figure>
      <figcaption id="motion-title">Movimiento</figcaption>
      <svg viewBox="0 0 300 170" role="img" aria-labelledby="motion-title" aria-describedby="motion-values"></svg>
    </figure>
    <figure>
      <figcaption id="graph-title">Posición en función del tiempo</figcaption>
      <svg viewBox="0 0 300 170" role="img" aria-labelledby="graph-title" aria-describedby="motion-values"></svg>
    </figure>
  </div>
  <div class="discovery-row">
    <button type="button" data-play>Reproducir</button>
    <button type="button" data-reset>Reiniciar</button>
    <button type="button" data-share>Compartir enlace</button>
  </div>
  <input type="text" aria-label="Copia este enlace" readonly hidden>
  <div class="discovery-sliders">
    <label>Tiempo <span aria-hidden="true"></span><input type="range" name="time"></label>
    <label>Amortiguamiento <span aria-hidden="true"></span><input type="range" name="zeta"></label>
    <label>Forma <span aria-hidden="true"></span><input type="range" name="a"></label>
    <label>Posición inicial <span aria-hidden="true"></span><input type="range" name="start"></label>
  </div>
  <p id="motion-values" role="status" aria-atomic="true"></p>
</section>
<script type="module" src="../../files/discover.mjs"></script>

<div class="discovery-links" markdown>

[Simular en XPP Lab](laboratorio.md?lesson=damping){ #motion-run .md-button .md-button--primary }
[Práctica del resorte](amortiguamiento.md#experiment){ #motion-damping .md-button }
[Práctica de la cuenta](horquilla.md#experiment){ #motion-pitchfork .md-button }
[Comparar amortiguamientos en Investiga](investiga.md){ #motion-research }

</div>

<p data-motion-instructions hidden>El punto indica la misma posición en ambas vistas.
Si prefieres comparar imágenes fijas, usa las flechas del teclado en el
control de tiempo. Al pausar, el tiempo se redondea al cuarto de unidad más
cercano. Cambia un parámetro para comparar posiciones en el mismo
instante. Pulsa <strong>Compartir enlace</strong> y copia la dirección
seleccionada para volver al instante que hayas elegido.</p>

??? tip "¿Qué debería observar?"
    **Sin amortiguamiento**, la masa oscila sin parar. Con un
    amortiguamiento de **1**, se acerca al centro sin cruzarlo.
    Para la **cuenta**, una forma de **1** da dos valles. Si la cuenta
    parte exactamente de la cima, permanece allí. Basta con desplazarla
    un poco para cambiar el resultado. Pon la forma en **−1** para
    juntar los dos valles. ¿Qué ocurre con la cima?

??? note "Explora las matemáticas"
    La posición $x$ aumenta hacia la derecha. El tiempo y la posición
    son adimensionales. Ambas vistas muestran soluciones exactas.
    XPP Lab integra las mismas ecuaciones numéricamente de 0 a 12.

    **Resorte.** El amortiguamiento relativo $\zeta$ regula la pérdida de
    energía. La masa parte de $x=1$ con velocidad nula. Su ecuación es
    $\ddot x+2\zeta\dot x+x=0$. Con $\zeta=0$ la posición es $\cos t$.
    Con $\zeta=1$ es $(1+t)e^{-t}$.

    **Cuenta.** La curva representa la energía potencial
    $V(x)=x^4/4-ax^2/2$. La escala vertical se adapta a la forma $a$.
    La cuenta sigue la ecuación $\dot x=-V'(x)=ax-x^3$. En este modelo
    ideal se desprecia la inercia y no hay ruido. El punto se desplaza
    cuesta abajo sin rebasar el mínimo.

## Elige otra pregunta { #questions }

<div class="discovery-gallery" markdown>

[![](../files/fold.svg) **¿Qué pasa si pescamos un poco más?** Compara dos cuotas de pesca.](explora.md)
[![](../../gallery/img/classic-lorenz.png#only-light)![](../../gallery/img/classic-lorenz-dark.png#only-dark) **¿Hasta cuándo podemos predecir un sistema caótico?** Cambia una cifra del estado inicial en el modelo de Lorenz.](lorenz.md)
[![](../../gallery/img/classic-logistic_map.png#only-light)![](../../gallery/img/classic-logistic_map-dark.png#only-dark) **¿Por qué se alternan dos valores?** Sigue una población de generación en generación.](mapas.md)
[![](../../gallery/img/classic-fitzhugh_nagumo.png#only-light)![](../../gallery/img/classic-fitzhugh_nagumo-dark.png#only-dark) **¿Qué hace que se dispare una neurona?** Ajusta la corriente de entrada y busca picos de voltaje.](neurociencia.md)
[![](../../gallery/img/classic-lotka_volterra.png#only-light)![](../../gallery/img/classic-lotka_volterra-dark.png#only-dark) **¿Quién alcanza primero su máximo?** Sigue a depredadores y presas a lo largo de un ciclo.](ecologia.md)
[![](../../gallery/img/classic-brusselator.png#only-light)![](../../gallery/img/classic-brusselator-dark.png#only-dark) **¿Puede una reacción química marcar el tiempo?** Busca un ritmo que se repita en el modelo de Bruselas.](quimica.md)

</div>

## Mira y experimenta { #watch }

Mira el [vídeo del lápiz en equilibrio de Strange Lab](https://www.youtube.com/watch?v=PW4pZIWf0oU)
con audio en inglés. Compara su equilibrio inestable con el de la cuenta
en la cima. Después, [pon a prueba tu predicción en el curso en vídeo](curso-en-video.md#part-2)
o [elige una práctica guiada](curso.md).
