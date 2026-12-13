//! Direction fields and piecewise-linear zero contours on a bounded regular mesh.
use super::{Error, Experiment, RhsBudget};

#[derive(Debug)]
pub struct Field {
    pub vectors: Vec<([f64; 2], [f64; 2])>,
    /// Component, then endpoints. Adjacent triangles can share exact zero edges.
    pub segments: Vec<(usize, [f64; 2], [f64; 2])>,
    /// All three sampled values of this component were zero on this triangle.
    pub flat_triangles: Vec<(usize, [[f64; 2]; 3])>,
}

fn grid([a, b]: [f64; 2], cells: usize) -> Result<Vec<f64>, Error> {
    if !a.is_finite()
        || !b.is_finite()
        || a >= b
        || !(1..=128).contains(&cells)
        || !(b - a).is_finite()
    {
        return Err(Error::new(
            "grid requires finite increasing bounds and 1 to 128 cells",
        ));
    }
    let mut points: Vec<_> = (0..=cells)
        .map(|i| a + (b - a) * (i as f64 / cells as f64))
        .collect();
    points[cells] = b;
    if points.windows(2).any(|p| p[0] >= p[1]) {
        return Err(Error::new(
            "grid spacing is below floating-point resolution",
        ));
    }
    Ok(points)
}

/// Isolated sign crossings of a scalar field. Except for exact zeros, require
/// both an absolute residual at most `tol` and a bracket no wider than
/// `tol * max(1, |x|)`. Tangencies between samples may be missed. The
/// residual check filters large jumps but cannot establish continuity.
pub fn scalar_nullcline(
    exp: &Experiment,
    time: f64,
    range: [f64; 2],
    cells: usize,
    tol: f64,
) -> Result<Vec<f64>, Error> {
    if exp.model().settings().method == crate::Method::Discrete {
        return Err(Error::new("nullclines require a continuous vector field"));
    }
    if exp.initial_values().len() != 1 || !tol.is_finite() || tol <= 0.0 {
        return Err(Error::new(
            "scalar nullcline needs one state and a positive tolerance",
        ));
    }
    let axis = grid(range, cells)?;
    let mut budget = RhsBudget::new(exp);
    let mut eval = |x| budget.eval(exp, time, &[x]).map(|v| v[0]);
    let mut roots = vec![];
    let mut prev = eval(axis[0])?;
    if prev == 0.0 {
        roots.push(axis[0]);
    }
    for pair in axis.windows(2) {
        let (mut lo, mut hi) = (pair[0], pair[1]);
        let next = eval(hi)?;
        if next == 0.0 {
            if prev == 0.0 {
                return Err(Error::new("adjacent zero samples do not identify isolated roots; refine the grid or inspect the zero interval"));
            }
            roots.push(hi);
        } else if prev != 0.0 && next.is_sign_positive() != prev.is_sign_positive() {
            for _ in 0..64 {
                let x = lo + (hi - lo) * 0.5;
                let v = eval(x)?;
                // A slow field can have tiny residuals across an entire cell.
                // Only an exact zero can terminate before localization.
                if v == 0.0 || (v.abs() <= tol && hi - lo <= tol * x.abs().max(1.0)) {
                    roots.push(x);
                    break;
                }
                if x == lo || x == hi {
                    break;
                }
                if v.is_sign_positive() == prev.is_sign_positive() {
                    lo = x;
                } else {
                    hi = x;
                }
            }
        }
        prev = next;
    }
    Ok(roots)
}

pub fn planar_field(
    exp: &Experiment,
    time: f64,
    x: [f64; 2],
    y: [f64; 2],
    cells: usize,
) -> Result<Field, Error> {
    if exp.model().settings().method == crate::Method::Discrete {
        return Err(Error::new(
            "direction fields require a continuous vector field",
        ));
    }
    if exp.initial_values().len() != 2 {
        return Err(Error::new("planar field needs two states"));
    }
    let (xs, ys) = (grid(x, cells)?, grid(y, cells)?);
    if xs.len() as u64 * ys.len() as u64 > RhsBudget::new(exp).calls {
        return Err(Error::new("planar field exceeds analysis RHS work budget"));
    }
    let mut field = Field {
        vectors: Vec::with_capacity(xs.len() * ys.len()),
        segments: vec![],
        flat_triangles: vec![],
    };
    for &y in &ys {
        for &x in &xs {
            let p = [x, y];
            let f = exp.rhs(time, &p)?;
            field.vectors.push((p, [f[0], f[1]]));
        }
    }
    let stride = xs.len();
    for row in 0..cells {
        for col in 0..cells {
            let i = row * stride + col;
            for tri in [[i, i + 1, i + stride + 1], [i, i + stride + 1, i + stride]] {
                let vertices = tri.map(|k| field.vectors[k]);
                for component in 0..2 {
                    let p = vertices.map(|(p, _)| p);
                    let v = vertices.map(|(_, v)| v[component]);
                    if v.iter().all(|&a| a == 0.0) {
                        field.flat_triangles.push((component, p));
                        continue;
                    }
                    let mut hits = Vec::with_capacity(3);
                    for (u, w) in [(0, 1), (1, 2), (2, 0)] {
                        if v[u] == 0.0 {
                            hits.push(p[u]);
                        } else if v[w] != 0.0 && v[u].is_sign_positive() != v[w].is_sign_positive()
                        {
                            let scale = v[u].abs().max(v[w].abs());
                            let a = v[u].abs() / scale;
                            let f = a / (a + v[w].abs() / scale);
                            hits.push([
                                p[u][0] + f * (p[w][0] - p[u][0]),
                                p[u][1] + f * (p[w][1] - p[u][1]),
                            ]);
                        }
                    }
                    if let [a, b] = hits.as_slice() {
                        field.segments.push((component, *a, *b));
                    }
                }
            }
        }
    }
    Ok(field)
}
