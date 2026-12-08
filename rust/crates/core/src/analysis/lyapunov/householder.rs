//! Householder QR for larger column-major tangent frames. Choose a positive
//! diagonal in R, keeping the oriented Q consistent across integration blocks.
use super::{norm, Error};

pub(super) fn factor(frame: &mut [f64], n: usize) -> Result<Vec<f64>, Error> {
    let original = frame.chunks_exact(n).map(norm).collect::<Vec<_>>();
    let mut vectors = vec![0.; n * n];
    let mut signs = vec![0.; n];
    let mut growth = vec![0.; n];
    for k in 0..n {
        let source = &frame[k * n + k..(k + 1) * n];
        let length = norm(source);
        if !length.is_finite() || length <= 64. * f64::EPSILON * original[k] {
            return Err(Error::new(
                "tangent frame collapsed during Householder QR; shorten the QR interval",
            ));
        }
        let v = &mut vectors[k * n + k..(k + 1) * n];
        for (u, s) in v.iter_mut().zip(source) {
            *u = s / length;
        }
        let sign = 1f64.copysign(v[0]);
        v[0] += sign;
        let size = norm(v);
        for u in &mut *v {
            *u /= size;
        }
        for column in frame.chunks_exact_mut(n).skip(k + 1) {
            reflect(v, &mut column[k..]);
        }
        signs[k] = -sign;
        growth[k] = length.ln();
    }
    frame.fill(0.);
    for (j, col) in frame.chunks_exact_mut(n).enumerate() {
        col[j] = signs[j];
        for k in (0..=j).rev() {
            reflect(&vectors[k * n + k..(k + 1) * n], &mut col[k..]);
        }
    }
    Ok(growth)
}

fn reflect(v: &[f64], x: &mut [f64]) {
    let projection = 2. * v.iter().zip(&*x).map(|(a, b)| a * b).sum::<f64>();
    for (x, u) in x.iter_mut().zip(v) {
        *x -= projection * u;
    }
}
