//! Directed Poincaré sections of sampled continuous trajectories in physical coordinates.
use crate::{Dynamics, Error, Experiment, Method, Settings, Termination};
use std::sync::atomic::AtomicBool;

#[derive(Debug)]
pub struct Section {
    pub times: Vec<f64>,
    pub states: Vec<Vec<f64>>,
    pub intervals: Vec<f64>,
    pub mean_period: Option<f64>,
    pub observations: usize,
}

/// Linear interpolation between observations. Isolated sampled contacts without
/// a sign change are excluded. Roots between same-side samples are unresolved.
pub fn poincare(
    exp: &Experiment,
    s: Settings,
    coordinate: usize,
    level: f64,
    rising: bool,
    cancel: &AtomicBool,
) -> Result<Section, Error> {
    let n = exp.model().states().len();
    if coordinate >= n
        || !level.is_finite()
        || exp.model().dynamics() != Dynamics::Ordinary
        || s.method == Method::Discrete
        || s.dt <= 0.
    {
        return Err(Error::new("sampled sections require a forward continuous ordinary model and a finite physical section"));
    }
    let run = exp.run(s, cancel)?;
    if run.termination != Termination::Completed {
        return Err(Error::new(format!(
            "incomplete section trajectory: {:?}",
            run.termination
        )));
    }
    let tr = run.trajectory;
    let (mut times, mut states) = (Vec::new(), Vec::new());
    let mut previous: Option<usize> = None;
    for (i, row) in tr.values.chunks_exact(n).enumerate() {
        let v = row[coordinate];
        if v == level {
            continue;
        }
        if let Some(j) = previous {
            let prev = &tr.values[j * n..(j + 1) * n];
            let crossed = if rising {
                prev[coordinate] < level && v > level
            } else {
                prev[coordinate] > level && v < level
            };
            if crossed {
                if i - j > 2 {
                    return Err(Error::new(
                        "section contains an unresolved interval on the threshold",
                    ));
                }
                if times.len() >= 4096 {
                    return Err(Error::new("section crossing limit reached"));
                }
                let (t, mut y) = if i - j == 2 {
                    (
                        tr.times[j + 1],
                        tr.values[(j + 1) * n..(j + 2) * n].to_vec(),
                    )
                } else {
                    let fraction = (level - prev[coordinate]) / (v - prev[coordinate]);
                    let t = tr.times[j] + fraction * (tr.times[i] - tr.times[j]);
                    let y = prev
                        .iter()
                        .zip(row)
                        .map(|(a, b)| a + fraction * (b - a))
                        .collect();
                    (t, y)
                };
                if !t.is_finite() || y.iter().any(|v| !v.is_finite()) {
                    return Err(Error::new("nonfinite section interpolation"));
                }
                y[coordinate] = level;
                times.push(t);
                states.push(y);
            }
        }
        previous = Some(i);
    }
    let intervals: Vec<_> = times.windows(2).map(|p| p[1] - p[0]).collect();
    let mean_period = if intervals.is_empty() {
        None
    } else {
        Some((times[times.len() - 1] - times[0]) / intervals.len() as f64)
    };
    Ok(Section {
        times,
        states,
        intervals,
        mean_period,
        observations: tr.times.len(),
    })
}
