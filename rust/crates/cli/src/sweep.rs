use super::{configured, CliResult, Options};
use std::io::Write;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::Arc;
use std::thread;
use xpplab_core::{Experiment, Model, Settings, Termination};

pub(super) const MAX_CASES: usize = 1024;
const MAX_JOBS: usize = 32;
// Concurrently active trajectories may contain up to 32 MiB of binary64 samples.
const SAMPLE_BUDGET: usize = 4 * 1024 * 1024;

type Summary = CliResult<(f64, Vec<f64>)>;

pub(super) fn run(
    model: &Arc<Model>,
    opt: &Options,
    settings: Settings,
    cancel: &AtomicBool,
    out: &mut impl Write,
) -> CliResult<()> {
    let (name, initial) = match (&opt.vary, &opt.vary_initial) {
        (Some(n), None) => (n, false),
        (None, Some(n)) => (n, true),
        _ => return Err("select one --vary parameter or --vary-initial state".into()),
    };
    let values = opt.values.as_ref().ok_or("--values is required")?;
    let overrides = if initial { &opt.initial } else { &opt.params };
    if overrides.iter().any(|(n, _)| n.eq_ignore_ascii_case(name)) {
        return Err("swept name also has a fixed override".into());
    }
    let set = |exp: &mut Experiment, value: f64| {
        if initial {
            exp.set_initial(name, value)
        } else {
            exp.set_parameter(name, value)
        }
    };
    set(&mut configured(model, opt)?, values[0]).map_err(|e| e.to_string())?;
    let jobs = opt.jobs.unwrap_or(1);
    if !(1..=MAX_JOBS).contains(&jobs) {
        return Err(format!("--jobs must be between 1 and {MAX_JOBS}"));
    }
    // Each run can allocate at most maxstor rows. Explicit step counts provide
    // a tighter upper bound. Include every auxiliary output in the cell budget.
    let rows = opt.steps.map_or(settings.maxstor, |s| {
        s.saturating_add(1).min(settings.maxstor)
    });
    let cells = rows
        .checked_mul(model.states().len() + model.auxiliaries().len() + 1)
        .filter(|&n| n > 0)
        .ok_or("invalid trajectory size")?;
    let jobs = jobs.min(values.len()).min(SAMPLE_BUDGET / cells);
    if jobs == 0 {
        return Err("one sweep trajectory exceeds the 32 MiB sample budget".into());
    }
    let next = AtomicUsize::new(0);
    let case = |index: usize| -> Summary {
        if cancel.load(Ordering::Acquire) {
            return Err("cancelled".into());
        }
        let mut exp = configured(model, opt)?;
        set(&mut exp, values[index]).map_err(|e| e.to_string())?;
        let outcome = match opt.steps {
            Some(n) => exp.run_steps(settings, n, cancel),
            None => exp.run(settings, cancel),
        }
        .map_err(|e| e.to_string())?;
        if outcome.termination != Termination::Completed {
            return Err(outcome
                .message
                .unwrap_or_else(|| format!("{:?}", outcome.termination)));
        }
        let tr = outcome.trajectory;
        let time = tr.times.last().copied().ok_or("no stored observation")?;
        if (time - outcome.solver_time).abs() > 8.0 * f64::EPSILON * time.abs().max(1.0) {
            return Err("final solver state was not sampled".into());
        }
        let endpoint = tr
            .values
            .chunks_exact(model.states().len())
            .next_back()
            .ok_or("no stored state")?;
        Ok((time, endpoint.to_vec()))
    };
    let mut results = thread::scope(|scope| -> CliResult<Vec<(usize, Summary)>> {
        let mut handles = Vec::new();
        for _ in 0..jobs {
            handles.push(
                thread::Builder::new()
                    .spawn_scoped(scope, || {
                        let mut local = Vec::new();
                        loop {
                            let i = next.fetch_add(1, Ordering::Relaxed);
                            if i >= values.len() {
                                break;
                            }
                            local.push((i, case(i)));
                        }
                        local
                    })
                    .map_err(|e| e.to_string())?,
            );
        }
        let mut collected = Vec::with_capacity(values.len());
        for h in handles {
            collected.extend(h.join().map_err(|_| "sweep worker failed")?);
        }
        Ok(collected)
    })?;
    results.sort_unstable_by_key(|(i, _)| *i);
    let mut failures = 0;
    let io_err = |e: std::io::Error| e.to_string();
    writeln!(
        out,
        "index,value,status,error,final_time,{}",
        model.states().join(",")
    )
    .map_err(io_err)?;
    for (index, result) in results {
        let value = values[index];
        match result {
            Ok((time, endpoint)) => {
                write!(out, "{index},{value},ok,,{time}").map_err(io_err)?;
                for x in endpoint {
                    write!(out, ",{x}").map_err(io_err)?;
                }
            }
            Err(error) => {
                failures += 1;
                write!(
                    out,
                    "{index},{value},error,\"{}\",",
                    error.replace('"', "\"\"")
                )
                .map_err(io_err)?;
                for _ in model.states() {
                    write!(out, ",").map_err(io_err)?;
                }
            }
        }
        writeln!(out).map_err(io_err)?;
    }
    out.flush().map_err(io_err)?;
    eprintln!(
        "{{\"method\":\"{}\",\"cases\":{},\"workers\":{jobs},\"failed\":{failures}}}",
        settings.method.name(),
        values.len()
    );
    if failures > 0 {
        return Err(format!("{failures} sweep case(s) failed"));
    }
    Ok(())
}
