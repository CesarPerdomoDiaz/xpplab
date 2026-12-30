"""Check the full interval and independently interpretable corpus observables."""

import argparse
import json
from pathlib import Path

import numpy as np

from corpus_controls import CASES, ROOT


def check_bucket_fill(wheel, runtime):
    keys = ("uniform-inflow", "uniform-input", "uniform-refined", "uniform-fine")
    for key in keys:
        pair = wheel[key]["native_vs_wasm"]
        assert pair["rows"] == [4001, 4001] and pair["paired"] == 4001, (key, "bucket coverage")
        assert pair["columns"] == 13 and pair["final_times"] == [200, 200], (key, "bucket time")
        row = wheel[key][runtime]
        error = row["analytic_fill_error"]
        assert np.isfinite(error) and error >= 0, (key, "invalid bucket error")
        expected = "resolved" if error < 0.00025 else "outside_budget"
        assert row["fill_status"] == expected, (key, "incorrect bucket decision")
        print(runtime, key, expected, error, "at t =", row["peak_time"])
    legacy, original, refined, fine = (wheel[key][runtime]["analytic_fill_error"] for key in keys)
    assert legacy < 0.00025, "bucket fill"
    # Local error inputs alone do not ensure the requested global accuracy.
    # Require the physical budget AND convergence under the new semantics.
    assert refined < min(0.00025, original / 4), "bucket first refinement"
    assert fine < min(0.000025, refined / 4), "bucket second refinement"


def check(report):
    golden = json.loads((ROOT / "tests/golden/index.json").read_text(encoding="utf-8"))
    for case in CASES:
        baseline = report[case]["baseline"]["native_vs_wasm"]
        expected = golden[case]
        assert baseline["rows"] == [expected["rows"]] * 2, (case, "coverage", baseline["rows"])
        assert baseline["columns"] == expected["cols"], (case, "columns")
        if case != "ode/nf3":  # Its final row is a parameter-dependent section crossing.
            assert baseline["final_times"] == [expected["sample"][-1][0]] * 2, (case, "terminal time")
        assert baseline["paired"] == baseline["rows"][0], (case, "matched samples")

    phase = report["ode/cuplamdif"]["baseline"]["native_vs_wasm"]
    assert max(phase["max_abs_columns"][1:5]) == 0, "physical Volterra states"
    assert phase["max_circular_phase_error"] <= np.spacing(np.float32(2 * np.pi)), "circular phase"

    gravity = report["ode/r3b"]["baseline"]
    assert gravity["native_vs_wasm"]["max_scaled"] < 1e-8, "three-body coordinates"
    for runtime in ("native", "wasm"):
        assert gravity[runtime]["jacobi_drift"] < 1e-6, "Jacobi integral"
        assert report["ode/geisel"]["tight-tolerance"][runtime]["energy_drift"] < 0.002, "Geisel energy"
        for name in ("ode/doubpend", "ode/idoubpend"):
            data = report[name]
            assert data["half-step"][runtime]["energy_balance_residual"] < (
                data["baseline"][runtime]["energy_balance_residual"] / 4), "dissipated energy"
        # Absolute 0.05% of the analytic steady fill, 0.5.
        check_bucket_fill(report["ode/waterwheel"], runtime)

        spikes = report["ode/hhred"]
        for variant in ("fixed-rk4", "refined-rk4"):
            row = spikes[variant]["native_vs_wasm"]
            assert row["rows"] == [161, 161] and row["final_times"] == [40, 40], "incomplete spike trace"
        times = [spikes[variant][runtime]["voltage_50_upcrossings"] for variant in ("fixed-rk4", "refined-rk4")]
        assert [len(series) for series in times] == [5, 5], "spike count"
        np.testing.assert_allclose(*times, atol=2e-5, rtol=0, err_msg="spike timing on step refinement")

    returns = report["ode/nf3"]
    default = returns["baseline"]["native_vs_wasm"]
    assert default["parameter_values"] == 201 and default["return_counts_differ"] == 0, "section counts by parameter"
    assert returns["short-single-trajectory"]["native_vs_wasm"]["rows"] == [801, 801], "short time trajectory"
    assert returns["multiply-square"]["native_vs_wasm"]["complete_match"], "common-arithmetic section returns"

    for name in ("ode/duck", "ode/duckx"):
        for variant in ("baseline", "tight-tolerance"):
            samples = [report[name][variant][runtime]["dip_sample_times"] for runtime in ("native", "wasm")]
            assert [len(times) for times in samples] == [3, 3], (name, "reset count")
            np.testing.assert_allclose(*samples, atol=1, rtol=0, err_msg="reset sample bins")

    for name in ("ode/sine-circel", "canonical/sine-circle"):
        circular = report[name]["baseline"]["native_vs_wasm"]
        budget = 2 * np.spacing(np.float32(2 * np.pi))
        assert circular["max_circular_phase_error"] < budget, "phase field"
        assert circular["max_coherence_error"] <= circular["max_circular_phase_error"] + 1e-12, "phase coherence"

    neural = report["ode/wcring"]
    assert neural["baseline"]["native_vs_wasm"]["max_float32_steps"] <= 4, "stored ring variables"
    assert neural["shared-kernel-and-activation"]["native_vs_wasm"]["complete_match"], "common ring arithmetic"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    check(json.loads(args.report.read_text(encoding="utf-8")))
    print("All 17 baseline pairs cover their common intervals. Check the individual input budgets above.")
