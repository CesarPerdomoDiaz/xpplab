# Simulación { #simulation }

## Nombres del integrador y del modelo { #solver-and-model-names }

Un parámetro o una condición inicial puede tener el mismo nombre que una
opción numérica. Para `par dt=2` y `x'=dt`, usa `m.set(dt=3)` para fijar
la pendiente y `m.set_options(dt=.0625, nout=1)` para tomar una muestra de
la trayectoria cada 0,0625 unidades de tiempo. Consulta ambos
valores con `m.get("dt")` y `m.get_option("dt")`. Para distinguirlos
necesitas la API 36 del motor C. `m.options` proporciona una copia
independiente de las opciones numéricas actuales.
`m.set_options(**snapshot)` aplica primero el método y luego el paso o
el intervalo entre salidas. Así, los valores predeterminados del método
de XPPAUT no los sustituyen sin avisar.

`m.run(**values)` mantiene la interpretación habitual que da prioridad a
los nombres del modelo. El diseño de sistemas de control, el análisis de
sensibilidad, la continuación y la búsqueda de períodos usan internamente
la configuración específica del integrador. En [set](../reference/set.md)
y [get](../reference/get.md) encontrarás ejemplos de bajo nivel en Python.

## Ejecutar una simulación { #running }

`Model.run()` integra desde los valores iniciales actuales, igual que el
modo por lotes de XPPAUT (`xppaut -silent`), y devuelve una `Trajectory`.
Primero aplica los argumentos indicados por nombre mediante `set()`.

```python
sol = m.run(total=500, dt=0.01, meth="5dp")
```

Una `Trajectory` contiene el tiempo (`sol.t`) y todas las columnas de
salida. Primero aparecen las variables de estado y después las magnitudes
auxiliares declaradas con `aux`.

| Método | Resultado |
|---|---|
| `sol["V"]` | Una columna como vector de NumPy |
| `sol.columns` | Los nombres de las columnas |
| `sol.to_numpy()` | Todas las columnas, con una fila por instante de salida |
| `sol.to_pandas()` | Un DataFrame indexado por tiempo |
| `sol.save("out.dat")` | El formato de texto de `output.dat` de XPPAUT |
| `sol.plot("V", "W")` | Un gráfico de matplotlib en función del tiempo |
| `sol.plot("W", x="V")` | Una columna en función de otra |

Los valores son los que XPPAUT almacena en precisión simple y escribe en
`output.dat`.

### Continuar una simulación y guardarla { #continuing-a-run-and-saving-it }

`m.continue_run(sol, 50)` corresponde a la opción **Continue** de XPPAUT.
Integra 50 unidades de tiempo más a partir de la última muestra guardada
de `sol` y devuelve una trayectoria que incluye los nuevos puntos. Al
terminar restablece las condiciones iniciales originales. Para continuar,
la última fila debe incluir todas las variables de estado y el tiempo o
el número de iteración.

`m.last_run()` devuelve la última simulación del motor. Por ejemplo,
tras llamar a `m.phase_response()` se obtiene la trayectoria a lo largo
de un período del ciclo límite.

### Condiciones iniciales { #initial-conditions }

```python
m.ics["V"] = -0.3                       # one value (m.initial_conditions)
m.ic_last()                             # from the end of the last run (I L)
m.ic_last(shift=True)                   # and T0 from its end time (I S)
m.write_ics("ics.dat")                  # one per line, exactly
m.read_ics("ics.dat")                   # one number per variable (I F)
m.ic_formula("V", "vk + 0.1")           # a formula, evaluated by XPPAUT
m.ic_formula("u[0..199]", "0.8*exp(-([j]-100)^2/50)")   # [j]: the index
```

`read_ics` toma los primeros números de un archivo de texto en el orden de
`m.variables`. Si faltan valores, lanza `EngineError` y deja todo intacto.
`ic_formula` corresponde a *Initial conds > formUla* de XPPAUT. La fórmula
puede usar los parámetros y funciones del modelo. Un intervalo de
variables numeradas recibe un valor por índice.

`sol.to_csv("run.csv")` guarda una simulación con encabezado y conserva
exactamente los valores numéricos almacenados. Los resultados de tipo `Table` y los diagramas
de bifurcación (`m.auto.diagram.to_csv(...)`) ofrecen el mismo método.
Los archivos coinciden con los CSV exportados desde la aplicación de
escritorio.

`sol.to_mat("run.mat")` guarda los mismos datos en un archivo de MATLAB
que `load` lee sin herramientas adicionales. Contiene `t`, una columna por
cada variable y magnitud auxiliar y la estructura `params` con los valores
de los parámetros de la simulación. Los resultados de tipo `Table` y
`RunList`, las listas de equilibrios, los lugares de las raíces y los
diagramas de bifurcación también ofrecen `to_mat`. En los diagramas se
omiten las columnas de texto. `Table(..., params={...})` añade una
estructura `params`. El motor se encarga de escribir el archivo. Por eso
`export FILE.mat` en la aplicación de escritorio produce exactamente los
mismos bytes y no se necesita SciPy. El manual explica cómo se adaptan
los nombres a las reglas de MATLAB en
[Archivos `.mat` de MATLAB](../manual/commands.md#matlab-mat-files).

## Integradores { #integrators }

`meth=` admite los nombres de XPPAUT y sus alias más fáciles de recordar.

| Nombre en XPPAUT | Alias | Tipo |
|---|---|---|
| `rungekutta` | `rk4` | RK4 de paso fijo |
| `5dp` | `dopri5`, `dormand-prince` | Dormand-Prince 5 adaptativo |
| `83dp` | `dopri8`, `dopri853` | Dormand-Prince 8 adaptativo |
| `stiff` | | Rosenbrock adaptativo para sistemas rígidos |
| `cvode` | | CVODE |
| `2rb` | `rosenbrock` | Rosenbrock 2(3) |
| `euler`, `modeuler`, `backeul` | `backward-euler` | Para modelos con ruido |
| `gear`, `adams`, `qualrk`, `volterra`, `ymp` | `symplectic` | |
| `discrete` | `map` | Mapas |

`xs.METHODS` proporciona la lista completa.

## Opciones { #options }

Desde Python puedes configurar cualquier opción que admita la línea
`@` de un archivo ODE.

```python
m.set(total=200, dt=0.05, trans=50, bound=1e6, nout=10, tol=1e-8)
m.options          # a snapshot: {'TOTAL': 200.0, 'DT': 0.05, 'METH': ...}
m.get("total")
```

En ecuaciones con retardo, `ddehist=1` selecciona la interpolación cúbica de
XPPAUT 8.4.2 referida a cada etapa del método. Se aplica al integrar hacia
delante con paso fijo y sin eventos mediante Euler, Euler modificado, RK4
o Volterra. Usa `m.run(ddehist=1, dt=.05)` o incluye `@ ddehist=1` en el
modelo. El valor predeterminado `ddehist=0` conserva las trayectorias de
XPPAUT 8.0. El método que tiene en cuenta las etapas muestrea la historia
inicial en una malla uniforme que se extiende más allá del retardo máximo
para disponer de los cuatro puntos de interpolación. Las fórmulas de la
historia deben estar definidas en ese intervalo. Haz una sola simulación
que abarque todo el intervalo solicitado. El punto final guardado por sí
solo no permite reconstruir la historia necesaria para continuar.
[Comparación y refinamiento con retardos](../development/upstream-qualification.md#delayed-history)

## Barridos de parámetros { #parameter-sweeps }

```python
runs = m.sweep("I", [0.1, 0.2, 0.3])          # a list of Trajectory
amp = m.sweep("I", np.linspace(0, 2, 100),    # an array: a brute-force
              measure=lambda s: np.ptp(s["V"][len(s)//2:]),
              total=400)                      # bifurcation diagram
```

Al terminar el barrido, el parámetro vuelve a su valor anterior.

Para variar dos parámetros a la vez, pasa un par de nombres y una lista de
pares a `sweep`. Para recorrer todas las combinaciones, usa `sweep_grid`,
que corresponde al barrido *2par range* de XPPAUT.

```python
peak = lambda s: s["V"][len(s) // 2:].max()
line = m.sweep(("I", "gk"), [(0.1, 1.0), (0.2, 1.5)], measure=peak)
grid = m.sweep_grid("I", np.linspace(0, 2, 40),     # across
                    "gk", np.linspace(1, 3, 20),    # up
                    measure=peak)                   # shape (20, 40)
xs.Table.from_grid("I", np.linspace(0, 2, 40), "gk", np.linspace(1, 3, 20),
                   {"peak": grid}).to_csv("grid.csv")
```

La fila `j` de la cuadrícula contiene las simulaciones para el valor de
índice `j` del segundo parámetro. Si la medida devuelve varios números,
se añade un último eje. Si no se especifica una medida, `sweep_grid`
devuelve las trayectorias en una lista de filas. Con `continue_runs=True`,
cada simulación empieza donde terminó la anterior y se recorre la
cuadrícula fila a fila. Al final se restablecen ambos parámetros.

## Volver a un valor del parámetro { #revisit-a-parameter }

Cuando un parámetro recupera un valor anterior, ¿vuelve el modelo al mismo
estado? Conserva el orden de las visitas y compara los tramos de ida y
vuelta. En este ejemplo, cada ensayo parte del estado final del anterior
y el experimento se interrumpe a mitad del recorrido.

```python
from xpplab.sweeps import run_sweep, read_sweep

model = """par a=0
x'=a+x-x^3
init x=-1.25
@ total=80,dt=.03125,nout=4
done
"""
part = run_sweep(model, "a", [-.5, -.25, 0, .25, .5], "X",
                 continue_runs=True, round_trip=True, max_trials=4)
assert part.stop == "budget" and part.counts["unrun"] == 5
study = read_sweep(part.path).resume()
assert study.record["verified"] == 4 and study.counts["measured"] == 9
print(study.coordinates, study.legs)
print(study.values, study.return_gaps)
assert study.return_gaps[2] == 2.
assert study.compare(study.replay())["same_results"]
```

El tramo de ida visita cinco coordenadas. El de vuelta recorre las cuatro
primeras en sentido inverso. El punto de giro compartido, en $a=0.5$,
aparece una sola vez. `return_gaps` enumera las diferencias entre la
vuelta y la ida (vuelta menos ida) en el orden del **primer** tramo.
Aquí, la visita a $a=0$ termina cerca de $-1$ al subir y cerca de $+1$
al bajar. Ejecuta el mismo código con `continue_runs=False` para restablecer
las condiciones iniciales al principio de cada ensayo. En ese caso las
cuatro diferencias entre pares se anulan.

Cada paso del recorrido tiene una duración finita. La ecuación $x'=a-x$
también genera un lazo en simulaciones cortas, aunque su único equilibrio
$x=a$ atrae a todas las soluciones. Antes de interpretar una diferencia,
prueba con duraciones mayores, pasos de integración menores y valores del
parámetro más próximos entre sí. El estudio ejecutable de
`examples/studies/ordered-sweep/` deduce ambos casos de control y los
comprueba de forma independiente.

### Qué conserva el archivo { #what-the-archive-preserves }

- Indica un parámetro del modelo y hasta 400 visitas ordenadas, contando
  los dos tramos. Para generar una ida y vuelta, los valores de entrada
  deben ser estrictamente crecientes o decrecientes. Si indicas toda la
  secuencia a mano sin generar la vuelta, puedes repetir valores libremente.
- Usa un modelo de confianza y sin archivos externos, con valores
  iniciales numéricos. Debe ser una EDO o un mapa determinista que ejecute
  el motor C. Este procedimiento no admite memoria de retardo o de
  Volterra, entradas aleatorias, eventos ni salidas de sección. En el texto
  del modelo, XPPAUT activa la salida de sección con `@ poimap=section`.
  La cadena numérica de `@ poimap=1` deja desactivada esa salida. Si
  obtienes un resultado inesperado, comprueba el valor efectivo en
  `study.record["settings"]["options"]["POIMAP"]`.
- Con `continue_runs=True`, el ensayo siguiente parte del estado final del
  integrador con toda la precisión de binary64. Cada ensayo inicia su
  reloj en `T0`, incluso si hay dependencia explícita del tiempo. Las
  observaciones que se muestran en pantalla y se almacenan proceden del
  historial en binary32 de XPPAUT y pueden diferir del estado que se
  transmite al ensayo siguiente.
- Para `measure` elige `final`, `min`, `max`, `peak_to_peak` o `period`.
  El transitorio se mide desde el primer punto almacenado. Si no se
  encuentra un período, el estado es `unresolved`. Un fallo de integración
  o de medición detiene el recorrido y deja registrados los diagnósticos.
  Por ejemplo, al pedir una duración de 1 con paso 1/8 y `NOUT=3`, la
  integración puede llegar a 9/8. Esta discrepancia detiene el recorrido
  antes de transmitir un estado final incorrecto a otra visita.
- El archivo JSON basta para volver a abrir el estudio. Su CSV enumera
  todas las visitas solicitadas. Las medidas ausentes tienen estados
  explícitos y la fila de vuelta solo incluye la diferencia con signo
  cuando se midieron ambas visitas. `study.to_csv()` devuelve el mismo
  texto sin escribir un archivo.
- La función de seguimiento del progreso recibe un `SweepProgress` por
  intento. Antes de cada ensayo se evalúa una condición de cancelación.
  Al reanudar, `resume()` vuelve a calcular primero todas las visitas
  previas en orden, con las mismas versiones del motor, XPP Lab y NumPy.
  Durante esa fase los avisos de progreso llevan `verifying=True`. Los
  ensayos nuevos solo empiezan si coinciden todas las medidas, diagnósticos
  y estados previos a plena precisión. El coste de la verificación crece
  con el tramo completado. Conviene trabajar con lotes grandes. No se
  pueden omitir los ensayos fallidos.
- `read_sweep` y `compare` permiten inspeccionar los datos sin ejecutar el
  modelo. La reanudación y la reproducción escriben archivos independientes
  y ejecutan el código archivado. Usa archivos de confianza. La
  reproducción comprueba que coincidan el motivo de parada y los resultados.
  Compara `changed_software` y `changed_settings` al evaluar una repetición.

## Volver a abrir un estudio en cuadrícula { #reopen-a-grid-study }

¿Cómo influye un cambio de frecuencia en el período de un oscilador
armónico? Varía la frecuencia angular a lo largo de cada fila y el
desplazamiento inicial entre filas. El oscilador en reposo carece de
período medible.

```python
from xpplab.studies import run_grid, read_grid

source = """par w=1
x'=y
y'=-w*w*x
init x=1,y=0
@ total=32,dt=.01,meth=rungekutta
done
"""
study = run_grid(source, ("w", 1, 2, 5), ("X", 0, 1, 3), "X",
                 measure="period", workdir="oscillator")
print(study.status)
study.plot().figure.savefig("periods.png", bbox_inches="tight")
```

Las dos filas con movimiento deben coincidir con $2\pi/w$. La primera
fila queda como `unresolved`. El estimador necesita tres cruces ascendentes
del nivel medio entre el mínimo y el máximo, y comprueba la dispersión de
hasta cinco períodos consecutivos. Una ventana de observación finita no
permite establecer la periodicidad asintótica. Reduce el paso de
integración y repite el cálculo antes de interpretar los cambios cercanos
a una transición.

La carpeta contiene un CSV y un estudio JSON con información de versión.
Pasa el nombre del archivo JSON a `read_grid` para reconstruir el mapa sin
ejecutar código del archivo. La [herramienta de dos ejes](../agents.md#explore-two-parameters)
ofrece el mismo archivo. `study.record` incluye los ejes, el estado
inicial, los parámetros, las opciones del integrador, las versiones del
software, los diagnósticos y el tramo ya medido. `study.source` contiene
los bytes originales del modelo con una huella SHA-256 verificada. Archiva
aparte las tablas externas y los archivos incluidos. El estudio no guarda
el estado del generador de números aleatorios. El código del modelo puede
contener comentarios privados, así que revísalo antes de compartirlo.

La cuadrícula admite hasta 400 ensayos. Un fallo detiene el barrido. La
primera celda fallida y las celdas posteriores que no llegaron a
ejecutarse se distinguen mediante tramas diferentes. Todas las medidas
ausentes permanecen como NaN en `study.values`. El gráfico muestra una
casilla por cada índice de la cuadrícula y las etiquetas de las coordenadas
solicitadas en el orden original, incluso si los ejes son descendentes.

Cada medida nueva exige un diagnóstico de ensayo satisfactorio con los
ajustes registrados, una coordenada de salida válida, muestras y tiempos
finitos. El último tiempo almacenado puede diferir del final solicitado.
Para calcular un período, las marcas de tiempo deben estar en orden
estricto. Si el origen temporal es grande y los pasos son pequeños,
pueden repetirse marcas porque XPPAUT almacena el tiempo en binary32. En
ese caso, el período queda sin resolver. Un punto de control nuevo y mal
formado no puede sustituir a uno anterior válido. Examina con cautela los
archivos antiguos sin diagnósticos de cada simulación.

### Pausar, recuperar y verificar { #pause-recover-and-verify }

Para trabajar por lotes, fija `max_trials`. Una función de seguimiento
puede registrar el progreso o solicitar la cancelación entre ensayos.
Aquí hacemos una pausa tras comenzar la segunda fila y reanudamos el
estudio solo con el archivo JSON.

```python
events = []
part = run_grid(source, ("w", 1, 2, 5), ("X", 0, 1, 3), "X",
                measure="period", workdir="oscillator",
                progress=events.append, cancelled=lambda: len(events) == 7,
                checkpoint_every=2)
assert (part.stop, part.completed) == ("cancelled", 7)
assert part.status[0].tolist() == ["unresolved"] * 5
assert events[-1].index == 7 and events[-1].path == part.path

saved = read_grid(part.path)
next_part = saved.resume(max_trials=3)
assert (next_part.stop, next_part.completed) == ("budget", 10)
final = next_part.resume()
report = final.compare(study)
assert report["same_results"] and report["measured_pairs"] == 10
assert report["coverage"][0]["unresolved"] == 5
verified = final.replay()
assert final.compare(verified)["same_results"]

from xpplab.studies import compare_cells
changes = compare_cells(saved, final)
assert changes.rows[0][-2] == "no_pair"   # zero amplitude in both runs
assert changes.rows[7][-2] == "status_changed"
print(changes.to_csv().splitlines()[8])
```

Compara dos estudios verificados en el orden original de sus filas y
columnas. Ambos ejes deben coincidir, incluso si hay coordenadas repetidas.
Cuando hay dos medidas, el CSV indica B menos A. Una casilla vacía puede
deberse a una medida ausente, un cambio de estado o una etiqueta de
categoría. Consulta la relación y los dos estados antes de interpretar la
diferencia. En dos mapas de cuencas, las etiquetas solo se pueden comparar
si las coordenadas de los atractores coinciden en valores y orden. El
[visor de escritorio](../reference/study.md) usa las mismas filas y
comprobaciones.

Cada aviso de progreso contiene el índice de la celda que se intentó
calcular (desde uno), el total, la fila y la columna (desde cero), las
coordenadas, el estado y el valor. La ruta del punto de control no cambia
durante la ejecución. El archivo se sustituye de forma atómica cada 20
ensayos completados por defecto y también cuando se detiene el estudio.
Si se interrumpe el proceso, puede perderse el trabajo realizado desde la
última sustitución. Si la función de seguimiento lanza una excepción,
antes de propagarla se guarda todo el tramo completado hasta ese momento.
Al abrir un estudio interrumpido, busca `stop="checkpoint"`. Para no
duplicar el trabajo, espera a que se detenga el proceso original antes de
reanudarlo.

Por defecto, la reanudación escribe un JSON nuevo en la misma carpeta y
conserva el original. Solo ejecuta el tramo pendiente y se rechaza si
falló el integrador. Examina `record["failed_trial"]` y, si procede,
inicia un estudio nuevo con los datos de entrada corregidos. Las
ejecuciones nuevas y las acciones de reanudación y reproducción de MCP
también exportan un CSV. En Python, la reanudación y la reproducción
devuelven directamente el nuevo `GridStudy`. Usa `workdir` para elegir
la carpeta de destino.

Usa `resume` y `replay` únicamente con modelos de confianza. Ambos cargan
los bytes archivados en una nueva instancia del motor C. La recuperación
automática admite un subconjunto limitado de EDO y mapas deterministas,
sin dependencias externas, con ensayos independientes y valores iniciales
literales. Rechaza archivos externos, historias de retardo, muestreos
aleatorios, eventos que cambien el estado y sintaxis ambigua. Si el modelo
no es compatible, aún puedes examinar, representar y comparar los
resultados de la ejecución en serie. El estudio conserva la huella SHA-256
del modelo original y añade una huella del registro completo. Estas
comprobaciones detectan cambios accidentales. No permiten determinar la
autoría de un archivo.

Para reanudar también se requieren el mismo binario del motor, las mismas
versiones de la API, XPP Lab y NumPy y la misma configuración efectiva.
Los estudios antiguos sin huella del registro siguen siendo legibles.
La reproducción repite el tramo guardado, incluido el primer ensayo
fallido, si lo hubo. Si cambia una medida, el estado de una celda, un
diagnóstico del integrador o un fallo, se indica la discrepancia junto con
la ruta del archivo nuevo. Compara solo estudios con los mismos ejes,
variable, medida y transitorio. Comprueba `same_source`, `changed_settings`
y `changed_software` junto con `same_results`. La diferencia absoluta
máxima se calcula únicamente con pares de medidas. Si no hay pares, su
valor es `None`.

### Ensayos en paralelo { #parallel-trials }

Si las simulaciones son independientes y requieren mucho cálculo, prueba
`workers=2` con tu propio modelo. El valor predeterminado es uno y el
máximo es ocho. Cada proceso de trabajo se crea desde cero, inicia su
propio motor C y comprueba la configuración de origen y el binario. Se
aplican las mismas restricciones al código fuente que al reanudar. En un
estudio corto, el arranque de los procesos y la carga de cada motor pueden
consumir la mayor parte del tiempo. Ejecuta el
[ejemplo analítico de medición de tiempos](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/recoverable-grid)
para comparar ambos costes en tu ordenador.

Ejecuta el código paralelo desde un script de Python que se pueda importar.
Protege el punto de entrada para que un proceso de trabajo pueda importar
el script sin crear otro grupo de procesos.

```python
from xpplab.studies import run_grid

if __name__ == "__main__":
    oscillator = "par w=1\nx'=y\ny'=-w*w*x\ninit x=1\n@ total=32,dt=.01\ndone\n"
    result = run_grid(oscillator, ("w", 1, 2, 5), ("X", 0, 1, 3), "X",
                      measure="period", workers=2)
    assert result.compare(result.replay())["same_results"]
```

Solo el proceso principal escribe el archivo, llama a las funciones de
seguimiento y acepta los resultados, siempre por orden de filas. Deja como
máximo un ensayo pendiente por proceso de trabajo. Tras una cancelación
o un fallo, descarta los resultados posteriores y espera a que terminen las
llamadas en curso. Una celda marcada como `unrun` carece de resultado
aceptado, aunque un proceso haya empezado a calcularla. Al reanudar, se
vuelve a calcular. El registro `execution` indica el límite de procesos del
lote y cuántos ensayos se recuperaron, se enviaron y se aceptaron. La
última cifra incluye el primer intento fallido. Resta los aceptados de los
enviados para contar los pendientes o descartados. La ejecución en serie
de `replay()` comprueba de forma independiente el tramo aceptado, sin
importar qué proceso ejecutó cada ensayo.

## Recuperar un estudio desde la línea de comandos { #recover-a-study-from-the-command-line }

Cuando se detenga un trabajo, examina su carpeta o un archivo JSON
concreto. Por ejemplo, enumera los registros de la carpeta del oscilador
anterior y sustituye `saved.json` por la ruta de uno de ellos.

```sh
python -m xpplab.recover oscillator
python -m xpplab.recover saved.json
```

La inspección solo lee datos. Comprueba el código fuente, la huella del
registro y las evidencias propias de cada estudio sin cargar un motor,
ejecutar el modelo ni seguir las referencias a otros archivos.
`fingerprint` identifica el registro en su forma canónica. En las
cuadrículas antiguas marcadas como `legacy_source_only` solo se dispone de
la huella del código fuente. Una huella no permite demostrar la autoría.
Las tablas CSV, las sesiones de escritorio, los paquetes de ejemplos con
el nombre `record.json` y los antiguos resúmenes `xpplab-estimate-v1` de
MCP usan formatos diferentes.

| Formato | Nombres que se buscan en una carpeta | Unidad de `stored` |
| --- | --- | --- |
| `xpplab.sweep-grid/1` | `*-sweep_grid-*.json` | Ensayo independiente |
| `xpplab.sweep-path/1` | `sweep-path-*.json` | Visita ordenada |
| `xpplab.equilibrium-basins/1` | `basins-*.json` | [Etapa completa del estudio de cuencas](analysis.md#finite-time-attraction-basins) |
| `xpplab.basin-returns/1` | `basin-returns-*.json` | [Celda apta para el análisis de retornos](analysis.md#return-visits-to-a-section) |
| `xpplab.equilibria/1` | `equilibria-*.json` | [Intento de Newton o candidato distinto de Monte Carlo](analysis.md#save-and-verify-an-equilibrium-search) |
| `xpplab.calibration/1` | `calibration-*.json` | [Arranque del optimizador](analysis.md#calibration-checkpoints) |

Si cambiaste el nombre de un archivo, selecciónalo directamente. El
comando acepta archivos JSON ordinarios en UTF-8 de hasta 16 MiB. Examina
un solo nivel de la carpeta, con límites de 2048 entradas, 128 nombres
coincidentes y 64 MiB en total. Omite los nombres ajenos al estudio y
rechaza los enlaces y los archivos especiales. Antes de dar por buena una
lista, comprueba `truncated` y las entradas individuales de `records`.
Una lista truncada puede omitir registros válidos.

`stored.completed` cuenta las unidades guardadas. `counts` distingue entre
medidas, resultados sin resolver, fallos y trabajo sin ejecutar según los
criterios del estudio. Las búsquedas de equilibrios se guardan completas.
Registran todos los puntos de partida de Newton identificados por nombre o
solo los candidatos distintos devueltos por la rutina de Monte Carlo. La
unidad `root` incluye los candidatos sin resolver. Comprueba
`candidate_note`, `coverage` y `replay_issue`. Cuando falta un recuento por
punto de partida, su valor es `null`.
Una etapa de un estudio de cuencas puede abarcar varios cientos de celdas.
Los estudios de retornos excluyen las celdas ya clasificadas en el
experimento de cuencas. Los recuentos de calibración incluyen tanto los
arranques fallidos como los que convergieron. Consulta `fit_available` y
`resolved_rank` antes de interpretar una evaluación terminada.
`stored.restored` vale `null` si el archivo carece del historial del lote
anterior.

Un `checkpoint` puede pertenecer a un trabajo aún en curso. Comprueba que
se haya detenido antes de reanudarlo. Se desconoce cuánto trabajo se
completó en memoria desde la última sustitución del archivo
(`stored.unrecorded` vale `null`). En una cuadrícula o un recorrido
ordenado, indica `--observed 5` si el registro de progreso de ese mismo
trabajo confirma que se completaron los cinco primeros ensayos. Si hay
tres guardados, `stored.observed_not_saved` vale dos. Esos dos ensayos
volverán a ejecutarse. En una cuadrícula en paralelo,
`submitted_without_outcome` cuenta el trabajo en cola o descartado en el
instante del registro. No permite saber cuántos procesos terminaron más
tarde.

`actions` enumera las opciones de reanudación y reproducción. Solo se puede
reanudar un estudio verificado e incompleto. Aunque autorices la acción,
se comprueban el modelo y el entorno de ejecución. Para reanudar, el
software, el binario del motor y los datos de entrada deben ser idénticos.
En un recorrido ordenado se verifica cada visita anterior antes de añadir
otras. En una calibración se conservan los arranques completados y se
repite cualquier optimización interrumpida desde su estimación inicial.
Para reanudar una calibración también se necesita la misma versión de
SciPy. La reproducción repite el trabajo registrado, incluidos los fallos.
Un fallo reproducido conserva `stop="failed"` y un código de salida
distinto de cero.

Ejecuta cualquiera de estos comandos **solo si confías en el modelo**.
Ambos ejecutan el código archivado a través de las mismas API públicas
de Python.

```sh
python -m xpplab.recover --resume saved.json --trust-model --limit 2
python -m xpplab.recover --replay saved.json --trust-model --output checks
```

Añade `--expect` seguido de la huella de 64 dígitos hexadecimales que
obtuviste en la inspección para rechazar una selección que haya cambiado.
`--limit` acota el trabajo adicional al reanudar, de 1 a 400 unidades o de
1 a 3 etapas en el caso de las cuencas. Cada acción escribe en una carpeta
nueva junto al archivo de entrada o dentro de la ruta indicada con
`--output`. El original queda intacto. Un aviso inicial en la salida de
error estándar identifica la carpeta por si se interrumpe el proceso.
Busca en ella el último punto de control.

La salida estándar contiene un único informe JSON. Tras la ejecución,
compara `original` y `result`. El campo `restored` del nivel superior
cuenta las unidades recuperadas del archivo de entrada. Cuando la
reanudación añade resultados, `comparison.same_results` suele pasar a
`false`. Para que la reproducción sea satisfactoria, los resultados deben
coincidir.

| Código de salida | Significado |
| --- | --- |
| 0 | Inspección o acción satisfactoria. Consulta `stop` y `counts` por si quedan resultados incompletos o sin resolver. |
| 1 | Resultado irrecuperable, ausencia de registros adecuados, reanudación rechazada o discrepancia al reproducir. |
| 2 | Argumentos no válidos o falta la opción que confirma la confianza en el modelo. |
| 3 | Entrada incompatible, inaccesible, no válida o por encima de los límites. |
| 4 | La selección cambió o hubo un error de ejecución. |
| 130 | Interrupción. |

## Varios valores iniciales y cómo terminó cada simulación { #many-initial-values-and-how-each-run-ended }

```python
inf = float("inf")
starts = m.sample_initial(100, {"x": (0, 1.5), "v": (-0.4, 0.4)},
                          require={"energy": (0, inf)}, seed=1)
runs = m.run_many(starts)      # one Trajectory per start, in order
runs.counts()                  # {0: 52, 1: 46, 3: 2}
runs.plot("v", "x", colors={0: "green", 1: "red", 3: "gray"})
```

`sample_initial` toma muestras de estados con distribución uniforme en una
región rectangular. `require` conserva solo aquellas cuyas columnas de
salida seleccionadas, ya sean variables o magnitudes `aux`, estén dentro
de un intervalo. Aquí se conservan los estados en los que la magnitud
auxiliar `energy` es positiva. La aplicación de escritorio utiliza el mismo
generador de números aleatorios con semilla, de modo que una misma semilla
produce los mismos estados en ambos entornos.

Un modelo puede detener la simulación mediante un evento global (*flag*).
Por ejemplo, `global -1 x {arret=1}` la detiene cuando `x` cruza cero en
sentido descendente. `m.flags` enumera los eventos como pares
`(condition, sign)`. El atributo `event` de cada trayectoria indica el
número del evento que la detuvo, contando desde 1, o 0 si llegó hasta el
final. `runs.counts()` y `runs.events` reúnen estos datos.

`m.evaluate(state)` devuelve todas las columnas de salida, incluidas las
magnitudes `aux`, para un estado dado sin ejecutar una simulación.

```python
m.evaluate({"x": 1.0, "v": 0})["energy"]
```

## Controles deslizantes interactivos en Jupyter { #interactive-sliders-in-jupyter }

```python
m.interact("I", "eps")          # sliders around the current values
m.interact(I=(0, 2), y="V")     # explicit range, plot only V
```

Se necesitan `ipywidgets` y `matplotlib`.

## Errores { #errors }

Si el modelo contiene un error, se lanza `xs.EngineError`. El mensaje cita
el diagnóstico del analizador de XPPAUT y `err.log` contiene todo lo que
mostró el motor.

```python
try:
    xs.load("broken.ode")
except xs.EngineError as err:
    print(err)        # could not load broken.ode: Y is a duplicate name
```

## Comparar soluciones al refinar el paso { #comparing-solutions-under-refinement }

El módulo en desarrollo `xpplab.verification` aplica cada diccionario de
opciones a una copia nueva del modelo. Cada trayectoria devuelta contiene
los diagnósticos de finalización del motor y conserva las muestras que
hayan quedado tras una integración fallida. El siguiente ejemplo compara
el voltaje del modelo reducido de Hodgkin–Huxley en una malla común de
tiempos de salida.

```python
import numpy as np
import xpplab as xs
from xpplab.verification import refinement_runs, sampled_difference

runs = refinement_runs(xs.example("hhred.ode"), {
    "coarse": {"meth": "rungekutta", "dt": 0.0025, "nout": 100},
    "fine": {"meth": "rungekutta", "dt": 0.00125, "nout": 200},
})
change = sampled_difference(runs["coarse"], runs["fine"], "V", np.arange(161) / 4)
print(np.max(abs(change)))  # about 0.0042 voltage units in the Windows reference
```

Cada instante solicitado debe aparecer una sola vez en cada trayectoria
completa, con la resolución de almacenamiento en precisión simple del
motor. El resultado conserva las unidades y el signo de la columna elegida.
En sistemas híbridos, compara por separado los instantes de reinicio y los
estados. Si la dinámica se vuelve sensible a tiempos largos, elige un
observable físico e indica el intervalo sobre el que calcularás su
promedio. El [estudio de convergencia resuelto](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/numerical-convergence)
muestra ambas opciones.
