# Si ya usas XPPAUT { #coming-from-xppaut }

XPP Lab es XPPAUT con una interfaz nueva. Los componentes de cálculo
(el analizador de archivos `.ode`, los quince integradores, el método
de búsqueda de equilibrios, las nulclinas y AUTO) usan el código C de
XPPAUT 8.0. Las pruebas comprueban que cada ejemplo incluido en XPPAUT
produzca, bit a bit, la misma salida que XPPAUT sin modificar en modo
por lotes. Los únicos cambios en ese código corrigen fallos comprobados,
como errores de memoria. Puedes consultar cada uno en la
[lista de problemas del programa original](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/docs/upstream-issues.md).

## Qué se conserva { #what-stays-the-same }

- Tus archivos `.ode` con sus opciones `@`, conjuntos `set`, tablas,
  vectores, directivas `#include`, cadenas de Markov, retardos y ruido.
- Los mismos métodos, valores predeterminados y resultados numéricos.
- Los atajos de dos teclas (I G, N N, S G, ...).
- Los colores y convenciones de AUTO. Rojo y negro para estados
  estacionarios, verde y azul para órbitas periódicas, etiquetas LP,
  HB, BP, PD y TR, y las acciones Grab y Run.

## Novedades { #what-is-new }

- Una aplicación nativa para Windows, macOS y Linux que funciona sin
  servidor X11, XQuartz ni Xming.
- Ventanas acoplables, gráficos ampliables, deslizadores para cada
  parámetro e integración en tiempo real al moverlos.
- Un editor cuyos mensajes de error indican la línea afectada.
- AUTO presenta los puntos especiales en una tabla y ofrece, en lenguaje
  sencillo y sin cuadros de diálogo, las continuaciones posibles desde
  cada punto.
- Una ventana de comandos para automatizar las tareas mediante scripts y
  un paquete de Python (`xpplab`) que ejecuta el mismo motor, incluido
  AUTO, desde tus cuadernos.

## Dónde están las opciones de los menús de XPPAUT { #where-xppauts-menus-went }

| XPPAUT | XPP Lab |
|---|---|
| Initial conds > Go | Botón Run, F5, `run` |
| Initial conds > Mouse | Phase Plane > Click to start, `click x y` |
| Initial conds > mIce | Phase Plane > Click to start > Keep each |
| Initial conds > Last, Shift | Workspace > Initial values > Use last point, Continue in time, `ic last`, `ic shift` |
| Initial conds > File, formUla | Workspace > Initial values > From file..., From a formula, `ic read`, `ic u[1..20] = ...` |
| Continue | `continue` (C C) |
| Nullcline > New | Phase Plane > Nullclines |
| Nullcline > Freeze (Freeze, Range, Animate, Delete all) | Phase Plane > Freeze..., `nullclines freeze` |
| Nullcline > Save | Phase Plane > Export... > Nullclines as CSV..., `export nc.csv nullclines` |
| Dir.field | Phase Plane > Flow |
| Window/zoom | Arrastrar, girar la rueda o hacer doble clic con el ratón |
| Sing pts > Go | Botón Equilibrium |
| Sing pts > Monte Carlo | Phase Plane > All equilibria, `eq all` |
| Sing pts > Range | Workspace > Range > Equilibria, `range ... eq` |
| Initial conds > 2par range | Workspace > Range > Vary a second value too, `range p1 ... p2 ...` |
| Ventanas Parameters, ICs, Numerics | Pestañas de Workspace |
| Erase | `erase` (E) |
| File > Auto | Ventana Bifurcation |
| AUTO > File > Save diagram, Load diagram | Bifurcation > Save..., Open..., `auto save`, `auto load` |
| AUTO > File > Import orbit | Bifurcation > Show this orbit as the run, `auto orbit` |
| Kinescope (Capture, Reset, Playback, Autoplay, Save, Make AniGif) | View > Kinescope, `kinescope capture`, `kinescope play`, `kinescope save film.gif` |
| Initial conds > Range con Movie = Yes | Workspace > Range > Film it in the Kinescope, `range ... film` |
| `xppaut model.ode -silent` | `xpplab-batch model.ode` (y órdenes `-c`, incluidas las de AUTO) |
| Numerics > stocHastic > Compute, Mean, Variance | Analysis > Ensemble of noisy runs, `ensemble 50` |
| Data viewer | View > Data |
| File > Write .set / Read .set | El archivo `.ode` conserva los valores. Las instrucciones `set` definen conjuntos con nombre. |

La nueva interfaz todavía no incluye la combinación de varias curvas y
rótulos en una figura (Graphic stuff, Text) ni las fórmulas en el
explorador de datos. El motor las admite y su incorporación está prevista
en la hoja de ruta.

## Archivos de AUTO { #auto-files }

Los archivos de trabajo de AUTO (`fort.*`, `model.b`, `model.d`, `model.s`)
se guardan en una carpeta temporal privada, fuera de tu carpeta personal.
Se eliminan al cerrar el modelo.
