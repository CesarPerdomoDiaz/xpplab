# Investiga

<span class="xl-availability">Navegador</span> <span class="xl-availability">Python 0.2.0</span>

**Si cambia la forma de una trayectoria, ¿se pierde la estabilidad?**
Estudia un resorte desde la primera predicción hasta un barrido de
parámetros reproducible. Puedes [ir al barrido completo](#replay) o
[elegir un método para tu propio modelo](#next).

## Comprueba una trayectoria { #experiment }

Suelta la masa desde el reposo en $x=1$ en el sistema adimensional
$\dot x=v$, $\dot v=-x-2\zeta v$. Los valores propios en el origen son
$\lambda_\pm=-\zeta\pm\sqrt{\zeta^2-1}$. Compara $\zeta=0{,}95$, $1$ y
$1{,}05$. ¿Qué ocurre con las **partes reales** cuando se anulan las
partes imaginarias?

La gráfica muestra la predicción analítica. Pulsa **Verificar con XPPAUT**
para integrar el caso elegido en el navegador y comparar las 769 muestras
con la solución exacta. El tiempo de observación selecciona una fila de
esa simulación.

<link rel="stylesheet" href="../../files/research.css">

<section class="xl-research" hidden data-research aria-label="Comprobación de la trayectoria">
  <div class="research-grid">
    <div>
      <label>Amortiguamiento relativo ζ <span aria-hidden="true"></span>
        <input type="range" name="zeta">
      </label>
      <label>Tiempo de observación t <span aria-hidden="true"></span>
        <input type="range" name="time">
      </label>
      <div aria-live="polite" aria-atomic="true">
        <p>Valores propios exactos<strong data-roots></strong></p>
        <p>Solución exacta<strong data-state></strong></p>
      </div>
    </div>
    <svg viewBox="0 0 350 194" role="img" aria-label="Valores propios en el plano complejo para 41 valores del amortiguamiento. Los círculos señalan la selección actual.">
      <path d="M12 92H336 M302 7V173 M22 87v10 M92 87v10 M162 87v10 M232 87v10 M297 22h10 M297 162h10"/>
      <text x="12" y="115">−4</text><text x="82" y="115">−3</text>
      <text x="152" y="115">−2</text><text x="222" y="115">−1</text>
      <text x="309" y="115">0</text><text x="314" y="26">1</text><text x="314" y="166">−1</text>
      <text x="195" y="19">Im λ</text><text x="12" y="81">Re λ</text>
      <g></g>
    </svg>
  </div>
  <p>Los círculos señalan los dos valores propios. Si coinciden, verás un solo círculo.</p>
  <div class="research-actions">
    <button type="button">Verificar con XPPAUT</button>
    <a download="damping.ode" data-model>Descargar damping.ode</a>
    <a download="spring.csv" data-csv hidden>Descargar CSV</a>
  </div>
  <p role="status" aria-atomic="true"></p>
</section>
<script type="module" src="../../files/research.mjs"></script>

[Ver el movimiento](descubre.md?lesson=damping#experiment){ data-spring-link="yes" } ·
[Seguir el retrato de fases](amortiguamiento.md#experiment){ data-spring-link="yes" } ·
[Abrir el modelo en XPP Lab](laboratorio.md?lesson=damping){ data-spring-link="yes" }

Si el amortiguamiento es positivo, ambas partes reales son negativas.
En $\zeta=1$ se pasa de un foco a un nodo con un valor propio doble
igual a $-1$. El origen sigue siendo atractor. Sin amortiguamiento,
el sistema lineal conserva la energía y el origen es un centro.
**Observar la trayectoria durante un tiempo limitado no basta para
determinar la estabilidad.** Para compartir los ajustes, copia la
dirección de la página después de mover un control.

## Reproduce el barrido completo { #replay }

[Descargar research.py con los valores iniciales (ζ = 0,25, t = 4)](../files/research.py){ .md-button download="research.py" data-replay="yes" }

Revisa el programa, que incluye el modelo. En un entorno nuevo de Python,
ejecuta estos comandos desde la carpeta de descarga. El estudio usa la
**versión estable 0.2.0** del paquete de Python con Matplotlib. Para hacer
la comprobación en el navegador no necesitas instalar nada.

~~~sh
python -m pip install "xpplab[plot]==0.2.0"
python research.py
~~~

El programa usa el motor en C para probar 41 valores del amortiguamiento
relativo entre 0 y 2, con incrementos de 0,05. Para cada valor calcula
el equilibrio y sus valores propios e integra de 0 a 12 con el método
de Runge–Kutta de cuarto orden y paso $1/64$. Los ajustes seleccionan el
caso que se destaca en la figura y la fila que se examina. Cada ejecución
crea una carpeta nueva. El programa solo genera **spring.zip** tras
verificar todas las simulaciones.

### Revisa los resultados { #evidence }

- **sweep.csv** recoge el estado en el instante elegido, los dos valores
  propios numéricos y los errores máximos para cada valor del amortiguamiento.
  En $t=4$ y $\zeta=1$, compara el resultado con $x=5e^{-4}$ y $v=-4e^{-4}$.
  La raíz doble es sensible a las perturbaciones. Compara los dos valores
  propios sin exigir que aparezcan en el mismo orden.
- **trajectories.csv** contiene todas las muestras. El estudio exige que
  estén presentes todos los instantes previstos y que el error absoluto
  máximo entre ambas coordenadas no supere $10^{-6}$. El límite para los
  valores propios es $10^{-7}$. Estos criterios corresponden a este modelo
  y a este paso de integración. La precisión simple con la que se guarda
  la trayectoria limita su exactitud.
- **spring.pdf** es una figura vectorial. La línea vertical señala el
  instante de observación y los círculos indican los valores propios
  elegidos. El archivo comprimido también incluye el modelo **damping.ode**
  y el programa **research.py** que generó los resultados.
- **manifest.json** registra las versiones, los ajustes, los errores y las
  sumas de comprobación de los archivos. Para identificar el paquete
  instalado, consulta la versión de la distribución. El módulo de Python
  de la versión 0.2.0 puede indicar internamente 0.1.3.

Comparte el ZIP con otra persona. Podrá revisar los archivos, ejecutar
el programa en otro entorno y comparar los errores y los estados obtenidos.
Las sumas de comprobación identifican los archivos originales. Los archivos
pueden diferir entre plataformas o versiones de la biblioteca de gráficos.

<section class="xl-research" data-copies hidden aria-label="Comparación local de archivos">
  <label>Selecciona a la vez los seis archivos extraídos
    <input type="file" multiple aria-describedby="copy-note">
  </label>
  <p id="copy-note">El navegador compara cinco sumas SHA-256 con las de manifest.json. Los archivos permanecen en tu dispositivo. Admite un registro de hasta 64 KiB y cinco archivos de hasta 8 MiB cada uno.</p>
  <p>La coincidencia solo comprueba la coherencia del conjunto. Cualquiera puede sustituir a la vez los archivos y el registro. Verifica la procedencia y revisa el programa antes de ejecutarlo. Esta comprobación no acredita la autoría, la seguridad ni la validez científica.</p>
  <p role="status" aria-atomic="true"></p>
</section>

## Investiga tu propio modelo { #next }

- **Guarda una simulación.** [Compara resultados y guarda un proyecto](proyectos.md)
  con la aplicación de escritorio en desarrollo. El ZIP del resorte sigue siendo compatible con la versión estable.
- **Sigue una rama.** [Continúa los equilibrios con AUTO](python/auto.md)
  y [traza una curva en dos parámetros](manual/codim2.md). Examina los
  puntos especiales y comprueba la estabilidad a ambos lados.
- **Cuantifica la incertidumbre.** [Estudia la sensibilidad y las simulaciones con ruido](python/analysis.md).
  Anota las distribuciones de entrada, la semilla, el instante de observación
  y las simulaciones incompletas.
- **Evalúa el error numérico.** Con una versión de desarrollo,
  [reduce el paso de integración](convergencia-numerica.md) y
  [guarda el estudio](reference/study.md) para poder reanudarlo.
  Consulta [las pruebas de validación y sus límites](development/scientific-validation.md)
  antes de generalizar.
- **Publica la comparación.** [Prepara una figura en Python](python/figures.md)
  o [expórtala desde la aplicación de escritorio](manual/figures.md).
  Incluye el modelo, los ajustes y los datos necesarios para reproducirla.
