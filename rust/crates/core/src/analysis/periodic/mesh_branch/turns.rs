//! Geometric reversals of the parameter along a discretized family.
//! This does not classify the full continuous orbit's Floquet spectrum.
use super::{
    AtomicBool, Branch, Error, Experiment, Family, HalfPeriodCheck, Lobatto, MeshCheck,
    MeshEquations, Method, Point, Shooting, Work,
};

pub struct LocalizedTurn {
    pub bracket: [usize; 2],
    pub kind: &'static str,
    pub point: Point,
    /// Distance between the final endpoints in the branch metric.
    pub width: f64,
    pub endpoint_slopes: [f64; 2],
    pub bisections: usize,
}

pub struct TurnReport {
    pub tolerance: f64,
    pub turns: Vec<LocalizedTurn>,
    /// Optional segment guard applied to the final corrected turns. If
    /// the last check failed, its turn is absent and the bracket unresolved.
    pub defect_checks: Vec<MeshCheck>,
    /// Opposite-node measurements, including a rejected final turn.
    pub half_period_checks: Vec<HalfPeriodCheck>,
    pub unresolved_bracket: Option<[usize; 2]>,
    pub message: Option<String>,
    /// Charged separately from continuation so the base branch remains reusable.
    pub work_units: u64,
}

struct Sample {
    z: Vec<f64>,
    slope: f64,
    residual: f64,
}

impl<M: MeshEquations> Family<'_, M> {
    pub(super) fn coordinates(&self, point: &Point) -> Result<Vec<f64>, Error> {
        if point.nodes.len() != self.segments
            || point
                .nodes
                .iter()
                .any(|row| row.len() != self.phase.seed.len())
        {
            return Err(Error::new("incompatible mesh turn bracket dimensions"));
        }
        let mut z: Vec<f64> = point.nodes.iter().flatten().copied().collect();
        z.extend([point.period, point.parameter]);
        if z.iter().any(|v| !v.is_finite()) {
            return Err(Error::new("nonfinite mesh turn bracket"));
        }
        if point.period <= 0. {
            return Err(Error::new("nonpositive periodic mesh period"));
        }
        Ok(z)
    }

    fn chord(&self, a: &[f64], b: &[f64]) -> Result<(Vec<f64>, f64), Error> {
        let mut dir: Vec<f64> = b.iter().zip(a).map(|(x, y)| x - y).collect();
        let width = self.length(&dir);
        if !width.is_finite() || width <= 64. * f64::EPSILON * self.length(a).max(1.) {
            return Err(Error::new("mesh turn bracket reached coordinate precision"));
        }
        for d in &mut dir {
            *d /= width;
        }
        Ok((dir, width))
    }

    fn sample(
        &self,
        exp: &mut Experiment,
        z: Vec<f64>,
        dir: &[f64],
        work: &mut Work<'_>,
    ) -> Result<Sample, Error> {
        let (residual, rows) = self.checked(exp, &z, work)?;
        let tangent = self.tangent(exp, &z, dir, rows, work)?;
        let alignment: f64 = tangent
            .iter()
            .zip(dir)
            .enumerate()
            .map(|(i, (x, y))| x * y * self.weight(i, dir.len()))
            .sum();
        if !alignment.is_finite() || alignment < 0.1 {
            return Err(Error::new(
                "mesh turn tangent is nearly orthogonal to its chord",
            ));
        }
        Ok(Sample {
            slope: tangent[z.len() - 1],
            z,
            residual,
        })
    }

    fn localize(
        &self,
        exp: &mut Experiment,
        pair: [&Point; 2],
        bracket: [usize; 2],
        tolerance: f64,
        work: &mut Work<'_>,
    ) -> Result<LocalizedTurn, Error> {
        let a = self.coordinates(pair[0])?;
        let b = self.coordinates(pair[1])?;
        let (dir, _) = self.chord(&a, &b)?;
        let mut left = self.sample(exp, a, &dir, work)?;
        let mut right = self.sample(exp, b, &dir, work)?;
        for (station, point) in [(&left, pair[0]), (&right, pair[1])] {
            let expected = point
                .tangent_parameter
                .ok_or_else(|| Error::new("missing mesh turn tangent"))?;
            if !expected.is_finite()
                || (expected - station.slope).abs() > f64::EPSILON.sqrt()
                || expected.signum() != station.slope.signum()
            {
                return Err(Error::new(
                    "mesh turn orientation differs from the original bracket",
                ));
            }
        }
        if left.slope * right.slope >= 0. {
            return Err(Error::new(
                "mesh endpoints do not bracket a parameter reversal",
            ));
        }
        let kind = if left.slope > 0. {
            "maximum"
        } else {
            "minimum"
        };
        // Recompute the local secant at every subdivision. Both the
        // correction plane and its trust radius shrink with the bracket.
        for bisections in 0..=48 {
            let (dir, width) = self.chord(&left.z, &right.z)?;
            let finish = width <= tolerance;
            let fraction = if finish {
                (left.slope / (left.slope - right.slope)).clamp(0., 1.)
            } else {
                0.5
            };
            let mut at = |s: f64| {
                let pred: Vec<f64> = left
                    .z
                    .iter()
                    .zip(&right.z)
                    .map(|(a, b)| a + s * (b - a))
                    .collect();
                let (z, _) = self.correct(exp, &pred, &dir, 0.5 * width, work)?;
                let progress = self.delta(&z, &left.z, &dir) / width;
                if !progress.is_finite() || (progress - s).abs() > 0.125 {
                    return Err(Error::new(
                        "mesh turn correction left its arclength section",
                    ));
                }
                self.sample(exp, z, &dir, work)
            };
            let mut mid = at(fraction)?;
            if finish && mid.slope.abs() <= 1e-5 {
                let slope_change = (right.slope - left.slope) / width;
                if !slope_change.is_finite() || slope_change.abs() < 1e-9 {
                    return Err(Error::new("localized mesh turn slope is unresolved"));
                }
                let n = self.phase.seed.len();
                let last = mid.z.len() - 2;
                let point = Point {
                    nodes: mid.z[..last].chunks_exact(n).map(|x| x.to_vec()).collect(),
                    period: mid.z[last],
                    parameter: mid.z[last + 1],
                    residual: mid.residual,
                    tangent_parameter: Some(mid.slope),
                };
                return Ok(LocalizedTurn {
                    bracket,
                    kind,
                    point,
                    width,
                    endpoint_slopes: [left.slope, right.slope],
                    bisections,
                });
            }
            if finish {
                // A loose width request may admit a poor interpolated zero.
                // Retain the tangent criterion and subdivide further where possible.
                if width <= 16. * self.settings.shooting.tolerance {
                    return Err(Error::new(
                        "localized mesh turn tangent residual is unresolved",
                    ));
                }
                mid = at(0.5)?;
            }
            if mid.slope == 0. || mid.slope.signum() == left.slope.signum() && left.slope != 0. {
                left = mid;
            } else {
                right = mid;
            }
        }
        Err(Error::new("mesh turn subdivision limit reached"))
    }
}

impl Branch {
    /// Resolve bracketed parameter extrema without modifying any stored point
    /// or the checkpoint. Tolerance is a chord width in the branch metric.
    /// Inspect unresolved_bracket even if the trace itself completed.
    pub fn localize_turns(&self, tolerance: f64, cancel: &AtomicBool) -> Result<TurnReport, Error> {
        let anchor = self
            .checkpoint
            .as_ref()
            .ok_or_else(|| Error::new("mesh turn localization needs an oriented branch"))?;
        if !tolerance.is_finite() || tolerance < 16. * anchor.settings.shooting.tolerance {
            return Err(Error::new(
                "mesh turn width must be finite and at least 16 times the Newton tolerance",
            ));
        }
        let mut work = Work::new(cancel);
        let mut exp = anchor.experiment.clone();
        let mut result = TurnReport {
            tolerance,
            turns: vec![],
            defect_checks: vec![],
            half_period_checks: vec![],
            unresolved_bracket: None,
            message: None,
            work_units: 0,
        };
        if self.fold_brackets.len() >= 128 {
            return Err(Error::new("too many mesh turn brackets"));
        }
        for &bracket @ [i, j] in &self.fold_brackets {
            if i >= j || j - i != 1 || j >= self.points.len() {
                return Err(Error::new("invalid mesh turn bracket indices"));
            }
            let pair = [&self.points[i], &self.points[j]];
            let turn = match anchor.method {
                Method::Multiple => anchor
                    .family(
                        Shooting {
                            grid: anchor.settings.shooting.steps / anchor.segments(),
                        },
                        1,
                    )
                    .localize(&mut exp, pair, bracket, tolerance, &mut work),
                _ => anchor
                    .family(Lobatto, 1)
                    .localize(&mut exp, pair, bracket, tolerance, &mut work),
            };
            let turn = turn.and_then(|found| {
                // A maximum of the defect can fall between two acceptable
                // endpoints. Use the same physical scales as the segment.
                if let Some(guard) = &self.defect_guard {
                    let z = anchor.family(Lobatto, 1).coordinates(&found.point)?;
                    exp.set_parameter(&anchor.parameter, found.point.parameter)?;
                    let check = guard.check(anchor, &exp, &z, &mut work)?;
                    result.defect_checks.push(check);
                    if !check.accepted {
                        return Err(Error::new(format!(
                            "corrected turn has scaled defect {:.6e} above the segment limit {:e} at {} intervals",
                            check.score(), guard.target, check.intervals
                        )));
                    }
                }
                if let Some(guard) = &self.half_period_guard {
                    let z = anchor.family(Lobatto, 1).coordinates(&found.point)?;
                    let check = guard.check(anchor, &z)?;
                    result.half_period_checks.push(check);
                    if !check.accepted {
                        let reason = check.refusal(guard.target, anchor.segments());
                        return Err(Error::new(format!("corrected turn has {reason}")));
                    }
                }
                Ok(found)
            });
            match turn {
                Ok(found) => result.turns.push(found),
                Err(err) => {
                    result.unresolved_bracket = Some(bracket);
                    result.message = Some(err.to_string());
                    break;
                }
            }
        }
        result.work_units = work.units();
        Ok(result)
    }
}
