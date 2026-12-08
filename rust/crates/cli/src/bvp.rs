use super::*;
use std::ffi::OsString;
use xpplab_core::analysis::bvp::{self, Status};

pub(super) fn execute(mut raw: impl Iterator<Item = OsString>) -> CliResult<bool> {
    let path = raw.next().ok_or("missing .ode file")?;
    let mut opt = Options::default();
    let (mut end, mut iterations) = (None, None);
    while let Some(flag) = raw.next() {
        let key = flag.to_str().ok_or("invalid UTF-8 argument")?;
        let value = raw
            .next()
            .ok_or_else(|| format!("missing value for {key}"))?;
        if key == "--cancel-file" {
            unique(&mut opt.cancel_file, value.into(), key)?;
            continue;
        }
        let s = value.to_str().ok_or("invalid UTF-8 argument")?;
        match key {
            "--param" => add_override(&mut opt.params, s)?,
            "--initial" => add_override(&mut opt.initial, s)?,
            "--t0" => unique(&mut opt.t0, finite(s)?, key)?,
            "--end" => unique(&mut end, finite(s)?, key)?,
            "--grid" => unique(
                &mut opt.grid,
                s.parse().map_err(|_| "invalid BVP mesh")?,
                key,
            )?,
            "--tol" => unique(&mut opt.tolerance, finite(s)?, key)?,
            "--iterations" => unique(
                &mut iterations,
                s.parse().map_err(|_| "invalid Newton iteration limit")?,
                key,
            )?,
            _ => return Err(format!("unsupported BVP option {key}")),
        }
    }
    let (model, hash) = load(Path::new(&path))?;
    let model = Arc::new(model);
    let exp = configured(&model, &opt)?;
    let source = model.settings();
    let start = opt.t0.unwrap_or(source.t0);
    let end = end.unwrap_or(start + source.total.copysign(source.dt));
    let steps = opt
        .grid
        .unwrap_or_else(|| ((end - start) / source.dt).abs().round().max(1.) as usize);
    let settings = bvp::Options {
        start,
        end,
        steps,
        tolerance: opt.tolerance.unwrap_or(1e-8),
        iterations: iterations.unwrap_or(16),
    };
    let result = cancellable(opt.cancel_file.as_deref(), |token| {
        bvp::solve(&exp, settings, token).map_err(|e| e.to_string())
    })?;
    let dependencies = model
        .dependencies()
        .iter()
        .map(|(k, v)| format!("{}:{}", json_string(k), json_string(v)))
        .collect::<Vec<_>>()
        .join(",");
    let states = result
        .states
        .iter()
        .map(|row| format!("[{}]", numbers(row)))
        .collect::<Vec<_>>()
        .join(",");
    let residual = result
        .residual
        .as_ref()
        .map_or_else(|| "null".into(), |v| format!("[{}]", numbers(v)));
    let message = result
        .message
        .as_deref()
        .map_or_else(|| "null".into(), json_string);
    println!("{{\"source_sha256\":\"{hash}\",\"dependencies\":{{{dependencies}}},\"executed_backend\":\"rust\",\"method\":\"two_point_damped_shooting_rk4\",\"output_precision\":\"binary64\",\"status\":\"{}\",\"message\":{message},\"t0\":{start},\"end\":{end},\"steps\":{steps},\"tolerance\":{},\"iteration_limit\":{},\"iterations\":{},\"shots\":{},\"rhs_evaluations\":{},\"state_names\":[{}],\"parameter_names\":[{}],\"parameters\":[{}],\"guess\":[{}],\"times\":[{}],\"states\":[{states}],\"boundary_residual\":{residual}}}",
      result.status.name(),settings.tolerance,settings.iterations,result.iterations,result.shots,result.rhs_evaluations,names(model.states()),names(model.parameters()),numbers(exp.parameter_values()),numbers(exp.initial_values()),numbers(&result.times));
    Ok(result.status == Status::Converged)
}
