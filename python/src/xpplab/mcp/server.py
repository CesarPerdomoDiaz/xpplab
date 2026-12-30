"""The MCP server: the tools of :mod:`xpplab.mcp.session` over the Model
Context Protocol, with the manual and the example models as resources.

Built on the official MCP Python SDK (``MCPServer``, called ``FastMCP``
before version 2 of the SDK). Every tool returns one line of JSON; the plot
tools also return the PNG itself so that the agent can look at it.
"""

import argparse
import io
import json
import os
import sys
from typing import Annotated, Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, StrictFloat

try:  # mcp >= 2
    from mcp.server.mcpserver import Image, MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError as _SDKToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server, Image
    from mcp.server.fastmcp.exceptions import ToolError as _SDKToolError

from .. import __version__
from ..studies import MAX_GRID_WORKERS
from .session import Session, ToolError, _example_paths, describe_file, doc_path, examples_dir

Backend = Annotated[Literal["c", "rust"], Field(description="Numerical backend. C is the default; Rust runs the experimental native model subset.")]

INSTRUCTIONS = """\
XPP Lab runs XPPAUT's integrators and its AUTO continuation on .ode model
files (Ermentrout's XPPAUT 8.0, bit for bit).

- model: a path to an .ode file, the name of an example (find_examples), or
  the text of a model. The format is in the resource xpplab://docs/ode-format.
- values: parameters, initial conditions and options for one call, e.g.
  {"iapp": 0.1, "V": -0.3, "total": 200, "meth": "stiff"}. Each call starts
  from the file's values plus these; nothing carries over between calls.
- AUTO's diagram is the one thing that persists: continuation adds to it,
  continuation(from_label=N) continues from its labelled points with the
  values and settings that computed them, and plot_bifurcation draws it.
  It is cleared when the model file changes, or with reset=true.
- Use calibrate for parameter fits that need checkpoints. calibration_study
  can inspect or compare the saved records, resume the unrun starts or
  replay a trusted model.
- Results are compact JSON; full data goes to CSV files in the work folder;
  every result has a "python" entry that reproduces it with the xpplab
  package.

- If the researcher has the XPP Lab desktop app open, app_status,
  app_command and app_run act in that window instead, so they watch the
  plots change: app_command takes any command of the app's command window
  (run, set iapp=0.2, nullclines, auto steady iapp, range ..., export ...).

Typical session: write the .ode file, check_model, describe_model, simulate,
equilibria, continuation(parameter=...) for steady states, then
continuation(from_label=<HB label>, action="periodic") for the limit cycles,
and plot_bifurcation. Check stable branches against simulation with sweep.
"""

# -- argument types (their descriptions become the tools' JSON schemas) -------

class _ReturnSection(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    axis: str = Field(description="Basin state defining the section.")
    level: StrictFloat = Field(default=0., description="Coordinate of the section.")
    direction: Literal["rising", "falling"] = Field(default="rising", description="Crossing orientation.")
    intervals: int = Field(default=4, ge=3, strict=True, description="Consecutive late return intervals.")
    min_speed: StrictFloat = Field(gt=0, description="Minimum directed derivative at the section.")
    min_excursion: StrictFloat = Field(gt=0, description="Required distance on each side per interval.")
    state_tolerance: Dict[str, StrictFloat] = Field(description="Absolute tolerances for both states.")
    time_tolerance: StrictFloat = Field(gt=0, description="Absolute tolerance on the interval spread.")


class _ObservationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    times: List[float] = Field(description="Strictly increasing physical times.")
    values: Dict[str, List[float]] = Field(description="Measured state series, one value per time.")
    initial: Dict[str, float] = Field(default_factory=dict, description="Known initial states at t0.")
    sigma: Dict[str, Union[StrictFloat, List[StrictFloat]]] = Field(
        default_factory=dict, description="Positive standard deviations per state or per measurement.")


class _CalibrationRecord(_ObservationRecord):
    times: List[StrictFloat] = Field(description="Strictly increasing physical times.")
    values: Dict[str, List[StrictFloat]] = Field(description="One measurement per time and state.")
    initial: Dict[str, StrictFloat] = Field(default_factory=dict, description="Known initial states at t0.")


CalibrationBatch = Annotated[Optional[int], Field(strict=True, ge=1, le=400, description=(
    "Pause after this many additional optimizer starts, including failed starts."))]

ModelArg = Annotated[str, Field(description=(
    "A path to an .ode file (relative to the server's folder), the name of an "
    "example such as 'lecar.ode', or the full text of a model (any string "
    "with a newline is taken as text)."))]
Values = Annotated[Optional[Dict[str, Union[float, str]]], Field(
    description=(
        "Values for this call only: parameters, initial conditions (by "
        "variable name) and numerical options such as total, dt, t0, trans, "
        "meth ('stiff', 'cvode', '5dp', ...), tol, bound. Names ignore case. "
        "Example: {\"iapp\": 0.1, \"total\": 500}."))]
ParameterSet = Annotated[Optional[str], Field(
    description="A named parameter set from the file "
                              "('set name {...}'), applied before values.")]
Inputs = Annotated[Optional[List[str]], Field(description=(
    "The parameters that act as control inputs, e.g. ['u']."))]
At = Annotated[Optional[Dict[str, float]], Field(description=(
    "The state to linearise at, by variable name (others keep their initial "
    "value). Default: the equilibrium Newton's method finds from the "
    "initial conditions."))]
Format = Annotated[str, Field(description="'png' or 'svg'.")]
Show = Annotated[bool, Field(description=(
    "Also return the PNG image itself, so you can look at it."))]
CycleTransient = Annotated[Optional[float], Field(description=(
    "Time to settle on the cycle before measuring it (default: total)."))]
CycleVariable = Annotated[Optional[str], Field(description=(
    "Variable whose crossings measure the period (default: the first)."))]
CyclePeriod = Annotated[Optional[float], Field(description=(
    "The period, if known. Otherwise it is measured from the model."))]
Coupling = Annotated[Union[List[str], Dict[str, str]], Field(description=(
    "One formula per ODE variable, in model order or by name. "
    "Missing names use zero. A prime refers to the other oscillator."))]


def _json(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False)


def create_server(session: Optional[Session] = None):
    """Build the MCP server around a Session (a new one by default)."""
    s = session or Session()
    server = _Server("xpplab", instructions=INSTRUCTIONS)
    server._xpp_session = s  # for tests and embedding

    def call(method, **kw) -> str:
        try:
            return _json(getattr(s, method)(**kw))
        except ToolError as err:
            raise _SDKToolError(str(err)) from None

    def picture(method, show: bool, **kw):
        try:
            result = getattr(s, method)(**kw)
        except ToolError as err:
            raise _SDKToolError(str(err)) from None
        if show and result["file"].endswith(".png"):
            return [_json(result), Image(path=result["file"])]
        return _json(result)

    tool = server.tool(structured_output=False)

    # -- models ------------------------------------------------------------------

    @tool
    def import_sbml(
            path: Annotated[str, Field(description="Path to a local SBML Level 3 Version 2 Core XML file.")],
    ) -> str:
        """Import a supported fixed-compartment SBML reaction model. Requires
        xpplab[sbml]. Returns a new .ode file in the server's work folder."""
        return call("import_sbml", path=path)

    @tool
    def check_model(model: ModelArg) -> str:
        """Load a model and report whether it parses. Errors come with the line
        number, the offending expression with a caret, and a hint (e.g. a
        misspelled name and what it may have meant). Also warns about values
        left empty and right-hand sides that are not finite at the initial
        conditions. Call this after every edit of an .ode file."""
        return call("check_model", model=model)

    @tool
    def describe_model(model: ModelArg, backend: Backend = "c") -> str:
        """Variables with their initial conditions, parameters with their
        defaults, auxiliary columns, named parameter sets, the numerical
        options (total, dt, method, ...) and AUTO's main settings."""
        return call("describe_model", model=model, backend=backend)

    @tool
    def find_examples(
            query: Annotated[str, Field(description=(
                "Words to look for in the file names and descriptions, e.g. "
                "'hopf', 'neuron', 'lorenz'. Empty lists every example."))] = "",
            limit: Annotated[int, Field(description="At most this many.")] = 25,
    ) -> str:
        """Search the example models that ship with XPPAUT (Morris-Lecar,
        FitzHugh-Nagumo, Lorenz, ...). Pass a name as model to any tool."""
        return call("find_examples", query=query, limit=limit)

    # -- the running desktop app ---------------------------------------------------

    @tool
    def app_status() -> str:
        """Is the XPP Lab desktop app open? Its model, parameters and initial
        values. The app_* tools act in that window, where the researcher
        sees the plots follow."""
        return call("app_status")

    @tool
    def app_command(
            command: Annotated[str, Field(description=(
                "A command of the app's command window, e.g. 'run', "
                "'set iapp=0.2 total=200', 'nullclines', 'eq', 'auto steady "
                "iapp', 'auto from 2 periodic', 'range iapp 0 0.3 20 V', "
                "'export run.csv'. 'help' lists them."))],
    ) -> str:
        """Run a command in the open XPP Lab window, as if the researcher had
        typed it. Returns what the command window showed and the Python the
        app wrote for it."""
        return call("app_command", command=command)

    @tool
    def app_run(values: Values = None) -> str:
        """Set values in the open XPP Lab window (they stay set, unlike
        simulate's), run the model there and summarise the run: min, max,
        mean and final value of each column, and what it does in the end."""
        return call("app_run", values=values)

    # -- simulation --------------------------------------------------------------

    @tool
    def simulate(
            model: ModelArg, values: Values = None,
            parameter_set: ParameterSet = None,
            columns: Annotated[Optional[List[str]], Field(description=(
                "Columns to summarise (default: every variable and auxiliary)."))] = None,
            points: Annotated[int, Field(description=(
                "Also return this many evenly spaced samples of each column "
                "inline (0 = none, at most 2000). The CSV always has every point."))] = 0,
            backend: Backend = "c",
            storage: Annotated[Optional[Literal["bounded", "grow"]], Field(description=(
                "Rust observation storage. Bounded uses MAXSTOR. Grow reserves the output grid up to the "
                "experiment's memory limit and conflicts with an explicit MAXSTOR."))] = None,
            event_mode: Annotated[Optional[Literal["refined", "xppaut8"]], Field(description=(
                "Rust hybrid event location. Refined uses RK4 bracketing or DOPRI5 dense output. "
                "Xppaut8 reproduces historical forward RK4 endpoint-secant resets."))] = None,
            options: Annotated[Optional[Dict[str, Union[float, str]]], Field(description=(
                "C numerical settings for this run only. Use options for a solver setting "
                "such as dt when values also sets a model parameter named dt."))] = None,
    ) -> str:
        """Integrate with the selected C or experimental Rust backend. Returns min, max,
        mean and final value of each column, what the run does in the end
        (steady state, periodic with its period, damped oscillation, not
        settled), warnings (blow-up, early stop), and the CSV file of the
        whole run."""
        return call("simulate", model=model, values=values,
                    parameter_set=parameter_set, columns=columns, points=points, backend=backend,
                    storage=storage, event_mode=event_mode, options=options)

    @tool
    def ensemble(
            model: ModelArg,
            trials: Annotated[int, Field(ge=2, le=2147483647, strict=True, description="Number of runs.")],
            seed: Annotated[Optional[int], Field(ge=0, le=2147483646, strict=True, description=(
                "Integer seed after overrides. Required for checked estimates."))] = None,
            values: Values = None, parameter_set: ParameterSet = None,
            checked: Annotated[bool, Field(strict=True, description=(
                "True for a fixed-horizon sample variance and standard error of the mean. "
                "False for native XPPAUT population moments."))] = False,
    ) -> str:
        """Run an ensemble in a fresh engine and return CSV and Python replay.
        Inspect warnings for raw population moments. For checked estimates verify
        complete before using csv. Failure reports the rejected trial and any
        earlier prefix separately. A stopped prefix can be biased."""
        return call("ensemble", model=model, trials=trials, seed=seed, values=values,
                    parameter_set=parameter_set, checked=checked)

    @tool
    def saddle_manifolds(
            model: ModelArg,
            guess: Annotated[Optional[Dict[str, float]], Field(description=(
                "Starting state for Newton's method. Omitted coordinates use the initial values."))] = None,
            values: Values = None, parameter_set: ParameterSet = None,
            options: Annotated[Optional[Dict[str, Union[float, str]]], Field(description=(
                "Solver controls for this calculation, including dt, total and bound."))] = None,
    ) -> str:
        """Follow one-dimensional sides of a saddle with the C engine. Obtain the
        checked equilibrium, branch diagnostics, full CSVs and Python replay.
        Flows run forward on unstable branches and backward on stable ones.
        Maps only offer forward unstable iterates. Check status and warnings
        for missing directions or partial trajectories before using a result."""
        return call("saddle_manifolds", model=model, guess=guess, values=values,
                    parameter_set=parameter_set, options=options)

    @tool
    def equilibria(
            model: ModelArg, values: Values = None,
            parameter_set: ParameterSet = None,
            guesses: Annotated[Optional[List[Dict[str, float]]], Field(description=(
                "More starting points for Newton's method, each a dict of "
                "variable values (others keep their initial values)."))] = None,
            backend: Backend = "c",
    ) -> str:
        """Equilibria by Newton's method from the initial conditions and from
        each guess. Read attempts for failed and grouped guesses, and use
        their zero-based index into equilibria. Returned candidates can
        have unresolved root accuracy or stability. See candidate_note on C.
        With C API 33, inspect evidence for residual, correction, root
        conditioning, the checked spectrum and possible disagreement with
        XPPAUT. C saves a JSON study with all attempts. Use equilibrium_study
        for exact verification of their raw and checked values."""
        return call("equilibria", model=model, values=values,
                    parameter_set=parameter_set, guesses=guesses, backend=backend)

    @tool
    def find_equilibria(
            model: ModelArg,
            guesses: Annotated[int, Field(ge=1, le=400, description="Number of random Newton starts.")] = 100,
            box: Annotated[Optional[Dict[str, List[float]]], Field(description=(
                "Initial guess bounds per state, inclusive. Unspecified states span -10 to 10."))] = None,
            tol: Annotated[float, Field(gt=0, description=(
                "Merge roots whose state vectors differ by less than tol in L1 norm."))] = 0.001,
            seed: Annotated[Optional[int], Field(ge=0, lt=2147483647, description=(
                "Random stream seed. Omit to use the model's initialization."))] = None,
            values: Values = None, parameter_set: ParameterSet = None,
    ) -> str:
        """Search from uniform random guesses in a fresh XPPAUT engine. Returns distinct
        Newton candidates, stability, residuals at t=0, a full precision CSV and Python
        replay. roots_found includes unresolved candidates. See candidate_note.
        Individual attempts are unavailable. The box bounds the starts.
        Newton can converge to candidates outside it."""
        return call("find_equilibria", model=model, guesses=guesses, box=box, tol=tol,
                    seed=seed, values=values, parameter_set=parameter_set)

    @tool
    def delay_spectrum(
            instantaneous: Annotated[List[List[float]], Field(min_length=1, max_length=16,
                description="Square real matrix A0 with equation rows and state columns, up to 16 states.")],
            lags: Annotated[List[float], Field(max_length=32,
                description="Strictly positive constant delays in model time units. Use [] for an ODE.")],
            delayed: Annotated[List[List[List[float]]], Field(max_length=32,
                description="One real square matrix Ak for each lag, in the same order. Use [] for an ODE.")],
            count: Annotated[int, Field(ge=1, le=256, description="Maximum returned distinct roots.")] = 8,
            mesh: Annotated[Optional[int], Field(ge=10, le=40, description=(
                "Chebyshev intervals. For delays require states times (mesh+1) <= 256."))] = None,
    ) -> str:
        """Check x'(t) = A0 x(t) + sum Ak x(t-lag_k). Supply the linearization explicitly.
        Returns local root signs and residuals, an independent numerical count of unstable
        modes including multiplicity or an unresolved status, full CSV and replayable Python.
        Negative candidates alone cannot establish stability."""
        return call("delay_spectrum", instantaneous=instantaneous, lags=lags, delayed=delayed,
                    count=count, mesh=mesh)

    @tool
    def equilibrium_sweep(
            model: ModelArg,
            parameter: Annotated[str, Field(description="Model parameter to vary.")],
            at: Annotated[List[float], Field(min_length=1, max_length=2000, description=(
                "Parameter values in visit order. Repetitions and reversals are retained."))],
            guess: Annotated[Optional[Dict[str, float]], Field(description=(
                "First Newton guess by state. Other states use their current initial values."))] = None,
            values: Values = None, parameter_set: ParameterSet = None,
    ) -> str:
        """Follow one equilibrium by successive Newton searches. Returns counts of
        stable, unstable, unresolved and failed rows, a full CSV with numerical
        checks, and replayable Python. A fold can cause a jump. Use continuation
        to trace folds and sweep_path to follow time trajectories instead."""
        return call("equilibrium_sweep", model=model, parameter=parameter, at=at, guess=guess,
                    values=values, parameter_set=parameter_set)

    @tool
    def equilibrium_study(
            path: Annotated[str, Field(description="JSON study from equilibria or find_equilibria.")],
            action: Annotated[Literal["inspect", "compare", "replay"], Field(description=(
                "Read, compare or repeat a completed search with a trusted model."))] = "inspect",
            other: Annotated[Optional[str], Field(description="Second study for compare.")] = None,
    ) -> str:
        """Inspect or compare completed C equilibrium searches without running
        a model. Replay runs the trusted archived source, saves new outputs
        and checks every recorded outcome and stability measurement exactly.
        See coverage for all attempts versus distinct candidates, and
        candidate_note for how to interpret the count."""
        return call("equilibrium_study", path=path, action=action, other=other)

    @tool
    def sweep(
            model: ModelArg,
            parameter: Annotated[str, Field(description=(
                "The parameter (or variable, for its initial value) to vary."))],
            start: Annotated[Optional[float], Field(description="First value.")] = None,
            stop: Annotated[Optional[float], Field(description="Last value.")] = None,
            steps: Annotated[int, Field(description="Number of values from start to stop.")] = 21,
            at: Annotated[Optional[List[float]], Field(description=(
                "The values themselves, instead of start/stop/steps."))] = None,
            values: Values = None, parameter_set: ParameterSet = None,
            variables: Annotated[Optional[List[str]], Field(description=(
                "Variables whose max and min to record (default: the first three)."))] = None,
            transient: Annotated[float, Field(description=(
                "Time to skip at the start of each run before measuring."))] = 0.0,
            continue_runs: Annotated[bool, Field(description=(
                "Start each run where the previous one ended (follows one "
                "attractor; XPPAUT's 'Use old ICs = No')."))] = False,
            lyapunov: Annotated[bool, Field(description=(
                "Also the largest Liapunov exponent of each run (slower)."))] = False,
    ) -> str:
        """XPPAUT's Range: one simulation per parameter value. Records the
        max and min of variables after the transient, the period, and
        optionally the Liapunov exponent, and summarises the regimes (steady,
        periodic, irregular, chaotic) over the range. A brute-force
        bifurcation diagram, useful to check AUTO's stable branches."""
        return call("sweep", model=model, parameter=parameter, start=start,
                    stop=stop, steps=steps, at=at, values=values,
                    parameter_set=parameter_set, variables=variables,
                    transient=transient, continue_runs=continue_runs,
                    lyapunov=lyapunov)

    @tool
    def sweep_path(
            model: ModelArg,
            parameter: Annotated[str, Field(description="Name of the model parameter to vary.")],
            at: Annotated[List[StrictFloat], Field(description="Coordinates in visit order.")],
            variable: Annotated[str, Field(description="State or auxiliary column to measure.")],
            measure: Annotated[Literal["min", "max", "peak_to_peak", "period", "final"],
                               Field(description="Stored extrema, range, estimated period or final sample.")] = "final",
            continue_runs: Annotated[bool, Field(strict=True, description=(
                "Carry each solver endpoint into the next run. Otherwise reset initial conditions."))] = False,
            round_trip: Annotated[bool, Field(strict=True, description=(
                "Append a reverse leg to strictly monotone coordinates. Visit the turnaround once."))] = False,
            transient: Annotated[StrictFloat, Field(ge=0, description="Exclude this much stored time.")] = 0.,
            values: Values = None, parameter_set: ParameterSet = None,
            max_trials: Annotated[Optional[int], Field(ge=1, le=400, description=(
                "Pause after this many trials. Resume with sweep_study."))] = None,
    ) -> str:
        """Archive up to 400 ordered parameter visits to a deterministic ODE or map.
        Each visit starts at T0. A return gap can reflect finite relaxation.
        Unresolved periods are null. A failed trial or mismatched endpoint
        stops the path. Includes all visits in CSV, the study JSON and Python replay."""
        return call("sweep_path", model=model, parameter=parameter, at=at, variable=variable,
                    measure=measure, continue_runs=continue_runs, round_trip=round_trip,
                    transient=transient, values=values, parameter_set=parameter_set, max_trials=max_trials)

    @tool
    def sweep_study(
            path: Annotated[str, Field(description="JSON study returned by sweep_path.")],
            action: Annotated[Literal["inspect", "compare", "replay", "resume"], Field(description=(
                "Inspect or compare without running a model. Replay or resume executes a trusted archive."))] = "inspect",
            other: Annotated[Optional[str], Field(description="Second ordered study for compare.")] = None,
            max_trials: Annotated[Optional[int], Field(ge=1, le=400, description=(
                "For resume only, pause after this many new trials."))] = None,
    ) -> str:
        """Inspect, compare, replay or resume an ordered Range archive.
        Resume verifies every prior full-precision state before adding any
        new visits. Failed trials cannot be skipped."""
        return call("sweep_study", path=path, action=action, other=other, max_trials=max_trials)

    @tool
    def sweep_grid(
            model: ModelArg,
            parameter: Annotated[str, Field(description="Parameter or initial condition along each row.")],
            start: Annotated[float, Field(description="First value along a row.")],
            stop: Annotated[float, Field(description="Last value along a row.")],
            parameter2: Annotated[str, Field(description="Distinct parameter or initial condition across rows.")],
            start2: Annotated[float, Field(description="Value on the first row.")],
            stop2: Annotated[float, Field(description="Value on the last row.")],
            variable: Annotated[str, Field(description="State or auxiliary column to measure.")],
            steps: Annotated[int, Field(ge=2, description="Number of values along each row.")] = 11,
            steps2: Annotated[int, Field(ge=2, description="Number of rows.")] = 11,
            measure: Annotated[Literal["min", "max", "peak_to_peak", "period", "final"],
                               Field(description="Stored extrema, range, estimated period or final sample.")] = "max",
            transient: Annotated[float, Field(ge=0, description="Elapsed time to exclude from each run.")] = 0.,
            values: Values = None, parameter_set: ParameterSet = None,
            max_trials: Annotated[Optional[int], Field(ge=1, le=400, description=(
                "Pause after this many trials. Continue an eligible checkpoint with grid_study."))] = None,
            workers: Annotated[int, Field(ge=1, le=MAX_GRID_WORKERS, description=(
                "Maximum isolated C worker processes. Use more than one for expensive independent "
                "trials on a trusted deterministic, self-contained model."))] = 1,
    ) -> str:
        """Run a two-dimensional Range of at most 400 independent simulations.
        Returns up to 30 rows, a CSV, a JSON study, Python replay and any
        first failed trial. Unresolved periods are null and do not stop the sweep."""
        return call("sweep_grid", model=model, parameter=parameter, start=start, stop=stop,
                    parameter2=parameter2, start2=start2, stop2=stop2, variable=variable,
                    steps=steps, steps2=steps2, measure=measure, transient=transient,
                    values=values, parameter_set=parameter_set, max_trials=max_trials, workers=workers)

    @tool
    def grid_study(
            path: Annotated[str, Field(description="Path to the JSON study returned by sweep_grid.")],
            action: Annotated[Literal["inspect", "compare", "replay", "resume"], Field(description=(
                "Inspect or compare without executing a model, replay a trusted study exactly, "
                "or resume an eligible paused grid in a new file."))] = "inspect",
            other: Annotated[Optional[str], Field(description="Second JSON study path for compare.")] = None,
            max_trials: Annotated[Optional[int], Field(ge=1, le=400, description=(
                "For resume only, pause after this many additional trials."))] = None,
            workers: Annotated[int, Field(ge=1, le=MAX_GRID_WORKERS, description=(
                "For resume only, maximum isolated C worker processes."))] = 1,
    ) -> str:
        """Inspect, compare, replay or resume a two-axis Range archive.
        Compare returns a CSV of all cells, separating status and value changes.
        Replay and resume run the archived model. Use trusted, self-contained,
        deterministic ODEs or maps. Resume never skips a failed cell."""
        return call("grid_study", path=path, action=action, other=other, max_trials=max_trials,
                    workers=workers)

    @tool
    def equilibrium_basins(
            model: ModelArg,
            axes: Annotated[Dict[str, List[float]], Field(description=(
                "Both state names mapped to increasing initial values, horizontal first. "
                "At most 400 cells per stage."))],
            radii: Annotated[Dict[str, float], Field(description="Positive sink-box radii by state name.")],
            dwell: Annotated[float, Field(gt=0, description="Final time interval inside one sink box.")],
            guesses: Annotated[Optional[List[Dict[str, float]]], Field(description=(
                "Full Newton starts for finding candidate sinks. All outcomes are retained."))] = None,
            starts: Annotated[Optional[int], Field(ge=0, le=400, description=(
                "Additional uniform Newton starts. Defaults to 32 without guesses, zero with guesses."))] = None,
            seed: Annotated[int, Field(ge=0, le=2147483647, description="SplitMix64 seed.")] = 1,
            values: Values = None,
            refine: Annotated[bool, Field(description=(
                "Use odd-sized axes and refine around mixed or unresolved corners. "
                "Other interiors stay explicitly unsampled."))] = False,
            extended_total: Annotated[Optional[float], Field(gt=0, description=(
                "Third-stage duration. Defaults to twice the original duration."))] = None,
            stability_tol: Annotated[float, Field(gt=0, description=(
                "Minimum decay rate of every sink eigenmode, in inverse model time."))] = 1e-6,
            max_stages: Annotated[Optional[int], Field(ge=1, le=3, description=(
                "Pause after this many stages. Continue with basin_study."))] = None,
    ) -> str:
        """Check finite-time attraction to sinks of a planar polynomial ODE.
        Inspect equilibrium_evidence and inconclusive_candidates. With API 33
        every target requires native stability checks. A positive label requires the
        same sink under baseline RK4, half-step and longer-duration integrations.
        Inspect unresolved, failed and unsampled counts before interpreting the map.
        Returns an all-cell CSV, a JSON study and a verified Python replay."""
        return call("equilibrium_basins", model=model, axes=axes, radii=radii, dwell=dwell,
                    guesses=guesses, starts=starts, seed=seed, values=values, refine=refine,
                    extended_total=extended_total, stability_tol=stability_tol, max_stages=max_stages)

    @tool
    def basin_study(
            path: Annotated[str, Field(description="Path to a JSON equilibrium_basins study.")],
            action: Annotated[Literal["inspect", "compare", "replay", "resume"], Field(description=(
                "Read, compare, repeat the same search and stages or continue a checkpoint."))] = "inspect",
            other: Annotated[Optional[str], Field(description="Second JSON study path for compare.")] = None,
            max_stages: Annotated[Optional[int], Field(ge=1, le=3, description=(
                "For resume only, pause after this many additional stages."))] = None,
    ) -> str:
        """Inspect or compare basin archives without executing a model.
        Compare includes a per-cell CSV and compares labels only for identical ordered targets.
        Resume and replay run a trusted model from the archived bytes in a fresh C engine.
        Earlier files are preserved. Check the per-cell and Newton outcome counts."""
        return call("basin_study", path=path, action=action, other=other, max_stages=max_stages)

    @tool
    def basin_returns(
            path: Annotated[str, Field(description="Basin study for run, return study for other actions.")],
            action: Annotated[Literal["run", "inspect", "compare", "replay", "resume"], Field(
                description="Run a separate section experiment or inspect, compare, replay or resume it."
            )] = "inspect",
            section: Annotated[Optional[_ReturnSection], Field(
                description="Required section and tolerances for run only.")] = None,
            other: Annotated[Optional[str], Field(description="Second return study for compare.")] = None,
            max_cells: Annotated[Optional[int], Field(ge=1, le=400, strict=True,
                description="Pause after this many additional cell checks for run or resume.")] = None,
    ) -> str:
        """Check late oriented returns for unresolved planar basin cells using two
        durations and two steps in the C engine. Repeatable returns are finite evidence only.
        Basin labels stay unchanged. Inspect and compare never execute archived models.
        Run, resume and replay require trusted model bytes."""
        return call("basin_returns", path=path, action=action, other=other, max_cells=max_cells,
                    section=section.model_dump() if section is not None else None)

    # -- AUTO ---------------------------------------------------------------------

    @tool
    def continuation(
            model: ModelArg,
            parameter: Annotated[Optional[str], Field(description=(
                "Follow steady states as this parameter varies, starting from "
                "the equilibrium nearest the initial conditions."))] = None,
            from_label: Annotated[Optional[int], Field(description=(
                "Instead, continue from this labelled point of the diagram "
                "(labels come from earlier continuation results)."))] = None,
            action: Annotated[Optional[str], Field(description=(
                "Use 'refine-hopf' with row alone to inspect a measured crossing of an "
                "oscillatory pair, including intervals without an HB label. "
                "Use 'cycle' without a label to integrate a fresh nearly closed period. "
                "From HB: 'periodic' "
                "(limit cycles), 'two-parameter', 'extend', 'new'. From LP: "
                "'two-parameter'. From BP: 'switch' (a BP of periodic "
                "orbits; at a BP of steady states AUTO has already followed "
                "the other branch), 'extend', 'new', "
                "'two-parameter'. From PD: 'doubling', 'two-parameter', "
                "'fixed-period', 'extend'. From TR: 'two-parameter', "
                "'fixed-period', 'extend'. For a two-parameter regular label or endpoint "
                "with curve_restart, 'resume' keeps both axes. From a one-parameter "
                "regular point use 'extend'. For a labelled "
                "point on a planar Hopf curve with falling frequency use 'double-zero', "
                "with from_label alone, to inspect a local BT candidate."))] = None,
            second_parameter: Annotated[Optional[str], Field(description=(
                "The second parameter of a two-parameter continuation."))] = None,
            values: Values = None, parameter_set: ParameterSet = None,
            settings: Annotated[Optional[Dict[str, float]], Field(description=(
                "AUTO numerics: parmin, parmax (the parameter range; AUTO stops "
                "at its ends), ds (first step; its sign is the direction), "
                "dsmin, dsmax (smaller gives smoother branches), nmax (most "
                "steps), npr (label every npr steps), ntst (mesh for periodic "
                "orbits; 50-100 for spiky ones), normmax, epsl, epsu, epss."))] = None,
            reset: Annotated[bool, Field(description=(
                "Clear this model's diagram first."))] = False,
            backend: Backend = "c",
            options: Annotated[Optional[Dict[str, Union[float, str]]], Field(description=(
                "Solver controls for action=cycle only. Use t0=0, trans=0, poimap=off, "
                "total equal to one period, dt equal to the period divided by the "
                "number of integration steps and nout=1. Use values for the initial state."))] = None,
            row: Annotated[Optional[int], Field(description=(
                "Ending row from hopf_brackets.intervals, one-based like auto_row in the CSV. "
                "Only for action='refine-hopf' on the current C diagram."))] = None,
    ) -> str:
        """AUTO continuation. With parameter: a branch of steady states. With
        action=cycle: integrate one period from current values, check the
        guess and continue corrected cycles. Returns seed_csv and cycle_seed.
        With action=refine-hopf and row, check a candidate linear crossing
        and its slope without adding an AUTO label. With from_label, follow
        periodic orbits from a Hopf point, two-parameter curves
        of folds or Hopf points, branch switching, period doubling. Returns
        the special points (HB Hopf, LP fold, BP branch point, PD period
        doubling, TR torus) with their labels, parameter values, stability
        and possible actions. Check termination for the whole run and ends
        for individual branches. Stability can be null when unmeasured.
        MX marks a correction failure. The CSV includes all rows. A double-zero
        query returns a separate estimate, residuals and resolution without changing the diagram. Labels
        stay valid until the model file changes or reset=true. With backend=rust,
        action=periodic follows a shooting branch from the initial state using
        settings period (required), ds, nmax, grid and tol."""
        return call("continuation", model=model, parameter=parameter,
                    from_label=from_label, action=action,
                    second_parameter=second_parameter, values=values,
                    parameter_set=parameter_set, settings=settings, reset=reset, backend=backend,
                    options=options, row=row)

    # -- analysis ------------------------------------------------------------------

    @tool
    def spectrum(
            model: ModelArg,
            column: Annotated[str, Field(description="The column to analyse, e.g. 'V'.")],
            values: Values = None, parameter_set: ParameterSet = None,
            column2: Annotated[Optional[str], Field(description=(
                "Second column, for kind='cross' or 'coherence'."))] = None,
            kind: Annotated[str, Field(description=(
                "'psd' (power spectral density), 'cross' or 'coherence'."))] = "psd",
            length: Annotated[Optional[int], Field(description=(
                "Window length in points (default 512, less for short runs)."))] = None,
            window: Annotated[str, Field(description=(
                "'square', 'parzen', 'hamming', 'bartlett' or 'hann'."))] = "hamming",
    ) -> str:
        """Spectrum of one run by Welch's method (XPPAUT's Spec.dns): the
        strongest peaks with frequency and period, and the CSV of the whole
        spectrum. Use trans in values to skip a transient."""
        return call("spectrum", model=model, column=column, values=values,
                    parameter_set=parameter_set, column2=column2, kind=kind,
                    length=length, window=window)

    @tool
    def scientific_report(
            model: ModelArg,
            operation: Annotated[Literal["bvp_report", "lyapunov_spectrum", "phase_response", "phase_interaction",
                "phase_drift", "hopf_criticality", "hopf_orbit", "poincare_section", "mimo_response",
                "periodic_multiple", "periodic_collocation", "switch_period_doubling",
                "switch_equilibrium", "extend_equilibrium_switch",
                "trajectory_study", "convergence_study", "trajectory_statistics", "isochrons", "phase_amplitude",
                "periodic_mesh_branch", "periodic_session", "resume_periodic_session"], Field(description="Numerical operation to run on the persistent Rust model.")],
            options: Annotated[Optional[Dict[str, Any]], Field(description=(
                "Named Python method arguments. For example {duration:10,interval:1} for lyapunov_spectrum, "
                "{parameter:'a',candidate:0,points:8} for switch_equilibrium, "
                "verify_radius for two-grid checks in switch_period_doubling, "
                "min_half_period_separation for periodic_mesh_branch on even uniform meshes, "
                "{period:6.28,segments:4} for periodic_multiple, or {inputs:['u'],outputs:['x'],omega:[0,1]} for mimo_response."))] = None,
            values: Values = None, parameter_set: ParameterSet = None) -> str:
        """Compute a scientific result, save its JSON, and return a reproducible Python call."""
        return call("scientific_report", model=model, operation=operation, options=options,
                    values=values, parameter_set=parameter_set)

    @tool
    def lyapunov_spectrum(
            model: ModelArg,
            duration: Annotated[float, Field(description="Measurement length in model time units or whole map iterates.")] = 100,
            transient: Annotated[float, Field(description="Unmeasured initial duration for the orbit and tangent frame.")] = 20,
            interval: Annotated[float, Field(description="Maximum interval between QR orthogonalizations.")] = 1,
            tolerance: Annotated[float, Field(description="Absolute and relative flow integration tolerance.")] = 1e-9,
            values: Values = None, parameter_set: ParameterSet = None, backend: Backend = "c",
            dt: Annotated[Optional[float], Field(description="Maximum fixed RK4 step for Rust tangent integration.")] = None) -> str:
        """Full finite-time QR spectrum for a smooth deterministic model from its initial
        conditions. Compare longer measurement durations; maps use whole iterations."""
        return call("lyapunov_spectrum", model=model, duration=duration, transient=transient,
                    interval=interval, tolerance=tolerance, values=values, parameter_set=parameter_set,
                    backend=backend, dt=dt)

    @tool
    def lyapunov(model: ModelArg, values: Values = None,
                 parameter_set: ParameterSet = None) -> str:
        """The largest Liapunov exponent of one run (XPPAUT's method, computed
        in double precision during the run), with a reading. Positive
        suggests chaos; a stable equilibrium gives a clearly negative value,
        and a limit cycle a value near zero. Use a long run (total) that has
        settled."""
        return call("lyapunov", model=model, values=values,
                    parameter_set=parameter_set)

    @tool
    def limit_cycle(
            model: ModelArg, values: Values = None,
            parameter_set: ParameterSet = None,
            transient: Annotated[Optional[float], Field(description=(
                "Time to integrate first to settle on the cycle (default: total)."))] = None,
            variable: Annotated[Optional[str], Field(description=(
                "Variable whose crossings measure the period (default: the first)."))] = None,
            period: Annotated[Optional[float], Field(description=(
                "The C period or an initial period guess for Rust shooting."))] = None,
            backend: Backend = "c",
            grid: Annotated[int, Field(description="Number of RK4 intervals per orbit for Rust shooting.")] = 256,
            tol: Annotated[float, Field(gt=0, description="Convergence tolerance for the Rust periodic shooting residual.")] = 1e-9,
    ) -> str:
        """Find one period of a stable limit cycle by simulation: the period,
        the range of each variable on the cycle, and the CSV of one period. Rust
        computes a phase-fixed periodic orbit and Floquet multipliers from
        model initial conditions, period guess, mesh size and tolerance."""
        return call("limit_cycle", model=model, values=values,
                    parameter_set=parameter_set, transient=transient,
                    variable=variable, period=period, backend=backend, grid=grid, tol=tol)

    @tool
    def phase_response(
            model: ModelArg, values: Values = None,
            parameter_set: ParameterSet = None,
            transient: Annotated[Optional[float], Field(description=(
                "Time to settle on the cycle first (default: total)."))] = None,
            variable: Annotated[Optional[str], Field(description=(
                "Variable whose crossings measure the period."))] = None,
            period: Annotated[Optional[float], Field(description=(
                "The period, if known."))] = None,
    ) -> str:
        """Infinitesimal phase response curves (PRC) of a stable limit cycle,
        from XPPAUT's adjoint: for each variable the extremes, where they
        occur in phase, and whether the curve is type I (advances only) or
        type II (advances and delays). The CSV holds phase, time and one
        column per variable."""
        return call("phase_response", model=model, values=values,
                    parameter_set=parameter_set, transient=transient,
                    variable=variable, period=period)

    @tool
    def asymptotic_phase(
            model: ModelArg,
            point: Annotated[Union[List[float], Dict[str, float]], Field(description=(
                "State in variable order or by name. Omitted variables keep their initial values."))],
            delta: Annotated[float, Field(description="Distance to the cycle at which to stop.")] = 0.02,
            tmax: Annotated[float, Field(description="Maximum approach time in model units.")] = 100.0,
            values: Values = None, parameter_set: ParameterSet = None,
            transient: CycleTransient = None, variable: CycleVariable = None,
            period: CyclePeriod = None,
    ) -> str:
        """Find the phase a point approaches on a stable limit cycle. Returns
        phase in cycles from the first stored point and the approach time."""
        return call("asymptotic_phase", model=model, point=point, delta=delta,
                    tmax=tmax, values=values, parameter_set=parameter_set,
                    transient=transient, variable=variable, period=period)

    @tool
    def isochrons(
            model: ModelArg,
            count: Annotated[int, Field(description="Number of equally spaced phases.")] = 12,
            length: Annotated[float, Field(description="Maximum arc length per side.")] = 1.0,
            max_points: Annotated[int, Field(description="Maximum points per curve.")] = 600,
            max_periods: Annotated[int, Field(description="Backward periods. Zero uses 100.")] = 0,
            offset: Annotated[float, Field(description="Seed radius. Zero uses 1e-4.")] = 0.0,
            spacing: Annotated[float, Field(description="Target point gap. Zero uses length/100.")] = 0.0,
            values: Values = None, parameter_set: ParameterSet = None,
            transient: CycleTransient = None, variable: CycleVariable = None,
            period: CyclePeriod = None,
    ) -> str:
        """Compute planar isochrons of an autonomous stable limit cycle.
        Returns their CSV and the transverse Floquet multiplier. Plot the
        two state columns against each other. NaN rows separate curves."""
        return call("isochrons", model=model, count=count, length=length,
                    max_points=max_points, max_periods=max_periods, offset=offset,
                    spacing=spacing, values=values, parameter_set=parameter_set,
                    transient=transient, variable=variable, period=period)

    @tool
    def phase_model(
            model: ModelArg, coupling: Coupling,
            values: Values = None, parameter_set: ParameterSet = None,
            transient: CycleTransient = None, variable: CycleVariable = None,
            period: CyclePeriod = None,
    ) -> str:
        """Reduce a weakly coupled identical pair to phase dynamics. Returns
        phase locks and stability for positive coupling, with the adjoint and
        interaction functions in a CSV."""
        return call("phase_model", model=model, coupling=coupling, values=values,
                    parameter_set=parameter_set, transient=transient,
                    variable=variable, period=period)

    @tool
    def phase_locks(
            model: ModelArg, coupling: Coupling,
            strength: Annotated[float, Field(description="Signed coefficient multiplying the coupling.")],
            detuning: Annotated[float, Field(description=(
                "Uncoupled frequency of oscillator two minus oscillator one, in cycles per unit time."))] = 0.0,
            values: Values = None, parameter_set: ParameterSet = None,
            transient: CycleTransient = None, variable: CycleVariable = None,
            period: CyclePeriod = None,
    ) -> str:
        """Find the isolated phase locks of a weakly coupled, detuned pair.
        Returns their phase differences in cycles, stability, and the phase drift as a CSV."""
        return call("phase_locks", model=model, coupling=coupling, strength=strength, detuning=detuning,
                    values=values, parameter_set=parameter_set, transient=transient,
                    variable=variable, period=period)

    @tool
    def fit(
            model: ModelArg,
            data: Annotated[str, Field(description=(
                "A text or CSV file of rows without a header: time first, then "
                "the measured columns."))],
            fit_variables: Annotated[List[str], Field(description=(
                "Model variables to match to the data."))],
            fit_parameters: Annotated[List[str], Field(description=(
                "Parameters (and initial conditions) to adjust."))],
            columns: Annotated[Optional[List[int]], Field(description=(
                "Data column of each fit variable, counting time as 1 "
                "(default 2, 3, ...)."))] = None,
            values: Values = None, parameter_set: ParameterSet = None,
            tolerance: Annotated[float, Field(description="0 for XPPAUT's default.")] = 0.0,
            max_iterations: Annotated[int, Field(description="0 for XPPAUT's default.")] = 0,
    ) -> str:
        """Fit parameters and initial conditions to data with XPPAUT's
        Levenberg-Marquardt. Returns the fitted values and the RMS error
        before and after; pass the fitted values in values afterwards."""
        return call("fit", model=model, data=data, fit_variables=fit_variables,
                    fit_parameters=fit_parameters, columns=columns,
                    values=values, parameter_set=parameter_set,
                    tolerance=tolerance, max_iterations=max_iterations)

    @tool
    def estimate_parameters(
            model: ModelArg,
            observations: Annotated[List[_ObservationRecord], Field(
                description="Training records with times and state values, optional initial and sigma.")],
            bounds: Annotated[Dict[str, List[float]], Field(
                description="Fitted parameter names mapped to finite increasing [lower, upper] pairs.")],
            starts: Annotated[List[Dict[str, float]], Field(
                description="Initial guesses with one value for each fitted parameter.")],
            settings: Annotated[Optional[Dict[str, Union[float, str]]], Field(
                description="Forward RK4 options, e.g. dt, nout and total.")] = None,
            held_out: Annotated[Optional[List[_ObservationRecord]], Field(
                description="Independent records evaluated only after choosing the fit.")] = None,
            loss: Annotated[Literal["linear", "huber", "soft_l1"], Field(
                description="Least-squares or robust objective.")] = "linear",
            f_scale: Annotated[float, Field(gt=0, description="Positive standardized loss scale.")] = 1.,
            perturbation: Annotated[float, Field(ge=0, description=(
                "Additional relative Jacobian uncertainty for local diagnostics only."))] = 0.,
            known_noise: Annotated[bool, Field(strict=True, description=(
                "Request local covariance only with independent additive errors of known absolute "
                "standard deviation. Supply sigma for every training state."))] = False,
    ) -> str:
        """Fit a self-contained smooth RK4 model with optional SciPy. Returns
        all starts, local ranks with a storage precision check, validation errors,
        CSV predictions, a portable JSON record and Python replay. A full local
        rank cannot establish uniqueness. Use calibrate for checkpointed fits
        and fit for XPPAUT Levenberg-Marquardt."""
        return call("estimate_parameters", model=model, observations=[r.model_dump() for r in observations],
                    bounds=bounds, starts=starts, settings=settings,
                    held_out=[r.model_dump() for r in (held_out or [])],
                    loss=loss, f_scale=f_scale, perturbation=perturbation, known_noise=known_noise)

    @tool
    def calibrate(
            model: ModelArg,
            observations: Annotated[List[_CalibrationRecord], Field(
                description="Training records with times and state values, optional initial and sigma.")],
            bounds: Annotated[Dict[str, List[StrictFloat]], Field(
                description="Fitted parameter names mapped to finite increasing [lower, upper] pairs.")],
            starts: Annotated[List[Dict[str, StrictFloat]], Field(
                min_length=1, max_length=400, description="One to 400 complete initial guesses.")],
            settings: Annotated[Optional[Dict[str, Union[StrictFloat, str]]], Field(
                description="Forward RK4 options, e.g. dt, nout and total.")] = None,
            held_out: Annotated[Optional[List[_CalibrationRecord]], Field(
                description="Independent records evaluated only after choosing the fit.")] = None,
            loss: Annotated[Literal["linear", "huber", "soft_l1"], Field(
                description="Least-squares or robust objective.")] = "linear",
            f_scale: Annotated[StrictFloat, Field(gt=0, description="Positive standardized loss scale.")] = 1.,
            perturbation: Annotated[StrictFloat, Field(ge=0, description=(
                "Additional relative Jacobian uncertainty for local diagnostics only."))] = 0.,
            known_noise: Annotated[bool, Field(strict=True, description=(
                "Request local covariance only with independent additive errors of known absolute "
                "standard deviation. Supply sigma for every training state."))] = False,
            max_starts: CalibrationBatch = None,
    ) -> str:
        """Use this for bounded SciPy fits that need checkpointing. Saves a
        calibration_study JSON after every optimizer start on a trusted
        smooth RK4 model. Inspect counts before interpreting the result.
        Only a completed assessment returns a selected fit, training and
        held-out errors, local rank, uncertainty if requested and a CSV."""
        return call("calibrate", model=model, observations=[r.model_dump() for r in observations],
                    bounds=bounds, starts=starts, settings=settings,
                    held_out=[r.model_dump() for r in (held_out or [])],
                    loss=loss, f_scale=f_scale, perturbation=perturbation, known_noise=known_noise,
                    max_starts=max_starts)

    @tool
    def calibration_study(
            path: Annotated[str, Field(description="Calibration JSON returned by calibrate.")],
            action: Annotated[Literal["inspect", "compare", "replay", "resume"], Field(description=(
                "Inspect or compare without executing code. Resume and replay run a trusted model."))] = "inspect",
            other: Annotated[Optional[str], Field(description="Second calibration for compare.")] = None,
            max_starts: CalibrationBatch = None,
    ) -> str:
        """Inspect, compare, resume or replay a checkpointed multistart fit.
        Resume keeps prior outcomes and restarts the unfinished optimizer
        start. Only resume accepts max_starts. Replay checks exact agreement.
        Both write a new study and require SciPy."""
        return call("calibration_study", path=path, action=action, other=other, max_starts=max_starts)

    @tool
    def bvp(model: ModelArg, values: Values = None,
            parameter_set: ParameterSet = None, backend: Backend = "c") -> str:
        """Solve the model's boundary-value problem (its bndry statements) by
        XPPAUT's shooting method over [t0, t0+total], from the initial
        conditions as the first guess. Returns the initial conditions that
        solve it and the CSV of the solution."""
        return call("bvp", model=model, values=values, parameter_set=parameter_set, backend=backend)

    # -- control design ------------------------------------------------------------------

    @tool
    def linearize(
            model: ModelArg,
            inputs: Inputs = None, at: At = None,
            values: Values = None, parameter_set: ParameterSet = None,
            backend: Backend = "c",
    ) -> str:
        """Linearise the model at an equilibrium (or at the state in at):
        the matrices A (Jacobian) and B (derivative with respect to each
        input parameter), the eigenvalues, whether they are stable, and the
        controllability matrix with its rank. A controllable pair can have
        its poles placed (place_poles) or an LQR gain designed (lqr)."""
        return call("linearize", model=model, inputs=inputs, at=at,
                    values=values, parameter_set=parameter_set, backend=backend)

    @tool
    def place_poles(
            model: ModelArg,
            inputs: Annotated[List[str], Field(description=(
                "The parameters that act as controls, e.g. ['u']."))],
            poles: Annotated[List[Union[float, List[float]]], Field(description=(
                "The wanted closed-loop poles, one per state: a real number, "
                "or [re, im] for a complex one (give both members of a "
                "conjugate pair), e.g. [-2, [-1, 3], [-1, -3]]."))],
            at: At = None, values: Values = None,
            parameter_set: ParameterSet = None,
    ) -> str:
        """Pole placement: the feedback gain K (inputs x states) so that
        A - B K has the given eigenvalues, with the control law
        u = u0 - K (x - x*). Returns K, the closed-loop eigenvalues, and the
        closed-loop model as .ode text (also saved as a file) in which each
        input is replaced by its control law. Fails with an explanation when
        the pair is not controllable or the poles do not fit."""
        return call("place_poles", model=model, inputs=inputs, poles=poles,
                    at=at, values=values, parameter_set=parameter_set)

    @tool
    def lqr(
            model: ModelArg,
            inputs: Annotated[List[str], Field(description=(
                "The parameters that act as controls, e.g. ['u']."))],
            q: Annotated[Optional[Union[float, List[float], List[List[float]]]],
                         Field(description=(
                "State weight Q: a number (times the identity), one number "
                "per state (diagonal) or a full matrix. Default: identity."))] = None,
            r: Annotated[Optional[Union[float, List[float], List[List[float]]]],
                         Field(description=(
                "Input weight R, in the same forms. Default: identity."))] = None,
            at: At = None, values: Values = None,
            parameter_set: ParameterSet = None,
    ) -> str:
        """Linear-quadratic regulator: the gain K that minimises the integral
        of dx'Q dx + du'R du (for a map, the sum), with the Riccati solution
        P, the closed-loop eigenvalues, and the closed-loop model as .ode text
        (also saved as a file). Larger q makes the states settle faster at
        the cost of larger inputs; larger r does the opposite."""
        return call("lqr", model=model, inputs=inputs, q=q, r=r, at=at,
                    values=values, parameter_set=parameter_set)

    @tool
    def root_locus(
            model: ModelArg,
            start: Annotated[float, Field(description=(
                "First value of the parameter, or of the feedback gain g."))],
            stop: Annotated[float, Field(description="Last value.")],
            parameter: Annotated[Optional[str], Field(description=(
                "A parameter to vary: the eigenvalues of the equilibrium "
                "(followed by Newton's method from the initial conditions) "
                "at each value. Leave out for a feedback gain."))] = None,
            steps: Annotated[int, Field(description="Number of values.")] = 101,
            inputs: Inputs = None,
            K: Annotated[Optional[List[List[float]]], Field(description=(
                "For a feedback locus: the gain matrix (inputs x states), "
                "e.g. the K of place_poles. The poles are those of "
                "A - g B K for g from start to stop."))] = None,
            input: Annotated[Optional[str], Field(description=(
                "Instead of K: the input to drive with the state."))] = None,
            state: Annotated[Optional[str], Field(description=(
                "Instead of K: the state fed back, u = u0 - g (state - x*)."))] = None,
            at: At = None, values: Values = None,
            parameter_set: ParameterSet = None,
    ) -> str:
        """Root locus: how the eigenvalues move as a parameter changes (give
        parameter), or as a feedback gain grows (give inputs with K, or input
        and state). Returns the poles at both ends, the values where a branch
        crosses into or out of the stable region (a Hopf point, say), and the
        CSV of every pole."""
        return call("root_locus", model=model, parameter=parameter, start=start,
                    stop=stop, steps=steps, inputs=inputs, K=K, input=input,
                    state=state, at=at, values=values, parameter_set=parameter_set)

    @tool
    def sensitivity(
            model: ModelArg,
            parameters: Annotated[Optional[List[str]], Field(description=(
                "Parameters to differentiate with respect to (default: all)."))] = None,
            values: Values = None, parameter_set: ParameterSet = None,
    ) -> str:
        """Sensitivity dx/dp of the variables along one run, from the
        variational equations integrated with the model. Returns for each
        parameter and variable the final value, the peak and when it occurs,
        and the CSV of the whole time course. Not available for models with
        tables, delays, maps or noise."""
        return call("sensitivity", model=model, parameters=parameters,
                    values=values, parameter_set=parameter_set)

    # -- plots -------------------------------------------------------------------------

    @tool
    def plot_simulation(
            model: ModelArg,
            y: Annotated[Optional[List[str]], Field(description=(
                "Columns to plot (default: the first two variables)."))] = None,
            x: Annotated[str, Field(description="The x-axis column.")] = "T",
            values: Values = None, parameter_set: ParameterSet = None,
            format: Format = "png", show: Show = True) -> Any:
        """Plot a run: columns against time, or against another column."""
        return picture("plot_simulation", show, model=model, y=y, x=x,
                       values=values, parameter_set=parameter_set, format=format)

    @tool
    def plot_phase_plane(
            model: ModelArg,
            x: Annotated[Optional[str], Field(description="Horizontal variable.")] = None,
            y: Annotated[Optional[str], Field(description="Vertical variable.")] = None,
            values: Values = None, parameter_set: ParameterSet = None,
            xlim: Annotated[Optional[List[float]], Field(description="[min, max].")] = None,
            ylim: Annotated[Optional[List[float]], Field(description="[min, max].")] = None,
            nullclines: bool = True, field: bool = True, trajectory: bool = True,
            format: Format = "png", show: Show = True) -> Any:
        """Phase plane of two variables: the trajectory, XPPAUT's nullclines,
        the direction field, and the nearest equilibrium (filled if stable)
        with the manifolds of a saddle. Other variables keep their initial
        values."""
        return picture("plot_phase_plane", show, model=model, x=x, y=y,
                       values=values, parameter_set=parameter_set, xlim=xlim,
                       ylim=ylim, nullclines=nullclines, field=field,
                       trajectory=trajectory, format=format)

    @tool
    def plot_bifurcation(
            model: ModelArg,
            y: Annotated[Optional[str], Field(description=(
                "A variable (its max and min on orbits), 'norm' or 'period'."))] = None,
            format: Format = "png", show: Show = True) -> Any:
        """Draw the AUTO diagram computed so far for this model, in XPPAUT's
        colours: stable steady states red, unstable black (dashed); stable
        periodic orbits green, unstable blue; special points labelled.
        Two-parameter curves go in a second panel."""
        return picture("plot_bifurcation", show, model=model, y=y, format=format)

    @tool
    def plot_table(
            csv_file: Annotated[str, Field(description=(
                "A CSV file with a header line, such as one this server wrote."))],
            x: Annotated[Optional[str], Field(description="x column (default: the first).")] = None,
            y: Annotated[Optional[List[str]], Field(description="y columns (default: the second).")] = None,
            logy: bool = False,
            title: Optional[str] = None,
            format: Format = "png", show: Show = True) -> Any:
        """Plot columns of a CSV file: a sweep, a spectrum (logy), a PRC."""
        return picture("plot_table", show, csv_file=csv_file, x=x, y=y,
                       logy=logy, title=title, format=format)

    # -- resources ---------------------------------------------------------------------

    def _doc(name: str, title: str) -> str:
        p = doc_path(name)
        if p is None:
            return (f"{title} is not installed with this copy of xpplab. See "
                    f"https://github.com/CesarPerdomoDiaz/xpplab/blob/main/"
                    f"docs/manual/{name}")
        return p.read_text(encoding="utf-8")

    @server.resource("xpplab://docs/ode-format", name="ode-format",
                     title="The .ode file format",
                     description="How to write an XPPAUT model file: equations, "
                                 "parameters, options, expressions.",
                     mime_type="text/markdown")
    def ode_format() -> str:
        return _doc("odefile.md", "The .ode reference")

    @server.resource("xpplab://docs/auto", name="auto-guide",
                     title="Bifurcation analysis with AUTO",
                     description="Special points, the numerical settings, and "
                                 "what to do when AUTO fails.",
                     mime_type="text/markdown")
    def auto_guide() -> str:
        return _doc("auto.md", "The AUTO guide")

    @server.resource("xpplab://examples", name="examples",
                     title="Example models",
                     description="The example .ode files, one line each.",
                     mime_type="text/markdown")
    def examples() -> str:
        ex = examples_dir()
        if ex is None:
            return "No example folder found; set XPPLAB_EXAMPLES."
        lines = [f"# Example models ({ex})", "",
                 "Pass a name as `model` to any tool; read one with "
                 "xpplab://examples/<name>.", ""]
        for name, p in sorted(_example_paths().items(), key=lambda item: item[0].lower()):
            about = describe_file(p)
            lines.append(f"- {name}" + (f": {about}" if about else ""))
        return "\n".join(lines) + "\n"

    @server.resource("xpplab://examples/classics/{name}", name="classic-model",
                     title="A classic model",
                     description="The text of one supplied classic .ode file.",
                     mime_type="text/plain")
    def classic_model(name: str) -> str:
        path = _example_paths().get("classics/" + name)
        if path is None:
            raise ValueError(f"no classic example named {name!r}")
        return path.read_text(encoding="utf-8")

    @server.resource("xpplab://examples/{name}", name="example-model",
                     title="An example model",
                     description="The text of one example .ode file.",
                     mime_type="text/plain")
    def example_model(name: str) -> str:
        ex = examples_dir()
        p = (ex / name) if ex else None
        if p is None or p.parent != ex or not p.is_file():
            raise ValueError(f"no example named {name!r}")
        return p.read_text(encoding="latin-1")

    # -- prompt ------------------------------------------------------------------------

    @server.prompt(name="explore_model",
                   description="Analyse a model: simulate it, find its "
                               "equilibria and bifurcations, and explain them.")
    def explore_model(model: str, parameter: str = "") -> str:
        target = f" in {parameter}" if parameter else ""
        return (
            f"Analyse the XPPAUT model {model} with the xpplab tools.\n"
            f"1. check_model, then describe_model.\n"
            f"2. simulate it and say what it does (steady state, oscillation, ...).\n"
            f"3. equilibria: where are they, and are they stable?\n"
            f"4. continuation of the steady states{target} (choose parmin/parmax "
            f"around the interesting range); then from each Hopf point, "
            f"continuation with action='periodic'.\n"
            f"5. plot_bifurcation, and check the stable branches with sweep.\n"
            f"6. Explain the dynamics in plain words, and give the python "
            f"snippets so that the analysis can be repeated.")

    return server


def _protect_stdio() -> None:
    """Serve MCP from private copies of stdin and stdout, and point file
    descriptors 0 and 1 elsewhere. XPPAUT's C code prints with printf; if
    anything reached the real stdout it would corrupt the protocol."""
    try:
        sys.stdout.flush()
        wire_out = os.dup(1)
        wire_in = os.dup(0)
    except (OSError, ValueError, AttributeError):
        return
    try:
        os.dup2(2, 1)
    except OSError:
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, 1)
        os.close(null)
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    os.close(null)
    sys.stdout = io.TextIOWrapper(os.fdopen(wire_out, "wb"), encoding="utf-8",
                                  line_buffering=True)
    sys.stdin = io.TextIOWrapper(os.fdopen(wire_in, "rb"), encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m xpplab.mcp",
        description="XPP Lab's MCP server, over stdio: XPPAUT simulations "
                    "and AUTO continuation for coding agents.")
    ap.add_argument("--workdir", help="folder for CSV files, figures and "
                    "inline models (default: $XPPLAB_WORKDIR, else "
                    "./xpplab-out)")
    ap.add_argument("--version", action="version",
                    version=f"xpplab {__version__}")
    args = ap.parse_args(argv)
    session = Session(workdir=args.workdir)
    server = create_server(session)
    _protect_stdio()
    try:
        server.run("stdio")
    finally:
        session.close()
    return 0
