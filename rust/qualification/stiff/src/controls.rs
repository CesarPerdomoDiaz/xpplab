//! Independent manufactured and chemical controls, shared by native and browser tests.
use crate::{integrate, Failure};
use std::fmt::Write;
use std::sync::Arc;
use xpplab_core::{Experiment, Model};

fn experiment(source: &str) -> Result<Experiment, Failure> {
    Ok(Experiment::new(Arc::new(Model::parse(source)?)))
}

fn diffusion() -> Result<f64, Failure> {
    // Dirichlet second difference, first sine eigenmode. The largest decay
    // rate is near 4000, while the populated slow mode decays at about 2.34.
    let n = 64;
    let theta = std::f64::consts::PI / (n + 1) as f64;
    let mut source = String::new();
    for i in 0..n {
        let left = if i == 0 {
            "0".into()
        } else {
            format!("q{}", i - 1)
        };
        let right = if i + 1 == n {
            "0".into()
        } else {
            format!("q{}", i + 1)
        };
        writeln!(source, "q{i}'=1000*({left}-2*q{i}+{right})")?;
        writeln!(source, "init q{i}={:.17}", ((i + 1) as f64 * theta).sin())?;
    }
    source.push_str("done\n");
    let exp = experiment(&source)?;
    let times: Vec<_> = (0..=16).map(|i| i as f64 / 16.).collect();
    let run = integrate(&exp, 1e-7, 1e-11, &times, || false)?;
    let eigenvalue = -4000. * (theta / 2.).sin().powi(2);
    let mut worst: f64 = 0.;
    for (&t, row) in times.iter().zip(&run.samples) {
        for (i, &actual) in row.iter().enumerate() {
            worst =
                worst.max((actual - ((i + 1) as f64 * theta).sin() * (t * eigenvalue).exp()).abs());
        }
    }
    Ok(worst)
}

fn sparse_diffusion(from_source: bool) -> Result<f64, Failure> {
    use diffsol::{FaerSparseLU, FaerSparseMat, OdeBuilder, OdeSolverMethod, OdeSolverStopReason};
    // Tridiagonal Jacobian: 3*n-2 nonzeros. Both eigenmodes are populated,
    // resolving the fast exponential independently of the slow component.
    let n = 512;
    let theta = std::f64::consts::PI / (n + 1) as f64;
    let scale = 1000.;
    let heat = |y: &[f64], out: &mut [f64]| {
        for i in 0..n {
            let left = if i == 0 { 0. } else { y[i - 1] };
            let right = if i + 1 == n { 0. } else { y[i + 1] };
            out[i] = scale * (left - 2. * y[i] + right);
        }
    };
    let exact = |i: usize, t: f64| {
        let q = (i + 1) as f64 * theta;
        let l1 = -4. * scale * (theta / 2.).sin().powi(2);
        let ln = -4. * scale * (n as f64 * theta / 2.).sin().powi(2);
        q.sin() * (l1 * t).exp() + 0.125 * (n as f64 * q).sin() * (ln * t).exp()
    };
    let times = [0., 0.0001, 0.00025, 0.0005, 0.001, 0.01, 0.1, 1.];
    if from_source {
        use crate::source::{solve_source, LinearSolver, Stop};
        let mut source = String::new();
        for i in 0..n {
            let left = if i == 0 {
                "0".into()
            } else {
                format!("q{}", i - 1)
            };
            let right = if i + 1 == n {
                "0".into()
            } else {
                format!("q{}", i + 1)
            };
            writeln!(source, "q{i}'=1000*({left}-2*q{i}+{right})")?;
            writeln!(source, "init q{i}={:.17}", exact(i, 0.))?;
        }
        source.push_str("done\n");
        let exp = experiment(&source)?;
        let pattern = xpplab_core::analysis::dual::jacobian_structure(exp.model())?;
        for (i, row) in pattern.iter().enumerate() {
            if !row
                .iter()
                .copied()
                .eq(i.saturating_sub(1)..=(i + 1).min(n - 1))
            {
                return Err("compiled pattern differs from the tridiagonal matrix".into());
            }
        }
        let run = solve_source(
            &exp,
            LinearSolver::Sparse,
            1e-7,
            1e-10,
            &times,
            100000,
            || false,
        )?;
        if run.status != Stop::Completed || run.structural_entries != 3 * n - 2 {
            return Err(format!("source sparse BDF stopped: {:?}", run.status).into());
        }
        let mut worst: f64 = 0.;
        for (&time, row) in run.times.iter().zip(&run.states) {
            for (i, &v) in row.iter().enumerate() {
                worst = worst.max((v - exact(i, time)).abs());
            }
        }
        return Ok(worst);
    }
    let problem = OdeBuilder::<FaerSparseMat<f64>>::new()
        .rtol(1e-7)
        .atol([1e-10])
        .h0(1e-7)
        .use_coloring(true)
        .rhs_implicit(|y, _, _, out| heat(y, out), |_, _, _, v, out| heat(v, out))
        .init(
            |_, _, y| {
                for (i, value) in y.iter_mut().enumerate() {
                    *value = exact(i, 0.);
                }
            },
            n,
        )
        .build()?;
    let mut solver = problem.bdf::<FaerSparseLU<f64>>()?;
    let (observations, why) = solver.solve_dense(&times)?;
    if why != OdeSolverStopReason::TstopReached {
        return Err("sparse solver missed endpoint".into());
    }
    let mut worst: f64 = 0.;
    for (j, &t) in times.iter().enumerate() {
        for i in 0..n {
            let value = observations[(i, j)];
            if !value.is_finite() {
                return Err("sparse solver produced a nonfinite observation".into());
            }
            worst = worst.max((value - exact(i, t)).abs());
        }
    }
    Ok(worst)
}

pub fn error(case: u32) -> Result<f64, Failure> {
    let forced = include_str!("../forced.ode");
    match case {
        0 => {
            let times: Vec<_> = (0..=128).map(|i| i as f64 / 32.).collect();
            let run = integrate(&experiment(forced)?, 1e-7, 1e-12, &times, || false)?;
            Ok(run
                .samples
                .iter()
                .zip(times)
                .map(|(row, t)| (row[0] - t.cos()).abs())
                .fold(0., f64::max))
        }
        1 => {
            let exp = experiment(include_str!("../robertson.ode"))?;
            let times: Vec<_> = (0..=128).map(|i| i as f64 * 100. / 128.).collect();
            let run = integrate(&exp, 1e-7, 1e-12, &times, || false)?;
            let mut residual: f64 = 0.;
            for row in &run.samples {
                residual = residual.max((row.iter().sum::<f64>() - 1.).abs());
                if row.iter().any(|&v| v < -1e-12) {
                    return Err("negative Robertson concentration".into());
                }
            }
            // Endpoint from independent SciPy Radau (rtol=3e-12, atol=1e-14).
            let target = [0.617234882396, 0.000006153591, 0.382758964013];
            for (v, want) in run.samples.last().unwrap().iter().zip(target) {
                residual = residual.max((v - want).abs());
            }
            Ok(residual)
        }
        2 => {
            let mut polls = 0;
            let times = [0., 1e-7, 1e-6, 1., 4.];
            let run = integrate(&experiment(forced)?, 1e-7, 1e-12, &times, || {
                polls += 1;
                polls > 5
            })?;
            if !run.cancelled
                || run.steps != 5
                || run.samples.len() < 2
                || run.samples.len() >= times.len()
                || run.solver_time >= 4.
            {
                return Err("cancelled prefix lost its stopping point".into());
            }
            Ok(0.)
        }
        3 => {
            let exp = experiment("x'=sqrt(.25-t)\ninit x=0\ndone")?;
            match integrate(&exp, 1e-7, 1e-10, &[0., 1.], || false) {
                Err(e) if e.to_string().contains("nonfinite expression in 'x' at t=") => Ok(0.),
                _ => Err("late invalid derivative did not propagate".into()),
            }
        }
        4 => diffusion(),
        5 => sparse_diffusion(false),
        6 => sparse_diffusion(true),
        _ => Err("unknown BDF qualification case".into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn refuses_events_and_invalid_observation_times() {
        let hybrid = experiment("x'=1\nglobal 1 x-.5 {x=0}\ndone").unwrap();
        assert!(integrate(&hybrid, 1e-7, 1e-12, &[0., 1.], || false).is_err());
        let ordinary = experiment("x'=1\ndone").unwrap();
        for times in [&[0., 0.][..], &[0., f64::NAN], &[1., 2.]] {
            assert!(integrate(&ordinary, 1e-7, 1e-12, times, || false).is_err());
        }
    }

    #[test]
    fn bounded_bdf_controls() {
        for (case, limit) in [1e-6, 1e-6, 0., 0., 2e-6, 2e-6, 2e-6]
            .into_iter()
            .enumerate()
        {
            let value = error(case as u32).unwrap();
            println!("control {case}: {value}");
            assert!(value <= limit);
        }
    }
}
