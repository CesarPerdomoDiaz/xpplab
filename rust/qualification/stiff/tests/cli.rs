use serde_json::Value;
use std::{path::Path, process::Command};

#[test]
fn cli_preserves_rows_and_reports_the_selected_solver_and_stop_reason() {
    let model = Path::new(env!("CARGO_MANIFEST_DIR")).join("series-rlc.ode");
    for (backend, solver) in [("dense", "nalgebra-dense-lu"), ("sparse", "faer-sparse-lu")] {
        for (extra, code, status) in [
            (&[][..], 0, "completed"),
            (&["1"][..], 3, "step_limit"),
            (&["100", "0"][..], 3, "deadline"),
        ] {
            let output = Command::new(env!("CARGO_BIN_EXE_xpplab-bdf"))
                .arg(backend)
                .arg(&model)
                .args(["1e-7", "1e-12", "0,.01,1"])
                .args(extra)
                .output()
                .unwrap();
            assert_eq!(output.status.code(), Some(code), "{:?}", output.stderr);
            let result: Value = serde_json::from_slice(&output.stdout).unwrap();
            assert_eq!(result["status"], status);
            assert_eq!(result["linear_solver"], solver);
            assert_eq!(result["initial_values"], result["states"][0]);
            assert_eq!(
                result["time"].as_array().unwrap().len(),
                if code == 0 { 3 } else { 1 }
            );
        }
    }
}
