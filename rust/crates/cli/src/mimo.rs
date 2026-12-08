use super::{
    add_override, configured, dependency_json, finite, json_string, load, names, numbers, unique,
    CliResult, Options,
};
use std::{ffi::OsString, path::Path, sync::Arc};
use xpplab_core::analysis::control::linearize_mimo;

fn matrix(rows: &[Vec<f64>]) -> String {
    rows.iter()
        .map(|r| format!("[{}]", numbers(r)))
        .collect::<Vec<_>>()
        .join(",")
}
fn channels(value: &str) -> CliResult<Vec<String>> {
    let v: Vec<_> = value.split(',').map(str::to_owned).collect();
    if v.len() > 8 || v.iter().any(|s| s.is_empty()) {
        return Err("expected one to eight comma-separated channel names".into());
    }
    Ok(v)
}
pub(super) fn execute(mut args: impl Iterator<Item = OsString>) -> CliResult<bool> {
    let path = args.next().ok_or("missing .ode file")?;
    let mut opt = Options::default();
    let (mut inputs, mut outputs, mut omega) = (None, None, None);
    while let Some(flag) = args.next() {
        let flag = flag.to_str().ok_or("invalid option")?;
        let value = args.next().ok_or("missing option value")?;
        let value = value.to_str().ok_or("invalid option value")?;
        match flag {
            "--inputs" => unique(&mut inputs, channels(value)?, flag)?,
            "--outputs" => unique(&mut outputs, channels(value)?, flag)?,
            "--omega" => {
                let v = value
                    .split(',')
                    .map(finite)
                    .collect::<CliResult<Vec<_>>>()?;
                if v.len() > 256 {
                    return Err("frequency limit is 256".into());
                }
                unique(&mut omega, v, flag)?;
            }
            "--param" => add_override(&mut opt.params, value)?,
            "--initial" => add_override(&mut opt.initial, value)?,
            "--set" => unique(&mut opt.named_set, value.to_owned(), flag)?,
            _ => return Err(format!("unsupported MIMO option {flag}")),
        }
    }
    let inputs = inputs.ok_or("--inputs required")?;
    let outputs = outputs.ok_or("--outputs required")?;
    let (model, hash) = load(Path::new(&path))?;
    let mut exp = configured(&Arc::new(model), &opt)?;
    let system = linearize_mimo(
        &mut exp,
        &inputs.iter().map(String::as_str).collect::<Vec<_>>(),
        &outputs.iter().map(String::as_str).collect::<Vec<_>>(),
    )
    .map_err(|e| e.to_string())?;
    let mut responses = Vec::new();
    for w in omega.unwrap_or_default() {
        let (re, im) = system.frequency_response(w).map_err(|e| e.to_string())?;
        responses.push(format!(
            r#"{{"omega":{w},"real":[{}],"imaginary":[{}]}}"#,
            matrix(&re),
            matrix(&im)
        ));
    }
    println!(
        r#"{{"schema_version":1,"backend":"rust","analysis":"mimo","source_sha256":{},"dependencies":{{{}}},"states":[{}],"inputs":[{}],"outputs":[{}],"initial":[{}],"parameters":[{}],"parameter_values":[{}],"operating_residual":{},"A":[{}],"B":[{}],"controllability_rank":{},"observability_rank":{},"frequency_response":[{}]}}"#,
        json_string(&hash),
        dependency_json(exp.model()),
        names(exp.model().states()),
        names(&inputs),
        names(&outputs),
        numbers(exp.initial_values()),
        names(exp.model().parameters()),
        numbers(exp.parameter_values()),
        system.operating_residual,
        matrix(&system.a),
        matrix(&system.b),
        system.controllability_rank,
        system.observability_rank,
        responses.join(",")
    );
    Ok(true)
}
