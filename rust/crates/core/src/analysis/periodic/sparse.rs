//! Row-equilibrated, pivoted elimination for the small cyclic bordered systems.
//! Rows contain only represented coefficients, including fill introduced by pivots.
use super::Error;
use std::collections::BTreeMap;

pub(super) type Row = BTreeMap<usize, f64>;
pub(super) fn put(row: &mut Row, col: usize, value: f64) {
    if value != 0. {
        *row.entry(col).or_default() += value;
    }
}

pub(super) struct Factor {
    rows: Vec<Row>,
    perm: Vec<usize>,
    scales: Vec<f64>,
    pub min_pivot: f64,
    pub nonzeros: usize,
    norm: f64,
}

impl Factor {
    pub fn new(mut rows: Vec<Row>) -> Result<Self, Error> {
        let n = rows.len();
        if n == 0 || n > 513 {
            return Err(Error::new("periodic bordered matrix size exceeds limit"));
        }
        let mut scales = Vec::with_capacity(n);
        let mut norm = 0.0_f64;
        for row in &mut rows {
            if row.iter().any(|(&j, x)| j >= n || !x.is_finite()) {
                return Err(Error::new("invalid periodic bordered matrix"));
            }
            let scale = row.values().map(|x| x.abs()).fold(0., f64::max);
            if scale == 0. {
                return Err(Error::new("zero row in periodic bordered system"));
            }
            scales.push(scale);
            for x in row.values_mut() {
                *x /= scale;
            }
            norm = norm.max(row.values().map(|x| x.abs()).sum());
        }
        let nonzeros = rows.iter().map(Row::len).sum();
        let mut perm: Vec<_> = (0..n).collect();
        let mut min_pivot = 1.0_f64;
        for k in 0..n {
            let at = |i: usize| rows[i].get(&k).copied().unwrap_or(0.).abs();
            let p = (k..n).max_by(|&i, &j| at(i).total_cmp(&at(j))).unwrap();
            let pivot = at(p);
            if !pivot.is_finite() || pivot <= 64. * f64::EPSILON {
                return Err(Error::new(
                    "singular or ill-conditioned periodic bordered system",
                ));
            }
            min_pivot = min_pivot.min(pivot);
            rows.swap(k, p);
            perm.swap(k, p);
            let d = rows[k][&k];
            let pivot_tail: Vec<_> = rows[k].range((k + 1)..).map(|(&j, &v)| (j, v)).collect();
            for row in &mut rows[k + 1..] {
                if let Some(v) = row.get_mut(&k) {
                    let ratio = *v / d;
                    *v = ratio;
                    for &(j, value) in &pivot_tail {
                        let entry = row.entry(j).or_default();
                        *entry -= ratio * value;
                        if *entry == 0. {
                            row.remove(&j);
                        }
                    }
                }
            }
        }
        Ok(Self {
            rows,
            perm,
            scales,
            min_pivot,
            nonzeros,
            norm,
        })
    }

    pub fn solve(&self, rhs: &[f64]) -> Result<Vec<f64>, Error> {
        let mut b: Vec<_> = self.perm.iter().map(|&i| rhs[i] / self.scales[i]).collect();
        for (i, row) in self.rows.iter().enumerate() {
            b[i] -= row.range(..i).map(|(&j, x)| x * b[j]).sum::<f64>();
        }
        for (i, row) in self.rows.iter().enumerate().rev() {
            b[i] = (b[i] - row.range((i + 1)..).map(|(&j, x)| x * b[j]).sum::<f64>()) / row[&i];
        }
        if b.iter().any(|v| !v.is_finite()) {
            return Err(Error::new("nonfinite periodic correction"));
        }
        Ok(b)
    }

    /// Exact infinity-norm condition of the row-equilibrated matrix.
    pub fn condition(&self) -> Option<f64> {
        let n = self.rows.len();
        let mut inv = vec![0.; n];
        for j in 0..n {
            let mut rhs = vec![0.; n];
            rhs[j] = self.scales[j];
            for (s, x) in inv.iter_mut().zip(self.solve(&rhs).ok()?) {
                *s += x.abs();
            }
        }
        let c = self.norm * inv.into_iter().fold(0., f64::max);
        c.is_finite().then_some(c)
    }
}
