//! Match the bundled C compiled-evaluator probe's single-run and identification work.
use std::{
    error::Error,
    hint::black_box,
    io::{BufWriter, Write},
    sync::{atomic::AtomicBool, Arc},
    time::Instant,
};
use xpplab_core::{Experiment, Model, RhsWorkspace, Termination};

fn next_state(state: &mut [f64], seed: &mut u32) {
    for x in state {
        *seed = 1664525u32.wrapping_mul(*seed).wrapping_add(1013904223);
        *x = f64::from(*seed >> 8) / 16777216.0 - 0.5;
    }
}

fn main() -> Result<(), Box<dyn Error>> {
    let mut args = std::env::args_os().skip(1);
    let source = std::fs::read_to_string(args.next().ok_or("expected model")?)?;
    let mode = args.next();
    let mode = mode
        .as_deref()
        .and_then(|v| v.to_str())
        .unwrap_or("original");
    if !matches!(mode, "stack" | "register" | "original") {
        return Err("unknown evaluator".into());
    }
    let time = Instant::now();
    let mut model = Model::parse(&source)?;
    let parsed = time.elapsed().as_secs_f64();
    let start = Instant::now();
    let stats = if mode == "register" {
        Some(model.compile_rhs()?)
    } else {
        None
    };
    let compile_s = if stats.is_some() {
        start.elapsed().as_secs_f64()
    } else {
        0.
    };
    let model = Arc::new(model);
    let mut exp = Experiment::new(model.clone());
    let parse_s = if mode == "original" {
        time.elapsed().as_secs_f64()
    } else {
        parsed
    };
    let mut scratch = RhsWorkspace::default();
    if let Some(path) = args.next() {
        let measure_peak = path == "--physical-memory";
        if path == "--physical" || measure_peak {
            for entry in args {
                let pair = entry.to_str().ok_or("invalid physical override")?;
                let (name, value) = pair.split_once('=').ok_or("expected NAME=VALUE")?;
                if model
                    .parameters()
                    .iter()
                    .any(|k| k.eq_ignore_ascii_case(name))
                {
                    exp.set_parameter(name, value.parse()?)?;
                } else {
                    exp.set_initial(name, value.parse()?)?;
                }
            }
            let mut settings = model.settings();
            settings.maxstor = 50000;
            let start = Instant::now();
            let r = exp.run(settings, &AtomicBool::new(false))?;
            if r.termination != Termination::Completed {
                return Err(format!("physical run: {:?}", r.termination).into());
            }
            let elapsed = start.elapsed().as_secs_f64();
            if measure_peak {
                // Allow the external sampler to read the peak working set of
                // this short-lived process while the trajectory is still live.
                std::thread::sleep(std::time::Duration::from_millis(100));
                black_box(&r);
            }
            println!(
                r#"{{"run_s":{elapsed},"compile_s":{compile_s},"parse_s":{parse_s},"rows":{}}}"#,
                r.trajectory.times.len()
            );
            return Ok(());
        }
        let mut out = BufWriter::new(std::fs::File::create(path)?);
        let mut state = exp.initial_values().to_vec();
        let mut rhs = vec![0.; state.len()];
        for gain in [8., 4.] {
            exp.set_parameter("gain", gain)?;
            let mut random = 931021;
            for sample in 0..=100 {
                next_state(&mut state, &mut random);
                exp.rhs_with_workspace(f64::from(sample) / 16., &state, &mut rhs, &mut scratch)?;
                for v in &rhs {
                    out.write_all(&v.to_le_bytes())?;
                }
            }
        }
        out.flush()?;
        return Ok(());
    }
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
        next_state(&mut state, &mut seed);
    }
    let mut rhs = vec![0.0; n];
    let start = Instant::now();
    for _ in 0..20000 {
        if mode == "original" {
            exp.rhs_into(0.0, black_box(&state), &mut rhs)?;
        } else {
            exp.rhs_with_workspace(0.0, black_box(&state), &mut rhs, &mut scratch)?;
        }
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
    let plan = stats.map_or_else(
        || "null".to_owned(),
        |s| {
            format!(
                r#"{{"registers":{},"source_visits":{},"operations":{},"shared_operations":{}}}"#,
                s.registers, s.source_visits, s.operations, s.shared_operations
            )
        },
    );
    println!("{{\"evaluator\":\"{mode}\",\"plan\":{plan},\"compile_s\":{compile_s},\"parse_s\":{parse_s},\"rhs_s\":{rhs_s},\"run_s\":{run_s},\"fit_s\":{fit_s},\"estimated_gain\":{best},\"rows\":{},\"mean_squared_errors\":{:?}}}",trace.times.len(),costs);
    Ok(())
}
