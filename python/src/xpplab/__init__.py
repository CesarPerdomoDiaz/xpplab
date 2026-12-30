"""XPP Lab: XPPAUT's simulation and AUTO bifurcation engine for Python.

    import xpplab as xs
    m = xs.load(xs.example("lecar.ode"))
    sol = m.run(total=100)
    d = m.auto.equilibria("iapp")
    d.special()

The numerics are XPPAUT 8.0's own code, compiled into a native
library. No Fortran or C compiler and no X11 server are needed.
"""

from ._engine import EngineError, find_engine_library
from .analysis import Table, sweep_observables
from .animation import Animation
from .auto import (CycleSeed, Diagram, FloquetEvidence, HopfBracket, HopfRefinement,
                   Point, VariationalCheck)
from .builder import ModelBuilder
from .control import LQR, Linearization, RootLocus
from .delay import DelayCoverage, DelaySpectrum, delay_spectrum
from .sensitivity import Sensitivity
from .docs import doc
from ._equilibrium import EquilibriumEvidence
from ._equilibrium_sweep import EquilibriumSweep
from .examples import example
from .figure import Annotations, Figure
from .model import (METHODS, Ensemble, Equilibrium, EquilibriumList, Model, RunList,
                    SweepError, Trajectory, Values, load)
from .source import SourceDocument
from .stochastic import EnsembleError, EnsembleEstimate
from .sbml import import_model
from . import app  # xs.app.connect(): drive the running desktop app

__all__ = ["Model", "Trajectory", "RunList", "Values", "Ensemble", "Equilibrium", "EquilibriumList",
           "EquilibriumEvidence", "EquilibriumSweep", "Linearization",
           "LQR", "RootLocus", "DelayCoverage", "DelaySpectrum", "delay_spectrum",
           "EnsembleEstimate", "EnsembleError",
           "Diagram", "Point", "HopfBracket", "HopfRefinement",
           "CycleSeed", "FloquetEvidence", "VariationalCheck", "Table", "Figure", "Annotations", "Animation", "ModelBuilder", "SourceDocument",
           "EngineError", "SweepError", "sweep_observables", "METHODS", "load", "import_model", "example", "doc", "find_engine_library", "app",
           "__version__"]

__version__ = "0.3.0"
