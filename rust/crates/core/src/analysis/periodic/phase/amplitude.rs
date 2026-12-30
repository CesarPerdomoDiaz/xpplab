//! Planar Floquet coordinates and bounded isochrons of attracting cycles.
use super::{dot, integrate, magnitude, Error, Experiment, Response, Work};
use std::sync::atomic::{AtomicBool, Ordering};

pub struct Chart {
    pub exponent: f64,
    /// Transverse covector, normalized to unit norm at phase zero.
    pub gradient: Vec<Vec<f64>>,
    /// Periodic right Floquet function, biorthogonal to the phase gradient.
    pub direction: Vec<Vec<f64>>,
    pub boundary_error: f64,
}
fn mesh(r: &Response) -> Result<usize, Error> {
    let o = &r.orbit;
    if o.state.len() != 2
        || !(33..=8193).contains(&o.samples.len())
        || o.times.len() != o.samples.len()
        || r.adjoint.len() != o.samples.len()
        || o.samples
            .iter()
            .chain(&r.adjoint)
            .any(|v| v.len() != 2 || v.iter().any(|a| !a.is_finite()))
        || !o.period.is_finite()
        || o.period <= 0.
    {
        return Err(Error::new("invalid planar response mesh"));
    }
    Ok(o.samples.len() - 1)
}
pub fn chart(exp: &Experiment, r: &Response, cancel: &AtomicBool) -> Result<Chart, Error> {
    let o = &r.orbit;
    if o.state.len() != 2 || o.stability != "stable" {
        return Err(Error::new(
            "amplitude coordinates require a planar attracting orbit",
        ));
    }
    let n = mesh(r)?;
    let dt = o.period / n as f64;
    let exponent = o.divergence_integral / o.period;
    if !exponent.is_finite() || exponent * o.period >= -1e-5 {
        return Err(Error::new("unresolved transverse Floquet decay"));
    }
    let mut work = Work::new(cancel);
    let mut divergence = 0.;
    let mut gradient = Vec::with_capacity(n + 1);
    let mut direction = Vec::with_capacity(n + 1);
    let speed = magnitude(&exp.rhs(0., &o.state)?);
    for (i, (x, z)) in o.samples.iter().zip(&r.adjoint).enumerate() {
        work.charge(exp, 1)?;
        let f = exp.rhs(0., x)?;
        // For a planar field, J^T R f + R Df f = tr(Df) R f
        // with R the clockwise quarter-turn. Transport the normal using
        // the accumulated divergence, avoiding inverse tangent products.
        let a = (exponent * o.times[i] - divergence).exp() / speed;
        let k = vec![a * f[1], -a * f[0]];
        let det = k[0] * z[1] - k[1] * z[0];
        if !det.is_finite()
            || det.abs() < 1e-10 * magnitude(&k) * magnitude(z)
            || det == 0.
            || (dot(z, &f) - 1.).abs() > 1e-3
        {
            return Err(Error::new("planar phase/amplitude frame ill-conditioned"));
        }
        direction.push(vec![z[1] / det, -z[0] / det]);
        gradient.push(k);
        if i < n {
            divergence += integrate(exp, x, dt, 1, true, &mut work)?.divergence;
        }
    }
    let boundary_error = magnitude(&[
        gradient[n][0] - gradient[0][0],
        gradient[n][1] - gradient[0][1],
    ]);
    if !boundary_error.is_finite() || boundary_error > 1e-3 {
        return Err(Error::new(
            "Floquet function failed periodic boundary check",
        ));
    }
    Ok(Chart {
        exponent,
        gradient,
        direction,
        boundary_error,
    })
}

fn at(rows: &[Vec<f64>], phase: f64) -> [f64; 2] {
    let n = rows.len() - 1;
    let u = phase.rem_euclid(1.) * n as f64;
    let index = u.floor() as usize % n;
    let s = u - u.floor();
    std::array::from_fn(|j| {
        let p = rows[index][j];
        let q = rows[(index + 1) % n][j];
        let m = (q - rows[(index + n - 1) % n][j]) * 0.5;
        let v = (rows[(index + 2) % n][j] - p) * 0.5;
        p + s * (m + s * (3. * (q - p) - 2. * m - v + s * (m + v - 2. * (q - p))))
    })
}
pub struct Prediction {
    pub elapsed: Vec<f64>,
    pub phase_only: Vec<Vec<f64>>,
    pub phase_amplitude: Vec<Vec<f64>>,
    pub phase_shift: f64,
    pub initial_amplitude: f64,
}
impl Chart {
    /// First-order unforced recovery after a state displacement at a known
    /// mesh phase. The phase-only and phase-amplitude predictions use the
    /// same native phase covector and periodic interpolant.
    pub fn recovery(
        &self,
        r: &Response,
        index: usize,
        delta: [f64; 2],
        elapsed: &[f64],
    ) -> Result<Prediction, Error> {
        let o = &r.orbit;
        let n = mesh(r)?;
        if self
            .gradient
            .iter()
            .chain(&self.direction)
            .any(|p| p.len() != 2)
            || self.gradient.len() != n + 1
            || self.direction.len() != n + 1
            || index >= n
            || delta.iter().any(|v| !v.is_finite())
            || elapsed.is_empty()
            || elapsed.len() > 16384
            || elapsed.iter().any(|t| !t.is_finite() || *t < 0.)
            || elapsed.windows(2).any(|p| p[1] <= p[0])
        {
            return Err(Error::new(
                "invalid phase-amplitude recovery schedule, phase or displacement",
            ));
        }
        let phase_shift = dot(&r.adjoint[index], &delta);
        let initial_amplitude = dot(&self.gradient[index], &delta);
        let mut phase_only = Vec::new();
        let mut phase_amplitude = Vec::new();
        for &t in elapsed {
            // Reduce elapsed time before adding the mesh phase. A large whole
            // number of periods can otherwise round away the initial phase.
            let phase = o.times[index] / o.period
                + (phase_shift % o.period) / o.period
                + (t % o.period) / o.period;
            if !phase.is_finite() {
                return Err(Error::new("unrepresentable recovery phase"));
            }
            let x = at(&o.samples, phase);
            let v = at(&self.direction, phase);
            let rho = initial_amplitude * (self.exponent * t).exp();
            let state = vec![x[0] + rho * v[0], x[1] + rho * v[1]];
            if !state.iter().all(|v| v.is_finite()) {
                return Err(Error::new("unrepresentable phase-amplitude prediction"));
            }
            phase_only.push(x.to_vec());
            phase_amplitude.push(state);
        }
        Ok(Prediction {
            elapsed: elapsed.to_vec(),
            phase_only,
            phase_amplitude,
            phase_shift,
            initial_amplitude,
        })
    }
}
pub struct Point {
    pub offset: f64,
    pub state: Vec<f64>,
    pub return_distance: f64,
    pub phase_residual: f64,
}
pub struct Curve {
    pub phase: f64,
    pub points: Vec<Point>,
    pub termination: &'static str,
    pub message: Option<String>,
}
pub struct TraceOptions {
    pub phases: usize,
    pub steps: usize,
    pub reach: f64,
    pub periods: usize,
}
/// Continue each isochron in the signed projection onto its local tangent.
/// Correct the perpendicular displacement until the point returns to the
/// target phase after the prescribed number of periods. A separate period
/// checks attraction and exposes unresolved, outside-basin and folded traces.
pub fn isochrons(
    exp: &Experiment,
    r: &Response,
    c: &Chart,
    opt: TraceOptions,
    cancel: &AtomicBool,
) -> Result<Vec<Curve>, Error> {
    let o = &r.orbit;
    let n = mesh(r)?;
    if c.direction.iter().any(|p| p.len() != 2)
        || c.direction.len() != n + 1
        || !(1..=64).contains(&opt.phases)
        || !n.is_multiple_of(opt.phases)
        || !(1..=32).contains(&opt.steps)
        || !(1..=12).contains(&opt.periods)
        || !opt.reach.is_finite()
        || opt.reach <= 0.
    {
        return Err(Error::new("isochrons need 1..64 mesh-dividing phases, 1..32 steps, finite positive reach and 1..12 return periods"));
    }
    let mut work = Work::new(cancel);
    let mut curves = Vec::new();
    let extent = o
        .samples
        .iter()
        .map(|x| (x[0] - o.state[0]).hypot(x[1] - o.state[1]))
        .fold(0., f64::max);
    for j in 0..opt.phases {
        let i = j * n / opt.phases;
        let base = &o.samples[i];
        let z = &r.adjoint[i];
        let len = magnitude(&c.direction[i]);
        let dir = [c.direction[i][0] / len, c.direction[i][1] / len];
        let normal = [z[0] / magnitude(z), z[1] / magnitude(z)];
        for sign in [-1., 1.] {
            let mut curve = Curve {
                phase: o.times[i] / o.period,
                points: vec![Point {
                    offset: 0.,
                    state: base.clone(),
                    return_distance: 0.,
                    phase_residual: 0.,
                }],
                termination: "completed",
                message: None,
            };
            let mut v = 0.;
            let trace = (|| -> Result<(), Error> {
                for k in 1..=opt.steps {
                    let u = sign * opt.reach * (k as f64 / opt.steps as f64);
                    let mut accepted = None;
                    for _ in 0..10 {
                        let state = (0..2)
                            .map(|d| base[d] + u * dir[d] + v * normal[d])
                            .collect::<Vec<_>>();
                        if state
                            .iter()
                            .any(|x| !x.is_finite() || x.abs() > exp.model().settings().bound)
                        {
                            return Err(Error::new("isochron reached the source bound"));
                        }
                        let flow = integrate(
                            exp,
                            &state,
                            o.period * opt.periods as f64,
                            n * opt.periods,
                            true,
                            &mut work,
                        )?;
                        let gap = [flow.end[0] - base[0], flow.end[1] - base[1]];
                        let g = dot(&gap, z);
                        if g.abs() < 1e-9 * (1. + o.period) {
                            let end = integrate(exp, &flow.end, o.period, n, false, &mut work)?.end;
                            let gap2 = [end[0] - base[0], end[1] - base[1]];
                            let distance = magnitude(&gap2);
                            let error = dot(&gap2, z).abs();
                            if distance > 0.005 * extent || error > 1e-5 * (1. + o.period) {
                                return Err(Error::new(
                                    "isochron finite-time return failed phase or attraction check",
                                ));
                            }
                            accepted = Some(Point {
                                offset: u,
                                state,
                                return_distance: distance,
                                phase_residual: error,
                            });
                            break;
                        }
                        let slope = z[0] * dot(&normal, &flow.matrix[0])
                            + z[1] * dot(&normal, &flow.matrix[1]);
                        let step = g / slope;
                        if !step.is_finite()
                            || slope.abs() < 1e-6 * magnitude(z)
                            || step.abs() > 2. * opt.reach
                        {
                            return Err(Error::new(
                                "isochron projection folded or left correction neighborhood",
                            ));
                        }
                        v -= step;
                    }
                    curve.points.push(
                        accepted.ok_or_else(|| Error::new("isochron corrector iteration limit"))?,
                    );
                }
                Ok(())
            })();
            if let Err(e) = trace {
                curve.termination = if cancel.load(Ordering::Relaxed) {
                    "cancelled"
                } else if e.message.contains("budget") {
                    "work_limit"
                } else {
                    "correction_failure"
                };
                curve.message = Some(e.to_string());
            }
            let exhausted = matches!(curve.termination, "cancelled" | "work_limit");
            curves.push(curve);
            if exhausted {
                return Ok(curves);
            }
        }
    }
    Ok(curves)
}
