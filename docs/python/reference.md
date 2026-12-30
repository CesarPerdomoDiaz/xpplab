# API reference

Every function, class and method of the `xpplab` package. Each entry gives
the arguments, what it returns, the errors it raises, an example with its
output, and links to the command of the desktop app that does the same
(the [command reference](../reference/reference.md)). The examples are run
by the tests, as written, so the outputs shown are the package's.

The examples start with `import xpplab as xs` and `import numpy as np`,
in an empty folder. Those of `xs.app` need the desktop app running with
`lecar.ode` open. `xs.doc(m.run)` opens the command reference page of a
method.

## Models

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

## Linear delay equations

::: xpplab.delay_spectrum

::: xpplab.DelaySpectrum

::: xpplab.DelayCoverage

## Model source editing

::: xpplab.ModelBuilder

The experimental native wheels also provide a byte-preserving editor. Open it as a context manager to release the source handle after editing. Its compiled models have an independent lifetime.

::: xpplab.SourceDocument

## Runs

::: xpplab.Trajectory

::: xpplab.RunList

::: xpplab.Values

::: xpplab.Ensemble

::: xpplab.EnsembleEstimate

::: xpplab.EnsembleError

::: xpplab.Sensitivity

## Ordered parameter sweeps

[Compare the outbound and return paths](simulation.md#revisit-a-parameter).

::: xpplab.sweeps.run_sweep

::: xpplab.sweeps.read_sweep

::: xpplab.sweeps.SweepProgress

::: xpplab.sweeps.SweepStudy

## Grid studies

[Run, pause and reopen a study](simulation.md#reopen-a-grid-study) or use
the same files with [MCP](../agents.md#explore-two-parameters).

::: xpplab.studies.grid_measure

::: xpplab.studies.run_grid

::: xpplab.studies.read_grid

::: xpplab.studies.GridProgress

::: xpplab.studies.compare_cells

::: xpplab.studies.CellComparison

::: xpplab.studies.GridStudy

## Attraction basins

[Check physical attraction at two steps and two durations](analysis.md#finite-time-attraction-basins).

::: xpplab.basins.run_basins

::: xpplab.basins.read_basins

::: xpplab.basins.BasinStudy

## Return visits to a section

[Check finite-time returns on unresolved basin cells](analysis.md#return-visits-to-a-section).

::: xpplab.recurrence.run_returns

::: xpplab.recurrence.read_returns

::: xpplab.recurrence.ReturnStudy

## Parameter estimation

[Bounded least squares and local conditioning](analysis.md#fitting-a-model-to-data)
require SciPy for optimization.

::: xpplab.identification.Observation

::: xpplab.identification.estimate_parameters

::: xpplab.identification.Estimate

[Save a calibration between optimizer starts](analysis.md#calibration-checkpoints).

::: xpplab.calibration.run_calibration

::: xpplab.calibration.read_calibration

::: xpplab.calibration.CalibrationProgress

::: xpplab.calibration.CalibrationStudy

## Equilibria

::: xpplab.Equilibrium

::: xpplab.EquilibriumEvidence

::: xpplab.EquilibriumSweep

::: xpplab.EquilibriumList

::: xpplab.equilibria.read_equilibria

::: xpplab.equilibria.EquilibriumStudy

## Bifurcations with AUTO

::: xpplab.auto.Auto

::: xpplab.Diagram

::: xpplab.Point

::: xpplab.HopfBracket

::: xpplab.HopfRefinement

::: xpplab.CycleSeed

::: xpplab.FloquetEvidence

::: xpplab.VariationalCheck

## Analysis

::: xpplab.Table

## Control design

::: xpplab.Linearization

::: xpplab.LQR

::: xpplab.RootLocus

## Figures and animations

::: xpplab.Figure

::: xpplab.figure.Panel
    options:
      inherited_members: true

::: xpplab.figure.Series

::: xpplab.Annotations

::: xpplab.Animation

::: xpplab.animation.Shape

## The desktop app and the documentation

::: xpplab.doc

::: xpplab.app.connect

::: xpplab.app.App

::: xpplab.app.AppModel

::: xpplab.app.AppError
