//! The demo owns one WebAssembly module per worker. Transfer bounded source
//! bytes by value. JS copies the read-only output before making another call.
use std::cell::RefCell;
use std::fmt::Write;
use std::sync::atomic::AtomicBool;
use std::sync::Arc;
use xpplab_core::{analysis::equilibrium, Experiment, Method, Model, Termination};

const MAX_SOURCE: usize = 16 * 1024;
const MAX_STEPS: u32 = 8_000;
const MAX_STATES: usize = 8;
const MAX_PARAMETERS: usize = 32;

#[derive(Default)]
struct Session {
    source: Vec<u8>,
    resources: Vec<(String, String)>,
    resource_name: Vec<u8>,
    resource_content: Vec<u8>,
    seed: Option<u32>,
    event_mode: u32,
    branch_name: Vec<u8>,
    science: Vec<u8>,
    registers: bool,
    shooting: Option<(f64, u32, f64)>,
    diagnostics: String,
    overrides: Vec<u8>,
    method: u32,
    output: String,
    rhs_evaluations: usize,
    over_limit: bool,
}

thread_local! {
    static SESSION: RefCell<Session> = RefCell::default();
}

fn simulate(
    s: &Session,
    dt: f64,
    steps: u32,
    method: u32,
    analysis: u32,
) -> Result<(String, usize, u32, String), String> {
    if !dt.is_finite()
        || (dt <= 0.0 && !matches!(analysis, 2 | 4))
        || dt == 0.0
        || !(1..=MAX_STEPS).contains(&steps)
    {
        return Err("use a positive finite step size and 1 to 8000 steps".into());
    }
    let source = std::str::from_utf8(&s.source).map_err(|_| "source is not UTF-8")?;
    let mut model = Model::parse_with_resources(source, &s.resources).map_err(|e| e.to_string())?;
    if s.registers {
        model.compile_rhs().map_err(|e| e.to_string())?;
    }
    let model = Arc::new(model);
    let n = model.states().len();
    let a = model.auxiliaries().len();
    if n > MAX_STATES || model.parameters().len() > MAX_PARAMETERS || n + a > 15 {
        return Err(
            "the browser supports 8 states, 32 parameters and 16 output columns including time"
                .into(),
        );
    }
    let mut settings = model.settings();
    let chosen = match method {
        0 => settings.method,
        1 | 5 | 6 => Method::Rk4,
        2 => Method::Euler,
        3 => Method::ModifiedEuler,
        4 => Method::Discrete,
        7 => Method::Qualrk,
        8 => Method::Volterra,
        _ => return Err("unknown browser method".into()),
    };
    if (chosen == Method::Discrete) != (settings.method == Method::Discrete) {
        return Err("cannot change between a map and a continuous ODE".into());
    }
    if (chosen == Method::Volterra) != (settings.method == Method::Volterra)
        || (chosen == Method::Volterra && (steps > 512 || analysis != 0))
    {
        return Err("browser Volterra supports trajectories up to 512 intervals for qualified scalar integral sources".into());
    }
    if analysis != 2 && analysis != 5 && chosen == Method::Discrete && dt != 1.0 {
        return Err("discrete maps require a unit step".into());
    }
    settings.method = chosen;
    if chosen == Method::Qualrk {
        settings.nout = 1;
    }
    settings.dt = dt;
    let method_id = if method >= 5 {
        method
    } else {
        match chosen {
            Method::Rk4 => 1,
            Method::Euler => 2,
            Method::ModifiedEuler => 3,
            Method::Discrete => 4,
            Method::Qualrk => 7,
            Method::Volterra => 8,
        }
    };
    let mut exp = Experiment::new(Arc::clone(&model));
    if let Some(seed) = s.seed {
        exp.set_seed(seed).map_err(|e| e.to_string())?;
    }
    let hashes = model
        .dependencies()
        .iter()
        .map(|(name, hash)| format!(r#""{name}":"{hash}""#))
        .collect::<Vec<_>>()
        .join(",");
    let base = format!(
        r#""source_sha256":"{}","dynamics":"{}","seed":{},"rhs_evaluator":"{}","dependencies":{{{hashes}}}"#,
        xpplab_core::source_fingerprint(source.as_bytes()),
        model.dynamics().name(),
        exp.seed(),
        if s.registers { "register" } else { "stack" }
    );
    let mut parameters = Vec::new();
    for token in std::str::from_utf8(&s.overrides)
        .map_err(|_| "override is not UTF-8")?
        .split(|c: char| c == ',' || c.is_whitespace())
        .filter(|v| !v.is_empty())
    {
        let (key, value) = token
            .split_once('=')
            .ok_or("parameter overrides use name=value")?;
        parameters.push((key, value.parse().map_err(|_| "invalid parameter value")?));
    }
    exp.set_parameters(parameters).map_err(|e| e.to_string())?;
    if analysis != 0 && s.event_mode != 0 {
        return Err("select a trajectory to choose its event convention".into());
    }
    if analysis == 5 {
        let options = std::str::from_utf8(&s.science).map_err(|_| "invalid scientific options")?;
        let mut tokens = options.split_terminator('\0');
        let operation = tokens.next().ok_or("missing scientific operation")?;
        let mut args = Vec::new();
        while let Some(key) = tokens.next() {
            args.push((key, tokens.next().ok_or("missing scientific option value")?));
        }
        // Only a bounded restart record can extend the usual option limit.
        let record_bytes = args
            .iter()
            .find(|(k, _)| *k == "--checkpoint")
            .map_or(0, |(_, v)| v.len());
        if s.science.len() > 8192 + record_bytes {
            return Err("scientific options exceed the browser limit".into());
        }
        if operation == "bvp" && !args.iter().any(|(key, _)| *key == "--grid") {
            return Err("select an explicit boundary grid with at most 1024 intervals".into());
        }
        let value = |key: &str, default: f64| -> Result<f64, String> {
            args.iter()
                .find(|(k, _)| *k == key)
                .map_or(Ok(default), |(_, v)| {
                    v.parse::<f64>()
                        .ok()
                        .filter(|x| x.is_finite())
                        .ok_or_else(|| format!("invalid {key}"))
                })
        };
        for (key, max) in [
            ("--grid", 1024.),
            ("--stability-grid", 1024.),
            ("--segments", 64.),
            ("--remesh", 64.),
            ("--iterations", 16.),
            ("--refinements", 2.),
            ("--lags", 256.),
        ] {
            if value(key, 0.)? > max {
                return Err(format!("{key} exceeds the browser limit {max}"));
            }
        }
        if operation == "mesh-branch" && value("--steps", 4.)? > 12. {
            return Err("browser mesh continuation accepts at most twelve points".into());
        }
        if operation == "switch-equilibrium" && value("--steps", 10.)? > 12. {
            return Err("browser equilibrium switching accepts at most 12 points per arm".into());
        }
        if matches!(operation, "study" | "statistics" | "convergence") {
            let runs = match operation {
                "study" => args
                    .iter()
                    .find(|(k, _)| *k == "--values")
                    .map_or(1., |(_, vs)| vs.split(',').count() as f64),
                "convergence" => 2f64.powf(value("--levels", 3.)?) - 1.,
                _ => 1.,
            };
            if runs * value("--steps", 256.)? > 8000. {
                return Err("scientific study exceeds 8000 browser steps".into());
            }
        }
        if operation == "isochrons"
            && (value("--steps", 4.)? > 8.
                || value("--phases", 4.)? > 8.
                || value("--periods", 3.)? > 6.)
        {
            return Err("browser isochrons accept up to eight curves, eight steps per side and six return periods".into());
        }
        let settings = model.settings();
        if matches!(operation, "spectrum" | "section") {
            let duration = value(
                if operation == "spectrum" {
                    "--duration"
                } else {
                    "--total"
                },
                settings.total,
            )? + value("--transient", 0.)?;
            let step = value("--dt", settings.dt)?.abs();
            if !step.is_finite() || step == 0. || (duration / step).abs() > MAX_STEPS as f64 {
                return Err("scientific integration exceeds 8000 browser steps".into());
            }
            if operation == "spectrum" && duration / value("--interval", 1.)? > 2048. {
                return Err("browser limit is 2048 QR observations".into());
            }
        }
        let hash = xpplab_core::source_fingerprint(source.as_bytes());
        let report = xpplab_core::scientific_report::compute(
            &mut exp,
            &hash,
            operation,
            &args,
            &AtomicBool::new(false),
        )
        .map_err(|e| e.to_string())?;
        if report.rows.len() > 8192 || report.json.len() > 2 * 1024 * 1024 {
            return Err("scientific result exceeds browser display limits".into());
        }
        return Ok((report.to_browser_json(), 0, 1, format!("{{{base}}}")));
    }
    if matches!(analysis, 3 | 4) {
        use xpplab_core::{
            analysis::periodic::ShootingOptions,
            periodic_report::{self, Branch},
        };
        let (period, grid, tol) = s.shooting.ok_or("periodic orbit options required")?;
        let options = ShootingOptions {
            steps: grid as usize,
            tolerance: tol,
            ..ShootingOptions::default()
        };
        let branch = if analysis == 4 {
            if steps > 64 {
                return Err("browser periodic continuation accepts at most 64 points".into());
            }
            Some(Branch {
                parameter: std::str::from_utf8(&s.branch_name)
                    .map_err(|_| "invalid parameter name")?,
                ds: dt,
                points: steps as usize,
            })
        } else {
            None
        };
        let hash = xpplab_core::source_fingerprint(source.as_bytes());
        let report = periodic_report::solve(
            &mut exp,
            &hash,
            period,
            options,
            branch,
            &AtomicBool::new(false),
        )
        .map_err(|e| e.to_string())?;
        let evaluations = match report.solution {
            periodic_report::Solution::Orbit(o) => o.evaluations,
            periodic_report::Solution::Branch(_) => 0,
        };
        return Ok((report.json, evaluations, 1, format!("{{{base}}}")));
    }
    if analysis == 2 {
        if steps > 128 {
            return Err("browser continuation accepts 1 to 128 steps".into());
        }
        let parameter =
            std::str::from_utf8(&s.branch_name).map_err(|_| "invalid parameter name")?;
        let branch = xpplab_core::analysis::branch::trace_branch(
            &mut exp,
            parameter,
            dt,
            steps as usize,
            1e-10,
            true,
            None,
        )
        .map_err(|e| e.to_string())?;
        let nums = |v: &[f64]| v.iter().map(f64::to_string).collect::<Vec<_>>().join(",");
        let point = |p: &xpplab_core::analysis::branch::BranchPoint| {
            format!(
                r#"{{"parameter":{},"state":[{}],"tangent":[{}],"residual":{},"stability":"{}"}}"#,
                p.parameter,
                nums(&p.equilibrium.state),
                nums(&p.tangent),
                p.equilibrium.residual,
                p.equilibrium.stability
            )
        };
        let points = branch
            .points
            .iter()
            .map(point)
            .collect::<Vec<_>>()
            .join(",");
        let special = branch
            .special
            .iter()
            .map(|p| {
                format!(
                    r#"{{"kind":"{}","width":{},"point":{}}}"#,
                    p.kind,
                    p.bracket_width,
                    point(&p.point)
                )
            })
            .collect::<Vec<_>>()
            .join(",");
        let states = model
            .states()
            .iter()
            .map(|s| format!(r#""{s}""#))
            .collect::<Vec<_>>()
            .join(",");
        return Ok((
            format!(
                r#"{{"parameter":"{parameter}","states":[{states}],"points":[{points}],"special":[{special}]}}"#
            ),
            0,
            method_id,
            format!("{{{base}}}"),
        ));
    }
    if analysis == 1 {
        let eq = equilibrium(&exp, exp.initial_values(), 1e-10).map_err(|e| e.to_string())?;
        let state = eq
            .state
            .iter()
            .map(f64::to_string)
            .collect::<Vec<_>>()
            .join(",");
        let eigen = eq
            .eigenvalues
            .iter()
            .map(|(r, i)| format!("[{r},{i}]"))
            .collect::<Vec<_>>()
            .join(",");
        return Ok((format!("{{\"state\":[{state}],\"residual\":{},\"iterations\":{},\"eigenvalues\":[{eigen}],\"stability\":\"{}\"}}",eq.residual,eq.iterations,eq.stability),0,method_id,format!("{{{base}}}")));
    }
    let cancelled = AtomicBool::new(false);
    let requested = match s.event_mode {
        1 => Some("refined"),
        2 => Some("xppaut8"),
        _ => None,
    };
    let integrator = match method {
        5 => "bs32",
        6 => "dopri5",
        _ => chosen.name(),
    };
    let convention = xpplab_core::EventMode::select(model.dynamics(), integrator, requested)
        .map_err(|e| e.to_string())?;
    let event_mode = convention.map_or_else(|| "null".to_owned(), |v| format!("\"{}\"", v.name()));
    let mut work = if chosen == Method::Qualrk {
        format!(
            ",\"tol\":{},\"dtmin\":{},\"nout\":1",
            settings.tol, settings.dtmin
        )
    } else {
        String::new()
    };
    let run =
        if convention == Some(xpplab_core::EventMode::Xppaut8) {
            if !(steps as usize).is_multiple_of(settings.nout) {
                return Err("historical step count must be a multiple of NOUT".into());
            }
            settings.total = dt * f64::from(steps);
            exp.source_hybrid_xppaut8(settings, &cancelled).map(|h| {
                work = format!(",\"event_count\":{}", h.hits.len());
                h.outcome
            })
        } else if matches!(method, 5 | 6) {
            settings.total = dt * f64::from(steps);
            let options = xpplab_core::AdaptiveOptions {
                max_attempts: 8000,
                ..Default::default()
            };
            let adaptive = if method == 6 {
                exp.dopri5(settings, options, &cancelled)
            } else {
                exp.adaptive(settings, options, &cancelled)
            };
            adaptive.map(|r| {
            work = format!(
                r#","atol":{},"rtol":{},"accepted_steps":{},"rejected_steps":{},"event_count":{}"#,
                options.atol, options.rtol, r.accepted, r.rejected,r.hits.len()
            );
            r.outcome
        })
        } else {
            exp.run_steps(settings, steps as usize, &cancelled)
        }
        .map_err(|e| e.to_string())?;
    if !matches!(
        run.termination,
        Termination::Completed | Termination::Event(_)
    ) {
        return Err(run
            .message
            .unwrap_or_else(|| format!("{:?}", run.termination)));
    }
    let (status, event) = match run.termination {
        Termination::Event(i) => ("event", i.to_string()),
        _ => ("completed", "null".to_owned()),
    };
    let diagnostics = format!(
        r#"{{{base},"backend":"rust","status":"{status}","event":{event},"event_mode":{event_mode},"requested_end_time":{},"solver_time":{}{work}}}"#,
        run.requested_end, run.solver_time
    );
    let tr = run.trajectory;
    let mut csv = String::from("time");
    for name in model.states().iter().chain(model.auxiliaries()) {
        write!(&mut csv, ",{name}").unwrap();
    }
    csv.push('\n');
    // At most 8001 x 16 binary64 cells, plus bounded scientific-notation CSV.
    for (i, time) in tr.times.iter().enumerate() {
        write!(&mut csv, "{time:e}").unwrap();
        for v in tr.values[i * n..(i + 1) * n]
            .iter()
            .chain(&tr.auxiliary_values[i * a..(i + 1) * a])
        {
            write!(&mut csv, ",{v:e}").unwrap();
        }
        csv.push('\n');
    }
    Ok((csv, tr.rhs_evaluations, method_id, diagnostics))
}

// SAFETY for these exported names: this standalone module exclusively owns
// the xpplab_web_* namespace. No caller-supplied pointer is dereferenced.
#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_reset() {
    SESSION.with_borrow_mut(|s| *s = Session::default());
}

#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_push(byte: u32) -> u32 {
    SESSION.with_borrow_mut(|s| {
        if byte > 255 || s.source.len() == MAX_SOURCE || s.over_limit {
            s.over_limit = true;
            return 0;
        }
        s.source.push(byte as u8);
        1
    })
}

#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_run(dt: f64, steps: u32) -> u32 {
    xpplab_web_execute(dt, steps, 0, 0)
}

#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_override_byte(byte: u32) -> u32 {
    SESSION.with_borrow_mut(|s| {
        if byte > 127 || s.overrides.len() >= 1024 || s.over_limit {
            s.over_limit = true;
            return 0;
        }
        s.overrides.push(byte as u8);
        1
    })
}

#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_shooting(period: f64, grid: u32, tolerance: f64) -> u32 {
    if !period.is_finite()
        || period <= 0.0
        || !(32..=1024).contains(&grid)
        || !tolerance.is_finite()
        || !(1e-14..=1e-3).contains(&tolerance)
    {
        return 0;
    }
    SESSION.with_borrow_mut(|s| s.shooting = Some((period, grid, tolerance)));
    1
}

#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_method() -> u32 {
    SESSION.with_borrow(|s| s.method)
}

#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_execute(dt: f64, steps: u32, method: u32, analysis: u32) -> u32 {
    SESSION.with_borrow_mut(|s| {
        s.rhs_evaluations = 0;
        if s.over_limit {
            s.output = "invalid source byte or source exceeds 16 KiB".into();
            return 0;
        }
        if analysis > 5 || !s.resource_name.is_empty() || !s.resource_content.is_empty() {
            s.output = "incomplete resource or unknown analysis".into();
            return 0;
        }
        match simulate(s, dt, steps, method, analysis) {
            Ok((output, rhs, method, diagnostics)) => {
                s.diagnostics = diagnostics;
                s.method = method;
                s.output = output;
                s.rhs_evaluations = rhs;
                1
            }
            Err(error) => {
                s.output = error;
                0
            }
        }
    })
}

#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_output_ptr() -> *const u8 {
    SESSION.with_borrow(|s| s.output.as_ptr())
}

#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_output_len() -> usize {
    SESSION.with_borrow(|s| s.output.len())
}

#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_rhs_evaluations() -> usize {
    SESSION.with_borrow(|s| s.rhs_evaluations)
}

#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_event_mode(mode: u32) -> u32 {
    if mode > 2 {
        return 0;
    }
    SESSION.with_borrow_mut(|s| s.event_mode = mode);
    1
}

#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_seed(seed: u32) -> u32 {
    SESSION.with_borrow_mut(|s| {
        if !(1..2147483647).contains(&seed) {
            s.over_limit = true;
            return 0;
        }
        s.seed = Some(seed);
        1
    })
}

/// One detached worker owns each session. Caller supplies UTF-8 bytes for at most
/// eight local resource files (16 KiB each); the module performs no file I/O.
#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_input(field: u32, byte: u32) -> u32 {
    SESSION.with_borrow_mut(|s| {
        if s.over_limit {
            return 0;
        }
        let ok = match field {
            5 if byte == 1 => {
                s.registers = true;
                true
            }
            4 if byte < 128 && (s.science.len() < 8192 ||
                (s.science.starts_with(b"mesh-branch\0") &&
                 s.science.len() < 8192 + 2 * xpplab_core::analysis::periodic::mesh_branch::MAX_CHECKPOINT_BYTES)) => {
                s.science.push(byte as u8);
                true
            }
            0 if byte < 128 && s.branch_name.len() < 10 => {
                s.branch_name.push(byte as u8);
                true
            }
            1 if byte < 128 && s.resource_name.len() < 192 => {
                s.resource_name.push(byte as u8);
                true
            }
            2 if byte < 256 && s.resource_content.len() < MAX_SOURCE => {
                s.resource_content.push(byte as u8);
                true
            }
            3 if s.resources.len() < 8 && !s.resource_name.is_empty() => {
                if let (Ok(name), Ok(content)) = (
                    String::from_utf8(std::mem::take(&mut s.resource_name)),
                    String::from_utf8(std::mem::take(&mut s.resource_content)),
                ) {
                    s.resources.push((name, content));
                    true
                } else {
                    false
                }
            }
            _ => false,
        };
        s.over_limit = !ok;
        u32::from(ok)
    })
}
#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_diagnostics_ptr() -> *const u8 {
    SESSION.with_borrow(|s| s.diagnostics.as_ptr())
}
#[cfg_attr(target_arch = "wasm32", unsafe(no_mangle))]
pub extern "C" fn xpplab_web_diagnostics_len() -> usize {
    SESSION.with_borrow(|s| s.diagnostics.len())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ingestion_failure_latches_until_reset() {
        xpplab_web_reset();
        assert_eq!(xpplab_web_push(256), 0);
        assert_eq!(xpplab_web_push(65), 0);
        assert_eq!(xpplab_web_run(0.1, 1), 0);
        xpplab_web_reset();
        for _ in 0..MAX_SOURCE {
            assert_eq!(xpplab_web_push(65), 1);
        }
        assert_eq!(xpplab_web_push(65), 0);
        assert_eq!(xpplab_web_run(0.1, 1), 0);
        xpplab_web_reset();
        for b in b"x'=-x\ninit x=1\ndone\n" {
            assert_eq!(xpplab_web_push(u32::from(*b)), 1);
        }
        assert_eq!(xpplab_web_run(0.1, 2), 1);
        assert_eq!(xpplab_web_rhs_evaluations(), 8);
        assert_eq!(xpplab_web_run(0.1, MAX_STEPS + 1), 0);
        assert_eq!(xpplab_web_rhs_evaluations(), 0);
    }
}
