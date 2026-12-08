//! Semi-explicit, locally index-one constraints. XPPAUT dae_fun.c carries
//! the last accepted algebraic vector from one RK stage to the next.
use crate::expression::{Op, Workspace};
use crate::model::Bindings;
use crate::{finite_literal, Error, Experiment, Model};

pub(super) const MAX_ALGEBRAIC: usize = 2;

/// Newton controls in XPPAUT terminology (NEWT_TOL, JAC_EPS, NEWT_ITER).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct AlgebraicOptions {
    pub tolerance: f64,
    pub increment: f64,
    pub iterations: usize,
}

impl Default for AlgebraicOptions {
    fn default() -> Self {
        Self {
            tolerance: 0.001,
            increment: 0.001,
            iterations: 100,
        }
    }
}

impl AlgebraicOptions {
    pub(super) fn set(&mut self, key: &str, value: &str) -> Result<(), Error> {
        match key {
            "newt_iter" => {
                self.iterations = value
                    .parse()
                    .ok()
                    .filter(|n| (1..=100).contains(n))
                    .ok_or_else(|| Error::new("algebraic NEWT_ITER requires 1 through 100"))?;
            }
            _ => {
                let v = finite_literal(value)?;
                if v <= 0. {
                    return Err(Error::new(
                        "algebraic Newton tolerance and increment must be positive",
                    ));
                }
                if key == "newt_tol" {
                    self.tolerance = v;
                } else {
                    self.increment = v;
                }
            }
        }
        Ok(())
    }
}

pub(super) fn require_smooth<'a>(programs: impl Iterator<Item = &'a Vec<Op>>) -> Result<(), Error> {
    for &op in programs.flatten() {
        if !matches!(
            op,
            Op::Literal(_)
                | Op::State(_)
                | Op::Time
                | Op::Algebraic(_)
                | Op::Parameter(_)
                | Op::Argument(_)
                | Op::Fixed(_)
                | Op::Call(_, _)
                | Op::Smooth(_)
                | Op::Add
                | Op::Subtract
                | Op::Multiply
                | Op::Divide
                | Op::Power
        ) {
            return Err(Error::new("algebraic constraints, fixed quantities and user functions require smooth local expressions"));
        }
    }
    Ok(())
}

#[derive(Debug)]
pub(crate) struct System {
    names: Vec<String>,
    guesses: Vec<f64>,
    pub(super) constraints: Vec<Vec<Op>>,
    source_options: AlgebraicOptions,
    options: AlgebraicOptions,
    pub(super) work_per_rhs: usize,
}

impl System {
    pub(super) fn new(
        names: Vec<String>,
        guesses: Vec<f64>,
        constraints: Vec<Vec<Op>>,
        source_options: AlgebraicOptions,
        residual_cost: usize,
    ) -> Self {
        let n = names.len();
        // Historical 8.0 initializes EVEC_ERR, NEWT_ERR and EVEC_ITER after
        // reading these source options. Keep the written controls inspectable.
        let options = AlgebraicOptions::default();
        // Precharge every permitted Newton pass, including finite differences
        // and a pivoted solve, plus one final residual and smooth AD rank check.
        let work_per_rhs = (options.iterations + 1) * ((n + 1) * residual_cost + n * n * n)
            + (3 * n + 1) * residual_cost
            + n * n * n;
        Self {
            names,
            guesses,
            constraints,
            source_options,
            options,
            work_per_rhs,
        }
    }
    pub(crate) fn initialize(&self, work: &mut Workspace) {
        if work.external.is_empty() {
            work.external.extend_from_slice(&self.guesses);
        }
    }
    fn residual(
        &self,
        model: &Model,
        time: f64,
        state: &[f64],
        bindings: Bindings<'_>,
        work: &mut Workspace,
    ) -> Result<Vec<f64>, Error> {
        model.fixed_at(time, state, bindings, work)?;
        self.constraints
            .iter()
            .map(|p| {
                model
                    .scalar(p, time, state, bindings, work)
                    .ok_or_else(|| Error::new(format!("nonfinite algebraic residual at t={time}")))
            })
            .collect()
    }
    pub(crate) fn project(
        &self,
        model: &Model,
        time: f64,
        state: &[f64],
        bindings: Bindings<'_>,
        work: &mut Workspace,
    ) -> Result<Vec<f64>, Error> {
        let n = self.names.len();
        let tolerance = self.options.tolerance;
        let mut small_update_fixed: Option<Vec<f64>> = None;
        for iteration in 0..=self.options.iterations + 1 {
            let residual = self.residual(model, time, state, bindings, work)?;
            if residual.iter().map(|v| v.abs()).sum::<f64>() < tolerance {
                let jac = crate::analysis::dual::algebraic_jacobian(
                    model,
                    state,
                    bindings.parameters,
                    time,
                    &work.external,
                    &self.constraints,
                )?;
                crate::analysis::solve(jac, vec![0.; n]).map_err(|_| {
                    Error::new(format!(
                        "singular algebraic constraint Jacobian at t={time}"
                    ))
                })?;
                // dae_fun.c's successful small-correction path restores the
                // algebraic vector but leaves the last perturbed fixed cache
                // for this RHS. Sampled auxiliaries recompute their own cache.
                if let Some(fixed) = small_update_fixed {
                    work.fixed[..fixed.len()].copy_from_slice(&fixed);
                }
                return Ok(residual);
            }
            if small_update_fixed.is_some() {
                return Err(Error::new(format!(
                    "algebraic Newton correction stagnated above residual tolerance at t={time}"
                )));
            }
            if iteration > self.options.iterations {
                break;
            }
            let mut jac = vec![vec![0.; n]; n];
            for j in 0..n {
                let y = work.external[j];
                let delta = self.options.increment * self.options.increment.max(y.abs());
                work.external[j] = y + delta;
                let shifted = self.residual(model, time, state, bindings, work)?;
                work.external[j] = y;
                for i in 0..n {
                    jac[i][j] = (shifted[i] - residual[i]) / delta;
                }
            }
            let change = historical_correction(jac, residual)
                .map_err(|_| Error::new(format!("singular algebraic Newton matrix at t={time}")))?;
            let norm = change.iter().map(|v| v.abs()).sum::<f64>();
            if norm > n as f64 * work.algebraic_bound.unwrap_or(model.settings().bound) {
                return Err(Error::new(format!(
                    "algebraic Newton update exceeds bound at t={time}"
                )));
            }
            for (value, step) in work.external.iter_mut().zip(change) {
                *value -= step;
            }
            if norm < tolerance {
                small_update_fixed = Some(work.fixed[..model.fixed.len()].to_vec());
            } else if iteration == self.options.iterations {
                break;
            }
        }
        Err(Error::new(format!(
            "algebraic Newton iteration limit at t={time}"
        )))
    }
}

/// Preserve the operation order of XPPAUT gear.c sgefa/sgesl for the
/// one- and two-dimensional Newton corrections supported here.
fn historical_correction(mut matrix: Vec<Vec<f64>>, mut rhs: Vec<f64>) -> Result<Vec<f64>, Error> {
    if rhs.len() == 2 {
        if matrix[1][0].abs() > matrix[0][0].abs() {
            matrix.swap(0, 1);
            rhs.swap(0, 1);
        }
        let multiplier = matrix[1][0] * (-1. / matrix[0][0]);
        matrix[1][1] += matrix[0][1] * multiplier;
        rhs[1] += rhs[0] * multiplier;
        rhs[1] /= matrix[1][1];
        rhs[0] += -rhs[1] * matrix[0][1];
    }
    rhs[0] /= matrix[0][0];
    if rhs.iter().any(|v| !v.is_finite()) {
        return Err(Error::new("singular algebraic Newton matrix"));
    }
    Ok(rhs)
}

impl Model {
    /// Written source settings and effective historical integration settings.
    pub fn algebraic_controls(&self) -> Option<(AlgebraicOptions, AlgebraicOptions)> {
        self.algebraic
            .as_ref()
            .map(|s| (s.source_options, s.options))
    }
    /// Names in XPPAUT SOLVE declaration order, independent of stored AUX columns.
    pub fn algebraic_variables(&self) -> &[String] {
        self.algebraic.as_ref().map_or(&[], |s| s.names.as_slice())
    }
}

impl Experiment {
    /// Solve from the source guesses at this point. Returns the algebraic
    /// unknowns and constraint residuals in declaration order. Pointwise
    /// projection does not modify any trajectory or continuation seed.
    pub fn consistent_algebraic(
        &self,
        time: f64,
        state: &[f64],
    ) -> Result<(Vec<f64>, Vec<f64>), Error> {
        let m = self.model();
        let system = m
            .algebraic
            .as_ref()
            .ok_or_else(|| Error::new("model has no algebraic constraints"))?;
        if state.len() != m.states().len()
            || !time.is_finite()
            || state.iter().any(|v| !v.is_finite())
        {
            return Err(Error::new(
                "invalid differential state or time for algebraic projection",
            ));
        }
        let mut work = Workspace::default();
        system.initialize(&mut work);
        let residual = system.project(m, time, state, self.bindings(), &mut work)?;
        Ok((work.external, residual))
    }
}
