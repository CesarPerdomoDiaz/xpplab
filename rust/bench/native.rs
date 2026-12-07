//! Native half of the paired benchmark driven by run.py.
#![forbid(unsafe_code)]
use std::error::Error;
use std::hint::black_box;
use std::io::{self, Write};
use std::sync::{atomic::AtomicBool, Arc};
use std::time::Instant;
use xpplab_core::{Experiment, Model};

type Result<T> = std::result::Result<T, Box<dyn Error + Send + Sync>>;
const STEPS: usize = 4096;
const DT: f64 = 1.0 / STEPS as f64;

fn load(path: &str) -> Result<Arc<Model>> {
    Ok(Arc::new(Model::parse(&std::fs::read_to_string(path)?)?))
}

fn hash(word: f64, digest: &mut u64) {
    for byte in (word as f32).to_bits().to_le_bytes() {
        *digest = (*digest ^ u64::from(byte)).wrapping_mul(1099511628211);
    }
}

fn sweep(model: Arc<Model>, first: usize, count: usize, check: bool) -> Result<Vec<u64>> {
    let n = model.states().len();
    let mut exp = Experiment::new(model);
    let mut output = Vec::new();
    for i in first..first + count {
        let (key, value) = if n == 1 {
            ("rate", (i + 1) as f64 / 128.)
        } else if n > 3 {
            ("gain", 2. + (i + 1) as f64 / 8.)
        } else {
            ("r", 20. + (i + 1) as f64 / 8.)
        };
        exp.set_parameter(key, value)?;
        let tr = exp.integrate(DT, STEPS, &AtomicBool::new(false))?;
        if check {
            let mut digest = 14695981039346656037;
            for (&t, row) in tr.times.iter().zip(tr.values.chunks_exact(n)) {
                hash(t, &mut digest);
                for &x in row {
                    hash(x, &mut digest);
                }
            }
            output.push(digest);
        } else {
            output.push(u64::from((tr.values[STEPS * n] as f32).to_bits()));
        }
    }
    Ok(output)
}

fn wait() -> Result<()> {
    io::stdout().flush()?;
    let mut line = String::new();
    if io::stdin().read_line(&mut line)? == 0 {
        return Err("driver disconnected".into());
    }
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.as_slice() == ["startup"] {
        return Ok(());
    }
    if args.len() != 5 {
        return Err("expected mode, path, count, first, workers".into());
    }
    let (mode, path) = (args[0].as_str(), args[1].as_str());
    let count: usize = args[2].parse()?;
    let first: usize = args[3].parse()?;
    let workers: usize = args[4].parse()?;
    if count == 0 || count > 1_000_000 || first > 1_000_000 || !(1..=32).contains(&workers) {
        return Err("argument out of range".into());
    }
    let mut held = Vec::new();
    let mut model = None;
    if matches!(mode, "rhs" | "check" | "sweep") {
        model = Some(load(path)?);
    }
    println!("READY");
    wait()?;
    let start = Instant::now();
    let mut results = Vec::new();
    match mode {
        "load" => {
            let model = load(path)?;
            for _ in 0..count {
                held.push(Experiment::new(model.clone()));
            }
            results.push(held.len() as u64);
        }
        "churn" => {
            for _ in 0..count {
                black_box(Experiment::new(load(path)?));
            }
            results.push(count as u64);
        }
        "rhs" => {
            let exp = Experiment::new(model.unwrap());
            let mut arg = exp.initial_values().to_vec();
            let mut out = vec![0.; arg.len()];
            let mut sum = 0.;
            for i in 0..count {
                arg[0] = 1. + (i % 64) as f64 / 16.;
                exp.rhs_into(0., &arg, &mut out)?;
                sum += black_box(out[0]);
            }
            results.push(sum.to_bits());
        }
        "sweep" | "check" => {
            let model = model.unwrap();
            if workers == 1 {
                results = sweep(model, first, count, mode == "check")?;
            } else {
                std::thread::scope(|scope| -> Result<()> {
                    let mut handles = Vec::new();
                    for lane in 0..workers {
                        let start = count * lane / workers;
                        let end = count * (lane + 1) / workers;
                        let model = model.clone();
                        handles.push(scope.spawn(move || {
                            sweep(model, first + start, end - start, mode == "check")
                        }));
                    }
                    for handle in handles {
                        results.extend(handle.join().map_err(|_| "worker panicked")??);
                    }
                    Ok(())
                })?;
            }
        }
        _ => return Err("unknown mode".into()),
    }
    let seconds = start.elapsed().as_secs_f64();
    print!("DONE {seconds:.9}");
    for x in results {
        print!(" {x:016x}");
    }
    println!();
    wait()?;
    black_box(held);
    Ok(())
}
