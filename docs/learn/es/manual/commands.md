# Comandos y atajos de teclado { #commands-and-keyboard-shortcuts }

## Atajos de teclado { #keyboard-shortcuts }

| Teclas | Acción |
|---|---|
| Ctrl+R o F5 | Integrar (ejecutar la simulación) |
| Ctrl+Enter | Aplicar los cambios del editor al modelo |
| Ctrl+O, Ctrl+S, Ctrl+N | Abrir, guardar o crear un modelo |
| Ctrl+Q | Salir |
| F1 | Abrir la ayuda o, con el puntero sobre un botón, su página de referencia |
| Ctrl+Shift+P | Abrir la paleta de comandos para buscar y ejecutar acciones u órdenes por su nombre (⌘+Shift+P en Mac) |

En macOS sustituye Ctrl por **Command (⌘)** en todos los atajos de la
tabla. Por ejemplo, **⌘R** ejecuta el modelo aunque las teclas de la fila
superior controlen la reproducción multimedia, y **⌘Enter** aplica los
cambios del editor. La tecla física Control conserva sus funciones de
edición de macOS. Las letras de los atajos se corresponden con la
distribución de teclado activa.

## Comandos de dos teclas de XPPAUT { #xppauts-two-key-commands }

Los comandos de dos letras de XPPAUT siguen funcionando mientras el
cursor esté fuera de los campos de texto. Puedes desactivarlos en
**View > XPPAUT keyboard commands**.

Antes de usar uno, haz clic en el gráfico de fases o en el encabezado
de un panel. Si haces clic en otro lugar, cambias de aplicación, abres
una ventana emergente o pulsas Escape, se cancela la secuencia incompleta.

| Teclas | Menú de XPPAUT | Acción |
|---|---|---|
| I G | Initial conds > Go | Integrar |
| I L | Initial conds > Last | Partir del final de la última simulación |
| I S | Initial conds > Shift | Lo mismo, con continuación del tiempo |
| N N | Nullcline > New | Dibujar las nulclinas |
| N E | Nullcline > Erase | Ocultar las nulclinas |
| N F | Nullcline > Freeze | Conservar las nulclinas dibujadas |
| K C, K A, K R | Kinescope > Capture, Autoplay, Reset | Capturar una figura, reproducir los fotogramas o vaciar Kinescope |
| D D | Dir.field > Direct field | Mostrar u ocultar el campo de direcciones |
| S G | Sing pts > Go | Buscar un equilibrio |
| C C | Continue | Seguir integrando desde el final de la última simulación |
| E | Erase | Borrar las curvas conservadas |
| W F | Window > Fit | Ajustar los gráficos (también puedes hacer doble clic en un gráfico) |
| F Q | File > Quit | Salir |

## Paleta de comandos { #the-command-palette }

Ctrl+Shift+P (o **View > Command palette...**) abre un cuadro de búsqueda
sobre la ventana principal con todas las acciones de menú y las órdenes
de la ventana de comandos. Escribe palabras del nombre o de la descripción
en cualquier orden, por ejemplo `export mat`, `nullclines` o `liapunov`.
Pulsa Enter para ejecutar la mejor coincidencia igual que si eligieras
la opción de menú o escribieras la orden.
Consulta [palette](../reference/palette.md).

![Búsqueda de auto en la paleta de comandos](../../../images/command-palette.png)

## Ventana de comandos { #the-command-window }

Escribe una orden y pulsa Enter. Las flechas arriba y abajo recuperan las
anteriores. `help` enumera todas las órdenes con una descripción breve,
`help NAME` muestra el resumen de una orden y `doc NAME` abre su página
de referencia. Allí verás todas sus variantes, ejemplos resueltos, los
ajustes y las medidas que puedes tomar si falla. El
[índice de referencia](../reference/reference.md) agrupa los comandos por tema.

- **Modelos y valores** · [open](../reference/open.md),
  [new](../reference/new.md), [save](../reference/save.md),
  [set](../reference/set.md), [get](../reference/get.md),
  [whos](../reference/whos.md), [use](../reference/use.md),
  [sets](../reference/sets.md), [ic](../reference/ic.md).
- **Simulación** · [run](../reference/run.md),
  [continue](../reference/continue.md), [ic last](../reference/ic-last.md),
  [click](../reference/click.md), [range](../reference/range.md),
  [many](../reference/many.md), [ensemble](../reference/ensemble.md),
  [bvp](../reference/bvp.md).
- **Plano de fases** · [nullclines](../reference/nullclines.md),
  [dirfield](../reference/dirfield.md), [eq](../reference/eq.md),
  [eq all](../reference/eq-all.md), [shoot](../reference/shoot.md).
- **Bifurcaciones con AUTO** · [auto steady](../reference/auto-steady.md),
  [auto crossing](../reference/auto-crossing.md),
  [auto cycle](../reference/auto-cycle.md), [auto from](../reference/auto-from.md), [auto set](../reference/auto-set.md),
  [auto save](../reference/auto-save.md), [auto load](../reference/auto-load.md).
- **Análisis de una simulación** · [mean](../reference/mean.md),
  [hist](../reference/hist.md), [spectrum](../reference/spectrum.md),
  [fourier](../reference/fourier.md), [xcorr](../reference/xcorr.md),
  [prc](../reference/prc.md), [hfun](../reference/hfun.md),
  [fitdata](../reference/fitdata.md).
- **Diseño de control** · [linearize](../reference/linearize.md),
  [poles](../reference/poles.md), [lqr](../reference/lqr.md),
  [locus](../reference/locus.md), [closedloop](../reference/closedloop.md).
- **Gráficos, figuras y archivos** · [export](../reference/export.md),
  [figure](../reference/figure.md), [annotate](../reference/annotate.md),
  [view3d](../reference/view3d.md), [ani](../reference/ani.md),
  [kinescope capture](../reference/kinescope-capture.md).
- **Python** · [script](../reference/script.md), [echo](../reference/echo.md),
  [py](../reference/py.md), [python](../reference/python.md),
  [serve](../reference/serve.md).

## Archivos `.mat` de MATLAB { #matlab-mat-files }

Cuando el nombre termina en `.mat`, `export` genera un archivo de MATLAB.
Puedes guardar así todo lo que admite el formato CSV (en Python,
`to_mat(path)` junto a `to_csv(path)`). La función `load` de MATLAB lo
lee sin instalar complementos. Prueba `s = load("run.mat"); plot(s.t, s.V);
s.params.iapp`. La página de [export](../reference/export.md#more-about)
describe las variables de cada archivo y cómo se convierten los nombres
de las columnas en nombres válidos de MATLAB (`V max` pasa a ser `V_max`).

## Tu sesión en Python { #your-session-as-python }

Cada acción que modifica el modelo o realiza un cálculo aparece también
en verde en la ventana de comandos después de `>>>`. Es la línea de Python
que realiza la misma operación con el [paquete xpplab](../python/quickstart.md).

```
>>> m = xs.load("lecar.ode")
>>> sol = m.run()
>>> m.parameters["iapp"] = 0.1
>>> sol = m.run()
>>> m.auto.equilibria("iapp")
>>> m.auto.continue_from(2, "periodic")
```

**File > Save session as Python script** (o `script session.py`) guarda
las líneas acumuladas en un script que reproduce los cálculos de la sesión
número por número, incluidos los archivos exportados. Consulta
[script](../reference/script.md) y [echo](../reference/echo.md).

## Python en la ventana de comandos { #python-in-the-command-window }

Haz clic en el símbolo `>>` que precede a la línea de comandos (cambiará
a `py>`) o escribe `py` para introducir código Python. Usa `:cmd` para volver
a los comandos habituales. `m` representa el modelo abierto, `app` la aplicación
y `xs` y `np` el paquete xpplab y NumPy, respectivamente.

```
py> m.parameters["iapp"] = 0.1
py> sol = m.run(total=200)
py> np.max(sol["V"])
np.float64(0.26150020956993103)
py> eq = m.equilibrium(); eq.kind
'unstable focus'
```

Python se ejecuta en un proceso independiente, por lo que un bucle infinito
o un fallo no detiene la aplicación. Consulta [py](../reference/py.md).
Si no se encuentra una instalación de Python con NumPy, la ventana de comandos
ofrece el botón **Install Python** (`python fetch`). Esta opción instala
una copia de Python para XPP Lab con NumPy y Matplotlib mediante una sola
descarga de unos 55 MB. Consulta
[python](../reference/python.md).

## Opciones de la línea de comandos { #command-line-options }

La aplicación de escritorio acepta un archivo de modelo y las siguientes
opciones.

```
xpplab [model.ode] [options]
```

Si no indicas un modelo, la primera vez que se inicia abre `lecar.ode`
de la colección de ejemplos.

| Opción | Acción |
|---|---|
| `--cmd "command"` | Ejecuta una orden de la ventana de comandos tras el inicio. Puedes repetir la opción para ejecutar hasta 32 órdenes en secuencia. |
| `--then "command"` | Ejecuta una orden unos fotogramas después, una vez dibujadas las ventanas, por ejemplo para exportar una figura. Puede repetirse hasta 32 veces. |
| `--screenshot file.png` | Dibuja varios fotogramas, guarda la ventana en el archivo y sale. Un nombre terminado en `.png` genera un PNG. Cualquier otro genera un BMP. |
| `--frames N` | Número de fotogramas que dibuja `--screenshot` antes de guardar (12 por defecto) o que guarda `--record`. |
| `--size WxH` | Tamaño de la ventana en píxeles (por defecto `1500x920`). |
| `--reset-layout` | Devuelve las ventanas a su disposición predeterminada en vez de usar la guardada. |
| `--record DIR` | Guarda `--frames` fotogramas como `DIR/frame_00000.png`, `DIR/frame_00001.png`, ... y sale. |
| `--fps N` | Fotogramas por segundo de la grabación (20 por defecto). El tiempo de la aplicación avanza a ese ritmo, independientemente de lo que tarde en guardarse cada fotograma. Así la animación se mantiene fluida. |
| `--script FILE` | Ejecuta órdenes en fotogramas concretos de la grabación. Cada línea adopta la forma `FRAME command`. Las líneas que empiezan por `#` son comentarios. |
| `--at FRAME "command"` | Ejecuta una orden en un fotograma determinado de la grabación. Se puede repetir. |
| `--log FILE` | Guarda en el archivo el texto de la ventana de comandos al salir de la aplicación. |
| `--no-serve`, `--serve` | Permiten desactivar o activar el canal con el que Python controla la aplicación (apartado *Driving the desktop app* de la guía de Python). En una captura o grabación solo se abre con `--serve`. |

Para `--at` y `--script`, el primer fotograma guardado tiene el número 0.
Las órdenes escritas como `@command` se ejecutan sin mostrarse en la
ventana de comandos. Las capturas y grabaciones siempre parten de la
disposición predeterminada y no la guardan. Si fallan, se escribe el
error en un archivo del mismo nombre con la extensión adicional `.err`,
por ejemplo `s.png.err` o `frames.err`. La aplicación sale con código 1
si hay un error y con 0 si todo va bien, lo que permite distinguir ambos
casos en scripts y en la integración continua. La carpeta de `--record`
debe existir de antemano.

Para capturar el plano de fases tras una simulación, ejecuta esta orden.

```
xpplab lecar.ode --cmd run --cmd "show phase" --screenshot s.png
```

Para grabar cinco segundos a 20 fotogramas por segundo, prepara el archivo
`demo.txt` con las siguientes instrucciones.

```
# frame command
0 set iapp=0.1
10 run
40 show phase
60 @nullclines
```

A continuación, ejecuta la orden.

```
xpplab lecar.ode --record frames --fps 20 --frames 100 --script demo.txt
```

Puedes convertir los fotogramas de `frames/` en un vídeo o un GIF animado
con la herramienta que prefieras. `tools/make_demo.py` lo hace para el README.

## Ejecución sin ventana con xpplab-batch { #without-a-window-xpplab-batch }

`xpplab-batch` está junto a la aplicación (en macOS, dentro del paquete,
en `xpplab.app/Contents/MacOS/xpplab-batch`). Permite ejecutar modelos
desde una terminal, un script o una tarea programada. Si no indicas
órdenes, equivale al modo `-silent` de XPPAUT. Ejecuta el modelo y escribe
en `output.dat` los mismos números que `xppaut -silent`.

```
xpplab-batch lecar.ode
xpplab-batch lecar.ode -outfile run.dat
```

Admite las órdenes de la ventana de comandos, incluidas las de AUTO.
Pásalas con `-c` o escríbelas en un archivo, una por línea. Las líneas que
empiezan por `#` son comentarios. Las órdenes `-c` se ejecutan después de
las de los archivos.

```
xpplab-batch lecar.ode -c "set iapp=0.1" -c run -c "export run.csv"
xpplab-batch lecar.ode analysis.txt --script analysis.py
```

El archivo `analysis.txt` podría contener lo siguiente.

```
# a brute-force diagram, then AUTO's
use hopf
range iapp 0 0.5 50 V
export range.csv range
auto set parmax=0.6 nmax=220
auto steady iapp
auto from 2 periodic
export diagram.csv auto
export diagram.svg auto
```

El texto de la ventana de comandos aparece en la terminal. La primera orden
que falla detiene la ejecución y `xpplab-batch` devuelve el código 1.
Devuelve 0 si todo va bien y 2 si hay un error en las opciones. Así un
script puede distinguir los casos. Un ejemplo de fallo es ejecutar `set`
con un nombre que no corresponde a ningún parámetro, variable ni opción.
El mensaje es `error: unknown name NAME`.

| Opción | Acción |
|---|---|
| `-c "command"` | Ejecuta una orden. Se puede repetir. |
| `-outfile FILE` | Sin órdenes, indica el archivo donde se guardan los resultados (por defecto `output.dat`). |
| `--script FILE.py` | Guarda la sesión al final en un script de Python, igual que *File > Save session as Python script*. |
| `--echo` | Muestra también cada acción en Python (`>>> ...`). |
| `--quiet` | Solo muestra los errores, por la salida de error. |
| `--keep-going` | Ejecuta todas las órdenes aunque alguna falle. El código de salida sigue siendo 1 en caso de error. |

`export FILE.dat` guarda la simulación en el formato de XPPAUT (8 cifras
significativas, sin encabezado). Con `.csv` se conserva cada número
exactamente y con `.mat` se genera un archivo de MATLAB. Las figuras
se guardan en SVG. El plano de fases usa los límites definidos en el archivo
del modelo (`@ xlo=..., xhi=...`) y las demás figuras se ajustan a los datos.
Las figuras PNG y Kinescope requieren la ventana de la aplicación.
