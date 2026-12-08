use super::{
    add_override, cancellable, configured, dependency_json, finite, json_string, load, names,
    numbers, unique, CliResult, Options,
};
use std::{ffi::OsString, path::Path, sync::Arc};
use xpplab_core::analysis::periodic::{hopf, ShootingOptions};

fn pairs(values: &[(f64, f64)]) -> String {
    values
        .iter()
        .map(|(r, i)| format!("[{r},{i}]"))
        .collect::<Vec<_>>()
        .join(",")
}

pub(super) fn execute(cmd: &str, mut raw: impl Iterator<Item = OsString>) -> CliResult<bool> {
    let path = raw.next().ok_or("missing .ode file path")?;
    let mut opt = Options::default();
    let mut amplitude = None;
    let initialize = cmd == "hopf-orbit";
    while let Some(flag) = raw.next() {
        let flag = flag.to_str().ok_or("invalid UTF-8 option name")?;
        let value = raw
            .next()
            .ok_or_else(|| format!("missing value for {flag}"))?;
        let v = value.to_str().ok_or("invalid UTF-8 option")?;
        match flag {
            "--vary" => unique(&mut opt.vary, v.to_owned(), flag)?,
            "--set" => unique(&mut opt.named_set, v.to_owned(), flag)?,
            "--param" => add_override(&mut opt.params, v)?,
            "--initial" => add_override(&mut opt.initial, v)?,
            "--cancel-file" => unique(&mut opt.cancel_file, value.into(), flag)?,
            "--amplitude" if initialize => unique(&mut amplitude, finite(v)?, flag)?,
            "--grid" if initialize => unique(
                &mut opt.grid,
                v.parse().map_err(|_| "invalid shooting grid")?,
                flag,
            )?,
            "--tol" if initialize => unique(&mut opt.tolerance, finite(v)?, flag)?,
            _ => return Err(format!("unsupported option {flag} for {cmd}")),
        }
    }
    let parameter = opt.vary.as_deref().ok_or("--vary required")?;
    let (definition, hash) = load(Path::new(&path))?;
    let mut exp = configured(&Arc::new(definition), &opt)?;
    let eq = exp.initial_values().to_vec();
    let pars = numbers(exp.parameter_values());
    let prefix = format!(
        r#""schema_version":1,"backend":"rust","analysis":{},"source_sha256":{},"dependencies":{{{}}},"parameter":{},"states":[{}],"parameters":[{}],"parameter_values":[{}],"equilibrium":[{}]"#,
        json_string(cmd),
        json_string(&hash),
        dependency_json(exp.model()),
        json_string(parameter),
        names(exp.model().states()),
        names(exp.model().parameters()),
        pars,
        numbers(&eq)
    );
    let (critical, extra) = cancellable(opt.cancel_file.as_deref(), |token| {
        if initialize {
            let amplitude = amplitude.ok_or("--amplitude required")?;
            let default = ShootingOptions::default();
            let opts = ShootingOptions {
                steps: opt.grid.unwrap_or(default.steps),
                tolerance: opt.tolerance.unwrap_or(default.tolerance),
                ..default
            };
            let result = hopf::initialize(&mut exp, &eq, parameter, amplitude, opts, token)
                .map_err(|e| e.to_string())?;
            let orbit = result.orbit;
            let fields = format!(
                r#","amplitude":{amplitude},"grid":{},"tolerance":{},"orbit_parameter":{},"state":[{}],"period":{},"multipliers":[{}],"stability":{},"residual":{},"neutral_error":{}"#,
                opts.steps,
                opts.tolerance,
                result.parameter,
                numbers(&orbit.state),
                orbit.period,
                pairs(&orbit.multipliers),
                json_string(orbit.stability),
                orbit.residual,
                orbit.neutral_error
            );
            Ok((result.hopf, fields))
        } else {
            Ok((
                hopf::analyze(&mut exp, &eq, parameter, token).map_err(|e| e.to_string())?,
                String::new(),
            ))
        }
    })?;
    println!(
        r#"{{{prefix},"omega":{},"real_part":{},"equilibrium_residual":{},"crossing_speed":{},"coefficient":{},"resolution":{},"coefficients":[{}],"classification":{},"eigenvector":[{}]{extra}}}"#,
        critical.omega,
        critical.real_part,
        critical.equilibrium_residual,
        critical.crossing_speed,
        critical.coefficient,
        critical.resolution,
        numbers(&critical.coefficients),
        json_string(critical.classification),
        pairs(&critical.eigenvector)
    );
    Ok(true)
}
