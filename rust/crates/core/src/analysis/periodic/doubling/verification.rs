//! Two-grid consistency checks for a local flip. These finite probes test
//! generic scaling. They do not compute a periodic normal form coefficient.
use super::super::{Field, System};
use super::{
    dot, integrate, norm, report, shoot_with_work, AtomicBool, DoubledOrbit, Error, Experiment,
    Flip, PeriodicOrbit, ShootingOptions, Work,
};
use std::sync::atomic::Ordering;

#[derive(Clone, Copy, Debug)]
pub struct VerificationOptions {
    /// The finer daughter grid. Each parent uses half its daughter grid.
    pub shooting: ShootingOptions,
    /// Probe the supplied parent at parameter offsets Â±radius and Â±radius/2.
    pub radius: f64,
}

/// Evidence for a corrected orbit, including the spectrum before classification.
#[derive(Debug)]
pub struct Evidence {
    pub parameter: f64,
    pub period: f64,
    pub state: Vec<f64>,
    pub residual: f64,
    pub phase_residual: f64,
    pub multipliers: Vec<(f64, f64)>,
    pub neutral_index: usize,
    pub critical_index: usize,
    pub neutral_error: f64,
    pub neutral_flow_error: f64,
    pub resolution: f64,
    pub unstable_complement: usize,
    pub stability: &'static str,
}

impl Evidence {
    fn new(orbit: &PeriodicOrbit, parameter: f64, target: f64, tol: f64) -> Result<Self, Error> {
        let distance = |j: usize| {
            let (r, i) = orbit.multipliers[j];
            (r - target).hypot(i)
        };
        let critical_index = (0..orbit.multipliers.len())
            .filter(|&j| j != orbit.neutral_index)
            .min_by(|&i, &j| distance(i).total_cmp(&distance(j)))
            .unwrap();
        let unstable_complement = orbit
            .multipliers
            .iter()
            .enumerate()
            .filter(|(j, &(r, i))| {
                *j != orbit.neutral_index && *j != critical_index && r.hypot(i) > 1.
            })
            .count();
        let scale = orbit.monodromy.iter().map(|r| norm(r)).fold(1., f64::max);
        let resolution = (32. * orbit.neutral_error.max(orbit.neutral_flow_error))
            .max(128. * f64::EPSILON * scale)
            .max(8. * tol);
        if !resolution.is_finite() {
            return Err(Error::new("nonfinite Floquet resolution estimate"));
        }
        Ok(Self {
            parameter,
            period: orbit.period,
            state: orbit.state.clone(),
            residual: orbit.residual,
            phase_residual: orbit.phase_residual,
            multipliers: orbit.multipliers.clone(),
            neutral_index: orbit.neutral_index,
            critical_index,
            neutral_error: orbit.neutral_error,
            neutral_flow_error: orbit.neutral_flow_error,
            resolution,
            unstable_complement,
            stability: orbit.stability,
        })
    }

    fn multiplier(&self) -> f64 {
        self.multipliers[self.critical_index].0
    }

    fn isolated(&self, target: f64) -> Result<(), Error> {
        let (r, i) = self.multipliers[self.critical_index];
        let distance = (r - target).hypot(i);
        if self.resolution >= 1e-3 || distance >= 0.3 || i.abs() > 1e-9 {
            return Err(Error::new(
                "a real critical multiplier and the autonomous phase mode are not resolved",
            ));
        }
        let exclusion = (2. * distance).max(1e-3).max(8. * self.resolution);
        for (j, &(x, y)) in self.multipliers.iter().enumerate() {
            if j != self.neutral_index
                && j != self.critical_index
                && (x.hypot(y) - 1.).abs() <= exclusion
            {
                return Err(Error::new("another transverse multiplier is too near the unit circle to isolate the critical mode"));
            }
        }
        Ok(())
    }
}

#[derive(Debug)]
pub struct DaughterProbe {
    pub amplitude: f64,
    pub point: Evidence,
    pub separation: f64,
    pub minimum_separation: f64,
    /// (p_daughter - p_supplied)/AÂ² in the chosen coordinates.
    pub parameter_ratio: f64,
    /// ln(mu_daughter)/(4 * parent slope * parameter shift) when resolved.
    pub multiplier_ratio: Option<f64>,
}

#[derive(Debug)]
pub struct GridEvidence {
    pub daughter_steps: usize,
    /// Center, outer left/right and inner left/right samples, in that order.
    pub parent: Vec<Evidence>,
    /// Smallest normalized distance back to the parent section state at T/k
    /// for k = 2 through 8. This only tests low-order repeated traversals.
    pub shortest_return_ratio: Option<f64>,
    /// Additional (divisor, normalized distance) pairs at prime divisors
    /// above 8 and up to one eighth of the parent step count.
    pub higher_returns: Vec<(usize, f64)>,
    pub crossing_slopes: Option<[f64; 2]>,
    pub daughters: Vec<DaughterProbe>,
}

impl GridEvidence {
    fn new(daughter_steps: usize) -> Self {
        Self {
            daughter_steps,
            parent: vec![],
            shortest_return_ratio: None,
            higher_returns: vec![],
            crossing_slopes: None,
            daughters: vec![],
        }
    }
}

#[derive(Debug)]
pub struct Verification {
    pub parent_parameter: f64,
    pub grids: [GridEvidence; 2],
    pub center_margin: Option<f64>,
    pub minimum_shift: Option<f64>,
    /// Largest Euclidean state disagreement at common normalized times,
    /// in descending order of the requested amplitudes.
    pub waveform_errors: Vec<f64>,
    pub family: Option<&'static str>,
    pub stage: &'static str,
    pub termination: &'static str,
    pub message: Option<String>,
    pub work_units: u64,
    /// Only the outer fine-grid orbit after every test has passed.
    pub result: Option<DoubledOrbit>,
}

fn distance(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).fold(0.0_f64, |d, (x, y)| d.hypot(x - y))
}

struct Problem<'a> {
    parameter: &'a str,
    origin: f64,
    radius: f64,
    amplitude: f64,
    options: ShootingOptions,
}

impl Problem<'_> {
    fn parent(
        &self,
        exp: &mut Experiment,
        seed: &[f64],
        period: f64,
        grid: &mut GridEvidence,
        work: &mut Work<'_>,
    ) -> Result<Flip, Error> {
        let options = ShootingOptions {
            steps: grid.daughter_steps / 2,
            ..self.options
        };
        exp.set_parameter(self.parameter, self.origin)?;
        let center = shoot_with_work(exp, seed, period, options, work)?;
        grid.parent
            .push(Evidence::new(&center, self.origin, -1., options.tolerance)?);
        grid.parent[0].isolated(-1.)?;
        let flip = Flip::new(exp, &center, options, work)?;
        let excursion = center
            .samples
            .iter()
            .map(|s| distance(s, &center.state))
            .fold(0., f64::max);
        if !excursion.is_finite() || excursion <= 64. * options.tolerance {
            return Err(Error::new("parent excursion is unresolved"));
        }
        // In particular a triple traversal can retain a simple minus-one
        // multiplier. Integrate to the exact fractions even on indivisible grids.
        let mut return_ratio = |k: usize| -> Result<f64, Error> {
            let segment = integrate(
                exp,
                &center.state,
                center.period / k as f64,
                options.steps.div_ceil(k).max(32),
                false,
                work,
            )?;
            let ratio = distance(&segment.end, &center.state) / excursion;
            if !ratio.is_finite() {
                return Err(Error::new("nonfinite parent return distance"));
            }
            Ok(ratio)
        };
        let mut ratio = f64::INFINITY;
        for k in 2..=8 {
            ratio = ratio.min(return_ratio(k)?);
        }
        grid.shortest_return_ratio = Some(ratio);
        // Any higher repeated traversal has a prime divisor. Test all primes
        // whose putative subperiod spans at least eight parent grid steps.
        for k in 9..=options.steps / 8 {
            if (2..)
                .take_while(|d| d * d <= k)
                .any(|d| k.is_multiple_of(d))
            {
                continue;
            }
            let r = return_ratio(k)?;
            grid.higher_returns.push((k, r));
            ratio = ratio.min(r);
        }
        if ratio <= 1e-4 || ratio * excursion <= 64. * options.tolerance {
            return Err(Error::new(
                "possible repeated traversal of the supplied parent period",
            ));
        }

        // All side samples use the same section through the corrected parent.
        let system = System {
            phase: &flip.phase,
            options,
            period_scale: center.period,
            plane: None,
        };
        let mut z = center.state.clone();
        z.push(center.period);
        let mut slopes = [0.; 2];
        for (index, h) in [self.radius, self.radius / 2.].into_iter().enumerate() {
            for p in [self.origin - h, self.origin + h] {
                exp.set_parameter(self.parameter, p)?;
                let (state, flow, it) = system.correct(&mut Field::Fixed(exp), z.clone(), work)?;
                let sample = report(exp, &flip.phase, &state, flow, it, options.tolerance, work)?;
                grid.parent
                    .push(Evidence::new(&sample, p, -1., options.tolerance)?);
                let point = grid.parent.last().unwrap();
                point.isolated(-1.)?;
                if point.unstable_complement != grid.parent[0].unstable_complement
                    || distance(&point.state, &center.state) > excursion / 4.
                    || (point.period / center.period - 1.).abs() > 0.1
                {
                    return Err(Error::new(
                        "the parent probes left the local family, try a smaller parameter radius",
                    ));
                }
            }
            let left = &grid.parent[1 + 2 * index];
            let right = &grid.parent[2 + 2 * index];
            let slope =
                (right.multiplier() - left.multiplier()) / (right.parameter - left.parameter);
            if !slope.is_finite() {
                return Err(Error::new(
                    "nonfinite multiplier slope at the proposed flip",
                ));
            }
            slopes[index] = slope;
        }
        grid.crossing_slopes = Some(slopes);
        Ok(flip)
    }

    fn crossing(&self, output: &mut Verification) -> Result<(), Error> {
        let [coarse, fine] = &output.grids;
        let c = &coarse.parent[0];
        let f = &fine.parent[0];
        let mesh_change = (c.multiplier() - f.multiplier()).abs();
        // RK4 typically reduces the leading error sixteenfold on doubling.
        // Allow one quarter of the observed change, plus the fine-grid floor.
        let center_margin = f.resolution + 0.25 * mesh_change;
        output.center_margin = Some(center_margin);
        if (f.multiplier() + 1.).abs() > center_margin {
            return Err(Error::new(
                "supplied parent is offset from minus one beyond the two-grid resolution",
            ));
        }
        let mut scale = mesh_change.max(c.resolution).max(f.resolution);
        for (a, b) in coarse.parent.iter().zip(&fine.parent) {
            if a.unstable_complement != b.unstable_complement
                || (a.period / b.period - 1.).abs() > 1e-3
                || distance(&a.state, &b.state) > 0.05 * self.amplitude
            {
                return Err(Error::new("parent orbits disagree under grid refinement"));
            }
            scale = scale
                .max(a.resolution)
                .max(b.resolution)
                .max((a.multiplier() - b.multiplier()).abs());
        }
        let reference = fine.crossing_slopes.unwrap()[1];
        for grid in &output.grids {
            for pair in grid.parent[1..].chunks_exact(2) {
                let left = pair[0].multiplier() + 1.;
                let right = pair[1].multiplier() + 1.;
                if left.abs().min(right.abs()) <= 4. * scale || left.signum() == right.signum() {
                    return Err(Error::new("the isolated real parent mode does not straddle minus one at both parameter radii"));
                }
            }
            for slope in grid.crossing_slopes.unwrap() {
                if reference == 0. || (slope / reference - 1.).abs() > 0.125 {
                    return Err(Error::new(
                        "the parent multiplier slope changes under radius or grid refinement",
                    ));
                }
            }
        }
        // The constrained return residual in the flip direction changes by
        // about 2*A*slope*dp. Resolve even the innermost displacement A/4.
        let shift = 8.
            * (scale.max(2. * self.options.tolerance / self.amplitude) / reference.abs())
                .max(128. * f64::EPSILON * (1. + self.origin.abs()));
        if !shift.is_finite() || shift >= self.radius {
            return Err(Error::new(
                "the verification radius cannot resolve the daughter parameter shift",
            ));
        }
        output.minimum_shift = Some(shift);
        Ok(())
    }

    fn probe(
        &self,
        exp: &mut Experiment,
        flip: &Flip,
        grid: &mut GridEvidence,
        amplitude: f64,
        work: &mut Work<'_>,
    ) -> Result<DoubledOrbit, Error> {
        let options = ShootingOptions {
            steps: grid.daughter_steps,
            ..self.options
        };
        let d = flip.daughter(exp, self.parameter, self.origin, amplitude, options, work)?;
        let ratio = (d.parameter - self.origin) / amplitude.powi(2);
        let half = options.steps / 2;
        let minimum = d.orbit.samples[..half]
            .iter()
            .zip(&d.orbit.samples[half..])
            .map(|(x, y)| distance(x, y))
            .fold(f64::INFINITY, f64::min);
        if !ratio.is_finite() || !minimum.is_finite() || !d.separation.is_finite() {
            return Err(Error::new("nonfinite daughter displacement"));
        }
        grid.daughters.push(DaughterProbe {
            amplitude,
            point: Evidence::new(&d.orbit, d.parameter, 1., options.tolerance)?,
            separation: d.separation,
            minimum_separation: minimum,
            parameter_ratio: ratio,
            multiplier_ratio: None,
        });
        Ok(d)
    }

    fn daughters(
        &self,
        exp: &mut Experiment,
        coarse: &Flip,
        fine: &Flip,
        output: &mut Verification,
        work: &mut Work<'_>,
    ) -> Result<DoubledOrbit, Error> {
        let mut outer = None;
        for amplitude in [self.amplitude, self.amplitude / 2., self.amplitude / 4.] {
            let [first, second] = &mut output.grids;
            let a = self.probe(exp, coarse, first, amplitude, work)?;
            let b = self.probe(exp, fine, second, amplitude, work)?;
            let error = a
                .orbit
                .samples
                .iter()
                .zip(b.orbit.samples.iter().step_by(2))
                .map(|(x, y)| distance(x, y))
                .fold(0., f64::max);
            if !error.is_finite() {
                return Err(Error::new("nonfinite common-grid daughter distance"));
            }
            output.waveform_errors.push(error);
            let minimum = first
                .daughters
                .last()
                .unwrap()
                .minimum_separation
                .min(second.daughters.last().unwrap().minimum_separation);
            if error.max(64. * self.options.tolerance) >= minimum / 8.
                || (a.orbit.period / b.orbit.period - 1.).abs() > 1e-3
            {
                return Err(Error::new(
                    "the daughter waveform is unresolved at opposite phases on the two grids",
                ));
            }
            if outer.is_none() {
                outer = Some(b);
            }
        }
        Ok(outer.unwrap())
    }

    fn scaling(&self, output: &Verification) -> Result<f64, Error> {
        let reference = output.grids[1].daughters[2].parameter_ratio;
        let floor = output.minimum_shift.unwrap();
        for grid in &output.grids {
            for d in &grid.daughters {
                let shift = (d.point.parameter - self.origin).abs();
                if shift <= floor {
                    return Err(Error::new(
                        "a daughter parameter shift is below the grid or correction resolution",
                    ));
                }
                if shift > self.radius {
                    return Err(Error::new(
                        "a daughter left the tested parameter radius, try a smaller amplitude",
                    ));
                }
                if reference == 0. || (d.parameter_ratio / reference - 1.).abs() > 0.125 {
                    return Err(Error::new("the parameter shift is not consistently quadratic across amplitudes and grids"));
                }
            }
        }
        Ok(reference)
    }

    fn stability(&self, output: &mut Verification, work: &Work<'_>) -> Result<(), Error> {
        for grid in &mut output.grids {
            let slope = grid.crossing_slopes.unwrap()[1];
            for d in &mut grid.daughters {
                let point = &d.point;
                point.isolated(1.)?;
                let mu = point.multiplier();
                if point.stability == "unresolved"
                    || (mu - 1.).abs() <= point.resolution.max(1e-6)
                    || point.unstable_complement != grid.parent[0].unstable_complement
                {
                    return Err(Error::new(
                        "the daughter critical multiplier or complementary spectrum is unresolved",
                    ));
                }
                // A generic flip predicts log(mu_2) = 4*slope*(p-p*) + o(p-p*).
                let measured = mu.ln() / (4. * slope * (point.parameter - self.origin));
                if !measured.is_finite() {
                    return Err(Error::new("nonfinite daughter multiplier ratio"));
                }
                d.multiplier_ratio = Some(measured);
                if (measured - 1.).abs() > 0.25 {
                    return Err(Error::new(
                        "the daughter multiplier is inconsistent with a generic flip",
                    ));
                }
            }
        }
        work.check()?;
        // The signed logarithmic change must also be stable under grid refinement.
        for (c, f) in output.grids[0]
            .daughters
            .iter()
            .zip(&output.grids[1].daughters)
        {
            if (c.point.multiplier().ln() / f.point.multiplier().ln() - 1.).abs() > 0.125 {
                return Err(Error::new(
                    "the critical daughter multiplier changes under grid refinement",
                ));
            }
        }
        Ok(())
    }

    fn run(
        &self,
        exp: &mut Experiment,
        seed: &[f64],
        period: f64,
        output: &mut Verification,
        work: &mut Work<'_>,
    ) -> Result<DoubledOrbit, Error> {
        let mut coarse = self.parent(exp, seed, period, &mut output.grids[0], work)?;
        let fine = self.parent(exp, seed, period, &mut output.grids[1], work)?;
        output.stage = "crossing";
        self.crossing(output)?;
        let alignment = dot(&coarse.mode, &fine.mode);
        if !alignment.is_finite() || alignment.abs() < 0.99 {
            return Err(Error::new(
                "the flip directions disagree under grid refinement",
            ));
        }
        if alignment < 0. {
            for x in &mut coarse.mode {
                *x = -*x;
            }
        }

        output.stage = "daughter";
        let outer = self.daughters(exp, &coarse, &fine, output, work)?;
        output.stage = "scaling";
        let reference = self.scaling(output)?;
        output.stage = "stability";
        self.stability(output, work)?;
        output.stage = "verified";
        output.family = Some(
            if output.grids[1].crossing_slopes.unwrap()[1] * reference < 0. {
                "supercritical_like"
            } else {
                "subcritical_like"
            },
        );
        Ok(outer)
    }
}

/// Check an already localized flip on two grids, using one shared work budget.
/// The input experiment is immutable. No daughter orbit is returned on an
/// unresolved, cancelled or budget-limited verification.
pub fn switch_verified(
    exp: &Experiment,
    seed: &[f64],
    period: f64,
    parameter: &str,
    amplitude: f64,
    settings: VerificationOptions,
    cancel: &AtomicBool,
) -> Result<Verification, Error> {
    let VerificationOptions {
        shooting: options,
        radius,
    } = settings;
    let index = exp
        .model()
        .parameters()
        .iter()
        .position(|p| p.eq_ignore_ascii_case(parameter))
        .ok_or_else(|| Error::new("unknown period-doubling parameter"))?;
    let origin = exp.parameter_values()[index];
    if !amplitude.is_finite()
        || !amplitude.powi(2).is_finite()
        || amplitude <= 256. * options.tolerance
        || !(128..=8192).contains(&options.steps)
        || !options.steps.is_multiple_of(4)
        || !(1e-14..=1e-3).contains(&options.tolerance)
        || !(1..=24).contains(&options.max_iterations)
        || period <= 0.
        || !period.is_finite()
    {
        return Err(Error::new("verified doubling requires a positive period, amplitude above 256 times tolerance, 128..8192 steps divisible by four, tolerance 1e-14..1e-3 and 1..24 iterations"));
    }
    let offsets = [
        origin - radius,
        origin - radius / 2.,
        origin,
        origin + radius / 2.,
        origin + radius,
    ];
    if offsets.iter().any(|x| !x.is_finite()) || offsets.windows(2).any(|s| s[0] >= s[1]) {
        return Err(Error::new(
            "verification needs a finite positive parameter radius with distinct half steps",
        ));
    }
    let problem = Problem {
        parameter,
        origin,
        radius,
        amplitude,
        options,
    };
    let mut work = Work::new(cancel);
    let mut output = Verification {
        parent_parameter: origin,
        grids: [
            GridEvidence::new(options.steps / 2),
            GridEvidence::new(options.steps),
        ],
        center_margin: None,
        minimum_shift: None,
        waveform_errors: vec![],
        family: None,
        stage: "parent",
        termination: "unresolved",
        message: None,
        work_units: 0,
        result: None,
    };
    match problem.run(&mut exp.clone(), seed, period, &mut output, &mut work) {
        Ok(daughter) => {
            output.result = Some(daughter);
            output.termination = "completed";
        }
        Err(err) => {
            let message = if cancel.load(Ordering::Acquire) {
                output.termination = "cancelled";
                "period-doubling verification cancelled".to_owned()
            } else if work.check().is_err() {
                output.termination = "work_limit";
                "period-doubling verification exhausted the shared analysis work budget".to_owned()
            } else {
                err.to_string()
            };
            output.message = Some(message);
        }
    }
    output.work_units = work.units();
    Ok(output)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Model;
    use std::sync::Arc;

    #[test]
    fn one_budget_for_all_parent_and_daughter_corrections() {
        let mut model = Model::parse(include_str!(
            "../../../../../../../tools/wasm_probe/fixtures/period_doubling.ode"
        ))
        .unwrap();
        // Reach the normal cap during the daughter probes without running
        // a long integration or changing the production work allowance.
        model.instructions_per_rhs *= 6;
        let mut exp = Experiment::new(Arc::new(model));
        exp.set_parameter("a", 0.16).unwrap();
        let checked = switch_verified(
            &exp,
            &[0.4, 0., 0., 0.],
            std::f64::consts::TAU,
            "a",
            0.05,
            VerificationOptions {
                shooting: ShootingOptions {
                    steps: 512,
                    tolerance: 1e-10,
                    ..Default::default()
                },
                radius: 0.01,
            },
            &AtomicBool::new(false),
        )
        .unwrap();
        assert_eq!(checked.termination, "work_limit");
        assert_eq!(checked.work_units, crate::simulation::MAX_INSTRUCTIONS);
        assert_eq!(checked.stage, "daughter");
        assert!(!checked.grids[0].daughters.is_empty());
        assert!(checked.result.is_none() && checked.family.is_none());
        assert_eq!(exp.parameter_values()[0], 0.16);
    }
}
