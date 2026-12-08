//! Dormand & Prince (1980), 5(4)7M. Shampine's fourth-order dense output is
//! evaluated in Hairer's nested DOPRI5 form. All scratch arrays belong to one run.
use super::{AdaptiveOptions, Error, Experiment, Stages};

const C: [f64; 7] = [0., 1. / 5., 3. / 10., 4. / 5., 8. / 9., 1., 1.];
const A: [&[f64]; 7] = [
    &[],
    &[1. / 5.],
    &[3. / 40., 9. / 40.],
    &[44. / 45., -56. / 15., 32. / 9.],
    &[
        19372. / 6561.,
        -25360. / 2187.,
        64448. / 6561.,
        -212. / 729.,
    ],
    &[
        9017. / 3168.,
        -355. / 33.,
        46732. / 5247.,
        49. / 176.,
        -5103. / 18656.,
    ],
    &[
        35. / 384.,
        0.,
        500. / 1113.,
        125. / 192.,
        -2187. / 6784.,
        11. / 84.,
    ],
];
const E: [f64; 7] = [
    71. / 57600.,
    0.,
    -71. / 16695.,
    71. / 1920.,
    -17253. / 339200.,
    22. / 525.,
    -1. / 40.,
];
const D: [f64; 7] = [
    -12715105075. / 11282082432.,
    0.,
    87487479700. / 32700410799.,
    -10690763975. / 1880347072.,
    701980252875. / 199316789632.,
    -1453857185. / 822651844.,
    69997945. / 29380423.,
];

impl Stages {
    // Scale only when a weighted sum overflows before multiplication by the
    // step size. Keep the usual rounding path for ordinary-scale problems.
    fn increment(&self, weights: &[f64], i: usize, h: f64) -> f64 {
        let slopes = weights.iter().zip(&self.k);
        let value = h * slopes.clone().map(|(w, k)| w * k[i]).sum::<f64>();
        if value.is_finite() {
            return value;
        }
        let scale = slopes.clone().map(|(_, k)| k[i].abs()).fold(0., f64::max);
        if scale == 0. {
            return 0.;
        }
        let sum = slopes.map(|(w, k)| w * (k[i] / scale)).sum::<f64>();
        if h.abs() <= 1. {
            (h * scale) * sum
        } else {
            h * (scale * sum)
        }
    }
    pub(super) fn dopri_trial(
        &mut self,
        exp: &Experiment,
        time: f64,
        y: &[f64],
        h: f64,
        control: AdaptiveOptions,
        evaluations: &mut usize,
    ) -> Result<f64, Error> {
        if !self.cached_first {
            *evaluations += 1;
            exp.evaluate(time, y, &mut self.k[0], &mut self.workspace)?;
            self.cached_first = true;
        }
        for stage in 1..7 {
            for (i, &yi) in y.iter().enumerate() {
                self.temp[i] = yi + self.increment(A[stage], i, h);
            }
            *evaluations += 1;
            exp.evaluate(
                time + C[stage] * h,
                &self.temp,
                &mut self.k[stage],
                &mut self.workspace,
            )?;
        }
        self.next.copy_from_slice(&self.temp);
        let mut norm = 0.0_f64;
        for (i, &yi) in y.iter().enumerate() {
            let error = self.increment(&E, i, h);
            let scale = control.atol + control.rtol * yi.abs().max(self.next[i].abs());
            if !error.is_finite() || !scale.is_finite() {
                return Err(Error::new("nonfinite Dormand-Prince error estimate"));
            }
            norm = norm.max((error / scale).abs());
        }
        Ok(norm)
    }
    pub(super) fn dopri_interpolate(&mut self, y: &[f64], h: f64, theta: f64) {
        for (i, &yi) in y.iter().enumerate() {
            let delta = self.next[i] - yi;
            let left = h * self.k[0][i] - delta;
            let right = delta - h * self.k[6][i] - left;
            let quartic = self.increment(&D, i, h);
            let rem = 1. - theta;
            self.temp[i] = yi + theta * (delta + rem * (left + theta * (right + rem * quartic)));
        }
    }
}
