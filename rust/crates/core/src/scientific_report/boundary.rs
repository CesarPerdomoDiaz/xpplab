use super::*;
use crate::analysis::bvp::{self, Status};

pub(super) fn compute(
    exp: &Experiment,
    hash: &str,
    a: &Options,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let model = exp.model();
    let source = model.settings();
    let start = a.value("--t0", source.t0)?;
    let end = a.value("--end", start + source.total.copysign(source.dt))?;
    let steps = a.count(
        "--grid",
        ((end - start) / source.dt).abs().round().max(1.) as usize,
    )?;
    let opts = bvp::Options {
        start,
        end,
        steps,
        tolerance: a.value("--tol", 1e-8)?,
        iterations: a.count("--iterations", 16)?,
    };
    let out = bvp::solve(exp, opts, cancel)?;
    let deps = model
        .dependencies()
        .iter()
        .map(|(k, v)| format!("{}:{}", quote(k), quote(v)))
        .collect::<Vec<_>>()
        .join(",");
    let term = if out.status == Status::Converged {
        "completed"
    } else {
        out.status.name()
    };
    let evaluator = if model.register_stats().is_some() {
        "register"
    } else {
        "stack"
    };
    let json = format!(
        r#"{{"schema_version":1,"backend":"rust","executed_backend":"rust","analysis":"bvp","method":"two_point_damped_shooting_rk4","output_precision":"binary64","rhs_evaluator":"{evaluator}","source_sha256":{},"dependencies":{{{deps}}},"status":{},"termination":{},"message":{},"t0":{start},"end":{end},"steps":{steps},"tolerance":{},"iteration_limit":{},"iterations":{},"shots":{},"rhs_evaluations":{},"state_names":{},"parameter_names":{},"parameters":{},"guess":{},"times":{},"states":{},"boundary_residual":{}}}"#,
        quote(hash),
        quote(out.status.name()),
        quote(term),
        out.message.as_deref().map_or_else(|| "null".into(), quote),
        opts.tolerance,
        opts.iterations,
        out.iterations,
        out.shots,
        out.rhs_evaluations,
        names(model.states()),
        names(model.parameters()),
        numbers(exp.parameter_values()),
        numbers(exp.initial_values()),
        numbers(&out.times),
        matrix(&out.states),
        out.residual
            .as_ref()
            .map_or_else(|| "null".into(), |v| numbers(v))
    );
    Ok(Report {
        json,
        columns: columns("time", model.states()),
        rows: table(&out.times, &out.states),
        complete: out.status == Status::Converged,
        summary: format!(
            "Boundary shooting {}, {} shots, {} stored samples",
            out.status.name(),
            out.shots,
            out.times.len()
        ),
    })
}
