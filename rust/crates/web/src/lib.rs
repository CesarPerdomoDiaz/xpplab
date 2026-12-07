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
    analysis: bool,
) -> Result<(String, usize, u32), String> {
    if !dt.is_finite() || dt <= 0.0 || !(1..=MAX_STEPS).contains(&steps) {
        return Err("use a positive finite step size and 1 to 8000 steps".into());
    }
    let source = std::str::from_utf8(&s.source).map_err(|_| "source is not UTF-8")?;
    let model = Arc::new(Model::parse(source).map_err(|e| e.to_string())?);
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
        1 | 5 => Method::Rk4,
        2 => Method::Euler,
        3 => Method::ModifiedEuler,
        4 => Method::Discrete,
        _ => return Err("unknown browser method".into()),
    };
    if (chosen == Method::Discrete) != (settings.method == Method::Discrete) {
        return Err("cannot change between a map and a continuous ODE".into());
    }
    if chosen == Method::Discrete && dt != 1.0 {
        return Err("discrete maps require a unit step".into());
    }
    settings.method = chosen;
    settings.dt = dt;
    let method_id = if method == 5 {
        5
    } else {
        match chosen {
            Method::Rk4 => 1,
            Method::Euler => 2,
            Method::ModifiedEuler => 3,
            Method::Discrete => 4,
        }
    };
    let mut exp = Experiment::new(Arc::clone(&model));
    let mut seen = std::collections::BTreeSet::new();
    for token in std::str::from_utf8(&s.overrides)
        .map_err(|_| "override is not UTF-8")?
        .split(|c: char| c == ',' || c.is_whitespace())
        .filter(|v| !v.is_empty())
    {
        let (key, value) = token
            .split_once('=')
            .ok_or("parameter overrides use name=value")?;
        if !seen.insert(key.to_ascii_lowercase()) {
            return Err(format!("duplicate override {key}"));
        }
        exp.set_parameter(key, value.parse().map_err(|_| "invalid parameter value")?)
            .map_err(|e| e.to_string())?;
    }
    if analysis {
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
        return Ok((format!("{{\"state\":[{state}],\"residual\":{},\"iterations\":{},\"eigenvalues\":[{eigen}],\"stability\":\"{}\"}}",eq.residual,eq.iterations,eq.stability),0,method_id));
    }
    let cancelled = AtomicBool::new(false);
    let run = if method == 5 {
        settings.total = dt * f64::from(steps);
        let options = xpplab_core::AdaptiveOptions {
            max_attempts: 8000,
            ..Default::default()
        };
        exp.adaptive(settings, options, &cancelled)
            .map(|r| r.outcome)
    } else {
        exp.run_steps(settings, steps as usize, &cancelled)
    }
    .map_err(|e| e.to_string())?;
    if run.termination != Termination::Completed {
        return Err(run
            .message
            .unwrap_or_else(|| format!("{:?}", run.termination)));
    }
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
    Ok((csv, tr.rhs_evaluations, method_id))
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
        match simulate(s, dt, steps, method, analysis != 0) {
            Ok((output, rhs, method)) => {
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
