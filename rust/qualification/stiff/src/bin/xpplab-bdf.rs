//! Noninteractive, optional source-model BDF program.
#![forbid(unsafe_code)]
use serde_json::json;
use std::io::Read;
use std::sync::Arc;
use std::time::{Duration, Instant};
use xpplab_core::{source_fingerprint, Experiment, Model, MAX_SOURCE_BYTES};
use xpplab_diffsol_probe::source::{solve_source, LinearSolver, Stop};

fn main() -> Result<std::process::ExitCode, Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if !(5..=7).contains(&args.len()) {
        return Err(
            "usage: xpplab-bdf dense|sparse MODEL RTOL ATOL TIMES_CSV [MAX_STEPS [DEADLINE_MS]]"
                .into(),
        );
    }
    let linear = match args[0].as_str() {
        "dense" => LinearSolver::Dense,
        "sparse" => LinearSolver::Sparse,
        _ => return Err("select dense or sparse BDF linear solves".into()),
    };
    let mut bytes = vec![];
    std::fs::File::open(&args[1])?
        .take((MAX_SOURCE_BYTES + 1) as u64)
        .read_to_end(&mut bytes)?;
    if bytes.len() > MAX_SOURCE_BYTES {
        return Err("source exceeds 64 KiB".into());
    }
    let model = Arc::new(Model::parse(std::str::from_utf8(&bytes)?)?);
    let rtol: f64 = args[2].parse()?;
    let atol: f64 = args[3].parse()?;
    if args[4].len() > 8192 {
        return Err("observation time list exceeds 8192 bytes".into());
    }
    let times = args[4]
        .split(',')
        .map(str::parse)
        .collect::<Result<Vec<f64>, _>>()?;
    let limit = args
        .get(5)
        .map(|s| s.parse())
        .transpose()?
        .unwrap_or(100_000);
    let exp = Experiment::new(model.clone());
    let deadline_ms = args.get(6).map(|s| s.parse::<u64>()).transpose()?;
    let start = Instant::now();
    let run = solve_source(&exp, linear, rtol, atol, &times, limit, || {
        deadline_ms.is_some_and(|ms| start.elapsed() >= Duration::from_millis(ms))
    })?;
    let (status, message) = match &run.status {
        Stop::Completed => ("completed", None),
        Stop::Cancelled => ("deadline", None),
        Stop::StepLimit => ("step_limit", None),
        Stop::ModelFailure(e) => ("model_failure", Some(e)),
        Stop::SolverFailure(e) => ("solver_failure", Some(e)),
    };
    println!(
        "{}",
        serde_json::to_string(&json!({
            "backend":"rust-diffsol-bdf", "diffsol_version":"0.20.3",
            "linear_solver":if linear == LinearSolver::Dense {"nalgebra-dense-lu"}else{"faer-sparse-lu"},
            "jacobian":"forward-mode-ad", "model_sha256":source_fingerprint(&bytes),
            "status":status, "message":message, "relative_tolerance":rtol, "absolute_tolerance":atol,
            "max_steps":limit, "deadline_ms":deadline_ms, "requested_times":times, "solver_time":run.solver_time,
            "initial_values":exp.initial_values(), "parameter_names":model.parameters(), "parameter_values":exp.parameter_values(),
            "time":run.times, "columns":model.states(), "states":run.states,
            "accepted_steps":run.accepted, "error_test_failures":run.error_test_failures,
            "nonlinear_failures":run.nonlinear_failures,"nonlinear_iterations":run.nonlinear_iterations,
            "linear_setups":run.linear_setups, "rhs_calls":run.rhs_calls,
            "jacobian_products":run.jacobian_products, "structural_entries":run.structural_entries,
        }))?
    );
    Ok(std::process::ExitCode::from(
        if run.status == Stop::Completed { 0 } else { 3 },
    ))
}
