use super::*;
use std::ffi::OsString;
use std::io::{Read, Write};
use xpplab_core::delay::{DelaySession, MAX_CHECKPOINT_BYTES};

pub(super) fn execute(mut raw: impl Iterator<Item = OsString>) -> CliResult<bool> {
    let model_path = raw.next().ok_or("missing .ode file")?;
    let mut opt = Options::default();
    let (mut steps, mut save, mut restore) = (None, None, None);
    while let Some(flag) = raw.next() {
        let key = flag.to_str().ok_or("invalid UTF-8 argument")?;
        let value = raw
            .next()
            .ok_or_else(|| format!("missing value for {key}"))?;
        match key {
            "--restore" => {
                unique(&mut restore, PathBuf::from(value), key)?;
                continue;
            }
            "--save" => {
                unique(&mut save, PathBuf::from(value), key)?;
                continue;
            }
            "--cancel-file" => {
                unique(&mut opt.cancel_file, PathBuf::from(value), key)?;
                continue;
            }
            _ => {}
        }
        let v = value.to_str().ok_or("invalid UTF-8 option value")?;
        match key {
            "--param" => add_override(&mut opt.params, v)?,
            "--initial" => add_override(&mut opt.initial, v)?,
            "--steps" => unique(
                &mut steps,
                v.parse::<usize>().map_err(|_| "invalid step count")?,
                key,
            )?,
            "--dt" => unique(&mut opt.dt, finite(v)?, key)?,
            "--t0" => unique(&mut opt.t0, finite(v)?, key)?,
            "--bound" => unique(&mut opt.bound, finite(v)?, key)?,
            _ => return Err(format!("unsupported delay checkpoint option {key}")),
        }
    }
    let count = steps.ok_or("--steps is required")?;
    let (model, hash) = load(Path::new(&model_path))?;
    let model = Arc::new(model);
    let exp = configured(&model, &opt)?;
    let mut settings = model.settings();
    if let Some(dt) = opt.dt {
        settings.dt = dt;
    }
    if let Some(t0) = opt.t0 {
        settings.t0 = t0;
    }
    if let Some(bound) = opt.bound {
        settings.bound = bound;
    }
    let mut session = if let Some(path) = restore {
        let mut bytes = Vec::new();
        std::fs::File::open(path)
            .map_err(|e| e.to_string())?
            .take((MAX_CHECKPOINT_BYTES + 1) as u64)
            .read_to_end(&mut bytes)
            .map_err(|e| e.to_string())?;
        DelaySession::restore(&exp, settings, &bytes)
    } else {
        DelaySession::new(&exp, settings)
    }
    .map_err(|e| e.to_string())?;
    let start = session.time();
    let out = cancellable(opt.cancel_file.as_deref(), |token| {
        session.advance(count, token).map_err(|e| e.to_string())
    })?;
    let bytes = session.checkpoint();
    if let Some(path) = save {
        let mut file = std::fs::File::create_new(&path)
            .map_err(|e| format!("creating new delay checkpoint: {e}"))?;
        file.write_all(&bytes)
            .and_then(|()| file.sync_all())
            .map_err(|e| format!("writing delay checkpoint: {e}"))?;
    }
    let status = match out.termination {
        Termination::Completed => "completed",
        Termination::Cancelled => "cancelled",
        Termination::Bound => "bound",
        _ => "numerical_failure",
    };
    println!(
        r#"{{"schema_version":1,"backend":"rust","method":"rk4_delay","output_precision":"binary64","source_sha256":"{hash}","dependencies":{{{}}},"history_identity":"{}","checkpoint_sha256":"{}","checkpoint_bytes":{},"interpolation":"{}","dt":{},"start_time":{start},"time":{},"requested_steps":{count},"committed_steps":{},"total_steps":{},"rhs_evaluations":{},"status":"{status}","message":{},"state_names":[{}],"state":[{}],"auxiliary_names":[{}],"auxiliaries":[{}]}}"#,
        dependency_json(&model),
        session.identity(),
        xpplab_core::source_fingerprint(&bytes),
        bytes.len(),
        session.interpolation(),
        settings.dt,
        session.time(),
        out.steps,
        session.total_steps(),
        out.rhs_evaluations,
        out.message
            .as_deref()
            .map_or_else(|| "null".to_owned(), json_string),
        names(model.states()),
        numbers(session.state()),
        names(model.auxiliaries()),
        numbers(session.auxiliaries())
    );
    Ok(out.termination == Termination::Completed)
}
