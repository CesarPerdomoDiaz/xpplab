"""The tools of the XPP Lab MCP server, as plain Python.

Every public method of :class:`Session` is one tool. It takes JSON-ready
arguments and returns a JSON-ready dict: small summaries inline, big arrays
in CSV files in the work folder, and a ``python`` entry with the code that
reproduces the result with the ``xpplab`` package. Nothing here imports
the MCP SDK, so the tools can be used and tested without it.

State. A model is named by a path, an example name or its text. Each call
starts from the model file's values plus the overrides it passes; the
values are restored afterwards. The one exception is AUTO's bifurcation
diagram, which grows with each continuation until the file changes or the
caller resets it. A continuation from a labelled point reuses the overrides
and AUTO settings of the call that computed that point.
"""

from __future__ import annotations

import csv
import hashlib
import json
import keyword
import math
import os
import re
import tempfile
import threading
import warnings
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from functools import partial, wraps
from pathlib import Path

import numpy as np

from .. import _engine as E
from ..analysis import _period, sweep_observables
from ..auto import SETTINGS, TYPE_NAMES, _continuation_actions, _curve_choice
from ..model import METHODS, Model, SweepError, _option_key, load
from ..sbml import import_model
from .._grid import _check_study_overrides, execute as execute_grid, settings_for
from ..studies import MAX_GRID_RUNS, MEASURES, _digest, _grid_record, _scalar, compare_cells, read_grid
from ..stochastic import EnsembleError
from .diagnose import diagnose, lint

__all__ = ["Session", "ToolError", "examples_dir", "doc_path"]

# The settings most continuations need, reported by describe_model.
AUTO_MAIN = ["ds", "dsmin", "dsmax", "parmin", "parmax", "nmax", "npr", "ntst",
             "normmax"]
MAX_MODELS = 8        # models kept loaded at once
MAX_POINTS = 2000     # largest downsampled array returned inline
MAX_SHOWN = 12        # variables shown per point before "..."


class ToolError(Exception):
    """A failure the caller can fix; the message says how."""

    def __init__(self, message: str, diagnostics: dict | None = None):
        if diagnostics:
            message += "\nRun diagnostics: " + json.dumps(diagnostics, ensure_ascii=True)
        super().__init__(message)
        self.diagnostics = diagnostics


class _LoadError(ToolError):
    """A model that does not load, with the diagnosis."""

    def __init__(self, message: str, report: dict, tail: list[str]):
        super().__init__(message)
        self.report = report
        self.tail = tail


# -- where things are ---------------------------------------------------------

def _inline_bytes(text: str, backend: str) -> bytes:
    if "\x00" in text:
        raise ToolError("Inline models cannot contain null bytes.")
    encoding = "utf-8" if backend == "rust" else "latin-1"
    try:
        return text.encode(encoding)
    except UnicodeEncodeError as error:
        label = "UTF-8" if backend == "rust" else "Latin-1"
        raise ToolError(f"Inline {backend.upper()} models require {label} text. "
                        "Pass an .ode file path to keep the original file bytes.") from error


def _cached_model(directory: Path, text: str, backend: str) -> Path:
    """Reuse exact bytes or a previous Windows text-mode translation.

    The legacy ten-character key locates an existing file. Always compare
    its contents. Keep user edits and fall back to a second, independent name.
    """
    payload = _inline_bytes(text, backend)
    legacy = hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
    prefix = "rust-model" if backend == "rust" else "model"
    directory.mkdir(parents=True, exist_ok=True)
    for digest in (legacy, hashlib.sha256(payload).hexdigest()):
        path = directory / f"{prefix}-{digest}.ode"
        try:
            with path.open("xb") as stream:
                stream.write(payload)
        except FileExistsError:
            if path.is_symlink() or not path.is_file():
                continue
            existing = path.read_bytes()
            if existing != payload and not (
                    digest == legacy and existing == payload.replace(b"\n", b"\r\n")):
                continue
        return path
    raise ToolError("Both saved copies of this inline model have changed. They were preserved. "
                    "Pass the intended .ode path or choose another work directory.")


def _source_guard(path: Path, digest: str) -> str:
    return ("from pathlib import Path\nfrom hashlib import sha256\n"
            f"if sha256(Path({path.as_posix()!r}).read_bytes()).hexdigest() != {digest!r}:\n"
            "    raise ValueError('Model source has changed.')\n")


def _package_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def _repo_dir() -> Path:
    return _package_dir().parents[2]


def examples_dir() -> Path | None:
    """The folder of example models: $XPPLAB_EXAMPLES, the copy inside
    the installed package, or engine/xppaut/ode in a source checkout."""
    from ..examples import example_dirs
    dirs = example_dirs()
    return dirs[0] if dirs else None


def _example_paths() -> dict[str, Path]:
    """The same explicit classic names in a checkout, package or desktop install."""
    from ..examples import classics
    ex = examples_dir()
    names = {p.name: p for p in ex.glob("*.ode") if p.is_file()} if ex else {}
    names.update(("classics/" + p.name, p) for p in classics() if p.is_file())
    return names


def doc_path(name: str) -> Path | None:
    """A page of the manual (``odefile.md``, ``auto.md``, ...), from the
    installed package or the source checkout's docs/manual."""
    for c in (_package_dir() / "_docs" / name, _repo_dir() / "docs" / "manual" / name):
        if c.is_file():
            return c
    return None


def describe_file(path: Path) -> str:
    """The leading comment of a model file: what it is, by convention."""
    out = []
    try:
        with open(path, encoding="latin-1") as f:
            for line in f:
                s = line.strip()
                if not s:
                    if out:
                        break
                    continue
                if not s.startswith("#"):
                    break
                s = s.lstrip("#").strip()
                if s:
                    out.append(s)
                if sum(len(x) for x in out) > 200:
                    break
    except OSError:
        return ""
    return " ".join(out)[:240]


# -- small helpers --------------------------------------------------------------

def _r(x, digits: int = 6):
    """A number for JSON: 6 significant digits; NaN and infinities as text."""
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    x = float(x)
    if not math.isfinite(x):
        return str(x)
    return float(f"{x:.{digits}g}")


def _rlist(a, digits: int = 6) -> list:
    return [_r(v, digits) for v in np.asarray(a, dtype=float).ravel()]


def _rmat(a) -> list:
    """A matrix as rows of rounded numbers."""
    a = np.asarray(a, dtype=float)
    return [_rlist(row) for row in a.reshape(a.shape[0], -1)] if a.size else \
        [[] for _ in range(a.shape[0] if a.ndim else 0)]


def _eigs(z) -> list:
    """Eigenvalues as [re, im] pairs, the largest real part first."""
    z = np.atleast_1d(np.asarray(z, dtype=complex))
    return [[_r(v.real), _r(v.imag)] for v in z[np.argsort(-z.real, kind="stable")]]


def _stable(z, discrete: bool) -> bool:
    z = np.asarray(z, dtype=complex)
    z = z[np.isfinite(z)]
    return bool(np.all(np.abs(z) < 1) if discrete else np.all(z.real < 0))


def _poles(poles) -> np.ndarray:
    """Poles from numbers (real) and [re, im] pairs."""
    if not isinstance(poles, (list, tuple)) or not poles:
        raise ToolError("poles is a list with one entry per state: a real "
                        "number, or [re, im] for a complex one (give both "
                        "members of a conjugate pair)")
    out = []
    for p in poles:
        if isinstance(p, (list, tuple)):
            if len(p) != 2:
                raise ToolError(f"a complex pole is [re, im], not {p!r}")
            out.append(complex(float(p[0]), float(p[1])))
        else:
            out.append(complex(float(p)))
    return np.array(out)


def _law(lin, K) -> list[str]:
    """The control law of each input, as text."""
    K = np.atleast_2d(K)
    names = list(lin.point)
    out = []
    for i, p in enumerate(lin.inputs):
        terms = " ".join(f"- ({_r(K[i, j], 6)})*({v} - {_r(lin.point[v], 6)})"
                         for j, v in enumerate(names))
        out.append(f"{p} = {_r(lin._p0[i], 6)} {terms}")
    return out


def _key(name: str) -> str:
    return name.strip().upper()


def _kwargs(d: dict) -> str:
    """Python keyword arguments for a dict, or ``**{...}`` when a name is
    not a valid identifier (an XPPAUT parameter may be called ``lambda``)."""
    if not d:
        return ""
    if all(k.isidentifier() and not keyword.iskeyword(k) for k in d):
        return ", ".join(f"{k}={v!r}" for k, v in d.items())
    return "**" + repr(dict(d))


def _set_seed(entry, seed):
    """Apply the same optional seed to the fresh engine and its replay."""
    if seed is None:
        return []
    if type(seed) is not int or not 0 <= seed < 2147483647:
        raise ToolError("seed must be an integer from 0 through 2147483646")
    if "SEED" in map(_key, entry.defaults):
        raise ToolError("This model declares SEED. Set the random seed with "
                        "'@ seed=...' in the model and omit the seed argument.")
    entry.model.set(seed=seed)
    return [f"m.set(seed={seed})"]


def _study_overrides(values):
    """Normalize scalar model inputs for reproducible grid and path archives."""
    if values is not None:
        if not isinstance(values, dict):
            raise ToolError("values must be a mapping of model inputs")
        values = {_scalar(name): _scalar(value) for name, value in values.items()}
        seen = set()
        for name, value in values.items():
            if (not isinstance(name, str) or not name.strip() or name.strip() != name
                    or "\x00" in name or _key(name) in seen):
                raise ToolError("values must use distinct model inputs without surrounding spaces")
            seen.add(_key(name))
            if isinstance(value, str) and _key(name) in ("METH", "METHOD"):
                if not value.strip() or "\x00" in value:
                    raise ToolError("provide a valid method name")
                continue
            try:
                valid = not isinstance(value, bool) and math.isfinite(float(value))
            except (TypeError, ValueError, OverflowError):
                valid = False
            if not valid:
                raise ToolError(f"the value of {name} must be finite")
            if _key(name) in ("NOUT", "NJMP", "MAXSTOR") and (
                    not float(value).is_integer() or not 1 <= float(value) < 2**31):
                raise ToolError(f"{name} must be a positive integer in the supported range")
        if {"METH", "METHOD"} <= seen:
            raise ToolError("Use a single method override")
    return values


def _guarded(fn):
    """Serialise tool calls (one engine state per model, and the engine
    changes the working directory) and turn library errors into ToolError."""
    @wraps(fn)
    def wrapper(self, *args, **kw):
        with self._lock:
            try:
                return fn(self, *args, **kw)
            except ToolError:
                raise
            except E.EngineError as err:
                raise ToolError(_engine_message(err), err.diagnostics) from None
            except (ValueError, KeyError, LookupError) as err:
                msg = err.args[0] if err.args else str(err)
                raise ToolError(str(msg)) from None
    return wrapper


def _engine_message(err: E.EngineError) -> str:
    msg = super(E.EngineError, err).__str__()
    tail = [ln for ln in err.log.strip().splitlines() if ln.strip()][-6:]
    if tail:
        msg += "\nEngine output (last lines):\n" + "\n".join(tail)
    return msg


@dataclass
class _Step:
    """One AUTO computation: how to repeat it, and the points it made."""
    code: str
    start: bool
    values: dict
    parameter_set: str | None
    settings: dict
    first: int
    last: int
    # None for starts other than a cycle. An empty dict uses model defaults.
    seed_options: dict | None = None


@dataclass
class _Entry:
    model: Model
    path: Path
    digest: str
    text: str
    origin: str
    defaults: dict
    options: dict
    auto_defaults: dict
    steps: list = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def load_code(self) -> str:
        guard = _source_guard(self.path, self.digest)
        if self.model.backend == "rust":
            return (guard + f"m = xs.load({self.path.as_posix()!r}, backend='rust', "
                    f"transport={self.model.transport!r})\n"
                    f"if m.source_sha256 != {self.model.source_sha256!r}:\n"
                    "    raise ValueError('Rust model source has changed.')")
        return guard + f"m = xs.load({self.path.as_posix()!r})"

    @property
    def provenance(self) -> dict:
        if self.model.backend == "rust":
            return {"transport": self.model.transport, "source_sha256": self.model.source_sha256,
                    "dependencies": self.model.dependencies}
        return {}


class Session:
    """The state of one MCP connection: loaded models and the work folder."""

    def __init__(self, workdir: str | os.PathLike | None = None,
                 cwd: str | os.PathLike | None = None):
        self.cwd = Path(cwd or os.getcwd()).resolve()
        self._workdir = Path(workdir).resolve() if workdir else None
        self._models: OrderedDict[tuple, _Entry] = OrderedDict()
        self._lock = threading.RLock()

    # -- files ------------------------------------------------------------------

    @property
    def workdir(self) -> Path:
        """Where CSV files, figures and inline models go: --workdir,
        $XPPLAB_WORKDIR, ./xpplab-out, or a temporary folder when the
        current one is not writable."""
        if self._workdir is None:
            env = os.environ.get("XPPLAB_WORKDIR")
            if env:
                self._workdir = Path(env).resolve()
            elif os.access(self.cwd, os.W_OK):
                self._workdir = self.cwd / "xpplab-out"
            else:
                self._workdir = Path(tempfile.gettempdir()) / "xpplab-out"
        self._workdir.mkdir(parents=True, exist_ok=True)
        return self._workdir

    def _output(self, entry_or_name, kind: str, ext: str) -> Path:
        stem = (entry_or_name.path.stem if isinstance(entry_or_name, _Entry)
                else Path(str(entry_or_name)).stem)
        stem = re.sub(r"[^A-Za-z0-9_.-]", "_", stem) or "model"
        n = 1
        while True:
            p = self.workdir / f"{stem}-{kind}-{n}.{ext}"
            if not p.exists():
                return p
            n += 1

    def _write_csv(self, entry, kind: str, columns: dict) -> str:
        path = self._output(entry, kind, "csv")
        names = list(columns)
        arrays = [np.asarray(columns[n]) for n in names]
        rows = max((len(a) for a in arrays), default=0)
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(names)
            for i in range(rows):
                w.writerow([_csv_cell(a[i]) if i < len(a) else "" for a in arrays])
        return str(path)

    # -- models -----------------------------------------------------------------

    def _resolve(self, model: str, backend="c") -> tuple[Path, str]:
        if not isinstance(model, str) or not model.strip():
            raise ToolError("model is empty: pass a path to an .ode file, the "
                            "name of an example (see find_examples), or the "
                            "text of a model")
        if "\n" in model:
            text = model if model.endswith("\n") else model + "\n"
            try:
                return _cached_model(self.workdir / "models", text, backend), "text"
            except OSError as error:
                raise ToolError(f"Cannot save the inline model: {error}") from error
        p = Path(model.strip()).expanduser()
        if not p.is_absolute():
            p = self.cwd / p
        if p.is_file():
            return p.resolve(), "file"
        ex = examples_dir()
        if ex is not None:
            for cand in (ex / model.strip(), ex / (model.strip() + ".ode")):
                if cand.is_file():
                    return cand.resolve(), "example"
        key = model.strip().replace("\\", "/")
        if key.startswith("classics/"):
            names = _example_paths()
            found = names.get(key) or names.get(key + ".ode")
            if found:
                return found.resolve(), "example"
        where = f"{self.cwd}" + (" or among the examples" if ex else "")
        raise ToolError(f"no model file {model!r} in {where}. Pass a path to "
                        f"an .ode file, the name of an example (find_examples "
                        f"lists them), or the text of a model.")

    def _load(self, path: Path) -> Model:
        try:
            return Model(path)
        except E.EngineError as err:
            text = path.read_text(encoding="latin-1")
            report = diagnose(text, super(E.EngineError, err).__str__(), err.log)
            tail = [ln for ln in err.log.strip().splitlines() if ln.strip()][-8:]
            where = f"line {report['line']}: " if report.get("line") else ""
            msg = (f"{path.name} does not load: {where}{report['message']}"
                   + (f" ({report['hint']})" if report.get("hint") else "")
                   + ". Call check_model for the details.")
            raise _LoadError(msg, report, tail) from None

    def _entry(self, model: str, *, fresh: bool = False, backend="c") -> tuple[_Entry, list[str]]:
        if backend not in ("c", "rust"):
            raise ToolError(f"unknown backend {backend!r}: choose 'c' or 'rust'")
        path, origin = self._resolve(model, backend)
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        key = (backend, os.path.normcase(str(path)))
        notes = []
        old = self._models.get(key)
        if not fresh and old is not None and old.digest == digest:
            self._models.move_to_end(key)
            return old, notes
        m = self._load(path) if backend == "c" else load(path, backend="rust")
        try:
            if path.read_bytes() != data:
                raise ToolError("Model source changed while it was loading. Check the source and retry.")
        except (OSError, ToolError):
            m.close()
            raise
        entry = _Entry(
            model=m, path=path, digest=digest,
            text=data.decode("utf-8" if backend == "rust" else "latin-1"), origin=origin,
            defaults={n: m.get(n) for n in list(m.parameters) + m.variables},
            options=m.options, auto_defaults=m.auto.settings if backend == "c" else {})
        if fresh:  # caller owns this engine, including its random-number stream
            return entry, notes
        if old is not None:
            if old.steps:
                notes.append(f"{path.name} changed since the last call: it was "
                             f"reloaded and its AUTO diagram cleared")
            old.model.close()
            del self._models[key]
        self._models[key] = entry
        while len(self._models) > MAX_MODELS:
            _, gone = self._models.popitem(last=False)
            gone.model.close()
        return entry, notes

    def close(self) -> None:
        with self._lock:
            for e in self._models.values():
                e.model.close()
            self._models.clear()

    # -- per-call values ----------------------------------------------------------

    def _names_hint(self, entry: _Entry) -> str:
        m = entry.model
        pars = ", ".join(list(m.parameters)[:40])
        return (f"parameters: {pars or 'none'}; variables: "
                f"{', '.join(m.variables[:40])}; options: total, dt, t0, trans, "
                f"meth, tol, atol, dtmin, dtmax, bound, nout, maxstor")

    def _apply(self, entry: _Entry, values: dict | None,
               parameter_set: str | None) -> dict:
        m = entry.model
        if parameter_set:
            sets = {s.lower(): s for s in m.sets}
            if parameter_set.lower() not in sets:
                raise ToolError(f"{entry.name} has no parameter set "
                                f"{parameter_set!r}; its sets: "
                                f"{', '.join(m.sets) or 'none'}")
            m.apply_set(sets[parameter_set.lower()])
        known = {_key(n) for n in entry.defaults}
        applied = {}
        for name, value in (values or {}).items():
            if isinstance(value, bool) or not isinstance(value, (int, float, str)):
                raise ToolError(f"the value of {name} must be a number "
                                f"(or a method name for meth), not {value!r}")
            # XPPAUT's own 'set' ignores names it does not know, so check
            # them here: parameters, variables, and the options xppe_get reads.
            if _key(name) not in known:
                try:
                    m.get(name)
                except E.EngineError:
                    hint = (f" {name} is an AUTO setting: pass it in settings "
                            f"(continuation)." if name.lower() in SETTINGS else "")
                    raise ToolError(f"{name} is not a parameter, variable or option "
                                    f"of {entry.name}.{hint} "
                                    f"{self._names_hint(entry)}") from None
            applied[name] = value
        try:
            if applied:
                m.set(**applied)
        except ValueError as err:
            raise ToolError(str(err)) from None
        return applied

    @staticmethod
    def _set_solver_options(entry, values, options):
        """Keep each solver option unique even if a model uses the same spelling."""
        m = entry.model
        if options:
            if m.backend != "c":
                raise ToolError("qualified numerical options require the C engine")
            hidden = {_key(k) for k in entry.defaults}
            from_values = {_option_key(k) for k in values or {} if _key(k) not in hidden}
            requested = {_option_key(k) for k in options}
            duplicate = from_values & requested
            if duplicate:
                raise ToolError(f"option {sorted(duplicate)[0]} occurs in both values and options")
            if len(requested) != len(options):
                raise ToolError("repeated numerical option")
            if any(isinstance(v, bool) or not isinstance(v, (int, float, str))
                   for v in options.values()):
                raise ToolError("A numerical option needs a number or a supported name")
            m.set_options(**options)

    @contextmanager
    def _using(self, entry: _Entry, values: dict | None,
               parameter_set: str | None, settings: dict | None = None):
        """Apply a call's values (and AUTO settings), then restore the
        model's own, so that calls do not leak into each other."""
        m = entry.model
        names = list(entry.defaults)
        saved = {n: m.get(n) for n in names}
        saved_opts = m.options
        explicit_rust_options = m._overridden.copy() if m.backend == "rust" else None
        saved_auto = m.auto.settings if m.backend == "c" else {}
        try:
            self._apply(entry, values, parameter_set)
            if settings:
                bad = [k for k in settings if k.lower() not in SETTINGS]
                if bad:
                    raise ToolError(f"unknown AUTO setting {bad[0]!r}; the settings "
                                    f"are {', '.join(SETTINGS)}")
                m.auto.set(**{k.lower(): float(v) for k, v in settings.items()})
            yield
        finally:
            back = {n: v for n, v in saved.items() if m.get(n) != v}
            if back:
                m.set(**back)
            now = m.options
            back = {k: v for k, v in saved_opts.items() if now.get(k) != v}
            if back:
                if m.backend == "c":
                    # Method changes can reset the time step or output stride.
                    if "METH" in back:
                        m.set_options(meth=back.pop("METH"))
                        back.update({k: saved_opts[k] for k in ("DT", "NOUT") if k in saved_opts})
                    m.set_options(**back)
                else:
                    m.set(**back)
            if explicit_rust_options is not None:
                m._overridden = explicit_rust_options
            now = m.auto.settings if saved_auto else {}
            back = {k: v for k, v in saved_auto.items() if now.get(k) != v}
            if back:
                m.auto.set(**back)

    def _snippet(self, entry: _Entry, values, parameter_set, *body: str) -> str:
        lines = ["import xpplab as xs", entry.load_code]
        if parameter_set:
            lines.append(f"m.apply_set({parameter_set!r})")
        if values:
            lines.append(f"m.set({_kwargs(values)})")
        lines += body
        return "\n".join(lines)

    # -- tools: models ------------------------------------------------------------

    @_guarded
    def import_sbml(self, path: str) -> dict:
        """Convert supported SBML to a new .ode file in the work folder."""
        source = (self.cwd / Path(path).expanduser()).resolve()
        output = self._output(source, "sbml", "ode")
        try:
            with import_model(source, out=output) as model:
                return {"source": str(source), "path": str(output),
                        "variables": model.variables, "columns": model.columns,
                        "python": f"import xpplab as xs\nm = xs.load({output.as_posix()!r})"}
        except (OSError, ImportError) as error:
            raise ToolError(str(error)) from None

    @_guarded
    def check_model(self, model: str) -> dict:
        """Load a model and report parse errors with line numbers."""
        path, origin = self._resolve(model)
        payload = path.read_bytes()
        text = payload.decode("latin-1")
        snippet = ("import xpplab as xs\n" + _source_guard(path, hashlib.sha256(payload).hexdigest())
                   + f"m = xs.load({path.as_posix()!r})")
        try:
            entry, notes = self._entry(str(path))
        except _LoadError as err:
            return {"ok": False, "model": path.name, "path": str(path),
                    "errors": [err.report], "engine_output": err.tail,
                    "warnings": lint(text),
                    "next": "fix the line and call check_model again; the "
                            "format is described in the resource "
                            "xpplab://docs/ode-format",
                    "python": snippet}
        m = entry.model
        warnings = lint(text)
        try:
            f = m.rhs()
            bad = [v for v, x in zip(m.variables, f) if not np.isfinite(x)]
            for v in bad[:5]:
                warnings.append(f"the right-hand side of {v} is not finite at the "
                                f"initial conditions: check divisions by zero, "
                                f"logs and powers of negative numbers")
        except E.EngineError:
            pass
        aux = [c for c in m.columns if c not in m.variables and c != "T"]
        out = {"ok": True, "model": entry.name, "path": str(path),
               "origin": origin,
               "variables": m.variables, "parameters": list(m.parameters),
               "auxiliary": aux, "parameter_sets": m.sets,
               "warnings": warnings, "python": snippet}
        if origin == "text":
            out["note"] = ("the text was saved to this path; pass the path as "
                           "model in later calls")
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def describe_model(self, model: str, backend="c") -> dict:
        """Variables with initial values, parameters with defaults, options."""
        entry, notes = self._entry(model, backend=backend)
        m = entry.model
        var = {v: _r(entry.defaults[v]) for v in m.variables}
        par = {p: _r(entry.defaults[p]) for p in m.parameters}
        aux = [c for c in m.columns if c not in m.variables and c != "T"]
        opts = {k.lower(): (v if isinstance(v, str) else _r(v))
                for k, v in entry.options.items()
                if k in ("TOTAL", "DT", "T0", "TRANS", "METH", "TOL", "ATOL",
                         "BOUND", "NOUT", "MAXSTOR", "DELAY")}
        out = {"model": entry.name, "path": str(entry.path),
               **({"interactive_sets":m.interactive_sets,"interactive_notes":list(m.interactive_notes)} if backend=="rust" else {}),
               "description": describe_file(entry.path),
               "initial_conditions": _cap(var), "parameters": _cap(par),
               "auxiliary": aux, "parameter_sets": m.sets, "options": opts,
               "backend": backend, **entry.provenance,
               "auto_settings": {k: _r(entry.auto_defaults[k]) for k in AUTO_MAIN if k in entry.auto_defaults},
               "python": self._snippet(entry, None, None,
                                       "m.parameters, m.initial_conditions, m.options")}
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def find_examples(self, query: str = "", limit: int = 25) -> dict:
        """Example models whose name or leading comment matches the query."""
        ex = examples_dir()
        if ex is None:
            raise ToolError("no example folder found: set XPPLAB_EXAMPLES to "
                            "a folder of .ode files (XPPAUT's ode/ folder)")
        words = [w.lower() for w in query.split()]
        hits = []
        for name, p in sorted(_example_paths().items(), key=lambda item: item[0].lower()):
            about = describe_file(p)
            hay = (name + " " + about).lower()
            if all(w in hay for w in words):
                hits.append({"name": name, "about": about})
        limit = max(1, int(limit))
        out = {"folder": str(ex), "matches": len(hits), "examples": hits[:limit]}
        if len(hits) > limit:
            out["more"] = f"{len(hits) - limit} more: narrow the query or raise limit"
        out["usage"] = "pass an example's name as model, e.g. model='lecar.ode'"
        return out

    # -- tools: simulation --------------------------------------------------------

    @_guarded
    # -- the running desktop app (xpplab.app) -------------------------------------

    def _app(self):
        from .. import app as xapp
        try:
            return xapp.connect(timeout=60)
        except xapp.AppError as err:
            raise ToolError(f"{err}. These tools act in the XPP Lab window the "
                            "researcher has open; the other tools need no app.") from None

    def app_status(self) -> dict:
        """Whether the desktop app is open, its model and current values."""
        with self._app() as app:
            return {"app": f"XPP Lab {app.version}", "model": app.model_path,
                    "parameters": {k: _r(v) for k, v in app.parameters.items()},
                    "initial_conditions": {k: _r(v) for k, v in
                                           app.initial_conditions.items()}}

    def app_command(self, command: str) -> dict:
        """A command-window command in the app; what it showed, its Python."""
        from .. import app as xapp
        with self._app() as app:
            try:
                log = app.command(command)
            except xapp.AppError as err:
                raise ToolError(f"{err}\n{err.log}".strip()) from None
            return {"log": log, "python": app.last_python}

    def app_run(self, values: dict | None = None) -> dict:
        """Set values in the app, run there, and summarise the run."""
        from ..app import AppError
        with self._app() as app:
            try:
                sol = app.run(**(values or {}))
            except AppError as err:
                raise ToolError(str(err), err.diagnostics) from None
            python = app.last_python
            variables = app.variables
        return {**_run_summary(sol, [c for c in sol.columns if c != "T"]),
                "behaviour": _behaviour(sol, variables, False),
                "python": python}

    @_guarded
    def simulate(self, model: str, values: dict | None = None,
                 parameter_set: str | None = None,
                 columns: list[str] | None = None, points: int = 0, backend="c", storage=None,
                 event_mode=None, options: dict | None = None) -> dict:
        """Integrate once; summary statistics, a CSV file, optional arrays."""
        if event_mode is not None and (backend != "rust" or event_mode not in ("refined", "xppaut8")):
            raise ToolError("event mode requires backend=rust and refined or xppaut8")
        if storage is not None and (backend != "rust" or storage not in ("grow", "bounded")):
            raise ToolError("storage policies grow and bounded require backend=rust")
        entry, notes = self._entry(model, backend=backend)
        m = entry.model
        run_options = {k:v for k,v in (("storage",storage),("event_mode",event_mode)) if v is not None}
        with self._using(entry, values, parameter_set):
            self._set_solver_options(entry, values, options)
            try:
                sol = m.run(**run_options)
            except E.EngineError as error:
                partial = getattr(error, "trajectory", None)
                if backend == "rust" and partial is not None:
                    csv = self._write_csv(entry, "partial-run", {k: partial[k] for k in partial.columns})
                    raise ToolError(f"{error}. Retained {len(partial)} samples in {csv}",
                                    error.diagnostics) from error
                raise
            discrete = (m.get_option("METH") if backend == "c" else m.get("METH")) == "discrete"
        cols = [c for c in sol.columns if c != "T"]
        if columns:
            missing = [c for c in columns if c not in sol]
            if missing:
                raise ToolError(f"no column {missing[0]!r}; the columns are "
                                f"{', '.join(cols)}")
            cols = [next(k for k in sol.columns if _key(k) == _key(c)) for c in columns]
        out = {"model": entry.name, "backend": backend, **entry.provenance, **_run_summary(sol, cols)}
        if backend == "rust":
            out["diagnostics"] = sol.diagnostics
        out["termination"] = (sol.diagnostics["status"] if sol.diagnostics else
                              "bound" if sol.failure else "event" if sol.event else "unavailable")
        if sol.failure:
            out["failure"] = sol.failure
        else:
            out["behaviour"] = _behaviour(sol, m.variables, discrete)
        warnings = _run_warnings(sol)
        if warnings:
            out["warnings"] = warnings
        out["csv"] = self._write_csv(entry, "run", {k: sol[k] for k in sol.columns})
        if points:
            out["arrays"] = _downsample(sol, ["T"] + cols, points)
        controls = [f"m.set_options({_kwargs(options)})"] if options else []
        out["python"] = self._snippet(entry, values, parameter_set, *controls,
                                      f"sol = m.run({_kwargs(run_options)})",
                                      "sol.t, sol[" + repr(cols[0] if cols else "T") + "]")
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def ensemble(self, model: str, trials: int, seed: int | None = None,
                 values: dict | None = None, parameter_set: str | None = None,
                 checked: bool = False) -> dict:
        """Return native population moments or checked fixed-horizon uncertainty."""
        if type(trials) is not int or not 2 <= trials <= 2147483647:
            raise ToolError("trials must be an integer from 2 through 2147483647")
        if type(checked) is not bool:
            raise ToolError("checked must be true or false")
        if checked and seed is None:
            raise ToolError("checked ensembles require an explicit integer seed")
        entry, _ = self._entry(model, fresh=True)
        with entry.model as m:
            self._apply(entry, values, parameter_set)
            base = {"model": entry.name, "seed": seed, "requested_trials": trials,
                    "checked": checked, **entry.provenance}
            if not checked:
                code = _set_seed(entry, seed)
                result = m.ensemble(trials)
                table = result.to_table()
                path = self._output(entry, "ensemble", "csv")
                result.to_csv(path)
                return {**base, "trials": result.trials, "variance": "population",
                        "warnings": list(result.diagnostics), "points": len(result.t),
                        "t": [float(result.t[0]), float(result.t[-1])],
                        "columns": table.columns, "csv": str(path),
                        "python": self._snippet(entry, values, parameter_set, *code,
                                                f"result = m.ensemble({trials})",
                                                "table = result.to_table()")}
            call = f"result = m.estimate_ensemble({trials}, seed={seed!r})"
            try:
                result = m.estimate_ensemble(trials, seed=seed)
            except EnsembleError as exc:
                prefix, rejected = exc.partial, exc.trajectory
                partial_csv = rejected_csv = None
                if prefix is not None:
                    path = self._output(entry, "ensemble-prefix", "csv")
                    prefix.to_table().to_csv(path)
                    partial_csv = str(path)
                if rejected is not None:
                    rejected_csv = self._write_csv(entry, "rejected-trial",
                                                   {k: rejected[k] for k in rejected.columns})
                # Never place a selected prefix in the full experiment's CSV field.
                return {**base, "complete": False, "failed_trial": exc.trial,
                        "trials": prefix.trials if prefix is not None else 0,
                        "failure": exc.args[0], "kind": exc.kind, "diagnostics": exc.diagnostics,
                        "csv": None, "partial_csv": partial_csv, "rejected_csv": rejected_csv,
                        "warnings": ["The accepted prefix can be biased by the stopping condition."],
                        "python": self._snippet(entry, values, parameter_set,
                                                "try:", "    " + call,
                                                "except xs.EnsembleError as exc:",
                                                "    failure = exc",
                                                "    prefix, rejected = exc.partial, exc.trajectory")}
            table = result.to_table()
            path = self._output(entry, "ensemble-estimate", "csv")
            table.to_csv(path)
            return {**base, "complete": True, "trials": result.trials, "variance": "sample",
                    "uncertainty": "Standard error of the mean assuming independent trials. "
                                   "Excludes integration and storage error.",
                    "last_diagnostics": result.last_diagnostics, "points": len(table),
                    "t": [float(result.mean.t[0]), float(result.mean.t[-1])],
                    "columns": table.columns, "csv": str(path),
                    "python": self._snippet(entry, values, parameter_set, call, "table = result.to_table()")}

    @_guarded
    def find_equilibria(self, model: str, guesses: int = 100, box: dict | None = None,
                        tol: float = 0.001, seed: int | None = None,
                        values: dict | None = None, parameter_set: str | None = None) -> dict:
        """Search from random starts in a box using XPPAUT's Monte Carlo routine."""
        from .. import _equilibria as archive
        values = _study_overrides(values)
        # A fresh search can retain up to MAXFP (400) distinct roots in XPPAUT.
        if type(guesses) is not int or not 1 <= guesses <= 400:
            raise ToolError("guesses must be an integer from 1 through 400")
        if not math.isfinite(tol) or tol <= 0:
            raise ToolError("tol must be positive and finite")
        entry, _ = self._entry(model, fresh=True)
        with entry.model as m:
            self._apply(entry, values, parameter_set)
            code = _set_seed(entry, seed)
            domain = {v: [-10., 10.] for v in m.variables}
            supplied = set()
            for name, pair in (box or {}).items():
                var = m.variables[m._var_index(name)]
                if var in supplied:
                    raise ToolError(f"duplicate box axis {var}")
                if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                    raise ToolError(f"box for {var} needs two bounds")
                lo, hi = pair
                if not (math.isfinite(lo) and math.isfinite(hi) and lo <= hi
                        and math.isfinite(hi - lo)):
                    raise ToolError(f"box for {var} needs ordered finite bounds and width")
                supplied.add(var)
                domain[var] = [float(lo), float(hi)]
            record = archive.capture(entry, values, parameter_set, "find_equilibria",
                                     guesses=guesses, box=domain, tol=float(tol), seed=seed)
            found = m.find_equilibria(guesses=guesses, box=domain, tol=tol)
            rows = []
            for eq in found:
                row = _equilibrium_json(eq, "random initial guess")
                residual = m.rhs(eq.values, t=0)
                if eq.discrete:
                    residual -= [eq.values[v] for v in m.variables]
                norm = float(np.linalg.norm(residual, ord=np.inf))
                row["residual_inf_at_t0"] = norm if math.isfinite(norm) else None
                rows.append(row)
                record["roots"].append(dict(archive.root(eq), residual_inf_at_t0=row["residual_inf_at_t0"]))
            path = self._output(entry, "equilibria", "csv")
            path.touch(exist_ok=False)
            found.to_csv(path)
            result = {"model": entry.name, "guesses": guesses, "box": domain, "seed": seed,
                      "tol": tol, "roots_found": len(found), "equilibria": rows,
                      "diagnostic": "XPPAUT reports distinct candidates. Per-guess Newton "
                                    "outcomes are unavailable. The search may miss equilibria.",
                      "csv": str(path),
                      "python": self._snippet(entry, values, parameter_set, *code,
                                              f"result = m.find_equilibria(guesses={guesses}, "
                                              f"box={domain!r}, tol={tol!r})")}
            return archive.publish(self.workdir, record, result, csv=path)

    @_guarded
    def saddle_manifolds(self, model: str, guess: dict | None = None,
                         values: dict | None = None, parameter_set: str | None = None,
                         options: dict | None = None) -> dict:
        """Trace one-dimensional saddle branches with a fresh engine and verify the replay."""
        entry, _ = self._entry(model, fresh=True)
        with entry.model as m:
            if m._engine.api_version < 38:
                raise ToolError("checked saddle starts require engine API 38 or later")
            missing = [v for v in m.variables if v not in m.columns]
            if missing:
                raise ToolError("saddle_manifolds needs all states in the output. "
                                "Include " + ", ".join(missing) + " or remove the only directive")
            if guess is not None:
                if not isinstance(guess, dict):
                    raise ToolError("give the Newton guess as variable names and initial values")
                keys = {_key(k): k for k in m.variables}
                start = {}
                for key, value in guess.items():
                    name = keys.get(_key(key)) if isinstance(key, str) else None
                    if not name or name in start:
                        raise ToolError(f"choose distinct states from {', '.join(m.variables)}")
                    if (isinstance(value, bool) or not isinstance(value, (int, float))
                            or not math.isfinite(value)):
                        raise ToolError("each starting coordinate must be finite")
                    start[name] = float(value)
                guess = start
            self._apply(entry, values, parameter_set)
            self._set_solver_options(entry, values, options)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", RuntimeWarning)
                eq, paths = m.manifolds(guess)
            notes = list(dict.fromkeys(str(w.message) for w in caught))
            count, n = eq.evidence.unstable_count, len(m.variables)
            expected = 0
            if count is None:
                status = "unresolved"
            elif count == 0 or count == n:
                status = "not_saddle"
            else:
                expected = 2 * (int(count == 1) + int(not eq.discrete and n - count == 1))
                if not expected:
                    status = ("inverse_unavailable" if eq.discrete and n-count == 1
                              else "no_one_dimensional_side")
                elif (len(paths) != expected or any(
                        len(run) < 2 or (run.diagnostics or {}).get("status") != "completed"
                        or run.diagnostics.get("poincare_mode")
                        or not run.diagnostics.get("pair_visible")
                        or not np.all(np.diff(run.t) * (1 if direction == "unstable" else -1) > 0)
                        or not np.isfinite(run.to_numpy()).all() for direction, run in paths)):
                    status = "partial"
                elif eq.discrete:
                    status = "forward_only"
                else:
                    status = "completed"
            rows, signature = [], []
            for index, (kind, run) in enumerate(paths, 1):
                data = np.ascontiguousarray(run.to_numpy(), dtype="<f8")
                digest = hashlib.sha256(data.tobytes()).hexdigest()
                termination = (run.diagnostics or {}).get("status", "unavailable")
                signature.append((kind, run.columns, len(run), run.diagnostics, digest))
                csv_path = self._write_csv(entry, f"{kind}-branch",
                                           {k: run[k] for k in run.columns})
                rows.append(dict(index=index, direction=kind, csv=csv_path,
                                 termination=termination, samples_sha256=digest,
                                 **_run_summary(run, m.variables)))
                notes.extend(_run_warnings(run))
            out = dict(model=entry.name, backend="c", status=status,
                       equilibrium=_equilibrium_json(eq, guess if guess else "initial"),
                       discrete=eq.discrete, expected_branches=expected, branches=rows,
                       source_sha256=entry.digest)
            if notes:
                out["warnings"] = list(dict.fromkeys(notes))
            from dataclasses import asdict
            fixed = (eq.kind, eq.discrete, {k: float(v) for k, v in eq.values.items()},
                     [complex(z) for z in eq.eigenvalues], asdict(eq.evidence))
            lines = ["import hashlib", "from dataclasses import asdict", "import numpy as np"]
            if options:
                lines.append(f"m.set_options({_kwargs(options)})")
            lines += [
                f"eq, branches = m.manifolds({guess!r})",
                f"expected_root = {fixed!r}",
                "if (eq.kind, eq.discrete, dict(eq.values), list(eq.eigenvalues),",
                "        asdict(eq.evidence)) != expected_root:",
                "    raise ValueError('The equilibrium or its uncertainty changed.')",
                f"expected = {signature!r}",
                "observed = []",
                "for direction, run in branches:",
                "    data = np.ascontiguousarray(run.to_numpy(), dtype='<f8')",
                "    digest = hashlib.sha256(data.tobytes()).hexdigest()",
                "    observed.append((direction, run.columns, len(run), run.diagnostics, digest))",
                "if observed != expected:",
                "    raise ValueError('Branch labels, outcomes or numerical samples changed.')",
                "print(eq, eq.evidence, observed)",
            ]
            out["python"] = self._snippet(entry, values, parameter_set, *lines)
            return out

    @_guarded
    def equilibria(self, model: str, values: dict | None = None,
                   parameter_set: str | None = None,
                   guesses: list[dict] | None = None, backend="c") -> dict:
        """Newton's method from the initial conditions and from each guess."""
        from .. import _equilibria as archive
        if backend == "c":
            values = _study_overrides(values)
        entry, notes = self._entry(model, backend=backend)
        m = entry.model
        found, failures, attempts, starts, outcomes = [], [], [], [], []
        grouped = {}
        with self._using(entry, values, parameter_set):
            record = (archive.capture(entry, values, parameter_set, "equilibria")
                      if backend == "c" else None)
            for g in [None] + list(guesses or []):
                if g is not None:
                    bad = [k for k in g if _key(k) not in map(_key, m.variables)]
                    if bad:
                        raise ToolError(f"guess names {bad[0]!r}, which is not a "
                                        f"variable. The variables are {', '.join(m.variables)}")
                    g = {str(k): float(v) for k, v in g.items()}
                    if not all(math.isfinite(v) for v in g.values()):
                        raise ToolError("an equilibrium guess must be finite")
                starts.append(g)
                origin = "initial conditions" if g is None else g
                try:
                    eq = m.equilibrium(g)
                except E.EngineError as err:
                    failed = {"from": origin, "error": super(E.EngineError, err).__str__(),
                              "code": err.code}
                    failures.append(failed)
                    attempts.append(failed)
                    outcomes.append(err.code)
                    continue
                vec = np.array(list(eq.values.values()))
                if not np.all(np.isfinite(vec)):
                    failed = {"from": origin, "error": "Newton's method diverged"}
                    failures.append(failed)
                    attempts.append(failed)
                    outcomes.append("nonfinite")
                    continue
                index = next((i for i, (other, previous, _) in enumerate(found)
                              if archive.same_candidate(vec, eq, other, previous)), len(found))
                attempt = {"from": origin, "index": index}
                if index == len(found):
                    found.append((vec, eq, origin))
                else:
                    # Preserve the numerical outcome of every grouped attempt.
                    attempt["grouped"] = _equilibrium_json(eq, origin)
                    grouped[len(attempts)] = eq
                attempts.append(attempt)
                outcomes.append(eq.kind)
        eqs = [_equilibrium_json(eq, origin) for _, eq, origin in found]
        out = {"model": entry.name, "backend": backend, **entry.provenance, "equilibria": eqs,
               "attempts": attempts}
        if failures:
            out["failed"] = failures
        if not eqs:
            out["hint"] = ("Newton's method did not converge. Give guesses near "
                           "the equilibrium, e.g. the final state of a simulate "
                           "run that settles, or a crossing of the nullclines "
                           "(plot_phase_plane).")
        body = [
            "import math", f"guesses = {starts!r}", f"expected = {outcomes!r}",
            "attempts = []", "observed = []", "for guess in guesses:",
            "    try:", "        root = m.equilibrium(guess)",
            "    except xs.EngineError as error:", "        attempts.append(None)",
            "        observed.append(error.code)", "    else:",
            "        attempts.append(root)",
            "        finite = all(math.isfinite(v) for v in root.values.values())",
            "        observed.append(root.kind if finite else 'nonfinite')",
            "if observed != expected:",
            "    raise ValueError(f'Newton outcomes changed: {observed!r} instead of {expected!r}')",
            "eq = next((e for e in attempts if e is not None), None)",
            "for result in attempts:",
            "    if result is not None:",
            "        print(result.values, result.eigenvalues, result.kind, result.evidence)",
        ]
        out["python"] = self._snippet(entry, values, parameter_set, *body)
        if notes:
            out["notes"] = notes
        if record is not None:
            archive.named(record, starts, found, attempts, grouped)
            return archive.publish(self.workdir, record, out)
        return out

    @_guarded
    def delay_spectrum(self, instantaneous, lags, delayed, count: int = 8, mesh: int | None = None) -> dict:
        """Check an explicitly supplied real constant-delay linearization."""
        from ..delay import delay_spectrum

        try:
            arrays = [np.asarray(a) for a in (instantaneous, lags, delayed)]
            if any(a.dtype.kind not in "iuf" or not np.isfinite(a).all() for a in arrays):
                raise ToolError("Supply finite real matrices and finite positive delays.")
            # Format only validated numeric data for the replay, never caller text.
            a0, delays, ak = (a.astype(float).tolist() for a in arrays)
            result = delay_spectrum(a0, delays, ak, count=count, mesh=mesh)
        except (TypeError, OverflowError) as err:
            raise ToolError(f"Invalid delay spectrum inputs. {err}") from None
        rows = list(result._candidate_rows())
        coverage = result.coverage
        path = self._output("delay", "spectrum", "csv")
        try:
            result.to_csv(path)
        except OSError as err:
            raise ToolError(f"Cannot save the delay spectrum. {err}") from None
        signs = result.real_part_sign.tolist()
        expected = (coverage.status, coverage.positive_roots, list(coverage.issues),
                    result.positive_candidates, signs, result.resolution.tolist())
        script = "\n".join([
            "import xpplab as xs",
            f"result = xs.delay_spectrum({a0!r}, {delays!r}, {ak!r}, count={int(count)}, mesh={result.mesh})",
            "coverage = result.coverage",
            "observed = (coverage.status, coverage.positive_roots, list(coverage.issues),",
            "            result.positive_candidates, result.real_part_sign.tolist(), result.resolution.tolist())",
            f"if observed != {expected!r}:",
            "    raise RuntimeError('Delay spectrum diagnostics changed on replay')",
            "csv_text = result.to_csv()",
        ])
        return dict(backend="c", states=len(a0), lags=delays, mesh=result.mesh,
                    coarse_mesh=result.coarse_mesh, returned=len(rows), preview=rows[:16],
                    positive_candidates=result.positive_candidates,
                    signs={s: signs.count(s) for s in ("positive", "negative", "uncertain")},
                    coverage=dict(status=coverage.status, positive_roots=coverage.positive_roots,
                                  samples=coverage.samples, boundary_ratio=coverage.boundary_ratio,
                                  issues=list(coverage.issues)),
                    csv=str(path), python=script,
                    hint="The first 16 candidates are shown. Check coverage and signs separately. "
                         "The independent count includes multiplicity. A zero count cannot certify "
                         "stability. A null count means unresolved.")

    @_guarded
    def equilibrium_sweep(self, model: str, parameter: str, at: list[float],
                          guess: dict | None = None, values: dict | None = None,
                          parameter_set: str | None = None) -> dict:
        """Check XPPAUT's successive equilibrium searches without reordering the path."""
        if not isinstance(at, (list, tuple, np.ndarray)):
            raise ToolError("at needs an ordered list of finite parameter values")
        try:
            grid = np.asarray(at, dtype=float)
        except (TypeError, ValueError, OverflowError):
            raise ToolError("at needs a single list of finite parameter values") from None
        if grid.ndim != 1 or not 1 <= grid.size <= 2000 or not np.isfinite(grid).all():
            raise ToolError("at needs one to 2000 finite parameter values")
        entry, notes = self._entry(model)
        m = entry.model
        if m._engine.api_version < 34:
            raise ToolError("equilibrium_sweep requires C engine API 34 or later")
        parameter = _match(parameter, list(m.parameters), "parameter")
        start = {}
        for key, value in (guess or {}).items():
            variable = _match(key, m.variables, "variable")
            if variable in start or not math.isfinite(float(value)):
                raise ToolError(f"give a single finite initial guess for {variable}")
            start[variable] = float(value)
        with self._using(entry, values, parameter_set):
            path = m.equilibrium_sweep(parameter, grid, guess=start, checked=True)
        csv_path = self._output(entry, "equilibrium-sweep", "csv")
        path.to_csv(csv_path)
        counts = {key: path.status.count(key)
                  for key in ("stable", "unstable", "unresolved", "failed")}
        # Include the first occurrence of every issue even if a clear sign
        # and a clustered eigenvalue occur together on a late row.
        shown = set(range(min(16, len(path)))) | {len(path) - 1}
        for status in ("unresolved", "failed"):
            if counts[status]:
                shown.add(path.status.index(status))
        issue_counts = {}
        for i, issues in enumerate(path.issues):
            for issue in issues:
                if issue not in issue_counts:
                    shown.add(i)
                issue_counts[issue] = issue_counts.get(issue, 0) + 1
        rows = []
        for i in sorted(shown):
            def value(column):
                number = float(path.evidence[column][i])
                return number if math.isfinite(number) else None

            rows.append(dict(row=i + 1, parameter=float(path[parameter][i]), status=path.status[i],
                             issues=list(path.issues[i]), residual=value("eq_residual"),
                             margin=value("eq_margin"), band=value("eq_band"),
                             correction=value("eq_correction"), drift=value("eq_drift"),
                             unstable_count=value("eq_unstable")))
        body = [
            f"at = {grid.tolist()!r}",
            f"path = m.equilibrium_sweep({parameter!r}, at, guess={start!r}, checked=True)",
            f"if path.status != {path.status!r} or path.issues != {path.issues!r}:",
            "    raise ValueError('The equilibrium checks changed. Inspect the returned path.')",
            "print(path.status)",
        ]
        result = dict(model=entry.name, backend="c", **entry.provenance,
                      parameter=parameter, total=len(path), counts=counts, preview=rows,
                      issue_counts=issue_counts,
                      csv=str(csv_path), columns=path.columns,
                      python=self._snippet(entry, values, parameter_set, *body),
                      hint="Row numbers start at one. Use path.evidence eq_stable and eq_unstable for "
                           "checked counts. A missing root is different from an unresolved "
                           "sign. Newton can jump between branches. Use continuation for folds.")
        if notes:
            result["notes"] = notes
        return result

    @_guarded
    def equilibrium_study(self, path: str, action="inspect", other=None) -> dict:
        """Inspect, compare or rerun a trusted, complete C equilibrium search."""
        from ..equilibria import read_equilibria
        from .._equilibria import summarize
        if action == "resume":
            raise ToolError("A completed equilibrium search has no checkpoint to resume")
        return self._study_action(path, action, other, read_equilibria, summarize)

    @_guarded
    def sweep(self, model: str, parameter: str, start: float | None = None,
              stop: float | None = None, steps: int = 21,
              at: list[float] | None = None, values: dict | None = None,
              parameter_set: str | None = None,
              variables: list[str] | None = None, transient: float = 0.0,
              continue_runs: bool = False, lyapunov: bool = False) -> dict:
        """XPPAUT's Range: one run per value; max/min, period, Liapunov."""
        entry, notes = self._entry(model)
        m = entry.model
        if at is not None:
            grid = np.asarray(at, dtype=float)
        else:
            if start is None or stop is None:
                raise ToolError("give start and stop (and steps), or the values "
                                "themselves as at=[...]")
            steps = int(steps)
            if not 2 <= steps <= 2000:
                raise ToolError("steps must be between 2 and 2000")
            grid = np.linspace(float(start), float(stop), steps)
        names = {_key(n): n for n in list(m.parameters) + m.variables}
        if _key(parameter) not in names:
            raise ToolError(f"{parameter!r} is neither a parameter nor a variable; "
                            f"{self._names_hint(entry)}")
        parameter = names[_key(parameter)]
        var = [_match(v, m.variables, "variable") for v in (variables or m.variables[:3])]
        transient = float(transient)
        time_fields = ("status", "output_coordinate", "requested_end_time", "solver_time",
                       "last_sample_time", "samples")
        measure = partial(sweep_observables, variables=var, transient=transient,
                          lyapunov=m.lyapunov if lyapunov else None)

        requested = len(grid)
        grid_code = (f"grid = np.array({grid.tolist()!r})" if at is not None
                     else f"grid = np.linspace({float(start)!r}, {float(stop)!r}, {steps})")
        failed = None
        with self._using(entry, values, parameter_set):
            try:
                table, snapshots = m.sweep(parameter, grid, measure=measure, with_diagnostics=True,
                                           continue_runs=bool(continue_runs))
            except SweepError as error:
                failed = {"index": len(error.measurements) + 1, "values": error.coordinates,
                          "message": str(error), "diagnostics": error.diagnostics}
                grid = grid[:len(error.measurements)]
                table = np.asarray(error.measurements)
                snapshots = error.completed_diagnostics
        coverage = [{field: (info or {}).get(field) for field in time_fields} for info in snapshots]
        names = [f"{v}_{suffix}" for v in var for suffix in ("max", "min")] + ["period", "cycles"]
        if lyapunov:
            names.append("lyapunov")
        parameter_column = f"{parameter}_value" if parameter in names else parameter
        cols = {parameter_column: grid}
        cols.update({name: np.asarray([row[name] for row in table], dtype=float) for name in names})
        halves = [(row["first_half_amplitude"], row["second_half_amplitude"]) for row in table]
        regimes = _regimes(grid, cols, halves, var[0], lyapunov)
        out = {"model": entry.name, "parameter": parameter, "runs": len(grid),
               "requested_runs": requested, "complete": failed is None,
               "measured": var, "transient": transient, "regimes": regimes}
        if failed is not None:
            out["failed_trial"] = failed
        kinds = {r["regime"] for r in regimes}
        advice = []
        if "oscillating, too few cycles" in kinds:
            advice.append("some runs hold fewer than 3 cycles after the transient, "
                          "too few to measure a period: raise total in values")
        if "damped" in kinds:
            advice.append("damped runs are still settling: a longer transient (and "
                          "total) shows whether they reach a steady state")
        if advice:
            out["advice"] = advice
        if len(grid) <= 30:
            out["table"] = {"columns": list(cols),
                            "rows": [[_r(cols[c][i]) for c in cols]
                                     for i in range(len(grid))]}
            out["coverage"] = coverage
        csv_columns = dict(cols)
        for field in time_fields:
            name = field
            while name in csv_columns:
                name = "run_" + name
            csv_columns[name] = [row[field] for row in coverage]
        out["csv"] = self._write_csv(entry, "sweep", csv_columns)
        measurement = (f"measure = partial(xs.sweep_observables, variables={var!r}, transient={transient!r}"
                       + (", lyapunov=m.lyapunov)" if lyapunov else ")"))
        call = (f"m.sweep({parameter!r}, grid, measure=measure, with_diagnostics=True"
                + (", continue_runs=True" if continue_runs else "") + ")")
        if failed is None:
            replay = f"measurements, snapshots = {call}\ncompleted_coordinates = tuple((v,) for v in grid)"
        else:
            replay = _stopped_sweep_replay(call)
        replay += (f"\ntable = {{{parameter_column!r}: np.array([v[0] for v in completed_coordinates])}}\n"
                   f"for column in {names!r}:\n"
                   "    table[column] = np.array([row[column] for row in measurements], dtype=float)\n"
                   f"coverage = [{{key: (d or {{}}).get(key) for key in {time_fields!r}}} for d in snapshots]\n"
                   f"maxmin = np.column_stack((table[{names[0]!r}], table[{names[1]!r}]))")
        if lyapunov:
            replay += "\nlyap = table['lyapunov']"
        out["python"] = self._snippet(entry, values, parameter_set, "import numpy as np",
                                      "from functools import partial", grid_code, measurement, replay)
        if notes:
            out["notes"] = notes
        return out

    @staticmethod
    def _sweep_result(study, *, write_csv=True):
        record = study.record
        axis = record["axes"][0]
        rows = [[i + 1, leg, x, state, float(v) if math.isfinite(v) else None]
                for i, (leg, x, state, v) in enumerate(zip(
                    study.legs, axis["values"], study.status.tolist(), study.values))]
        out = dict(model=record["settings"]["model"], parameter=axis["name"],
                   variable=record["variable"], measure=record["measure"], transient=record["transient"],
                   continue_runs=record["continue_runs"], round_trip=record["round_trip"],
                   study=str(study.path), source_sha256=record["source_sha256"], fingerprint=study.fingerprint,
                   record_sha256=study.fingerprint, requested_runs=len(rows), runs=study.completed,
                   restored=record["restored"], verified=record["verified"],
                   counts=study.counts, complete=study.complete, stop=study.stop,
                   table=dict(columns=["trial", "leg", "coordinate", "status", "value"],
                              rows=rows if len(rows) <= 30 else rows[:15] + rows[-15:],
                              truncated=len(rows) > 30))
        if record["round_trip"]:
            gaps = study.return_gaps
            available = gaps[np.isfinite(gaps)]
            out.update(requested_pairs=len(gaps), measured_pairs=len(available),
                       max_abs_return_gap=float(np.max(abs(available))) if available.size else None)
        if record["failed_trial"]:
            out["failed_trial"] = record["failed_trial"]
        if write_csv:
            out["csv"] = str(study.path.with_suffix(".csv"))
        return out

    @_guarded
    def sweep_path(self, model: str, parameter: str, at, variable: str, measure: str = "final",
                   continue_runs: bool = False, round_trip: bool = False, transient: float = 0.,
                   values: dict | None = None, parameter_set: str | None = None, max_trials: int | None = None,
                   *, progress=None, cancelled=None, checkpoint_every=20) -> dict:
        """Run an ordered parameter path over a trusted deterministic ODE or map."""
        from .._sweep import execute
        from ..studies import _name, _number
        from ..sweeps import _coordinates

        transient, parameter_set = _scalar(transient), _scalar(parameter_set)
        if (not _name(parameter) or not _name(variable) or parameter_set is not None and not _name(parameter_set)
                or measure not in MEASURES or not _number(transient) or transient < 0):
            raise ToolError("Invalid parameter, variable, parameter set, measure or elapsed transient")
        coordinates = _coordinates(at, round_trip, continue_runs)
        values = _study_overrides(values)
        entry, notes = self._entry(model, fresh=True)
        with entry.model as m:
            axis = dict(name=_match(parameter, list(m.parameters), "parameter"), values=coordinates)
            variable = _match(variable, m.columns[1:], "output variable")
            _check_study_overrides(m, values)
            self._apply(entry, values, parameter_set)
            study = execute(m, entry.text, settings_for(m, values, parameter_set), axis, variable,
                            measure, float(transient), round_trip, continue_runs, self.workdir,
                            progress=progress, cancelled=cancelled, max_trials=max_trials,
                            checkpoint_every=checkpoint_every)
        out = self._sweep_result(study)
        out["python"] = ("from xpplab.sweeps import read_sweep\n"
                         + self._read_study_code(study, "saved", "read_sweep")
                         + "\nstudy = saved.replay()")
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def sweep_study(self, path: str, action: str = "inspect", other: str | None = None,
                    max_trials: int | None = None) -> dict:
        """Inspect, compare, replay or resume an ordered parameter path."""
        from ..sweeps import read_sweep
        return self._study_action(path, action, other, read_sweep, self._sweep_result,
                                  max_trials=max_trials)

    @_guarded
    def sweep_grid(self, model: str, parameter: str, start: float, stop: float,
                   parameter2: str, start2: float, stop2: float, variable: str,
                   steps: int = 11, steps2: int = 11, measure: str = "max",
                   transient: float = 0., values: dict | None = None,
                   parameter_set: str | None = None, max_trials: int | None = None,
                   workers: int = 1, *, progress=None, cancelled=None, checkpoint_every=20) -> dict:
        """Measure one stored column over XPPAUT's two-parameter Range."""
        steps, steps2, transient, parameter_set = map(_scalar, (steps, steps2, transient, parameter_set))
        if any(type(n) is not int or n < 2 for n in (steps, steps2)):
            raise ToolError("steps and steps2 must be integers of at least 2")
        if steps * steps2 > MAX_GRID_RUNS:
            raise ToolError(f"the grid exceeds {MAX_GRID_RUNS} runs: reduce steps or steps2")
        if measure not in MEASURES:
            raise ToolError("measure must be one of " + ", ".join(MEASURES))
        if (isinstance(transient, bool) or not isinstance(transient, (int, float))
                or not math.isfinite(transient) or transient < 0):
            raise ToolError("transient must be a finite, nonnegative elapsed time")
        if (any(not isinstance(name, str) or not name.strip() or "\x00" in name
                for name in (parameter, parameter2, variable))
                or parameter_set is not None and (
                    not isinstance(parameter_set, str) or not parameter_set.strip() or "\x00" in parameter_set)):
            raise ToolError("Use nonempty grid names without null bytes")
        if _key(parameter) == _key(parameter2):
            raise ToolError("the two axes must have different names")

        values = _study_overrides(values)

        def axis(first, last, count):
            first, last = _scalar(first), _scalar(last)
            if isinstance(first, bool) or isinstance(last, bool):
                raise ToolError("grid endpoints must be numbers")
            try:
                first, last = float(first), float(last)
            except (TypeError, ValueError, OverflowError):
                raise ToolError("grid endpoints must be finite numbers") from None
            if not math.isfinite(last - first):
                raise ToolError("grid endpoints and their difference must be finite")
            return np.linspace(first, last, count)

        x, y = axis(start, stop, steps), axis(start2, stop2, steps2)
        entry, notes = self._entry(model, fresh=True)
        with entry.model as m:
            choices = list(m.parameters) + m.variables
            a, b = [_match(name, choices, "parameter or initial condition")
                    for name in (parameter, parameter2)]
            variable = _match(variable, m.columns[1:], "output variable")
            axes = [dict(name=a, values=x.tolist()), dict(name=b, values=y.tolist())]
            _check_study_overrides(m, values)
            self._apply(entry, values, parameter_set)
            settings = settings_for(m, values, parameter_set)
            record = _grid_record(entry.text, settings, axes, variable, measure, float(transient))
            study = execute_grid(m, record, self.workdir, progress=progress, cancelled=cancelled,
                                 max_trials=max_trials, checkpoint_every=checkpoint_every, workers=workers)

        out = self._grid_result(study)
        call = f"m.sweep_grid({a!r}, x, {b!r}, y, measure=observe, with_diagnostics=True)"
        if study.stop == "failed":
            replay = (_stopped_sweep_replay(call) +
                      f"\nif failed_coordinates != {record['failed_trial']['values']!r} "
                      f"or len(measurements) != {study.completed}:\n"
                      "    raise RuntimeError('The failed grid trial has changed.')")
        elif study.complete:
            replay = f"measurements, snapshots = {call}"
        else:
            replay = (f"points = [(u, v) for v in y for u in x][:{study.completed}]\n"
                      f"measurements, snapshots = m.sweep(({a!r}, {b!r}), points, "
                      "measure=observe, with_diagnostics=True)")
        out["python"] = self._snippet(
            entry, values, parameter_set, "import numpy as np",
            "from xpplab.studies import grid_measure",
            f"x = np.array({x.tolist()!r})", f"y = np.array({y.tolist()!r})",
            f"def observe(run):\n    return grid_measure(run, {variable!r}, "
            f"{measure!r}, {float(transient)!r})", replay)
        if notes:
            out["notes"] = notes
        return out

    def _grid_result(self, study, *, write_csv=True):
        record = study.record
        a, b = (axis["name"] for axis in record["axes"])
        x, y = (axis["values"] for axis in record["axes"])
        variable, measure = record["variable"], record["measure"]
        column = f"{variable}_{measure}"
        while _key(column) in (_key(a), _key(b)):
            column += "_value"
        n, measured = study.completed, record["values"]
        columns = {a: np.tile(x, len(y))[:n], b: np.repeat(y, len(x))[:n], column: measured}
        rows = [[float(u), float(v), z] for u, v, z in zip(*columns.values())]
        model = record["settings"]["model"]
        out = {"model": model, "parameters": [a, b], "variable": variable,
               "measure": measure, "transient": record["transient"], "shape": [len(y), len(x)],
               "study": str(study.path), "unresolved": measured.count(None),
               "measured": n - measured.count(None),
               "runs": n, "requested_runs": study.values.size, "complete": study.complete,
               "stop": study.stop, "unrun": int(np.count_nonzero(study.status == "unrun")),
               "source_sha256": record["source_sha256"], "record_sha256": record.get("record_sha256"),
               "fingerprint": _digest(record), "failed": int(record["failed_trial"] is not None),
               "table": {"columns": list(columns), "rows": rows[:30], "truncated": n > 30}}
        if "execution" in record:
            out["execution"] = record["execution"]
        if record["failed_trial"] is not None:
            out["failed_trial"] = record["failed_trial"]
        if not write_csv:
            return out
        for field in ("status", "requested_end_time", "solver_time", "last_sample_time", "samples"):
            name = field
            while _key(name) in {_key(c) for c in columns}:
                name = "run_" + name
            columns[name] = [(snapshot or {}).get(field) for snapshot in record["diagnostics"]]
        name = "measurement_status"
        while _key(name) in {_key(c) for c in columns}:
            name = "grid_" + name
        columns[name] = ["unresolved" if v is None else "measured" for v in measured]
        out["csv"] = self._write_csv(model, "sweep_grid", columns)
        return out

    @staticmethod
    def _read_study_code(study, name, reader):
        code = f"{name} = {reader}({study.path.as_posix()!r})\n"
        if "record_sha256" in study.record:
            check = f"{name}.record.get('record_sha256')"
        else:
            # Legacy archives have only a model digest. Pin the observed
            # coordinates, options, values and failure record as well.
            code += ("import json\nfrom hashlib import sha256\n"
                     f"payload = json.dumps({name}.record, sort_keys=True, "
                     "separators=(',', ':'), allow_nan=False)\n")
            check = "sha256(payload.encode('ascii')).hexdigest()"
        return (code + f"if {check} != {_digest(study.record)!r}:\n"
                "    raise ValueError('Study archive has changed.')")

    def _study_action(self, path, action, other, reader, summarize, **limits):
        if action not in ("inspect", "compare", "replay", "resume"):
            raise ToolError("action must be inspect, compare, replay or resume")
        if (action == "compare") != (other is not None):
            raise ToolError("supply other only when comparing two studies")
        limits = {key: _scalar(value) for key, value in limits.items()}
        for key, value in limits.items():
            if action != "resume" and value != (1 if key == "workers" else None):
                raise ToolError(f"{key} applies only to resume")
        try:
            original = reader(self.cwd / Path(path).expanduser())
            code = (f"from {reader.__module__} import {reader.__name__}\n"
                    + self._read_study_code(original, "study", reader.__name__))
            if action in ("resume", "replay"):
                code += "\noriginal = study"
                destination = self.workdir.as_posix()
                if action == "resume":
                    study = original.resume(workdir=self.workdir, **limits)
                    # Verify accepted measurements independently in serial.
                    args = ", ".join(f"{key}={value!r}" for key, value in limits.items() if key != "workers")
                    code += f"\nstudy = original.resume(workdir={destination!r}, {args})"
                else:
                    study = original.replay(workdir=self.workdir)
                    code += f"\nstudy = original.replay(workdir={destination!r})"
                out = summarize(study)
                out["comparison"] = original.compare(study)
                code += "\ncomparison = original.compare(study)"
            else:
                out = summarize(original, write_csv=False)
                if action == "compare":
                    from ..basins import read_basins
                    second = reader(self.cwd / Path(other).expanduser())
                    code += "\n" + self._read_study_code(second, "second", reader.__name__)
                    if reader in (read_grid, read_basins):
                        cells = compare_cells(original, second)
                        out["comparison"] = cells.summary
                        csv = self._output(original.path, "comparison", "csv")
                        out["comparison_csv"] = str(cells.to_csv(csv))
                        code += "\nfrom xpplab.studies import compare_cells"
                        code += "\ncells = compare_cells(study, second)\ncomparison = cells.summary"
                        code += "\ncomparison_csv = cells.to_csv()"
                    else:
                        out["comparison"] = original.compare(second)
                        code += "\ncomparison = study.compare(second)"
            out.update(action=action, python=code)
            return out
        except OSError as error:
            raise ToolError(str(error)) from error

    @_guarded
    def grid_study(self, path: str, action: str = "inspect", other: str | None = None,
                   max_trials: int | None = None, workers: int = 1) -> dict:
        """Read or compare grid files, or explicitly resume or replay a trusted study."""
        return self._study_action(path, action, other, read_grid, self._grid_result,
                                  max_trials=max_trials, workers=workers)

    @staticmethod
    def _basin_result(study, *, write_csv=True):
        record = study.record
        a, b = record["axes"]
        labels, status = study.labels, study.status
        rows = [[x, y, int(labels[j, i]), status[j, i]]
                for j, y in enumerate(b["values"]) for i, x in enumerate(a["values"])]
        attempts = record["search"]
        targets = [row for row in attempts if row["status"] == "sink"]
        inconclusive = [{**row, "index": i} for i, row in enumerate(attempts)
                        if row["status"] in ("failed", "unresolved")]
        outcomes = {key: sum(row["status"] == key for row in attempts)
                    for key in ("sink", "duplicate", "unstable", "unresolved", "failed")}
        out = dict(model=record["settings"]["model"], study=str(study.path),
                   source_sha256=record["source_sha256"], record_sha256=record["record_sha256"],
                   shape=list(labels.shape), requested_cells=labels.size, stop=study.stop,
                   complete=study.complete, counts=study.counts, seed=record["recipe"]["seed"],
                   equilibrium_evidence=study.equilibrium_evidence, dwell_evidence=study.dwell_evidence,
                   inconclusive_candidates=inconclusive[:8], inconclusive_truncated=len(inconclusive) > 8,
                   completed_stages=len(record["stages"]), newton_starts=len(attempts), search_counts=outcomes,
                   targets=targets[:30], targets_truncated=len(targets) > 30,
                   step_pairs=int(study.step_checked.sum()), horizon_pairs=int(study.horizon_checked.sum()),
                   step_changed=int(study.step_changed.sum()), horizon_changed=int(study.horizon_changed.sum()),
                   table=dict(columns=[a["name"], b["name"], "label", "status"],
                              rows=rows[:30], truncated=len(rows) > 30))
        if write_csv:
            out["csv"] = str(study.path.with_suffix(".csv"))
        return out

    @_guarded
    def equilibrium_basins(self, model: str, axes: dict, radii, dwell: float, guesses=None,
                           starts: int | None = None, seed: int = 1, values: dict | None = None,
                           refine: bool = False, extended_total: float | None = None,
                           stability_tol: float = 1e-6, max_stages: int | None = None) -> dict:
        """Find candidate sinks and check finite-time attraction in three stages."""
        from ..basins import run_basins

        try:
            path, _ = self._resolve(model)
            study = run_basins(path, axes, radii=radii, dwell=dwell, guesses=guesses, starts=starts,
                               seed=seed, values=values, refine=refine, extended_total=extended_total,
                               stability_tol=stability_tol, max_stages=max_stages, workdir=self.workdir)
        except OSError as error:
            raise ToolError(str(error)) from error
        out = self._basin_result(study)
        out["python"] = ("from xpplab.basins import read_basins\n"
                         + self._read_study_code(study, "original", "read_basins")
                         + "\nstudy = original.replay()")
        return out

    @_guarded
    def basin_study(self, path: str, action: str = "inspect", other: str | None = None,
                    max_stages: int | None = None) -> dict:
        """Read or compare basin studies, or explicitly execute a trusted archive."""
        from ..basins import read_basins

        return self._study_action(path, action, other, read_basins, self._basin_result, max_stages=max_stages)

    @staticmethod
    def _return_result(study, *, write_csv=True):
        from .._returns import position

        record = study.record
        basins = record["basins"]
        rows = []
        for cell in record["cells"][:30]:
            summary = cell["summary"]
            rows.append([*position(basins, cell["index"]).values(), summary["status"],
                         summary["mean_return_time"], summary["reasons"], summary["disagreement"]])
        names = [axis["name"] for axis in basins["axes"]]
        out = dict(model=record["settings"]["model"], study=str(study.path),
                   source_sha256=basins["source_sha256"], basin_sha256=basins["record_sha256"],
                   record_sha256=record["record_sha256"], stop=study.stop, complete=study.stop == "completed",
                   counts=study.counts, section=record["request"],
                   table=dict(columns=names + ["status", "mean_return_time", "reasons", "disagreement"],
                              rows=rows, truncated=len(record["cells"]) > len(rows)),
                   note="Finite-time returns cannot establish a stable periodic orbit. "
                        "The original basin labels are unchanged.")
        if write_csv:
            out["csv"] = str(study.path.with_suffix(".csv"))
        return out

    @_guarded
    def basin_returns(self, path: str, action: str = "inspect", section: dict | None = None,
                      other: str | None = None, max_cells: int | None = None) -> dict:
        """Follow up unresolved basin cells with a separate, verified section study."""
        from ..recurrence import read_returns, run_returns

        if action != "run":
            if section is not None:
                raise ToolError("A section can be supplied only when starting a new return study")
            return self._study_action(path, action, other, read_returns, self._return_result,
                                      max_cells=max_cells)
        required = {"axis", "min_speed", "min_excursion", "state_tolerance", "time_tolerance"}
        if (other is not None or not isinstance(section, dict)
                or not required <= section.keys() <= required | {"level", "direction", "intervals"}):
            raise ToolError("For run supply one basin archive, an oriented section and its tolerances")
        try:
            study = run_returns(self.cwd / Path(path).expanduser(), **section,
                                workdir=self.workdir, max_cells=max_cells)
        except (OSError, OverflowError, TypeError) as error:
            raise ToolError(str(error)) from error
        out = self._return_result(study)
        out["action"] = action
        out["python"] = ("from xpplab.recurrence import read_returns\n"
                         + self._read_study_code(study, "original", "read_returns")
                         + "\nstudy = original.replay()")
        return out

    # -- tools: AUTO ------------------------------------------------------------------

    @_guarded
    def continuation(self, model: str, parameter: str | None = None,
                     from_label: int | None = None, action: str | None = None,
                     second_parameter: str | None = None,
                     values: dict | None = None, parameter_set: str | None = None,
                     settings: dict | None = None, reset: bool = False, backend="c",
                     options: dict | None = None, row: int | None = None) -> dict:
        """Follow steady states, a fresh cycle or a labelled branch with AUTO."""
        if row is not None and action != "refine-hopf":
            raise ToolError("row applies only to action='refine-hopf'")
        if action == "refine-hopf" and backend != "c":
            raise ToolError("refine-hopf needs the C engine and a current AUTO diagram")
        direct = action == "cycle"
        if direct and (backend != "c" or from_label is not None or second_parameter):
            raise ToolError("action='cycle' needs a C model and a single parameter without from_label")
        if options is not None and not direct:
            raise ToolError("continuation options apply only to an integrated cycle start")
        entry, notes = self._entry(model, backend=backend)
        m = entry.model
        if backend == "rust":
            opts = {k.lower(): v for k, v in (settings or {}).items()}
            if action == "periodic" and parameter and from_label is None and not second_parameter and not reset:
                if opts.keys() - {"period", "grid", "tol", "ds", "nmax"} or "period" not in opts:
                    raise ToolError("Rust periodic continuation needs period and accepts grid, tol, ds, nmax")
                grid, points = opts.get("grid", 256), opts.get("nmax", 12)
                if int(grid) != grid or int(points) != points:
                    raise ToolError("Use integer grid and nmax")
                period, ds, tol = opts["period"], opts.get("ds", .05), opts.get("tol", 1e-9)
                with self._using(entry, values, parameter_set):
                    report = m.periodic_branch(parameter, period, ds, int(points), grid=int(grid), tol=tol)
                data = report["points"]
                columns = {"parameter": [p["parameter"] for p in data], "period": [p["period"] for p in data]}
                for i, name in enumerate(m.variables):
                    for key in ("minima", "maxima"):
                        columns[key + "_" + name] = [p[key][i] for p in data]
                report.update(model=entry.name, csv=self._write_csv(entry, "rust-periodic-branch", columns),
                              python=self._snippet(entry, values, parameter_set,
                                  f"report = m.periodic_branch({parameter!r}, {period!r}, {ds!r}, {int(points)}, grid={int(grid)}, tol={tol!r})"))
                if notes:
                    report["notes"] = notes
                return report
            if not parameter or from_label is not None or action or second_parameter or reset:
                raise ToolError("Rust continuation accepts an equilibrium branch from a model parameter")
            if opts.keys() - {"ds", "nmax", "tol"}:
                raise ToolError("Rust continuation settings are ds, nmax and tol")
            ds, count, tol = opts.get("ds", .05), opts.get("nmax", 40), opts.get("tol", 1e-10)
            if count != int(count) or not 1 <= count <= 512:
                raise ToolError("Rust nmax must be an integer from 1 to 512")
            with self._using(entry, values, parameter_set):
                result = m.branch_report(parameter, ds, int(count), tol=tol)
            columns = {"parameter": [p["parameter"] for p in result["points"]]}
            for i, name in enumerate(m.variables):
                columns["state_"+name] = [p["state"][i] for p in result["points"]]
            result.update(model=entry.name, csv=self._write_csv(entry, "rust-branch", columns),
                          python=self._snippet(entry, values, parameter_set,
                              f"report = m.branch_report({parameter!r}, {ds!r}, {int(count)}, tol={tol!r})"))
            if notes:
                result["notes"] = notes
            return result
        auto = m.auto
        if action == "refine-hopf":
            if (isinstance(row, bool) or not isinstance(row, int) or row < 1
                    or from_label is not None or reset or parameter is not None
                    or second_parameter is not None or values is not None or parameter_set is not None
                    or settings is not None):
                raise ToolError("refine-hopf needs only the one-based ending row of a current bracket")
            diagram = auto.diagram
            if row > len(diagram) or diagram[row - 1].hopf_bracket is None:
                raise ToolError("no crossing interval ends at that row of the current diagram")
            point = diagram[row - 1]
            fixed = dict(point.fixed_parameters or {})
            lines = [f"point = m.auto.diagram[{row - 1}]"]
            if fixed:
                lines.append(f"m.set({_kwargs(fixed)})")
            with self._using(entry, fixed, None):
                try:
                    result = auto.refine_hopf(point)
                except E.EngineError as err:
                    raise ToolError(f"{super(E.EngineError, err).__str__()}. "
                                    "Inspect the other modes. Check smaller ds and dsmax, "
                                    "and tighten epsu, epsl and epss before comparing again.") from None
            return dict(model=entry.name, source_row=row, **asdict(result),
                        notes=[*(notes or []), "Local linear crossing only. Check nonlinear "
                               "criticality separately. No AUTO label or new row was created."],
                        python=self._chain(entry, *lines, "crossing = m.auto.refine_hopf(point)"))
        if action == "double-zero":
            if (isinstance(from_label, bool) or not isinstance(from_label, int)
                    or from_label <= 0 or reset or parameter or second_parameter
                    or values or parameter_set or settings):
                raise ToolError("double-zero needs only from_label on an existing planar Hopf curve")
            try:
                point = auto.diagram.label(from_label)
            except LookupError:
                raise ToolError(f"no point with label {from_label} in the current diagram") from None
            result = auto.double_zero(point)
            return dict(model=entry.name, source_label=point.label, source_termination=point.termination,
                        **asdict(result),
                        notes=[*(notes or []), "Local estimate only. No AUTO label or new branch was created."],
                        python=self._chain(entry, f"estimate = m.auto.double_zero({point.label})"))
        if from_label is not None:
            if isinstance(from_label, bool) or not isinstance(from_label, int) or from_label < 1:
                raise ToolError("from_label must be a positive integer label")
            if reset:
                empty = "The diagram is empty." if not _auto_count(m) else "The current diagram is unchanged."
                raise ToolError("reset=True cannot be used with from_label. " + empty)
        elif (action and not direct) or second_parameter:
            raise ToolError("give from_label for an AUTO action or a second_parameter")
        diagram_before = auto.diagram if from_label is not None else None
        settings = {k.lower(): v for k, v in (settings or {}).items()}

        if from_label is None:
            if not parameter:
                raise ToolError("give parameter= to follow steady states, or "
                                "from_label= to continue from a labelled point")
            parameter = _match(parameter, list(m.parameters), "parameter")
            eff_values = dict(values or {})
            eff_set = parameter_set
            eff_settings = dict(settings)
            code = (f"m.auto.start('periodic', {parameter!r})" if direct
                    else f"m.auto.equilibria({parameter!r})")
            start = True
        else:
            try:
                point = diagram_before.label(int(from_label))
            except LookupError:
                labels = [p.label for p in diagram_before.labelled()]
                raise ToolError(
                    f"no point with label {from_label} in the diagram of "
                    f"{entry.name}" + (f"; its labels are {_compress(labels)}"
                                       if labels else
                                       ": the diagram is empty. Follow steady "
                                       "states first (continuation with "
                                       "parameter=...)")) from None
            parent = next((s for s in entry.steps
                           if s.first <= point.index < s.last), None)
            eff_values = dict(parent.values if parent else {})
            eff_values.update(values or {})
            eff_set = parameter_set or (parent.parameter_set if parent else None)
            eff_settings = dict(parent.settings if parent else {})
            eff_settings.update(settings)
            kind = point.type or ("periodic" if point.periodic else "steady")
            if point.type == "MX":
                raise ToolError("choose a converged, labelled AUTO point before the failed corrector")
            if point.two_parameter:
                try:
                    action = _curve_choice(point, action, parameter, second_parameter)
                except ValueError as exc:
                    raise ToolError(str(exc)) from None
                parameter, second_parameter = point.parameter, point.parameter2
            choices = list(_continuation_actions(point))
            action = action or ("extend" if kind == "BP" and point.type_code % 10 == 1
                                else choices[0])
            if action not in choices:
                raise ToolError(f"label {from_label} is a "
                                f"{TYPE_NAMES.get(point.type, kind)}"
                                f"{' on a periodic branch' if point.periodic else ''}; "
                                f"from it you can: {', '.join(choices)}")
            if action == "two-parameter" and not second_parameter:
                raise ToolError(f"label {from_label} is a "
                                f"{TYPE_NAMES.get(point.type, kind)}; a "
                                f"two-parameter continuation from it needs "
                                f"second_parameter=<another parameter>")
            if second_parameter:
                second_parameter = _match(second_parameter, list(m.parameters),
                                          "parameter")
            elif point.two_parameter and point.parameter2:
                second_parameter = point.parameter2  # stay on the curve
            # Name the parameter explicitly: AUTO's current one may belong to
            # another branch computed since.
            parameter = (_match(parameter, list(m.parameters), "parameter")
                         if parameter else point.parameter)
            if (action in ("two-parameter", "fixed-period") and second_parameter
                    and parameter.casefold() == second_parameter.casefold()):
                raise ToolError("two-parameter continuation needs two distinct parameters")
            extra = f", parameter={parameter!r}"
            if second_parameter:
                extra += f", second={second_parameter!r}"
            code = f"m.auto.continue_from({int(from_label)}, {action!r}{extra})"
            start = False

        before = _auto_count(m)
        with self._using(entry, eff_values, eff_set, eff_settings):
            if start:
                pv = float(m.get(parameter))
                lo, hi = auto.get("PARMIN"), auto.get("PARMAX")
                if not lo <= pv <= hi:
                    raise ToolError(
                        f"{parameter} = {_r(pv)} lies outside AUTO's range "
                        f"parmin..parmax = {_r(lo)}..{_r(hi)}, so AUTO would stop "
                        f"at once. Pass settings={{'parmin': ..., 'parmax': ...}} "
                        f"around the range to explore, or set {parameter} inside "
                        f"it with values.")
            if direct:
                self._set_solver_options(entry, eff_values, options)
                seed_run = m.run()
                # In particular this must precede reset=True. A failed
                # guess must not erase the previous diagram or the script.
                seed = auto.cycle_seed()
            hint = (" The start is probably not an equilibrium: check that "
                    "equilibria converges for these values, or start from the "
                    "end of a simulate run that settles." if start else
                    " Try a smaller ds and dsmax in settings (for periodic orbits "
                    "a larger ntst, 50 or 100). To go further along a branch "
                    "from its end point, repeat the computation that made it "
                    "with a larger nmax or a wider parmin..parmax instead.")
            if direct:
                hint = (" Check that the trajectory covers one period, refine its time step "
                        "and compare AUTO mesh resolutions.")
            # Validate the request before an explicit reset discards any
            # recoverable work and its Python script.
            if reset:
                auto.reset()
                entry.steps.clear()
                before = 0
            try:
                if direct:
                    d = auto.start("periodic", parameter)
                elif start:
                    d = auto.equilibria(parameter)
                else:
                    d = auto.continue_from(point, action, parameter=parameter,
                                           second=second_parameter)
            except E.EngineError as err:
                raise ToolError(f"AUTO failed: {super(E.EngineError, err).__str__()}."
                                + hint + _log_hint(err.log)) from None
            used = {k: auto.get(k) for k in ("PARMIN", "PARMAX", "NMAX", "NORMMAX",
                                              "DS", "NTST")}
            log = m.log
        after = _auto_count(m)
        if after == before:
            raise ToolError("AUTO computed no points." + hint + _log_hint(log))
        step = _Step(code=code, start=start, values=eff_values,
                     parameter_set=eff_set, settings=eff_settings,
                     first=before, last=after, seed_options=dict(options or {}) if direct else None)
        entry.steps.append(step)
        out = _branch_report(d, m.variables, used, start)
        out = {"model": entry.name, **out}
        out["termination"] = d.termination
        out["partial"] = (None if d.termination in (None, "unknown") else
                          d.termination in ("corrector_failure", "numerical_failure", "cancelled"))
        out["csv"] = self._write_csv(entry, "continuation", _diagram_columns(d, m.variables))
        if direct:
            out["cycle_seed"] = asdict(seed)
            out["seed_csv"] = self._write_csv(entry, "cycle-seed",
                                              {k: seed_run[k] for k in seed_run.columns})
            out["next"].insert(0, "Compare the corrected orbits on finer meshes. "
                                   "A nearly closed guess can span several turns.")
        out["python"] = self._chain(entry)
        if notes:
            out["notes"] = notes
        return out

    def _chain(self, entry: _Entry, *tail: str) -> str:
        """The Python that repeats every AUTO step of a model in order."""
        lines = ["import xpplab as xs", entry.load_code]
        starts = sum(1 for s in entry.steps if s.start)
        if starts > 1:
            lines.append("defaults = {**m.parameters, **m.initial_conditions}")
            lines.append("solver_defaults = m.options")
        cur_vals: dict = {}
        cur_set = None
        cur_auto: dict = {}
        n_start = 0
        for k, s in enumerate(entry.steps, 1):
            if s.start:
                n_start += 1
                if n_start > 1:
                    lines.append("m.set(**defaults)")
                    lines.append("m.set_options(**solver_defaults)")
                    cur_vals, cur_set = {}, None
            if s.parameter_set and s.parameter_set != cur_set:
                lines.append(f"m.apply_set({s.parameter_set!r})")
                cur_set = s.parameter_set
            diff = {n: v for n, v in s.values.items() if cur_vals.get(n) != v}
            for n in cur_vals:
                if n not in s.values:
                    diff[n] = _default_of(entry, n)
            if diff:
                lines.append(f"m.set({_kwargs(diff)})")
            cur_vals = dict(s.values)
            adiff = {n: v for n, v in s.settings.items() if cur_auto.get(n) != v}
            for n in cur_auto:
                if n not in s.settings:
                    adiff[n] = entry.auto_defaults[n]
            if adiff:
                lines.append(f"m.auto.set({_kwargs(adiff)})")
            cur_auto = dict(s.settings)
            if s.seed_options is not None:
                if s.seed_options:
                    lines.append(f"m.set_options({_kwargs(s.seed_options)})")
                lines.append(f"seed_run{k} = m.run()")
                lines.append(f"seed{k} = m.auto.cycle_seed()")
            lines.append(f"d{k} = {s.code}")
        lines += tail
        return "\n".join(lines)

    # -- tools: analysis -------------------------------------------------------------

    @_guarded
    def spectrum(self, model: str, column: str, values: dict | None = None,
                 parameter_set: str | None = None, column2: str | None = None,
                 kind: str = "psd", length: int | None = None,
                 window: str = "hamming") -> dict:
        """Power spectral density (or cross spectrum, coherence) of a run."""
        from ..analysis import SPECTRA, WINDOWS
        if kind.lower() not in SPECTRA:
            raise ToolError("kind must be 'psd', 'cross' or 'coherence'")
        if window.lower() not in WINDOWS:
            raise ToolError(f"window must be one of {', '.join(WINDOWS)}")
        entry, notes = self._entry(model)
        m = entry.model
        with self._using(entry, values, parameter_set):
            sol = m.run()
            column = _match(column, [c for c in sol.columns], "column")
            if column2:
                column2 = _match(column2, [c for c in sol.columns], "column")
            tab = m.spectrum(column, column2, kind=kind, length=length,
                             window=window)
        x = tab[tab.columns[0]]
        y = tab[tab.columns[1]]
        out = {"model": entry.name, "kind": kind, "column": column,
               "rows": len(tab), "columns": tab.columns,
               "resolution": _r(x[1] - x[0]) if len(x) > 1 else None,
               "peaks": _peaks(x, y)}
        out["csv"] = self._write_csv(entry, "spectrum", {c: tab[c] for c in tab.columns})
        args = repr(column) + (f", {column2!r}" if column2 else "")
        opts = "".join(f", {k}={v!r}" for k, v in (("kind", kind), ("length", length),
                                                   ("window", window))
                       if v is not None and not (k == "kind" and v == "psd")
                       and not (k == "window" and v == "hamming"))
        out["python"] = self._snippet(entry, values, parameter_set, "m.run()",
                                      f"tab = m.spectrum({args}{opts})")
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def scientific_report(self, model: str, operation: str, options: dict | None = None,
                          values: dict | None = None, parameter_set: str | None = None) -> dict:
        """Run a named Rust analysis and save its source-identified report and replay."""
        methods = {"bvp_report", "lyapunov_spectrum", "phase_response", "phase_interaction", "phase_drift",
                   "hopf_criticality", "hopf_orbit", "poincare_section", "mimo_response",
                   "periodic_multiple", "periodic_collocation", "switch_period_doubling",
                   "switch_equilibrium", "extend_equilibrium_switch",
                   "trajectory_study", "convergence_study", "trajectory_statistics", "isochrons", "phase_amplitude",
                   "periodic_mesh_branch", "periodic_session", "resume_periodic_session"}
        if operation not in methods:
            raise ToolError("Unknown scientific operation. Choose one of " + ", ".join(sorted(methods)))
        entry, notes = self._entry(model, backend="rust")
        options = dict(options or {})
        if operation == "periodic_session" and options.get("path") is not None:
            raise ToolError("The MCP session saves its periodic checkpoint in the work folder")
        if operation == "resume_periodic_session" and not isinstance(options.get("session"), dict):
            raise ToolError("Supply the saved checkpoint object to resume this periodic session")
        with self._using(entry, values, parameter_set):
            report = getattr(entry.model, operation)(**options)
        path = self._output(entry.path, operation, "json")
        path.write_text(json.dumps(report, allow_nan=False, indent=2), encoding="utf-8")
        return {"model": entry.name, "report": report, "file": str(path), "notes": notes,
                "python": self._snippet(entry, values, parameter_set,
                                        f"report = m.{operation}(**{options!r})")}

    @_guarded
    def lyapunov_spectrum(self, model: str, duration: float = 100, transient: float = 20,
                          interval: float = 1, tolerance: float = 1e-9,
                          values: dict | None = None, parameter_set: str | None = None,
                          backend: str = "c", dt: float | None = None) -> dict:
        """Full finite-time Lyapunov spectrum and a CSV of cumulative estimates."""
        if backend == "rust":
            if tolerance != 1e-9:
                raise ToolError("Rust uses fixed-step tangent RK4; choose dt for its step size")
            return self.scientific_report(model, "lyapunov_spectrum", dict(duration=duration,
                                          interval=interval, transient=transient, dt=dt), values, parameter_set)
        if dt is not None or backend != "c":
            raise ToolError("Use backend='rust' for a fixed Lyapunov time step")
        entry, notes = self._entry(model)
        with self._using(entry, values, parameter_set):
            tab = entry.model.lyapunov_spectrum(duration, transient=transient,
                                                interval=interval, tolerance=tolerance)
        rates = [float(tab[c][-1]) for c in tab.columns if c.startswith("lambda")]
        out = {"model": entry.name, "exponents": rates, "duration": duration,
               "units": "per iteration" if tab.columns[0] == "iterations" else "per model time unit",
               "csv": self._write_csv(entry, "lyapunov-spectrum", {c: tab[c] for c in tab.columns}),
               "python": self._snippet(entry, values, parameter_set,
                                       f"tab = m.lyapunov_spectrum({duration!r}, transient={transient!r}, "
                                       f"interval={interval!r}, tolerance={tolerance!r})")}
        if "mean_divergence" in tab.columns:
            out["mean_divergence"] = float(tab["mean_divergence"][-1])
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def lyapunov(self, model: str, values: dict | None = None,
                 parameter_set: str | None = None) -> dict:
        """The largest Liapunov exponent along one run."""
        entry, notes = self._entry(model)
        m = entry.model
        with self._using(entry, values, parameter_set):
            sol = m.run()
            if sol.failure:
                raise ToolError(sol.failure)
            z = m.lyapunov()
        if z > 0.01:
            reading = ("positive: nearby trajectories separate, a sign of chaos; "
                       "confirm that it stays positive when total doubles")
        else:
            reading = ("zero or negative: no sign of chaos. A stable equilibrium "
                       "gives a clearly negative value; on a limit cycle the "
                       "exponent is 0 and the estimate comes out near zero "
                       "(simulate tells the two apart)")
        out = {"model": entry.name, "lyapunov": _r(z), "reading": reading,
               "run": [_r(sol.t[0]), _r(sol.t[-1])],
               "advice": "use a long run that has settled; skip the transient "
                         "with trans in values"}
        warnings = _run_warnings(sol)
        if warnings:
            out["warnings"] = warnings
        out["python"] = self._snippet(entry, values, parameter_set, "m.run()",
                                      "m.lyapunov()")
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def limit_cycle(self, model: str, values: dict | None = None,
                    parameter_set: str | None = None,
                    transient: float | None = None, variable: str | None = None,
                    period: float | None = None, backend="c", grid: int = 256,
                    tol: float = 1e-9) -> dict:
        """One period by C simulation or Rust phase-fixed shooting and Floquet analysis."""
        entry, notes = self._entry(model, backend=backend)
        m = entry.model
        if backend == "rust":
            if period is None or transient is not None or variable is not None:
                raise ToolError("Rust shooting needs a period guess and the initial state; transient and variable apply to C simulation")
            with self._using(entry, values, parameter_set):
                report = m.periodic_orbit(period, grid=grid, tol=tol)
            samples = report.pop("samples")
            columns = {"time": report.pop("times")}
            for i, name in enumerate(m.variables):
                columns[name] = [r[i] for r in samples]
            report.update(model=entry.name, points=len(samples),
                          csv=self._write_csv(entry, "rust-cycle", columns),
                          python=self._snippet(entry, values, parameter_set,
                              f"report = m.periodic_orbit({period!r}, grid={grid!r}, tol={tol!r})"))
            if notes:
                report["notes"] = notes
            return report
        if grid != 256 or tol != 1e-9:
            raise ToolError("Shooting grid and residual tolerance apply to the Rust backend")
        with self._using(entry, values, parameter_set):
            if variable:
                variable = _match(variable, m.variables, "variable")
            try:
                per, orbit = m.limit_cycle(transient=transient, variable=variable,
                                           period=period)
            except E.EngineError as err:
                raise ToolError(f"{super(E.EngineError, err).__str__()}. Check with "
                                f"simulate that the model oscillates for these "
                                f"values; a longer transient helps slow "
                                f"approaches.") from None
        summary = {v: {"min": _r(orbit[v].min()), "max": _r(orbit[v].max()),
                       "mean": _r(orbit[v].mean())} for v in m.variables[:MAX_SHOWN]}
        out = {"model": entry.name, "period": _r(per, 8),
               "frequency": _r(1.0 / per) if per else None,
               "cycle": summary, "points": len(orbit)}
        out["csv"] = self._write_csv(entry, "cycle", {k: orbit[k] for k in orbit.columns})
        args = _kwargs({k: v for k, v in (("transient", transient), ("variable", variable),
                                          ("period", period)) if v is not None})
        out["python"] = self._snippet(entry, values, parameter_set,
                                      f"period, orbit = m.limit_cycle({args})")
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def phase_response(self, model: str, values: dict | None = None,
                       parameter_set: str | None = None,
                       transient: float | None = None,
                       variable: str | None = None,
                       period: float | None = None) -> dict:
        """Infinitesimal phase response curves of a stable limit cycle."""
        entry, notes = self._entry(model)
        m = entry.model
        with self._using(entry, values, parameter_set):
            if variable:
                variable = _match(variable, m.variables, "variable")
            try:
                prc = m.phase_response(transient=transient, variable=variable,
                                       period=period)
            except E.EngineError as err:
                raise ToolError(f"{super(E.EngineError, err).__str__()}. The PRC "
                                f"needs a stable limit cycle: check with simulate "
                                f"or limit_cycle that the model oscillates for "
                                f"these values.") from None
        ph = prc["phase"]
        curves = {}
        for v in m.variables[:MAX_SHOWN]:
            z = prc[v]
            i, j = int(np.argmin(z)), int(np.argmax(z))
            scale = max(abs(z.max()), abs(z.min())) or 1.0
            curves[v] = {"min": _r(z[i]), "min_at_phase": _r(ph[i], 3),
                         "max": _r(z[j]), "max_at_phase": _r(ph[j], 3),
                         "type": "I (advances only)" if z.min() >= -0.05 * scale
                         else "II (advances and delays)"}
        out = {"model": entry.name, "period": _r(prc.period, 8),
               "units": "time advance per unit kick to each variable (divide by "
                        "the period for cycles)",
               "prc": curves, "points": len(prc)}
        out["csv"] = self._write_csv(entry, "prc", {k: prc[k] for k in prc.columns})
        args = _kwargs({k: v for k, v in (("transient", transient), ("variable", variable),
                                          ("period", period)) if v is not None})
        out["python"] = self._snippet(entry, values, parameter_set,
                                      f"prc = m.phase_response({args})",
                                      "prc.period, prc.to_pandas()")
        if notes:
            out["notes"] = notes
        return out

    def _phase_cycle(self, model, transient, variable, period):
        args = {"align": True}
        if transient is not None:
            args["transient"] = transient
        if variable is not None:
            args["variable"] = _match(variable, model.variables, "variable")
        if period is not None:
            args["period"] = period
        prc = model.phase_response(**args)
        return prc, f"prc = m.phase_response({_kwargs(args)})"

    @_guarded
    def asymptotic_phase(self, model: str, point: list | dict, *,
                         delta: float = 0.02, tmax: float = 100.0,
                         values: dict | None = None, parameter_set: str | None = None,
                         transient: float | None = None, variable: str | None = None,
                         period: float | None = None) -> dict:
        """The phase a point approaches on a stable limit cycle."""
        entry, notes = self._entry(model)
        with self._using(entry, values, parameter_set):
            prc, prepare = self._phase_cycle(entry.model, transient, variable, period)
            phase, elapsed = entry.model.asymptotic_phase(point, delta=delta, tmax=tmax)
        out = {"model": entry.name, "period": _r(prc.period, 12), "point": point,
               "phase": _r(phase, 12), "phase_units": "cycles from the first stored point",
               "elapsed": _r(elapsed, 12), "delta": delta}
        out["python"] = self._snippet(
            entry, values, parameter_set, prepare,
            f"phase, elapsed = m.asymptotic_phase({point!r}, delta={delta!r}, tmax={tmax!r})")
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def isochrons(self, model: str, *, count: int = 12, length: float = 1.0,
                  max_points: int = 600, max_periods: int = 0,
                  offset: float = 0.0, spacing: float = 0.0,
                  values: dict | None = None, parameter_set: str | None = None,
                  transient: float | None = None, variable: str | None = None,
                  period: float | None = None) -> dict:
        """Isochrons of a stable planar limit cycle, as polyline data."""
        entry, notes = self._entry(model)
        args = {"count": count, "length": length, "max_points": max_points,
                "max_periods": max_periods, "offset": offset, "spacing": spacing}
        with self._using(entry, values, parameter_set):
            prc, prepare = self._phase_cycle(entry.model, transient, variable, period)
            curves = entry.model.isochrons(**args)
        out = {"model": entry.name, "period": _r(prc.period, 12),
               "phase_units": "cycles from the first stored point",
               "floquet_multiplier": _r(curves.floquet_multiplier, 12),
               "count": count, "columns": curves.columns,
               "separator": "NaN rows separate curves",
               "csv": self._write_csv(entry, "isochrons", {c: curves[c] for c in curves.columns}),
               "python": self._snippet(entry, values, parameter_set, prepare,
                                       f"curves = m.isochrons({_kwargs(args)})")}
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def phase_model(self, model: str, coupling: list | dict, *,
                    values: dict | None = None, parameter_set: str | None = None,
                    transient: float | None = None, variable: str | None = None,
                    period: float | None = None) -> dict:
        """The phase reduction and locks of a weakly coupled pair."""
        entry, notes = self._entry(model)
        with self._using(entry, values, parameter_set):
            _, prepare = self._phase_cycle(entry.model, transient, variable, period)
            reduced = entry.model.phase_model(coupling)
        locks = [{"phase_difference": _r(p, 12), "stable": bool(s)}
                 for p, s in zip(reduced["locked"], reduced["stable"]) if np.isfinite(p)]
        out = {"model": entry.name, "period": _r(reduced.period, 12),
               "phase_units": "time", "stability": "for positive coupling strength",
               "locked_states": locks, "columns": reduced.columns,
               "csv": self._write_csv(entry, "phase-model", {c: reduced[c] for c in reduced.columns}),
               "python": self._snippet(entry, values, parameter_set, prepare,
                                       f"reduced = m.phase_model({coupling!r})")}
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def phase_locks(self, model: str, coupling: list | dict, *, strength: float, detuning: float = 0.0,
                    values: dict | None = None, parameter_set: str | None = None,
                    transient: float | None = None, variable: str | None = None,
                    period: float | None = None) -> dict:
        """Classify detuned phase locks using a one-period interaction function."""
        entry, notes = self._entry(model)
        strength, detuning = float(strength), float(detuning)
        with self._using(entry, values, parameter_set):
            _, prepare = self._phase_cycle(entry.model, transient, variable, period)
            reduced = entry.model.phase_model(coupling)
            locks = entry.model.phase_locks(reduced, strength=strength, detuning=detuning)
        stability = {1: "stable", -1: "unstable", 0: "nonhyperbolic"}
        phases = [{"phase_difference": float(p), "stability": stability[s]}
                  for p, s in zip(locks["locked"], locks["stability"]) if np.isfinite(p)]
        if phases:
            regime = "isolated locks"
        elif np.all(locks["drift"] == 0):
            regime = "all phases neutral"
        else:
            regime = "drifting"
        out = {"model": entry.name, "period": _r(reduced.period, 12), "strength": strength,
               "detuning": detuning, "phase_units": "cycles", "regime": regime,
               "locked_states": phases, "columns": locks.columns,
               "csv": self._write_csv(entry, "phase-locks", {c: locks[c] for c in locks.columns}),
               "python": self._snippet(entry, values, parameter_set, prepare,
                                       f"reduced = m.phase_model({coupling!r})",
                                       f"locks = m.phase_locks(reduced, strength={strength!r}, detuning={detuning!r})")}
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def fit(self, model: str, data: str, fit_variables: list[str],
            fit_parameters: list[str], columns: list[int] | None = None,
            values: dict | None = None, parameter_set: str | None = None,
            tolerance: float = 0.0, max_iterations: int = 0) -> dict:
        """Fit parameters and initial conditions to data (Levenberg-Marquardt)."""
        entry, notes = self._entry(model)
        m = entry.model
        p = Path(data).expanduser()
        if not p.is_absolute():
            p = self.cwd / p
        if not p.is_file():
            raise ToolError(f"no data file {data!r}: give a text file of rows, "
                            f"time first, then one column per measured quantity")
        try:
            rows = np.loadtxt(p, ndmin=2, delimiter=_delimiter(p))
        except ValueError as err:
            raise ToolError(f"cannot read {p.name} as numbers: {err}. Remove any "
                            f"header line.") from None
        fv = [_match(v, m.variables, "variable") for v in fit_variables]
        names = list(m.parameters) + m.variables
        fp = [_match(v, names, "parameter or variable") for v in fit_parameters]
        with self._using(entry, values, parameter_set):
            start = {n: _r(m.get(n)) for n in fp}
            before = _misfit(m, rows, fv, columns)
            fitted = m.fit(rows, variables=fv, parameters=fp, columns=columns,
                           tolerance=tolerance, max_iterations=max_iterations)
            after = _misfit(m, rows, fv, columns)
        out = {"model": entry.name, "data": str(p), "rows": int(rows.shape[0]),
               "start": start, "fitted": {k: _r(v, 8) for k, v in fitted.items()},
               "rms_error": {"before": _r(before), "after": _r(after)},
               "next": "pass the fitted values in values to use them in later calls"}
        args = f"variables={fv!r}, parameters={fp!r}"
        if columns:
            args += f", columns={list(columns)!r}"
        out["python"] = self._snippet(entry, values, parameter_set,
                                      f"fitted = m.fit({p.as_posix()!r}, {args})")
        if notes:
            out["notes"] = notes
        return out

    @contextmanager
    def _fit_source(self, model):
        """Keep inline model text separate from the live session cache."""
        if isinstance(model, str) and "\n" in model:
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "model.ode"
                path.write_bytes(_inline_bytes(model, "c"))
                yield path
        else:
            path, _ = self._resolve(model)
            yield path

    @_guarded
    def estimate_parameters(self, model: str, observations: list[dict], bounds: dict,
                            starts: list[dict], settings: dict | None = None,
                            held_out: list[dict] | None = None, loss: str = "linear",
                            f_scale: float = 1., perturbation: float = 0.,
                            known_noise: bool = False) -> dict:
        """Fit smooth forward RK4 records with optional SciPy and inspect local rank."""
        from ._estimate import publish

        try:
            with self._fit_source(model) as path:
                return publish(self.workdir, path, observations, [] if held_out is None else held_out,
                               bounds=bounds, starts=starts, settings={} if settings is None else settings,
                               loss=loss, f_scale=f_scale, perturbation=perturbation,
                               known_noise=known_noise)
        except (ImportError, RuntimeError, TypeError, OverflowError, np.linalg.LinAlgError) as err:
            raise ToolError(str(err)) from None

    @_guarded
    def calibrate(self, model: str, observations: list[dict], bounds: dict,
                  starts: list[dict], settings: dict | None = None,
                  held_out: list[dict] | None = None, loss: str = "linear",
                  f_scale: float = 1., perturbation: float = 0.,
                  known_noise: bool = False, max_starts: int | None = None) -> dict:
        """Fit smooth forward RK4 records with a checkpoint after each optimizer start."""
        from ._estimate import calibration_result, checkpoint

        try:
            with self._fit_source(model) as path:
                study = checkpoint(
                    self.workdir, path, observations, [] if held_out is None else held_out,
                    bounds=bounds, starts=starts, settings={} if settings is None else settings,
                    loss=loss, f_scale=f_scale, perturbation=perturbation,
                    known_noise=known_noise, max_starts=max_starts)
            report = calibration_result(study)
            report["python"] = ("from xpplab.calibration import read_calibration\n"
                                + self._read_study_code(study, "original", "read_calibration")
                                + f"\nstudy = original.replay(workdir={self.workdir.as_posix()!r})")
            return report
        except (ImportError, OSError, RuntimeError, TypeError, OverflowError, np.linalg.LinAlgError) as err:
            raise ToolError(str(err)) from None

    @_guarded
    def calibration_study(self, path: str, action: str = "inspect", other: str | None = None,
                          max_starts: int | None = None) -> dict:
        """Inspect, compare, replay or resume archived multistart calibration."""
        from ..calibration import read_calibration
        from ._estimate import calibration_result

        try:
            return self._study_action(path, action, other, read_calibration, calibration_result,
                                      max_starts=max_starts)
        except (ImportError, RuntimeError, TypeError, OverflowError, np.linalg.LinAlgError) as err:
            raise ToolError(str(err)) from None

    @_guarded
    def bvp(self, model: str, values: dict | None = None,
            parameter_set: str | None = None, backend: str = "c") -> dict:
        """Solve the model's boundary-value problem (shooting)."""
        if backend == "rust":
            return self.scientific_report(model,"bvp_report",{},values,parameter_set)
        entry, notes = self._entry(model, backend=backend)
        m = entry.model
        with self._using(entry, values, parameter_set):
            try:
                sol = m.bvp()
            except E.EngineError as err:
                raise ToolError(f"{super(E.EngineError, err).__str__()}. Shooting "
                                f"starts from the initial conditions: give a "
                                f"better guess in values, or check the bndry "
                                f"statements.") from None
            ics = {v: _r(m.get(v), 10) for v in m.variables}
        out = {"model": entry.name, "initial_conditions": _cap(ics),
               "t": [_r(sol.t[0]), _r(sol.t[-1])],
               "columns": {c: {"min": _r(sol[c].min()), "max": _r(sol[c].max()),
                               "final": _r(sol[c][-1])}
                           for c in sol.columns if c != "T"}}
        out["csv"] = self._write_csv(entry, "bvp", {k: sol[k] for k in sol.columns})
        out["python"] = self._snippet(entry, values, parameter_set, "sol = m.bvp()")
        if notes:
            out["notes"] = notes
        return out

    # -- tools: control design -----------------------------------------------------------

    def _lin(self, entry: _Entry, inputs, at, need_inputs: bool = True):
        """Linearise the model (inside ``_using``): the Linearization and the
        Python code that makes it."""
        m = entry.model
        if isinstance(inputs, str):
            inputs = [inputs]
        inputs = [_match(p, list(m.parameters), "parameter") for p in (inputs or [])]
        if need_inputs and not inputs:
            raise ToolError("give inputs=[...]: the parameters that act as "
                            f"controls (parameters: {', '.join(list(m.parameters)[:40])})")
        point = None
        if at:
            point = {_match(k, m.variables, "variable"): float(v)
                     for k, v in at.items()}
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            lin = m.linearize(at=point, inputs=inputs)
        code = "lin = m.linearize(" + _kwargs(
            {k: v for k, v in (("at", point), ("inputs", inputs)) if v}) + ")"
        return lin, code, [str(w.message) for w in caught]

    def _lin_head(self, entry: _Entry, lin) -> dict:
        return {"model": entry.name, "point": {k: _r(v, 8) for k, v in lin.point.items()},
                "inputs": lin.inputs, "residual": _r(lin.residual),
                "controllable": bool(lin.controllable), "rank": int(lin.rank),
                "discrete": bool(lin.discrete)}

    def _closed_loop(self, entry: _Entry, lin, K) -> dict:
        """Write the closed-loop model u = u0 - K (x - x*) to the work folder."""
        path = self._output(entry, "closed-loop", "ode")
        new = lin.closed_loop(K, path)
        new.close()
        return {"closed_loop_ode": str(path),
                "closed_loop_text": path.read_text(encoding="latin-1")}

    @_guarded
    def linearize(self, model: str, inputs: list[str] | None = None,
                  at: dict | None = None, values: dict | None = None,
                  parameter_set: str | None = None, backend="c") -> dict:
        """The linear system dx = A dx + B du at an equilibrium (or at ``at``),
        its eigenvalues and its controllability."""
        entry, notes = self._entry(model, backend=backend)
        if backend == "rust":
            if not inputs or len(inputs) != 1:
                raise ToolError("Rust linearization requires one parameter in inputs")
            m = entry.model
            with self._using(entry, values, parameter_set):
                point = dict(m.equilibrium().values) if at is None else dict(at)
                report = m.linearization_report(inputs[0], at=point)
            report.update(model=entry.name, inputs=inputs, point=point, A=report["a"],
                          B=[[v] for v in report["b"]], rank=report["controllability_rank"],
                          controllable=report["controllability_rank"] == len(m.variables),
                          eigenvalues=[mode["value"] for mode in report["modes"]],
                          python=self._snippet(entry, values, parameter_set,
                              f"report = m.linearization_report({inputs[0]!r}, at={point!r})"))
            cols = {"A_"+name: [row[j] for row in report["a"]] for j,name in enumerate(m.variables)}
            cols["B_"+inputs[0]] = report["b"]
            report["csv"] = self._write_csv(entry, "rust-linearize", cols)
            if notes:
                report["notes"] = notes
            return report
        with self._using(entry, values, parameter_set):
            lin, code, warns = self._lin(entry, inputs, at, need_inputs=False)
        out = self._lin_head(entry, lin)
        out.update({"A": _rmat(lin.A), "B": _rmat(lin.B),
                    "eigenvalues": _eigs(lin.eigenvalues),
                    "stable": _stable(lin.eigenvalues, lin.discrete)})
        if lin.inputs:
            out["controllability"] = _rmat(lin.controllability)
            out["singular_values"] = _rlist(lin.singular_values)
        else:
            out["hint"] = ("no inputs chosen: pass inputs=[...], the parameters "
                           "that act as controls, to test controllability")
        if not lin.controllable and lin.inputs:
            out["hint"] = (f"the pair (A, B) has rank {lin.rank} of "
                           f"{len(lin.point)}: poles of the uncontrollable part "
                           f"cannot be moved")
        if warns:
            out["warnings"] = warns
        path = self._output(entry, "linearize", "csv")
        lin.to_csv(path)
        out["csv"] = str(path)
        out["python"] = self._snippet(entry, values, parameter_set, code,
                                      "lin.A, lin.B, lin.eigenvalues, lin.controllable")
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def place_poles(self, model: str, inputs: list[str], poles: list,
                    at: dict | None = None, values: dict | None = None,
                    parameter_set: str | None = None) -> dict:
        """The feedback gain K that puts the closed-loop poles where asked,
        and the closed-loop model as .ode text."""
        entry, notes = self._entry(model)
        want = _poles(poles)
        with self._using(entry, values, parameter_set):
            lin, code, warns = self._lin(entry, inputs, at)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                K = lin.place_poles(want)
            warns += [str(w.message) for w in caught]
            loop = self._closed_loop(entry, lin, K)
        out = self._lin_head(entry, lin)
        got = np.linalg.eigvals(lin.A - lin.B @ K)
        out.update({"requested_poles": _eigs(want), "K": _rmat(K),
                    "closed_loop_eigenvalues": _eigs(got),
                    "control_law": _law(lin, K), **loop})
        if warns:
            out["warnings"] = warns
        out["python"] = self._snippet(
            entry, values, parameter_set, code,
            f"K = lin.place_poles({[complex(z) for z in want]!r})",
            f"closed = lin.closed_loop(K, {Path(loop['closed_loop_ode']).name!r})")
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def lqr(self, model: str, inputs: list[str], q=None, r=None,
            at: dict | None = None, values: dict | None = None,
            parameter_set: str | None = None) -> dict:
        """The optimal state feedback for the weights Q and R, its Riccati
        solution, closed-loop poles and the closed-loop model as .ode text."""
        entry, notes = self._entry(model)
        with self._using(entry, values, parameter_set):
            lin, code, warns = self._lin(entry, inputs, at)
            res = lin.lqr(q, r)
            loop = self._closed_loop(entry, lin, res.K)
        out = self._lin_head(entry, lin)
        out.update({"K": _rmat(res.K), "P": _rmat(res.P),
                    "closed_loop_eigenvalues": _eigs(res.poles),
                    "open_loop_eigenvalues": _eigs(lin.eigenvalues),
                    "Q": _rmat(res.Q), "R": _rmat(res.R),
                    "control_law": _law(lin, res.K), **loop})
        if warns:
            out["warnings"] = warns
        args = ", ".join(f"{k}={v!r}" for k, v in (("Q", q), ("R", r)) if v is not None)
        out["python"] = self._snippet(
            entry, values, parameter_set, code, f"res = lin.lqr({args})",
            f"closed = lin.closed_loop(res.K, {Path(loop['closed_loop_ode']).name!r})")
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def root_locus(self, model: str, parameter: str | None = None,
                   start: float | None = None, stop: float | None = None,
                   steps: int = 101, inputs: list[str] | None = None,
                   K: list | None = None, input: str | None = None,
                   state: str | None = None, at: dict | None = None,
                   values: dict | None = None,
                   parameter_set: str | None = None) -> dict:
        """The eigenvalues along a parameter (following the equilibrium), or
        along a feedback gain g in u = u0 - g K (x - x*)."""
        entry, notes = self._entry(model)
        m = entry.model
        if start is None or stop is None:
            raise ToolError("give start and stop: the range of the parameter, "
                            "or of the gain g when feeding back")
        if parameter and (inputs or input or K is not None or state):
            raise ToolError("give either parameter (a locus over a parameter) "
                            "or inputs with K (or input and state) (a locus "
                            "over a feedback gain), not both")
        steps = int(steps)
        if not 2 <= steps <= 5000:
            raise ToolError("steps must be between 2 and 5000")
        rng = (float(start), float(stop))
        with self._using(entry, values, parameter_set):
            if parameter:
                parameter = _match(parameter, list(m.parameters), "parameter")
                guess = ({_match(k, m.variables, "variable"): float(v)
                          for k, v in at.items()} if at else None)
                rl = m.root_locus(parameter, rng, steps, guess=guess)
                code = (f"rl = m.root_locus({parameter!r}, {rng!r}, {steps}"
                        + (f", guess={guess!r}" if guess else "") + ")")
                cols = None
            else:
                if state and input is None and inputs and len(inputs) == 1:
                    input = inputs[0]
                lin, lcode, warns = self._lin(entry, inputs or ([input] if input else []), at)
                if K is None:
                    if not (state and input):
                        raise ToolError("a locus over a feedback gain needs K "
                                        "(inputs x states) or input and state: "
                                        "u = -g * (that state)")
                    state = _match(state, list(lin.point), "variable")
                    input = _match(input, lin.inputs, "input")
                    Km = np.zeros((len(lin.inputs), len(lin.point)))
                    Km[lin.inputs.index(input), list(lin.point).index(state)] = 1.0
                else:
                    Km = np.atleast_2d(np.asarray(K, dtype=float))
                rl = lin.root_locus(Km, rng, steps)
                code = (lcode + f"\nrl = lin.root_locus({Km.tolist()!r}, "
                        f"{rng!r}, {steps})")
        cross = rl.crossings()
        out = {"model": entry.name, "over": rl.name, "steps": len(rl.values),
               "range": [_r(rl.values[0]), _r(rl.values[-1])],
               "branches": int(rl.poles.shape[1]),
               "start": _eigs(rl.poles[0]), "end": _eigs(rl.poles[-1]),
               "crossings": [{rl.name: _r(v, 8), "pole": [_r(z.real), _r(z.imag)]}
                             for v, z in cross],
               "stable_at_start": _stable(rl.poles[0], rl.discrete),
               "stable_at_end": _stable(rl.poles[-1], rl.discrete)}
        if not parameter and warns:
            out["warnings"] = warns
        cols = {rl.name: rl.values}
        for j, v in enumerate(rl.variables):
            cols[v] = rl.x[:, j]
        for b in range(rl.poles.shape[1]):
            cols[f"re{b + 1}"] = rl.poles[:, b].real
            cols[f"im{b + 1}"] = rl.poles[:, b].imag
        out["csv"] = self._write_csv(entry, "locus", cols)
        out["python"] = self._snippet(entry, values, parameter_set, code,
                                      "rl.values, rl.poles, rl.crossings()")
        if notes:
            out["notes"] = notes
        return out

    @_guarded
    def sensitivity(self, model: str, parameters: list[str] | None = None,
                    values: dict | None = None,
                    parameter_set: str | None = None) -> dict:
        """Sensitivities dx/dp along one run, from the variational equations."""
        entry, notes = self._entry(model)
        m = entry.model
        if not list(m.parameters):
            raise ToolError("the model has no parameters, so there is no "
                            "sensitivity to compute")
        names = ([_match(p, list(m.parameters), "parameter") for p in parameters]
                 if parameters else None)
        with self._using(entry, values, parameter_set):
            sens = m.sensitivity(names)
        summary, cols = {}, {"T": sens.t}
        for p in (names or list(m.parameters)):
            s = sens[p]
            per = {}
            for j, v in enumerate(sens.variables):
                x = s[:, j]
                k = int(np.argmax(np.abs(x))) if len(x) else 0
                per[v] = {"final": _r(x[-1]), "peak": _r(x[k]),
                          "peak_time": _r(sens.t[k])}
                cols[f"d{v}_d{p}"] = x
            summary[p] = per
        out = {"model": entry.name, "points": len(sens.t),
               "t": [_r(sens.t[0]), _r(sens.t[-1])],
               "meaning": "sensitivity[p][v] is dv/dp along the run (S = 0 at "
                          "the start): the change of v per unit change of p",
               "sensitivity": summary}
        out["csv"] = self._write_csv(entry, "sensitivity", cols)
        arg = repr(names) if names else ""
        out["python"] = self._snippet(entry, values, parameter_set,
                                      f"s = m.sensitivity({arg})",
                                      "s.t, s[" + repr((names or list(m.parameters))[0]) + "]")
        if notes:
            out["notes"] = notes
        return out

    # -- tools: plots --------------------------------------------------------------------

    def _figure(self, ncols: int = 1):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:
            raise ToolError("plots need matplotlib: pip install matplotlib "
                            "(it comes with xpplab[mcp])") from None
        fig, ax = plt.subplots(1, ncols, figsize=(7 if ncols == 1 else 11, 4.5))
        return plt, fig, ax

    def _save(self, plt, fig, entry_or_name, kind: str, fmt: str) -> str:
        fmt = fmt.lower()
        if fmt not in ("png", "svg"):
            plt.close(fig)
            raise ToolError("format must be 'png' or 'svg'")
        path = self._output(entry_or_name, kind, fmt)
        fig.tight_layout()
        fig.savefig(path, dpi=110)
        plt.close(fig)
        return str(path)

    @_guarded
    def plot_simulation(self, model: str, y: list[str] | None = None,
                        x: str = "T", values: dict | None = None,
                        parameter_set: str | None = None,
                        format: str = "png") -> dict:
        """Plot columns of a run against time (or against another column)."""
        entry, notes = self._entry(model)
        m = entry.model
        with self._using(entry, values, parameter_set):
            sol = m.run()
        cols = [c for c in sol.columns if c != "T"]
        y = [_match(c, cols + ["T"], "column") for c in (y or m.variables[:2])]
        x = _match(x, sol.columns, "column")
        plt, fig, ax = self._figure()
        sol.plot(*y, x=x, ax=ax)
        ax.set_title(entry.name)
        path = self._save(plt, fig, entry, "plot", format)
        args = ", ".join(repr(c) for c in y) + (f", x={x!r}" if x != "T" else "")
        return {"model": entry.name, "file": path, **({"notes": notes} if notes else {}),
                "python": self._snippet(entry, values, parameter_set,
                                        "import matplotlib.pyplot as plt",
                                        f"m.run().plot({args})",
                                        f"plt.savefig({Path(path).name!r})")}

    @_guarded
    def plot_phase_plane(self, model: str, x: str | None = None,
                         y: str | None = None, values: dict | None = None,
                         parameter_set: str | None = None,
                         xlim: list[float] | None = None,
                         ylim: list[float] | None = None,
                         nullclines: bool = True, field: bool = True,
                         trajectory: bool = True, format: str = "png") -> dict:
        """Phase plane: trajectory, nullclines, direction field, equilibrium."""
        entry, notes = self._entry(model)
        m = entry.model
        if len(m.variables) < 2:
            raise ToolError("a phase plane needs two variables")
        x = _match(x or m.variables[0], m.variables, "variable")
        y = _match(y or m.variables[1], m.variables, "variable")
        plt, fig, ax = self._figure()
        try:
            with self._using(entry, values, parameter_set), warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", RuntimeWarning)
                if m.get_option("METH") == "discrete":
                    notes.append("For maps, arrows follow F(x) - x, contours mark zero displacement "
                                 "in each coordinate and points are iterates. Saddle branches are forward only.")
                m.phase_plane(x, y, xlim=xlim, ylim=ylim, trajectory=trajectory,
                              nullclines=nullclines, field=field, ax=ax)
                notes.extend(str(w.message) for w in caught)
            ax.set_title(entry.name)
            path = self._save(plt, fig, entry, "phase", format)
        finally:
            plt.close(fig)
        kw = _kwargs({k: v for k, v in (("xlim", xlim), ("ylim", ylim))
                      if v is not None}
                     | {k: False for k, v in (("nullclines", nullclines),
                                              ("field", field),
                                              ("trajectory", trajectory)) if not v})
        return {"model": entry.name, "file": path, **({"notes": notes} if notes else {}),
                "python": self._snippet(entry, values, parameter_set,
                                        "import matplotlib.pyplot as plt",
                                        f"m.phase_plane({x!r}, {y!r}"
                                        + (f", {kw}" if kw else "") + ")",
                                        f"plt.savefig({Path(path).name!r})")}

    @_guarded
    def plot_bifurcation(self, model: str, y: str | None = None,
                         format: str = "png") -> dict:
        """Plot the AUTO diagram computed so far for a model."""
        entry, notes = self._entry(model)
        m = entry.model
        d = m.auto.diagram
        if not len(d):
            raise ToolError(f"no bifurcation diagram for {entry.name} yet: run "
                            f"continuation first (the diagram is kept until the "
                            f"model file changes)")
        if y and y.lower() not in ("norm", "period"):
            y = _match(y, m.variables, "variable")
        from ..auto import Diagram
        one = Diagram([p for p in d if not p.two_parameter], d.variables)
        two = Diagram([p for p in d if p.two_parameter], d.variables)
        if len(one) and len(two):
            # Branches against one parameter, curves in the parameter plane.
            plt, fig, (ax, ax2) = self._figure(ncols=2)
            one.plot(y, ax=ax)
            two.plot(ax=ax2)
            ax2.set_title("two-parameter curves")
            code = ["import matplotlib.pyplot as plt",
                    "from xpplab import Diagram",
                    "d = m.auto.diagram",
                    "fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.5))",
                    f"Diagram([p for p in d if not p.two_parameter], d.variables).plot({y!r}, ax=a1)",
                    "Diagram([p for p in d if p.two_parameter], d.variables).plot(ax=a2)"]
        else:
            plt, fig, ax = self._figure()
            d.plot(y, ax=ax)
            code = ["import matplotlib.pyplot as plt",
                    f"m.auto.diagram.plot({y!r})" if y else "m.auto.diagram.plot()"]
        ax.set_title(entry.name)
        path = self._save(plt, fig, entry, "diagram", format)
        return {"model": entry.name, "file": path, "points": len(d),
                "two_parameter_points": len(two),
                **({"notes": notes} if notes else {}),
                "python": self._chain(entry, *code,
                                      f"plt.savefig({Path(path).name!r})")}

    @_guarded
    def plot_table(self, csv_file: str, x: str | None = None,
                   y: list[str] | None = None, logy: bool = False,
                   title: str | None = None, format: str = "png") -> dict:
        """Plot columns of a CSV file (one this server wrote, or any other)."""
        p = Path(csv_file).expanduser()
        if not p.is_absolute():
            p = self.cwd / p
        if not p.is_file():
            raise ToolError(f"no file {csv_file!r}")
        with open(p, newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            rows = [r for r in reader if r]
        if not header or not rows:
            raise ToolError(f"{p.name} has no header line or no rows")
        data = {}
        for j, name in enumerate(header):
            col = []
            for r in rows:
                try:
                    col.append(float(r[j]))
                except (ValueError, IndexError):
                    col.append(float("nan"))
            data[name] = np.array(col)
        x = _match(x or header[0], header, "column")
        y = [_match(c, header, "column") for c in (y or [h for h in header if h != x][:1])]
        plt, fig, ax = self._figure()
        for c in y:
            ax.plot(data[x], data[c], label=c)
        ax.set_xlabel(x)
        if len(y) == 1:
            ax.set_ylabel(y[0])
        else:
            ax.legend()
        if logy:
            ax.set_yscale("log")
        ax.set_title(title or p.name)
        path = self._save(plt, fig, p.name, "table", format)
        return {"file": path, "python": "\n".join([
            "import pandas as pd, matplotlib.pyplot as plt",
            f"df = pd.read_csv({p.as_posix()!r})",
            f"df.plot(x={x!r}, y={y!r}" + (", logy=True" if logy else "") + ")",
            f"plt.savefig({Path(path).name!r})"])}


# -- helpers for the tools ---------------------------------------------------------

def _stopped_sweep_replay(call):
    """Preserve the measured prefix and the failed trial in both Range modes."""
    return (f"try:\n    measurements, snapshots = {call}\nexcept xs.SweepError as stopped:\n"
            "    measurements = stopped.measurements\n"
            "    snapshots = stopped.completed_diagnostics\n"
            "    completed_coordinates = stopped.completed_coordinates\n"
            "    failed_coordinates = stopped.coordinates\n"
            "    failed_diagnostics = stopped.diagnostics\n"
            "    failed_trajectory = stopped.trajectory\n"
            "    failure_reason = str(stopped)\n"
            "else:\n    raise RuntimeError('The replay completed a sweep that originally stopped early.')")


def _csv_cell(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    if isinstance(v, (bool, np.bool_)):
        return int(v)
    return repr(f) if math.isfinite(f) else str(f)


def _cap(d: dict, n: int = 60) -> dict:
    if len(d) <= n:
        return d
    out = dict(list(d.items())[:n])
    out["..."] = f"{len(d) - n} more"
    return out


def _auto_count(m) -> int:
    """Points in the model's AUTO diagram, without building them."""
    return m._engine.call("xppe_auto_count", check=False)


def _default_of(entry: _Entry, name: str):
    """A name's value in the model file: parameter, variable or option."""
    for k, v in entry.defaults.items():
        if _key(k) == _key(name):
            return v
    v = entry.options.get(_option_key(name))
    return v if isinstance(v, str) or v is None else float(v)


def _match(name: str, names: list[str], what: str) -> str:
    for n in names:
        if _key(n) == _key(name):
            return n
    raise ToolError(f"no {what} named {name!r}; the choices are "
                    f"{', '.join(names[:60])}")


def _compress(labels: list[int]) -> str:
    if len(labels) <= 20:
        return ", ".join(map(str, labels))
    return ", ".join(map(str, labels[:20])) + f", ... ({len(labels)} labels)"


def _delimiter(path: Path):
    head = path.read_text(errors="replace")[:2000]
    return "," if "," in head else None


def _log_hint(log: str) -> str:
    tail = [ln.strip() for ln in log.strip().splitlines() if ln.strip()][-4:]
    return ("\nEngine output (last lines):\n" + "\n".join(tail)) if tail else ""


def _downsample(sol, cols: list[str], points: int) -> dict:
    points = max(2, min(int(points), MAX_POINTS))
    n = len(sol)
    idx = np.unique(np.linspace(0, n - 1, min(points, n)).round().astype(int))
    return {c: _rlist(sol[c][idx]) for c in cols}


def _run_summary(sol, cols: list[str]) -> dict:
    summary = {}
    for c in cols:
        x = sol[c]
        stats = {"final": _r(x[-1])} if len(x) else {}
        finite = x[np.isfinite(x)]
        if len(finite):
            stats.update(min=_r(finite.min()), max=_r(finite.max()), mean=_r(finite.mean()))
        summary[c] = stats
    return {"points": len(sol), "t": [_r(sol.t[0]), _r(sol.t[-1])] if len(sol) else [],
            "columns": summary, "diagnostics": sol.diagnostics}


def _run_warnings(sol) -> list[str]:
    out = []
    data = np.column_stack([sol[c] for c in sol.columns])
    if not np.all(np.isfinite(data)):
        i = int(np.argmax(~np.all(np.isfinite(data), axis=1)))
        out.append(f"values are not finite from t={_r(sol.t[i])}: the solution "
                   f"blew up; check the equations, or try a smaller dt or "
                   f"meth='stiff'")
    if sol.failure:
        out.append(sol.failure)
    if sol.event:
        out.append(f"global event {sol.event} stopped the integration")
    return out


def _behaviour(sol, variables: list[str], discrete: bool) -> dict:
    """What the run does in the end: settles, oscillates, or neither."""
    n = len(sol)
    if n < 16:
        return {"kind": "too few points to tell"}
    if discrete:
        return {"kind": "map (look at the values directly)"}
    q = max(4, n // 4)
    rel = {}
    for v in variables:
        x = sol[v]
        if not np.all(np.isfinite(x)):
            return {"kind": "not finite"}
        span = float(np.ptp(x))
        tail = float(np.ptp(x[-q:]))
        floor = 1e-7 * max(1.0, float(np.max(np.abs(x))))
        rel[v] = 0.0 if tail <= floor else tail / span
    v = max(rel, key=rel.get)
    if rel[v] < 1e-4:
        return {"kind": "steady state", "note": "every variable has settled"}
    half = n // 2
    x = sol[v]
    try:
        per = _period(sol.t[half:], x[half:])
    except E.EngineError:
        return {"kind": "not settled",
                "note": "neither a steady state nor a regular oscillation in the "
                        "second half of the run: integrate longer, or compute "
                        "lyapunov to test for chaos"}
    a3 = float(np.ptp(x[-2 * q:-q]))
    a4 = float(np.ptp(x[-q:]))
    out = {"kind": "periodic", "period": _r(per), "variable": v,
           "amplitude": _r(a4)}
    if a3 > 0 and a4 < 0.9 * a3:
        out["kind"] = "damped oscillation"
        out["note"] = "the amplitude still decreases: it may settle to an equilibrium"
    elif a3 > 0 and a4 > 1.1 * a3:
        out["kind"] = "growing oscillation"
    return out


def _equilibrium_json(eq, origin) -> dict:
    ev = np.asarray(eq.eigenvalues)
    order = np.argsort(-np.abs(ev) if eq.discrete else -ev.real)
    shown = ev[order][:8]
    out = {"values": {k: float(v) for k, v in list(eq.values.items())[:60]},
           "stable": None if eq.stable is None else bool(eq.stable), "kind": eq.kind,
           "eigenvalues": [[float(z.real), float(z.imag)] for z in shown],
           "from": origin}
    if eq.evidence is not None:
        from .._equilibrium import evidence_record
        out["evidence"] = evidence_record(eq)
    if len(ev) > len(shown):
        key = "moduli" if eq.discrete else "real parts"
        out["eigenvalues_note"] = (f"Showing the {len(shown)} largest {key} of {len(ev)}. "
                                   f"The original spectrum has {eq.unstable_count} unstable signs.")
    if hasattr(eq, "stability"):
        out.update(stability=eq.stability, residual=eq.residual, iterations=eq.iterations,
                   jacobian=eq.jacobian.tolist())
    if eq.discrete:
        out["note"] = "a map: stable when every |eigenvalue| < 1"
    return out


def _peaks(freq, power, n: int = 3) -> list[dict]:
    f = np.asarray(freq, dtype=float)
    p = np.asarray(power, dtype=float)
    if len(p) < 3:
        return []
    idx = [i for i in range(1, len(p) - 1) if p[i] >= p[i - 1] and p[i] > p[i + 1]]
    idx.sort(key=lambda i: -p[i])
    return [{"frequency": _r(f[i]), "period": _r(1 / f[i]) if f[i] else None,
             "power": _r(p[i])} for i in idx[:n]]


def _misfit(m, rows, fv, columns) -> float:
    """Root-mean-square difference between the model and the data at the
    data times, with the model's current values."""
    cols = columns or list(range(2, 2 + len(fv)))
    t = rows[:, 0]
    keep = {}
    ics = {v: float(m.get(v)) for v in m.variables}
    old = {k: m.get_option(k) for k in ("TOTAL", "T0")}
    try:
        m.set_options(t0=float(t[0]), total=float(t[-1] - t[0]))
        sol = m.run()
        for v, c in zip(fv, cols):
            keep[v] = np.interp(t, sol.t, sol[v]) - rows[:, int(c) - 1]
    except Exception:
        return float("nan")
    finally:
        m.set(**ics)
        m.set_options(**old)
    err = np.concatenate(list(keep.values()))
    return float(np.sqrt(np.mean(err ** 2)))


def _regimes(grid, cols: dict, halves, v: str, lyap: bool) -> list[dict]:
    """Consecutive runs that behave alike, as ranges of the parameter."""
    amp = cols[f"{v}_max"] - cols[f"{v}_min"]
    big = float(np.nanmax(amp)) if np.any(np.isfinite(amp)) else 0.0
    labels = []
    for i in range(len(grid)):
        a = amp[i]
        mean = abs(0.5 * (cols[f"{v}_max"][i] + cols[f"{v}_min"][i]))
        a1, a2 = halves[i]
        if not np.isfinite(a):
            labels.append("not finite")
        elif a <= max(1e-6 * max(1.0, mean), 1e-3 * big):
            labels.append("steady")
        elif lyap and cols["lyapunov"][i] > 0.01:
            labels.append("chaotic")
        elif cols["cycles"][i] >= 3 and a2 < 0.9 * a1:
            labels.append("damped")
        elif np.isfinite(cols["period"][i]):
            labels.append("periodic")
        elif cols["cycles"][i] < 3:
            labels.append("oscillating, too few cycles")
        else:
            labels.append("irregular")
    out = []
    for i, lab in enumerate(labels):
        if out and out[-1]["regime"] == lab:
            out[-1]["to"] = _r(grid[i])
            out[-1]["_idx"].append(i)
        else:
            out.append({"regime": lab, "from": _r(grid[i]), "to": _r(grid[i]),
                        "_idx": [i]})
    for r in out:
        idx = r.pop("_idx")
        a = amp[idx]
        if r["regime"] != "steady":
            r["amplitude"] = [_r(np.nanmin(a)), _r(np.nanmax(a))]
        if r["regime"] == "periodic":
            per = cols["period"][idx]
            r["period"] = [_r(np.nanmin(per)), _r(np.nanmax(per))]
        if r["regime"] == "steady":
            r[f"{v}"] = [_r(np.nanmin(cols[f"{v}_max"][idx])),
                         _r(np.nanmax(cols[f"{v}_max"][idx]))]
    return out


def _diagram_columns(d, variables: list[str]) -> dict:
    pts = list(d)
    cols: dict = {
        "label": [p.label for p in pts], "type": [p.type for p in pts],
        "branch": [p.branch for p in pts], "point": [p.point for p in pts],
        "stable": [int(p.stable) for p in pts],
        "periodic": [int(p.periodic) for p in pts],
        "auto_row": [p.index + 1 for p in pts],
        "auto_traversal": [i for i, run in enumerate(d.traversals(), 1) for _ in run],
        "auto_stability": [p.stability_description for p in pts],
        "auto_termination": [p.termination or "" for p in pts]}
    par = pts[0].parameter
    cols[par] = [p.value for p in pts]
    p2 = next((p.parameter2 for p in pts if p.two_parameter and p.parameter2), None)
    if p2:
        cols[p2] = [p.value2 if p.value2 is not None else float("nan") for p in pts]
    cols["norm"] = [p.norm for p in pts]
    cols["period"] = [p.period for p in pts]
    for v in variables[:20]:
        cols[f"{v}_max"] = [p.umax[v] for p in pts]
        cols[f"{v}_min"] = [p.umin[v] for p in pts]
    return cols


def _state(p, variables: list[str]) -> dict:
    if p.periodic:
        return {"max": {v: _r(p.umax[v]) for v in variables[:MAX_SHOWN]},
                "min": {v: _r(p.umin[v]) for v in variables[:MAX_SHOWN]}}
    return {"state": {v: _r(p.u0[v]) for v in variables[:MAX_SHOWN]}}


def _cycle_evidence(p):
    data = asdict(p.floquet)
    data["issues"] = list(data["issues"])
    return {"index": p.index, "label": p.label, "raw_stable": bool(p.stable),
            "classification": p.stability_description, **data}


def _cycle_summary(points):
    issues, first = {}, {}
    nearest = None
    checked = unclassified = verified = 0
    for p in points:
        f = p.floquet
        if f is None:
            continue
        checked += 1
        unclassified += bool(f.flags)
        verified += f.variation is not None
        for issue in f.issues:
            issues[issue] = issues.get(issue, 0) + 1
            first.setdefault(issue, p)
        if f.gap is not None and (nearest is None or f.gap < nearest.floquet.gap):
            nearest = p
    if not checked:
        return None
    return {"rows": checked, "unclassified": unclassified,
            "variational_checks": verified, "issue_counts": issues,
            "first_by_issue": {k: _cycle_evidence(p) for k, p in first.items()},
            "smallest_gap": None if nearest is None else _cycle_evidence(nearest),
            "guidance": ("Inspect point.floquet on the replayed diagram. Refine NTST or NCOL "
                         "and compare individual complex multipliers at the same parameter. "
                         "A zero mask alone does not establish convergence.")}


def _branch_report(d, variables: list[str], used: dict, start: bool) -> dict:
    """A compact account of newly computed points: what the branch is, where
    it is stable, its special points (each once), and why it ended."""
    pts = list(d)
    two = any(p.two_parameter for p in pts)
    periodic = any(p.periodic for p in pts)
    par = pts[0].parameter
    vals = np.array([p.value for p in pts])
    report: dict = {"branch": {
        "kind": ("two-parameter curve" if two else
                 "periodic orbits" if periodic else "steady states"),
        "parameter": par, "points": len(pts),
        "range": [_r(vals.min()), _r(vals.max())]}}
    if two:
        p2 = next((p.parameter2 for p in pts if p.parameter2), None)
        v2 = np.array([p.value2 for p in pts if p.value2 is not None])
        report["branch"]["second_parameter"] = p2
        if len(v2):
            report["branch"]["second_range"] = [_r(v2.min()), _r(v2.max())]
    if periodic:
        per = np.array([p.period for p in pts if p.periodic])
        report["branch"]["period_range"] = [_r(per.min()), _r(per.max())]
        evidence = _cycle_summary(pts)
        if evidence is not None:
            report["floquet"] = evidence

    # Include the original zero-based indices for disambiguating arms
    # sharing a branch number. Do not infer a stop from an EP label.
    runs = d.traversals()
    report["traversal_count"] = len(runs)
    report["traversals"] = [
        {"branch": run[0].branch, "first_index": run[0].index,
         "last_index": run[-1].index, "points": len(run),
         "from": run[0].value, "to": run[-1].value,
         "fixed_parameters": run[0].fixed_parameters,
         "termination": run.termination,
         "unclassified": sum(p.stability_description == "unknown" for p in run)}
        for run in runs[:32]]
    if len(runs) > 32:
        report["traversals_note"] = "First 32 runs shown. Use d.traversals() on the replayed diagram."

    # Special points, each listed once with how often AUTO passed it. On a
    # closed loop of orbits AUTO detects the same fold again on every lap,
    # a little elsewhere each time, hence tolerances relative to the branch.
    tol_v = 1e-3 * max(float(np.ptp(vals)), 1e-12)
    v2s = np.array([p.value2 for p in pts if p.value2 is not None] or [0.0])
    tol_v2 = 1e-3 * max(float(np.ptp(v2s)), 1e-12)
    pers = np.array([p.period for p in pts if p.periodic] or [0.0])
    tol_p = 2e-2 * max(float(np.ptp(pers)), 1e-12)

    def same(g, p):
        q = g["_point"]
        return (q.type == p.type and q.periodic == p.periodic
                and q.two_parameter == p.two_parameter
                and abs(q.value - p.value) <= tol_v
                and (not p.two_parameter or q.value2 is None or p.value2 is None
                     or abs(q.value2 - p.value2) <= tol_v2)
                and (not p.periodic or abs(q.period - p.period) <= tol_p))

    groups: list[dict] = []
    for p in d.special():
        g = next((g for g in groups if same(g, p)), None)
        if g:
            g["labels"].append(p.label)
            continue
        e = {"_point": p, "label": p.label, "type": p.type,
             "what": TYPE_NAMES.get(p.type, p.type) + (
                 " of periodic orbits" if p.periodic and p.type == "LP" else ""),
             par: _r(p.value, 8)}
        if p.two_parameter and p.parameter2:
            e[p.parameter2] = _r(p.value2, 8)
        e["stable"] = None if p.stability_description == "unknown" else bool(p.stable)
        if p.periodic:
            e["period"] = _r(p.period)
            if p.floquet is not None:
                e["floquet"] = _cycle_evidence(p)
        elif p.type == "HB" and p.period > 0:
            e["period_at_onset"] = _r(p.period)
        if not two:
            e.update(_state(p, variables))
        e["continue_with"] = list(_continuation_actions(p))
        if p.type == "BP" and p.type_code % 10 == 1 and "switch" in e["continue_with"]:
            e["continue_with"].remove("switch")
        e["labels"] = [p.label]
        groups.append(e)
    repeats = 0
    for g in groups:
        g.pop("_point")
        if len(g["labels"]) == 1:
            g.pop("labels")
        else:
            repeats = max(repeats, len(g["labels"]))
            g["labels"] = _compress(g["labels"])
    if len(groups) > 15:
        report["special_points"] = groups[:15]
        report["special_points_note"] = (f"{len(groups)} distinct special points; "
                                         f"the CSV has every point")
    else:
        report["special_points"] = groups

    # Do not borrow the next point's spectrum at a restart. AUTO can
    # traverse both directions of a switched branch with the same number.
    if not two:
        segs = []
        for k, p in enumerate(pts):
            stable = None if p.stability_description == "unknown" else bool(p.stable)
            adjacent = k > 0 and p._follows(pts[k - 1])
            if adjacent and segs[-1]["stable"] == stable:
                segs[-1]["to"] = _r(p.value)
                if p.periodic:
                    segs[-1]["_per"].append(p.period)
            else:
                segs.append({"branch": p.branch, "from": _r(p.value), "to": _r(p.value),
                             "stable": stable,
                             "_per": [p.period] if p.periodic else []})
        for s in segs:
            per = s.pop("_per")
            if per:
                s["period"] = [_r(min(per)), _r(max(per))]
        if len(segs) > 12:
            report["stability"] = segs[:12]
            report["stability_note"] = f"{len(segs)} segments; the CSV has every point"
        else:
            report["stability"] = segs

    # An EP is also used for starts. Only the native driver knows which
    # condition fired, particularly when several limits coincide.
    report["branch"]["start"] = _r(pts[0].value, 8)
    reasons = {
        "parameter_min": "reached parmin", "parameter_max": "reached parmax",
        "norm_min": "reached normmin", "norm_max": "reached normmax",
        "step_limit": "reached nmax steps", "user_target": "reached a user target",
        "corrector_failure": ("AUTO failed to converge here: reduce ds and dsmax, or "
                              "raise ntst for periodic orbits"),
        "cancelled": "cancelled",
    }
    endings = []
    for p in pts:
        if not (p.termination or p.type == "MX" or
                (p.type == "EP" and abs(p.point) > 1 and p.label)):
            continue
        code = p.termination or ("corrector_failure" if p.type == "MX" else None)
        end = {"label": p.label, "type": p.type, par: _r(p.value, 8),
               "branch": p.branch, "point": p.point, "termination": code,
               "reason": reasons.get(code, "endpoint reason unavailable")}
        if p.two_parameter and p.parameter2:
            end[p.parameter2] = _r(p.value2, 8)
        if (p.periodic or p.hopf_curve) and p.period > 0:
            end["period"] = _r(p.period, 8)
        if p.floquet is not None:
            end["floquet"] = _cycle_evidence(p)
        if p.two_parameter:
            end["continue_with"] = list(_continuation_actions(p))
            end["curve_restart"] = p.curve_restart
        endings.append(end)
    report["ends"] = endings
    regular = [p.label for p in d.labelled() if p.type == ""]
    if regular:
        report["regular_labels"] = _compress(regular)

    advice = []
    if repeats >= 3:
        advice.append(f"AUTO went round a closed loop of orbits (special points "
                      f"repeat up to {repeats} times) until nmax: set a smaller "
                      f"nmax in settings")
    last = pts[-1]
    if last.curve_restart:
        advice.append(f"continuation(model, from_label={last.label}, action='resume') "
                      f"keeps the {last.curve_restart} on {last.parameter}, {last.parameter2}. "
                      "Check the first steps. Reverse the sign of ds if the run retraces the arc.")
    if (len(variables) == 2 and last.hopf_curve and last.label and last.type != "MX"
            and len(pts) >= 7 and last.period >= 2 * pts[0].period > 0):
        advice.append(f"continuation(model, from_label={last.label}, action='double-zero') "
                      "checks for a local double-zero limit as the frequency falls. "
                      "A long period alone does not establish a bifurcation.")
    if any(e["type"] == "MX" for e in endings):
        advice.append("the branch stopped on a convergence failure (MX)")
    if start and not two and len(pts) > 1:
        first = pts[0].value
        if pts[1].value > first and vals.min() >= first and first > used["PARMIN"]:
            advice.append(f"the branch went towards larger {par} from {_r(first)}; "
                          f"run again with a negative ds in settings to cover "
                          f"{par} < {_r(first)}")
        elif pts[1].value < first and vals.max() <= first and first < used["PARMAX"]:
            advice.append(f"the branch went towards smaller {par} from {_r(first)}; "
                          f"run again with a positive ds to cover {par} > {_r(first)}")
    windows = d.hopf_brackets()
    if windows:
        unlabelled = [b for b in windows if b.label is None]
        report["hopf_brackets"] = {
            "count": len(windows), "without_label": len(unlabelled),
            "intervals": [dict(asdict(b), row=b.last + 1) for b in windows[:32]],
            "note": "First 32 measured sign changes of oscillatory pairs. First and last are "
                    "zero-based indices. Use row (one-based auto_row) to check a candidate. "
                    "Phases can be folded. A bracket alone does not establish a Hopf bifurcation."}
        candidate = (unlabelled or windows)[0]
        advice.append(f"continuation(model, row={candidate.last + 1}, action='refine-hopf') "
                      "checks the equilibrium, rate slope and remaining spectrum separately "
                      "from the AUTO labels.")
    hb = [g for g in groups if g["type"] == "HB"]
    if hb:
        advice.append(f"continuation(model, from_label={hb[0]['label']}, "
                      f"action='periodic') follows the limit cycles born at "
                      f"that Hopf point (raise ntst for spiky orbits)")
    lp = [g for g in groups if g["type"] == "LP" and not periodic]
    if lp and not two:
        advice.append(f"continuation(model, from_label={lp[0]['label']}, "
                      f"action='two-parameter', second_parameter=...) traces the "
                      f"fold in two parameters")
    advice.append("plot_bifurcation(model) draws the whole diagram")
    report["next"] = advice
    return report
