use super::{
    add_override, cancellable, configured, dependency_json, finite, json_string, load, names,
    numbers, unique, CliResult, Options,
};
use std::{ffi::OsString, path::Path, sync::Arc};
use xpplab_core::analysis::section::poincare;

pub(super) fn execute(mut args: impl Iterator<Item = OsString>) -> CliResult<bool> {
    let path = args.next().ok_or("missing .ode file")?;
    let (mut axis, mut level, mut direction, mut cancel_file) = (None, None, None, None);
    let mut opts = Options::default();
    while let Some(flag) = args.next() {
        let flag = flag.to_str().ok_or("invalid option")?;
        let value = args.next().ok_or("missing option value")?;
        let v = value.to_str().ok_or("invalid option value")?;
        match flag {
            "--axis" => unique(&mut axis, v.to_ascii_lowercase(), flag)?,
            "--level" => unique(&mut level, finite(v)?, flag)?,
            "--direction" => unique(
                &mut direction,
                match v {
                    "rising" => true,
                    "falling" => false,
                    _ => return Err("unknown crossing direction".into()),
                },
                flag,
            )?,
            "--dt" => unique(&mut opts.dt, finite(v)?, flag)?,
            "--total" => unique(&mut opts.total, finite(v)?, flag)?,
            "--param" => add_override(&mut opts.params, v)?,
            "--initial" => add_override(&mut opts.initial, v)?,
            "--cancel-file" => unique(&mut cancel_file, std::path::PathBuf::from(v), flag)?,
            _ => return Err(format!("unsupported section option {flag}")),
        }
    }
    let (model, hash) = load(Path::new(&path))?;
    let axis = axis.ok_or("--axis required")?;
    let i = model
        .states()
        .iter()
        .position(|v| v == &axis)
        .ok_or("unknown physical state")?;
    let (level, rising) = (level.unwrap_or(0.), direction.unwrap_or(true));
    let exp = configured(&Arc::new(model), &opts)?;
    let mut s = exp.model().settings();
    s.dt = opts.dt.unwrap_or(s.dt);
    s.total = opts.total.unwrap_or(s.total);
    s = exp.growing_storage(s).map_err(|e| e.to_string())?;
    let result = cancellable(cancel_file.as_deref(), |cancel| {
        poincare(&exp, s, i, level, rising, cancel).map_err(|e| e.to_string())
    })?;
    let points = result
        .states
        .iter()
        .map(|r| format!("[{}]", numbers(r)))
        .collect::<Vec<_>>()
        .join(",");
    println!(
        r#"{{"schema_version":1,"backend":"rust","analysis":"sampled_section","source_sha256":{},"dependencies":{{{}}},"method":{},"dt":{},"nout":{},"total":{},"states":[{}],"axis":{},"level":{},"direction":{},"observations":{},"times":[{}],"points":[{}],"return_intervals":[{}],"mean_period":{}}}"#,
        json_string(&hash),
        dependency_json(exp.model()),
        json_string(s.method.name()),
        s.dt,
        s.nout,
        s.total,
        names(exp.model().states()),
        json_string(&axis),
        level,
        json_string(if rising { "rising" } else { "falling" }),
        result.observations,
        numbers(&result.times),
        points,
        numbers(&result.intervals),
        result
            .mean_period
            .map(|p| p.to_string())
            .unwrap_or("null".into())
    );
    Ok(true)
}
