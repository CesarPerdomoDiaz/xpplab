use super::*;
use crate::{Dynamics, Method, RunOutcome, Settings, Termination, Trajectory};

pub(super) fn configured_settings(exp: &Experiment, a: &Options) -> Result<Settings, Error> {
    let mut s = exp.model().settings();
    if let Some(method) = a.0.get("--method") {
        let chosen =
            Method::parse(method).ok_or_else(|| Error::new("unsupported observation method"))?;
        if (s.method == Method::Discrete) != (chosen == Method::Discrete)
            || (s.method == Method::Volterra) != (chosen == Method::Volterra)
        {
            return Err(Error::new(
                "cannot change the model dynamics for an observation study",
            ));
        }
        s.method = chosen;
    }
    s.t0 = a.value("--t0", s.t0)?;
    s.bound = a.value("--bound", s.bound)?;
    Ok(s)
}

/// All three reports sample the same regular observation grid, with its initial point.
pub(super) fn grid(
    exp: &Experiment,
    a: &Options,
    trials: usize,
) -> Result<(Settings, usize), Error> {
    let mut s = configured_settings(exp, a)?;
    let steps = a.count("--steps", 256)?;
    let dt = a.value("--dt", s.dt)?;
    let width = 1 + exp.model().states().len() + exp.model().auxiliaries().len();
    if exp.model().dynamics() != Dynamics::Ordinary || s.method == Method::Qualrk {
        return Err(Error::new(
            "regular-grid studies require a deterministic fixed-step ordinary flow or map",
        ));
    }
    if !(1..=8192).contains(&steps)
        || !(1..=64).contains(&trials)
        || trials * (steps + 1) * width > 262_144
        || !dt.is_finite()
        || dt <= 0.
        || (s.method == Method::Discrete && dt != 1.)
    {
        return Err(Error::new("study needs a positive step, unit map increment, 1..8192 steps, 1..64 trials and at most 262144 output cells"));
    }
    s.dt = dt;
    s.nout = 1;
    s.trans = 0.;
    s.maxstor = steps + 1;
    Ok((s, steps))
}
pub(super) fn status(t: Termination) -> &'static str {
    match t {
        Termination::Completed => "completed",
        Termination::Cancelled => "cancelled",
        Termination::Bound => "bound",
        Termination::NumericalFailure => "numerical_failure",
        Termination::StorageLimit => "storage_limit",
        Termination::Event(_) => "event",
    }
}
pub(super) fn settings(s: Settings, steps: usize) -> String {
    format!(
        r#""method":"{}","dt":{},"t0":{},"steps_per_trial":{steps},"nout":1,"trans":0,"bound":{}"#,
        s.method.name(),
        s.dt,
        s.t0,
        s.bound
    )
}
fn endpoint(r: &RunOutcome, n: usize) -> &[f64] {
    r.trajectory
        .values
        .chunks_exact(n)
        .next_back()
        .unwrap_or(&[])
}
pub(super) fn study(exp: &Experiment, a: &Options, cancel: &AtomicBool) -> Result<Report, Error> {
    let kind = a.required("--kind")?;
    let name = a.required("--name")?;
    let names = match kind {
        "parameter" => exp.model().parameters(),
        "initial" => exp.model().states(),
        _ => return Err(Error::new("study kind must be parameter or initial")),
    };
    if !names.iter().any(|s| s.eq_ignore_ascii_case(name)) {
        return Err(Error::new("unknown study coordinate"));
    }
    let input = a.required("--values")?;
    if input.split(',').count() > 64 {
        return Err(Error::new("study accepts at most 64 trials"));
    }
    let coords = input
        .split(',')
        .map(finite)
        .collect::<Result<Vec<_>, _>>()?;
    let (s, steps) = grid(exp, a, coords.len())?;
    let n = exp.model().states().len();
    let mut records = Vec::new();
    let mut rows = Vec::new();
    let mut termination = "completed";
    for &v in &coords {
        if cancel.load(Ordering::Acquire) {
            termination = "cancelled";
            break;
        }
        let mut trial = exp.clone();
        let config = if kind == "parameter" {
            trial.set_parameter(name, v)
        } else {
            trial.set_initial(name, v)
        };
        match config.and_then(|_| trial.run_steps(s, steps, cancel)) {
            Ok(r) => {
                let t = status(r.termination);
                let end = endpoint(&r, n);
                records.push(format!(r#"{{"value":{v},"termination":{},"message":{},"solver_time":{},"last_observation":{},"observations":{},"steps":{},"rhs_evaluations":{},"endpoint":{}}}"#,quote(t),r.message.as_deref().map_or_else(||"null".into(),quote),r.solver_time,r.trajectory.times.last().map_or_else(||"null".into(),ToString::to_string),r.trajectory.times.len(),r.trajectory.steps,r.trajectory.rhs_evaluations,numbers(end)));
                if r.termination == Termination::Completed {
                    rows.push(std::iter::once(v).chain(end.iter().copied()).collect());
                } else if r.termination == Termination::Cancelled {
                    termination = "cancelled";
                    break;
                } else {
                    termination = "partial";
                }
            }
            Err(e) => {
                records.push(format!(
                    r#"{{"value":{v},"termination":"invalid_trial","message":{},"endpoint":null}}"#,
                    quote(&e.to_string())
                ));
                termination = "partial";
            }
        }
    }
    let json = format!(
        r#"{},"termination":{},"study_kind":{},"coordinate":{},"values":{},"trials":[{}]"#,
        settings(s, steps),
        quote(termination),
        quote(kind),
        quote(name),
        numbers(&coords),
        records.join(",")
    );
    Ok(Report {
        json,
        columns: columns(name, exp.model().states()),
        summary: format!("{} of {} completed trials", rows.len(), coords.len()),
        rows,
        complete: termination == "completed",
    })
}

pub(super) fn convergence(
    exp: &Experiment,
    a: &Options,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let levels = a.count("--levels", 3)?;
    if !(2..=6).contains(&levels) {
        return Err(Error::new("convergence requires 2..6 dyadic levels"));
    }
    let (s, steps) = grid(exp, a, (1 << levels) - 1)?;
    if s.method == Method::Discrete || steps * (1 << (levels - 1)) > 8192 {
        return Err(Error::new(
            "convergence requires a flow and at most 8192 finest intervals",
        ));
    }
    let n = exp.model().states().len();
    let mut previous: Option<Trajectory> = None;
    let mut previous_error: Option<f64> = None;
    let mut records = Vec::new();
    let mut rows = Vec::new();
    let mut termination = "completed";
    for level in 0..levels {
        if cancel.load(Ordering::Acquire) {
            termination = "cancelled";
            break;
        }
        let count = steps * (1 << level);
        let mut fine = s;
        fine.dt = s.dt / (1 << level) as f64;
        fine.maxstor = count + 1;
        let r = exp.run_steps(fine, count, cancel)?;
        let mut diff = vec![];
        let mut order = None;
        if r.termination == Termination::Completed {
            if let Some(coarse) = previous.as_ref() {
                if coarse.times.len() * 2 != r.trajectory.times.len() + 1 {
                    return Err(Error::new("nested observation grids do not align"));
                }
                diff = vec![0f64; n];
                for (i, (a, b)) in coarse
                    .values
                    .chunks_exact(n)
                    .zip(r.trajectory.values.chunks_exact(n).step_by(2))
                    .enumerate()
                {
                    let time_scale = 1. + s.t0.abs() + (i as f64 * 2. * fine.dt).abs();
                    if (coarse.times[i] - r.trajectory.times[i * 2]).abs()
                        > 32. * f64::EPSILON * (i + 1) as f64 * time_scale
                    {
                        return Err(Error::new("nested sample times disagree"));
                    }
                    for (max, delta) in diff
                        .iter_mut()
                        .zip(a.iter().zip(b).map(|(x, y)| (x - y).abs()))
                    {
                        if !delta.is_finite() {
                            return Err(Error::new("unrepresentable convergence difference"));
                        }
                        *max = max.max(delta);
                    }
                }
                let max = diff.iter().copied().fold(0., f64::max);
                if let Some(old) = previous_error.filter(|x| *x > 0.) {
                    if max > 0. {
                        order = Some(old.log2() - max.log2());
                    }
                }
                previous_error = Some(max);
                rows.push(
                    std::iter::once(fine.dt)
                        .chain(diff.iter().copied())
                        .collect(),
                );
            }
        } else {
            termination = status(r.termination);
        }
        records.push(format!(r#"{{"dt":{},"steps":{},"rhs_evaluations":{},"termination":{},"solver_time":{},"endpoint":{},"max_abs_by_state":{},"observed_order":{}}}"#,fine.dt,r.trajectory.steps,r.trajectory.rhs_evaluations,quote(status(r.termination)),r.solver_time,numbers(endpoint(&r,n)),numbers(&diff),order.map_or_else(||"null".into(),|x|x.to_string())));
        previous = Some(r.trajectory);
        if termination != "completed" {
            break;
        }
    }
    let json = format!(
        r#"{},"termination":{},"comparison":"maximum_absolute_at_common_samples","levels":[{}]"#,
        settings(s, steps),
        quote(termination),
        records.join(",")
    );
    Ok(Report {
        json,
        columns: columns("dt", exp.model().states()),
        rows,
        summary: format!("{} of {levels} nested grids", records.len()),
        complete: termination == "completed",
    })
}
