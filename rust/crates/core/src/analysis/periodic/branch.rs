use super::{
    dot, magnitude, offset, report, solve, Error, Experiment, Field, Phase, ShootingOptions,
    System, Work,
};
use std::sync::atomic::{AtomicBool, Ordering};
mod special;
pub use special::{Localized, SpecialPoint};

#[derive(Debug, Copy, Clone)]
pub struct BranchOptions {
    pub shooting: ShootingOptions,
    /// Signed physical arclength. The sign of the first parameter tangent selects direction.
    pub ds: f64,
    /// Number of points including the corrected seed.
    pub points: usize,
}

#[derive(Debug)]
pub struct PeriodicPoint {
    pub parameter: f64,
    pub period: f64,
    pub state: Vec<f64>,
    pub tangent: Option<Vec<f64>>,
    pub next_step: Option<f64>,
    pub minima: Vec<f64>,
    pub maxima: Vec<f64>,
    pub multipliers: Vec<(f64, f64)>,
    pub stability: &'static str,
    pub residual: f64,
}

#[derive(Debug)]
pub struct PeriodicBranch {
    pub points: Vec<PeriodicPoint>,
    pub phase_anchor: Vec<f64>,
    pub phase_normal: Vec<f64>,
    /// Indices of accepted points bracketing a sign change in dp/ds.
    pub fold_brackets: Vec<(usize, usize)>,
    pub special_points: Vec<SpecialPoint>,
    pub termination: &'static str,
    pub message: Option<String>,
}

impl PeriodicPoint {
    fn new(orbit: super::PeriodicOrbit, parameter: f64) -> Self {
        let mut minima = orbit.state.clone();
        let mut maxima = orbit.state.clone();
        for row in orbit.samples {
            for ((lo, hi), v) in minima.iter_mut().zip(&mut maxima).zip(row) {
                *lo = lo.min(v);
                *hi = hi.max(v);
            }
        }
        Self {
            tangent: None,
            next_step: None,
            state: orbit.state,
            period: orbit.period,
            parameter,
            minima,
            maxima,
            multipliers: orbit.multipliers,
            stability: orbit.stability,
            residual: orbit.residual,
        }
    }
}

fn tangent(matrix: Vec<Vec<f64>>) -> Result<Vec<f64>, Error> {
    let mut unit = vec![0.; matrix.len()];
    *unit.last_mut().unwrap() = 1.;
    let mut t = solve(matrix, unit)?;
    let norm = magnitude(&t);
    if norm == 0. || !norm.is_finite() {
        return Err(Error::new("unresolved periodic branch tangent"));
    }
    for v in &mut t {
        *v /= norm;
    }
    Ok(t)
}

/// Last corrected point on a fixed phase section, with the oriented unit
/// tangent and the adaptive step the uninterrupted run would try next.
pub struct Restart {
    pub state: Vec<f64>,
    pub parameter: f64,
    pub period: f64,
    pub phase_anchor: Vec<f64>,
    pub phase_normal: Vec<f64>,
    pub tangent: Vec<f64>,
    pub next_step: f64,
}

struct Start<'a> {
    seed: &'a [f64],
    period: f64,
    parameter: f64,
    restart: Option<&'a Restart>,
}
fn trace(
    exp: &mut Experiment,
    parameter: &str,
    start: Start<'_>,
    options: BranchOptions,
    cancel: &AtomicBool,
) -> Result<PeriodicBranch, Error> {
    let mut work = Work::new(cancel);
    let shoot = options.shooting;
    let phase = Phase::new(exp, start.seed, start.period, shoot, &mut work)?;
    let n = start.seed.len();
    let mut direction = vec![0.; n + 2];
    direction[n + 1] = options.ds.signum();
    let mut length = options.ds.abs();
    let (mut z, mut flow, iterations) = if let Some(r) = start.restart {
        if r.state.len() != n
            || r.phase_anchor != phase.seed
            || r.phase_normal.len() != n
            || r.phase_normal
                .iter()
                .zip(&phase.normal)
                .any(|(a, b)| !a.is_finite() || (a - b).abs() > 1e-12)
            || !r.period.is_finite()
            || r.period <= 0.
            || !r.parameter.is_finite()
            || r.tangent.len() != n + 2
            || r.tangent.iter().any(|v| !v.is_finite())
            || (magnitude(&r.tangent) - 1.).abs() > 1e-8
            || !r.next_step.is_finite()
            || r.next_step <= 0.
            || r.next_step > length
            || r.state.iter().any(|v| !v.is_finite())
        {
            return Err(Error::new(
                "invalid periodic restart point, phase section or tangent",
            ));
        }
        direction.clone_from(&r.tangent);
        length = r.next_step;
        exp.set_parameter(parameter, r.parameter)?;
        let flow = super::integrate(exp, &r.state, r.period, shoot.steps, true, &mut work)?;
        if flow
            .end
            .iter()
            .zip(&r.state)
            .any(|(a, b)| (a - b).abs() > 4. * shoot.tolerance)
            || super::offset(&r.state, &phase.seed, &phase.normal).abs() > 4. * shoot.tolerance
        {
            return Err(Error::new(
                "periodic restart failed closure or phase residual at the supplied mesh",
            ));
        }
        let mut z = r.state.clone();
        z.extend([r.period, r.parameter]);
        (z, flow, 0)
    } else {
        let mut z = start.seed.to_vec();
        z.push(start.period);
        let (mut z, flow, it) = System {
            phase: &phase,
            options: shoot,
            period_scale: start.period,
            plane: None,
        }
        .correct(&mut Field::Fixed(exp), z, &mut work)?;
        z.push(start.parameter);
        (z, flow, it)
    };
    let mut branch = PeriodicBranch {
        phase_anchor: phase.seed.clone(),
        phase_normal: phase.normal.clone(),
        points: Vec::new(),
        fold_brackets: Vec::new(),
        special_points: Vec::new(),
        termination: "completed",
        message: None,
    };
    let mut it = iterations;
    let mut field = Field::Varying(exp, parameter);

    let run = (|| -> Result<(), Error> {
        loop {
            let previous = &direction;
            let sys = System {
                phase: &phase,
                options: shoot,
                period_scale: z[n],
                plane: Some((&z, previous)),
            };
            // Save this orbit even when its tangent or a later corrector is singular.
            let matrix = super::fixed_matrix(&phase, &flow);
            let orbit = report(
                field.at(&z, n)?,
                &phase,
                &z,
                flow,
                it,
                shoot.tolerance,
                &mut work,
            )?;
            branch.points.push(PeriodicPoint::new(orbit, z[n + 1]));
            {
                let next = tangent(sys.matrix(&mut field, &z, matrix, &mut work)?)?;
                let index = branch.points.len() - 1;
                if index > 0 && previous[n + 1].signum() != next[n + 1].signum() {
                    branch.fold_brackets.push((index - 1, index));
                }
                if index == 0 && start.restart.is_some() {
                    if direction
                        .iter()
                        .zip(&next)
                        .any(|(a, b)| (a - b).abs() > 1e-6)
                    {
                        return Err(Error::new(
                            "periodic restart tangent inconsistent with variational flow",
                        ));
                    }
                } else {
                    direction = next;
                }
                branch.points[index].tangent = Some(direction.clone());
                branch.points[index].next_step = Some(length);
            }
            if branch.points.len() == options.points {
                return Ok(());
            }
            let step = loop {
                work.check()?;
                let prediction: Vec<_> = z
                    .iter()
                    .zip(&direction)
                    .map(|(x, t)| x + length * t)
                    .collect();
                // Nonzero ds can still round back to the same point. Use
                // the full oriented tangent, since dp/ds vanishes at a fold.
                let advance = offset(&prediction, &z, &direction);
                if !advance.is_finite() || advance <= 0. {
                    return Err(Error::new(
                        "periodic predictor cannot advance at coordinate precision",
                    ));
                }
                let sys = System {
                    phase: &phase,
                    options: shoot,
                    period_scale: z[n],
                    plane: Some((&prediction, &direction)),
                };
                let trial = sys
                    .correct(&mut field, prediction.clone(), &mut work)
                    .and_then(|next| {
                        let advance = offset(&next.0, &z, &direction);
                        if !advance.is_finite() || advance <= 0. {
                            return Err(Error::new(
                                "corrected periodic point did not advance along the tangent",
                            ));
                        }
                        let delta: Vec<_> =
                            next.0.iter().zip(&prediction).map(|(x, r)| x - r).collect();
                        if magnitude(&delta) > length
                            || dot(&direction, &delta).abs() > shoot.tolerance * 2.
                        {
                            return Err(Error::new(
                                "periodic corrector left the local arclength neighborhood",
                            ));
                        }
                        Ok(next)
                    });
                match trial {
                    Ok(next) => break next,
                    Err(_) if length > options.ds.abs() / 64. => {
                        work.check()?;
                        length *= 0.5;
                    }
                    Err(e) => return Err(e),
                }
            };
            (z, flow, it) = step;
            if it <= 4 {
                length = (length * 1.25).min(options.ds.abs());
            }
        }
    })();
    if let Err(e) = run {
        if branch.points.is_empty()
            || (start.restart.is_some()
                && branch.points.len() == 1
                && branch.points[0].tangent.is_none())
        {
            return Err(e);
        }
        branch.termination = if cancel.load(Ordering::Relaxed) {
            "cancelled"
        } else if e.message.contains("budget") {
            "work_limit"
        } else {
            "correction_failure"
        };
        branch.message = Some(e.to_string());
    }
    Ok(branch)
}

/// A fixed phase section and a locally updated pseudo-arclength plane select
/// each corrected point. Completed points survive a later numerical failure.
/// The selected parameter is restored on every return.
pub fn continue_orbits(
    exp: &mut Experiment,
    seed: &[f64],
    period: f64,
    parameter: &str,
    options: BranchOptions,
    cancel: &AtomicBool,
) -> Result<PeriodicBranch, Error> {
    continue_with(exp, parameter, seed, period, options, None, cancel)
}

pub fn resume_orbits(
    exp: &mut Experiment,
    parameter: &str,
    checkpoint: &Restart,
    options: BranchOptions,
    cancel: &AtomicBool,
) -> Result<PeriodicBranch, Error> {
    continue_with(
        exp,
        parameter,
        &checkpoint.phase_anchor,
        checkpoint.period,
        options,
        Some(checkpoint),
        cancel,
    )
}

fn continue_with(
    exp: &mut Experiment,
    parameter: &str,
    seed: &[f64],
    period: f64,
    options: BranchOptions,
    restart: Option<&Restart>,
    cancel: &AtomicBool,
) -> Result<PeriodicBranch, Error> {
    if !options.ds.is_finite() || options.ds == 0. || !(1..=512).contains(&options.points) {
        return Err(Error::new(
            "periodic continuation needs finite nonzero arclength and 1..512 points",
        ));
    }
    let i = exp
        .model()
        .parameters()
        .iter()
        .position(|p| p.eq_ignore_ascii_case(parameter))
        .ok_or_else(|| Error::new("unknown periodic continuation parameter"))?;
    let original = exp.parameter_values()[i];
    let mut result = trace(
        exp,
        parameter,
        Start {
            seed,
            parameter: original,
            period,
            restart,
        },
        options,
        cancel,
    );
    exp.set_parameter(parameter, original)?;
    if let Ok(branch) = &mut result {
        special::analyze(
            exp,
            parameter,
            seed,
            period,
            options.shooting,
            branch,
            cancel,
        );
        exp.set_parameter(parameter, original)?;
    }
    result
}
