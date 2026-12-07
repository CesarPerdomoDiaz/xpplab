use super::{configured, CliResult, Options};
use std::io::Write;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::thread;
use xpplab_core::Model;

pub(super) const MAX_CASES: usize = 1024;
const MAX_JOBS: usize = 32;
// Concurrently active trajectories may contain up to 32 MiB of binary64 samples.
const SAMPLE_BUDGET: usize = 4 * 1024 * 1024;

type Summary = CliResult<(f64, Vec<f64>)>;

pub(super) fn run(
    model: &Arc<Model>,
    opt: &Options,
    dt: f64,
    steps: usize,
    cancel: &AtomicBool,
    out: &mut impl Write,
) -> CliResult<()> {
    let name = opt.vary.as_deref().ok_or("--vary is required")?;
    let values = opt.values.as_ref().ok_or("--values is required")?;
    if opt.params.iter().any(|(n, _)| n.eq_ignore_ascii_case(name)) {
        return Err("the swept parameter also has a fixed override".into());
    }
    let mut probe = configured(model, opt)?;
    probe
        .set_parameter(name, values[0])
        .map_err(|e| e.to_string())?;
    let jobs = opt.jobs.unwrap_or(1);
    if !(1..=MAX_JOBS).contains(&jobs) {
        return Err(format!("--jobs must be between 1 and {MAX_JOBS}"));
    }
    let cells = steps
        .checked_add(1)
        .and_then(|n| n.checked_mul(model.states().len() + 1))
        .ok_or("trajectory size overflow")?;
    let jobs = jobs.min(values.len()).min(SAMPLE_BUDGET / cells);
    if jobs == 0 {
        return Err("one sweep trajectory exceeds the 32 MiB sample budget".into());
    }
    // Chunks are disjoint and joined in original order. Only endpoints and errors
    // survive each iteration, independent of the requested number of steps.
    let results = thread::scope(|scope| -> CliResult<Vec<Summary>> {
        let mut handles = Vec::new();
        for chunk in values.chunks(values.len().div_ceil(jobs)) {
            handles.push(
                thread::Builder::new()
                    .spawn_scoped(scope, move || {
                        chunk
                            .iter()
                            .map(|value| {
                                if cancel.load(Ordering::Acquire) {
                                    return Err("cancelled".into());
                                }
                                let mut exp = configured(model, opt)?;
                                exp.set_parameter(name, *value).map_err(|e| e.to_string())?;
                                let tr = exp
                                    .integrate(dt, steps, cancel)
                                    .map_err(|e| e.to_string())?;
                                let time = tr.times.last().copied().ok_or("missing endpoint")?;
                                let endpoint = tr
                                    .values
                                    .chunks_exact(model.states().len())
                                    .next_back()
                                    .ok_or("missing final state")?;
                                Ok((time, endpoint.to_vec()))
                            })
                            .collect::<Vec<Summary>>()
                    })
                    .map_err(|e| e.to_string())?,
            );
        }
        let mut results = Vec::with_capacity(values.len());
        for handle in handles {
            results.extend(handle.join().map_err(|_| "a sweep worker failed")?);
        }
        Ok(results)
    })?;
    let mut failures = 0;
    let io_err = |e: std::io::Error| e.to_string();
    writeln!(
        out,
        "index,value,status,error,final_time,{}",
        model.states().join(",")
    )
    .map_err(io_err)?;
    for (index, (value, result)) in values.iter().zip(results).enumerate() {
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
    let width = values.len().div_ceil(jobs);
    let workers = values.len().div_ceil(width);
    eprintln!(
        "{{\"method\":\"rk4\",\"cases\":{},\"workers\":{workers},\"failed\":{failures}}}",
        values.len()
    );
    if failures > 0 {
        return Err(format!("{failures} sweep case(s) failed"));
    }
    Ok(())
}
