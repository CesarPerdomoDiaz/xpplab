use super::{add_override, cancellable, configured, finite, load, unique, CliResult, Options};
use std::{ffi::OsString, fs::File, io::Read, path::Path, sync::Arc};
use xpplab_core::{analysis::periodic::ShootingOptions, periodic_report};

fn parse_nodes(text: &str) -> CliResult<Vec<Vec<f64>>> {
    if text.len() > 64 * 1024 {
        return Err("node seed exceeds 64 KiB".into());
    }
    let mut nodes = Vec::new();
    for row in text.trim().split([';', '\n']) {
        let mut values = Vec::new();
        for token in row.trim().split(',') {
            if values.len() == 8 {
                return Err("node seed exceeds eight coordinates".into());
            }
            values.push(finite(token.trim())?);
        }
        if nodes.len() >= 256 {
            return Err("too many seed nodes".into());
        }
        nodes.push(values);
    }
    Ok(nodes)
}
pub(super) fn execute(cmd: &str, mut raw: impl Iterator<Item = OsString>) -> CliResult<bool> {
    let path = raw.next().ok_or("missing .ode file")?;
    let mut opt = Options::default();
    let (mut segments, mut nodes, mut iterations) = (None, None, None);
    let mut refinements = None;
    let mut redistributions = None;
    while let Some(flag) = raw.next() {
        let key = flag.to_str().ok_or("invalid UTF-8 option name")?;
        let value = raw
            .next()
            .ok_or_else(|| format!("missing option value for {key}"))?;
        if key == "--cancel-file" {
            unique(&mut opt.cancel_file, value.into(), key)?;
            continue;
        }
        if key == "--nodes-file" {
            let mut text = String::new();
            File::open(value)
                .map_err(|e| e.to_string())?
                .take(65537)
                .read_to_string(&mut text)
                .map_err(|e| e.to_string())?;
            unique(&mut nodes, parse_nodes(&text)?, key)?;
            continue;
        }
        let v = value.to_str().ok_or("invalid UTF-8 option value")?;
        match key {
            "--param" => add_override(&mut opt.params, v)?,
            "--initial" => add_override(&mut opt.initial, v)?,
            "--set" => unique(&mut opt.named_set, v.to_owned(), key)?,
            "--period" => unique(&mut opt.period, finite(v)?, key)?,
            "--evaluator" if matches!(v, "stack" | "register") => {
                unique(&mut opt.evaluator, v.to_owned(), key)?
            }
            "--tol" => unique(&mut opt.tolerance, finite(v)?, key)?,
            "--grid" => unique(&mut opt.grid, v.parse().map_err(|_| "invalid grid")?, key)?,
            "--segments" => unique(
                &mut segments,
                v.parse().map_err(|_| "invalid segments")?,
                key,
            )?,
            "--iterations" => unique(
                &mut iterations,
                v.parse().map_err(|_| "invalid iterations")?,
                key,
            )?,
            "--redistributions" if cmd == "periodic-collocation" => unique(
                &mut redistributions,
                v.parse().map_err(|_| "invalid redistribution count")?,
                key,
            )?,
            "--refinements" if cmd == "periodic-collocation" => unique(
                &mut refinements,
                v.parse().map_err(|_| "invalid refinement count")?,
                key,
            )?,
            "--nodes" => unique(&mut nodes, parse_nodes(v)?, key)?,
            _ => return Err(format!("unsupported periodic mesh option {key}")),
        }
    }
    let period = opt.period.ok_or("--period required")?;
    let (mut model, hash) = load(Path::new(&path))?;
    if opt.evaluator.as_deref() == Some("register") {
        model.compile_rhs().map_err(|e| e.to_string())?;
    }
    let exp = configured(&Arc::new(model), &opt)?;
    let base = ShootingOptions::default();
    let settings = ShootingOptions {
        steps: opt.grid.unwrap_or(base.steps),
        tolerance: opt.tolerance.unwrap_or(base.tolerance),
        max_iterations: iterations.unwrap_or(base.max_iterations),
    };
    let (json, solution) = cancellable(opt.cancel_file.as_deref(), |token| {
        if cmd == "periodic-collocation" {
            periodic_report::collocation_result(
                &exp,
                &hash,
                period,
                settings,
                xpplab_core::analysis::periodic::collocation::MeshPlan {
                    intervals: segments.unwrap_or(16),
                    refinements: refinements.unwrap_or(1),
                    redistributions: redistributions.unwrap_or(0),
                },
                nodes.as_deref(),
                token,
            )
        } else {
            periodic_report::multiple_result(
                &exp,
                &hash,
                period,
                settings,
                segments.unwrap_or(4),
                nodes.as_deref(),
                token,
            )
        }
        .map_err(|e| e.to_string())
    })?;
    println!("{json}");
    Ok(solution.termination == "completed")
}
