# Análisis de datos { #data-analysis }

![Curvas de respuesta de fase de Morris-Lecar en sus dos regímenes y un espectro de potencia](../../../images/python-analysis.png)

Estas son las herramientas de *Numerics > stocHastic* y *Numerics >
Averaging* de XPPAUT, ejecutadas con el propio código de XPPAUT. Las
herramientas de densidad espectral, análisis de Fourier e histogramas
analizan la **última simulación** del modelo y la conservan intacta. La
mayoría devuelve una [`Table`](reference.md#xpplab.Table) con columnas
de NumPy identificadas por nombre y los métodos `.to_pandas()` y `.plot()`.

```python
import xpplab as xs
m = xs.load("lecar.ode")
m.run(total=400)
```

## Comprobar un punto fijo { #check-a-fixed-point }

```python
import xpplab as xs

with xs.load(xs.example("classics/wilson_cowan.ode")) as m:
    m.set(drive=0, bias=0, u=.25, v=.25)
    e = m.equilibrium()
    print(e.values, e.eigenvalues)
    print(e.evidence.eigenvalues, e.evidence.issues)
    assert e.stable is None and "near_neutral" in e.evidence.issues
```

En una EDO, comprueba que $f(x)=0$. En un mapa, comprueba que $g(x)-x=0$
y usa el espectro de $Dg$ para determinar la estabilidad. La aplicación de
escritorio, Python y MCP usan la misma
[comprobación del motor](../reference/eq.md). El recuento basado
estrictamente en los signos del espectro original sigue disponible en
`e.unstable_count` y en los CSV antiguos. Usa `e.evidence.unstable_count`
si necesitas un recuento que indique cuándo no hay datos suficientes.
Para seleccionar equilibrios atractores, exige `e.stable is True`.
Si `e.stable` vale `None`, la estabilidad queda sin determinar. En un flujo,
el redondeo puede cambiar el signo de la parte real de un autovalor cercano
al eje imaginario. En un mapa, si el módulo de un multiplicador es casi uno,
el redondeo puede situarlo a uno u otro lado de ese umbral.

**Qué se comprueba.** La API 33 del motor examina ecuaciones explícitas,
deterministas y autónomas con hasta 32 variables de estado. Se excluyen
las dependencias desconocidas, las conmutaciones, los retardos, los
reinicios de estado o de parámetros, el plegado de variables, la dinámica
estocástica y las restricciones implícitas. Si los eventos solo detienen
la integración (`arret`), la conclusión local describe el flujo antes de
la parada. Cada condición debe ser autónoma, finita y estar a más de
$10^{-10}$ de cero en la raíz y a ambos lados de cada coordenada con
pasos escalados de $10^{-4}$ y $5\times10^{-5}$. Un cambio de signo o una
comprobación fallida deja la estabilidad sin resolver. El muestreo puede
pasar por alto una superficie de parada cercana. Una prueba local no
puede demostrar la suavidad ni descartar raíces lejanas. Las versiones
anteriores del motor no proporcionan estas comprobaciones. Para los
retardos constantes admitidos, usa el análisis específico del
[espectro con retardo](#delay-equilibrium-spectra).

1. Para cada variable de estado, define $s_i=\max(1,|x_i|)$. Divide los
   residuos y la corrección estimada de Newton por $s_i$. Exige que
   ambas normas infinito sean como máximo $\sqrt{\epsilon}$ y que el
   inverso del número de condición en norma infinito de la matriz
   jacobiana escalada de las ecuaciones de la raíz sea como mínimo
   $\sqrt{\epsilon}$. Se usa el épsilon de máquina de binary64.
2. Compara el espectro original con el que calcula la rutina de autovalores
   de XPPAUT sobre la linealización de Ridders. Repite el cálculo con pasos
   centrales relativos de $10^{-4}$ y $5\times10^{-5}$. Empareja los
   autovalores restantes más cercanos y mide las mayores discrepancias
   absolutas en el plano complejo. El motor actual también propaga una
   primera derivada a través de las expresiones compiladas en el punto
   candidato y en la dirección de cada variable de estado. Comprueba que
   los valores coincidan con los del motor. Si `lgamma` depende del estado
   o falta una derivada, la estabilidad queda sin resolver.
3. La banda empírica es el máximo entre el doble de la discrepancia
   original, el cuádruple de cada discrepancia de las repeticiones o del
   error escalado de la derivada y
   $8\sqrt{\epsilon}\max(1,\lVert S^{-1}AS\rVert_\infty)$, donde $S$ es
   diagonal con elementos $s_i$ y $A$ es la matriz jacobiana verificada de
   la dinámica. El error de la derivada incluye la estimación de Ridders,
   la discrepancia escalada respecto de la derivada local más una
   estimación de la contribución del redondeo y la diferencia entre ambos
   espectros. La derivada local puede impedir que se asigne una
   clasificación. Las coordenadas y los espectros publicados permanecen
   intactos. Exige que coincidan los signos de las partes reales o de los
   módulos menos uno, y que la distancia verificada a la frontera sea mayor
   que la banda. Si la distancia entre dos autovalores es igual o inferior
   al doble de la banda, deja su tipo sin determinar. Este diagnóstico
   numérico no proporciona una cota certificada del error para una matriz
   no normal.
4. En la API 37 se comprueba la sensibilidad a un cambio de unidades de las
   variables de estado. Repite el cálculo de autovalores tras un escalado
   diagonal reversible por potencias de dos. Empieza cerca de $S$ y haz
   hasta cuatro pasadas para aproximar entre sí las normas de filas y
   columnas sin contar la diagonal. Si el desplazamiento del espectro
   supera la misma banda, los signos quedan sin resolver. Para conocer la
   idea en la que se basa esta prueba, consulta la
   [documentación de LAPACK sobre equilibrado](https://netlib.org/lapack/lug/node94.html).
5. Examina la frontera de estabilidad cerca de cada modo que quede fuera de
   la banda. En un flujo usa $z=i\,\mathrm{Im}(\lambda)$ y en un mapa usa
   $z=\lambda/|\lambda|$ para los multiplicadores no nulos. Con
   $B=S^{-1}AS-\mathrm{Re}(z)I$ y $w=|\mathrm{Im}(z)|$, comprueba el
   inverso del número de condición en norma infinito de
   $\left(\begin{smallmatrix}B&wI\\-wI&B\end{smallmatrix}\right)$
   (solo de $B$ si $w=0$). Para un mapa se usa la matriz jacobiana de la
   dinámica antes de restar la identidad. También se comprueba la derivada
   local si difiere de la matriz extrapolada. Las cotas obtenidas por
   dominancia diagonal o por tener una parte simétrica definida pueden
   evitar una factorización. Si el valor es como máximo $64\epsilon$, se
   activa el indicador 8 (`ill_conditioned`). Un cambio de unidades o una
   raíz mal condicionada también pueden activarlo. El factor 64 es la
   dimensión máxima del bloque real y fija un umbral de advertencia
   numérica. El valor de `rcond` sigue refiriéndose únicamente a las
   ecuaciones de la raíz.
6. Si el espectro original está suficientemente alejado de la frontera y
   solo el residuo o la corrección impiden determinar la estabilidad, se
   puede hacer otro cálculo con el método de Newton de XPPAUT. Conserva las
   advertencias sobre autovalores agrupados aunque en el nuevo punto
   parezcan separados. Tanto la corrección estimada original como el
   desplazamiento final deben ser como máximo $\sqrt[3]{\epsilon}$ en las
   coordenadas escaladas. Deben mejorar el residuo y la corrección. Repite
   todas las comprobaciones en el punto cercano y sigue comparando con el
   espectro original. Si falla alguna comprobación, el fallo original
   sigue visible. La solicitud nativa de 12 campos solo examina el punto
   proporcionado.

`e.values` y `e.eigenvalues` siempre describen la solución original.
`e.evidence.point`, `e.evidence.drift` y los campos que empiezan por
`raw_` permiten distinguirla de un punto comprobado por separado.
Para reproducir la comprobación en una investigación con un agente,
conserva todas las estimaciones iniciales y la versión del motor. La
herramienta `equilibria` registra cada fallo y cada intento agrupado, y
verifica la secuencia en su script de Python. La agrupación facilita el
cálculo numérico, pero no demuestra la unicidad.

Para repasar los fundamentos matemáticos, consulta la
[estabilidad de los equilibrios](https://www.scholarpedia.org/article/Equilibrium_point)
y el [análisis de LAPACK sobre la sensibilidad de los autovalores](https://netlib.org/lapack/lug/node102.html).

El [estudio de los osciladores acoplados y el mapa](https://github.com/CesarPerdomoDiaz/xpplab/tree/237fbcb1580eca3036170320b0be2ab36d822f55/examples/studies/spectral-boundary)
incluye 112 comprobaciones con matrices triangulares de autovalores
conocidos. El origen resuelve exactamente ambas ecuaciones. Aunque las
derivadas numéricas coincidan, puede pasar inadvertida una dirección de
crecimiento. Estas [pruebas con la inversa desplazada](https://www.cs.ox.ac.uk/pseudospectra/intro.html)
examinan frecuencias concretas y no ofrecen garantías entre ellas.

## Seguir una raíz a través de una frontera de estabilidad { #follow-a-root-through-a-stability-boundary }

El origen de un sistema lineal con rotación puede pasar de foco estable
a foco inestable. Cuando la tasa de crecimiento es cero, tiene dos
autovalores imaginarios. Para que haya atracción estricta, la parte real
de ambos debe ser negativa.

```python
import xpplab as xs

source = """par a=0
x'=a*x-y
y'=x+a*y
done
"""
with xs.Model.from_text(source) as model:
    rows = model.equilibrium_sweep("a", [-.1, 0, .1, 0], checked=True)

assert rows.status == ("stable", "unresolved", "unstable", "unresolved")
print(rows.issues[1], rows["eq_margin"][1], rows["eq_band"][1])
rows.to_csv("checked.csv")
rows.raw.to_csv("original.csv")
ax = rows.plot("X")
```

Las dos visitas a cero se conservan en filas independientes. Las columnas
originales `stable` y `unstable` cuentan los autovalores de XPPAUT a cada
lado de la frontera. `eq_stable` y `eq_unstable` solo están disponibles
cuando se superan las comprobaciones numéricas. Un autovalor repetido puede
provocar una advertencia sobre el tipo aunque el signo esté claro. Si la
búsqueda falla, todos los valores posteriores al dato de entrada son NaN.
Si el signo queda sin resolver, la raíz sigue presente.

A partir de la API 34, cada fila incluye los campos de la
[comprobación del equilibrio](../reference/eq.md).
`rows.evidence["eq_flags"]` es la máscara de advertencias. Esta vista usa
siempre los nombres canónicos de las comprobaciones. Si una variable de
estado o un parámetro se llama igual, tanto la tabla completa como el CSV
añaden el prefijo `xpplab_result_` al campo calculado y conservan la
columna original del modelo. MCP incluye un recuento y el primer ejemplo
de cada advertencia, incluso cuando un autovalor agrupado tiene un signo de
estabilidad claro. `eq_residual`, `eq_correction` y `eq_rcond` examinan la
raíz. `eq_margin` y `eq_band` describen el espectro. `eq_drift` indica la
distancia escalada desde el estado comunicado por XPPAUT hasta el estado
`checked_`. Los campos `eq_raw_` conservan las comprobaciones originales.
La búsqueda siguiente siempre parte de la última raíz de XPPAUT sin
corregir. Entre dos visitas, una rama puede cambiar de sentido o terminar.
Usa [AUTO](../reference/auto-steady.md) si sospechas que hay un pliegue.

## Guardar y verificar una búsqueda de equilibrios { #save-and-verify-an-equilibrium-search }

Las herramientas `equilibria` y `find_equilibria` del motor C guardan un
`study` en JSON junto a sus resultados habituales. La
[herramienta equilibrium_study](../agents.md#verify-a-completed-equilibrium-search)
y [`read_equilibria`](reference.md#xpplab.equilibria.read_equilibria)
permiten examinar el estudio sin abrir el modelo. Cada candidato devuelto
conserva el estado completo en el orden del modelo, el espectro original
completo y la comprobación de estabilidad de la API 33 o posterior. Si la
decisión de estabilidad es nula, queda sin resolver. Los motores anteriores
carecen de una comprobación independiente.

```python
from contextlib import closing
from xpplab.mcp import Session
from xpplab.equilibria import read_equilibria

model = "x'=x-x^3\ny'=1.5*(y-y^3)\ndone\n"
box = {"x": [-1.5, 1.5], "y": [-1.5, 1.5]}
with closing(Session(workdir="checks")) as session:
    result = session.find_equilibria(model, guesses=200, box=box, seed=17)

study = read_equilibria(result["study"])
print(study.counts)
for root in study.roots:
    print(root.values, root.kind, root.evidence)

# Run only trusted source.
repeat = study.replay(workdir="repeat")
print(study.compare(repeat))
```

En cada coordenada las raíces escalares son $-1, 0, 1$. Los elementos de
la diagonal de la matriz jacobiana son $1-3x^2$ y $1.5(1-3y^2)$. Se
obtienen cuatro sumideros, cuatro sillas y una fuente. Compara los
resultados con esas nueve combinaciones. En una ejecución en Windows con
la API 33, esta búsqueda con semilla encontró las nueve. Con los 100
puntos de partida predeterminados en $[-10,10]^2$ se encontraron ocho y la
reproducción devolvió exactamente esas ocho. Comprueba la cobertura de
forma independiente cuando las ecuaciones lo permitan. La región inicial
solo restringe los puntos de partida. Las iteraciones de Newton pueden
salir de ella. Llegar así a una raíz no indica si existe atracción física
desde el punto inicial. Para ello, usa los
[experimentos de cuencas](#finite-time-attraction-basins).

El campo `coverage` explica de qué observaciones se dispone.

* `distinct_roots_only` registra el número de puntos de partida de Monte
  Carlo solicitados, la región inicial completa, la tolerancia, la semilla
  opcional y los candidatos distintos que devolvió XPPAUT. No se dispone
  del número de intentos fallidos ni agrupados. El CSV conserva el espectro
  original y el recuento de autovalores de signo inestable.
  `study.roots.to_csv("copy.csv")` permite reconstruirlo a partir del JSON.
* `all_attempts` guarda las condiciones iniciales seguidas de cada estimación
  inicial explícita de Newton. Lee `study.record["attempts"]` en orden. Si
  el intento tuvo éxito, `index` se refiere a `study.roots` y cuenta desde
  cero. Cada intento agrupado también conserva su propio candidato. Los
  fallos conservan el mensaje y el código del motor cuando está disponible.

El estudio registra los bytes del código fuente, los parámetros efectivos,
las condiciones iniciales, las opciones, la identidad del motor y los
datos de entrada de la búsqueda. `compare` indica por separado los cambios
de software y comprueba la coincidencia exacta de los resultados en orden,
incluida la huella del CSV original cuando está disponible.
`first_result_difference` identifica por posición el primer campo que
cambió, por ejemplo `roots[0].evidence.repeat_difference`. Al leer se
verifican las sumas de comprobación y la coherencia interna. Solo `replay`
ejecuta el modelo y comprueba los resultados numéricos. Úsalo con modelos
deterministas de confianza sin dependencias externas. Si hay una
incidencia en `replay_issue`, por ejemplo un archivo de inclusión
necesario, el estudio solo se puede inspeccionar y comparar. La
reproducción escribe archivos nuevos y señala cualquier discrepancia,
incluidos los cambios de orden o redondeo. Estas búsquedas completadas
carecen de puntos de control intermedios.

### Interpretar el número de candidatos cerca de un pliegue { #interpret-candidate-counts-near-a-fold }

El recuento `roots`, la lista `equilibria` y el campo `roots_found` de
Monte Carlo incluyen los candidatos numéricos sin resolver. Lee
`study.candidate_note` junto con las comprobaciones de cada candidato.
Varios candidatos pueden aproximar el mismo equilibrio. También puede
aparecer un candidato donde no existe ningún equilibrio.

Por ejemplo, con una extracción constante $h$, el modelo escalar
$x'=x(1-x)-h$ tiene como miembro derecho

$$
\frac14-h-\left(x-\frac12\right)^2.
$$

Para $h=0.25000001$ esta expresión es estrictamente negativa. Aun así,
con la tolerancia predeterminada de Newton en XPPAUT, la ejecución con la
API 34 en Windows devolvió tres candidatos a partir de los valores
iniciales explícitos 0,9, 0,1 y 0,5. Veinte puntos de partida de Monte
Carlo en $[0,1]$ con semilla 17 dieron dos candidatos. En todos los casos,
la estabilidad quedó sin resolver. `large_residual` o `large_correction`
pueden indicar una precisión insuficiente de la raíz. Por sí sola, la
advertencia `near_neutral` se refiere a la distancia a la frontera de
estabilidad, incluso si la raíz es precisa. Repetir una búsqueda solo
comprueba si se reproducen las medidas registradas.

## Espectros { #spectra }

```python
m.fourier("V")                  # freq, cos, sin: the Fourier series of V
m.power("V")                    # freq, amplitude, phase
m.spectrum("V", length=512)     # Welch power spectral density
m.spectrum("V", "W", kind="coherence", length=256, window="hann")
```

`fourier` y `power` tratan toda la simulación como un período. Las
frecuencias se obtienen dividiendo el índice de modo k por la duración de
la simulación. `spectrum` promedia las FFT de ventanas de `length` puntos
que se solapan a la mitad (*Spec.dns* de XPPAUT). `kind` admite `"psd"`,
`"cross"` (el módulo del espectro cruzado) y `"coherence"`. `window` admite
`"square"`, `"parzen"`, `"hamming"` (la opción predeterminada),
`"bartlett"` y `"hann"`.

## Histogramas, correlaciones y estadística { #histograms-correlations-statistics }

```python
m.histogram("V", bins=50)                    # bin (left edge), count
m.histogram("V", bins=50, condition="W>0.2") # count only where W > 0.2
m.histogram2d("V", "W", bins=(20, 20))       # x, y, fraction of points
m.correlation("V", lags=100)                 # autocorrelation: lag, correlation
m.correlation("V", "W", lags=100, fft=True)  # cross-correlation by FFT
mean, sd = m.mean("V")
```

Por defecto se usa el intervalo de valores de la columna en la simulación.
Indica `range=(lo, hi)` para fijarlo. Las correlaciones restan las medias
(son covarianzas) y expresan los desfases en unidades de tiempo.

## Espectro completo de Lyapunov { #full-lyapunov-spectrum }

`m.lyapunov_spectrum(100, transient=20, interval=.25)` calcula todos los
exponentes de tiempo finito de un modelo determinista suave a partir de las
condiciones iniciales. Examina la última fila y repite el cálculo con
tiempos de medición mayores. En un flujo, compara la suma con la
divergencia media. El [ejemplo resuelto](../reference/lyap_spectrum.md)
incluye un cuaderno descargable.

## Exponente de Lyapunov { #liapunov-exponent }

```python
m = xs.load("lorenz.ode")
m.run(total=200)
m.lyapunov()                    # about 0.9: chaos
```

Este método de XPPAUT estima el mayor exponente de Lyapunov. Junto al estado se
integra una copia desplazada en `JAC_EPS` (0,001 por defecto). Tras cada
paso de salida se acumula el logaritmo del factor de crecimiento de la
distancia entre ambos estados y se vuelve a situar la copia a distancia
`JAC_EPS`. El exponente es la suma dividida por el tiempo. `lyapunov()`
hace este cálculo al integrar desde las condiciones iniciales en doble
precisión, durante el mismo intervalo que cubriría una simulación. No
almacena datos, de modo que la última simulación permanece intacta. Si se
llama después de `m.run(...)`, sigue la misma trayectoria. Al igual que
en `run()`, primero se aplican los argumentos por nombre, como en
`m.lyapunov(total=1000, trans=100)`.

Usa una simulación larga que ya se haya asentado en el atractor u omite
el inicio con `trans`. El resultado es negativo en un equilibrio estable y
cercano a cero en un ciclo límite. Con un método de paso fijo, reducir
`jac_eps` (por ejemplo a 1e-6) aproxima el resultado al exponente de las
ecuaciones linealizadas. Con un método adaptativo, mantén `tol` muy por
debajo de `jac_eps`. CVODE con su valor predeterminado `tol=0.001` da
resultados sin sentido en este cálculo. Se rechazan los modelos con
retardos, integrales o ruido.

`m.lyapunov(stored=True)` usa la rutina de XPPAUT (*stocHastic > Liapunov*)
sobre la última simulación almacenada. Se integra de nuevo cada paso de
salida desde un punto almacenado y se compara con el siguiente. XPPAUT
guarda las simulaciones, incluidos los tiempos, en precisión simple (unas
siete cifras). Cuando el tiempo o alguna variable alcanzan valores grandes,
el redondeo de los datos almacenados y de la longitud del paso llega a ser
comparable con la perturbación y la estimación deja de ser fiable.

| Simulación | `lyapunov()` | `lyapunov(stored=True)` |
|---|---|---|
| `lorenz.ode`, `total=200` | 0.88 | 0.86 |
| `lorenz.ode`, `total=1000` | 0.88 | 7.6 |
| `vdp.ode` (un ciclo límite), `total=5000` | -0.001 | -2.5 |
| Péndulo forzado, 1500 períodos | 0.113 | -0.185 |
| El mismo con `fold=th` | 0.113 | 1.47 |

El péndulo forzado sigue `th' = p` y `p' = -0.5*p - sin(th) + 1.5*cos(Om*t)`
con `Om = 0.6666667`, un paso `dt` igual a 1/500 del
período `2*pi/Om` y `bound=1e6`. Parte de `th = p = 0`. Es caótico y su
mayor exponente ronda 0,11. En 1500 períodos el tiempo alcanza 14 000,
valor para el que la precisión simple solo conserva tres decimales,
mientras que cada paso mide 0,019. Con `fold=th`, el ángulo almacenado
también da un salto de `2*pi` en cada vuelta.

## Espectros de equilibrios con retardo { #delay-equilibrium-spectra }

`xs.delay_spectrum(A0, lags, delayed)` emplea la colocación de Chebyshev
y el método de Newton con sistema bordeado de la versión etiquetada de
XPPAUT 8.4.2 para estimar las raíces características distintas con mayor
parte real de la linealización dada. Para
$x'(t)=A_0x(t)+\sum_k A_k x(t-\tau_k)$, asigna una fila a cada ecuación y
una columna a cada variable de estado, con una matriz $A_k$ por cada
retardo estrictamente positivo en las mismas unidades de tiempo del modelo.
Incorpora a $A_0$ cualquier término de retardo nulo. Con una lista vacía
de retardos se recupera el espectro matricial ordinario. Antes de llamar a
la función, deduce las matrices en el equilibrio que te interesa.
[Código de la versión original etiquetada](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/del_spec.c) · [Breda, Maset y Vermiglio](https://epubs.siam.org/doi/10.1137/030601600)

```python
import numpy as np
import xpplab as xs

for factor in (.9, 1, 1.1):
    k = factor*np.pi/2
    result = xs.delay_spectrum([[0]], [1], [[[-k]]], count=4, mesh=40)
    print(factor, result.positive_candidates, result.roots[:2])
```

En este caso de control escalar, $x'=-kx(t-1)$, las raíces corresponden
a las ramas de $W(-k)$. En $k=\pi/2$ el par dominante es $\pm i\pi/2$.
La derivación implícita da $d\mathrm{Re}(\lambda)/dk=k/(1+k^2)>0$ en
ese punto. En los tres valores muestreados, antes, en el cruce y después,
se cuentan 0, 0 y 2 raíces con parte real positiva, respectivamente, con
el umbral absoluto original $\mathrm{Re}(\lambda)>10^{-9}$.

Cada resultado incluye indicadores del refinamiento con Newton, vectores
unitarios del núcleo derecho de
$\Delta(\lambda)=\lambda I-A_0-\sum A_k e^{-\lambda\tau_k}$ y un residuo
relativo. Este último es el menor valor singular de $\Delta$ dividido por
$|\lambda|+\|A_0\|_2+\sum e^{-\mathrm{Re}(\lambda)\tau_k}\|A_k\|_2$.
`mesh_change` mide la distancia a la raíz más cercana devuelta en una
malla más gruesa. Con una malla del tamaño mínimo o una matriz ordinaria
no hay resultado de una malla más gruesa. Ni un residuo pequeño ni la
coincidencia entre dos mallas certifican que se hayan encontrado todas las
raíces del semiplano derecho. La tolerancia relativa de la versión
etiquetada para eliminar duplicados, de aproximadamente 1e−7, puede
fusionar raíces repetidas o muy próximas. Las raíces situadas muy a la
izquierda son especialmente sensibles al tamaño de la malla.

Consulta `result.resolution` y `result.real_part_sign` junto con las
raíces. `positive_candidates` es el recuento nativo, incluidos los
candidatos sin verificar y los que exceden `count`. Por ejemplo, con
$k=10^6$, un candidato obtenido directamente por colocación puede tener
parte real superior a 300. Ese valor no puede ser raíz de
$\lambda+k\exp(-\lambda)=0$. Al tomar módulos resulta
$|\lambda|=k\exp(-\mathrm{Re}\,\lambda)$, por lo que es imposible que la
parte real supere $\log k$ para este valor de $k$. Los candidatos sin
refinar conservan sus valores numéricos en el resultado y su signo se
marca como incierto.

Para los vectores singulares unitarios $u,v$ asociados al menor valor
singular $\sigma$ de $\Delta$, define $d=|u^*\Delta'(\lambda)v|$ y llama $s$
al denominador del residuo anterior. Dos comprobaciones adimensionales y
una estimación de primer orden del error ayudan a distinguir raíces
cercanas.

- `derivative_ratio` divide $d$ por
  $1+\sum\tau_k e^{-\mathrm{Re}(\lambda)\tau_k}\|A_k\|_2$.
  Este cociente debe superar $\sqrt{\epsilon}$ en binary64. Si hay varias
  variables de estado, también debe superar ese umbral el segundo menor
  valor singular dividido por $s$.
- `error_estimate` es $\max(\sigma,\epsilon s)/d$, en unidades de tiempo
  inverso. La comprobación falla si la estimación no es finita o si el
  residuo relativo supera $10^{-8}$. Esta estimación local puede
  subestimar los errores cerca de una raíz múltiple. Cuando $k=1/e$, la
  raíz exacta $-1$ es doble. El residuo calculado puede redondearse a cero
  y aun así la comprobación de la derivada detecta correctamente el problema.
- En los sistemas con retardo también se exige que las raíces refinadas
  superen las comprobaciones en ambas mallas y disten entre sí como máximo
  $10^{-7}(1+|\lambda|)$. Usa un valor de `mesh` superior a 10 para esta
  comparación. Las matrices ordinarias usan las pruebas de
  condicionamiento de una sola malla.
- `sign_margin` también incluye un margen de redondeo. Define
  $D=1+\sum\tau_k e^{-\mathrm{Re}(\lambda)\tau_k}\|A_k\|_2$,
  $\gamma=(n+m+4)\epsilon$ para $n$ variables de estado y $m$ retardos.
  El valor absoluto de la parte real debe superar
  $(\sigma+\gamma(s+|\lambda|D))/d$, la estimación del error y $10^{-9}$.
  También se tiene en cuenta el margen de la malla más gruesa sumado a la
  distancia entre las dos raíces. Una raíz de la malla gruesa compartida
  por dos candidatos cercanos no puede confirmar ambos. Por eso el par
  de Hopf tiene signo `uncertain` incluso si las mallas coinciden.

### ¿Pueden dos raíces negativas ocultar un par inestable? { #can-two-negative-roots-hide-an-unstable-pair }

Sí. Considera $x'(t)=-2x(t-1)$ e $y'(t)=x(t)-0.0001y(t-1000)$.
El determinante característico se factoriza en dos términos escalares.
El término rápido tiene un par conjugado cerca de $0.172816\pm1.673686i$.
Los dos candidatos que devuelve una malla finita pueden pertenecer al
término lento.

```python
import xpplab as xs

result = xs.delay_spectrum(
    [[0., 0.], [1., 0.]], [1., 1000.],
    [[[-2., 0.], [0., 0.]], [[0., 0.], [0., -.0001]]],
    mesh=40, count=2)
print(result.roots, result.real_part_sign)
print(result.positive_candidates, result.coverage)
assert result.coverage.positive_roots == 2
```

Comprueba `coverage` incluso cuando todas las raíces devueltas estén bien
resueltas. La comprobación independiente aplica el
[principio del argumento](https://ocw.mit.edu/courses/18-04-complex-variables-with-applications-spring-2018/44f1db513a6a17d655abe0b6ff7748fc_MIT18_04S18_topic11.pdf)
a $\det\Delta(z)/(z+B)^n$ con $B=\sum_{k\geq0}\|A_k\|_2$.
Todas las raíces del semiplano derecho cerrado cumplen $|z|\leq B$. El
determinante normalizado tiene una fase pequeña en el arco exterior de
radio $4nB$. A lo largo del eje imaginario, el método comprueba el menor
valor singular y acota la variación entre muestras. Exige que coincidan
dos sumas de fase, con un máximo de 4097 frecuencias muestreadas y una
profundidad de bisección de 48.

El recuento incluye las multiplicidades. Si difiere del número original de
candidatos o del número de signos positivos, puede deberse al truncamiento,
a raíces muy próximas o repetidas, a signos sin resolver o a un modo no
detectado. Todas las raíces calculadas siguen disponibles tras la
comprobación. Un recuento de cero no certifica la estabilidad. `None` indica
que no se ha podido determinar el recuento. Examina `coverage.status` y
`coverage.issues` antes de interpretar un signo.
El [estudio de dos escalas temporales](https://github.com/CesarPerdomoDiaz/xpplab/tree/dbc6fae42a2593c7b60f7ac0c643c927fc3492af/examples/studies/delay-coverage)
compara los signos con los obtenidos mediante la función W de Lambert y
varía la unidad de tiempo y el acoplamiento. Para conocer otro método
basado en una discretización multipaso y la corrección de Newton, consulta el
[manual de DDE-BIFTOOL](https://arxiv.org/pdf/1406.7144#page=34).

Usa `result.to_csv("roots.csv")` para guardar los diagnósticos individuales
y el recuento. Una medida o un recuento ausente deja una celda en blanco.
Un agente puede pasar las mismas matrices y la misma malla a
[`delay_spectrum`](../agents.md#what-the-agent-can-do). Su reproducción
en Python comprueba el recuento y los signos locales.

### Historia en ecuaciones con retardo { #delay-histories }

La prueba independiente del tratamiento de la historia en
`python/tests/test_stage_delay.py` usa $x(t)=e^{0.7t}$ desde la historia
prescrita hasta $t=4$, con $x'=ax+1.1x(t-\tau)$ y $a=0.7-1.1e^{-0.7\tau}$.
Para retardos de 0,37, 0,8 y 1,3, la tabla muestra cómo disminuye el error
relativo máximo entre todas las filas guardadas con Runge–Kutta y
`ddehist=1`. La malla más fina se aproxima a la escala de redondeo de la
salida en binary32.

| Paso | Retardo 0.37 | Retardo 0.8 | Retardo 1.3 |
|---|---|---|---|
| 1/4 | 1.16e−5 | 2.86e−5 | 2.05e−5 |
| 1/8 | 2.43e−6 | 1.27e−6 | 9.24e−7 |
| 1/16 | 1.79e−7 | 1.38e−7 | 1.12e−7 |
| 1/32 | 5.59e−8 | 5.59e−8 | 5.59e−8 |

El solucionador de matrices densas admite de 1 a 16 variables de estado,
hasta 32 retardos discretos constantes, de 10 a 40 intervalos de Chebyshev
y hasta 256 incógnitas de colocación en total. Esta operación requiere la
API 30 del motor o posterior. Los cargadores de Python y del código nativo
admiten las API 28 a 38 para las operaciones disponibles en cada versión.
[Referencia de Python](reference.md#xpplab.delay_spectrum)

## Curvas de respuesta de fase { #phase-response-curves }

```python
m.apply_set("snic")
m.parameters["iapp"] = 0.09
prc = m.phase_response()
prc.plot("V")                   # against phase, 0 to 1
prc.period                      # 23.87
```

`phase_response` automatiza los pasos que los usuarios de XPPAUT realizan
a mano.

1. Integra hasta superar el transitorio y llegar al ciclo límite. Por
   defecto, `transient=` toma el tiempo total del modelo.
2. Mide el período mediante los cruces ascendentes de la primera variable
   (o la indicada con `variable=`), o toma el valor dado por `period=`.
3. Integra exactamente un período. Es lo que hace `m.limit_cycle()`, que
   deja ese período como última simulación.
4. Calcula el adjunto de XPPAUT a lo largo del ciclo con `m.adjoint()`.

La columna de cada variable es la *curva de respuesta de fase infinitesimal*
a las perturbaciones de esa variable. Indica cuánto se adelanta el
siguiente evento por unidad de impulso pequeño, en unidades de tiempo.
XPPAUT normaliza el adjunto para que su producto escalar con el campo
vectorial sea 1. Divide por `prc.period` para obtener la respuesta de fase
en ciclos.

El estudio de FitzHugh–Nagumo combina un ciclo alineado y su adjunto para
recuperar el multiplicador transversal de Floquet, la dirección derecha y
la respuesta dual, incluso en el régimen de contracción fuerte. Incluye
un script de reproducción y comprobaciones independientes de precisión.
[Estudio del modo transversal de Floquet](../development/upstream-qualification.md#fitzhughnagumo-transverse-floquet-resolution)

En la figura, el modelo de Morris-Lecar cerca de una bifurcación
silla-nodo en un círculo invariante (SNIC) tiene una curva de respuesta
de fase (PRC) de tipo I. Los impulsos solo adelantan la fase. Cerca de
una bifurcación de Hopf tiene una PRC de tipo II. Los impulsos tempranos
retrasan la fase.

## La función H en osciladores débilmente acoplados { #weakly-coupled-oscillators-the-h-function }

```python
prc = m.phase_response()
h = m.h_function({"V": "V'-V", "W": "0"})   # gap-junction coupling through V
h.plot()
```

Tras calcular el adjunto, `h_function` promedia el acoplamiento a lo largo
de un ciclo para obtener la función de interacción H(phi) del modelo de
fase dθ/dt = ω + ε H(θ̂ − θ). Proporciona una fórmula por variable. Los
nombres con prima (`V'`) designan las variables del otro oscilador. Si hay
tres columnas o más, la tabla también incluye las partes impar y par,
`Hodd` y `Heven`. Para dos osciladores idénticos con acoplamiento simétrico,
la diferencia de fase satisface dφ/dt = −2ε Hodd(φ). Por eso los ceros de
`Hodd` en los que la pendiente es positiva corresponden a estados estables
de sincronización de fase.

## Fase asintótica, isócronas y reducción de fase { #asymptotic-phase-isochrons-and-phase-reduction }

Prepara un ciclo estable de un sistema autónomo con
[`phase_response(align=True)`][xpplab.Model.phase_response]. Esta opción
reduce `DT` para que la malla de salida incluya los dos extremos del
período medido. Conserva la simulación, el adjunto y la configuración de
integración hasta terminar el análisis. Si conoces el período exacto,
indícalo con `period=...`. La [práctica sobre fase](../fase.md)
parte de un modelo con solución conocida.

```python
prc = m.phase_response(align=True)
cycle = m.last_run()
phase, elapsed = m.asymptotic_phase({"V": -15, "W": 0.3})
curves = m.isochrons(count=8, length=0.25, spacing=0.005)
reduced = m.phase_model({"V": "V'-V"})
```

`asymptotic_phase` devuelve la fase en ciclos en `[0, 1)`, medida a partir
del primer punto almacenado. `elapsed` es el tiempo de aproximación en las
unidades de tiempo del modelo. Si el punto está fuera de la cuenca o aún
no se ha acercado al ciclo al llegar a `tmax`, se lanza `EngineError`.

`isochrons` exige exactamente dos variables de EDO y un método de
integración que permita retroceder en el tiempo. Gear y Rosenbrock no
lo permiten. La tabla contiene `phase` y las dos variables. Una fila de
NaN separa las curvas. Representa una columna de estado en función de
la otra y superpón el ciclo guardado. El valor de `floquet_multiplier`
de la tabla mide la contracción transversal durante un período. Los
límites de longitud y de número de puntos pueden truncar las curvas.

```python
ax = cycle.plot("W", x="V")
ax.plot(curves["V"], curves["W"], color="tab:orange")
curves.to_csv("isochrons.csv")
```

`phase_model` devuelve una tabla con el período guardado (`period`), la
fase en unidades de tiempo, las columnas `Z_*` del adjunto y la función
de interacción completa junto con sus partes impar y par. Las columnas
`locked` y `stable` enumeran las diferencias de fase y su estabilidad para
un acoplamiento débil positivo. Los huecos se guardan como NaN. Esta
aproximación de primer orden se aplica al acoplamiento débil de dos
osciladores idénticos cerca de sus ciclos estables.

```python
import numpy as np

reduced.plot("H_odd")
reduced.to_csv("phase-model.csv")
for difference, stable in zip(reduced["locked"], reduced["stable"]):
    if np.isfinite(difference):
        print(difference / reduced.period, bool(stable))  # report cycles
```

Para hallar los estados sincronizados de osciladores con distintas
frecuencias naturales, reutiliza `reduced` en
`m.phase_locks(reduced, strength=0.015, detuning=0.002865)`.
El desajuste de frecuencia es la frecuencia del segundo oscilador menos la
del primero, en ciclos por unidad de tiempo. La columna `locked` devuelta
indica cada desfase en ciclos. La [referencia de phase_locks](../reference/phase_locks.md)
explica los códigos de estabilidad y el caso en que toda diferencia de
fase es estacionaria.

## Ajustar un modelo a los datos { #fitting-a-model-to-data }

El [estudio del resorte no lineal](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/nonlinear-spring)
ajusta dos coeficientes de rigidez a partir de varias amplitudes iniciales
de liberación. Usa mínimos cuadrados con cotas y el motor compartido.
Incluye observaciones exactas e independientes, un registro de desplazamiento
reservado para validación, diagnósticos de sensibilidad, una figura y el
código para reproducir el análisis.

Instala SciPy (`python -m pip install scipy`) para ajustar varios registros
con condiciones iniciales conocidas. El [estimador con cotas](reference.md#parameter-estimation)
combina el método de mínimos cuadrados de SciPy con las ecuaciones de
sensibilidad directa de XPP Lab. Proporciona un modelo suave que use RK4,
sin dependencias externas y con medidas de las variables de estado.
El estimador rechaza los condicionales, las comparaciones y las funciones
no suaves como `heav` y `abs` en la dinámica. Sus derivadas por tramos
pueden pasar por alto cómo cambia el instante de conmutación al variar un
parámetro. Todos los registros deben caber en el intervalo almacenado de
la simulación hacia delante. La cobertura de los extremos se comprueba con
las marcas de tiempo de precisión simple de XPPAUT. Para las observaciones
interiores se interpola en los instantes indicados.

```python
from xpplab.identification import Observation, estimate_parameters

# times, displacement and check_displacement are measured arrays.
training = Observation(times, {"x": displacement}, {"x": 1.0, "v": 0.0},
                       sigma={"x": 0.002})
check = Observation(times, {"x": check_displacement}, {"x": 0.65, "v": 0.0})
fit = estimate_parameters("spring.ode", [training], held_out=[check],
                          bounds={"alpha": (0.5, 4), "beta": (0.1, 3)},
                          starts=[{"alpha": 1, "beta": 0.5}, {"alpha": 3, "beta": 2}],
                          settings={"dt": 0.005, "total": 4})
residual = fit.held_out[0]["x"] - check_displacement
```

Para cada variable de estado medida puedes indicar sus propias desviaciones
estándar positivas. La función objetivo usa las diferencias divididas por
esas desviaciones. Por defecto se usan mínimos cuadrados ordinarios.
`loss="huber"` y `loss="soft_l1"` admiten `f_scale` en unidades de residuos
estandarizados. Examina el resultado de cada estimación inicial en
`fit.attempts`. Los registros reservados para validación no influyen en la
optimización ni en la selección del mejor ajuste. La validación integra
las ecuaciones de estado originales. Una sensibilidad grande que no se
utiliza no puede detener esa simulación. La validación falla si una
variable de estado supera el límite de integración o si los datos guardados
terminan demasiado pronto.

### Puntos de control de una calibración { #calibration-checkpoints }

Usa `run_calibration` cuando el optimizador se inicie desde varios puntos y
necesites detener el experimento, trasladarlo o revisar un fallo más tarde.
Este ejemplo ajusta dos tasas a medidas independientes de pendientes.
La comprobación independiente parte de $y(0)=2$. La última medida se
altera de forma deliberada para comprobar la predicción del modelo ajustado
en un dato que nunca vio.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from xpplab.identification import Observation
from xpplab.calibration import run_calibration, read_calibration

training = Observation([.5, 1.], {"y": [.5, 1.], "x": [1., 2.]},
                       sigma={"y": .04, "x": [.02, .01]})
check = Observation([.75, 1.5], {"y": [2.75, 5.]}, initial={"y": 2.})
with TemporaryDirectory() as folder:
    model = Path(folder) / "rates.ode"
    model.write_text("x'=a+b\ny'=a-b\npar a=1,b=1\n@ total=2,dt=.125\ndone\n")
    first = run_calibration(
        model, [training], held_out=[check], bounds={"b": (-1, 3), "a": (-2, 5)},
        starts=[{"a": 1.5, "b": .5}, {"a": 1., "b": .2}],
        max_starts=1, workdir="rates")

assert first.stop == "budget" and first.estimate is None
print(first.path, first.counts)
finished = read_calibration(first.path).resume()
assert finished.record["restored"] == 1
assert finished.stop == "completed", finished.record["failure"]
fit = finished.estimate
assert fit.parameters == {"b": .5, "a": 1.5}
assert fit.held_out[0]["y"].tolist() == [2.75, 3.5]
assert finished.compare(finished.replay())["same_results"]
```

Las pendientes ajustadas son $a+b=2$ y $a-b=1$. Si se parte de $y(0)=2$,
el valor predicho en el instante 1,5 es 3,5. Su residuo es $3.5-5=-1.5$.
Solo las cuatro observaciones de ajuste intervienen en la función
objetivo y en la matriz de sensibilidad local. Cada registro tiene su
propio estado inicial conocido. Si un ensayo comienza en el estado final
ajustado de otro, la sensibilidad de ese estado final también influye.
Al comprobar una predicción, estudia por separado esos
[recorridos ordenados](simulation.md#revisit-a-parameter).

- Usa entre 1 y 400 estimaciones iniciales completas de los parámetros.
  `max_starts` cuenta todos los intentos nuevos, incluidos los fallidos.
  La condición `cancelled` se evalúa entre arranques. Cada aviso de
  `progress` identifica un resultado que ya se ha guardado.
- El archivo JSON contiene el modelo, las entradas en orden, la
  configuración efectiva del motor y las versiones del software.
  `read_calibration` lo comprueba sin cargar el motor ni SciPy. La
  reanudación y la reproducción ejecutan el modelo archivado. Usa solo
  fuentes de confianza. Para reanudar necesitas el binario original del
  motor y las versiones originales de la API, XPP Lab, NumPy y SciPy.
- Al reanudar se conservan los arranques completados, incluidas sus cotas
  activas, y se repite el arranque incompleto desde su estimación inicial
  original. Las iteraciones internas de SciPy son transitorias. Si se
  guardaron todos los arranques, al reanudar solo queda la evaluación
  final. La reproducción repite de forma independiente el trabajo
  archivado, incluidos los arranques fallidos, y comprueba la coincidencia
  exacta. Ambas acciones escriben archivos nuevos. También puedes
  [inspeccionar o reanudar desde la terminal](simulation.md#recover-a-study-from-the-command-line).
- La convergencia de SciPy por sí sola no demuestra que los parámetros
  sean identificables. Se elige el primer arranque convergente que alcance
  el coste mínimo. Antes de interpretar el resultado, revisa `fit.attempts`,
  `fit.identifiability` y, si está disponible, `fit.uncertainty`. Si no
  converge ningún arranque o falla la evaluación final, `stop` vale
  `"failed"` y `estimate` vale `None`. La etapa y el motivo del fallo se
  conservan en `record["failure"]`.

Un registro JSON completo incluye las predicciones, la matriz jacobiana
ponderada y los diagnósticos. Los residuos de ajuste de la evaluación
final deben coincidir con los del óptimo elegido. El CSV que acompaña al
JSON guarda juntas la medida y la predicción. Solo las filas de ajuste
tienen columnas de derivadas. El orden explícito de los parámetros y
variables de estado se conserva aunque se ordenen las claves del JSON.
Al comparar ajustes, comprueba `same_inputs` y `same_results` por separado.
El segundo incluye los residuos de validación estandarizados y con signo.
Dos predicciones pueden desviarse de las medidas en igual magnitud y
sentidos opuestos y tener la misma raíz del error cuadrático medio (RMS).
`validation_standardized_rms` indica ambos valores y usa `None` si falta
alguna evaluación. La comprobación `same_validation_residuals` necesita
datos de validación de ambos ajustes.

El [experimento de relajación](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/ordered-calibration)
interrumpe un ajuste durante una integración real. Compara la tasa
recuperada con una solución independiente y la usa para predecir un
barrido ordenado. La incertidumbre de la diferencia entre ida y vuelta
tiene en cuenta el parámetro ajustado compartido y el estado que se
transmite de una visita a la siguiente.

### Rango local de los parámetros { #local-parameter-rank }

Parte del origen en el modelo sin ruido $x'=a+b$, $y'=a-b$.
Medir $x(1)=2$ impone una restricción sobre la suma. Una segunda medida
de $y(1)$ permite distinguir las dos tasas. Reservar esa medida para la
validación muestra hasta qué punto el primer experimento predice una
magnitud que no podía determinar.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from xpplab.identification import Observation, estimate_parameters

options = dict(bounds={"a": (0, 2), "b": (0, 2)},
               starts=[{"a": 1.5, "b": .5}, {"a": .5, "b": 1.5}])
x = Observation([1], {"x": [2]})
y = Observation([1], {"y": [-1]})
with TemporaryDirectory() as folder:
    model = Path(folder) / "rates.ode"
    model.write_text("x'=a+b\ny'=a-b\npar a=1,b=1\n@ total=1,dt=.125\ndone\n")
    first = estimate_parameters(model, [x], held_out=[y], **options)
    both = estimate_parameters(model, [x, y], **options)

assert first.identifiability["resolved_rank"] == 1
assert first.attempts[1]["cost_delta"] == 0
assert first.attempts[1]["scaled_distance"] > .7
assert first.held_out[0]["y"][0] == 1
assert both.identifiability["resolved_rank"] == 2
assert abs(both.parameters["a"] - .5) < 1e-6
```

En el primer experimento, el coste del ajuste es cero en ambos arranques.
El primero predice $+1$ para la medida reservada de $-1$. El segundo
experimento usa los dos registros en el ajuste, por lo que harían falta
datos nuevos para comprobar la predicción de forma independiente.

`fit.weighted_jacobian` apila las derivadas del ajuste por registro, luego
por variable de estado y por último por tiempo. Divide cada fila por la
desviación estándar de la observación (1 por defecto). Sea $d_j$ la
anchura del intervalo del parámetro $j$ y sea $A$ la matriz jacobiana tras
multiplicar cada columna por su $d_j$. `fit.scaled_singular_values`
contiene el espectro reducido. Cuando hay menos observaciones que
parámetros, `fit.identifiability["scaled_spectrum"]` incluye además los
ceros que faltan.

Consulta los tres recuentos de `fit.identifiability`. Para $m$ medidas y
$p$ parámetros, llama $s_1$ al mayor valor singular de $A$.

- `numerical_rank` cuenta los valores singulares por encima de
  $\tau=\max(m,p)\,\epsilon_{64}\,s_1$.
- `storage_rank` cuenta los que superan $\tau+\|E\|_F$. La matriz $E$
  estima el efecto de almacenar las muestras de las soluciones tangentes
  en binary32.
- `resolved_rank` suma además al umbral el producto de `perturbation` por
  $s_1$. Por ejemplo, `perturbation=0.01` permite ver qué direcciones
  superan una incertidumbre adicional del 1 % en norma de operador. Los
  valores ajustados permanecen intactos.

Para las muestras almacenadas de las soluciones tangentes $q_j$, sea $I_i$
el operador que evalúa la misma interpolación lineal que el ajuste en la
observación $i$, manteniendo fijos los tiempos guardados. Con redondeo al
valor más cercano y $u=2^{-24}$, usa el siguiente margen por componente.

$$
E_{ij}=\frac{d_j}{\sigma_i}
\left[\frac{u}{1-u} I_i(|q_j|)+2^{-150}\right].
$$

El último término cubre el redondeo de números subnormales. Tomar valores
absolutos antes de interpolar tiene en cuenta la cancelación entre
muestras de salida. La norma de Frobenius acota la norma de operador de
esta perturbación de almacenamiento. Por tanto, el almacenamiento por sí
solo puede desplazar cada valor singular como máximo en esa cantidad.
Esta comprobación conservadora no incluye el redondeo del tiempo ni los
errores de integración, interpolación y modelo. Comprueba por separado el
paso y el intervalo entre salidas guardadas. Si cambias las cotas, los
pesos o los instantes de medida, cambia el experimento y pueden cambiar
estos rangos.

`weak_directions` indica los vectores singulares derechos peor resueltos
en coordenadas escaladas y los cambios que representan en unidades de los
parámetros. Los signos y las bases de los modos repetidos pueden variar
según la plataforma. `active_bounds` recoge los indicadores de cotas de
SciPy. `correlation` está disponible para una solución interior con
pérdida lineal y rango resuelto completo, bajo el supuesto de errores
independientes. En los demás casos, `correlation_withheld` indica los
motivos de la omisión.

Estos son diagnósticos locales de la aplicación que asocia los parámetros
con las observaciones. Un rango bajo puede deberse a los datos, al punto
de funcionamiento o a la precisión finita. Incluso con rango completo
puede haber soluciones alejadas, como los signos opuestos de $x'=a^2$.
Para cada arranque que haya convergido, consulta `cost_delta` y
`scaled_distance` respecto del mejor ajuste. Compara las predicciones
para los datos reservados y comprueba el refinamiento del integrador antes
de interpretar un residuo pequeño.

### Incertidumbre de medida conocida { #known-measurement-uncertainty }

Indica `known_noise=True` solo si los errores de observación son
independientes, aditivos y de media cero, con desviaciones estándar
absolutas conocidas. Proporciona un `sigma` explícito para cada variable
de estado medida en el ajuste. Conserva la opción predeterminada si usas
pesos relativos o si varias muestras comparten un error de calibración
desconocido. Las observaciones reservadas para validación nunca intervienen
en la covarianza.

Considera dos estimaciones independientes de las pendientes $u=a+b$ y
$v=a-b$. La varianza del parámetro transformado $a=(u+v)/2$ es la cuarta
parte de la suma de las varianzas de ambas pendientes. El ruido de medida
conocido da una incertidumbre finita incluso si, por casualidad, ambos
residuos se anulan.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from xpplab.identification import Observation, estimate_parameters

data = Observation([1], {"x": [2], "y": [1]}, sigma={"x": .02, "y": .04})
with TemporaryDirectory() as folder:
    model = Path(folder) / "rates.ode"
    model.write_text("x'=a+b\ny'=a-b\npar a=1,b=1\n@ total=1,dt=.125\ndone\n")
    result = estimate_parameters(
        model, [data], bounds={"a": (0, 2), "b": (0, 2)},
        starts=[{"a": 1.5, "b": .5}], known_noise=True)

report = result.uncertainty
assert not report["withheld"]
assert report["parameter_order"] == ["a", "b"]
np.testing.assert_allclose(report["covariance"],
                           [[.0005, -.0003], [-.0003, .0005]])
assert np.isclose(report["standard_errors"]["a"], np.sqrt(.0005))
```

Sea $J$ la matriz jacobiana del ajuste dividida fila a fila por las
desviaciones estándar conocidas y $D$ la matriz diagonal de las anchuras
de los intervalos de los parámetros. Si $JD=USV^\top$, la covarianza local
es $BB^\top$, donde $B=DVS^{-1}$. La diagonal proporciona las varianzas en
unidades de los parámetros al cuadrado. El cálculo usa directamente los
valores singulares y prescinde del reescalado por la varianza de los
residuos del ajuste. Describe la incertidumbre cerca del óptimo elegido,
condicionada al modelo, las condiciones iniciales y el diseño de las
mediciones. Otros óptimos pueden predecir resultados distintos.

Antes de mostrar los errores estándar, el informe aplica unas
comprobaciones conservadoras.

- Una función de pérdida robusta, una cota activa o un rango resuelto
  incompleto descartan el cálculo lineal sin restricciones. El informe
  enumera los mismos motivos por los que se omite la correlación.
- `ill_conditioned` indica que el umbral de rango supera el 5 % del menor
  valor singular. Una dirección puede superar ese umbral por un margen
  insuficiente para calcular el inverso de forma estable.
- `nonstationary` indica que la corrección de primer orden sigue superando
  0,05 en unidades de error estándar conjunto, aunque el optimizador se
  haya detenido. Su norma es $\lVert U^\top r\rVert_2$, donde $r$ son los
  residuos estandarizados del ajuste. `large_residual` señala que
  $\lVert r\rVert_2/\sqrt{m-p}>10$ cuando $m>p$. Esta última prueba
  detecta incompatibilidades graves con los errores supuestos.
- `output_precision` indica que la cota del error estandarizado debido al
  almacenamiento del estado en binary32 supera 0,05 en norma euclídea.
  La cota usa la misma regla de interpolación que la comprobación de las
  soluciones tangentes, aplicada ahora al estado predicho sin multiplicar
  por la anchura del intervalo de un parámetro. `covariance_range` indica
  que no se pudo representar la covarianza como una matriz finita definida
  positiva.
- `near_bounds` enumera los límites de los parámetros situados a menos de
  tres errores estándar locales. Una restricción estricta puede deformar
  mucho la distribución muestral incluso en un óptimo interior.

Estos umbrales permiten examinar los supuestos numéricos y del modelo.
No establecen la cobertura de los intervalos de confianza ni comprueban
la independencia. Verifica por separado el procedimiento de medida, la
precisión de la integración y la elección del modelo. Si falla alguna
comprobación, `covariance` y `standard_errors` valen `None` y `withheld`
identifica las comprobaciones que impiden el cálculo. Con
`known_noise=False`, todo el campo `uncertainty` queda en `None`.

El [experimento de fuerza conocida](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/known-force-identification)
compara 24 realizaciones emparejadas del ruido en un oscilador amortiguado.
La liberación libre por sí sola no permite identificar la masa. Una carga
de 1,2 mN recuperó el rango local completo, aunque la mediana del error al
predecir la respuesta a una carga independiente fue de 7,44 mm. Con 1,2 N
el rango se mantuvo y ese error bajó a 0,010 mm. El estudio también
contrasta la covarianza local con las derivadas exactas y con la variación
observada al repetir el experimento.

### Ajuste con XPPAUT { #fitting-with-xppaut }

```python
fitted = m.fit("recording.dat", variables="V", parameters=["gca", "gk"])
```

Se usa Levenberg-Marquardt, como en *stocHastic > fIt data* de XPPAUT.
Los datos se pasan en un archivo o una matriz con el tiempo en la primera
columna. `variables` indica las variables del modelo que se van a ajustar
y `columns` sus columnas en los datos (por defecto 2, 3, etc.).
`parameters` enumera los parámetros y las condiciones iniciales que se
van a variar. Parten de sus valores actuales, terminan con los valores
ajustados y se devuelven en un diccionario. Las condiciones iniciales del
modelo se aplican al primer instante de los datos. XPPAUT integra desde
cada instante de medida hasta el siguiente con el método actual, por lo
que las observaciones no tienen que estar equiespaciadas.

## Sensibilidad a los parámetros { #sensitivity-to-parameters }

```python
m = xs.load("lecar.ode")
m.set(total=10, dt=0.05, meth="rungekutta", iapp=0.1)
s = m.sensitivity(["iapp", "gk"])
s.t               # the output times
s["gk"]           # array (time, variables): d(V, W)/d gk at each time
s["gk"][:, 0]     # d V(t) / d gk
```

La sensibilidad S(t) = ∂x(t)/∂p satisface las ecuaciones variacionales
dS/dt = (∂f/∂x) S + ∂f/∂p, con S = 0 al inicio. Las condiciones iniciales
se mantienen fijas, incluso si se expresan en función del parámetro.
XPP Lab deriva las fórmulas del modelo, incluidas las variables fijas,
las funciones del usuario y `if(...)then(...)else(...)`. Añade las
ecuaciones a una copia del modelo como nuevas EDO y las integra con el
método y las opciones del propio modelo, a partir de sus parámetros y
condiciones iniciales actuales. `params` admite un nombre o una lista y
por defecto incluye todos los parámetros. `s.trajectory` contiene la
simulación del modelo ampliado.

Puedes derivar expresiones con `sin`, `cos`, `tan`, `exp`, `ln`,
`log` (logaritmo natural, como en XPPAUT), `log10`, `sqrt`, `abs`, `tanh`,
`sinh`, `cosh`, `atan`, `asin`, `acos` y las funciones `heav`, `sign`,
`flr`, `int` y `not` (derivada cero), además de los operadores `+ - * / ^`
y las expresiones `if(...)then(...)else(...)`.

Ten en cuenta lo siguiente.

- Con un método adaptativo, el control del paso también tiene en cuenta las
  sensibilidades. Por eso las variables pueden diferir ligeramente del
  resultado de `m.run()`. Con paso fijo, los tiempos son los mismos.
- La copia se ejecuta con un valor muy alto de `BOUND` porque las
  sensibilidades de un oscilador crecen con el tiempo y detendrían el
  cálculo al alcanzar el límite del modelo.
- Las matrices (`x[1..n]'=...`), los parámetros derivados (`!a=...`), las
  tablas, los retardos, los mapas, el ruido (`wiener`), los eventos
  (`global`), las condiciones de contorno (`bndry`) y las funciones sin
  derivada disponible aquí (`max`, `min`, `atan2`, etc.) provocan un
  `ValueError` que identifica la característica. Las líneas `only` se omiten.
- El motor devuelve resultados en precisión simple. Para contrastar un
  resultado con diferencias finitas de llamadas repetidas a `m.run()` usa
  un paso relativo cercano a 1e-3, como en `python/tests/test_sensitivity.py`.

## Conjuntos de simulaciones con ruido { #many-noisy-runs-the-ensemble }

```python
ens = m.ensemble(50, total=100)    # XPPAUT's stocHastic > Compute
ens.mean["V"], ens.variance["V"]   # at each time ens.t
ens.std                            # the standard deviation
ens.plot("V")                      # the mean with a band of one sd
ens.to_csv("ens.csv")              # T, V_mean, V_var, W_mean, W_var
```

En los modelos con ruido (`wiener`, `ran()`) las simulaciones parten de
las mismas condiciones iniciales, pero la secuencia de números aleatorios
continúa, por lo que cada simulación es distinta. XPPAUT calcula la media
y la varianza en precisión simple. Coinciden con lo que escribe en modo por
lotes con `@ stoch=1` y `@ stoch=2`. La última simulación se conserva en
`m.last_run()`. Consulta `ens.diagnostics` para detectar momentos negativos
o no finitos, valores positivos expuestos a cancelación numérica y
parámetros del modelo que hayan quedado modificados por eventos.

Para estimar la incertidumbre en un horizonte fijo, usa
`result = m.estimate_ensemble(400, seed=17)`. El estimador restablece
después de cada ensayo las entradas modificadas por eventos.
`sample_variance` usa el denominador $n-1$ y `standard_error` describe
el error de muestreo de la media. Una excepción `xs.EnsembleError` conserva
la simulación rechazada y, si los hubo, el tramo inicial de ensayos
aceptados con una etiqueta independiente. Consulta los
[ejemplos con semilla y el estudio de convergencia](../reference/ensemble.md#fixed-horizon-sampling-uncertainty-in-python).

## Barrido de un parámetro con Range { #range-many-runs-over-a-parameter }

```python
runs = m.sweep("iapp", np.linspace(0, 0.2, 21))              # 21 Trajectories
peaks = m.sweep("iapp", np.linspace(0, 0.2, 21),
                measure=lambda s: s["V"].max())              # an array
lyap = m.sweep("r", np.linspace(20, 30, 31), measure=lambda s: m.lyapunov(),
               continue_runs=True)                           # chaos onset
```

`sweep` corresponde a *Initial conds > Range* en XPPAUT. El nombre puede
ser el de un parámetro o el de una variable (su valor inicial). Con
`continue_runs=True` cada simulación empieza donde terminó la anterior
(«Use old ICs» = No), de modo que se sigue una rama al variar el parámetro.
Cada simulación coincide cifra por cifra con el barrido por lotes de
XPPAUT. Por sí solo, `m.ic_last()` corresponde a *Initial conds > Last*
de XPPAUT.

## Cuencas de equilibrios estables { #basins-of-stable-equilibria }

La interfaz de Python en desarrollo toma muestras de condiciones
iniciales independientes para sistemas de EDO polinómicos autónomos en el
plano. Indica los dos ejes de estado, proporciona estimaciones iniciales
de Newton para los posibles sumideros y elige un radio de proximidad en las
unidades de cada coordenada. El ejemplo usa los dos estados estables del
estudio de biestabilidad incluido en el proyecto.

```python
from xpplab.basins import equilibrium_basins
import numpy as np

axis = np.linspace(-1.5, 1.5, 17)
grid = equilibrium_basins("bistable.ode", {"x": axis, "y": axis},
                          [{"x": -1, "y": -1}, {"x": 1, "y": 1}],
                          radii=[0.02, 0.02], dwell=1, settings={"total": 10})
```

Las etiquetas positivas indican los índices de los equilibrios
proporcionados, contando desde uno. Un cero significa que no se pudo
asignar la trayectoria a ningún equilibrio en el tiempo observado.
Consulta `grid.status` para examinar la cobertura de las salidas y los
fallos numéricos. El muestreo disperso con `refine=True` deja los puntos
sin visitar en -1. El [estudio reproducible de cuencas](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/bistable-basins)
compara ambas cuadrículas y sus puntos finales con una solución explícita.

![Las cuadrículas completa y refinada muestran dos cuencas estables y una frontera diagonal sin resolver](../../../images/bistable-basins.png)

### Cuencas de atracción en tiempo finito { #finite-time-attraction-basins }

El método de Newton puede converger a una silla aunque la trayectoria
que parte de la misma condición inicial se aproxime a un sumidero.
Usa `run_basins` para registrar cada intento de Newton y comprobar por
separado la atracción física. En este ejemplo, la sustitución $u=x-y^2$
da $u'=u-u^3$. El signo de $u(0)$ determina el sumidero. Las condiciones
iniciales situadas exactamente sobre la parábola se acercan a una silla.

```python
import numpy as np
from xpplab.basins import read_basins, run_basins

model = """u=x-y*y
x'=u-u^3-2*y*y
y'=-y
@ total=5,dt=.03125,nout=2,meth=rungekutta
done
"""
part = run_basins(model, {"x": np.linspace(-1, 1, 17), "y": np.linspace(-1, 1, 9)},
                  starts=16, seed=17, radii={"x": .02, "y": .02},
                  dwell=1, max_stages=1, workdir="curved")
assert part.stop == "budget" and part.counts["pending"] == 153
study = read_basins(part.path).resume()
print(study.counts)
assert study.counts["consistent"] == 140
assert study.counts["unresolved"] == 13
assert study.step_changed.sum() == 0
assert study.horizon_changed.sum() == 8
study.plot().figure.savefig("basins.png", bbox_inches="tight")
```

A partir de la API 33 del motor, cada candidato devuelto por Newton
incluye una [comprobación independiente del punto fijo](#check-a-fixed-point).
Para identificar un sumidero, las partes reales de ambos espectros deben
ser menores que `-stability_tol`. Si se verifica otro punto por separado,
la distancia al estado original en cada coordenada debe ser como máximo el
uno por ciento del radio de clasificación correspondiente. Un candidato
casi neutro o mal condicionado queda sin resolver. Si hay autovalores
repetidos, puede quedar incierto el tipo espectral aunque los recuentos
de estabilidad permitan determinar que hay atracción.

Como segundo caso de control, usa dos ecuaciones cúbicas independientes.
Cada una tiene raíces estables en $-1$ y $1$ y una raíz inestable en cero.
De los nueve equilibrios del plano, cuatro son sumideros, cuatro son sillas
y el origen es una fuente. Cada condición inicial fuera de los ejes lleva
al sumidero de su cuadrante. Ninguno de los dos ejes invariantes conduce a
estos cuatro sumideros.

```python
from xpplab.basins import run_basins

axis = [-1.25, -.25, 0., .25, 1.25]
quadrants = run_basins(
    "x'=x-x^3\ny'=1.5*(y-y^3)\n@ total=8,dt=.0625,nout=2\ndone\n",
    {"y": axis, "x": axis}, radii=[.03, .03], dwell=1, starts=64, seed=17)
assert quadrants.counts["consistent"] == 16
assert quadrants.counts["unresolved"] == 9
targets = [r for r in quadrants.record["search"] if r["status"] == "sink"]
assert len(targets) == 4
for target in targets:
    check = target["evidence"]
    assert check["stable_count"] == 2 and check["margin"] > check["neutral_band"]
    print(target["state"], check["point"], check["issues"])
print(quadrants.equilibrium_evidence)
```

En el JSON, `state` y `evidence.point` siguen el orden de los ejes
horizontal y vertical, en este caso primero Y y luego X. El espectro
original de Newton está en `evidence.raw_eigenvalues` y el espectro
independiente en `evidence.eigenvalues`. La entrada `eigenvalues` del
propio equilibrio objetivo conserva la linealización en el estado original.

`equilibrium_evidence` recoge los recuentos de estabilidad del motor nativo
durante la búsqueda y al comprobar los equilibrios objetivo en todas las
etapas completadas. En este ejemplo hay 64 intentos de búsqueda y 12
comprobaciones en las etapas. `unavailable` incluye las búsquedas fallidas
sin raíz, los motores antiguos y los archivos anteriores a estas pruebas.
Al reanudar un estudio, las etapas previas conservan sus comprobaciones
originales. La reproducción realiza mediciones nuevas. Las comparaciones
verifican cada dato disponible en ambos estudios y presentan los dos
resúmenes de cobertura.

La primera etapa integra con el paso de RK4 y la duración del modelo.
La segunda reduce el paso a la mitad y duplica `nout`, conservando el
intervalo físico entre muestras almacenadas. La tercera usa el paso más
fino y una duración mayor, por defecto el doble de la original. Cada
trayectoria completa debe alcanzar el tiempo solicitado dentro de la
precisión de almacenamiento. Para que la etiqueta final sea positiva, en
las tres etapas todas las muestras guardadas que cubren y delimitan el
intervalo final `dwell` deben estar en la misma región rectangular de un
sumidero. Las salidas breves de esa región entre dos muestras guardadas
pueden pasar inadvertidas.

La simulación más larga resuelve ocho celdas adicionales. Su clasificación
final sigue siendo `unresolved` porque las ventanas anteriores dan otro
resultado. Los cinco puntos muestreados sobre la frontera exacta también
quedan sin resolver. Usa `step_checked` y `horizon_checked` para seleccionar
pares de integraciones completas antes de interpretar los indicadores
`*_changed` correspondientes. Si falta una comparación, queda en blanco en
el CSV de todas las celdas.

Para cada trayectoria completa, tanto el JSON como el CSV conservan el
número de muestras de la ventana final, las dos marcas de tiempo que
delimitan su borde izquierdo y el mínimo y el máximo de cada coordenada.
Un punto puede terminar dentro de la región del sumidero sin superar la
prueba de permanencia. Al volver a abrir el estudio se contrastan ambos
extremos con los límites de la región y se comprueban los tiempos y los
recuentos. Esta prueba cubre las muestras almacenadas. No permite excluir
una salida entre dos de ellas.

`study.dwell_evidence` cuenta las trayectorias completas de todas las
etapas. Los registros antiguos que carecen de estas cotas indican
`unavailable`. Una reanudación conserva cada etapa anterior. Una
reproducción vuelve a calcular todas las etapas registradas y guarda
nuevas cotas para las trayectorias completas.

| Estado | Etiqueta | Interpretación |
|---|---:|---|
| `consistent` | Positiva | El mismo sumidero candidato en las tres ventanas |
| `unresolved` | 0 | No hay una asignación común, por ejemplo por tiempo de permanencia insuficiente |
| `failed` o `incomplete_output` | 0 | Falló una integración o los datos guardados no permiten clasificar la trayectoria |
| `unsampled` | -1 | El refinamiento espacial omitió este punto en al menos una etapa |
| `pending` | -1 | Faltan etapas por realizar |
| `no_targets` | -1 | La búsqueda indicada no encontró sumideros que cumplieran los requisitos |

**Búsqueda de equilibrios objetivo.** Proporciona estados iniciales
completos en `guesses` o toma muestras uniformes de una región rectangular
con `starts` y una semilla `seed` de SplitMix64. Por defecto, la búsqueda
toma 32 muestras cuando no hay estimaciones iniciales y ninguna adicional
cuando sí las hay. Se admiten hasta 400 puntos de partida. En
`record["search"]` puedes examinar los estados iniciales, los fallos de
Newton, los candidatos inestables o sin resolver, las raíces repetidas, los
autovalores y los residuos. La tolerancia de Newton es $10^{-10}$. Para
aceptar un candidato, la norma infinito del residuo debe ser como máximo
esa tolerancia, la parte real de cada autovalor debe ser menor que
`-stability_tol` y la norma infinito de la corrección local de Newton no
puede superar el uno por ciento del menor radio de clasificación. En cada
coordenada, la tolerancia para detectar duplicados es el menor valor entre
una milésima del radio y $10^{-8}\max(1,|x|)$. Las regiones de sumideros
distintos deben ser disjuntas. El valor predeterminado de `stability_tol`
es $10^{-6}$ en unidades inversas del tiempo del modelo.

El modelo debe ser un sistema de EDO polinómico autónomo en el plano,
sin dependencias externas. Los ejes definen como máximo 400 estados
iniciales por etapa. Con `refine=True` las longitudes de ambos ejes deben
ser impares. Cada etapa refina de forma independiente las zonas cuyas
esquinas presentan resultados mixtos o sin resolver. Si todas las
esquinas dan el mismo resultado, una cuenca pequeña puede pasar inadvertida.
La búsqueda también puede pasar por alto sumideros. En particular,
`no_targets` no descarta que exista un atractor periódico. Este experimento
solo evalúa la atracción hacia los equilibrios seleccionados dentro de las
ventanas observadas.

**Recuperación y comparación.** También puedes
[inspeccionar o reanudar un estudio desde la línea de comandos](simulation.md#recover-a-study-from-the-command-line).
Cada etapa completada genera un punto de control JSON verificado. Tras una
interrupción, `resume()` repite la etapa incompleta. Cada archivo nuevo
conserva el anterior. Con `read_basins` puedes inspeccionar y comparar sin
ejecutar el modelo. Para reanudar y reproducir debes confiar en el código
fuente. La reanudación requiere la misma configuración efectiva, el mismo
binario del motor y las mismas versiones de la API, XPP Lab y NumPy.
`replay()` repite la búsqueda y las etapas registradas y comprueba la
coincidencia exacta de los resultados comunes, incluidas las cotas de
permanencia si ambas etapas las contienen. `compare()` cuenta los cambios
de etiqueta numérica solo entre los pares de `classified_pairs` con
asignaciones coherentes y objetivos idénticos en el mismo orden. Para
comprobar por separado los cambios de cobertura, usa `changed_status`.

El [ejemplo de frontera curva](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/curved-basins)
contrasta cada punto final y cada etiqueta con la solución explícita.
Las [herramientas de MCP](../agents.md#explore-attraction-to-equilibria)
leen y escriben los mismos archivos.

### Retornos a una sección { #return-visits-to-a-section }

Una trayectoria fuera de las regiones de los sumideros seleccionados
puede volver a una sección a intervalos parecidos. Usa `run_returns`
para examinar solo las celdas marcadas como `unresolved` después de tres
integraciones completas del estudio de cuencas. Se conserva el registro
original de cuencas y se escribe un archivo aparte. Un resultado
`repeatable` describe un conjunto finito de cruces bajo las tolerancias
indicadas. No demuestra que la órbita sea periódica ni atractora.

```python
from xpplab.basins import run_basins
from xpplab.recurrence import run_returns, read_returns

model = """s=x*x+y*y
g=(s-.25)*(1-s)
x'=g*x-y
y'=g*y+x
@ total=64,dt=.03125,maxstor=10000
done
"""
basins = run_basins(model, {"x": [0, 1], "y": [0, .125]},
                    guesses=[{"x": 0, "y": 0}], radii=[.005, .005], dwell=1)
first = run_returns(basins, "y", level=0, direction="rising", intervals=4,
                    min_speed=.2, min_excursion=.1, time_tolerance=.001,
                    state_tolerance={"x": .001, "y": .001}, max_cells=1)
assert first.counts["unrun"] == 1
visits = read_returns(first.path).resume()
assert visits.counts["repeatable"] == 2
assert visits.record["basins"] == basins.record
assert visits.compare(visits.replay())["same_results"]
```

Aquí el círculo exterior gira con velocidad angular uno. Se produce un
cruce positivo de $y=0$ por vuelta, por lo que el intervalo exacto es
$2\pi$. Otros sistemas pueden tener varios cruces con la orientación
elegida por ciclo. `mean_return_time` promedia los intervalos examinados
sin afirmar que correspondan a un período fundamental.

Para cada estado inicial admisible, el motor C ejecuta dos veces cada una
de las tres configuraciones originales de paso y duración, con salida en
cada paso. La trayectoria ordinaria debe alcanzar el punto final guardado
originalmente. La salida de sección de XPPAUT debe coincidir con los
intervalos de cruce en la dirección elegida contados de forma independiente.
El archivo conserva los últimos `intervals + 1` cruces con ambas
coordenadas, las muestras ordinarias adyacentes, la derivada transversal y
los extremos de la coordenada de sección en cada intervalo.

- En la segunda mitad de cada simulación deben aparecer todos los
  intervalos solicitados. El último retorno debe quedar a una distancia
  temporal del final que no supere un intervalo observado más la tolerancia
  temporal. Cada intervalo debe abarcar al menos ocho pasos de integración
  y la trayectoria debe alejarse al menos `min_excursion` a ambos lados
  del plano.
- Tanto el miembro derecho con su signo como la pendiente entre las muestras
  que delimitan el cruce deben alcanzar `min_speed` en la dirección elegida.
  Si el cruce coincide exactamente con un extremo, se necesita una muestra
  posterior estrictamente al otro lado. El cruce registrado debe concordar
  con la interpolación lineal del tiempo y de ambas variables de estado
  dentro de un cuarto de sus tolerancias, con un margen para el
  almacenamiento en binary32.
- La dispersión total de los intervalos comprobados no debe superar
  `time_tolerance`. Para cada coordenada, la dispersión total entre los
  cruces debe quedar dentro de la `state_tolerance` correspondiente en las
  unidades de esa variable. Consulta `summary.reasons` para cada etapa y
  `summary.disagreement` para detectar dependencia del paso o de la duración.

[Comprueba el recuento de celdas guardadas desde la línea de comandos](simulation.md#recover-a-study-from-the-command-line)
o usa el lector de Python. Ambos examinan los datos sin ejecutar el modelo.
Ejecuta `run_returns`, `resume` y `replay` solo con código de confianza.
Para reanudar se requieren el mismo binario del motor y las mismas
versiones de la API, XPP Lab y NumPy. Se guardan puntos de control al
completar cada una de las tres primeras celdas, después cada ocho celdas
y al final de cada lote. Tras una interrupción puede ser necesario repetir
parte del trabajo reciente. El CSV incluye todas las celdas originales.
Marca las omitidas como `excluded` y las admisibles sin terminar como
`unrun`. `no_targets` indica que no hay trayectorias completas admisibles.

El [experimento de retornos en tiempo finito](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/finite-returns)
muestra un círculo inestable y una espiral de decaimiento lento capaces de
superar todas las comprobaciones de retorno en tiempo finito.
La [herramienta de MCP](../agents.md#check-late-returns) utiliza los mismos
archivos y umbrales.

## Problemas de contorno { #boundary-value-problems }

```python
m = xs.load("cable.ode")    # v'' = v, with bndry v-1 and bndry v'
sol = m.bvp()               # shooting from the initial values as a guess
m.get("VX")                 # the initial slope that solves it
```

En modelos con instrucciones `bndry`, `bvp()` aplica el método de disparo
de XPPAUT en [T0, T0 + total]. Si tiene éxito, devuelve la solución y
asigna sus valores iniciales a las condiciones iniciales del modelo.

## Animaciones y 3D { #animations-and-3d }

```python
m = xs.load("pend.ode")
m.run(total=20)
ani = m.animation("pend.ani")   # parsed and evaluated by XPPAUT
ani.frame(100)                  # the shapes at row 100: lines, ellipses, ...
ani.plot(100)                   # one frame with matplotlib
ani.save_gif("pend.gif")        # an animated GIF (needs Pillow)
ani.nullclines("u", "v")        # what the file's xnull and ynull lines draw
ani.grab(.5, .5, .2, .8)        # drag a grab point; runs if the file says runnow=1

xs.load("lorenz.ode").run().plot3d("X", "Y", "Z")
```

Cada figura tiene coordenadas en la ventana de la animación
(`ani.window`, de 0 a 1 salvo que el archivo especifique `dimension`)
y un color de matplotlib.
