#![forbid(unsafe_code)]

mod adaptive;
mod scientific;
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
use xpplab_core::{Experiment, Method, Model, Settings, Termination, MAX_SOURCE_BYTES};

const USAGE: &str = "\
xpplab-rs inspect MODEL
xpplab-rs rhs MODEL [--time T] [--param NAME=VALUE] [--initial NAME=VALUE]
xpplab-rs equilibrium MODEL [--initial NAME=SEED] [--tol TOL]
xpplab-rs branch MODEL --vary PARAMETER --ds DS --steps N
xpplab-rs field|nullclines MODEL --x MIN,MAX [--y MIN,MAX] [--cells N]
xpplab-rs cobweb MODEL --steps N
xpplab-rs run MODEL [--dt DT] [--steps N | --total DURATION] [--method METHOD] [--param NAME=VALUE] [--initial NAME=VALUE] [--cancel-file PATH]
xpplab-rs sweep MODEL --dt DT --steps N (--vary PARAMETER | --vary-initial STATE) --values V1,V2,... [--jobs N] [--param NAME=VALUE] [--initial NAME=VALUE] [--cancel-file PATH]

run prints trajectory CSV on stdout and JSON diagnostics on stderr. sweep prints
one CSV row per input value in input order. Create the cancellation file to stop
an active run or sweep. Each override option may be repeated for distinct names.";

type CliResult<T> = Result<T, String>;
type Overrides = Vec<(String, f64)>;

#[derive(Default)]
struct Options {
    dt: Option<f64>,
    total: Option<f64>,
    t0: Option<f64>,
    nout: Option<usize>,
    trans: Option<f64>,
    bound: Option<f64>,
    maxstor: Option<usize>,
    method: Option<String>,
    atol: Option<f64>,
    rtol: Option<f64>,
    tolerance: Option<f64>,
    ds: Option<f64>,
    x: Option<[f64; 2]>,
    y: Option<[f64; 2]>,
    cells: Option<usize>,
    vary_initial: Option<String>,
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
        let integrates = matches!(cmd, "run" | "sweep" | "cobweb");
        match flag.as_str() {
            "--param" if cmd != "inspect" => add_override(&mut opt.params, &value)?,
            "--initial" if cmd != "inspect" => add_override(&mut opt.initial, &value)?,
            "--time" if cmd == "rhs" => unique(&mut opt.time, finite(&value)?, &flag)?,
            "--method"
                if integrates
                    && (Method::parse(&value).is_some() || (cmd == "run" && value == "bs32")) =>
            {
                unique(&mut opt.method, value, &flag)?
            }
            "--atol" if cmd == "run" => unique(&mut opt.atol, finite(&value)?, &flag)?,
            "--rtol" if cmd == "run" => unique(&mut opt.rtol, finite(&value)?, &flag)?,
            "--total" if integrates => unique(&mut opt.total, finite(&value)?, &flag)?,
            "--t0" if integrates => unique(&mut opt.t0, finite(&value)?, &flag)?,
            "--trans" if integrates => unique(&mut opt.trans, finite(&value)?, &flag)?,
            "--bound" if integrates => unique(&mut opt.bound, finite(&value)?, &flag)?,
            "--nout" if integrates => unique(
                &mut opt.nout,
                value.parse().map_err(|_| "invalid sampling interval")?,
                &flag,
            )?,
            "--maxstor" if integrates => unique(
                &mut opt.maxstor,
                value.parse().map_err(|_| "invalid storage limit")?,
                &flag,
            )?,
            "--tol" if matches!(cmd, "equilibrium" | "branch" | "nullclines") => {
                unique(&mut opt.tolerance, finite(&value)?, &flag)?
            }
            "--ds" if cmd == "branch" => unique(&mut opt.ds, finite(&value)?, &flag)?,
            "--x" | "--y" if matches!(cmd, "field" | "nullclines") => {
                let (lo, hi) = value.split_once(',').ok_or("expected MIN,MAX")?;
                unique(
                    if flag == "--x" {
                        &mut opt.x
                    } else {
                        &mut opt.y
                    },
                    [finite(lo)?, finite(hi)?],
                    &flag,
                )?;
            }
            "--cells" if matches!(cmd, "field" | "nullclines") => unique(
                &mut opt.cells,
                value.parse().map_err(|_| "invalid grid size")?,
                &flag,
            )?,
            "--vary-initial" if cmd == "sweep" => unique(&mut opt.vary_initial, value, &flag)?,
            "--dt" if integrates => unique(&mut opt.dt, finite(&value)?, &flag)?,
            "--steps" if integrates || cmd == "branch" => unique(
                &mut opt.steps,
                value.parse().map_err(|_| "invalid step count")?,
                &flag,
            )?,
            "--cancel-file" if integrates => unique(&mut opt.cancel_file, value.into(), &flag)?,
            "--vary" if matches!(cmd, "sweep" | "branch") => unique(&mut opt.vary, value, &flag)?,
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

fn load(path: &Path) -> CliResult<(Model, String)> {
    let mut source = String::new();
    let file = File::open(path).map_err(|e| format!("{}: {e}", path.display()))?;
    file.take(MAX_SOURCE_BYTES as u64 + 1)
        .read_to_string(&mut source)
        .map_err(|e| e.to_string())?;
    if source.len() > MAX_SOURCE_BYTES {
        return Err(format!("model source exceeds {MAX_SOURCE_BYTES} bytes"));
    }
    Ok((
        Model::parse(&source).map_err(|e| e.to_string())?,
        xpplab_core::source_fingerprint(source.as_bytes()),
    ))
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
        cancelled.store(true, Ordering::Release);
        return action(&cancelled);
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

fn run_settings(mut settings: Settings, opt: &Options) -> CliResult<Settings> {
    if opt.steps.is_some() && opt.total.is_some() {
        return Err("--steps and --total are mutually exclusive".into());
    }
    if opt.method.as_deref() != Some("bs32") && (opt.atol.is_some() || opt.rtol.is_some()) {
        return Err("--atol and --rtol require --method bs32".into());
    }
    if opt.method.as_deref() == Some("bs32") && settings.method == Method::Discrete {
        return Err("adaptive integration requires a continuous model".into());
    }
    if let Some(method) = opt.method.as_deref().and_then(Method::parse) {
        if (settings.method == Method::Discrete) != (method == Method::Discrete) {
            return Err("cannot change between a map and a continuous ODE".into());
        }
        settings.method = method;
    }
    if let Some(dt) = opt.dt {
        settings.dt = dt;
    }
    if settings.method == Method::Discrete && settings.dt.abs() != 1.0 {
        return Err("discrete maps require a unit step".into());
    }
    if let Some(t0) = opt.t0 {
        settings.t0 = t0;
    }
    if let Some(trans) = opt.trans {
        settings.trans = trans;
    }
    if let Some(bound) = opt.bound {
        settings.bound = bound;
    }
    if let Some(nout) = opt.nout {
        settings.nout = nout;
    }
    if let Some(limit) = opt.maxstor {
        settings.maxstor = limit;
    }
    if let Some(total) = opt.total {
        settings.total = total;
    }
    Ok(settings)
}

fn execute() -> CliResult<bool> {
    let mut raw = env::args_os().skip(1);
    let cmd = raw
        .next()
        .and_then(|v| v.into_string().ok())
        .unwrap_or_default();
    if matches!(cmd.as_str(), "-h" | "--help" | "help") {
        println!("{USAGE}");
        return Ok(true);
    }
    if !matches!(
        cmd.as_str(),
        "inspect"
            | "rhs"
            | "run"
            | "sweep"
            | "cobweb"
            | "equilibrium"
            | "branch"
            | "nullclines"
            | "field"
    ) {
        return Err(USAGE.to_owned());
    }
    let path = raw.next().ok_or("missing .ode file path")?;
    let args = raw
        .map(|v| v.into_string().map_err(|_| "option is not valid UTF-8"))
        .collect::<Result<Vec<_>, _>>()?;
    let opt = options(&cmd, args.into_iter())?;
    let (definition, fingerprint) = load(Path::new(&path))?;
    let model = Arc::new(definition);
    let settings = run_settings(model.settings(), &opt)?;
    let is_adaptive = opt.method.as_deref() == Some("bs32");
    let method = if is_adaptive {
        "bs32"
    } else {
        settings.method.name()
    };
    let mut out = BufWriter::new(io::stdout().lock());
    let io_err = |e: io::Error| e.to_string();
    let exp = configured(&model, &opt)?;
    match cmd.as_str() {
        "inspect" => writeln!(out,"{{\"protocol_version\":2,\"source_fingerprint\":\"{fingerprint}\",\"states\":[{}],\"initial\":[{}],\"parameters\":[{}],\"parameter_values\":[{}],\"auxiliaries\":[{}],\"method\":\"{method}\",\"rtol\":{},\"atol\":{},\"t0\":{},\"dt\":{},\"total\":{},\"trans\":{},\"nout\":{},\"maxstor\":{},\"bound\":{}}}",
            names(model.states()),numbers(model.initial_values()),names(model.parameters()),numbers(model.parameter_values()),names(model.auxiliaries()),xpplab_core::AdaptiveOptions::default().rtol,xpplab_core::AdaptiveOptions::default().atol,settings.t0,settings.dt,settings.total,settings.trans,settings.nout,settings.maxstor,settings.bound).map_err(io_err)?,
        "rhs" => {
            let time=opt.time.unwrap_or(settings.t0);
            let rhs=exp.rhs(time,exp.initial_values()).map_err(|e|e.to_string())?;
            writeln!(out,"{{\"time\":{time},\"rhs\":[{}]}}", numbers(&rhs)).map_err(io_err)?;
        }
        "sweep" => {cancellable(opt.cancel_file.as_deref(), |cancel| sweep::run(&model,&opt,settings,cancel,&mut out))?;}
        "run"|"cobweb" => {
            if cmd=="cobweb" && (model.states().len()!=1 || settings.method!=Method::Discrete || settings.nout!=1 || settings.trans!=0.0) {
                return Err("cobweb requires a scalar discrete map with every iteration stored".into());
            }
            let (run,extra)=cancellable(opt.cancel_file.as_deref(),|cancel|{
                if is_adaptive {
                    let defaults=xpplab_core::AdaptiveOptions::default();
                    let options=xpplab_core::AdaptiveOptions {atol:opt.atol.unwrap_or(defaults.atol),rtol:opt.rtol.unwrap_or(defaults.rtol),..defaults};
                    let adaptive=adaptive::run(&exp,settings,opt.steps,options,cancel)?;
                    let meta=format!(",\"atol\":{},\"rtol\":{},\"accepted_steps\":{},\"rejected_steps\":{}",options.atol,options.rtol,adaptive.accepted,adaptive.rejected);
                    return Ok((adaptive.outcome,meta));
                }
                let run=match opt.steps {Some(n)=>exp.run_steps(settings,n,cancel),None=>exp.run(settings,cancel)}.map_err(|e|e.to_string())?;
                Ok((run,String::new()))
            })?;
            let tr=&run.trajectory;
            if cmd=="cobweb" {
                writeln!(out,"iteration,x,y").map_err(io_err)?;
                for (i,pair) in tr.values.windows(2).enumerate() {
                    let (x,y)=(pair[0],pair[1]);
                    writeln!(out,"{i},{x},{x}\n{i},{x},{y}\n{i},{y},{y}").map_err(io_err)?;
                }
            } else {
                write!(out,"time").map_err(io_err)?;
                for name in model.states().iter().chain(model.auxiliaries()) {write!(out,",{name}").map_err(io_err)?;}
                writeln!(out).map_err(io_err)?;
                let n=model.states().len();
                let a=model.auxiliaries().len();
                for (i,time) in tr.times.iter().enumerate() {
                    write!(out,"{time}").map_err(io_err)?;
                    for v in tr.values[i*n..(i+1)*n].iter().chain(&tr.auxiliary_values[i*a..(i+1)*a]) {write!(out,",{v}").map_err(io_err)?;}
                    writeln!(out).map_err(io_err)?;
                }
            }
            out.flush().map_err(io_err)?;
            let status=match run.termination {
                Termination::Event(_)=>"event",Termination::Completed=>"completed",Termination::Cancelled=>"cancelled",Termination::Bound=>"bound",
                Termination::NumericalFailure=>"numerical_failure",Termination::StorageLimit=>"storage_limit",
            };
            let last=tr.times.last().map_or_else(||"null".to_owned(),f64::to_string);
            let message=run.message.as_deref().map_or_else(||"null".to_owned(),json_string);
            eprintln!("{{\"protocol_version\":2,\"source_fingerprint\":\"{fingerprint}\",\"status\":\"{status}\",\"message\":{message},\"selected_backend\":\"rust\",\"executed_backend\":\"rust\",\"output_precision\":\"binary64\",\"method\":\"{method}\",\"dt\":{},\"t0\":{},\"trans\":{},\"nout\":{},\"bound\":{},\"maxstor\":{},\"requested_endpoint\":{},\"achieved_time\":{},\"last_stored_time\":{last},\"steps\":{},\"rhs_evaluations\":{},\"rows\":{}{extra}}}",settings.dt,settings.t0,settings.trans,settings.nout,settings.bound,settings.maxstor,run.requested_end,run.solver_time,tr.steps,tr.rhs_evaluations,tr.times.len());
            return Ok(run.termination==Termination::Completed);
        }
        _ => scientific::execute(&cmd,exp,&opt,&mut out)?,
    }
    out.flush().map_err(io_err)?;
    Ok(true)
}

fn main() -> ExitCode {
    match execute() {
        Ok(true) => ExitCode::SUCCESS,
        Ok(false) => ExitCode::FAILURE,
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
