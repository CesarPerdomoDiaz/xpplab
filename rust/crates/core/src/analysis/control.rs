//! Local continuous-time linearization, frequency response and controller synthesis in physical coordinates.
use super::{equilibrium_jacobian, schur, solve, Error, Experiment, RhsBudget};

type Matrix = Vec<Vec<f64>>;

#[derive(Debug)]
pub struct LinearSystem {
    pub a: Matrix,
    pub b: Vec<f64>,
    pub output: usize,
    pub controllability_rank: usize,
    pub observability_rank: usize,
    pub steady_sensitivity: Option<Vec<f64>>,
}

fn transpose(a: &[Vec<f64>]) -> Matrix {
    (0..a[0].len())
        .map(|i| a.iter().map(|r| r[i]).collect())
        .collect()
}
fn dot(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).map(|(x, y)| x * y).sum()
}
fn mul_vec(a: &[Vec<f64>], v: &[f64]) -> Vec<f64> {
    a.iter().map(|r| dot(r, v)).collect()
}
fn krylov(a: &[Vec<f64>], start: &[f64]) -> Result<Matrix, Error> {
    let mut cols = vec![start.to_vec()];
    for _ in 1..a.len() {
        cols.push(mul_vec(a, cols.last().unwrap()));
    }
    if cols.iter().flatten().any(|v| !v.is_finite()) {
        return Err(Error::new("Krylov matrix overflow"));
    }
    Ok(cols)
}
// Twice-reorthogonalized column-pivoted Gram–Schmidt. The threshold is
// relative to the largest column of the entire matrix, before any elimination.
fn rank(mut cols: Matrix) -> usize {
    // Scale all columns together before computing norms. Finite coordinates
    // can otherwise have a Euclidean norm above the largest finite f64.
    let largest = cols.iter().flatten().map(|x| x.abs()).fold(0., f64::max);
    if largest == 0. {
        return 0;
    }
    for x in cols.iter_mut().flatten() {
        *x /= largest;
    }
    let norm = |x: &[f64]| x.iter().fold(0.0_f64, |acc, &v| acc.hypot(v));
    let scale = cols.iter().map(|v| norm(v)).fold(0., f64::max);
    let limit = cols.len().min(cols[0].len());
    for k in 0..limit {
        let j = (k..cols.len())
            .max_by(|&p, &q| norm(&cols[p]).total_cmp(&norm(&cols[q])))
            .unwrap();
        cols.swap(k, j);
        let d = norm(&cols[k]);
        if d <= 128. * f64::EPSILON * cols.len() as f64 * scale {
            return k;
        }
        let (done, todo) = cols.split_at_mut(k + 1);
        let v = &mut done[k];
        for x in v.iter_mut() {
            *x /= d;
        }
        for col in todo {
            for _ in 0..2 {
                let p = dot(v, col);
                for (x, q) in col.iter_mut().zip(v.iter()) {
                    *x -= p * q;
                }
            }
        }
    }
    limit
}

/// Local MIMO model for additive perturbations of source parameters and measured states.
/// B has one column per input. The output rows select physical state coordinates; D is zero.
#[derive(Debug)]
pub struct MimoSystem {
    pub a: Matrix,
    pub b: Matrix,
    pub outputs: Vec<usize>,
    pub controllability_rank: usize,
    pub observability_rank: usize,
    pub operating_residual: f64,
}

fn input_column(
    exp: &mut Experiment,
    input: &str,
    parameter: usize,
    state: &[f64],
    center: &[f64],
    budget: &mut RhsBudget,
) -> Result<Vec<f64>, Error> {
    let time = exp.model().settings().t0;
    let val = exp.parameter_values()[parameter];
    let h = f64::EPSILON.cbrt() * val.abs().max(1.);
    let side = (|| {
        let mut sample = |p: f64| -> Result<Vec<f64>, Error> {
            exp.set_parameter(input, p)?;
            budget.eval(exp, time, state)
        };
        let plus = sample(val + h)?;
        let minus = sample(val - h)?;
        let hi = sample(val + 0.5 * h)?;
        let lo = sample(val - 0.5 * h)?;
        let mut b = Vec::with_capacity(state.len());
        for i in 0..state.len() {
            let l = (center[i] - minus[i]) / (val - (val - h));
            let r = (plus[i] - center[i]) / (val + h - val);
            let ll = (center[i] - lo[i]) / (val - (val - 0.5 * h));
            let rr = (hi[i] - center[i]) / (val + 0.5 * h - val);
            let noise = 64. * f64::EPSILON * (1. + center[i].abs()) / h;
            if ![l, r, ll, rr].iter().all(|v| v.is_finite())
                || (ll - rr).abs()
                    > 0.75 * (l - r).abs() + 1e-5 * (1. + ll.abs() + rr.abs()) + noise
            {
                return Err(Error::new("input derivative is nonsmooth or unresolved"));
            }
            b.push(0.5 * ll + 0.5 * rr);
        }
        Ok(b)
    })();
    exp.set_parameter(input, val)?;
    side
}

fn channels(names: &[String], requested: &[&str], kind: &str) -> Result<Vec<usize>, Error> {
    if requested.is_empty() || requested.len() > 8 {
        return Err(Error::new(format!("expected one to eight {kind} channels")));
    }
    let mut indices = Vec::new();
    for &name in requested {
        let i = names
            .iter()
            .position(|v| v.eq_ignore_ascii_case(name))
            .ok_or_else(|| Error::new(format!("unknown {kind} '{name}'")))?;
        if indices.contains(&i) {
            return Err(Error::new(format!("duplicate {kind} '{name}'")));
        }
        indices.push(i);
    }
    Ok(indices)
}

pub fn linearize_mimo(
    exp: &mut Experiment,
    inputs: &[&str],
    outputs: &[&str],
) -> Result<MimoSystem, Error> {
    let state = exp.initial_values().to_vec();
    let n = state.len();
    if !(1..=8).contains(&n)
        || exp.model().uses_time()
        || exp.model().dynamics() != crate::Dynamics::Ordinary
        || exp.model().settings().method == crate::Method::Discrete
    {
        return Err(Error::new(
            "control requires an autonomous continuous ODE with one to eight states",
        ));
    }
    let indices = channels(exp.model().parameters(), inputs, "input parameter")?;
    let outputs = channels(exp.model().states(), outputs, "measured state")?;
    let time = exp.model().settings().t0;
    let mut budget = RhsBudget::new(exp);
    let (a, _) = equilibrium_jacobian(exp, time, &state, &mut budget)?;
    let center = budget.eval(exp, time, &state)?;
    let mut b = Vec::new();
    let mut reachable = Vec::new();
    for (&name, i) in inputs.iter().zip(indices) {
        let column = input_column(exp, name, i, &state, &center, &mut budget)?;
        reachable.extend(krylov(&a, &column)?);
        b.push(column);
    }
    let at = transpose(&a);
    let mut visible = Vec::new();
    for &i in &outputs {
        let mut c = vec![0.; n];
        c[i] = 1.;
        visible.extend(krylov(&at, &c)?);
    }
    Ok(MimoSystem {
        a,
        b: transpose(&b),
        outputs,
        controllability_rank: rank(reachable),
        observability_rank: rank(visible),
        operating_residual: super::norm(&center),
    })
}

impl MimoSystem {
    /// Real and imaginary gains of C(iωI−A)⁻¹B, shaped output by input.
    pub fn frequency_response(&self, omega: f64) -> Result<(Matrix, Matrix), Error> {
        let n = self.a.len();
        if !omega.is_finite()
            || omega < 0.
            || !(1..=8).contains(&n)
            || self.a.iter().any(|r| r.len() != n)
            || self.b.len() != n
            || self.b[0].is_empty()
            || self.b[0].len() > 8
            || self.b.iter().any(|r| r.len() != self.b[0].len())
            || self.outputs.is_empty()
            || self.outputs.len() > 8
            || self.outputs.iter().any(|&i| i >= n)
        {
            return Err(Error::new(
                "invalid dimensions or frequency in MIMO response",
            ));
        }
        let mut block = vec![vec![0.; 2 * n]; 2 * n];
        for i in 0..n {
            for j in 0..n {
                block[i][j] = -self.a[i][j];
                block[n + i][n + j] = -self.a[i][j];
            }
            block[i][n + i] = -omega;
            block[n + i][i] = omega;
        }
        let mut real = vec![Vec::new(); self.outputs.len()];
        let mut imaginary = real.clone();
        for mut rhs in transpose(&self.b) {
            rhs.resize(2 * n, 0.);
            let sol = solve(block.clone(), rhs).map_err(|_| {
                Error::new("unresolved or singular frequency response at the requested frequency")
            })?;
            for (j, &i) in self.outputs.iter().enumerate() {
                real[j].push(sol[i]);
                imaginary[j].push(sol[i + n]);
            }
        }
        Ok((real, imaginary))
    }
}

/// Construct A, B and one measured-state output at the current initial state.
pub fn linearize(exp: &mut Experiment, input: &str, output: &str) -> Result<LinearSystem, Error> {
    let system = linearize_mimo(exp, &[input], &[output])?;
    let b: Vec<_> = system.b.iter().map(|r| r[0]).collect();
    let steady_sensitivity = if system.operating_residual <= 1e-10 {
        solve(system.a.clone(), b.iter().map(|x| -x).collect()).ok()
    } else {
        None
    };
    Ok(LinearSystem {
        a: system.a,
        b,
        output: system.outputs[0],
        controllability_rank: system.controllability_rank,
        observability_rank: system.observability_rank,
        steady_sensitivity,
    })
}

impl LinearSystem {
    fn validate(&self) -> Result<(), Error> {
        let n = self.b.len();
        if !(1..=8).contains(&n)
            || self.output >= n
            || self.a.len() != n
            || self
                .a
                .iter()
                .any(|r| r.len() != n || r.iter().any(|v| !v.is_finite()))
            || self.b.iter().any(|v| !v.is_finite())
        {
            return Err(Error::new("invalid SISO matrix dimensions or coefficients"));
        }
        Ok(())
    }
    pub fn closed_loop(&self, gain: &[f64]) -> Result<Matrix, Error> {
        self.validate()?;
        if gain.len() != self.b.len() || gain.iter().any(|x| !x.is_finite()) {
            return Err(Error::new("invalid feedback vector"));
        }
        let m: Matrix = self
            .a
            .iter()
            .zip(&self.b)
            .map(|(r, b)| r.iter().zip(gain).map(|(a, k)| a - b * k).collect())
            .collect();
        if m.iter().flatten().any(|x| !x.is_finite()) {
            return Err(Error::new("closed-loop matrix overflow"));
        }
        Ok(m)
    }
    /// SISO Ackermann construction with residual verification of distinct real poles.
    pub fn place_poles(&self, poles: &[f64]) -> Result<Vec<f64>, Error> {
        self.validate()?;
        let n = self.b.len();
        if poles.len() != n
            || self.controllability_rank != n
            || poles.iter().any(|v| !v.is_finite())
        {
            return Err(Error::new(
                "pole placement needs a controllable SISO system and one real pole per state",
            ));
        }
        if poles.iter().enumerate().any(|(i, x)| {
            poles[..i]
                .iter()
                .any(|y| (x - y).abs() < 1e-6 * (1. + x.abs() + y.abs()))
        }) {
            return Err(Error::new(
                "repeated or poorly separated poles require a robust assignment method",
            ));
        }
        let mut last = vec![0.; n];
        last[n - 1] = 1.;
        let mut gain = solve(krylov(&self.a, &self.b)?, last)?;
        let at = transpose(&self.a);
        for pole in poles {
            let v = mul_vec(&at, &gain);
            for (g, x) in gain.iter_mut().zip(v) {
                *g = x - pole * (*g);
            }
        }
        let mut modes = schur::modes(&self.closed_loop(&gain)?)?;
        modes.sort_by(|x, y| x.value.0.total_cmp(&y.value.0));
        let mut desired = poles.to_vec();
        desired.sort_by(f64::total_cmp);
        for (m, x) in modes.iter().zip(desired) {
            if (m.value.0 - x).hypot(m.value.1) > 2e-6 * (1. + x.abs()) {
                return Err(Error::new(
                    "pole-placement residual exceeds accuracy budget",
                ));
            }
        }
        Ok(gain)
    }
    /// Continuous infinite-horizon LQR with diagonal Q>0 and scalar R>0.
    /// Newton–Kleinman iteration solves a Lyapunov equation at every step.
    pub fn lqr(&self, q: &[f64], r: f64) -> Result<(Vec<f64>, Matrix, f64), Error> {
        self.validate()?;
        let n = self.b.len();
        if n > 5
            || q.len() != n
            || q.iter().any(|v| !v.is_finite() || *v <= 0.)
            || !r.is_finite()
            || r <= 0.
        {
            return Err(Error::new(
                "LQR accepts up to five states and positive diagonal Q and scalar R",
            ));
        }
        let stable = |m: &[Vec<f64>]| -> Result<bool, Error> {
            Ok(schur::modes(m)?.iter().all(|v| v.value.0 < -1e-10))
        };
        let mut gain = vec![0.; n];
        if !stable(&self.a)? {
            gain = self.place_poles(&(1..=n).map(|i| -(i as f64)).collect::<Vec<_>>())?;
        }
        for _ in 0..40 {
            let acl = self.closed_loop(&gain)?;
            if !stable(&acl)? {
                return Err(Error::new("LQR iteration lost closed-loop stability"));
            }
            let mut l = vec![vec![0.; n * n]; n * n];
            let mut rhs = vec![0.; n * n];
            for i in 0..n {
                for j in 0..n {
                    let row = i * n + j;
                    for (k, row_k) in acl.iter().enumerate() {
                        l[row][k * n + j] += row_k[i];
                        l[row][i * n + k] += row_k[j];
                    }
                    rhs[row] = -r * gain[i] * gain[j] - if i == j { q[i] } else { 0. };
                }
            }
            let p: Matrix = solve(l, rhs)?.chunks(n).map(|row| row.to_vec()).collect();
            let next: Vec<_> = mul_vec(&transpose(&p), &self.b)
                .iter()
                .map(|v| v / r)
                .collect();
            let mut residual = 0.0_f64;
            let mut scale = 1.0_f64;
            for i in 0..n {
                for j in 0..n {
                    let left: f64 = (0..n)
                        .map(|k| self.a[k][i] * p[k][j] + p[i][k] * self.a[k][j])
                        .sum();
                    let control = r * next[i] * next[j];
                    let weight = if i == j { q[i] } else { 0. };
                    if !left.is_finite() || !control.is_finite() {
                        return Err(Error::new("Riccati residual overflow"));
                    }
                    residual = residual.max((left - control + weight).abs());
                    scale = scale.max(left.abs() + control.abs() + weight);
                }
            }
            if residual / scale <= 1e-10 && stable(&self.closed_loop(&next)?)? {
                return Ok((next, p, residual));
            }
            gain = next;
        }
        Err(Error::new("Riccati iteration limit"))
    }
}
