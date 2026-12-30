# Referencia de la API { #api-reference }

Aquí encontrarás todas las funciones, clases y métodos del paquete
`xpplab`. Cada entrada explica los argumentos, el valor de retorno y las
excepciones que se pueden producir. Incluye un ejemplo con su resultado y
enlaces al comando equivalente de la aplicación de escritorio en la
[referencia de comandos](../reference/reference.md). Las pruebas ejecutan
los ejemplos tal como aparecen aquí, por lo que los resultados que ves
son los que produce el paquete.

Los ejemplos parten de una carpeta vacía y comienzan con
`import xpplab as xs` e `import numpy as np`. Para los de `xs.app` necesitas
tener abierta la aplicación de escritorio con el modelo `lecar.ode` cargado.
`xs.doc(m.run)` abre la página de referencia del comando asociado al método.

## Modelos { #models }

::: xpplab.load

::: xpplab.import_model

::: xpplab.example

::: xpplab.Model
    options:
      inherited_members: true

::: xpplab.EngineError

::: xpplab.SweepError

::: xpplab.sweep_observables

::: xpplab.find_engine_library

## Ecuaciones lineales con retardo { #linear-delay-equations }

::: xpplab.delay_spectrum

::: xpplab.DelaySpectrum

::: xpplab.DelayCoverage

## Edición del código fuente del modelo { #model-source-editing }

::: xpplab.ModelBuilder

Los paquetes wheel nativos experimentales también incluyen un editor que
conserva los bytes del archivo. Ábrelo como gestor de contexto para liberar
el recurso asociado al código fuente al terminar la edición. Los modelos
compilados siguen disponibles independientemente del editor.

::: xpplab.SourceDocument

## Simulaciones { #runs }

::: xpplab.Trajectory

::: xpplab.RunList

::: xpplab.Values

::: xpplab.Ensemble

::: xpplab.EnsembleEstimate

::: xpplab.EnsembleError

::: xpplab.Sensitivity

## Barridos ordenados de parámetros { #ordered-parameter-sweeps }

[Compara los recorridos de ida y vuelta](simulation.md#revisit-a-parameter).

::: xpplab.sweeps.run_sweep

::: xpplab.sweeps.read_sweep

::: xpplab.sweeps.SweepProgress

::: xpplab.sweeps.SweepStudy

## Estudios en cuadrícula { #grid-studies }

[Ejecuta un estudio, páusalo y vuelve a abrirlo](simulation.md#reopen-a-grid-study)
o utiliza los mismos archivos con [MCP](../agents.md#explore-two-parameters).

::: xpplab.studies.grid_measure

::: xpplab.studies.run_grid

::: xpplab.studies.read_grid

::: xpplab.studies.GridProgress

::: xpplab.studies.compare_cells

::: xpplab.studies.CellComparison

::: xpplab.studies.GridStudy

## Cuencas de atracción { #attraction-basins }

[Comprueba la atracción física con dos tamaños de paso y dos duraciones](analysis.md#finite-time-attraction-basins).

::: xpplab.basins.run_basins

::: xpplab.basins.read_basins

::: xpplab.basins.BasinStudy

## Retornos a una sección { #return-visits-to-a-section }

[Comprueba los retornos en tiempo finito en las celdas sin resolver de una cuenca](analysis.md#return-visits-to-a-section).

::: xpplab.recurrence.run_returns

::: xpplab.recurrence.read_returns

::: xpplab.recurrence.ReturnStudy

## Estimación de parámetros { #parameter-estimation }

El [ajuste por mínimos cuadrados con cotas y el análisis del condicionamiento local](analysis.md#fitting-a-model-to-data)
requieren SciPy para la optimización.

::: xpplab.identification.Observation

::: xpplab.identification.estimate_parameters

::: xpplab.identification.Estimate

[Guarda una calibración entre dos arranques del optimizador](analysis.md#calibration-checkpoints).

::: xpplab.calibration.run_calibration

::: xpplab.calibration.read_calibration

::: xpplab.calibration.CalibrationProgress

::: xpplab.calibration.CalibrationStudy

## Equilibrios { #equilibria }

::: xpplab.Equilibrium

::: xpplab.EquilibriumEvidence

::: xpplab.EquilibriumSweep

::: xpplab.EquilibriumList

::: xpplab.equilibria.read_equilibria

::: xpplab.equilibria.EquilibriumStudy

## Bifurcaciones con AUTO { #bifurcations-with-auto }

::: xpplab.auto.Auto

::: xpplab.Diagram

::: xpplab.Point

::: xpplab.HopfBracket

::: xpplab.HopfRefinement

::: xpplab.CycleSeed

::: xpplab.FloquetEvidence

::: xpplab.VariationalCheck

## Análisis { #analysis }

::: xpplab.Table

## Diseño de sistemas de control { #control-design }

::: xpplab.Linearization

::: xpplab.LQR

::: xpplab.RootLocus

## Figuras y animaciones { #figures-and-animations }

::: xpplab.Figure

::: xpplab.figure.Panel
    options:
      inherited_members: true

::: xpplab.figure.Series

::: xpplab.Annotations

::: xpplab.Animation

::: xpplab.animation.Shape

## La aplicación de escritorio y la documentación { #the-desktop-app-and-the-documentation }

::: xpplab.doc

::: xpplab.app.connect

::: xpplab.app.App

::: xpplab.app.AppModel

::: xpplab.app.AppError
