# Fase y sincronización

Un ciclo límite estable atrae a las trayectorias cercanas. La distancia
de cada trayectoria al ciclo disminuye, pero al cabo de un mismo tiempo
pueden encontrarse en puntos distintos de la órbita. La **fase asintótica**
de un estado inicial indica dónde acaba respecto a una trayectoria de
referencia sobre el ciclo. Una **isócrona** une los estados iniciales que
tienen la misma fase asintótica.

![Semirrectas y espirales de igual fase en el plano y parte impar de la función de interacción del par acoplado](../../images/phase-tutorial.png)

[Descarga el cuaderno de fase](cuadernos/04_phase.ipynb){ .md-button download="04_phase.ipynb" }

El cuaderno comprueba las predicciones y genera esta figura. El cuaderno
de la comparación de `lambda.ode` incluye también los dos relojes. Ambos
llevan instrucciones en español. Las figuras de Python y los mensajes
del código conservan las etiquetas en inglés.

## Un reloj con solución conocida

El radio cumple $\dot r=r(1-r^2)$. Para $r>0$ tiende al ciclo estable
$r=1$. El ángulo cumple $\dot\theta=w+q(1-r^2)$. Por ello la velocidad
angular puede cambiar al alejarse del ciclo. Como
$d(\theta-q\log r)/dt=w$, la fase en ciclos es

$$
\frac{\theta-q\log r-\theta_0}{2\pi}\pmod 1.
$$

El ángulo de referencia $\theta_0$ es el del primer punto que se guarda
al simular un periodo. Para $q=0$ las isócronas son semirrectas. Para
$q=1.5$ son espirales logarítmicas.

### Explora el reloj radial

Mueve el control de cizallamiento $q$ para enderezar o curvar la isócrona.
Haz avanzar el tiempo y compara el estado con el punto del ciclo unidad
que tiene la misma fase. Esta demostración evalúa la solución exacta con
$w=1.5$ y ángulo de referencia cero. Usa Tab para elegir un control y
las flechas para variar su valor.

<section class="phase-clock" data-phase-clock hidden aria-label="Reloj radial interactivo">
  <div class="phase-clock__controls">
    <label>Cizallamiento <i>q</i> <span data-value="shear" aria-hidden="true"></span>
      <input data-clock="shear" type="range" min="-2" max="2" step="0.1" value="1.5">
    </label>
    <label>Radio inicial <span data-value="radius" aria-hidden="true"></span>
      <input data-clock="radius" type="range" min="0.25" max="1.65" step="0.05" value="1.5">
    </label>
    <label>Ángulo inicial (grados) <span data-value="angle" aria-hidden="true"></span>
      <input data-clock="angle" type="range" min="0" max="360" step="5" value="90">
    </label>
    <label>Tiempo transcurrido (periodos) <span data-value="elapsed" aria-hidden="true"></span>
      <input data-clock="elapsed" type="range" min="0" max="1" step="0.02" value="0">
    </label>
  </div>
  <p class="phase-clock__legend">
    <span class="phase-clock__orbit">Ciclo unidad</span>
    <span class="phase-clock__isochron">Isócrona</span>
    <span class="phase-clock__state">Estado</span>
    <span class="phase-clock__match">Punto del ciclo con la misma fase</span>
  </p>
  <canvas width="560" height="390" role="img" aria-label="Plano de fases del reloj radial"></canvas>
  <output aria-live="polite"></output>
</section>

## Simula el reloj en XPP Lab

<!-- worked comparison: lambda -->

Copia este modelo en el editor de escritorio y pulsa **Apply**. También
puedes pasar el texto a `xs.Model.from_text` en Python.

<!-- lesson block: lambda.ode -->

Abre el plano de fases y simula. Cambia el radio inicial para observar
la aproximación al círculo unidad. Ejecuta [`prc 20`](../../reference/prc.md)
para calcular la respuesta de fase tras un transitorio de 20 unidades
de tiempo. Prueba después [`hfun X'-X; Y'-Y`](../../reference/hfun.md)
para explorar el acoplamiento difusivo por ambas variables. Las fichas
de los comandos están en inglés.

Con `x=1,y=0` ya estás sobre el círculo unidad. Ejecuta estos comandos
para guardar un periodo completo de $2\pi/1.5$ antes de medir la
[fase](../../reference/phase.md) o dibujar las
[isócronas](../../reference/isochrons.md).

<!-- lesson block: commands -->

La ventana de comandos indica una fase próxima a 0.135 ciclos. En
**Analysis** verás las isócronas junto con la órbita guardada.

## Mide la fase y dibuja las isócronas

Para ejecutar los fragmentos de esta sección, guarda `lambda.ode` en
tu carpeta de trabajo. Ejecuta primero `import xpplab as xs` y
`m = xs.load("lambda.ode")`.

<!-- lesson block: python -->

La opción `align=True` ajusta el paso para incluir ambos extremos de un
periodo en la órbita guardada. Conserva esa trayectoria y su adjunto
durante la medida de fase. El tiempo de aproximación indica cuánto
integró XPPAUT antes de llegar a la distancia elegida del ciclo. Un
punto fuera de la cuenca de atracción puede carecer de fase asintótica
respecto a este ciclo.

El multiplicador transversal de Floquet, `curves.floquet_multiplier`,
vale aquí aproximadamente $\exp(-2T)$, donde $T=2\pi/w$. Indica en
qué factor se contrae una pequeña desviación radial en un periodo.

La **curva de respuesta de fase infinitesimal** es el gradiente $Z$ de
la fase en unidades de tiempo sobre la órbita. Un desplazamiento pequeño
$\Delta x$ produce un cambio temporal de aproximadamente $Z\cdot\Delta x$.
XPPAUT normaliza $Z$ para que $Z\cdot f=1$. Divide el cambio entre el
periodo para expresarlo en ciclos. Con `prc.plot("X", "Y")` compara
la sensibilidad a impulsos en cada dirección a lo largo de la órbita.

## Predice los desfases constantes

Para dos relojes idénticos con acoplamiento débil, la reducción de fase
describe la interacción. La función promediada $H(\phi)$ se calcula con
el adjunto y el acoplamiento evaluados a lo largo del ciclo. El desfase
$\phi=\theta_2-\theta_1$, expresado aquí **en unidades de tiempo**,
satisface $\dot\phi=-2\epsilon H_{\rm odd}(\phi)$ a primer orden en la
intensidad de acoplamiento $\epsilon$.

<!-- lesson block: python -->

Con este acoplamiento, la parte impar es
$H_{\rm odd}(\phi)=\sin(w\phi)/w$. Para acoplamiento positivo, un cero
con pendiente positiva indica un desfase estable. La salida en ciclos
es próxima a `(0.0, True)` y `(0.5, False)`. Invierte el signo de las dos
leyes de acoplamiento para intercambiar la estabilidad. Cuando la
pendiente en el cero es muy pequeña, el error numérico y los términos
de orden superior pueden afectar a la predicción de primer orden.

Fija `q=0` y vuelve a calcular el ciclo completo y el adjunto. Las
isócronas se enderezan y la parte impar de la interacción de este par
se mantiene. Compruébalo con el cuaderno de fase. La
[guía de análisis en Python](../../python/analysis.md#asymptotic-phase-isochrons-and-phase-reduction)
(en inglés) detalla los métodos y las opciones de exportación.

## Cuando los relojes tienen frecuencias distintas

Llama $\delta$ al ángulo del segundo reloj menos el del primero, en
radianes. Si la diferencia de frecuencias angulares sin acoplamiento
es $\Delta\omega$, la difusión simétrica débil de intensidad $\kappa$ da

$$
\dot\delta=\Delta\omega-2\kappa\sin\delta.
$$

Un desfase constante estable corresponde a un cero de la deriva con
pendiente negativa. Si $0\le\Delta\omega<2\kappa$, está en
$\arcsin(\Delta\omega/(2\kappa))$. En $\Delta\omega=2\kappa$ se unen
los ceros estable e inestable. Por encima del umbral hay deriva.
Con el acoplamiento inicial de 0.015, lleva la diferencia de frecuencias
a 0.030 y después a 0.031. ¿Qué ocurre con los dos puntos?

<section class="phase-clock" data-phase-lock hidden aria-label="Sincronización interactiva de dos relojes">
  <div class="phase-clock__controls">
    <label>Diferencia de frecuencias <span data-lock-value="detuning" aria-hidden="true"></span>
      <input data-lock="detuning" type="range" min="0" max="0.05" step="0.001" value="0.018">
    </label>
    <label>Intensidad del acoplamiento <span data-lock-value="coupling" aria-hidden="true"></span>
      <input data-lock="coupling" type="range" min="0.005" max="0.03" step="0.001" value="0.015">
    </label>
  </div>
  <canvas width="560" height="260" role="img" aria-label="Deriva angular en función del desfase. El punto relleno indica un desfase estable y el punto hueco indica uno inestable."></canvas>
  <output aria-live="polite"></output>
</section>

Descarga [coupled-clocks.ode](../files/coupled-clocks.ode){ download="coupled-clocks.ode" }
y ábrelo en XPP Lab. El modelo completo integra las cuatro coordenadas
cartesianas. La variable auxiliar `lag` expresa el desfase en ciclos
entre −0.5 y 0.5.

1. Pulsa **Run** y representa `LAG` en **Time Series**. Con `DW=0.018`
   y `KAPPA=0.015` el desfase se acerca a 0.102 ciclos.
2. En **Workspace > Parameters**, pon `DW=0.036` y vuelve a simular.
   Los saltos en `LAG` marcan los cruces del límite del intervalo.
   El segundo reloj sigue adelantándose.
3. Mantén `DW=0.036` y aumenta `KAPPA` hasta recuperar la sincronización.
   Compara el umbral de la simulación completa con $\Delta\omega/2$.

<!-- lesson block: python -->

### Mide el umbral

Para localizar los ceros, ejecuta [phase_locks](../../reference/phase_locks.md)
sobre el reloj individual ya preparado. Usa `STRENGTH=KAPPA` y
`DETUNING=DW/(2*pi)`. Obtendrás cada desfase aislado en ciclos y su
estabilidad.

Mantén `KAPPA=0.015` y compara `DW=0.029` con `DW=0.031`. En el primer
caso, el modelo completo tiende a 0.20879136 ciclos. Si partes 0.005
ciclos a cada lado del desfase inestable previsto, 0.29120864, obtienes
el mismo desfase final reducido al intervalo. La trayectoria iniciada
por encima del desfase inestable da una vuelta más.

Por encima del umbral, el tiempo de una vuelta se obtiene integrando el
inverso de la deriva angular. El ritmo medio es
$\sqrt{\Delta\omega^2-(2\kappa)^2}/(2\pi)$ ciclos por unidad de tiempo.
Con `DW=0.031` se midió 0.00124304 tanto en el modelo reducido como en el
completo.

La deriva media puede coincidir aunque los transitorios largos difieran.
Durante 6000 unidades de tiempo, el máximo error circular fue de `2.2e-4`
ciclos con 600 puntos para la interacción y paso RK4 de `0.05` en el modelo
completo. Aumentar solo la malla a 1800 puntos dio `7.1e-5`. Reducir solo
el paso a la mitad dio `1.3e-4`. Con ambos cambios se obtuvo `3.5e-6`,
dentro del objetivo de `1e-5` para este modelo simétrico.

Guarda el [programa de comprobación del umbral](../files/detuned-threshold.py){ download="detuned-threshold.py" }
junto al [modelo de dos relojes](../files/coupled-clocks.ode){ download="coupled-clocks.ode" }
y ejecútalo para reproducir estas medidas.

### Compara la fase y la amplitud en el modelo completo

En los dos ensayos, $\Delta\omega/(2\kappa)=0.75$. La ecuación de fase
predice un desfase de 0.134973 ciclos. Al integrar el modelo completo
con XPPAUT se obtiene ese desfase y se observa el efecto de la difusión
sobre el radio de cada reloj.

| Acoplamiento `KAPPA` | Diferencia de frecuencias `DW` | `LAG` final en ciclos | Radio final del primer reloj |
| ---: | ---: | ---: | ---: |
| 0.024 | 0.036 | 0.1349734 | 0.995929 |
| 0.400 | 0.600 | 0.1349733 | 0.929825 |

En el escritorio, introduce los dos pares de parámetros y representa
`LAG` en **Time Series**. Las dos curvas tienden al mismo valor. En
**Phase Plane** elige `X1` e `Y1` para ver la órbita más pequeña al
aumentar el acoplamiento. La reducción predice el desfase. El sistema
completo da también la forma y la amplitud. La coincidencia del desfase
es específica de este par simétrico. Contrasta siempre el modelo completo
cuando el acoplamiento sea fuerte o la pendiente en el cero sea pequeña.

Para superponer los desfases reducido y observado, abre
[Synchronization comparison](../../reference/phase_compare.md) en el reloj
individual y elige el modelo acoplado. En **Detuning** introduce el valor
numérico de `DW/(2*pi)`. Selecciona `LAG` para el desfase y `RADIUS1` y
`RADIUS2` para las amplitudes. El error circular máximo en los dos
transitorios guardados es inferior a `7e-8` ciclos.

Prueba a acoplar solo por `X`. Elimina las dos contribuciones difusivas
en las ecuaciones de `Y` del par, fija `DW=0` e introduce `X'-X` y `0`
como expresiones del acoplamiento en el oscilador individual. Con
`KAPPA=0.024`, el máximo error circular ronda 0.0040 ciclos y el primer
radio baja hasta 0.990. Con `KAPPA=0.4` el error aumenta a 0.0503 ciclos
y el radio cae a 0.881. Estos errores se refieren al desfase geométrico
del modelo completo. Su relación con la fase asintótica cambia al
alejarse los radios de uno.

<!-- lesson block: python -->

### Acopla dos osciladores de van der Pol

El [programa de comparación de van der Pol](../files/coupled-vanderpol.py){ download="coupled-vanderpol.py" }
inicia dos osciladores idénticos separados por un quinto de ciclo y
acopla sus ecuaciones de `Y`. Mide el desfase a partir de la fase
asintótica de cada trayectoria completa. Con un periodo medido de
6.6633 unidades de tiempo, el error circular máximo durante 90 unidades
pasó de 0.00351 ciclos con intensidad 0.03 a 0.03123 ciclos con intensidad
0.3. En el segundo ensayo, ambos modelos terminan en fase pese al mayor
error durante el transitorio.

### Cambia las frecuencias de dos osciladores de FitzHugh y Nagumo

Ejecuta la [comparación de FitzHugh y Nagumo](../files/coupled-fhn.py){ download="coupled-fhn.py" }
con NumPy, SciPy y XPP Lab. El periodo aislado del modelo incluido es de
39.4744 unidades de tiempo. El programa escala el campo vectorial del
segundo oscilador para imponer una diferencia de frecuencias conocida y
acopla los voltajes por difusión. XPPAUT calcula la respuesta de fase y
los desfases previstos. Una integración independiente con DOP853 mide el
desfase del sistema completo de cuatro variables mediante cruces de
voltaje ascendentes. Este observable mide la separación temporal incluso
cuando el acoplamiento altera la forma de la órbita.

| Acoplamiento | Diferencia (ciclos/tiempo) | Desfase estable previsto (ciclos) | Desfase observado (ciclos) | Recorrido del voltaje del primer oscilador |
| ---: | ---: | ---: | ---: | ---: |
| 0.004 | 0.00025 | 0.08707 | 0.08600 | 3.8218 |
| 0.04 | 0.0025 | 0.08707 | 0.07842 | 3.8131 |

El cociente entre la diferencia de frecuencias y el acoplamiento es igual
en ambos ensayos. Duplicar el paso de muestreo del ciclo de 0.025 a 0.05
modifica el desfase previsto en menos de 0.00005 ciclos. El acoplamiento
más fuerte cambia el desfase del sistema completo mucho más que esa
diferencia de discretización. El recorrido del voltaje aislado es 3.8224.
Con acoplamiento débil, parte a ambos lados del desfase inestable previsto
de 0.45058 ciclos y observa los sentidos opuestos de la deriva.

Por último, conserva el acoplamiento débil y aumenta la diferencia a
0.0008 ciclos por unidad de tiempo. La deriva reducida carece de ceros.
Integrar su inverso a lo largo de una vuelta predice 0.00059065 vueltas
relativas por unidad de tiempo. En el sistema completo, cuatro vueltas
dan 0.00059009. Estos resultados corresponden a la sección, los parámetros
y la reducción de primer orden que se han usado en esta práctica.
