"""Shared checks for full native trajectories in the optional importer studies."""

import numpy as np


def require_trajectory(run, times, *, backend, method, atol, rtol=0):
    """Reject failed, stopped or partial runs even if their retained data agree."""
    info = run.diagnostics or {}
    rust = backend == "rust"
    if (info.get("executed_backend" if rust else "backend") != backend
            or info.get("method") != method
            or (rust and info.get("transport") != "native")):
        raise ValueError(f"expected {backend} {method} execution")
    if run.failure or info.get("status") != "completed" or info.get("event"):
        raise ValueError(f"{backend} {method} did not complete: {info.get('status')}")
    if len(run) != len(times) or info.get("rows" if rust else "samples") != len(times):
        raise ValueError(f"{backend} produced {len(run)} rows, expected {len(times)}")
    endpoints = (("requested_endpoint", "achieved_time", "last_stored_time") if rust else
                 ("requested_end_time", "solver_time", "last_sample_time"))
    if (not np.allclose([info.get(key, np.nan) for key in endpoints], times[-1], rtol=rtol, atol=atol)
            or not np.all(np.diff(run["T"]) > 0)
            or not np.allclose(run["T"], times, rtol=rtol, atol=atol)):
        raise ValueError(f"{backend} did not cover the requested time grid")
    for name in run.columns:
        if len(run[name]) != len(times) or not np.isfinite(run[name]).all():
            raise ValueError(f"{backend} produced incomplete or nonfinite {name} data")
