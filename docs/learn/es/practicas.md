# Aprende con ejemplos

Estudia un mismo resorte de tres maneras. En [Descubre](descubre.md)
puedes reproducir y pausar el movimiento. En [Aprende](curso.md#module-4),
predice si la masa cruzará el centro. En [Investiga](investiga.md),
compara la simulación con la solución exacta y guarda un estudio reproducible.

- <span class="xl-availability">Navegador</span> [Explora los métodos numéricos](metodos.md) sin instalar nada.
- <span class="xl-availability">Escritorio y Python en desarrollo</span> [Compara y comparte simulaciones](proyectos.md) con el modelo y los datos de entrada.

Empieza en el [laboratorio de simulación](laboratorio.md) o sigue una rama
de equilibrios en el [laboratorio de bifurcaciones](bifurcaciones.md).
Para usar AUTO en el escritorio, sigue la
[guía de instalación](instalacion.md) y comprueba el resultado de una
[simulación en el escritorio y en Python](escritorio-python.md).

## Primera investigación { #first-investigation }

1. [Predice si se recuperará la población de peces](explora.md#experiment).
   Mantén la población inicial en 0,30 y prueba cuotas de 0,20, 0,21
   y 0,22. ¿Con qué cuota cambia de signo la tasa de crecimiento inicial?
2. [Simula el mismo modelo en XPP Lab](explora.md#comprueba-la-evolucion-temporal-en-xpp-lab).
   Anota la población en $t=10$. Usa el CSV exportado para comprobar tu
   lectura de la gráfica.
3. [Traza los dos equilibrios con AUTO](explora.md#traza-las-ramas-con-auto).
   ¿Por qué puede desaparecer la población aunque la cuota sea inferior
   a 0,25? Usa la rama inferior para explicar el papel de la población inicial.

## Dos prácticas interactivas más { #investigations }

- [¿Cuándo deja de oscilar un resorte?](amortiguamiento.md) Localiza un
  mismo instante en el plano de fases y en la gráfica de posición. Cambia
  la velocidad inicial en XPP Lab para poner a prueba tu explicación.
- [¿A qué equilibrio te acercarás?](horquilla.md) Empieza a ambos lados
  de la frontera entre dos cuencas de atracción. Compara tu predicción
  con los dos archivos CSV y comprueba qué sucede en la bifurcación.

## Elige un itinerario

Sigue el [curso en vídeo](curso-en-video.md) o elige un experimento
en la [Videoteca](videoteca.md). Usa las prácticas de Lorenz y del aro para comparar dos trayectorias.

| Práctica | Modelo | Pregunta |
| --- | --- | --- |
| [Explora la estabilidad](explora.md) | Población de peces | ¿Qué cuota de pesca permite que se recupere la población? |
| [Tu primera simulación](primera-simulacion.md) | Crecimiento logístico | ¿Cómo cambia la trayectoria al variar la población inicial? |
| [Escritorio y Python](escritorio-python.md) | Crecimiento logístico | ¿Cómo compruebas que se obtiene el mismo CSV? |
| [Atractor de Lorenz](lorenz.md) | Convección | ¿Cuánto tardan en separarse dos trayectorias cercanas? |
| [Cuenta en un aro giratorio](aro.md) | Cuenta con rozamiento | ¿Qué posición alcanza al acelerar el giro? |
| [Construye tu primer modelo](primer-modelo.md) | Ecuación logística | ¿Cómo se compara la solución numérica con la exacta? |
| [Campo de direcciones](laboratorio.md?lesson=direction-field) | Oscilador armónico | ¿Cómo cambia la amplitud al duplicar la frecuencia angular? |
| [Ramas de un punto de silla](laboratorio.md#saddle) | Un flujo y un mapa | ¿Por qué aumenta la distancia al recorrer la rama estable hacia atrás? |
| [Mapas y diagramas de telaraña](mapas.md) | Mapa logístico | ¿Cuándo aparece un ciclo de periodo dos? |
| [Laboratorio de bifurcaciones](bifurcaciones.md?lesson=planar) | Oscilador radial | ¿Qué ocurre al cruzar el punto de Hopf? |
| [Mapas de parámetros](mapas-de-parametros.md) | Experimentos en una malla | ¿Cómo cambia la respuesta al variar dos parámetros? |
| [Construye un péndulo no lineal](construir-pendulo.md) | Péndulo amortiguado | ¿Dónde están los equilibrios del retrato de fases? |
| [Convergencia numérica](convergencia-numerica.md) | Masa y resorte | ¿Qué paso de integración permite calcular el desplazamiento con la precisión deseada? |
| [Neurociencia](neurociencia.md) | Membrana pasiva, neurona theta y FitzHugh–Nagumo | ¿Por qué una neurona empieza a disparar? |
| [Ecología](ecologia.md) | Poblaciones y recursos | ¿Por qué una mayor capacidad de carga puede desestabilizar la coexistencia? |
| [Epidemiología](epidemias.md) | SIR con renovación demográfica | ¿Dónde intercambian su estabilidad los equilibrios? |
| [Circuitos genéticos](circuitos-geneticos.md) | Interruptor y anillo de represión | ¿Cuándo aparecen dos atractores y cuándo un ciclo? |
| [Química](quimica.md) | Reacciones consecutivas, cinética enzimática, modelo de Schlögl y modelo de Bruselas | ¿Cómo se distinguen la biestabilidad y las oscilaciones? |
| [Mecánica](mecanica.md) | Péndulos, aro giratorio y oscilador de van der Pol | ¿Cuándo se conserva la energía y cómo se detecta el caos? |
| [Control](control.md) | Péndulo invertido y reactor | ¿Se puede estabilizar un equilibrio inestable mediante realimentación? |
| [Fase y sincronización](fase.md) | Relojes acoplados | ¿Para qué frecuencias se mantiene un desfase constante? |
| [Una cometa sujeta por un cable](cometa.md) | Vuelo plano | ¿Qué viento permite un vuelo estable con el cable tenso? |

## Cómo trabajar con los ejemplos

Descarga el [cuaderno del mapa logístico](cuadernos/05_map_cobweb.ipynb){ download="05_map_cobweb.ipynb" }
para reproducir el diagrama de telaraña en Python. El cuaderno incluye
el modelo y las instrucciones en español. Las etiquetas de los ejes se
conservan en inglés y se explican en el cuaderno.

Guarda cada modelo con el nombre de la primera línea de su bloque de código.
Ejecuta los fragmentos de Python de una práctica en el orden indicado, en
una misma sesión. Al repetir un experimento, conserva las condiciones
iniciales y los parámetros para poder comparar las trayectorias.

En cada comparación, abre la pregunta y elige **En la aplicación**,
**Comandos** o **Python**. La tabla resume las dos trayectorias. Las
columnas de mínimo y máximo corresponden al intervalo de tiempo guardado.
Los cuadernos llevan instrucciones en español y ejecutan el mismo código
que los originales en inglés. Los nombres de los menús del escritorio,
los comandos y las etiquetas que genera el código se conservan en inglés.

Para trabajar en Jupyter, ejecuta `pip install "xpplab[all]" jupyterlab`
y luego `jupyter lab` desde la carpeta que contiene los cuadernos. La
práctica de convergencia requiere la versión de desarrollo. Consulta el
[formato de los modelos](manual/odefile.md),
los [métodos de integración](manual/numerics.md) y la
[API de Python](python/reference.md).

Descarga los cuadernos de [primeros pasos](cuadernos/01_first_steps.ipynb){ download="01_first_steps.ipynb" },
[bifurcaciones](cuadernos/02_bifurcations.ipynb){ download="02_bifurcations.ipynb" }
y [control](cuadernos/03_control.ipynb){ download="03_control.ipynb" }
para trabajar con la misma neurona de Morris y Lecar. Con el
[cuaderno de fase](cuadernos/04_phase.ipynb){ download="04_phase.ipynb" }
puedes estudiar la sincronización de dos osciladores acoplados.

En *Primeros pasos*, la primera llamada a `m.phase_plane()` puede mostrar
`IK out of bounds` en un instante negativo. Para dibujar la variedad
estable de un punto de silla, XPP Lab sigue dos ramas hacia atrás en el
tiempo. Una rama se detiene cuando la corriente de potasio `IK` supera
el límite numérico. Comprueba cada simulación hacia delante evaluando
`(float(sol.t[-1]), sol.failure)` justo después de `sol = m.run(...)`.
En la primera debes obtener `(100.0, None)` y en la segunda, `(300.0, None)`.

## Una secuencia para el aula

Sigue el mismo modelo de Morris y Lecar durante las tres actividades.
Cada enlace te lleva a las instrucciones del manual.

1. En [reposo y disparos](manual/neuron-tutorial.md#1-simulate-rest-and-firing),
   elige el conjunto `hopf`. Registra una serie temporal con corriente
   aplicada de 0,1 y otra de 0,3. Anota los ajustes de integración.
2. En el [plano de fases](manual/neuron-tutorial.md#2-the-phase-plane-and-the-nullclines),
   localiza los equilibrios con las nulclinas. Predice su estabilidad y
   compruébala partiendo de dos puntos cercanos.
3. Sigue con [AUTO](manual/auto.md) los equilibrios al variar la
   corriente. Desde un punto de Hopf, continúa las órbitas periódicas.
   En una misma figura, sitúa las dos simulaciones del primer paso sobre
   las ramas de equilibrios y de órbitas periódicas.

Entrega el modelo `.ode`, la figura anotada y la
[sesión guardada en Python](reference/script.md). Vuelve a ejecutar
la sesión y explica por qué en un caso la neurona termina en reposo y
en el otro mantiene los disparos.
