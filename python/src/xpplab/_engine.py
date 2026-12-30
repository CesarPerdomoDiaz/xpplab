"""Low-level access to the XPPAUT engine library (engine/api/xppe.h).

XPPAUT keeps its state in global variables, so one loaded copy of the
engine library holds one model. Each Engine therefore loads its own private
copy of the library file. The copies are independent: several models can
be open at once, and closing one frees its memory.
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

__all__ = ["Engine", "EngineError", "find_engine_library"]

API_VERSION = 38
_ADDED_IN = {"xppe_lyapunov_spectrum": 29, "xppe_delay_roots": 30,
             "xppe_auto_termination": 31, "xppe_auto_point_termination": 32,
             "xppe_auto_point_stability": 32, "xppe_equilibrium_check": 33,
             "xppe_checked_equilibrium_sweep": 34, "xppe_auto_point_restart": 35,
             "xppe_get_option": 36, "xppe_set_option": 36,
             "xppe_auto_seed": 37, "xppe_shoot_starts": 38}

OK = 0
ERR_STATE = -1
ERR_LOAD = -2
ERR_FATAL = -3
ERR_NAME = -4
ERR_RANGE = -5
ERR_NUMERIC = -6
ERR_BOUND = -7

VARIABLES = 0
PARAMETERS = 1
COLUMNS = 2
SETS = 3

AUTO_U0 = 0
AUTO_UMAX = 1
AUTO_UMIN = 2
AUTO_UMEAN = 3
AUTO_EIG_RE = 4
AUTO_EIG_IM = 5
AUTO_PARAMS = 6
AUTO_HOPF = 7
AUTO_DOUBLE_ZERO = 8
AUTO_MODEL_PARAMS = 9
AUTO_FLOQUET = 10
FL_COUNT = 7
AUTO_VARIATIONAL = 11
VAR_COUNT = 10
AUTO_PHASE_READY = 12
AUTO_HB_WINDOW = 13
AUTO_HB_CHECK = 14
HW_FIELDS = 12
HC_POINT = 15
AUTO_HOPF_CURVE = 3  # xppe_auto_point_info.two_parameter for a Hopf curve

_ERROR_NAMES = {
    ERR_STATE: "state",
    ERR_LOAD: "load",
    ERR_FATAL: "fatal",
    ERR_NAME: "name",
    ERR_RANGE: "range",
    ERR_NUMERIC: "numeric",
    ERR_BOUND: "bound",
}


class EngineError(RuntimeError):
    """An error reported by the XPPAUT engine.

    The message says what went wrong and ends with the last lines XPPAUT
    printed, which usually explain it: a syntax error in the model file
    names the formula, for example.

    Attributes:
        code (int): the engine's error code, negative.
        kind (str): the code in words: ``"load"``, ``"name"``,
            ``"range"``, ``"numeric"``, ``"bound"``, ``"state"`` or ``"fatal"``.
        log (str): everything the engine printed during the failing call.
        diagnostics (dict | None): the engine's run snapshot for a failed
            ordinary integration, when available.

    Examples:
        >>> try:
        ...     xs.Model.from_text("x' = -a*x\\ndone\\n")
        ... except xs.EngineError as e:
        ...     print(e.kind)
        ...     print(e.log.strip())
        load
        illegal expression: A
        -A*X
         ^
        A
        ERROR compiling X'

    See also:
        [`Model.log`][xpplab.Model.log].
    """

    def __init__(self, message: str, code: int = 0, log: str = ""):
        super().__init__(message)
        self.code = code
        self.kind = _ERROR_NAMES.get(code, "error")
        self.log = log
        self.diagnostics = None

    def __str__(self) -> str:
        text = super().__str__()
        if self.log.strip():
            tail = "\n".join(self.log.strip().splitlines()[-12:])
            text += "\n\nEngine output (last lines):\n" + tail
        return text


class AutoPointInfo(ctypes.Structure):
    _fields_ = [
        ("branch", ctypes.c_int),
        ("point", ctypes.c_int),
        ("type", ctypes.c_int),
        ("label", ctypes.c_int),
        ("stable", ctypes.c_int),
        ("periodic", ctypes.c_int),
        ("two_parameter", ctypes.c_int),
        ("par1_slot", ctypes.c_int),
        ("par2_slot", ctypes.c_int),
        ("par1", ctypes.c_double),
        ("par2", ctypes.c_double),
        ("norm", ctypes.c_double),
        ("period", ctypes.c_double),
        ("type_name", ctypes.c_char * 4),
    ]


class AniItem(ctypes.Structure):
    """One shape of an animation frame (xppe_ani_item in xppe.h)."""
    _fields_ = [
        ("shape", ctypes.c_int),
        ("command", ctypes.c_int),
        ("filled", ctypes.c_int),
        ("x1", ctypes.c_double),
        ("y1", ctypes.c_double),
        ("x2", ctypes.c_double),
        ("y2", ctypes.c_double),
        ("color", ctypes.c_int),
        ("level", ctypes.c_double),
        ("thickness", ctypes.c_int),
        ("trail", ctypes.c_int),
        ("font_size", ctypes.c_int),
        ("serif", ctypes.c_int),
        ("text", ctypes.c_char * 128),
    ]


def _library_name() -> str:
    if sys.platform == "win32":
        return "libxppe.dll"
    if sys.platform == "darwin":
        return "libxppe.dylib"
    return "libxppe.so"


def find_engine_library() -> Path:
    """The path of the engine library, XPPAUT compiled as a shared
    library, that each [`Model`][xpplab.Model] loads.

    The environment variable ``XPPLAB_ENGINE`` wins. Otherwise the copy
    installed inside the package is used, then a development build in the
    repository's ``build`` folder.

    Returns:
        The library's path.

    Raises:
        EngineError: no library was found.

    Examples:
        >>> xs.find_engine_library().name in ("libxppe.dll", "libxppe.so", "libxppe.dylib")
        True

    See also:
        [Installation](../install.md).
    """
    env = os.environ.get("XPPLAB_ENGINE")
    if env:
        return Path(env)
    here = Path(__file__).resolve().parent
    candidates = [here / "_lib" / _library_name()]
    repo = here.parents[2]
    candidates += [repo / d / "engine" / _library_name()
                   for d in ("build", "build-release", "build-debug")]
    for c in candidates:
        if c.exists():
            return c
    raise EngineError(
        "the XPP Lab engine library was not found; set XPPLAB_ENGINE "
        "to the path of " + _library_name())


class SourceSpan(ctypes.Structure):
    _fields_ = [("start", ctypes.c_size_t), ("end", ctypes.c_size_t)]

    def bounds(self):
        return self.start, self.end


class SourceField(ctypes.Structure):
    _fields_ = [("name", SourceSpan), ("value", SourceSpan)]


class SourceItem(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_int), ("span", SourceSpan),
                ("first_line", ctypes.c_size_t), ("line_count", ctypes.c_size_t),
                ("field_count", ctypes.c_size_t)]


_SIGNATURES = {
    "xppe_api_version": ([], ctypes.c_int),
    "xppe_version": ([], ctypes.c_char_p),
    "xppe_load": ([ctypes.c_char_p, ctypes.c_int,
                   ctypes.POINTER(ctypes.c_char_p)], ctypes.c_int),
    "xppe_log": ([], ctypes.c_char_p),
    "xppe_error": ([], ctypes.c_char_p),
    "xppe_model_parse": ([ctypes.c_char_p, ctypes.c_size_t,
                          ctypes.POINTER(ctypes.c_void_p)], ctypes.c_int),
    "xppe_model_free": ([ctypes.c_void_p], None),
    "xppe_model_text": ([ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t)], ctypes.c_void_p),
    "xppe_model_items": ([ctypes.c_void_p], ctypes.c_size_t),
    "xppe_model_item": ([ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(SourceItem)], ctypes.c_int),
    "xppe_model_field": ([ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                          ctypes.POINTER(SourceField)], ctypes.c_int),
    "xppe_model_revision": ([ctypes.c_void_p], ctypes.c_uint64),
    "xppe_model_edit_number": ([ctypes.c_void_p, ctypes.c_uint64, ctypes.c_int,
                                ctypes.c_char_p, ctypes.c_char_p], ctypes.c_int),
    "xppe_model_insert": ([ctypes.c_void_p, ctypes.c_uint64, ctypes.c_char_p], ctypes.c_int),
    "xppe_model_remove": ([ctypes.c_void_p, ctypes.c_uint64, ctypes.c_int, ctypes.c_char_p], ctypes.c_int),
    "xppe_model_inline_parameter": ([ctypes.c_void_p, ctypes.c_uint64, ctypes.c_char_p], ctypes.c_int),
    "xppe_model_rename": ([ctypes.c_void_p, ctypes.c_uint64, ctypes.c_int, ctypes.c_char_p,
                            ctypes.c_char_p], ctypes.c_int),
    "xppe_model_edit_expression": ([ctypes.c_void_p, ctypes.c_uint64, ctypes.c_size_t,
                                    ctypes.c_char_p], ctypes.c_int),
    "xppe_model_undo": ([ctypes.c_void_p, ctypes.c_uint64], ctypes.c_int),
    "xppe_model_redo": ([ctypes.c_void_p, ctypes.c_uint64], ctypes.c_int),
    "xppe_count": ([ctypes.c_int], ctypes.c_int),
    "xppe_name": ([ctypes.c_int, ctypes.c_int], ctypes.c_char_p),
    "xppe_get": ([ctypes.c_char_p, ctypes.POINTER(ctypes.c_double)],
                 ctypes.c_int),
    "xppe_set": ([ctypes.c_char_p, ctypes.c_char_p], ctypes.c_int),
    "xppe_get_option": ([ctypes.c_char_p, ctypes.POINTER(ctypes.c_double)], ctypes.c_int),
    "xppe_set_option": ([ctypes.c_char_p, ctypes.c_char_p], ctypes.c_int),
    "xppe_set_number": ([ctypes.c_char_p, ctypes.c_double], ctypes.c_int),
    "xppe_apply_set": ([ctypes.c_char_p], ctypes.c_int),
    "xppe_run": ([], ctypes.c_int),
    "xppe_run_diagnostics": ([ctypes.c_void_p], ctypes.c_char_p),
    "xppe_rows": ([], ctypes.c_int),
    "xppe_column": ([ctypes.c_int, ctypes.POINTER(ctypes.c_double),
                     ctypes.c_int], ctypes.c_int),
    "xppe_equilibrium": ([ctypes.POINTER(ctypes.c_double)] * 3, ctypes.c_int),
    "xppe_equilibrium_check": ([ctypes.POINTER(ctypes.c_double)] * 6 + [ctypes.c_int], ctypes.c_int),
    "xppe_rhs": ([ctypes.c_double, ctypes.POINTER(ctypes.c_double),
                  ctypes.POINTER(ctypes.c_double)], ctypes.c_int),
    "xppe_columns_at": ([ctypes.c_double, ctypes.POINTER(ctypes.c_double),
                         ctypes.POINTER(ctypes.c_double), ctypes.c_int],
                        ctypes.c_int),
    "xppe_flag_count": ([], ctypes.c_int),
    "xppe_flag_condition": ([ctypes.c_int, ctypes.POINTER(ctypes.c_int)],
                            ctypes.c_char_p),
    "xppe_halt_flag": ([], ctypes.c_int),
    "xppe_manifold_count": ([], ctypes.c_int),
    "xppe_manifold": ([ctypes.c_int, ctypes.POINTER(ctypes.c_int)], ctypes.c_int),
    "xppe_equilibrium_sweep": ([ctypes.c_char_p, ctypes.POINTER(ctypes.c_double),
                                ctypes.c_int, ctypes.POINTER(ctypes.c_double)],
                               ctypes.c_int),
    "xppe_checked_equilibrium_sweep": ([ctypes.c_char_p, ctypes.POINTER(ctypes.c_double),
                                        ctypes.c_int, ctypes.POINTER(ctypes.c_double)],
                                       ctypes.c_int),
    "xppe_find_equilibria": ([ctypes.c_int, ctypes.c_double,
                              ctypes.POINTER(ctypes.c_double),
                              ctypes.POINTER(ctypes.c_double)], ctypes.c_int),
    "xppe_found_equilibrium": ([ctypes.c_int] + [ctypes.POINTER(ctypes.c_double)] * 3,
                               ctypes.c_int),
    "xppe_linearize": ([ctypes.POINTER(ctypes.c_double), ctypes.c_int,
                        ctypes.POINTER(ctypes.c_char_p), ctypes.c_double]
                       + [ctypes.POINTER(ctypes.c_double)] * 4, ctypes.c_int),
    "xppe_eigenvalues": ([ctypes.c_int] + [ctypes.POINTER(ctypes.c_double)] * 3,
                         ctypes.c_int),
    "xppe_eigenvector": ([ctypes.c_int, ctypes.POINTER(ctypes.c_double),
                          ctypes.c_double, ctypes.POINTER(ctypes.c_double)],
                         ctypes.c_int),
    "xppe_controllability": ([ctypes.c_int, ctypes.c_int,
                              ctypes.POINTER(ctypes.c_double),
                              ctypes.POINTER(ctypes.c_double), ctypes.c_double,
                              ctypes.POINTER(ctypes.c_double),
                              ctypes.POINTER(ctypes.c_double)], ctypes.c_int),
    "xppe_place_poles": ([ctypes.c_int, ctypes.c_int]
                         + [ctypes.POINTER(ctypes.c_double)] * 5, ctypes.c_int),
    "xppe_closed_loop": ([ctypes.c_char_p, ctypes.c_int,
                          ctypes.POINTER(ctypes.c_char_p),
                          ctypes.POINTER(ctypes.c_double), ctypes.c_int,
                          ctypes.POINTER(ctypes.c_char_p),
                          ctypes.POINTER(ctypes.c_double),
                          ctypes.POINTER(ctypes.c_double), ctypes.c_char_p,
                          ctypes.c_int], ctypes.c_int),
    "xppe_gain_locus": ([ctypes.c_int, ctypes.c_int]
                        + [ctypes.POINTER(ctypes.c_double)] * 3
                        + [ctypes.c_double, ctypes.c_double, ctypes.c_int]
                        + [ctypes.POINTER(ctypes.c_double)] * 3, ctypes.c_int),
    "xppe_parameter_locus": ([ctypes.c_char_p, ctypes.c_double, ctypes.c_double,
                              ctypes.c_int, ctypes.POINTER(ctypes.c_double)],
                             ctypes.c_int),
    "xppe_lqr": ([ctypes.c_int, ctypes.c_int] + [ctypes.POINTER(ctypes.c_double)] * 4
                 + [ctypes.c_int] + [ctypes.POINTER(ctypes.c_double)] * 2,
                 ctypes.c_int),
    "xppe_fourier": ([ctypes.c_char_p], ctypes.c_int),
    "xppe_power": ([ctypes.c_char_p], ctypes.c_int),
    "xppe_spectrum": ([ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p,
                       ctypes.c_int, ctypes.c_int], ctypes.c_int),
    "xppe_histogram": ([ctypes.c_char_p, ctypes.c_int, ctypes.c_double,
                        ctypes.c_double, ctypes.c_char_p], ctypes.c_int),
    "xppe_histogram2d": ([ctypes.c_char_p, ctypes.c_int, ctypes.c_double,
                          ctypes.c_double, ctypes.c_char_p, ctypes.c_int,
                          ctypes.c_double, ctypes.c_double], ctypes.c_int),
    "xppe_autocorrelation": ([ctypes.c_char_p, ctypes.c_int, ctypes.c_double,
                              ctypes.c_double], ctypes.c_int),
    "xppe_correlation": ([ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int,
                          ctypes.c_int], ctypes.c_int),
    "xppe_mean": ([ctypes.c_char_p, ctypes.POINTER(ctypes.c_double),
                   ctypes.POINTER(ctypes.c_double)], ctypes.c_int),
    "xppe_lyapunov": ([ctypes.POINTER(ctypes.c_double)], ctypes.c_int),
    "xppe_lyapunov_integrate": ([ctypes.c_double,
                                 ctypes.POINTER(ctypes.c_double)], ctypes.c_int),
    "xppe_lyapunov_spectrum": ([ctypes.c_double] * 4, ctypes.c_int),
    "xppe_delay_roots": ([ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_double),
                          ctypes.POINTER(ctypes.c_double), ctypes.c_int, ctypes.c_int,
                          ctypes.POINTER(ctypes.c_double)] + [ctypes.POINTER(ctypes.c_int)] * 3,
                         ctypes.c_int),
    "xppe_adjoint": ([ctypes.c_int, ctypes.c_double], ctypes.c_int),
    "xppe_hfunction": ([ctypes.c_int, ctypes.POINTER(ctypes.c_char_p)],
                       ctypes.c_int),
    "xppe_asymptotic_phase": ([ctypes.POINTER(ctypes.c_double), ctypes.c_double,
                               ctypes.c_double, ctypes.POINTER(ctypes.c_double),
                               ctypes.POINTER(ctypes.c_double)], ctypes.c_int),
    "xppe_isochrons": ([ctypes.c_int, ctypes.c_double, ctypes.c_int,
                        ctypes.c_int, ctypes.c_double, ctypes.c_double,
                        ctypes.POINTER(ctypes.c_double)], ctypes.c_int),
    "xppe_phase_model": ([ctypes.c_int, ctypes.POINTER(ctypes.c_char_p)],
                         ctypes.c_int),
    "xppe_phase_locks": ([ctypes.c_int, ctypes.POINTER(ctypes.c_double), ctypes.c_double,
                         ctypes.c_double, ctypes.c_double], ctypes.c_int),
    "xppe_phase_comparison": (
        [ctypes.c_int, ctypes.POINTER(ctypes.c_double), ctypes.c_double, ctypes.c_double,
         ctypes.c_double, ctypes.c_int, ctypes.POINTER(ctypes.c_double),
         ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double),
         ctypes.POINTER(ctypes.c_double)], ctypes.c_int),
    "xppe_fit": ([ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_char_p,
                  ctypes.c_char_p, ctypes.c_char_p, ctypes.c_double,
                  ctypes.c_double, ctypes.c_int], ctypes.c_int),
    "xppe_result_rows": ([], ctypes.c_int),
    "xppe_result_count": ([], ctypes.c_int),
    "xppe_result_name": ([ctypes.c_int], ctypes.c_char_p),
    "xppe_result_column": ([ctypes.c_int, ctypes.POINTER(ctypes.c_double),
                            ctypes.c_int], ctypes.c_int),
    "xppe_ic_last": ([], ctypes.c_int),
    "xppe_ic_shift": ([], ctypes.c_int),
    "xppe_ic_file": ([ctypes.c_char_p], ctypes.c_int),
    "xppe_ic_formula": ([ctypes.c_char_p, ctypes.c_char_p], ctypes.c_int),
    "xppe_ensemble": ([ctypes.c_int], ctypes.c_int),
    "xppe_ensemble_column": ([ctypes.c_int, ctypes.c_int,
                              ctypes.POINTER(ctypes.c_double), ctypes.c_int],
                             ctypes.c_int),
    "xppe_bvp_count": ([], ctypes.c_int),
    "xppe_bvp": ([ctypes.c_int, ctypes.c_double, ctypes.c_double], ctypes.c_int),
    "xppe_ani_load": ([ctypes.c_char_p], ctypes.c_int),
    "xppe_ani_window": ([ctypes.POINTER(ctypes.c_double)] * 4, ctypes.c_int),
    "xppe_ani_frame": ([ctypes.c_int], ctypes.c_int),
    "xppe_ani_get": ([ctypes.c_int, ctypes.POINTER(AniItem)], ctypes.c_int),
    "xppe_ani_segments": ([ctypes.c_int, ctypes.POINTER(ctypes.c_double),
                           ctypes.c_int], ctypes.c_int),
    "xppe_ani_frame_current": ([], ctypes.c_int),
    "xppe_ani_frame_initial": ([], ctypes.c_int),
    "xppe_ani_nullclines": ([ctypes.c_int, ctypes.c_int, ctypes.c_int,
                             ctypes.c_char_p, ctypes.c_int, ctypes.c_double,
                             ctypes.c_double], ctypes.c_int),
    "xppe_ani_grab_count": ([], ctypes.c_int),
    "xppe_ani_grab_point": ([ctypes.c_int] + [ctypes.POINTER(ctypes.c_double)] * 3,
                            ctypes.c_int),
    "xppe_ani_grab_begin": ([ctypes.c_double, ctypes.c_double,
                             ctypes.POINTER(ctypes.c_int)], ctypes.c_int),
    "xppe_ani_grab_move": ([ctypes.c_double] * 3, ctypes.c_int),
    "xppe_ani_grab_end": ([ctypes.POINTER(ctypes.c_int)] * 2, ctypes.c_int),
    "xppe_nullcline": ([ctypes.c_int, ctypes.c_int, ctypes.c_int,
                        ctypes.c_double, ctypes.c_double, ctypes.c_double,
                        ctypes.c_double, ctypes.c_int,
                        ctypes.POINTER(ctypes.c_float), ctypes.c_int],
                       ctypes.c_int),
    "xppe_auto_get": ([ctypes.c_char_p, ctypes.POINTER(ctypes.c_double)],
                      ctypes.c_int),
    "xppe_auto_set": ([ctypes.c_char_p, ctypes.c_double], ctypes.c_int),
    "xppe_auto_parameters": ([ctypes.c_char_p, ctypes.c_char_p], ctypes.c_int),
    "xppe_auto_set_workdir": ([ctypes.c_char_p], ctypes.c_int),
    "xppe_auto_reset": ([], ctypes.c_int),
    "xppe_shoot_starts": ([ctypes.c_double, ctypes.c_int, ctypes.POINTER(ctypes.c_double), ctypes.c_int], ctypes.c_int),
    "xppe_auto_seed": ([ctypes.POINTER(ctypes.c_double), ctypes.c_int], ctypes.c_int),
    "xppe_auto_run": ([ctypes.c_char_p], ctypes.c_int),
    "xppe_auto_run_form": ([ctypes.c_char_p, ctypes.c_char_p], ctypes.c_int),
    "xppe_auto_termination": ([], ctypes.c_char_p),
    "xppe_auto_point_termination": ([ctypes.c_int], ctypes.c_char_p),
    "xppe_auto_point_stability": ([ctypes.c_int], ctypes.c_char_p),
    "xppe_auto_point_restart": ([ctypes.c_int], ctypes.c_char_p),
    "xppe_auto_grab": ([ctypes.c_int], ctypes.c_int),
    "xppe_auto_ungrab": ([], ctypes.c_int),
    "xppe_auto_save": ([ctypes.c_char_p], ctypes.c_int),
    "xppe_auto_load": ([ctypes.c_char_p], ctypes.c_int),
    "xppe_auto_orbit": ([ctypes.c_int], ctypes.c_int),
    "xppe_auto_prepare_cycle": ([ctypes.c_int, ctypes.c_int], ctypes.c_int),
    "xppe_auto_parameter_count": ([], ctypes.c_int),
    "xppe_auto_parameter_name": ([ctypes.c_int], ctypes.c_char_p),
    "xppe_auto_main_slot": ([ctypes.c_int], ctypes.c_int),
    "xppe_auto_count": ([], ctypes.c_int),
    "xppe_auto_point": ([ctypes.c_int, ctypes.POINTER(AutoPointInfo)],
                        ctypes.c_int),
    "xppe_auto_point_data": ([ctypes.c_int, ctypes.c_int,
                              ctypes.POINTER(ctypes.c_double), ctypes.c_int],
                             ctypes.c_int),
    "xppe_write_mat": ([ctypes.c_char_p, ctypes.c_int,
                        ctypes.POINTER(ctypes.c_char_p),
                        ctypes.POINTER(ctypes.POINTER(ctypes.c_double)),
                        ctypes.c_int, ctypes.c_int,
                        ctypes.POINTER(ctypes.c_char_p),
                        ctypes.POINTER(ctypes.c_double)], ctypes.c_int),
}

# The engine reads and writes files relative to the working directory, and
# AUTO uses the HOME environment variable. Both are process-wide, so engine
# calls are serialised.
_process_lock = threading.RLock()


def _text(b: bytes | None) -> str:
    return b.decode("latin-1") if b else ""


class Engine:
    """One private copy of the engine library, holding at most one model."""

    def __init__(self, library: str | os.PathLike | None = None):
        source = Path(library) if library else find_engine_library()
        self._tmpdir = Path(tempfile.mkdtemp(prefix="xpplab-"))
        self._path = self._tmpdir / source.name
        shutil.copy2(source, self._path)
        self.workdir = self._tmpdir / "work"
        self.workdir.mkdir()
        self._lib = ctypes.CDLL(str(self._path))
        self.cwd: Path | None = None
        self._closed = False
        self._batch = 0
        try:
            self.api_version = self._lib.xppe_api_version()
            if not 28 <= self.api_version <= API_VERSION:
                raise EngineError("engine library has an incompatible API version")
            for name, (args, res) in _SIGNATURES.items():
                if self.api_version < _ADDED_IN.get(name, 28):
                    continue
                fn = getattr(self._lib, name)
                fn.argtypes = args
                fn.restype = res
        except AttributeError as exc:
            self.close()
            raise EngineError(f"engine library lacks a required API symbol: {exc}") from exc
        except EngineError:
            self.close()
            raise

    # -- plumbing ---------------------------------------------------------

    @contextmanager
    def batch(self):
        """Hold the engine for many calls in a row (reading a diagram point by
        point): one change of directory instead of two per call."""
        with _process_lock:
            old = os.getcwd()
            if self.cwd is not None:
                os.chdir(self.cwd)
            self._batch += 1
            try:
                yield self
            finally:
                self._batch -= 1
                os.chdir(old)

    def call(self, name: str, *args, check: bool = True):
        """Call an xppe_* function inside the model's working directory and
        raise EngineError on failure."""
        if self._closed:
            raise EngineError("this model has been closed")
        if self.api_version < _ADDED_IN.get(name, 28):
            raise EngineError(f"{name} requires engine API {_ADDED_IN[name]} or later "
                              f"(loaded API {self.api_version})")
        fn = getattr(self._lib, name)
        with _process_lock:
            if self._batch:
                rc = fn(*args)
            else:
                old = os.getcwd()
                if self.cwd is not None:
                    os.chdir(self.cwd)
                try:
                    rc = fn(*args)
                finally:
                    os.chdir(old)
        if check and isinstance(rc, int) and rc < 0:
            raise EngineError(_text(self._lib.xppe_error()) or name + " failed",
                              rc, self.log)
        return rc

    @property
    def log(self) -> str:
        return _text(self._lib.xppe_log())

    @property
    def run_diagnostics(self):
        raw = self.call("xppe_run_diagnostics", None)
        return json.loads(raw) if raw else None

    @property
    def version(self) -> str:
        return _text(self._lib.xppe_version())

    def names(self, kind: int) -> list[str]:
        n = self._lib.xppe_count(kind)
        return [_text(self._lib.xppe_name(kind, i)) for i in range(n)]

    def close(self) -> None:
        """Unload this copy of the engine and delete its files."""
        if self._closed:
            return
        self._closed = True
        handle = self._lib._handle
        del self._lib
        try:
            if sys.platform == "win32":
                ctypes.windll.kernel32.FreeLibrary(ctypes.c_void_p(handle))
            else:
                ctypes.CDLL(None).dlclose(ctypes.c_void_p(handle))
        except Exception:
            pass
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
