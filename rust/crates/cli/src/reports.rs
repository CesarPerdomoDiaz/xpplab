use super::{add_override, cancellable, configured, load, unique, CliResult, Options};
use std::{ffi::OsString, path::Path, sync::Arc};

pub(super) fn execute(cmd: &str, mut raw: impl Iterator<Item = OsString>) -> CliResult<bool> {
    let path = raw.next().ok_or("missing .ode file")?;
    let mut config = Options::default();
    let mut args = Vec::new();
    while let Some(key) = raw.next() {
        let key = key.into_string().map_err(|_| "invalid UTF-8 option name")?;
        let value = raw
            .next()
            .ok_or_else(|| format!("missing value for {key}"))?;
        if key == "--cancel-file" {
            unique(&mut config.cancel_file, value.into(), &key)?;
            continue;
        }
        let value = value.into_string().map_err(|_| "invalid UTF-8 value")?;
        match key.as_str() {
            "--param" => add_override(&mut config.params, &value)?,
            "--initial" => add_override(&mut config.initial, &value)?,
            "--evaluator" if matches!(value.as_str(), "stack" | "register") => {
                unique(&mut config.evaluator, value, &key)?
            }
            "--set" => unique(&mut config.named_set, value, &key)?,
            _ => args.push((key, value)),
        }
    }
    let (mut definition, hash) = load(Path::new(&path))?;
    if config.evaluator.as_deref() == Some("register") {
        definition.compile_rhs().map_err(|e| e.to_string())?;
    }
    let mut exp = configured(&Arc::new(definition), &config)?;
    let args = args
        .iter()
        .map(|(k, v)| (k.as_str(), v.as_str()))
        .collect::<Vec<_>>();
    let report = cancellable(config.cancel_file.as_deref(), |token| {
        xpplab_core::scientific_report::compute(&mut exp, &hash, cmd, &args, token)
            .map_err(|e| e.to_string())
    })?;
    println!("{}", report.json);
    Ok(report.complete)
}
