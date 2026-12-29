"""Experimental Rust backend. Each transaction executes the versioned native CLI."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import threading

import numpy as np

from . import _engine as E
from ._rust_phase import RustPhaseMixin
from ._rust_session import RustSessionMixin
from ._rust_studies import RustStudiesMixin
from .model import Equilibrium, Trajectory, _NamedValues


class RustEquilibrium(Equilibrium):
    """Local Newton result, including the Rust Jacobian and convergence evidence."""

    def __init__(self, names, data):
        ev = np.asarray(data["eigenvalues"], dtype=float)
        super().__init__(dict(zip(names, data["state"])), ev[:, 0] + 1j * ev[:, 1])
        self.jacobian = np.asarray(data["jacobian"], dtype=float)
        self.residual = data["residual"]
        self.iterations = data["iterations"]
        self.stability = data["stability"]
        self.backend = data["backend"]
        self.transport = data["transport"]
        self.source_sha256 = data["source_sha256"]
        self.dependencies = dict(data["dependencies"])

    @property
    def stable(self):
        return None if self.stability == "nonhyperbolic_or_unresolved" else self.stability == "stable"

    @property
    def kind(self):
        return self.stability if self.stable is None else super().kind


def _executable(explicit):
    name = "xpplab-rs.exe" if os.name == "nt" else "xpplab-rs"
    override = explicit if explicit is not None else os.environ.get("XPPLAB_RUST_CLI")
    candidate = Path(override) if override else Path(__file__).with_name("_bin") / name
    if not candidate.is_file():
        raise E.EngineError(f"Rust executable missing at {candidate}. Install the experimental wheel "
                            "or set XPPLAB_RUST_CLI to the built xpplab-rs executable.", E.ERR_LOAD)
    return candidate.resolve()


_STRUCTURED_SCIENCE = frozenset({
    "switch-equilibrium",
    "spectrum", "phase-response", "phase-interaction", "phase-drift", "phase-amplitude", "isochrons", "hopf", "hopf-orbit",
    "bvp", "study", "statistics", "convergence", "phase-amplitude", "isochrons",
    "section", "mimo", "periodic-multiple", "periodic-collocation", "periodic-double", "periodic-restart", "mesh-branch",
})


def _numbers(values):
    return ",".join(repr(_finite(v)) for v in values)


def _matrix(values):
    return ";".join(_numbers(row) for row in values)


def _grid(period, grid, tol):
    return ["--period", repr(_finite(period)), "--grid", str(grid), "--tol", repr(_finite(tol))]


def _finite(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"expected a finite value, got {value!r}")
    return number


def _diagnostic(stderr):
    for line in reversed(stderr.decode("utf-8", "replace").splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    return {}


class RustModel(RustPhaseMixin, RustSessionMixin, RustStudiesMixin):
    """Owned snapshot of a deterministic XPPAUT source for the Rust backend.

    Set values through parameters, ics or set(). run() returns the package's
    usual Trajectory with binary64 columns. A stopped run raises EngineError
    with diagnostics and any complete observations in its trajectory attribute.
    """

    backend = "rust"
    _methods = {"rungekutta": "rk4", "rk4": "rk4", "runge-kutta": "rk4",
                "euler": "euler", "modeuler": "modeuler", "modified-euler": "modeuler",
                "q": "qualrk", "qualrk4": "qualrk", "qualrk": "qualrk", "volterra": "volterra",
                "discrete": "discrete", "map": "discrete", "bs32": "bs32", "dopri5": "dopri5"}
    _fields = ("total", "dt", "t0", "nout", "trans", "bound", "maxstor")

    def __init__(self, path, *, transport=None, rust_library=None, rust_executable=None, resources=None, resource_dir=None, evaluator="stack"):
        self.path = Path(path).resolve()
        with self.path.open("rb") as stream:
            source = stream.read(65537)
        if len(source) > 65536:
            raise E.EngineError("Rust source exceeds 64 KiB", E.ERR_LOAD)
        self._start(source, transport, rust_library, rust_executable, resources, resource_dir, evaluator=evaluator)

    @classmethod
    def from_text(cls, text, name="model.ode", *, transport=None, rust_library=None, rust_executable=None,
                  resources=None, resource_dir=None, evaluator="stack"):
        if not name or Path(name).name != name or name in (".", ".."):
            raise ValueError("the model name must be a file name")
        raw = text.encode("utf-8")
        if len(raw) > 65536:
            raise E.EngineError("Rust source exceeds 64 KiB", E.ERR_LOAD)
        self = cls.__new__(cls)
        self.path = Path(name)
        self._start(raw, transport, rust_library, rust_executable, resources, resource_dir, evaluator=evaluator)
        self.path = self._source
        return self

    def _start(self, source, transport, library, executable, resources, resource_dir, compiled=None, evaluator="stack"):
        if evaluator not in {"stack", "register"}:
            raise ValueError("evaluator must be stack or register")
        self.evaluator = evaluator
        self.transport = transport if transport is not None else ("cli" if executable else "native")
        if self.transport not in ("native", "cli"):
            raise ValueError("Rust transport must be 'native' or 'cli'")
        if (library and self.transport != "native") or (executable and self.transport != "cli"):
            raise ValueError("the supplied Rust binary conflicts with the selected transport")
        self._native = None
        if self.transport == "cli":
            if resources is not None or resource_dir is not None:
                raise ValueError("Explicit resource snapshots require native Rust transport")
            self._exe = _executable(executable)
        self._lock = threading.RLock()
        self._request_lock = threading.Lock()
        self._cancel = None
        self._closed = False
        self._folder = tempfile.TemporaryDirectory(prefix="xpplab-rust-")
        self._source = Path(self._folder.name) / "source" / self.path.name
        self.source_sha256 = hashlib.sha256(source).hexdigest()
        self._last = None
        try:
            self._source.parent.mkdir()
            self._source.write_bytes(source)
            if self.transport == "native":
                from ._rust_native import Native
                self._native = compiled.retain() if compiled is not None else Native(source, library, resources, resource_dir, evaluator)
                info = self._native.info
            else:
                info = self._json("inspect", [], E.ERR_LOAD)
            if info.get("protocol_version") != 2:
                raise E.EngineError("Rust backend requires xpplab-rs protocol version 2", E.ERR_LOAD)
            if info.get("source_fingerprint") != self.source_sha256:
                raise E.EngineError("Rust model fingerprint differs from its source", E.ERR_LOAD)
            self.variables = [n.upper() for n in info["states"]]
            self.columns = ["T", *self.variables, *(n.upper() for n in info["auxiliaries"])]
            self._parameters = dict(zip(info["parameters"], info["parameter_values"]))
            self._initial = dict(zip(self.variables, info["initial"]))
            self._settings = {key: info[key.lower()] for key in map(str.upper, self._fields)}
            for name in ("atol", "rtol", "tol", "dtmin"):
                if name in info:
                    self._settings[name.upper()] = info[name]
            self._settings["METH"] = info["method"]
            if "seed" in info:
                self._settings["SEED"] = info["seed"]
            self.dynamics = info.get("dynamics", "ordinary")
            self.dependencies = dict(info.get("dependencies", {}))
            self._refreshes_tables = bool(info.get("refreshes_parameter_tables"))
            self._overridden = set()
            self.interactive_sets = dict(info.get("interactive_sets", {}))
            self.interactive_notes = tuple(info.get("interactive_notes", ()))
            self._sets = info.get("sets", {})
            self.sets = list(self._sets)
            self.load_log = ""
        except BaseException:
            if self._native is not None:
                self._native.close()
            self._folder.cleanup()
            raise

    def fork(self):
        """Create an independent experiment with the same overrides and compiled native model."""
        with self._lock:
            self._require_open()
            child = type(self).__new__(type(self))
            child.path = self.path
            child._start(self._source.read_bytes(), self.transport, None,
                         getattr(self, "_exe", None), None, None, self._native, self.evaluator)
            if self.path == self._source:
                child.path = child._source
            child._parameters = self._parameters.copy()
            child._initial = self._initial.copy()
            child._settings = self._settings.copy()
            child._overridden = self._overridden.copy()
            return child

    @property
    def name(self):
        return self.path.name

    @property
    def parameters(self):
        return _NamedValues(self, list(self._parameters), "parameter")

    @property
    def initial_conditions(self):
        return _NamedValues(self, self.variables, "variable")

    ics = initial_conditions

    @property
    def options(self):
        with self._lock:
            self._require_open()
            return self._settings.copy()

    def _require_open(self):
        if self._closed:
            raise E.EngineError("Rust model is closed", E.ERR_STATE)

    def _json(self, command, args, code):
        structured = command in _STRUCTURED_SCIENCE
        periodic = structured or command in ("periodic", "periodic-branch")
        if self._native is not None:
            handle = self._native.prepare()
            try:
                operations = {"rhs": 1, "equilibrium": 3, "linearize": 4, "branch-report": 5,
                              "jacobian": 6, "periodic": 7, "periodic-branch": 8}
                if periodic:
                    with self._request_lock:
                        self._cancel = handle
                if structured:
                    info = self._native.call(handle, 9, ["--analysis", command, *args], code)
                else:
                    info = self._native.call(handle, operations[command], args, code)
                if command == "rhs":
                    info["rhs"] = self._native.array(handle, 1, (len(self.variables),))
                return info
            finally:
                with self._request_lock:
                    if periodic:
                        self._cancel = None
                    self._native.lib.xpr_release(handle)
        if self.evaluator == "register" and (structured or command == "rhs"):
            args = [*args, "--evaluator", self.evaluator]
        cancel = Path(self._folder.name) / "periodic.cancel"
        if periodic:
            with self._request_lock:
                self._cancel = cancel
            args = [*args, "--cancel-file", cancel]
        try:
            result = subprocess.run([self._exe, command, self._source, *args], capture_output=True,
                                    timeout=60 if periodic else 30, check=False)
        finally:
            if periodic:
                with self._request_lock:
                    self._cancel = None
                    cancel.unlink(missing_ok=True)
        if result.returncode and structured and result.stdout:
            partial = json.loads(result.stdout)
            if partial.get("backend") == "rust" and partial.get("source_sha256") == self.source_sha256 and partial.get("termination") not in {None, "completed"}:
                return partial
        if result.returncode:
            diagnostic = _diagnostic(result.stderr)
            raise E.EngineError(diagnostic.get("error") or result.stderr.decode("utf-8", "replace"), code)
        return json.loads(result.stdout)

    def _lookup(self, name):
        for collection in (self._parameters, self._initial, self._settings):
            for key in collection:
                if key.casefold() == name.strip().casefold():
                    return collection, key
        if name.strip().lower() == "method":
            return self._settings, "METH"
        raise E.EngineError(f"unknown Rust parameter, variable or option {name!r}", E.ERR_NAME)

    def get(self, name):
        with self._lock:
            self._require_open()
            collection, key = self._lookup(name)
            return collection[key]

    def set(self, **values):
        with self._lock:
            self._require_open()
            updates = []
            parameters = self._parameters.copy()
            for name, value in values.items():
                collection, key = self._lookup(name)
                if collection is self._settings and key == "METH":
                    method = self._methods.get(str(value).lower())
                    if method is None:
                        raise E.EngineError(f"unsupported Rust method {value!r}", E.ERR_RANGE)
                    value = method
                else:
                    value = _finite(value)
                    if collection is self._settings and key in ("MAXSTOR", "NOUT", "SEED"):
                        if not value.is_integer() or value < 1:
                            raise ValueError(f"{key} must be a positive integer")
                        value = int(value)
                updates.append((collection, key, value))
                if collection is self._parameters:
                    parameters[key] = value
            if self._refreshes_tables and any(collection is self._parameters for collection, _, _ in updates):
                args = [v for k, val in parameters.items() for v in ("--param", f"{k}={val!r}")]
                if self._native:
                    configured = self._native.configured(args)
                    previous, self._native = self._native, configured
                    previous.close()
                else:
                    self._json("configure", args, E.ERR_RANGE)
            for collection, key, value in updates:
                collection[key] = value
                if collection is self._settings:
                    self._overridden.add(key)
        return self

    def apply_set(self, name):
        key = next((k for k in self._sets if k.casefold() == name.casefold()), None)
        if key is None:
            raise E.EngineError(f"Unknown Rust parameter set {name!r}", E.ERR_NAME)
        return self.set(**self._sets[key])

    def _args(self, initial):
        args = []
        # Active parameter tables are already sampled on this immutable native handle.
        parameters = {} if self._native and self._refreshes_tables else self._parameters
        for flag, values in [("--param", parameters), ("--initial", initial)]:
            for name, value in values.items():
                args.extend([flag, f"{name}={value!r}"])
        return args

    def rhs(self, state=None, t=0.0):
        with self._lock:
            self._require_open()
            initial = self._initial.copy()
            if isinstance(state, dict):
                for name, value in state.items():
                    key = name.strip().upper()
                    if key not in initial:
                        raise KeyError(name)
                    initial[key] = _finite(value)
            elif state is not None:
                array = np.asarray(state, dtype=float).ravel()
                if len(array) != len(initial):
                    raise ValueError(f"expected {len(initial)} state values")
                initial.update(zip(self.variables, map(_finite, array)))
            data = self._json("rhs", ["--time", repr(_finite(t)), *self._args(initial)], E.ERR_NUMERIC)
            return np.asarray(data["rhs"], dtype=np.float64)

    def equilibrium(self, guess=None, *, set_initial=False, tol=1e-10):
        """Find one local equilibrium of a supported autonomous continuous model."""
        with self._lock:
            data = self._science("equilibrium", ["--tol", repr(_finite(tol))], guess)
            eq = RustEquilibrium(self.variables, data)
            if set_initial:
                self._initial.update(eq.values)
            return eq

    def _science(self, command, options, at=None):
        with self._lock:
            self._require_open()
            initial = self._initial.copy()
            for name, value in (at or {}).items():
                key = name.strip().upper()
                if key not in initial:
                    raise KeyError(name)
                initial[key] = _finite(value)
            controls = {"DT": "--dt"} if command == "spectrum" else {}
            if command in {"study", "statistics", "convergence", "section"}:
                controls = {"METH": "--method", "BOUND": "--bound", "T0": "--t0", "DT": "--dt"}
                if command == "section":
                    controls.update(NOUT="--nout", TRANS="--trans", TOTAL="--total")
            flags = set(options[::2])
            for setting, flag in controls.items():
                if setting in self._overridden and flag not in flags:
                    options = [*options, flag, str(self._settings[setting])]
            report = self._json(command, [*options, *self._args(initial)], E.ERR_NUMERIC)
            if (report.get("source_sha256") != self.source_sha256 or report.get("backend") != "rust"
                    or report.get("dependencies") != self.dependencies):
                raise E.EngineError("Rust analysis has inconsistent backend, source or dependency provenance", E.ERR_STATE)
            report["transport"] = self.transport
            return report

    def bdf_report(self, times, *, linear_solver="dense", rtol=1e-6, atol=1e-9,
                   max_steps=100_000, deadline_ms=None, executable=None):
        """Integrate from the first physical time on an explicit increasing grid.

        The report retains state and auxiliary values at each fully completed
        observation on a deadline, cancellation, step limit or numerical failure.
        Calling cancel() from another thread requests the
        same cooperative stop and returns a report with status 'cancelled'.
        Select the separate executable by path or with XPPLAB_BDF.
        """
        from itertools import islice

        with self._lock:
            self._require_open()
            if self.dependencies:
                raise E.EngineError("The optional BDF program requires self-contained source", E.ERR_LOAD)
            if linear_solver not in ("dense", "sparse"):
                raise ValueError("linear_solver must be dense or sparse")
            grid = [_finite(t) for t in islice(iter(times), 65_537)]
            if (not 2 <= len(grid) <= 65_536 or grid[-1] - grid[0] > 10000
                    or any(b <= a for a, b in zip(grid, grid[1:]))):
                raise ValueError("use 2 to 65536 strictly increasing physical times spanning at most 10000")
            if len(grid) * len(self.columns) > 1_000_000:
                raise ValueError("BDF grid exceeds one million time, state and auxiliary values")
            rtol, atol = _finite(rtol), _finite(atol)
            if (min(rtol, atol) <= 0 or type(max_steps) is not int or not 1 <= max_steps <= 100_000
                    or (deadline_ms is not None and (type(deadline_ms) is not int or not 0 <= deadline_ms < 2**64))):
                raise ValueError("BDF requires positive tolerances, a 1..100000 step budget and unsigned deadline_ms")
            exe = executable if executable is not None else os.environ.get("XPPLAB_BDF")
            if not exe or not Path(exe).is_file():
                raise E.EngineError("Set executable= or XPPLAB_BDF to the extracted xpplab-bdf binary", E.ERR_LOAD)
            cancel = Path(self._folder.name) / "bdf.cancel"
            grid_operand = ",".join(map(repr, grid)) if len(grid) <= 256 else "@stdin"
            command = [Path(exe).resolve(), linear_solver, self._source, repr(rtol), repr(atol),
                       grid_operand, str(max_steps)]
            if deadline_ms is not None:
                command.append(str(deadline_ms))
            command.extend(["--cancel-file", cancel, "--overrides-stdin"])
            config = {group: [(name, repr(value)) for name, value in values.items()]
                      for group, values in (("parameters", self._parameters), ("initial", self._initial))}
            if grid_operand == "@stdin":
                config["times"] = list(map(repr, grid))
            data = json.dumps(config).encode("utf-8")
            with self._request_lock:
                self._cancel = cancel
            try:
                proc = subprocess.run(command, input=data, capture_output=True, check=False)
            except OSError as exc:
                raise E.EngineError(f"Could not start the BDF executable: {exc}", E.ERR_LOAD) from exc
            finally:
                with self._request_lock:
                    self._cancel = None
                    cancel.unlink(missing_ok=True)
            if proc.returncode not in (0, 3):
                raise E.EngineError(proc.stderr.decode("utf-8", "replace").strip() or "BDF startup failed", E.ERR_RANGE)
            report = json.loads(proc.stdout)
            completed = report.get("status") == "completed"
            rows = report["states"]
            aux_names = self.columns[1 + len(self.variables):]
            aux_rows = report.get("auxiliary_values")
            if (report.get("protocol_version") != 1 or report.get("backend") != "rust-diffsol-bdf"
                    or report.get("method") != "bdf" or report.get("model_sha256") != self.source_sha256
                    or report.get("linear_solver") != {"sparse":"faer-sparse-lu", "dense":"nalgebra-dense-lu"}[linear_solver]
                    or report.get("requested_times") != grid or report["time"] != grid[:len(rows)]
                    or report.get("relative_tolerance") != rtol or report.get("absolute_tolerance") != atol
                    or report.get("max_steps") != max_steps or report.get("deadline_ms") != deadline_ms
                    or report.get("status") not in {"completed","deadline","cancelled","step_limit","model_failure","solver_failure"}
                    or len(rows) > len(grid) or (not rows and report["status"] != "model_failure")
                    or completed != (proc.returncode == 0)
                    or (completed and len(rows) != len(grid))
                    or [n.upper() for n in report["columns"]] != self.variables
                    or report["initial_values"] != list(self._initial.values())
                    or report["parameter_names"] != list(self._parameters)
                    or report["parameter_values"] != list(self._parameters.values())
                    or report.get("time_origin", grid[0]) != grid[0]
                    or report.get("requested_endpoint", grid[-1]) != grid[-1]
                    or [n.upper() for n in report.get("auxiliary_columns", [])] != aux_names
                    or (aux_rows is None and (aux_names or "auxiliary_columns" in report))
                    or (aux_rows is not None and (len(aux_rows) != len(rows)
                        or any(len(row) != len(aux_names) for row in aux_rows) or not np.isfinite(aux_rows).all()))
                    or any(len(row) != len(self.variables) for row in rows) or not np.isfinite(rows).all()):
                raise E.EngineError("Inconsistent BDF source, configuration, status or observation prefix", E.ERR_STATE)
            report.update(transport="subprocess", source_sha256=self.source_sha256, dependencies={})
            return report

    def linearization_report(self, input, output=None, *, at=None):
        """Return the native single-input control matrices and resolved modal diagnostics."""
        options = ["--input", input]
        if output is not None:
            options += ["--output", output]
        return self._science("linearize", options, at)

    def branch_report(self, parameter, ds, steps, *, tangent=None, tol=1e-10):
        """Trace a bounded equilibrium branch from the current state and parameters."""
        options = ["--vary", parameter, "--ds", repr(_finite(ds)), "--steps", str(steps),
                   "--tol", repr(_finite(tol))]
        if tangent is not None:
            options += ["--tangent", ",".join(repr(_finite(v)) for v in tangent)]
        return self._science("branch-report", options)

    def periodic_orbit(self, period, *, at=None, grid=256, tol=1e-9):
        """Correct a nonstationary orbit guess by phase-fixed single shooting.

        The ordered samples span one period. Multipliers are real/imaginary
        pairs, including the autonomous neutral multiplier identified by index.
        """
        return self._science("periodic", ["--period", repr(_finite(period)), "--grid", str(grid),
                                          "--tol", repr(_finite(tol))], at)

    def periodic_branch(self, parameter, period, ds, points, *, at=None, grid=256, tol=1e-9):
        """Continue a periodic orbit in one parameter using pseudo-arclength.

        The first point counts toward the requested length. Inspect termination
        and message before interpreting a partial branch or a fold bracket.
        """
        return self._science("periodic-branch", [
            "--vary", parameter, "--period", repr(_finite(period)), "--ds", repr(_finite(ds)),
            "--steps", str(points), "--grid", str(grid), "--tol", repr(_finite(tol))], at)

    def scientific_report(self, operation, options, *, at=None):
        """Replay the named scientific operation using its exact serialized option values."""
        if operation not in _STRUCTURED_SCIENCE:
            raise ValueError(f"Unknown Rust scientific operation {operation!r}")
        arguments = []
        for name, value in options.items():
            if not isinstance(name, str) or not name.startswith("--") or "\0" in str(value) or "\0" in name:
                raise ValueError("Invalid scientific option")
            arguments.extend([name, str(value)])
        return self._science(operation, arguments, at)

    def lyapunov_spectrum(self, duration, interval=1, *, dt=None, transient=0, at=None):
        """Measure the finite-time Lyapunov spectrum by tangent integration and QR."""
        options = ["--duration", repr(_finite(duration)), "--interval", repr(_finite(interval)),
                   "--transient", repr(_finite(transient))]
        if dt is not None:
            options += ["--dt", repr(_finite(dt))]
        return self._science("spectrum", options, at)

    def phase_response(self, period, *, grid=256, tol=1e-9, at=None):
        """Compute the phase-fixed orbit and its normalized discrete adjoint."""
        return self._science("phase-response", _grid(period, grid, tol), at)

    def phase_interaction(self, period, matrix, *, grid=256, tol=1e-9, lags=64,
                          strength=1.0, detuning=0.0, at=None):
        """Average a diffusive coupling matrix and classify relative-phase locks."""
        return self._science("phase-interaction", [*_grid(period, grid, tol), "--matrix",
                             _matrix(matrix), "--lags", str(lags), "--strength",
                             repr(_finite(strength)), "--detuning", repr(_finite(detuning))], at)

    def phase_drift(self, h_odd, period, *, strength=1.0, detuning=0.0, initial=0.0, times=()):
        """Resolve locks of a sampled odd interaction and optionally integrate its drift in cycles."""
        options = ["--odd", _numbers(h_odd), "--period", repr(_finite(period)), "--strength",
                   repr(_finite(strength)), "--detuning", repr(_finite(detuning)), "--phase",
                   repr(_finite(initial))]
        times = _numbers(times)
        if times:
            options.extend(["--times", times])
        return self._science("phase-drift", options)

    def hopf_criticality(self, parameter, *, at=None):
        """Return the first Lyapunov coefficient and crossing diagnostics at an equilibrium."""
        return self._science("hopf", ["--vary", parameter], at)

    def hopf_orbit(self, parameter, amplitude, *, grid=256, tol=1e-9, at=None):
        """Initialize a periodic orbit from a resolved simple Hopf point."""
        return self._science("hopf-orbit", ["--vary", parameter, "--amplitude", repr(_finite(amplitude)),
                             "--grid", str(grid), "--tol", repr(_finite(tol))], at)

    def poincare_section(self, axis, level=0, *, direction="rising", dt=None, total=None, at=None):
        """Return linearly interpolated crossings of the stored observation grid."""
        options = ["--axis", axis, "--level", repr(_finite(level)), "--direction", direction]
        for key, value in (("--dt", dt), ("--total", total)):
            if value is not None:
                options.extend([key, repr(_finite(value))])
        return self._science("section", options, at)

    def mimo_response(self, inputs, outputs, *, omega=(), at=None):
        """Linearize at the current operating point and sample the complex transfer matrix."""
        options = ["--inputs", ",".join(inputs), "--outputs", ",".join(outputs)]
        omega = _numbers(omega)
        if omega:
            options.extend(["--omega", omega])
        return self._science("mimo", options, at)

    def switch_period_doubling(self, parameter, period, amplitude, *, at=None, grid=512, tol=1e-9,
                               verify_radius=None):
        """Correct a doubled orbit near a proposed flip of an autonomous cycle.

        The model parameter must already be at the crossing. Supply the
        parent period and an initial state on that orbit. The default uses
        one grid and a projected displacement constraint.

        A positive verify_radius also checks the parent at parameter offsets
        ±radius and ±radius/2 on two grids. It corrects daughters at
        amplitude, amplitude/2 and amplitude/4 and compares the parameter
        shifts, waveforms and Floquet modes. Use a grid divisible by four,
        128 to 8192 steps, and amplitude above 256 times tol.

        Only a completed verification supplies an orbit. Inspect termination,
        stage, message and verification for unresolved probes. The family
        describes local scaling of the flip mode. Check stability separately.
        """
        options = [*_grid(period, grid, tol), "--vary", parameter,
                   "--amplitude", repr(_finite(amplitude))]
        if verify_radius is not None:
            options.extend(["--verify-radius", repr(_finite(verify_radius))])
        return self._science("periodic-double", options, at)

    def periodic_multiple(self, period, *, segments=4, nodes=None, grid=256, tol=1e-9,
                          iterations=12, at=None):
        """Match independent shooting nodes with a block-cyclic Newton correction."""
        options = [*_grid(period, grid, tol), "--segments", str(segments), "--iterations", str(iterations)]
        if nodes is not None:
            options.extend(["--nodes", _matrix(nodes)])
        return self._science("periodic-multiple", options, at)

    def periodic_collocation(self, period, *, segments=16, refinements=1, redistributions=0, nodes=None,
                             grid=256, tol=1e-9, iterations=12, at=None):
        """Correct a uniform seed, then optionally redistribute nodes up to four times.

        Refinements double the mesh before the fixed-size redistribution passes.
        Read normalized_edges for node locations and orbit.times for the actual
        integration times. The initial nodes always use the uniform grid.
        """
        options = [*_grid(period, grid, tol), "--segments", str(segments), "--iterations",
                   str(iterations), "--refinements", str(refinements),
                   "--redistributions", str(redistributions)]
        if nodes is not None:
            options.extend(["--nodes", _matrix(nodes)])
        return self._science("periodic-collocation", options, at)

    def jacobian_report(self, at=None, *, time=None):
        """Evaluate automatic and independently differenced derivatives in physical coordinates."""
        options = [] if time is None else ["--time", repr(_finite(time))]
        return self._science("jacobian", options, at)

    def run(self, *, storage=None, event_mode=None, **values):
        if event_mode is not None and event_mode not in ("refined", "xppaut8"):
            raise ValueError("event_mode must be refined or xppaut8")
        if storage is not None and storage not in ("bounded", "grow"):
            raise ValueError("storage must be bounded or grow")
        with self._lock:
            self._require_open()
            options = {}
            for name, value in values.items():
                collection, key = self._lookup(name)
                if collection is self._settings:
                    options[key] = value
            if storage == "grow" and ("MAXSTOR" in options or "MAXSTOR" in self._overridden):
                raise ValueError("growing storage cannot be combined with explicit maxstor")
            method = self._methods.get(str(options.get("METH", self._settings["METH"])).lower())
            if options.keys() & {"RTOL", "ATOL"} and method not in ("bs32", "dopri5"):
                raise ValueError("Rust tolerance overrides require bs32 or dopri5")
            if options.keys() & {"TOL", "DTMIN"} and method != "qualrk":
                raise ValueError("Rust TOL and DTMIN overrides require qualrk")
            self.set(**values)
            args = self._args(self._initial)
            if self.transport == "cli" and self.evaluator == "register":
                args.extend(["--evaluator", self.evaluator])
            if event_mode is not None:
                args += ["--event-mode", event_mode]
            if storage is not None:
                args += ["--storage", storage]
            for key in sorted(self._overridden):
                if key in ("ATOL", "RTOL") and self._settings["METH"] not in ("bs32", "dopri5"):
                    continue
                if key in ("TOL", "DTMIN") and self._settings["METH"] != "qualrk":
                    continue
                args.extend(["--method" if key == "METH" else "--" + key.lower(), str(self._settings[key])])
            cancel = self._native.prepare() if self._native else Path(self._folder.name) / "cancel"
            with self._request_lock:
                self._cancel = cancel
            try:
                if self._native is not None:
                    diag = self._native.call(cancel, 2, args, E.ERR_RANGE)
                    rows = diag["rows"]
                    n = len(self.variables)
                    time = self._native.array(cancel, 1, (rows,))
                    states = self._native.array(cancel, 2, (rows, n))
                    aux = self._native.array(cancel, 3, (rows, len(self.columns)-1-n))
                    data = dict(zip(self.columns, (time, *states.T, *aux.T)))
                else:
                    diag, data = self._run_cli(args, cancel)
                if (diag.get("protocol_version"), diag.get("executed_backend"), diag.get("source_fingerprint")) != (
                        2, "rust", self.source_sha256):
                    raise E.EngineError("Unexpected Rust result protocol, backend or source", E.ERR_STATE)
            finally:
                with self._request_lock:
                    self._cancel = None
                    if self._native is not None:
                        self._native.lib.xpr_release(cancel)
                    else:
                        cancel.unlink(missing_ok=True)
            diag["event"] = diag.get("event") or 0
            diag.setdefault("message", None)
            diag.update(source_sha256=self.source_sha256, transport=self.transport)
            sol = Trajectory(data, diagnostics=diag)
            sol.params = self._parameters.copy()
            self._last = sol
            if diag["status"] not in ("completed", "event"):
                err = E.EngineError(diag["message"] or f"Rust integration stopped: {diag['status']}",
                                    E.ERR_BOUND if diag["status"] == "bound" else E.ERR_NUMERIC)
                err.diagnostics = diag
                err.trajectory = sol
                raise err
            return sol

    def _run_cli(self, args, cancel):
        with tempfile.TemporaryFile("w+b", dir=self._folder.name) as csv:
            result = subprocess.run([self._exe, "run", self._source, *args, "--cancel-file", cancel],
                                    stdout=csv, stderr=subprocess.PIPE, check=False)
            diag = _diagnostic(result.stderr)
            if "status" not in diag:
                raise E.EngineError(diag.get("error") or result.stderr.decode("utf-8", "replace")
                                    or "Rust CLI returned no numerical outcome", E.ERR_RANGE)
            csv.seek(0)
            header = csv.readline().decode("utf-8").strip().upper().split(",")
            if header != ["TIME", *self.columns[1:]]:
                raise E.EngineError("Rust trajectory columns differ from the model", E.ERR_STATE)
            rows = int(diag["rows"])
            matrix = np.loadtxt(csv, delimiter=",", ndmin=2) if rows else np.empty((0, len(header)))
            if matrix.shape != (rows, len(header)):
                raise E.EngineError("Rust trajectory shape differs from its diagnostics", E.ERR_STATE)
            if result.returncode and diag["status"] == "completed":
                raise E.EngineError("Rust CLI exited after reporting completion", E.ERR_STATE)
            return diag, dict(zip(self.columns, matrix.T))

    def last_run(self):
        with self._lock:
            self._require_open()
            if self._last is None:
                raise E.EngineError("Rust model has no run yet", E.ERR_STATE)
            return self._last

    def cancel(self):
        """Request cancellation of the current run. Returns whether a run was active."""
        with self._request_lock:
            if self._cancel is None:
                return False
            if isinstance(self._cancel, Path):
                self._cancel.touch()
                return True
            return bool(self._native.lib.xpr_cancel(self._cancel))

    def close(self):
        self.cancel()
        with self._lock:
            if not self._closed:
                self._closed = True
                if self._native is not None:
                    self._native.close()
                self._folder.cleanup()

    def __enter__(self):
        self._require_open()
        return self

    def __exit__(self, *exc):
        self.close()
