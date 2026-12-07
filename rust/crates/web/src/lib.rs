//! The demo owns one WebAssembly module per worker. Transfer bounded source
//! bytes by value. JS copies the read-only output before making another call.
use std::cell::RefCell;
use std::fmt::Write;
use std::sync::atomic::AtomicBool;
use std::sync::Arc;
use xpplab_core::{Experiment, Model};

const MAX_SOURCE: usize = 16 * 1024;
const MAX_STEPS: u32 = 8_000;
const MAX_STATES: usize = 8;
const MAX_PARAMETERS: usize = 32;

#[derive(Default)]
struct Session {
    source: Vec<u8>,
    output: String,
    rhs_evaluations: usize,
    over_limit: bool,
}

thread_local! {
    static SESSION: RefCell<Session> = RefCell::default();
}

fn simulate(source: &[u8], dt: f64, steps: u32) -> Result<(String, usize), String> {
    if !dt.is_finite() || dt <= 0.0 || !(1..=MAX_STEPS).contains(&steps) {
        return Err("use a positive finite step size and 1 to 8000 steps".into());
    }
    let source = std::str::from_utf8(source).map_err(|_| "source is not UTF-8")?;
    let model = Model::parse(source).map_err(|e| e.to_string())?;
    if model.states().len() > MAX_STATES || model.parameters().len() > MAX_PARAMETERS {
        return Err("the browser supports at most 8 states and 32 parameters".into());
    }
    let width = model.states().len();
    let mut csv = format!("time,{}\n", model.states().join(","));
    let exp = Experiment::new(Arc::new(model));
    let tr = exp
        .integrate(dt, steps as usize, &AtomicBool::new(false))
        .map_err(|e| e.to_string())?;
    // Exponential notation bounds the text length even for subnormals.
    for (time, row) in tr.times.iter().zip(tr.values.chunks_exact(width)) {
        write!(&mut csv, "{time:e}").unwrap();
        for value in row {
            write!(&mut csv, ",{value:e}").unwrap();
        }
        csv.push('\n');
    }
    Ok((csv, tr.rhs_evaluations))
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
    SESSION.with_borrow_mut(|s| {
        s.rhs_evaluations = 0;
        if s.over_limit {
            s.output = "invalid source byte or source exceeds 16 KiB".into();
            return 0;
        }
        match simulate(&s.source, dt, steps) {
            Ok((output, rhs)) => {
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
