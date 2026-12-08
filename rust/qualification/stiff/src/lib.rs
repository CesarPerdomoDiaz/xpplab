//! Optional, bounded dense BDF qualification backend. The main workspace does not link Diffsol.
#![deny(unsafe_code)]
use diffsol::{NalgebraLU, NalgebraMat, OdeBuilder, OdeSolverMethod, OdeSolverStopReason};
use std::cell::{Cell, RefCell};
use xpplab_core::{Dynamics, Experiment, Method};

const MAX_STATES: usize = 64;
type Failure = Box<dyn std::error::Error>;

pub struct Run {
    /// Requested observation grid prefix, one row per time.
    pub samples: Vec<Vec<f64>>,
    pub cancelled: bool,
    pub solver_time: f64,
    pub steps: usize,
    pub error_tests: usize,
    pub nonlinear_fails: usize,
    pub setups: usize,
    pub rhs_calls: usize,
    pub jv_calls: usize,
}

/// Integrate one smooth ordinary system on an increasing output grid starting at zero.
/// Cancellation is polled before each implicit step. A cancelled run retains the
/// initial state and its completed observations. Solver/domain errors return Err.
pub fn integrate(
    exp: &Experiment,
    rtol: f64,
    atol: f64,
    times: &[f64],
    mut cancel: impl FnMut() -> bool,
) -> Result<Run, Failure> {
    if exp.model().dynamics() != Dynamics::Ordinary
        || exp.model().settings().method == Method::Discrete
    {
        return Err("BDF requires a continuous ODE without events, noise, or delays".into());
    }
    let n = exp.initial_values().len();
    if n > MAX_STATES
        || !(2..=256).contains(&times.len())
        || times[0] != 0.
        || times.iter().any(|t| !t.is_finite() || *t > 10000.)
        || times.windows(2).any(|s| s[1] <= s[0])
        || !rtol.is_finite()
        || !atol.is_finite()
        || rtol <= 0.
        || atol <= 0.
    {
        return Err("invalid experiment bounds".into());
    }
    let mut buffer = vec![0.; n];
    exp.rhs_into(0., exp.initial_values(), &mut buffer)?;
    let rhs_calls = Cell::new(0usize);
    let jv_calls = Cell::new(0usize);
    let first_error = RefCell::new(None);
    // Diffsol's closure API has no Result channel. Record the first invalid call,
    // propagate NaNs and refuse the entire run even if a later retry converges.
    let rhs = |t: f64, y: &[f64], out: &mut [f64]| {
        rhs_calls.set(rhs_calls.get() + 1);
        if let Err(error) = exp.rhs_into(t, y, out) {
            first_error.borrow_mut().get_or_insert(error);
            out.fill(f64::NAN);
        }
    };
    let problem = OdeBuilder::<NalgebraMat<f64>>::new()
        .rtol(rtol)
        .atol([atol])
        .h0(1e-7)
        .rhs_implicit(
            |y, _, t, out| rhs(t, y, out),
            |y, _, t, v, out| {
                jv_calls.set(jv_calls.get() + 1);
                let norm = |s: &[f64]| s.iter().map(|x| x.abs()).fold(0., f64::max);
                let scale = norm(v);
                if scale == 0. {
                    out.fill(0.);
                    return;
                }
                let h = f64::EPSILON.cbrt() * norm(y).max(1.) / scale;
                let mut plus = [0.; MAX_STATES];
                let mut minus = [0.; MAX_STATES];
                let mut fm = [0.; MAX_STATES];
                for i in 0..n {
                    plus[i] = y[i] + h * v[i];
                    minus[i] = y[i] - h * v[i];
                }
                rhs(t, &plus[..n], out);
                rhs(t, &minus[..n], &mut fm[..n]);
                for i in 0..n {
                    out[i] = (out[i] - fm[i]) / (2. * h);
                }
            },
        )
        .init(|_, _, y| y.copy_from_slice(exp.initial_values()), n)
        .build()?;
    let mut solver = problem.bdf::<NalgebraLU<f64>>()?;

    solver.set_stop_time(*times.last().unwrap())?;
    let mut samples = vec![exp.initial_values().to_vec()];
    let cancelled = loop {
        if cancel() {
            break true;
        }
        if solver.get_statistics().number_of_steps >= 100_000 {
            return Err("BDF exceeded 100000 accepted internal steps".into());
        }
        let step = solver.step();
        if let Some(error) = first_error.take() {
            return Err(error.into());
        }
        let reason = step?;
        while samples.len() < times.len() && times[samples.len()] <= solver.state().t {
            let at = solver.interpolate(times[samples.len()])?;
            let row: Vec<_> = (0..n).map(|i| at[i]).collect();
            if !row.iter().all(|v| v.is_finite()) {
                return Err("nonfinite BDF output".into());
            }
            samples.push(row);
        }
        match reason {
            OdeSolverStopReason::InternalTimestep => {}
            OdeSolverStopReason::TstopReached if samples.len() == times.len() => break false,
            _ => return Err("BDF stopped before the final observation".into()),
        }
    };
    let stats = solver.get_statistics();
    Ok(Run {
        samples,
        cancelled,
        solver_time: solver.state().t,
        steps: stats.number_of_steps,
        error_tests: stats.number_of_error_test_failures,
        nonlinear_fails: stats.number_of_nonlinear_solver_fails,
        setups: stats.number_of_linear_solver_setups,
        rhs_calls: rhs_calls.get(),
        jv_calls: jv_calls.get(),
    })
}

pub mod controls;

// Rust 1.90 classifies symbol export as an unsafe attribute. The ABI is two
// scalars, has no memory arguments, and exports one qualification entry point.
#[cfg(target_arch = "wasm32")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
pub extern "C" fn xpplab_diffsol_control(case: u32) -> f64 {
    controls::error(case).unwrap_or(f64::NAN)
}

pub mod source;
