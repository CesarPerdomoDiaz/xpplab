//! Command-line adapter used by the independent error-versus-work study.
#![forbid(unsafe_code)]
use std::io::{self, Write};
use std::sync::Arc;
use xpplab_core::{Experiment, Model};
use xpplab_diffsol_probe::integrate;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.len() != 4 {
        return Err("expected model, rtol, atol, comma-separated observation times".into());
    }
    let model = Arc::new(Model::parse(&std::fs::read_to_string(&args[0])?)?);
    let times = args[3]
        .split(',')
        .map(str::parse::<f64>)
        .collect::<Result<Vec<_>, _>>()?;
    let run = integrate(
        &Experiment::new(model),
        args[1].parse()?,
        args[2].parse()?,
        &times,
        || false,
    )?;
    for (t, row) in times.iter().zip(&run.samples) {
        print!("{t}");
        for v in row {
            print!(",{v}");
        }
        println!();
    }
    println!(
        "DONE {} {} {} {} {} {}",
        run.steps, run.error_tests, run.nonlinear_fails, run.setups, run.rhs_calls, run.jv_calls
    );
    io::stdout().flush()?;
    io::stdin().read_line(&mut String::new())?;
    Ok(())
}
