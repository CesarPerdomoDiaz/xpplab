"""Independent grid cells in spawned C processes. Only the parent publishes results."""
from __future__ import annotations

from collections import deque
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
import multiprocessing
from multiprocessing.util import Finalize
import warnings

from ._grid import _failure, _restore
from .model import Model, SweepError
from .studies import grid_measure


_model = None
_names = None
_measurement = None


def _initialize(spec):
    """Load exact bytes and check the effective settings once per child process."""
    global _model, _names, _measurement
    model = Model._from_source_bytes(spec["source_latin1"].encode("latin-1"), "study.ode")
    Finalize(None, model.close, exitpriority=10)
    _restore(model, spec)
    _model = model
    _names = tuple(axis["name"] for axis in spec["axes"])
    _measurement = (spec["variable"], spec["measure"], spec["transient"])


def _one(index, point):
    """Return one scalar and its diagnostics, never a trajectory or a live model."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        try:
            values, snapshots = _model.sweep(
                _names, [point], measure=lambda run: grid_measure(run, *_measurement),
                with_diagnostics=True)
            result = float(values[0]), snapshots[0], None
        except SweepError as error:
            result = None, None, _failure(error, index)
    return result, [(str(item.message), item.category) for item in caught]


def ordered_trials(record, start, end, point, cancelled, path):
    """Keep at most one submitted, uncommitted cell per worker, in row order."""
    if cancelled is not None and cancelled():
        return
    execution = record["execution"]
    workers = execution["workers"]
    spec = {key: record[key] for key in ("settings", "axes", "source_latin1", "variable",
                                        "measure", "transient", "xpplab", "numpy")}
    pending = deque()
    next_trial = start
    try:
        # Never fork a loaded engine or a multi-threaded MCP server. The child
        # imports this module and receives plain data via the local process pool.
        with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"),
                                 initializer=_initialize, initargs=(spec,)) as pool:
            try:
                for index in range(start, end):
                    if index > start and cancelled is not None and cancelled():
                        return
                    while next_trial < end and len(pending) < workers:
                        pending.append(pool.submit(_one, next_trial, point(next_trial)))
                        execution["submitted"] += 1
                        next_trial += 1
                    result, messages = pending.popleft().result()
                    # A later speculative failure must not warn about a cell the
                    # parent has never accepted into the scientific result.
                    for message, category in messages:
                        warnings.warn(message, category, stacklevel=2)
                    yield index, result
            finally:
                for trial in pending:
                    trial.cancel()
    except BrokenProcessPool as exc:
        raise ValueError(f"A grid worker exited unexpectedly. Check the checkpoint at {path}") from exc
