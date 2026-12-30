use super::*;
use crate::{RunOutcome, Termination};

fn checked(value: f64) -> Result<f64, Error> {
    if value.is_finite() {
        Ok(value)
    } else {
        Err(Error::new("an observed statistic exceeds binary64 range"))
    }
}
fn normalized(values: &[f64]) -> (Vec<f64>, f64, f64) {
    let scale = values.iter().map(|v| v.abs()).fold(0., f64::max);
    if scale == 0. {
        return (vec![0.; values.len()], 0., 1.);
    }
    let mut samples = values.iter().map(|v| v / scale).collect::<Vec<_>>();
    let mean = samples.iter().sum::<f64>() / samples.len() as f64;
    for v in &mut samples {
        *v -= mean;
    }
    (samples, mean * scale, scale)
}
fn histogram(x: &[f64], count: usize) -> (Vec<f64>, Vec<usize>) {
    let lo = x.iter().copied().fold(f64::INFINITY, f64::min);
    let hi = x.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    if lo == hi {
        return (vec![lo, hi], vec![x.len()]);
    }
    let mut edges = (0..=count)
        .map(|i| {
            let f = i as f64 / count as f64;
            (1. - f) * lo + f * hi
        })
        .collect::<Vec<_>>();
    edges[0] = lo;
    edges[count] = hi;
    let mut bins = vec![0; count];
    for &v in x {
        let pos = edges
            .partition_point(|&e| e <= v)
            .saturating_sub(1)
            .min(count - 1);
        bins[pos] += 1;
    }
    (edges, bins)
}
fn series(r: &RunOutcome, index: usize, width: usize) -> Vec<f64> {
    r.trajectory
        .values
        .chunks_exact(width)
        .map(|row| row[index])
        .collect()
}
pub(super) fn analyze(exp: &Experiment, a: &Options, cancel: &AtomicBool) -> Result<Report, Error> {
    let (s, steps) = studies::grid(exp, a, 1)?;
    let names = exp.model().states();
    let x_name = a.required("--x")?;
    let y_name = a.0.get("--y").copied().unwrap_or(x_name);
    let index = |k: &str| {
        names
            .iter()
            .position(|v| v.eq_ignore_ascii_case(k))
            .ok_or_else(|| Error::new(format!("unknown state {k}")))
    };
    let (xi, yi) = (index(x_name)?, index(y_name)?);
    let bins = a.count("--bins", 16)?;
    let lag = a.count("--max-lag", 32.min(steps))?;
    if !(1..=128).contains(&bins) || lag > steps || lag > 256 {
        return Err(Error::new(
            "histogram supports 1..128 bins; maximum lag is min(steps,256)",
        ));
    }
    let fs =
        a.0.get("--frequencies")
            .map(|text| {
                if text.split(',').count() > 128 {
                    return Err(Error::new("at most 128 requested frequencies"));
                }
                text.split(',').map(finite).collect::<Result<Vec<_>, _>>()
            })
            .transpose()?
            .unwrap_or_default();
    if fs.iter().any(|&f| f < 0. || f * s.dt > 0.5) {
        return Err(Error::new(
            "frequency must be between zero and Nyquist in cycles per model-time unit",
        ));
    }
    let r = exp.run_steps(s, steps, cancel)?;
    let x = series(&r, xi, names.len());
    let y = series(&r, yi, names.len());
    let n = x.len();
    let base = format!(
        r#"{},"termination":{},"x":{},"y":{},"observations":{n},"times":{},"x_samples":{},"y_samples":{},"rhs_evaluations":{}"#,
        studies::settings(s, steps),
        quote(studies::status(r.termination)),
        quote(&names[xi]),
        quote(&names[yi]),
        numbers(&r.trajectory.times),
        numbers(&x),
        numbers(&y),
        r.trajectory.rhs_evaluations
    );
    let columns = vec![
        "time".into(),
        names[xi].clone(),
        format!("{}_comparison", names[yi]),
    ];
    let rows = r
        .trajectory
        .times
        .iter()
        .zip(&x)
        .zip(&y)
        .map(|((&t, &v), &w)| vec![t, v, w])
        .collect();
    if r.termination != Termination::Completed {
        return Ok(Report {
            json: base,
            columns,
            rows,
            summary: format!(
                "{} observations before {}",
                n,
                studies::status(r.termination)
            ),
            complete: false,
        });
    }
    let (dx, mx, sx) = normalized(&x);
    let (dy, my, sy) = normalized(&y);
    let m = n as f64;
    let vx = dx.iter().map(|v| v * v).sum::<f64>() / m;
    let vy = dy.iter().map(|v| v * v).sum::<f64>() / m;
    let cov = dx.iter().zip(&dy).map(|(x, y)| x * y).sum::<f64>() / m;
    let stats = format!(
        r#""mean":[{mx},{my}],"population_variance":[{},{}],"population_covariance":{}"#,
        checked(vx * sx * sx)?,
        checked(vy * sy * sy)?,
        checked(cov * sx * sy)?
    );
    let mut auto = Vec::new();
    let mut cross = Vec::new();
    for k in 0..=lag {
        if cancel.load(Ordering::Acquire) {
            return Err(Error::new("correlation cancelled"));
        }
        let xa = dx[..n - k]
            .iter()
            .zip(&dx[k..])
            .map(|(a, b)| a * b)
            .sum::<f64>()
            / m;
        let xy = dx[..n - k]
            .iter()
            .zip(&dy[k..])
            .map(|(a, b)| a * b)
            .sum::<f64>()
            / m;
        auto.push((vx > 0.).then(|| xa / vx));
        cross.push((vx > 0. && vy > 0.).then(|| xy / (vx.sqrt() * vy.sqrt())));
    }
    let opt = |v: &Option<f64>| v.map_or_else(|| "null".into(), |x| x.to_string());
    let maxima = (1..n - 1)
        .filter(|&i| x[i] > x[i - 1] && x[i] > x[i + 1])
        .collect::<Vec<_>>();
    let minima = (1..n - 1)
        .filter(|&i| x[i] < x[i - 1] && x[i] < x[i + 1])
        .collect::<Vec<_>>();
    let points = |ix: &Vec<usize>| array(ix, |&i| format!("[{},{}]", r.trajectory.times[i], x[i]));
    let returns = maxima
        .windows(2)
        .map(|w| vec![x[w[0]], x[w[1]]])
        .collect::<Vec<_>>();
    let (edges, counts) = histogram(&x, bins);
    let mut modes = Vec::new();
    for f in fs {
        if cancel.load(Ordering::Acquire) {
            return Err(Error::new("Fourier measurement cancelled"));
        }
        let mut re = 0.;
        let mut im = 0.;
        let increment = -std::f64::consts::TAU * (f * s.dt);
        for (i, &sample) in dx.iter().enumerate() {
            let (sin, cos) = (increment * (i as f64)).sin_cos();
            re += sample * cos;
            im += sample * sin;
        }
        modes.push(format!(
            r#"{{"frequency":{f},"real":{},"imaginary":{}}}"#,
            checked(re / m * sx)?,
            checked(im / m * sx)?
        ));
    }
    let json = format!(
        r#"{base},{stats},"max_lag":{lag},"correlation_normalization":"centered_biased_positive_lag_y_after_x","autocorrelation":{},"cross_correlation":{},"maxima":{},"minima":{},"peak_return_map":{},"histogram_edges":{},"histogram_counts":{},"fourier_normalization":"centered_negative_exponent_divided_by_N","frequency_unit":"cycles_per_sample_time","fourier":[{}]"#,
        array(&auto, opt),
        array(&cross, opt),
        points(&maxima),
        points(&minima),
        matrix(&returns),
        numbers(&edges),
        array(&counts, ToString::to_string),
        modes.join(",")
    );
    Ok(Report {
        json,
        columns,
        rows,
        summary: format!("{n} samples; {} local maxima; mean {:.8}", maxima.len(), mx),
        complete: true,
    })
}
