use crate::{expression::Workspace, Error, Method, Model, Settings};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc,
};

const MAX_STEPS: usize = 1_000_000;
const MAX_OUTPUT_VALUES: usize = 4_000_000; // Includes time, at most 32 MB of f64 samples.
pub(crate) const MAX_INSTRUCTIONS: u64 = 128_000_000;
/// Upper bound for explicitly budgeted native fixed-grid research runs.
#[cfg(not(target_arch = "wasm32"))]
pub const MAX_RESEARCH_WORK: u64 = 4_000_000_000;

/// Number of intervals to cover a duration, shortening the last step. Decimal
/// grid specifications can divide one ulp above an integer.
pub(crate) fn grid_intervals(duration: f64, spacing: f64) -> Result<usize, Error> {
    let q = duration / spacing;
    if !q.is_finite() || q > (MAX_STEPS + 1) as f64 {
        return Err(Error::new("regular grid exceeds step limit"));
    }
    if duration == 0.0 {
        return Ok(0);
    }
    let near = q.round();
    let count = if (q - near).abs() <= 4.0 * f64::EPSILON * q {
        near
    } else {
        q.ceil()
    };
    let count = (count as usize).max(1);
    if count > MAX_STEPS {
        return Err(Error::new("regular grid exceeds step limit"));
    }
    Ok(count)
}

#[derive(Debug)]
pub struct Trajectory {
    pub times: Vec<f64>,
    /// State values in row-major order, with model.states().len() entries per sample.
    pub values: Vec<f64>,
    /// Auxiliary values in row-major order, synchronized with times.
    pub auxiliary_values: Vec<f64>,
    pub steps: usize,
    pub rhs_evaluations: usize,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Termination {
    Completed,
    Event(usize),
    Bound,
    NumericalFailure,
    Cancelled,
    StorageLimit,
}

#[derive(Debug)]
pub struct RunOutcome {
    pub trajectory: Trajectory,
    pub termination: Termination,
    pub message: Option<String>,
    /// Scientific request and the time reached by the numerical stepper.
    pub requested_end: f64,
    pub solver_time: f64,
}

impl RunOutcome {
    pub(crate) fn stop(&mut self, termination: Termination, message: impl Into<String>) {
        self.termination = termination;
        self.message = Some(message.into());
    }
}

pub(crate) struct StepWorkspace {
    pub(crate) evaluator: Workspace,
    pub(crate) history: Option<crate::source_dynamics::HistoryGrid>,
    accum: Vec<f64>,
    stage: Vec<f64>,
    derivative: Vec<f64>,
}

impl StepWorkspace {
    pub(crate) fn new(n: usize) -> Self {
        Self {
            evaluator: Workspace::default(),
            history: None,
            accum: vec![0.0; n],
            stage: vec![0.0; n],
            derivative: vec![0.0; n],
        }
    }
}

/// Only the immutable model is shared. Each integration starts from these owned
/// parameters and initial conditions and has its own evaluator and RK4 workspace.
#[derive(Debug, Clone)]
pub struct Experiment {
    seed: u32,
    model: Arc<Model>,
    tables: Arc<[crate::resources::Table]>,
    parameters: Vec<f64>,
    initials: Vec<f64>,
}

fn set(names: &[String], target: &mut [f64], name: &str, value: f64) -> Result<(), Error> {
    let i = names
        .iter()
        .position(|v| v.eq_ignore_ascii_case(name))
        .ok_or_else(|| Error::new(format!("unknown name '{name}'")))?;
    if !value.is_finite() {
        return Err(Error::new("override value must be finite"));
    }
    target[i] = value;
    Ok(())
}

impl Experiment {
    pub fn new(model: Arc<Model>) -> Self {
        Self {
            seed: model.seed,
            tables: model.tables.clone(),
            parameters: model.parameter_values().to_vec(),
            initials: model.initial_values().to_vec(),
            model,
        }
    }

    pub fn initial_values(&self) -> &[f64] {
        &self.initials
    }
    /// A fresh run replays this experiment's seed from its initial conditions.
    pub fn seed(&self) -> u32 {
        self.seed
    }
    pub fn set_seed(&mut self, seed: u32) -> Result<(), Error> {
        if !(1..2147483647).contains(&seed) {
            return Err(Error::new("seed must be between 1 and 2147483646"));
        }
        self.seed = seed;
        Ok(())
    }
    pub fn apply_set(&mut self, name: &str) -> Result<(), Error> {
        if self
            .model
            .interactive_sets()
            .contains_key(&name.to_ascii_lowercase())
        {
            return Err(Error::new("named set contains interactive display commands; applying it requires the C desktop"));
        }
        let pairs = self
            .model
            .named_sets()
            .get(&name.to_ascii_lowercase())
            .ok_or_else(|| Error::new("unknown named set"))?;
        let mut parameters = self.parameters.clone();
        let mut initials = self.initials.clone();
        for (name, value) in pairs {
            if self.model.parameters().contains(name) {
                set(self.model.parameters(), &mut parameters, name, *value)?;
            } else {
                self.validate_chain_initial(name, *value)?;
                set(self.model.states(), &mut initials, name, *value)?;
            }
        }
        self.update_parameters(parameters)?;
        self.initials = initials;
        Ok(())
    }
    pub fn parameter_values(&self) -> &[f64] {
        &self.parameters
    }

    pub fn set_parameter(&mut self, name: &str, value: f64) -> Result<(), Error> {
        if self.tables.is_empty() || !self.model.auto_evaluate_tables {
            return set(self.model.parameters(), &mut self.parameters, name, value);
        }
        let mut parameters = self.parameters.clone();
        set(self.model.parameters(), &mut parameters, name, value)?;
        self.update_parameters(parameters)
    }

    /// Apply a group as one candidate, regenerating tables from its final values.
    /// Failed validation preserves the entire previous parameter and table snapshot.
    pub fn set_parameters<'a>(
        &mut self,
        values: impl IntoIterator<Item = (&'a str, f64)>,
    ) -> Result<(), Error> {
        let mut values = values.into_iter().peekable();
        if values.peek().is_none() {
            return Ok(());
        }
        let mut next = self.parameters.clone();
        let mut seen = std::collections::BTreeSet::new();
        for (name, value) in values {
            if !seen.insert(name.to_ascii_lowercase()) {
                return Err(Error::new("duplicate parameter override"));
            }
            set(self.model.parameters(), &mut next, name, value)?;
        }
        self.update_parameters(next)
    }

    fn update_parameters(&mut self, parameters: Vec<f64>) -> Result<(), Error> {
        if self.model.auto_evaluate_tables
            && self
                .tables
                .iter()
                .any(|t| t.affected(&self.parameters, &parameters))
        {
            let mut next = self.tables.to_vec();
            for table in &mut next {
                if table.affected(&self.parameters, &parameters) {
                    table.resample(&parameters, &self.model.functions)?;
                }
            }
            self.tables = next.into();
        }
        self.parameters = parameters;
        Ok(())
    }

    pub(crate) fn bindings(&self) -> crate::model::Bindings<'_> {
        crate::model::Bindings {
            parameters: &self.parameters,
            tables: &self.tables,
        }
    }

    pub fn set_initial(&mut self, name: &str, value: f64) -> Result<(), Error> {
        self.validate_chain_initial(name, value)?;
        set(self.model.states(), &mut self.initials, name, value)
    }
    fn validate_chain_initial(&self, name: &str, value: f64) -> Result<(), Error> {
        let model = self.model();
        let offset = model.states().len() - model.chains.len();
        if let Some(i) = model.states()[offset..]
            .iter()
            .position(|v| v.eq_ignore_ascii_case(name))
        {
            model.chains[i].validate(value)?;
        }
        Ok(())
    }

    pub(crate) fn evaluate(
        &self,
        time: f64,
        state: &[f64],
        out: &mut [f64],
        work: &mut Workspace,
    ) -> Result<(), Error> {
        if !time.is_finite() || state.iter().any(|v| !v.is_finite()) {
            return Err(Error::new(format!(
                "nonfinite time or state evaluating RHS at t={time}"
            )));
        }
        self.model
            .evaluate_rhs(time, state, self.bindings(), out, work)
    }

    pub fn model(&self) -> &Model {
        &self.model
    }

    /// Auxiliary columns at an arbitrary finite state in model declaration order.
    pub fn auxiliaries_at(&self, time: f64, state: &[f64]) -> Result<Vec<f64>, Error> {
        if state.len() != self.initials.len()
            || !time.is_finite()
            || state.iter().any(|x| !x.is_finite())
        {
            return Err(Error::new(
                "invalid time or state for auxiliary observations",
            ));
        }
        let mut work = Workspace::default();
        if let Some(system) = &self.model.algebraic {
            system.initialize(&mut work);
            system.project(&self.model, time, state, self.bindings(), &mut work)?;
        }
        let mut values = vec![0.0; self.model.auxiliaries().len()];
        self.model
            .evaluate_aux(time, state, self.bindings(), &mut values, &mut work)?;
        Ok(values)
    }
    /// Evaluate into caller-owned storage. On failure discard the output buffer.
    pub fn rhs_into(&self, time: f64, state: &[f64], out: &mut [f64]) -> Result<(), Error> {
        self.rhs_with_workspace(time, state, out, &mut crate::RhsWorkspace::default())
    }

    pub fn rhs(&self, time: f64, state: &[f64]) -> Result<Vec<f64>, Error> {
        let mut out = vec![0.0; self.initials.len()];
        self.rhs_into(time, state, &mut out)?;
        Ok(out)
    }

    /// Cycle-I convenience interface: forward steps, complete output or error.
    /// Use run_steps to retain a valid prefix and its termination category.
    pub fn integrate(
        &self,
        dt: f64,
        steps: usize,
        cancelled: &AtomicBool,
    ) -> Result<Trajectory, Error> {
        if !dt.is_finite() || dt <= 0.0 {
            return Err(Error::new("forward integration requires positive dt"));
        }
        let mut settings = self.model.settings();
        settings.dt = dt;
        let result = self.run_steps(settings, steps, cancelled)?;
        if result.termination != Termination::Completed {
            return Err(Error::new(
                result
                    .message
                    .unwrap_or_else(|| "incomplete integration".into()),
            ));
        }
        Ok(result.trajectory)
    }

    /// Run for model TOTAL. XPPAUT floors TOTAL/abs(DT) with a 0.1-step
    /// allowance and advances whole NOUT groups. The achieved time may differ
    /// from the requested endpoint. Maps count iterations and use unit steps.
    pub fn run(&self, settings: Settings, cancelled: &AtomicBool) -> Result<RunOutcome, Error> {
        self.run_duration(settings, cancelled, MAX_INSTRUCTIONS)
    }

    /// Run an ordinary fixed-grid model with an explicit instruction budget.
    /// Step, memory, output and cancellation limits remain independently enforced.
    /// With `steps=None`, derive the exact historical output grid from TOTAL.
    #[cfg(not(target_arch = "wasm32"))]
    pub fn run_with_work_limit(
        &self,
        settings: Settings,
        steps: Option<usize>,
        cancelled: &AtomicBool,
        limit: u64,
    ) -> Result<RunOutcome, Error> {
        if !(1..=MAX_RESEARCH_WORK).contains(&limit) {
            return Err(Error::new(format!(
                "work limit must be 1..={MAX_RESEARCH_WORK}"
            )));
        }
        if self.model.dynamics() != crate::Dynamics::Ordinary || settings.method == Method::Qualrk {
            return Err(Error::new(
                "an explicit work limit requires ordinary fixed-grid dynamics",
            ));
        }
        match steps {
            Some(n) => self.run_count(settings, n, cancelled, limit),
            None => self.run_duration(settings, cancelled, limit),
        }
    }

    fn run_duration(
        &self,
        mut settings: Settings,
        cancelled: &AtomicBool,
        limit: u64,
    ) -> Result<RunOutcome, Error> {
        self.validate_settings(settings)?;
        if settings.method == Method::Qualrk {
            settings.nout = 1;
        }
        let magnitude = settings.dt.abs();
        let count = if settings.method == Method::Discrete {
            settings.total.floor()
        } else {
            ((settings.total + magnitude * 0.1) / magnitude).floor()
        };
        if !count.is_finite() || count > MAX_STEPS as f64 {
            return Err(Error::new("integration exceeds step limit"));
        }
        let steps = (count as usize)
            .div_ceil(settings.nout)
            .checked_mul(settings.nout)
            .ok_or_else(|| Error::new("output grid exceeds step limit"))?;
        let requested_end = settings.t0 + settings.total.copysign(settings.dt);
        self.run_grid(settings, steps, requested_end, cancelled, limit)
    }

    /// Run exactly this many DT intervals. QUALRK may subdivide each interval.
    /// Observations follow the NOUT
    /// grid and absolute TRANS threshold, including when time runs backwards.
    pub fn run_steps(
        &self,
        settings: Settings,
        steps: usize,
        cancelled: &AtomicBool,
    ) -> Result<RunOutcome, Error> {
        self.run_count(settings, steps, cancelled, MAX_INSTRUCTIONS)
    }

    fn run_count(
        &self,
        mut settings: Settings,
        steps: usize,
        cancelled: &AtomicBool,
        limit: u64,
    ) -> Result<RunOutcome, Error> {
        self.validate_settings(settings)?;
        if settings.method == Method::Qualrk {
            settings.nout = 1;
        }
        let dt = if settings.method == Method::Discrete {
            settings.dt.signum()
        } else {
            settings.dt
        };
        self.run_grid(
            settings,
            steps,
            settings.t0 + dt * steps as f64,
            cancelled,
            limit,
        )
    }

    /// Let native hosts retain the requested grid up to the existing shared
    /// output budget. Each integration reserves at most its predicted rows.
    /// The default fixed-capacity policy continues to honor source MAXSTOR.
    pub fn growing_storage(&self, mut settings: Settings) -> Result<Settings, Error> {
        self.validate_settings(settings)?;
        settings.maxstor =
            MAX_OUTPUT_VALUES / (1 + self.initials.len() + self.model.auxiliaries().len());
        Ok(settings)
    }

    pub(crate) fn validate_settings(&self, s: Settings) -> Result<(), Error> {
        if !s.dt.is_finite()
            || s.dt == 0.0
            || !s.t0.is_finite()
            || !s.total.is_finite()
            || s.total < 0.0
            || !s.trans.is_finite()
            || s.trans < 0.0
            || !s.bound.is_finite()
            || s.bound <= 0.0
            || s.nout == 0
            || s.maxstor == 0
        {
            return Err(Error::new("invalid integration settings"));
        }
        if (s.method == Method::Discrete) != (self.model.settings().method == Method::Discrete) {
            return Err(Error::new("cannot change between map and ODE semantics"));
        }
        if self.model.dynamics() == crate::Dynamics::Algebraic && s.method != Method::Rk4 {
            return Err(Error::new("algebraic source dynamics require RK4"));
        }
        if (s.method == Method::Volterra) != (self.model.dynamics() == crate::Dynamics::Volterra)
            || (s.method == Method::Volterra && (s.dt <= 0. || s.t0 != 0.))
        {
            return Err(Error::new("regular Volterra requires forward steps from zero and its integral-equation method"));
        }
        if s.method == Method::Qualrk {
            if !s.tol.is_finite() || s.tol <= 0. || !s.dtmin.is_finite() || s.dtmin < 0. {
                return Err(Error::new(
                    "QUALRK requires positive finite TOL and nonnegative finite DTMIN",
                ));
            }
            self.model.validate_qualrk()?;
        }
        Ok(())
    }

    fn run_grid(
        &self,
        settings: Settings,
        steps: usize,
        requested_end: f64,
        cancelled: &AtomicBool,
        limit: u64,
    ) -> Result<RunOutcome, Error> {
        let n = self.initials.len();
        let a = self.model.auxiliaries().len();
        let stages = match settings.method {
            Method::Qualrk => 6,
            Method::Rk4 => 4,
            Method::ModifiedEuler => 2,
            _ => 1,
        };
        if steps > MAX_STEPS || !requested_end.is_finite() {
            return Err(Error::new("integration exceeds step or time limit"));
        }
        use crate::Dynamics;
        if self.model.dynamics() == Dynamics::Hybrid {
            let mut effective = settings;
            effective.total = steps as f64 * settings.dt.abs();
            let mut result = self.source_hybrid(effective, cancelled)?.outcome;
            result.requested_end = requested_end;
            return Ok(result);
        }
        let mut stochastic = crate::source_dynamics::Stochastic::new(self, settings)?;
        let grid_rows = steps / settings.nout + 1;
        let capacity = grid_rows.min(settings.maxstor);
        let history_cost = (self.model.lags.len() * n) as u64;
        let integral_work = self
            .model
            .volterra
            .as_ref()
            .map(|k| k.history_work(steps))
            .transpose()?
            .unwrap_or(0);
        let work = integral_work
            + (steps as u64)
                * ((stages as u64) * (self.model.instructions_per_rhs as u64 + history_cost)
                    + if matches!(
                        self.model.dynamics(),
                        Dynamics::Gillespie | Dynamics::Markov
                    ) {
                        self.model.source_cost as u64
                    } else {
                        0
                    })
            + ((grid_rows + 1) as u64)
                * (self.model.instructions_per_aux as u64 + if a > 0 { history_cost } else { 0 });
        if capacity > MAX_OUTPUT_VALUES / (n + a + 1) {
            return Err(Error::new(
                "integration exceeds output or work limit (output values)",
            ));
        }
        if work > limit {
            return Err(Error::new(format!("integration exceeds output or work limit (estimated {work} work units, limit {limit})")));
        }
        let mut result = RunOutcome {
            trajectory: Trajectory {
                times: Vec::with_capacity(capacity),
                values: Vec::with_capacity(capacity * n),
                auxiliary_values: Vec::with_capacity(capacity * a),
                steps: 0,
                rhs_evaluations: 0,
            },
            termination: Termination::Completed,
            message: None,
            requested_end,
            solver_time: settings.t0,
        };
        let dt = if settings.method == Method::Discrete {
            settings.dt.signum()
        } else {
            settings.dt
        };
        let mut state = self.initials.clone();
        let mut workspace = StepWorkspace::new(n);
        workspace.evaluator.algebraic_bound = Some(settings.bound);
        let mut volterra = self
            .model
            .volterra
            .as_ref()
            .map(|_| crate::model::volterra::History::new(steps));
        let mut qualrk = (settings.method == Method::Qualrk).then(|| {
            let aux_budget = (grid_rows as u64 + 1) * self.model.instructions_per_aux as u64;
            let calls = (MAX_INSTRUCTIONS.saturating_sub(aux_budget)
                / self.model.instructions_per_rhs.max(1) as u64)
                .min(6 * MAX_STEPS as u64) as usize;
            crate::qualrk::Stepper::new(settings, n, calls)
        });
        workspace.history = crate::source_dynamics::HistoryGrid::new(self, settings)?;
        stochastic.initialize(&mut workspace.evaluator);
        let mut aux = vec![0.0; a];
        for step in 0..=steps {
            if cancelled.load(Ordering::Relaxed) {
                result.stop(
                    Termination::Cancelled,
                    format!(
                        "integration cancelled after {} steps",
                        result.trajectory.steps
                    ),
                );
                break;
            }
            if step > 0 {
                let time = result.solver_time;
                let next = if qualrk.is_some() {
                    settings.t0 + dt * step as f64
                } else {
                    time + dt
                };
                if !next.is_finite() || next == time {
                    result.stop(
                        Termination::NumericalFailure,
                        format!("time cannot advance at step {step}, t={time}"),
                    );
                    break;
                }
                if let Some(history) = &mut volterra {
                    match history.step(self, settings, next, cancelled, &mut workspace.evaluator) {
                        Ok(v) => state[0] = v,
                        Err(e) => {
                            let reason = if cancelled.load(Ordering::Relaxed) {
                                Termination::Cancelled
                            } else {
                                Termination::NumericalFailure
                            };
                            result.stop(reason, e.to_string());
                            break;
                        }
                    }
                } else if let Some(q) = &mut qualrk {
                    let advanced = q.interval(self, time, next, &mut state, cancelled);
                    result.trajectory.rhs_evaluations = q.calls;
                    result.trajectory.steps = q.accepted;
                    if let Err((reason, message)) = advanced {
                        result.stop(reason, message);
                        break;
                    }
                } else if let Err(e) = stochastic
                    .prepare(self, time, dt, &mut state, &mut workspace.evaluator)
                    .and_then(|_| {
                        self.advance(
                            settings.method,
                            time,
                            dt,
                            &mut state,
                            &mut workspace,
                            &mut result.trajectory.rhs_evaluations,
                        )
                    })
                {
                    result.stop(Termination::NumericalFailure, e.to_string());
                    break;
                }
                if let Some(history) = &mut workspace.history {
                    history.push(next, &state);
                }
                if qualrk.is_none() {
                    result.trajectory.steps = step;
                }
                result.solver_time = next;
            }
            if !step.is_multiple_of(settings.nout) {
                continue;
            }
            let time = result.solver_time;
            if a > 0 {
                if let Some(history) = &workspace.history {
                    history.sample(time, &mut workspace.evaluator.external);
                }
                if let Err(e) = self.model.evaluate_aux(
                    time,
                    &state,
                    self.bindings(),
                    &mut aux,
                    &mut workspace.evaluator,
                ) {
                    result.stop(Termination::NumericalFailure, e.to_string());
                    break;
                }
            }
            let invalid = state
                .iter()
                .chain(&aux)
                .position(|v| !v.is_finite() || v.abs() > settings.bound);
            if let Some(i) = invalid {
                let (name, value) = if i < n {
                    (&self.model.states()[i], state[i])
                } else {
                    (&self.model.auxiliaries()[i - n], aux[i - n])
                };
                let cause = if value.is_finite() {
                    Termination::Bound
                } else {
                    Termination::NumericalFailure
                };
                result.stop(
                    cause,
                    format!("nonfinite or out-of-bound column '{name}' at step {step}, t={time}"),
                );
                break;
            }
            if time.abs() < settings.trans {
                continue;
            }
            if result.trajectory.times.len() == settings.maxstor {
                result.stop(
                    Termination::StorageLimit,
                    format!("maxstor reached at t={time}"),
                );
                break;
            }
            result.trajectory.times.push(time);
            result.trajectory.values.extend_from_slice(&state);
            result.trajectory.auxiliary_values.extend_from_slice(&aux);
        }
        Ok(result)
    }

    // Follow the arithmetic order in XPPAUT's one_step_* in odesol2.c.
    pub(crate) fn advance(
        &self,
        method: Method,
        time: f64,
        dt: f64,
        state: &mut [f64],
        w: &mut StepWorkspace,
        evaluations: &mut usize,
    ) -> Result<(), Error> {
        let mut rhs = |t: f64, y: &[f64], d: &mut [f64]| {
            *evaluations += 1;
            if let Some(history) = &w.history {
                history.sample(t, &mut w.evaluator.external);
            }
            self.evaluate(t, y, d, &mut w.evaluator)
        };
        rhs(time, state, &mut w.derivative)?;

        match method {
            Method::Volterra => return Err(Error::new("Volterra requires its history grid")),
            Method::Qualrk => {
                return Err(Error::new("QUALRK needs its adaptive output-grid driver"))
            }
            Method::Discrete => state.copy_from_slice(&w.derivative),
            Method::Euler => {
                for (y, &d) in state.iter_mut().zip(&w.derivative) {
                    *y += dt * d;
                }
            }
            Method::ModifiedEuler => {
                for (i, &y) in state.iter().enumerate() {
                    w.stage[i] = dt * w.derivative[i] + y;
                }
                rhs(time + dt, &w.stage, &mut w.derivative)?;
                for (i, y) in state.iter_mut().enumerate() {
                    *y = 0.5 * (*y + w.stage[i] + dt * w.derivative[i]);
                }
            }
            Method::Rk4 => {
                for (i, &y) in state.iter().enumerate() {
                    w.accum[i] = y + dt * w.derivative[i] / 6.0;
                    w.stage[i] = y + dt * w.derivative[i] * 0.5;
                }
                rhs(time + 0.5 * dt, &w.stage, &mut w.derivative)?;
                for (i, &y) in state.iter().enumerate() {
                    w.accum[i] += dt * w.derivative[i] / 3.0;
                    w.stage[i] = y + 0.5 * dt * w.derivative[i];
                }
                rhs(time + 0.5 * dt, &w.stage, &mut w.derivative)?;
                for (i, &y) in state.iter().enumerate() {
                    w.accum[i] += dt * w.derivative[i] / 3.0;
                    w.stage[i] = y + dt * w.derivative[i];
                }
                rhs(time + dt, &w.stage, &mut w.derivative)?;
                for (i, y) in state.iter_mut().enumerate() {
                    *y = w.accum[i] + dt * w.derivative[i] / 6.0;
                }
            }
        }
        Ok(())
    }
}
