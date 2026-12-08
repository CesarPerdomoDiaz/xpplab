//! Periodic Catmull–Rom phase drift. The exponent-aligned node arithmetic,
//! nearest-endpoint cubic and stationary-point classifier follow the C
//! qualification reference in engine/api/xppe_data.c.
use super::Error;
use std::sync::atomic::{AtomicBool, Ordering};

#[derive(Debug, Clone, Copy, PartialEq)]
struct Binary(f64, i32);

fn scale(mut x: f64, mut e: i32) -> f64 {
    if x == 0. {
        return x;
    }
    for _ in 0..2 {
        if e > 1023 {
            x *= f64::from_bits(2046 << 52);
            e -= 1023;
        } else if e < -1022 {
            x *= f64::from_bits(54 << 52);
            e += 969;
        }
    }
    x * f64::from_bits(((1023 + e.clamp(-1022, 1023)) as u64) << 52)
}
impl Binary {
    fn new(x: f64) -> Self {
        if x == 0. {
            return Self(0., 0);
        }
        let bits = x.to_bits();
        let exp = (bits >> 52 & 2047) as i32;
        if exp == 0 {
            let Self(f, e) = Self::new(x * 18014398509481984.);
            return Self(f, e - 54);
        }
        Self(
            f64::from_bits((bits & !(2047 << 52)) | (1022 << 52)),
            exp - 1022,
        )
    }
    fn value(self) -> f64 {
        scale(self.0, self.1)
    }
}
fn node(d: Binary, p: Binary, s: Binary, sample: f64) -> Binary {
    if s.0 == 0. || sample == 0. {
        return d;
    }
    let h = Binary::new(sample);
    let coupling = 1 + s.1 + h.1;
    let detuning = d.1 + p.1;
    let e = if d.0 == 0. {
        coupling
    } else {
        coupling.max(detuning)
    };
    let (a, b) = (scale(d.0, detuning - e), scale(s.0, coupling - e));
    let (u, v) = (a * p.0, b * h.0);
    let diff = u - v;
    let part = diff - u;
    let err = ((u - (diff - part)) - (v + part)) + (a.mul_add(p.0, -u) - b.mul_add(h.0, -v));
    let q = diff / p.0;
    let mut res = Binary::new(q + ((-q).mul_add(p.0, diff) + err) / p.0);
    if res.0 != 0. {
        res.1 += e - p.1;
    }
    res
}

struct Segment {
    ends: [[f64; 4]; 2], // coefficients from constant to cubic
    exponent: i32,
}
impl Segment {
    fn new(nodes: &[Binary], k: usize) -> Result<Self, Error> {
        let n = nodes.len();
        let v = [
            nodes[(k + n - 1) % n],
            nodes[k],
            nodes[(k + 1) % n],
            nodes[(k + 2) % n],
        ];
        let exponent = v
            .iter()
            .filter(|x| x.0 != 0.)
            .map(|x| x.1 - 4)
            .max()
            .unwrap_or(0);
        let y = v.map(|x| scale(x.0, x.1 - exponent));
        if y.iter().zip(v).any(|(a, b)| *a == 0. && b.0 != 0.) {
            return Err(Error::new(
                "phase drift segment spans more than the interpolation precision supports",
            ));
        }
        let [prev, left, right, next] = y;
        let (m0, m1, rise) = ((right - prev) * 0.5, (next - left) * 0.5, right - left);
        let a = m0 + m1 - 2. * rise;
        Ok(Self {
            ends: [
                [left, m0, 3. * rise - 2. * m0 - m1, a],
                [right, -m1, -3. * rise + 2. * m1 + m0, -a],
            ],
            exponent,
        })
    }
    fn eval(&self, mut s: f64) -> (Binary, f64) {
        let mut p = if s > 0.5 {
            s = 1. - s;
            self.ends[1]
        } else {
            self.ends[0]
        };
        let mut exponent = self.exponent;
        let bound =
            |p: [f64; 4], s: f64| ((p[3].abs() * s + p[2].abs()) * s + p[1].abs()) * s + p[0].abs();
        let mut size = bound(p, s);
        if s > 0. && size < f64::MIN_POSITIVE / (f64::EPSILON * f64::EPSILON) {
            let Binary(t, e) = Binary::new(s);
            let common = p
                .iter()
                .enumerate()
                .filter(|(_, c)| **c != 0.)
                .map(|(j, &c)| Binary::new(c).1 - 1 + j as i32 * e)
                .max();
            let Some(common) = common else {
                return (Binary(0., 0), 0.);
            };
            for (j, c) in p.iter_mut().enumerate() {
                *c = scale(*c, j as i32 * e - common);
            }
            s = t;
            exponent += common;
            size = bound(p, s);
        }
        let mut high = p[3];
        let mut low = 0.;
        for c in p[..3].iter().rev() {
            let prod = high * s;
            let sum = prod + c;
            let part = sum - prod;
            let err = (prod - (sum - part)) + (c - part);
            low = low * s + (high.mul_add(s, -prod) + err);
            high = sum;
        }
        (Binary(high + low, exponent), size)
    }
    fn roots(&self, k: usize, n: usize, out: &mut Vec<PhaseLock>) -> Result<(), Error> {
        let [l, m, b, a] = self.ends[0];
        let r = self.ends[1][0];
        if l == 0. && r == 0. && m == 0. && self.ends[1][1] == 0. {
            return Err(Error::new(
                "phase drift is zero on an interval; locks there are not isolated",
            ));
        }
        let (a, b) = (3. * a, 2. * b);
        let mut cuts = vec![0., 1.];
        let mut add = |s: f64| {
            if s > 0. && s < 1. {
                cuts.push(s)
            }
        };
        if a == 0. {
            if b != 0. {
                add(-m / b);
            }
        } else {
            let ac = 4. * a * m;
            let disc = b.mul_add(b, -ac) + (-4. * a).mul_add(m, ac);
            if disc == 0. {
                add(-b / (2. * a));
            }
            if disc > 0. {
                let q = -0.5 * (b + disc.sqrt().copysign(b));
                add(q / a);
                add(m / q);
            }
        }
        cuts.sort_by(f64::total_cmp);
        cuts.dedup();
        let value = |s: f64| {
            if s == 0. {
                return l;
            }
            if s == 1. {
                return r;
            }
            let (f, scale) = self.eval(s);
            if f.0.abs() <= 16. * f64::EPSILON.powi(2) * scale {
                0.
            } else {
                f.0
            }
        };
        for w in cuts.windows(2) {
            let (mut lo, mut hi) = (w[0], w[1]);
            let (f, g) = (value(lo), value(hi));
            let (root, stability) = if f == 0. {
                (
                    lo,
                    if lo == 0. {
                        (m < 0.) as i8 - (m > 0.) as i8
                    } else {
                        0
                    },
                )
            } else if g != 0. && (f < 0.) != (g < 0.) {
                let root = loop {
                    let mid = lo + (hi - lo) * 0.5;
                    if mid == lo || mid == hi {
                        break mid;
                    }
                    let fm = self.eval(mid).0 .0;
                    if fm == 0. {
                        break mid;
                    }
                    if (fm < 0.) == (f < 0.) {
                        lo = mid;
                    } else {
                        hi = mid;
                    }
                };
                (root, if f > 0. { 1 } else { -1 })
            } else {
                continue;
            };
            out.push(PhaseLock {
                phase: ((k as f64 + root) / n as f64).min(f64::from_bits(1f64.to_bits() - 1)),
                stability,
            });
        }
        Ok(())
    }
}

#[derive(Debug)]
pub struct PhaseLock {
    /// Lag in cycles, in [0,1).
    pub phase: f64,
    /// +1 attracting, -1 repelling, zero stationary.
    pub stability: i8,
}
#[derive(Debug)]
pub struct LockSet {
    pub roots: Vec<PhaseLock>,
    pub regime: &'static str,
}

pub struct Drift {
    nodes: Vec<Binary>,
}
impl Drift {
    /// V = detuning - 2 strength H_odd / period, in cycles per unit time.
    pub fn from_odd(h: &[f64], period: f64, strength: f64, detuning: f64) -> Result<Self, Error> {
        if !(4..=1_000_000).contains(&h.len())
            || !period.is_finite()
            || period <= 0.
            || !strength.is_finite()
            || !detuning.is_finite()
            || h.iter().any(|v| !v.is_finite())
        {
            return Err(Error::new(
                "phase drift requires finite settings and 4..1000000 finite samples",
            ));
        }
        let (d, p, s) = (
            Binary::new(detuning),
            Binary::new(period),
            Binary::new(strength),
        );
        let nodes: Vec<_> = h.iter().map(|&x| node(d, p, s, x)).collect();
        if nodes.iter().any(|v| !v.value().is_finite()) {
            return Err(Error::new(
                "phase drift at a grid point exceeds the output range",
            ));
        }
        Ok(Self { nodes })
    }
    pub fn samples(&self) -> Vec<f64> {
        self.nodes.iter().map(|v| v.value()).collect()
    }
    pub fn locks(&self, cancel: &AtomicBool) -> Result<LockSet, Error> {
        let mut roots = Vec::new();
        let constant = self.nodes.iter().all(|v| *v == self.nodes[0]);
        for i in 0..self.nodes.len() {
            if cancel.load(Ordering::Relaxed) {
                return Err(Error::new("phase locking cancelled"));
            }
            if constant {
                break;
            }
            Segment::new(&self.nodes, i)?.roots(i, self.nodes.len(), &mut roots)?;
        }
        let regime = if constant && self.nodes[0].0 == 0. {
            "continuum"
        } else if roots.is_empty() {
            if self.nodes.iter().all(|v| v.value() == 0.) {
                return Err(Error::new(
                    "nonzero phase drift is too small to represent in the output table",
                ));
            }
            "drifting"
        } else {
            "isolated"
        };
        Ok(LockSet { roots, regime })
    }
    /// Predict wrapped phase differences on a strictly increasing physical
    /// time grid. Scale each interval separately, retaining the physical time
    /// origin and extreme exponent range. RK4 step doubling controls local error.
    pub fn integrate(
        &self,
        initial: f64,
        times: &[f64],
        cancel: &AtomicBool,
    ) -> Result<Vec<f64>, Error> {
        if !initial.is_finite()
            || !(2..=1_000_000).contains(&times.len())
            || times.iter().any(|v| !v.is_finite())
            || times.windows(2).any(|v| v[0] >= v[1])
        {
            return Err(Error::new(
                "phase prediction needs a finite initial phase and increasing output times",
            ));
        }
        let wrap = |v: f64| {
            let w = v % 1.;
            if w >= 0.5 {
                w - 1.
            } else if w < -0.5 {
                w + 1.
            } else {
                w
            }
        };
        let mut y = wrap(initial);
        let mut output = vec![y];
        let mut trials = 0u32;
        for interval in times.windows(2) {
            let span = interval[1] - interval[0];
            let Binary(dt, e) = if span.is_finite() {
                Binary::new(span)
            } else {
                let Binary(x, e) = Binary::new(interval[1] * 0.5 - interval[0] * 0.5);
                Binary(x, e + 1)
            };
            let rhs = |y: f64| -> Result<f64, Error> {
                let u = wrap(y) * self.nodes.len() as f64;
                let k = u.floor();
                let i = (k as isize).rem_euclid(self.nodes.len() as isize) as usize;
                let v = Segment::new(&self.nodes, i)?.eval(u - k).0;
                let mantissa = Binary::new(v.0);
                let speed = scale(mantissa.0 * dt, mantissa.1 + v.1 + e);
                if !speed.is_finite() || (speed == 0. && v.0 != 0.) {
                    return Err(Error::new(
                        "interpolated phase velocity is outside the integrator's numerical range",
                    ));
                }
                Ok(speed)
            };
            let rk = |y: f64, h: f64| -> Result<f64, Error> {
                let a = rhs(y)?;
                let b = rhs(y + 0.5 * h * a)?;
                let c = rhs(y + 0.5 * h * b)?;
                let d = rhs(y + h * c)?;
                Ok(y + h * (a / 6. + b / 3. + c / 3. + d / 6.))
            };
            let mut t = 0.;
            let mut h = 1f64;
            while t < 1. {
                if cancel.load(Ordering::Relaxed) {
                    return Err(Error::new("phase prediction cancelled"));
                }
                trials += 1;
                if trials > 1_000_000 || h <= 0. || h + t == t {
                    return Err(Error::new(
                        "phase prediction exceeded integration budget or precision",
                    ));
                }
                h = h.min(1. - t);
                let speed = rhs(y)?.abs();
                if speed != 0. {
                    h = h.min((0.5 / self.nodes.len() as f64) / speed);
                }
                if h + t == t {
                    return Err(Error::new(
                        "phase prediction step below integration precision",
                    ));
                }
                let full = rk(y, h)?;
                let half = rk(rk(y, h * 0.5)?, h * 0.5)?;
                let err = (half - full).abs() / 15.;
                if !err.is_finite() {
                    return Err(Error::new("nonfinite phase prediction trial"));
                }
                if err <= 1e-12 {
                    t += h;
                    y = wrap(half + (half - full) / 15.);
                }
                let factor = if err == 0. {
                    4.
                } else {
                    (0.9 * (1e-12 / err).powf(0.2)).clamp(0.1, 4.)
                };
                h *= factor;
            }
            output.push(y);
        }
        Ok(output)
    }
}
