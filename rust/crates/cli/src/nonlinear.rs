use super::{
    add_override, cancellable, configured, dependency_json, finite, json_string, load, names,
    numbers, unique, CliResult, Options,
};
use std::{ffi::OsString, path::Path, sync::Arc};
use xpplab_core::{
    analysis::{
        lyapunov,
        periodic::{phase, ShootingOptions},
    },
    Method,
};

fn matrix(rows: &[Vec<f64>]) -> String {
    rows.iter()
        .map(|r| format!("[{}]", numbers(r)))
        .collect::<Vec<_>>()
        .join(",")
}
fn coupling(value: &str) -> CliResult<Vec<Vec<f64>>> {
    if value.len() > 1500 {
        return Err("coupling matrix is too large".into());
    }
    value
        .split(';')
        .map(|r| r.split(',').map(finite).collect())
        .collect()
}

pub(super) fn execute(cmd: &str, mut raw: impl Iterator<Item = OsString>) -> CliResult<bool> {
    let path = raw.next().ok_or("missing .ode file path")?;
    let spectrum = cmd == "spectrum";
    let interaction = cmd == "phase-interaction";
    let mut opt = Options::default();
    let (mut transient, mut interval, mut lags, mut detuning, mut weights) =
        (None, None, None, None, None);
    while let Some(flag) = raw.next() {
        let flag = flag.to_str().ok_or("invalid UTF-8 option name")?;
        let value = raw
            .next()
            .ok_or_else(|| format!("missing value for {flag}"))?;
        let v = value.to_str().ok_or("invalid UTF-8 option")?;
        match flag {
            "--set" => unique(&mut opt.named_set, v.to_owned(), flag)?,
            "--param" => add_override(&mut opt.params, v)?,
            "--initial" => add_override(&mut opt.initial, v)?,
            "--cancel-file" => unique(&mut opt.cancel_file, value.into(), flag)?,
            "--duration" if spectrum => unique(&mut opt.total, finite(v)?, flag)?,
            "--transient" if spectrum => unique(&mut transient, finite(v)?, flag)?,
            "--interval" if spectrum => unique(&mut interval, finite(v)?, flag)?,
            "--dt" if spectrum => unique(&mut opt.dt, finite(v)?, flag)?,
            "--period" if !spectrum => unique(&mut opt.period, finite(v)?, flag)?,
            "--tol" if !spectrum => unique(&mut opt.tolerance, finite(v)?, flag)?,
            "--grid" if !spectrum => unique(
                &mut opt.grid,
                v.parse().map_err(|_| "invalid orbit grid")?,
                flag,
            )?,
            "--lags" if interaction => unique(
                &mut lags,
                v.parse().map_err(|_| "invalid phase lag count")?,
                flag,
            )?,
            "--matrix" if interaction => unique(&mut weights, coupling(v)?, flag)?,
            "--detuning" if interaction => unique(&mut detuning, finite(v)?, flag)?,
            _ => return Err(format!("unsupported option {flag} for {cmd}")),
        }
    }
    let (definition, hash) = load(Path::new(&path))?;
    let exp = configured(&Arc::new(definition), &opt)?;
    let seed = exp.initial_values();
    let header = format!(
        r#""schema_version":1,"backend":"rust","analysis":{},"source_sha256":{},"dependencies":{{{}}},"states":[{}],"parameters":[{}],"parameter_values":[{}],"initial":[{}]"#,
        json_string(cmd),
        json_string(&hash),
        dependency_json(exp.model()),
        names(exp.model().states()),
        names(exp.model().parameters()),
        numbers(exp.parameter_values()),
        numbers(seed)
    );
    if spectrum {
        let settings = exp.model().settings();
        let options = lyapunov::Options {
            duration: opt.total.ok_or("--duration required")?,
            transient: transient.unwrap_or(0.),
            interval: interval.ok_or("--interval required")?,
            step: opt.dt.unwrap_or(if settings.method == Method::Discrete {
                1.
            } else {
                settings.dt.abs()
            }),
        };
        let r = cancellable(opt.cancel_file.as_deref(), |token| {
            lyapunov::measure(&exp, options, token).map_err(|e| e.to_string())
        })?;
        let rows = r
            .rows
            .iter()
            .map(|r| {
                format!(
                    r#"{{"elapsed":{},"rates":[{}],"mean_divergence":{}}}"#,
                    r.elapsed,
                    numbers(&r.rates),
                    r.mean_divergence
                        .map_or_else(|| "null".to_owned(), |v| v.to_string())
                )
            })
            .collect::<Vec<_>>()
            .join(",");
        println!(
            r#"{{{header},"method":"tangent_qr","time_unit":{},"t0":{},"duration":{},"transient":{},"interval":{},"step":{},"steps":{},"evaluations":{},"termination":{},"message":{},"rows":[{}]}}"#,
            json_string(if r.is_map { "iteration" } else { "model_time" }),
            settings.t0,
            options.duration,
            options.transient,
            options.interval,
            options.step,
            r.steps,
            r.evaluations,
            json_string(r.termination),
            r.message
                .as_deref()
                .map_or_else(|| "null".into(), json_string),
            rows
        );
        return Ok(r.termination == "completed");
    }
    let default = ShootingOptions::default();
    let options = ShootingOptions {
        steps: opt.grid.unwrap_or(default.steps),
        tolerance: opt.tolerance.unwrap_or(default.tolerance),
        ..default
    };
    let guess = opt.period.ok_or("--period required")?;
    cancellable(opt.cancel_file.as_deref(), |token| {
        let response =
            phase::response(&exp, seed, guess, options, token).map_err(|e| e.to_string())?;
        let orbit = &response.orbit;
        let reduced = format!(
            r#"{header},"period_guess":{guess},"grid":{},"tolerance":{},"period":{},"residual":{},"boundary_error":{},"normalization_error":{},"evaluations":{}"#,
            options.steps,
            options.tolerance,
            orbit.period,
            orbit.residual,
            response.boundary_error,
            response.normalization_error,
            response.evaluations
        );
        if interaction {
            let k = weights.as_ref().ok_or("--matrix required")?;
            let detuning = detuning.unwrap_or(0.);
            let r = response
                .diffusive(k, lags.unwrap_or(64), detuning, token)
                .map_err(|e| e.to_string())?;
            let locks = r
                .locks
                .iter()
                .map(|l| {
                    format!(
                        r#"{{"lag":{},"stability":{}}}"#,
                        l.lag,
                        json_string(l.stability)
                    )
                })
                .collect::<Vec<_>>()
                .join(",");
            println!(
                r#"{{{reduced},"matrix":[{}],"detuning":{},"status":{},"lags":[{}],"interaction":[{}],"relative_drift":[{}],"locks":[{}]}}"#,
                matrix(k),
                detuning,
                json_string(r.status),
                numbers(&r.lags),
                numbers(&r.h),
                numbers(&r.relative_drift),
                locks
            );
        } else {
            println!(
                r#"{{{reduced},"times":[{}],"samples":[{}],"adjoint":[{}]}}"#,
                numbers(&orbit.times),
                matrix(&orbit.samples),
                matrix(&response.adjoint)
            );
        }
        Ok(true)
    })
}
