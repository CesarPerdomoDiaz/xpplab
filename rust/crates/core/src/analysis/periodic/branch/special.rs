//! Localize isolated sign changes on a corrected Poincaré family using a fixed
//! chord as an arclength coordinate. Repeat the localization on a doubled grid.
use super::{
    tangent, Error, Experiment, Field, PeriodicBranch, PeriodicPoint, Phase, ShootingOptions,
    System, Work,
};
use crate::analysis::periodic::{fixed_matrix, magnitude, offset, spectrum};
use std::sync::atomic::AtomicBool;

#[derive(Debug)]
pub struct Localized {
    pub parameter: f64,
    pub period: f64,
    pub state: Vec<f64>,
    pub multipliers: Vec<(f64, f64)>,
    pub test_value: f64,
    pub residual: f64,
    pub phase_residual: f64,
    pub arclength_width: f64,
    pub slope: f64,
}
#[derive(Debug)]
pub struct SpecialPoint {
    pub kind: &'static str,
    pub bracket: (usize, usize),
    pub status: &'static str,
    pub message: Option<String>,
    pub coarse: Option<Localized>,
    pub refined: Option<Localized>,
    pub parameter_mesh_shift: Option<f64>,
}
#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Fold,
    Flip,
    Torus,
}
#[derive(Clone, Copy)]
struct Test {
    kind: Kind,
    slot: usize,
    count: usize,
}
impl Test {
    fn name(self) -> &'static str {
        match self.kind {
            Kind::Fold => "fold",
            Kind::Flip => "period_doubling",
            Kind::Torus => "torus",
        }
    }
    fn modes(self, modes: &[(f64, f64)]) -> Vec<(f64, f64)> {
        let mut found: Vec<_> = modes
            .iter()
            .copied()
            .filter(|&(r, i)| {
                if self.kind == Kind::Flip {
                    r < 0. && i.abs() <= 1e-8 * (1. + r.abs())
                } else {
                    i > 1e-5 * (1. + r.abs())
                }
            })
            .collect();
        if self.kind == Kind::Flip {
            found.sort_by(|x, y| x.0.total_cmp(&y.0));
        } else {
            found.sort_by(|x, y| x.1.atan2(x.0).total_cmp(&y.1.atan2(y.0)));
        }
        found
    }
    fn spectral(self, modes: &[(f64, f64)]) -> Result<f64, Error> {
        let group = self.modes(modes);
        if group.len() != self.count || self.slot >= group.len() {
            return Err(Error::new(
                "spectral crossing changed its real/complex mode count",
            ));
        }
        let v = group[self.slot];
        if group.iter().enumerate().any(|(i, &w)| {
            i != self.slot && (v.0 - w.0).hypot(v.1 - w.1) <= 1e-4 * (1. + v.0.hypot(v.1))
        }) {
            return Err(Error::new("clustered periodic crossing is unresolved"));
        }
        Ok(if self.kind == Kind::Flip {
            v.0 + 1.
        } else {
            v.0.hypot(v.1) - 1.
        })
    }
}
fn coords(p: &PeriodicPoint) -> Vec<f64> {
    let mut z = p.state.clone();
    z.extend([p.period, p.parameter]);
    z
}

struct Window<'a> {
    phase: &'a Phase,
    a: Vec<f64>,
    delta: Vec<f64>,
    dir: Vec<f64>,
    length: f64,
    test: Test,
    options: ShootingOptions,
}
impl Window<'_> {
    fn at(&self, s: f64, field: &mut Field<'_>, work: &mut Work<'_>) -> Result<Localized, Error> {
        let n = self.phase.seed.len();
        let pred: Vec<_> = self
            .a
            .iter()
            .zip(&self.delta)
            .map(|(a, d)| a + s * d)
            .collect();
        let sys = System {
            phase: self.phase,
            options: self.options,
            period_scale: pred[n],
            plane: Some((&pred, &self.dir)),
        };
        let (z, flow, _) = sys.correct(field, pred.clone(), work)?;
        let delta: Vec<_> = z.iter().zip(&pred).map(|(x, p)| x - p).collect();
        if magnitude(&delta) > self.length {
            return Err(Error::new(
                "special-point corrector left its local arclength window",
            ));
        }
        let multipliers = spectrum(&flow.matrix)?;
        let test_value = if self.test.kind == Kind::Fold {
            tangent(sys.matrix(field, &z, fixed_matrix(self.phase, &flow), work)?)?[n + 1]
        } else {
            self.test.spectral(&multipliers)?
        };
        let residual = flow
            .end
            .iter()
            .zip(&z)
            .map(|(x, y)| (x - y).abs())
            .fold(0., f64::max);
        Ok(Localized {
            parameter: z[n + 1],
            period: z[n],
            state: z[..n].to_vec(),
            multipliers,
            test_value,
            residual,
            phase_residual: offset(&z[..n], &self.phase.seed, &self.phase.normal).abs(),
            arclength_width: self.length,
            slope: 0.,
        })
    }
    fn isolate(&self, field: &mut Field<'_>, work: &mut Work<'_>) -> Result<Localized, Error> {
        let mut a = self.at(0., field, work)?;
        let mut b = self.at(1., field, work)?;
        if a.test_value * b.test_value > 0. {
            return Err(Error::new("corrected points do not bracket this crossing"));
        }
        let slope = (b.test_value - a.test_value) / self.length;
        if !slope.is_finite() || slope.abs() < 1e-9 {
            return Err(Error::new("crossing slope is unresolved"));
        }
        let (mut lo, mut hi) = (0., 1.);
        for _ in 0..32 {
            let mid = 0.5 * (lo + hi);
            let r = self.at(mid, field, work)?;
            if a.test_value * r.test_value <= 0. {
                hi = mid;
                b = r;
            } else {
                lo = mid;
                a = r;
            }
            if (hi - lo) * self.length < 2e-7 * self.length.max(1.) {
                break;
            }
        }
        let fraction = if a.test_value == b.test_value {
            0.5
        } else {
            (a.test_value / (a.test_value - b.test_value)).clamp(0., 1.)
        };
        let mut found = self.at(lo + fraction * (hi - lo), field, work)?;
        found.arclength_width = (hi - lo) * self.length;
        found.slope = slope;
        if found.test_value.abs() > 1e-5 {
            return Err(Error::new(
                "localized spectral or tangent residual is unresolved",
            ));
        }
        if self.test.kind == Kind::Fold
            && found
                .multipliers
                .iter()
                .filter(|&&(r, i)| (r - 1.).hypot(i) < 0.01)
                .count()
                != 2
        {
            return Err(Error::new(
                "simple fold requires a second isolated unit multiplier",
            ));
        }
        Ok(found)
    }
}

pub(super) fn analyze(
    exp: &mut Experiment,
    parameter: &str,
    seed: &[f64],
    period: f64,
    options: ShootingOptions,
    branch: &mut PeriodicBranch,
    cancel: &AtomicBool,
) {
    let mut tests = Vec::new();
    for &(i, j) in &branch.fold_brackets {
        tests.push((
            (i, j),
            Test {
                kind: Kind::Fold,
                slot: 0,
                count: 0,
            },
        ));
    }
    for (i, p) in branch.points.windows(2).enumerate() {
        for kind in [Kind::Flip, Kind::Torus] {
            let mut probe = Test {
                kind,
                slot: 0,
                count: 0,
            };
            probe.count = probe.modes(&p[0].multipliers).len();
            for j in 0..probe.count {
                probe.slot = j;
                if let (Ok(a), Ok(b)) = (
                    probe.spectral(&p[0].multipliers),
                    probe.spectral(&p[1].multipliers),
                ) {
                    if (a < 0. && b >= 0.) || (a > 0. && b <= 0.) {
                        tests.push(((i, i + 1), probe));
                    }
                }
            }
        }
    }
    let mut work = Work::new(cancel);
    if tests.is_empty() {
        return;
    }
    let phase = match Phase::new(exp, seed, period, options, &mut work) {
        Ok(v) => v,
        Err(_) => return,
    };
    let mut field = Field::Varying(exp, parameter);
    for ((i, j), test) in tests {
        let mut item = SpecialPoint {
            kind: test.name(),
            bracket: (i, j),
            status: "unresolved",
            message: None,
            coarse: None,
            refined: None,
            parameter_mesh_shift: None,
        };
        let run = (|| -> Result<(), Error> {
            work.check()?;
            let a = coords(&branch.points[i]);
            let b = coords(&branch.points[j]);
            let delta: Vec<_> = b.iter().zip(&a).map(|(x, y)| x - y).collect();
            let length = magnitude(&delta);
            if !length.is_finite() || length == 0. {
                return Err(Error::new("zero or nonfinite special-point bracket"));
            }
            let dir = delta.iter().map(|x| x / length).collect();
            let mut window = Window {
                phase: &phase,
                a,
                delta,
                dir,
                length,
                test,
                options,
            };
            let coarse = window.isolate(&mut field, &mut work)?;
            let p = coarse.parameter;
            item.coarse = Some(coarse);
            window.options.steps = options.steps * 2;
            if window.options.steps > 8192 {
                return Err(Error::new("refined special-point mesh exceeds 8192 steps"));
            }
            let fine = window.isolate(&mut field, &mut work)?;
            let drift = (fine.parameter - p).abs();
            item.parameter_mesh_shift = Some(drift);
            let slope_ratio = fine.slope / item.coarse.as_ref().unwrap().slope;
            item.refined = Some(fine);
            if drift > 0.05 * length || !(0.5..=2.).contains(&slope_ratio) {
                return Err(Error::new("crossing did not persist under grid refinement"));
            }
            item.status = "localized";
            Ok(())
        })();
        if let Err(e) = run {
            item.message = Some(e.to_string());
        }
        branch.special_points.push(item);
    }
}
