# ¿Puede calentarse en la simulación un objeto que se enfría?

<span class="xl-availability">Navegador · sin instalación</span> <span class="xl-availability">Ampliación en el escritorio y en Python</span>

Un objeto caliente se enfría en una habitación a temperatura constante.
Llamamos $x$ a la diferencia entre la temperatura del objeto y la del
ambiente, dividida por la diferencia inicial. Un modelo sencillo es
$\dot x=-kx$ con $x(0)=1$. Si $k>0$, la solución exacta $x(t)=e^{-kt}$
siempre es positiva y disminuye hasta acercarse a cero.

**Predice qué verás en la pantalla.** ¿Puede una simulación llegar al
instante final previsto y aun así equivocarse en el sentido del cambio?

## Compara métodos numéricos { #experiment }

Empieza con $k=3$ y $h=1$. El navegador ejecuta XPPAUT cinco veces.
El método clásico de Runge–Kutta de cuarto orden (RK4) usa pasos fijos
de $h$, $h/2$ y $h/4$. CVODE elige sus propios pasos internos y guarda
un resultado cada $h$ unidades de tiempo. Primero usa $10^{-3}$ como
tolerancia absoluta y relativa. Después reduce ambas a $10^{-8}$.

<link rel="stylesheet" href="../../files/methods.css">

<section class="xl-methods" hidden data-methods lang="es" aria-label="Compara métodos de integración">
  <div class="methods-inputs">
    <label>Tasa de enfriamiento k
      <select name="k">
        <option>3</option>
        <option>2</option>
        <option>1</option>
      </select>
    </label>
    <label>Paso de referencia h
      <select name="h">
        <option>1</option>
        <option value="0.5">1/2</option>
        <option value="0.25">1/4</option>
        <option value="0.125">1/8</option>
        <option value="0.0625">1/16</option>
      </select>
    </label>
    <button type="button">Comparar cinco simulaciones</button>
  </div>
  <p role="status" aria-atomic="true"></p>
  <div data-results hidden>
    <div class="methods-grid">
      <div>
        <label>Trayectoria que quieres examinar
          <select name="curve"></select>
        </label>
        <svg viewBox="0 0 376 190" role="img" aria-labelledby="methods-key" aria-describedby="methods-readout"></svg>
        <p id="methods-key"><span>Muestras de XPPAUT</span><span>Solución exacta</span></p>
        <label>Examina una muestra <span data-time aria-hidden="true"></span>
          <input type="range" min="0" step="1" name="sample">
        </label>
        <p id="methods-readout" data-readout aria-live="polite" aria-atomic="true"></p>
      </div>
      <div>
        <table class="methods-table">
          <caption>Error en los cinco instantes comunes</caption>
          <thead><tr>
            <th scope="col">Simulación</th>
            <th scope="col">x(4)</th>
            <th scope="col">Error máx. E</th>
          </tr></thead>
          <tbody></tbody>
        </table>
        <p>Las filas de RK4 indican el paso. Las de CVODE indican ambas tolerancias. El círculo marca el instante elegido.</p>
        <p data-ratio></p>
      </div>
    </div>
    <div class="methods-files">
      <a data-model download="methods.ode">Descargar modelo elegido (.ode)</a>
      <a data-csv download="methods.csv">Descargar las cinco simulaciones (.csv)</a>
    </div>
  </div>
</section>
<script type="module" src="../../files/methods.mjs"></script>

Elige una trayectoria y mueve el control de tiempo para examinar las muestras.
Los segmentos continuos unen los valores guardados. Los puntos rellenos
marcan los cinco instantes comunes a las simulaciones. Compara las curvas
con la solución exacta, que aparece en línea discontinua.
Para compartir los ajustes, copia la dirección de la página después de
cambiar $k$ o $h$.

El CSV contiene **todas** las muestras guardadas. Elige las filas con
`common_time=1` para comparar los resultados en $t=0,1,2,3,4$.
En cada simulación, $E$ es el máximo error absoluto en esos cinco
instantes. Un error mayor entre ellos podría pasar inadvertido.
Si el navegador no permite usar los controles,
[haz el mismo experimento en la aplicación de escritorio](#desktop).

## Investiga tres sorpresas { #interpret }

1. **Un crecimiento aparente.** Con los ajustes iniciales, compara el
   resultado del primer paso de RK4 con el valor exacto en $t=1$.
   Mantén $h=1$ y cambia $k$ a 2. ¿Por qué importa el producto $kh$?
2. **Al reducir el paso.** Fija $k=3$ y $h=1/4$. De los pasos probados
   con RK4, ¿cuál es el mayor que cumple $E<10^{-4}$? Repite la prueba
   con $h=1/8$ y compara el cociente de errores con 16.
3. **Una diferencia de temperatura negativa.** Vuelve a $k=3$ y $h=1$.
   Compara los dos valores de CVODE en $t=4$. ¿Es mayor o menor el valor
   exacto que la tolerancia absoluta en cada simulación?

??? success "Por qué una simulación completa puede predecir un calentamiento"
    En esta ecuación, cada paso de RK4 multiplica el estado actual por
    $R(z)=1+z+z^2/2+z^3/6+z^4/24$ con $z=-kh$.
    Para $z=-3$, el factor es 1,375. Tras cuatro pasos, $x$ vale
    aproximadamente **3,57446** en lugar de $e^{-12}\approx 0{,}00000614$.
    El método numérico amplifica el estado. Para $z=-2$, el factor es
    $1/3$. Ahora el estado disminuye, aunque el factor exacto es de
    apenas $e^{-2}\approx 0{,}13534$.

??? success "Comprueba la estabilidad antes de estimar el orden"
    Con $k=3$, los errores para los pasos $1/4$, $1/8$ y $1/16$ son
    aproximadamente $7{,}44\times10^{-4}$, $3{,}37\times10^{-5}$ y
    $1{,}80\times10^{-6}$. El mayor paso que cumple el criterio es **1/8**.
    Cuando el error es proporcional a $h^p$, reducir el paso a la mitad
    divide el error por $2^p$. Estima $p$ con $\log_2(E_{h/2}/E_{h/4})$.
    Solo cabe esperar un valor cercano a cuatro en la zona de convergencia.
    Los pasos demasiado grandes y el almacenamiento en precisión simple
    pueden distorsionar la estimación. Prueba con $k=1$ y $h=1/16$.
    Los dos pasos más pequeños dan el mismo error máximo medido. A esta
    escala, los valores guardados pueden ocultar mejoras adicionales.

??? success "Por qué CVODE puede cruzar el cero"
    Con ambas tolerancias en $10^{-3}$, el valor final exacto es mucho
    menor que la escala de error absoluto. Puede aparecer un valor
    negativo pequeño. Con $10^{-8}$, en esta prueba el valor final es
    positivo y cercano a $e^{-12}$. Las tolerancias controlan estimaciones
    del error local. No garantizan la positividad ni acotan el error global.
    El número de filas guardadas por sí solo dice poco del coste de cálculo.

**¿Qué método elegirías?** En este problema de solución suave, RK4 con
$h=1/8$ cumple el objetivo de error de $10^{-4}$ en los cinco instantes.
Si también importa el signo del pequeño valor final, conviene descartar
las tolerancias más amplias de CVODE aunque el error absoluto en $t=4$
sea inferior a $10^{-4}$. Ante otro problema, decide qué magnitud te
interesa, reduce el paso de RK4 o las tolerancias de CVODE y comprueba
si cambia tu conclusión al comparar los mismos instantes.

## Reproduce el experimento en el escritorio { #desktop }

En la versión de desarrollo también puedes [vincular las muestras y comprobar el efecto del paso](proyectos.md#cursor).

Abre el archivo del modelo elegido o guarda este texto como `methods.ode`.
El [laboratorio de simulación](laboratorio.md) también admite este archivo.
Inspecciona el modelo y aplica los ajustes del archivo antes de simular.
En el código se escribe el punto decimal.

~~~ode
par k=3
x'=-k*x
init x=1
@ total=4,dt=1,meth=rungekutta,nout=1
done
~~~

En la ventana de comandos de la aplicación de escritorio, conserva la
curva de paso grande y superpón la de paso más pequeño. Si hace falta,
ajusta el eje vertical para que abarque de 0 a 4.

~~~text
set k=3 total=4 dt=1 meth=rungekutta nout=1
run
show diagnostics
freeze
set dt=.125
run
show diagnostics
~~~

Examina el [diagnóstico de cada simulación](reference/run.md).
Ambas deben llegar a $t=4$. La primera guarda 5 muestras y la segunda, 33.
Después prueba con `set meth=cvode dt=1 tol=1e-8 atol=1e-8` y vuelve a
simular. Comprueba las dos tolerancias y los instantes de muestreo antes
de comparar los resultados entre versiones.

## Comprueba los cinco instantes comunes en Python { #python }

Ejecuta este ejemplo en la carpeta que contiene `methods.ode` con la versión
de desarrollo de XPP Lab y NumPy. El programa comprueba todos los instantes
de salida antes de tomar una muestra por unidad de tiempo.

~~~python
import numpy as np
import xpplab as xs

with xs.load("methods.ode") as m:
    for dt in (1, 0.5, 0.25, 0.125, 0.0625):
        m.set(k=3, meth="rungekutta", total=4, dt=dt, nout=1)
        run = m.run()
        if run.diagnostics["status"] != "completed":
            raise ValueError(run.diagnostics)
        grid = np.arange(int(4 / dt) + 1) * dt
        if not np.array_equal(run.t, grid) or not np.isfinite(run["X"]).all():
            raise ValueError("Comprueba los instantes de salida y los valores")
        x = run["X"][::int(1 / dt)]
        error = np.max(np.abs(x - np.exp(-3 * np.arange(5))))
        print(dt, x[-1], error)
~~~

Para estudiar otro sistema, [mide el error en un oscilador de resorte](convergencia-numerica.md).
¿Obtienes aún la reducción de error esperada al dividir el paso por dos?
