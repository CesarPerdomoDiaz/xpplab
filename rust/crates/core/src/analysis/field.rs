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

/// Keep unresolved evidence out of the list used as equilibrium seeds.
#[derive(Debug, Default)]
pub struct ScalarScan {
    pub roots: Vec<f64>,
    pub unresolved_crossings: Vec<[f64; 2]>,
    /// Samples equal to zero without evidence of local decay on each available side.
    pub unresolved_zeros: Vec<f64>,
    /// Coordinates and signed residuals of near-zero local minima of |f|.
    pub possible_contacts: Vec<(f64, f64)>,
}

// A jump may take the value zero at a single point. The legacy evaluator
// also assigns a finite value to a division by zero. Require a decrease
// toward each exact zero over two nested scales, even on a grid node.
// Neither the absolute tolerance nor the magnitude of the field enters.
fn isolated_sample(
    x: f64,
    bounds: [f64; 2],
    step: f64,
    eval: &mut impl FnMut(f64) -> Result<f64, Error>,
) -> Result<bool, Error> {
    for bound in bounds {
        if bound == x {
            continue;
        }
        let delta = (bound - x).clamp(-step, step);
        let outer = x + delta / 256.;
        let inner = x + delta / 65536.;
        if inner == x || inner == outer {
            return Ok(false);
        }
        let near = eval(inner)?.abs();
        let far = eval(outer)?.abs();
        if near == 0. || near >= 0.5 * far {
            return Ok(false);
        }
    }
    Ok(true)
}

/// Search an interior minimum of |f| without guessing multiplicity. Values
/// of one sign cannot prove a root, even for an arbitrarily small residual.
fn contact(
    mut axis: [f64; 3],
    mut best: f64,
    eval: &mut impl FnMut(f64) -> Result<f64, Error>,
    unresolved: &mut Vec<[f64; 2]>,
) -> Result<Option<(f64, f64)>, Error> {
    for _ in 0..128 {
        let side = if axis[1] - axis[0] > axis[2] - axis[1] {
            0
        } else {
            2
        };
        let trial = axis[1] + (axis[side] - axis[1]) * 0.5;
        if trial == axis[1] || trial == axis[side] {
            break;
        }
        let value = eval(trial)?;
        if value == 0. {
            return Ok(Some((trial, value)));
        }
        if value.is_sign_positive() != best.is_sign_positive() {
            // Two crossings inside a single trough require a finer scan.
            unresolved.push([axis[0], trial]);
            unresolved.push([trial, axis[2]]);
            return Ok(None);
        }
        if value.abs() < best.abs() {
            axis[2 - side] = axis[1];
            axis[1] = trial;
            best = value;
        } else {
            axis[side] = trial;
        }
    }
    Ok(Some((axis[1], best)))
}

/// Scan a bounded scalar field. A declared conditional, table or other
/// potentially nonsmooth operation requires an evaluated zero. For smooth
/// expression trees, also accept localized decaying sign brackets. The
/// syntax check cannot prove continuity (a smooth expression may have poles).
pub fn scan_scalar(
    exp: &Experiment,
    time: f64,
    range: [f64; 2],
    cells: usize,
    tol: f64,
) -> Result<ScalarScan, Error> {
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
    let model = exp.model();
    let smooth = crate::model::algebraic::require_smooth(
        model
            .equations
            .iter()
            .chain(&model.fixed)
            .chain(&model.functions),
    )
    .is_ok();
    let values = axis
        .iter()
        .copied()
        .map(&mut eval)
        .collect::<Result<Vec<_>, _>>()?;
    let mut scan = ScalarScan::default();
    for (i, &f) in values.iter().enumerate() {
        if f == 0. {
            if i > 0 && values[i - 1] == 0. {
                return Err(Error::new("adjacent zero samples do not identify isolated roots; refine the grid or inspect the zero interval"));
            }
            scan.roots.push(axis[i]);
        }
    }
    for i in 0..cells {
        let (mut lo, mut hi) = (axis[i], axis[i + 1]);
        let (mut a, mut b) = (values[i], values[i + 1]);
        if a == 0. || b == 0. || a.is_sign_positive() == b.is_sign_positive() {
            continue;
        }
        let scale = a.abs().max(b.abs());
        let mut found = false;
        for _ in 0..80 {
            let x = lo + (hi - lo) * 0.5;
            let v = eval(x)?;
            if v == 0.
                || (smooth
                    && v.abs() <= tol
                    && hi - lo <= tol * x.abs().max(1.)
                    && a.abs().max(b.abs()) <= scale * 0.01)
            {
                scan.roots.push(x);
                found = true;
                break;
            }
            if x == lo || x == hi {
                break;
            }
            if v.is_sign_positive() == a.is_sign_positive() {
                lo = x;
                a = v;
            } else {
                hi = x;
                b = v;
            }
        }
        if !found {
            scan.unresolved_crossings.push([lo, hi]);
        }
    }
    for i in 1..cells {
        let f = values[i];
        let (a, b) = (values[i - 1], values[i + 1]);
        if f == 0.
            || f.abs() > a.abs()
            || f.abs() >= b.abs()
            || f.is_sign_positive() != a.is_sign_positive()
            || f.is_sign_positive() != b.is_sign_positive()
        {
            continue;
        }
        if let Some((x, v)) = contact(
            [axis[i - 1], axis[i], axis[i + 1]],
            f,
            &mut eval,
            &mut scan.unresolved_crossings,
        )? {
            if v == 0. {
                scan.roots.push(x);
            } else if v.abs() <= tol {
                scan.possible_contacts.push((x, v));
            }
        }
    }
    scan.roots.sort_by(f64::total_cmp);
    scan.roots.dedup();
    let step = (range[1] - range[0]) / cells as f64;
    for x in std::mem::take(&mut scan.roots) {
        if eval(x)? == 0. && !isolated_sample(x, range, step, &mut eval)? {
            scan.unresolved_zeros.push(x);
        } else {
            scan.roots.push(x);
        }
    }
    Ok(scan)
}

/// Conservative scalar roots. Use scan_scalar to inspect unresolved intervals
/// and near contacts. A finite grid can miss narrow features and boundary minima.
pub fn scalar_nullcline(
    exp: &Experiment,
    time: f64,
    range: [f64; 2],
    cells: usize,
    tol: f64,
) -> Result<Vec<f64>, Error> {
    Ok(scan_scalar(exp, time, range, cells, tol)?.roots)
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
