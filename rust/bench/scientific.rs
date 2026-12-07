//! Match the bundled C compiled-evaluator probe's single-run and identification work.
use std::{
    error::Error,
    hint::black_box,
    sync::{atomic::AtomicBool, Arc},
    time::Instant,
};
use xpplab_core::{Experiment, Model, Termination};

fn main() -> Result<(), Box<dyn Error>> {
    let source = std::fs::read_to_string(std::env::args_os().nth(1).ok_or("expected model")?)?;
    let time = Instant::now();
    let model = Arc::new(Model::parse(&source)?);
    let mut exp = Experiment::new(model.clone());
    let parse_s = time.elapsed().as_secs_f64();
    let settings = model.settings();
    let run = |exp: &Experiment| -> Result<_, Box<dyn Error>> {
        let r = exp.run(settings, &AtomicBool::new(false))?;
        if r.termination != Termination::Completed {
            return Err(format!("{:?}: {:?}", r.termination, r.message).into());
        }
        Ok(r.trajectory)
    };
    exp.set_parameter("gain", 4.0)?;
    let start = Instant::now();
    let trace = run(&exp)?;
    let run_s = start.elapsed().as_secs_f64();
    let n = model.states().len();
    let mut state = exp.initial_values().to_vec();
    let mut seed = 931021u32;
    for _ in 0..=100 {
        for x in &mut state {
            seed = 1664525u32.wrapping_mul(seed).wrapping_add(1013904223);
            *x = f64::from(seed >> 8) / 16777216.0 - 0.5;
        }
    }
    let mut rhs = vec![0.0; n];
    let start = Instant::now();
    for _ in 0..20000 {
        exp.rhs_into(0.0, black_box(&state), &mut rhs)?;
        black_box(&rhs);
    }
    let rhs_s = start.elapsed().as_secs_f64();
    exp.set_parameter("gain", 3.75)?;
    let observed: Vec<_> = run(&exp)?
        .values
        .chunks_exact(n)
        .map(|row| f64::from(row[0] as f32))
        .collect();
    let mut costs = vec![];
    let mut best = 4.0;
    let start = Instant::now();
    for step in [1.0, 0.25] {
        let center = best;
        let mut minimum = f64::INFINITY;
        for offset in -2..=2 {
            let gain = center + step * f64::from(offset);
            exp.set_parameter("gain", gain)?;
            let trial = run(&exp)?;
            let loss = trial
                .values
                .chunks_exact(n)
                .zip(&observed)
                .map(|(r, y)| (f64::from(r[0] as f32) - y).powi(2))
                .sum::<f64>()
                / observed.len() as f64;
            costs.push(loss);
            if loss < minimum {
                minimum = loss;
                best = gain;
            }
        }
    }
    let fit_s = start.elapsed().as_secs_f64();
    println!("{{\"parse_s\":{parse_s},\"rhs_s\":{rhs_s},\"run_s\":{run_s},\"fit_s\":{fit_s},\"estimated_gain\":{best},\"rows\":{},\"mean_squared_errors\":{:?}}}",trace.times.len(),costs);
    Ok(())
}
