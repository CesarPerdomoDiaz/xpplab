#![forbid(unsafe_code)]

mod adaptive;
mod delay_checkpoint;
mod editor;
mod periodic_mesh;
mod reports;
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
xpplab-rs bvp MODEL [--t0 T --end T --grid STEPS --tol R --iterations N --initial NAME=GUESS --param NAME=VALUE --cancel-file PATH]
xpplab-rs delay-checkpoint MODEL --steps N [--restore FILE --save NEW_FILE --dt DT --t0 T --initial NAME=VALUE --param NAME=VALUE]
xpplab-rs configure MODEL [--param NAME=VALUE] [--initial NAME=VALUE]
xpplab-rs source MODEL copy|items|refs NAME|set parameter/initial/setting NAME VALUE|expression NAME EXPR|rename OLD NEW|remove NAME
xpplab-rs rhs MODEL [--time T] [--param NAME=VALUE] [--initial NAME=VALUE]
xpplab-rs jacobian MODEL [--time T] [--initial NAME=VALUE]
xpplab-rs equilibrium MODEL [--initial NAME=SEED] [--tol TOL]
xpplab-rs hopf MODEL --vary PARAM [--initial NAME=EQUILIBRIUM --param NAME=VALUE]
xpplab-rs hopf-orbit MODEL --vary PARAM --amplitude A [--grid N --tol R]
xpplab-rs spectrum MODEL --duration T --interval Q [--transient T --dt H]
xpplab-rs phase-response MODEL --period T [--grid N --tol R]
xpplab-rs phase-interaction MODEL --period T --matrix 'A,B;C,D' [--lags N --detuning V]
xpplab-rs branch MODEL --vary PARAMETER --ds DS --steps N
xpplab-rs field MODEL --x MIN,MAX --y MIN,MAX [--cells N]
xpplab-rs nullclines MODEL --x MIN,MAX [--y MIN,MAX] [--cells N] [--tol TOL (scalar)] [--param NAME=VALUE]
xpplab-rs branch-report MODEL --vary NAME --ds H --steps N [--tangent X,Y,...]
xpplab-rs switch-equilibrium MODEL --vary NAME --candidate P [--radius R --amplitude A --parent-slope DX,DX,... --ds H --steps N --tol T]
xpplab-rs linearize|place-poles|lqr|root-locus MODEL --input P [--output X] [--values LIST] [--r WEIGHT]
xpplab-rs mimo MODEL --inputs P,Q --outputs X,Y [--omega W0,W1,...]
xpplab-rs section MODEL --axis X [--level V --direction rising|falling --dt DT --total T]
xpplab-rs periodic MODEL --period T [--grid N --tol R --initial X=V]
xpplab-rs periodic-double MODEL --period T --vary PARAM --amplitude A [--grid N --tol R --verify-radius H]
xpplab-rs periodic-branch MODEL --period T --vary PARAM --ds H --steps N [--grid N --tol R]
xpplab-rs mesh-branch MODEL --method multiple|collocation --period T --vary PARAM --ds H --steps N [--segments M --nodes MATRIX --knots 0,...,1 --grid N --tol R --redistributions K --turn-tol W --guard-defect G --min-half-period-separation S --stability-grid N --stability-blocks B]
xpplab-rs mesh-branch MODEL --checkpoint HEX --steps N [--remesh M | --target-defect D] [--turn-tol W --guard-defect G --min-half-period-separation S --stability-grid N --stability-blocks B]
xpplab-rs cobweb MODEL --steps N
xpplab-rs run MODEL [--evaluator stack|register] [--dt DT] [--steps N | --total DURATION] [--method METHOD] [--tol QUALRK_TOL --dtmin MIN_STEP] [--param NAME=VALUE] [--initial NAME=VALUE] [--set NAME] [--seed N] [--storage bounded|grow] [--event-mode refined|xppaut8] [--cancel-file PATH]
xpplab-rs sweep MODEL --dt DT --steps N (--vary PARAMETER | --vary-initial STATE) --values V1,V2,... [--jobs N] [--param NAME=VALUE] [--initial NAME=VALUE] [--cancel-file PATH]

For large ordinary fixed-grid runs, --research-work UNITS selects a bounded native work allowance.
run prints trajectory CSV on stdout and JSON diagnostics on stderr. sweep prints
one CSV row per input value in input order. Create the cancellation file to stop
an active run or sweep. Each override option may be repeated for distinct names.";

type CliResult<T> = Result<T, String>;
type Overrides = Vec<(String, f64)>;

#[derive(Default)]
struct Options {
    evaluator: Option<String>,
    research_work: Option<u64>,
    dt: Option<f64>,
    total: Option<f64>,
    t0: Option<f64>,
    nout: Option<usize>,
    trans: Option<f64>,
    bound: Option<f64>,
    maxstor: Option<usize>,
    storage: Option<String>,
    event_mode: Option<String>,
    method: Option<String>,
    qualrk_tol: Option<f64>,
    dtmin: Option<f64>,
    atol: Option<f64>,
    rtol: Option<f64>,
    tolerance: Option<f64>,
    period: Option<f64>,
    grid: Option<usize>,
    ds: Option<f64>,
    x: Option<[f64; 2]>,
    y: Option<[f64; 2]>,
    cells: Option<usize>,
    vary_initial: Option<String>,
    input: Option<String>,
    output: Option<String>,
    seed: Option<u32>,
    named_set: Option<String>,
    tangent: Option<Vec<f64>>,
    weight: Option<f64>,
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
        let branch = matches!(cmd, "branch" | "branch-report" | "periodic-branch");
        let periodic = matches!(cmd, "periodic" | "periodic-branch");
        let control = matches!(cmd, "linearize" | "place-poles" | "lqr" | "root-locus");
        match flag.as_str() {
            #[cfg(not(target_arch = "wasm32"))]
            "--research-work" if cmd == "run" => unique(
                &mut opt.research_work,
                value
                    .parse()
                    .map_err(|_| "expected positive integer work budget")?,
                &flag,
            )?,
            "--evaluator"
                if matches!(cmd, "run" | "rhs")
                    && matches!(value.as_str(), "stack" | "register") =>
            {
                unique(&mut opt.evaluator, value, &flag)?
            }
            "--set" if cmd != "inspect" => unique(&mut opt.named_set, value, &flag)?,
            "--seed" if integrates => unique(
                &mut opt.seed,
                value.parse().map_err(|_| "invalid seed")?,
                &flag,
            )?,
            "--input" if control => unique(&mut opt.input, value, &flag)?,
            "--output" if control => unique(&mut opt.output, value, &flag)?,
            "--r" if cmd == "lqr" => unique(&mut opt.weight, finite(&value)?, &flag)?,
            "--tangent" if cmd == "branch-report" => unique(
                &mut opt.tangent,
                value.split(',').map(finite).collect::<CliResult<_>>()?,
                &flag,
            )?,
            "--param" if cmd != "inspect" => add_override(&mut opt.params, &value)?,
            "--initial" if cmd != "inspect" => add_override(&mut opt.initial, &value)?,
            "--time" if matches!(cmd, "rhs" | "jacobian") => {
                unique(&mut opt.time, finite(&value)?, &flag)?
            }
            "--method"
                if integrates
                    && (Method::parse(&value).is_some()
                        || (cmd == "run" && matches!(value.as_str(), "bs32" | "dopri5"))) =>
            {
                unique(&mut opt.method, value, &flag)?
            }
            "--tol" if cmd == "run" => unique(&mut opt.qualrk_tol, finite(&value)?, &flag)?,
            "--dtmin" if cmd == "run" => unique(&mut opt.dtmin, finite(&value)?, &flag)?,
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
            "--event-mode" if cmd == "run" => unique(&mut opt.event_mode, value, &flag)?,
            "--storage" if cmd == "run" && matches!(value.as_str(), "grow" | "bounded") => {
                unique(&mut opt.storage, value, &flag)?
            }
            "--maxstor" if integrates => unique(
                &mut opt.maxstor,
                value.parse().map_err(|_| "invalid storage limit")?,
                &flag,
            )?,
            "--period" if periodic => unique(&mut opt.period, finite(&value)?, &flag)?,
            "--grid" if periodic => unique(
                &mut opt.grid,
                value.parse().map_err(|_| "invalid shooting grid")?,
                &flag,
            )?,
            "--tol"
                if matches!(
                    cmd,
                    "equilibrium"
                        | "branch"
                        | "branch-report"
                        | "nullclines"
                        | "periodic"
                        | "periodic-branch"
                ) =>
            {
                unique(&mut opt.tolerance, finite(&value)?, &flag)?
            }
            "--ds" if branch => unique(&mut opt.ds, finite(&value)?, &flag)?,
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
            "--steps" if integrates || branch => unique(
                &mut opt.steps,
                value.parse().map_err(|_| "invalid step count")?,
                &flag,
            )?,
            "--cancel-file" if integrates || periodic => {
                unique(&mut opt.cancel_file, value.into(), &flag)?
            }
            "--vary" if cmd == "sweep" || branch => unique(&mut opt.vary, value, &flag)?,
            "--values" if matches!(cmd, "sweep" | "place-poles" | "lqr" | "root-locus") => {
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

mod resources;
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
        resources::model(&source)?,
        xpplab_core::source_fingerprint(source.as_bytes()),
    ))
}

fn configured(model: &Arc<Model>, opt: &Options) -> CliResult<Experiment> {
    let mut exp = Experiment::new(Arc::clone(model));
    if let Some(name) = &opt.named_set {
        exp.apply_set(name).map_err(|e| e.to_string())?;
    }
    if let Some(seed) = opt.seed {
        exp.set_seed(seed).map_err(|e| e.to_string())?;
    }
    exp.set_parameters(opt.params.iter().map(|(name, v)| (name.as_str(), *v)))
        .map_err(|e| e.to_string())?;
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

fn dependency_json(model: &Model) -> String {
    model
        .dependencies()
        .iter()
        .map(|(name, hash)| format!("{}:{}", json_string(name), json_string(hash)))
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
    if !matches!(opt.method.as_deref(), Some("bs32" | "dopri5"))
        && (opt.atol.is_some() || opt.rtol.is_some())
    {
        return Err("--atol and --rtol require --method bs32 or dopri5".into());
    }
    if matches!(opt.method.as_deref(), Some("bs32" | "dopri5"))
        && settings.method == Method::Discrete
    {
        return Err("adaptive integration requires a continuous model".into());
    }
    if matches!(opt.method.as_deref(), Some("bs32" | "dopri5")) {
        settings.method = Method::Rk4;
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
    let qualrk = settings.method == Method::Qualrk
        && !matches!(opt.method.as_deref(), Some("bs32" | "dopri5"));
    if qualrk {
        settings.nout = 1;
        if let Some(tol) = opt.qualrk_tol {
            settings.tol = tol;
        }
        if let Some(dtmin) = opt.dtmin {
            settings.dtmin = dtmin;
        }
    } else if opt.qualrk_tol.is_some() || opt.dtmin.is_some() {
        return Err("--tol and --dtmin on run require method qualrk".into());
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
    if cmd == "delay-checkpoint" {
        return delay_checkpoint::execute(raw);
    }
    if xpplab_core::scientific_report::supports(&cmd) {
        return reports::execute(&cmd, raw);
    }
    if matches!(cmd.as_str(), "periodic-multiple" | "periodic-collocation") {
        return periodic_mesh::execute(&cmd, raw);
    }
    if !matches!(
        cmd.as_str(),
        "inspect"
            | "configure"
            | "source"
            | "rhs"
            | "run"
            | "sweep"
            | "cobweb"
            | "linearize"
            | "lqr"
            | "place-poles"
            | "root-locus"
            | "branch-report"
            | "periodic"
            | "periodic-branch"
            | "jacobian"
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
    if cmd == "source" {
        return editor::execute(Path::new(&path), &args);
    }
    let opt = options(&cmd, args.into_iter())?;
    let (mut definition, fingerprint) = load(Path::new(&path))?;
    let evaluator = opt.evaluator.as_deref().unwrap_or("stack");
    if evaluator == "register" {
        definition.compile_rhs().map_err(|e| e.to_string())?;
    }
    let model = Arc::new(definition);
    let mut settings = run_settings(model.settings(), &opt)?;
    let is_adaptive = matches!(opt.method.as_deref(), Some("bs32" | "dopri5"));
    let method = if is_adaptive {
        opt.method.as_deref().unwrap()
    } else {
        settings.method.name()
    };
    let mut out = BufWriter::new(io::stdout().lock());
    let io_err = |e: io::Error| e.to_string();
    let exp = configured(&model, &opt)?;
    let storage = opt.storage.as_deref().unwrap_or("bounded");
    if storage == "grow" {
        if opt.maxstor.is_some() {
            return Err("--maxstor and growing storage cannot be combined".into());
        }
        // With an exact step request, that step count sets the observation horizon.
        if let Some(steps) = opt.steps {
            settings.total = settings.dt.abs() * steps as f64;
        }
        settings = exp.growing_storage(settings).map_err(|e| e.to_string())?;
    }
    let dynamics = model.dynamics().name();
    let seed = exp.seed();
    let dependencies = dependency_json(&model);
    let interactive = model
        .interactive_sets()
        .iter()
        .map(|(name, commands)| format!("{}:{}", json_string(name), json_string(commands)))
        .collect::<Vec<_>>()
        .join(",");
    let named_sets = model
        .named_sets()
        .iter()
        .map(|(name, values)| {
            let fields = values
                .iter()
                .map(|(key, value)| format!("{}:{value}", json_string(key)))
                .collect::<Vec<_>>()
                .join(",");
            format!("{}:{{{fields}}}", json_string(name))
        })
        .collect::<Vec<_>>()
        .join(",");
    let selected_set = opt
        .named_set
        .as_deref()
        .map_or_else(|| "null".to_owned(), json_string);
    match cmd.as_str() {
        "configure" => writeln!(out,"{{\"source_sha256\":\"{fingerprint}\",\"backend\":\"rust\",\"parameter_values\":[{}],\"initial\":[{}]}}",numbers(exp.parameter_values()),numbers(exp.initial_values())).map_err(io_err)?,
        "inspect" => writeln!(out,"{{\"protocol_version\":2,\"dynamics\":\"{dynamics}\",\"seed\":{seed},\"dependencies\":{{{dependencies}}},\"named_set\":{selected_set},\"sets\":{{{named_sets}}},\"interactive_sets\":{{{interactive}}},\"interactive_notes\":[{}],\"refreshes_parameter_tables\":{},\"source_fingerprint\":\"{fingerprint}\",\"states\":[{}],\"initial\":[{}],\"parameters\":[{}],\"parameter_values\":[{}],\"auxiliaries\":[{}],\"method\":\"{method}\",\"rtol\":{},\"atol\":{},\"tol\":{},\"dtmin\":{},\"t0\":{},\"dt\":{},\"total\":{},\"trans\":{},\"nout\":{},\"maxstor\":{},\"bound\":{}}}",
            names(model.interactive_notes()),model.refreshes_parameter_tables(),names(model.states()),numbers(model.initial_values()),names(model.parameters()),numbers(model.parameter_values()),names(model.auxiliaries()),xpplab_core::AdaptiveOptions::default().rtol,xpplab_core::AdaptiveOptions::default().atol,settings.tol,settings.dtmin,settings.t0,settings.dt,settings.total,settings.trans,settings.nout,settings.maxstor,settings.bound).map_err(io_err)?,
        "rhs" => {
            let time=opt.time.unwrap_or(settings.t0);
            let rhs=exp.rhs(time,exp.initial_values()).map_err(|e|e.to_string())?;
            let backend = opt.evaluator.as_deref().map_or_else(String::new, |name| {
                format!(",\"evaluator\":{}", json_string(name))
            });
            writeln!(out,"{{\"time\":{time},\"rhs\":[{}]{backend}}}", numbers(&rhs)).map_err(io_err)?;
        }
        "sweep" => {cancellable(opt.cancel_file.as_deref(), |cancel| sweep::run(&model,&opt,settings,cancel,&mut out))?;}
        "run"|"cobweb" => {
            if cmd=="cobweb" && (model.states().len()!=1 || settings.method!=Method::Discrete || settings.nout!=1 || settings.trans!=0.0) {
                return Err("cobweb requires a scalar discrete map with every iteration stored".into());
            }
            let convention=xpplab_core::EventMode::select(model.dynamics(),method,opt.event_mode.as_deref()).map_err(|e|e.to_string())?;
            let event_mode=convention.map_or_else(||"null".to_owned(),|v|json_string(v.name()));
            let (run,extra)=cancellable(opt.cancel_file.as_deref(),|cancel|{
                #[cfg(not(target_arch = "wasm32"))]
                if let Some(limit) = opt.research_work {
                    if is_adaptive || convention.is_some() {
                        return Err("--research-work requires an ordinary fixed-grid run".into());
                    }
                    let run = exp.run_with_work_limit(settings, opt.steps, cancel, limit).map_err(|e|e.to_string())?;
                    return Ok((run,format!(",\"work_limit\":{limit},\"work_units_per_rhs\":{}",model.rhs_work_units())));
                }
                if convention==Some(xpplab_core::EventMode::Xppaut8) {
                    let mut s=settings;
                    if let Some(steps)=opt.steps {
                        if !steps.is_multiple_of(s.nout) {return Err("historical step count must be a multiple of NOUT".into());}
                        s.total=s.dt*steps as f64;
                    }
                    let h=exp.source_hybrid_xppaut8(s,cancel).map_err(|e|e.to_string())?;
                    return Ok((h.outcome,format!(",\"event_count\":{}",h.hits.len())));
                }
                if is_adaptive {
                    let defaults=xpplab_core::AdaptiveOptions::default();
                    let options=xpplab_core::AdaptiveOptions {atol:opt.atol.unwrap_or(defaults.atol),rtol:opt.rtol.unwrap_or(defaults.rtol),..defaults};
                    let adaptive=adaptive::run(&exp,settings,opt.steps,method,options,cancel)?;
                    let meta=format!(",\"atol\":{},\"rtol\":{},\"accepted_steps\":{},\"rejected_steps\":{},\"event_count\":{}",options.atol,options.rtol,adaptive.accepted,adaptive.rejected,adaptive.hits.len());
                    return Ok((adaptive.outcome,meta));
                }
                let run=match opt.steps {Some(n)=>exp.run_steps(settings,n,cancel),None=>exp.run(settings,cancel)}.map_err(|e|e.to_string())?;
                let meta=if method=="qualrk" {format!(",\"tol\":{},\"dtmin\":{}",settings.tol,settings.dtmin)} else if method=="volterra" {
                    format!(",\"history_convention\":\"xppaut8-full\",\"source_lag_dt\":{}",model.volterra_lag_dt().map_or_else(||"null".to_owned(),|v|v.to_string()))
                }else{String::new()};
                Ok((run,meta))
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
            let event=if let Termination::Event(index)=run.termination{index.to_string()}else{"null".to_owned()};
            let last=tr.times.last().map_or_else(||"null".to_owned(),f64::to_string);
            let message=run.message.as_deref().map_or_else(||"null".to_owned(),json_string);
            eprintln!("{{\"protocol_version\":2,\"dynamics\":\"{dynamics}\",\"seed\":{seed},\"dependencies\":{{{dependencies}}},\"named_set\":{selected_set},\"source_fingerprint\":\"{fingerprint}\",\"status\":\"{status}\",\"event\":{event},\"message\":{message},\"selected_backend\":\"rust\",\"executed_backend\":\"rust\",\"output_precision\":\"binary64\",\"evaluator\":\"{evaluator}\",\"storage\":\"{storage}\",\"event_mode\":{event_mode},\"method\":\"{method}\",\"dt\":{},\"t0\":{},\"trans\":{},\"nout\":{},\"bound\":{},\"maxstor\":{},\"requested_endpoint\":{},\"achieved_time\":{},\"last_stored_time\":{last},\"steps\":{},\"rhs_evaluations\":{},\"rows\":{}{extra}}}",settings.dt,settings.t0,settings.trans,settings.nout,settings.bound,settings.maxstor,run.requested_end,run.solver_time,tr.steps,tr.rhs_evaluations,tr.times.len());
            return Ok(run.termination==Termination::Completed);
        }
        "periodic" | "periodic-branch" => {
            use xpplab_core::{analysis::periodic::ShootingOptions, periodic_report::{self, Branch}};
            let mut shooting=ShootingOptions::default();
            if let Some(grid)=opt.grid { shooting.steps=grid; }
            if let Some(tol)=opt.tolerance { shooting.tolerance=tol; }
            let period=opt.period.ok_or("--period required")?;
            let branch=if cmd=="periodic-branch" {
                Some(Branch {parameter:opt.vary.as_deref().ok_or("--vary required")?,ds:opt.ds.ok_or("--ds required")?,points:opt.steps.ok_or("--steps required")?})
            } else {None};
            let mut exp=exp;
            let report=cancellable(opt.cancel_file.as_deref(),|token| periodic_report::solve(&mut exp,&fingerprint,period,shooting,branch,token).map_err(|e|e.to_string()))?;
            writeln!(out,"{}",report.json).map_err(io_err)?;
        }
        _ => scientific::execute(&cmd,exp,&opt,&fingerprint,&mut out)?,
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
