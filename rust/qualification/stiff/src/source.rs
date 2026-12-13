//! Experimental source-model BDF with explicit matrix selection and retained output.
use diffsol::{
    FaerSparseLU, FaerSparseMat, NalgebraLU, NalgebraMat, OdeBuilder, OdeEquations,
    OdeSolverMethod, OdeSolverStopReason, Vector,
};
use std::cell::{Cell, RefCell};
use xpplab_core::{analysis::dual, Dynamics, Experiment, Method};

pub const MAX_OBSERVATIONS: usize = 65_536;
const MAX_OUTPUT_VALUES: usize = 1_000_000;
const MAX_AUXILIARY_WORK: usize = 128_000_000;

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
    pub auxiliary_values: Vec<Vec<f64>>,
    pub accepted: usize,
    pub error_test_failures: usize,
    pub nonlinear_iterations: usize,
    pub nonlinear_failures: usize,
    pub linear_setups: usize,
    pub rhs_calls: usize,
    pub jacobian_products: usize,
    pub structural_entries: usize,
}

impl SourceRun {
    fn observe(&mut self, exp: &Experiment, time: f64, state: Vec<f64>) -> bool {
        let aux = if exp.model().auxiliaries().is_empty() {
            Vec::new()
        } else {
            match exp.auxiliaries_at(time, &state) {
                Ok(values) => values,
                Err(e) => {
                    self.status =
                        Stop::ModelFailure(format!("auxiliary observation at {time}: {e}"));
                    return false;
                }
            }
        };
        self.times.push(time);
        self.states.push(state);
        self.auxiliary_values.push(aux);
        true
    }
}

/// Solve just the source-defined vector field and initial conditions on the
/// explicitly supplied observation grid. Requested times, tolerances, linear
/// solver and step budget override the source's integration/output settings.
/// Unsupported equations or requests return Err. All subsequent stops return
/// the finite completed observations. Each row includes all requested auxiliaries.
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
    if !(2..=MAX_OBSERVATIONS).contains(&times.len())
        || times.iter().any(|t| !t.is_finite())
        || times.last().unwrap() - times[0] > 10000.
        || times.windows(2).any(|p| p[0] >= p[1])
        || !atol.is_finite()
        || !rtol.is_finite()
        || atol <= 0.
        || rtol <= 0.
        || !(1..=100_000).contains(&max_steps)
    {
        return Err("BDF requires 2..65536 finite increasing physical times spanning at most 10000, positive finite tolerances and 1..100000 steps".into());
    }
    let columns = 1 + n + exp.model().auxiliaries().len();
    if times.len() > MAX_OUTPUT_VALUES / columns
        || (!exp.model().auxiliaries().is_empty()
            && times
                .len()
                .saturating_mul(exp.auxiliary_work_per_observation())
                > MAX_AUXILIARY_WORK)
    {
        return Err("BDF observation grid exceeds 1000000 output values or 128000000 auxiliary instructions".into());
    }
    let origin = times[0];
    let endpoint = times[times.len() - 1];
    let physical_time = |elapsed: f64| {
        if elapsed == endpoint - origin {
            endpoint
        } else {
            origin + elapsed
        }
    };
    if times.windows(2).any(|p| p[0] - origin >= p[1] - origin) {
        return Err(
            "BDF observation coordinates collapse on the relative integration clock".into(),
        );
    }
    let pattern = dual::jacobian_structure(exp.model())?;
    let entries = pattern.iter().map(Vec::len).sum();
    if linear == LinearSolver::Sparse && entries > 32_768 {
        return Err("sparse BDF exceeds 32768 structural entries".into());
    }
    let mut run = SourceRun {
        solver: linear,
        status: Stop::Completed,
        solver_time: origin,
        times: Vec::new(),
        states: Vec::new(),
        auxiliary_values: Vec::new(),
        accepted: 0,
        error_test_failures: 0,
        nonlinear_iterations: 0,
        nonlinear_failures: 0,
        linear_setups: 0,
        rhs_calls: 0,
        jacobian_products: 0,
        structural_entries: entries,
    };
    if !run.observe(exp, origin, exp.initial_values().to_vec()) {
        return Ok(run);
    }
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
        if let Err(e) = exp.rhs_into(physical_time(time), y, out) {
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
        if let Err(e) = dual::jacobian_vector(exp, physical_time(time), y, v, out) {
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
                exp,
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
    exp: &Experiment,
) -> Result<(), diffsol::DiffsolError>
where
    E: OdeEquations<T = f64> + 'a,
    S: OdeSolverMethod<'a, E>,
{
    let origin = times[0];
    solver.set_stop_time(*times.last().unwrap() - origin)?;
    let mut previous_elapsed = 0.;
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
        if !reached.is_finite() || reached <= previous_elapsed {
            run.status = Stop::SolverFailure("BDF failed to advance internal time".into());
            break;
        }
        previous_elapsed = reached;
        // The stopping coordinate is constructed from the supplied endpoint.
        // Across zero, adding the origin back can lose low bits of that endpoint.
        run.solver_time = if reason == OdeSolverStopReason::TstopReached {
            times[times.len() - 1]
        } else {
            origin + reached
        };
        while run.times.len() < times.len() && times[run.times.len()] - origin <= reached {
            if run.times.len().is_multiple_of(128) && cancel() {
                run.status = Stop::Cancelled;
                return Ok(());
            }
            let time = times[run.times.len()];
            let values = solver.interpolate(time - origin)?.clone_as_vec();
            if values.iter().any(|x| !x.is_finite()) {
                run.status = Stop::SolverFailure("nonfinite BDF interpolation".into());
                return Ok(());
            }
            if !run.observe(exp, time, values) {
                return Ok(());
            }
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
