#![forbid(unsafe_code)]

mod sweep;

use std::env;
use std::fs::File;
use std::io::{self, BufWriter, Read, Write};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, Arc};
use std::thread;
use std::time::Duration;
use xpplab_core::{Experiment, Model, MAX_SOURCE_BYTES};

const USAGE: &str = "\
xpplab-rs inspect MODEL
xpplab-rs rhs MODEL [--time T] [--param NAME=VALUE] [--initial NAME=VALUE]
xpplab-rs run MODEL --dt DT --steps N [--param NAME=VALUE] [--initial NAME=VALUE] [--cancel-file PATH]
xpplab-rs sweep MODEL --dt DT --steps N --vary NAME --values V1,V2,... [--jobs N] [--param NAME=VALUE] [--initial NAME=VALUE] [--cancel-file PATH]

run prints trajectory CSV on stdout and JSON diagnostics on stderr. sweep prints
one CSV row per input value in input order. Create the cancellation file to stop
an active run or sweep. Each override option may be repeated for distinct names.";

type CliResult<T> = Result<T, String>;
type Overrides = Vec<(String, f64)>;

#[derive(Default)]
struct Options {
    dt: Option<f64>,
    steps: Option<usize>,
    time: Option<f64>,
    params: Overrides,
    initial: Overrides,
    vary: Option<String>,
    values: Option<Vec<f64>>,
    jobs: Option<usize>,
    cancel_file: Option<PathBuf>,
}

fn finite(value: &str) -> CliResult<f64> {
    value
        .parse::<f64>()
        .ok()
        .filter(|x| x.is_finite())
        .ok_or_else(|| format!("expected a finite number, got {value}"))
}

fn unique<T>(dst: &mut Option<T>, value: T, option: &str) -> CliResult<()> {
    if dst.is_some() {
        return Err(format!("duplicate option {option}"));
    }
    *dst = Some(value);
    Ok(())
}

fn add_override(list: &mut Overrides, value: &str) -> CliResult<()> {
    let (name, value) = value.split_once('=').ok_or("expected NAME=VALUE")?;
    if name.is_empty() || list.iter().any(|(n, _)| n.eq_ignore_ascii_case(name)) {
        return Err(format!("empty or repeated override name {name:?}"));
    }
    list.push((name.to_owned(), finite(value)?));
    Ok(())
}

fn options(cmd: &str, mut args: impl Iterator<Item = String>) -> CliResult<Options> {
    let mut opt = Options::default();
    while let Some(flag) = args.next() {
        let value = args
            .next()
            .ok_or_else(|| format!("missing value for {flag}"))?;
        let integrates = matches!(cmd, "run" | "sweep");
        match flag.as_str() {
            "--param" if cmd != "inspect" => add_override(&mut opt.params, &value)?,
            "--initial" if cmd != "inspect" => add_override(&mut opt.initial, &value)?,
            "--time" if cmd == "rhs" => unique(&mut opt.time, finite(&value)?, &flag)?,
            "--dt" if integrates => unique(&mut opt.dt, finite(&value)?, &flag)?,
            "--steps" if integrates => unique(
                &mut opt.steps,
                value.parse().map_err(|_| "invalid step count")?,
                &flag,
            )?,
            "--cancel-file" if integrates => unique(&mut opt.cancel_file, value.into(), &flag)?,
            "--vary" if cmd == "sweep" => unique(&mut opt.vary, value, &flag)?,
            "--values" if cmd == "sweep" => {
                let values = value
                    .split(',')
                    .take(sweep::MAX_CASES + 1)
                    .map(finite)
                    .collect::<CliResult<Vec<_>>>()?;
                if values.len() > sweep::MAX_CASES {
                    return Err(format!(
                        "a sweep accepts at most {} values",
                        sweep::MAX_CASES
                    ));
                }
                unique(&mut opt.values, values, &flag)?;
            }
            "--jobs" if cmd == "sweep" => unique(
                &mut opt.jobs,
                value.parse().map_err(|_| "invalid worker count")?,
                &flag,
            )?,
            _ => return Err(format!("unsupported option {flag} for {cmd}")),
        }
    }
    Ok(opt)
}

fn load(path: &Path) -> CliResult<Model> {
    let mut source = String::new();
    let file = File::open(path).map_err(|e| format!("{}: {e}", path.display()))?;
    file.take(MAX_SOURCE_BYTES as u64 + 1)
        .read_to_string(&mut source)
        .map_err(|e| e.to_string())?;
    if source.len() > MAX_SOURCE_BYTES {
        return Err(format!("model source exceeds {MAX_SOURCE_BYTES} bytes"));
    }
    Model::parse(&source).map_err(|e| e.to_string())
}

fn configured(model: &Arc<Model>, opt: &Options) -> CliResult<Experiment> {
    let mut exp = Experiment::new(Arc::clone(model));
    for (name, value) in &opt.params {
        exp.set_parameter(name, *value).map_err(|e| e.to_string())?;
    }
    for (name, value) in &opt.initial {
        exp.set_initial(name, *value).map_err(|e| e.to_string())?;
    }
    Ok(exp)
}

fn json_string(value: &str) -> String {
    use std::fmt::Write as _;
    let mut result = String::from("\"");
    for c in value.chars() {
        match c {
            '"' => result.push_str("\\\""),
            '\\' => result.push_str("\\\\"),
            c if c.is_control() => write!(&mut result, "\\u{:04x}", c as u32).unwrap(),
            c => result.push(c),
        }
    }
    result.push('"');
    result
}

fn names(values: &[String]) -> String {
    values
        .iter()
        .map(|s| json_string(s))
        .collect::<Vec<_>>()
        .join(",")
}

fn numbers(values: &[f64]) -> String {
    values
        .iter()
        .map(f64::to_string)
        .collect::<Vec<_>>()
        .join(",")
}

fn cancellable<T>(
    path: Option<&Path>,
    action: impl FnOnce(&AtomicBool) -> CliResult<T>,
) -> CliResult<T> {
    let cancelled = AtomicBool::new(false);
    let Some(path) = path else {
        return action(&cancelled);
    };
    if path.try_exists().map_err(|e| e.to_string())? {
        return Err("cancelled before start".into());
    }
    thread::scope(|scope| {
        let (finished, receiver) = mpsc::channel::<()>();
        let flag = &cancelled;
        let watcher = thread::Builder::new()
            .name("cancel-file".into())
            .spawn_scoped(scope, move || loop {
                if path.try_exists().unwrap_or(true) {
                    flag.store(true, Ordering::Release);
                    break;
                }
                if receiver.recv_timeout(Duration::from_millis(20))
                    != Err(mpsc::RecvTimeoutError::Timeout)
                {
                    break;
                }
            })
            .map_err(|e| e.to_string())?;
        let result = action(&cancelled);
        drop(finished);
        watcher.join().map_err(|_| "cancellation watcher failed")?;
        result
    })
}

fn execute() -> CliResult<()> {
    // Keep file paths as OS strings so Windows/Unix native path encodings work.
    let mut raw = env::args_os().skip(1);
    let cmd = raw
        .next()
        .and_then(|v| v.into_string().ok())
        .unwrap_or_default();
    if matches!(cmd.as_str(), "-h" | "--help" | "help") {
        println!("{USAGE}");
        return Ok(());
    }
    if !matches!(cmd.as_str(), "inspect" | "rhs" | "run" | "sweep") {
        return Err(USAGE.to_owned());
    }
    let path = raw.next().ok_or("missing .ode file path")?;
    let args = raw
        .map(|v| v.into_string().map_err(|_| "option is not valid UTF-8"))
        .collect::<Result<Vec<_>, _>>()?;
    let opt = options(&cmd, args.into_iter())?;
    let model = Arc::new(load(Path::new(&path))?);
    let settings = model.settings();
    let mut out = BufWriter::new(io::stdout().lock());
    let io_err = |e: io::Error| e.to_string();
    match cmd.as_str() {
        "inspect" => writeln!(out, "{{\"states\":[{}],\"initial\":[{}],\"parameters\":[{}],\"parameter_values\":[{}],\"t0\":{},\"dt\":{},\"total\":{}}}",
            names(model.states()), numbers(model.initial_values()), names(model.parameters()), numbers(model.parameter_values()), settings.t0, settings.dt, settings.total).map_err(io_err)?,
        "rhs" => {
            let exp = configured(&model, &opt)?;
            let time = opt.time.unwrap_or(settings.t0);
            let rhs = exp.rhs(time, exp.initial_values()).map_err(|e| e.to_string())?;
            writeln!(out, "{{\"time\":{time},\"rhs\":[{}]}}", numbers(&rhs)).map_err(io_err)?;
        }
        _ => {
            let dt = opt.dt.ok_or("--dt is required")?;
            let steps = opt.steps.ok_or("--steps is required")?;
            if dt <= 0.0 || steps == 0 { return Err("--dt and --steps must be positive".into()) }
            cancellable(opt.cancel_file.as_deref(), |cancel| {
                if cmd == "sweep" {
                    return sweep::run(&model, &opt, dt, steps, cancel, &mut out);
                }
                let exp = configured(&model, &opt)?;
                let trajectory = exp.integrate(dt, steps, cancel).map_err(|e| e.to_string())?;
                writeln!(out, "time,{}", model.states().join(",")).map_err(io_err)?;
                for (time, row) in trajectory.times.iter().zip(trajectory.values.chunks_exact(model.states().len())) {
                    write!(out, "{time}").map_err(io_err)?;
                    for value in row { write!(out, ",{value}").map_err(io_err)?; }
                    writeln!(out).map_err(io_err)?;
                }
                out.flush().map_err(io_err)?;
                eprintln!("{{\"method\":\"rk4\",\"steps\":{},\"rhs_evaluations\":{},\"rows\":{}}}",
                    trajectory.steps, trajectory.rhs_evaluations, trajectory.times.len());
                Ok(())
            })?;
        }
    }
    out.flush().map_err(io_err)
}

fn main() -> ExitCode {
    match execute() {
        Ok(()) => ExitCode::SUCCESS,
        Err(msg) => {
            eprintln!("{{\"error\":{}}}", json_string(&msg));
            ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn active_cancellation_file_signals_integration() {
        let path = env::temp_dir().join(format!("xpplab-rs-cancel-{}", std::process::id()));
        let result = cancellable(Some(&path), |flag| {
            std::fs::write(&path, b"").map_err(|e| e.to_string())?;
            let deadline = std::time::Instant::now() + Duration::from_secs(3);
            while !flag.load(Ordering::Acquire) && std::time::Instant::now() < deadline {
                thread::sleep(Duration::from_millis(5));
            }
            Ok(flag.load(Ordering::Acquire))
        });
        std::fs::remove_file(path).unwrap();
        assert_eq!(result, Ok(true));
    }
}
