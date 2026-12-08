//! Experimental source-model BDF with explicit matrix selection and retained output.
use diffsol::{
    FaerSparseLU, FaerSparseMat, NalgebraLU, NalgebraMat, OdeBuilder, OdeEquations,
    OdeSolverMethod, OdeSolverStopReason, Vector,
};
use std::cell::{Cell, RefCell};
use xpplab_core::{analysis::dual, Dynamics, Experiment, Method};

#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub enum LinearSolver {
    Dense,
    Sparse,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Stop {
    Completed,
    Cancelled,
    StepLimit,
    ModelFailure(String),
    SolverFailure(String),
}

#[derive(Debug)]
pub struct SourceRun {
    pub solver: LinearSolver,
    pub status: Stop,
    /// Last successfully accepted internal time, independently of the output grid.
    pub solver_time: f64,
    pub times: Vec<f64>,
    pub states: Vec<Vec<f64>>,
    pub accepted: usize,
    pub error_test_failures: usize,
    pub nonlinear_iterations: usize,
    pub nonlinear_failures: usize,
    pub linear_setups: usize,
    pub rhs_calls: usize,
    pub jacobian_products: usize,
    pub structural_entries: usize,
}

/// Solve just the source-defined vector field and initial conditions on the
/// explicitly supplied observation grid. Requested times, tolerances, linear
/// solver and step budget override the source's integration/output settings.
/// Unsupported equations or requests return Err. All subsequent stops return
/// the finite completed observations, including the initial condition.
pub fn solve_source(
    exp: &Experiment,
    linear: LinearSolver,
    rtol: f64,
    atol: f64,
    times: &[f64],
    max_steps: usize,
    mut cancel: impl FnMut() -> bool,
) -> Result<SourceRun, super::Failure> {
    let n = exp.initial_values().len();
    let max_n = if linear == LinearSolver::Dense {
        64
    } else {
        512
    };
    if exp.model().dynamics() != Dynamics::Ordinary
        || exp.model().settings().method == Method::Discrete
        || !(1..=max_n).contains(&n)
    {
        return Err(
            "BDF requires smooth continuous ODEs (dense: 1..64 states, sparse: 1..512)".into(),
        );
    }
    if !(2..=256).contains(&times.len())
        || times[0] != 0.
        || times.iter().any(|t| !t.is_finite() || *t > 10000.)
        || times.windows(2).any(|p| p[0] >= p[1])
        || !atol.is_finite()
        || !rtol.is_finite()
        || atol <= 0.
        || rtol <= 0.
        || !(1..=100_000).contains(&max_steps)
    {
        return Err("BDF requires a finite increasing grid [0,..,<=10000] of 2..256 times, positive finite tolerances and 1..100000 steps".into());
    }
    let pattern = dual::jacobian_structure(exp.model())?;
    let entries = pattern.iter().map(Vec::len).sum();
    if linear == LinearSolver::Sparse && entries > 32_768 {
        return Err("sparse BDF exceeds 32768 structural entries".into());
    }
    let mut run = SourceRun {
        solver: linear,
        status: Stop::Completed,
        solver_time: 0.,
        times: vec![0.],
        states: vec![exp.initial_values().to_vec()],
        accepted: 0,
        error_test_failures: 0,
        nonlinear_iterations: 0,
        nonlinear_failures: 0,
        linear_setups: 0,
        rhs_calls: 0,
        jacobian_products: 0,
        structural_entries: entries,
    };
    if cancel() {
        run.status = Stop::Cancelled;
        return Ok(run);
    }
    let first_error = RefCell::new(None);
    let rhs_calls = Cell::new(0);
    let jv_calls = Cell::new(0);
    let building_pattern = Cell::new(linear == LinearSolver::Sparse);
    let rhs = |y: &[f64], _: &[f64], time: f64, out: &mut [f64]| {
        rhs_calls.set(rhs_calls.get() + 1);
        if let Err(e) = exp.rhs_into(time, y, out) {
            first_error
                .borrow_mut()
                .get_or_insert_with(|| e.to_string());
            out.fill(f64::NAN);
        }
    };
    let jv = |y: &[f64], _: &[f64], time: f64, v: &[f64], out: &mut [f64]| {
        // Diffsol 0.20.3 discovers its coloring pattern using one NaN-marked
        // basis direction per column during build(). Reply from the compiled
        // structure, including entries whose derivative is initially zero.
        if building_pattern.get() {
            if let Some(column) = v.iter().position(|x| x.is_nan()) {
                for (value, row) in out.iter_mut().zip(&pattern) {
                    *value = if row.binary_search(&column).is_ok() {
                        f64::NAN
                    } else {
                        0.
                    };
                }
                return;
            }
        }
        jv_calls.set(jv_calls.get() + 1);
        if let Err(e) = dual::jacobian_vector(exp, time, y, v, out) {
            first_error
                .borrow_mut()
                .get_or_insert_with(|| e.to_string());
            out.fill(f64::NAN);
        }
    };

    let mut initial_rhs = vec![0.; n];
    rhs(exp.initial_values(), &[], 0., &mut initial_rhs);
    let init = |_: &[f64], _: f64, y: &mut [f64]| y.copy_from_slice(exp.initial_values());
    // Each matrix backend has its own Diffsol problem type. Both use the same
    // callbacks, stopping rules, work counters and interpolation.
    macro_rules! solve {
        ($matrix:ty, $lu:ty) => {{
            let problem = OdeBuilder::<$matrix>::new()
                .rtol(rtol)
                .atol([atol])
                .h0(1e-7)
                .rhs_implicit(rhs, jv)
                .init(init, n)
                .build()?;
            building_pattern.set(false);
            let mut solver = problem.bdf::<$lu>()?;
            drive(
                &mut solver,
                times,
                max_steps,
                &mut cancel,
                &first_error,
                &mut run,
            )
        }};
    }
    if first_error.borrow().is_none() {
        let result = (|| -> Result<(), diffsol::DiffsolError> {
            match linear {
                LinearSolver::Dense => solve!(NalgebraMat<f64>, NalgebraLU<f64>),
                LinearSolver::Sparse => solve!(FaerSparseMat<f64>, FaerSparseLU<f64>),
            }
        })();
        if let Err(e) = result {
            run.status = Stop::SolverFailure(e.to_string());
        }
    }
    if let Some(error) = first_error.into_inner() {
        run.status = Stop::ModelFailure(error);
    }
    run.rhs_calls = rhs_calls.get();
    run.jacobian_products = jv_calls.get();
    Ok(run)
}

fn drive<'a, E, S>(
    solver: &mut S,
    times: &[f64],
    max_steps: usize,
    cancel: &mut impl FnMut() -> bool,
    first_error: &RefCell<Option<String>>,
    run: &mut SourceRun,
) -> Result<(), diffsol::DiffsolError>
where
    E: OdeEquations<T = f64> + 'a,
    S: OdeSolverMethod<'a, E>,
{
    solver.set_stop_time(*times.last().unwrap())?;
    while run.times.len() < times.len() && first_error.borrow().is_none() {
        if cancel() {
            run.status = Stop::Cancelled;
            break;
        }
        if run.accepted >= max_steps {
            run.status = Stop::StepLimit;
            break;
        }
        let step = solver.step();
        let stats = solver.get_statistics();
        run.accepted = stats.number_of_steps;
        run.error_test_failures = stats.number_of_error_test_failures;
        run.nonlinear_iterations = stats.number_of_nonlinear_solver_iterations;
        run.nonlinear_failures = stats.number_of_nonlinear_solver_fails;
        run.linear_setups = stats.number_of_linear_solver_setups;
        let reason = step?;
        if first_error.borrow().is_some() {
            break;
        }
        let reached = solver.state().t;
        if !reached.is_finite() || reached <= run.solver_time {
            run.status = Stop::SolverFailure("BDF failed to advance internal time".into());
            break;
        }
        run.solver_time = reached;
        while run.times.len() < times.len() && times[run.times.len()] <= reached {
            let time = times[run.times.len()];
            let values = solver.interpolate(time)?.clone_as_vec();
            if values.iter().any(|x| !x.is_finite()) {
                run.status = Stop::SolverFailure("nonfinite BDF interpolation".into());
                return Ok(());
            }
            run.times.push(time);
            run.states.push(values);
        }
        match reason {
            OdeSolverStopReason::InternalTimestep => {}
            OdeSolverStopReason::TstopReached if run.times.len() == times.len() => {}
            _ => {
                run.status = Stop::SolverFailure("BDF stopped before the final observation".into());
                break;
            }
        }
    }
    Ok(())
}
