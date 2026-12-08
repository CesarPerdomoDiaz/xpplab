//! Isolated Diffsol BDF experiment using the native XPPAUT expression evaluator.
#![forbid(unsafe_code)]
use diffsol::{NalgebraLU, NalgebraMat, OdeBuilder, OdeSolverMethod, OdeSolverStopReason};
use std::cell::{Cell, RefCell};
use std::io::{self, Write};
use std::sync::Arc;
use xpplab_core::{Experiment, Method, Model};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.len() != 4 {
        return Err("expected model, rtol, atol, comma-separated observation times".into());
    }
    let model = Arc::new(Model::parse(&std::fs::read_to_string(&args[0])?)?);
    if model.settings().method == Method::Discrete {
        return Err("BDF requires a continuous ODE".into());
    }
    let exp = Experiment::new(model);
    let n = exp.initial_values().len();
    let rtol: f64 = args[1].parse()?;
    let atol: f64 = args[2].parse()?;
    let times = args[3]
        .split(',')
        .map(str::parse::<f64>)
        .collect::<Result<Vec<_>, _>>()?;
    if n > 8
        || times.len() > 256
        || times.len() < 2
        || times[0] != 0.
        || times.iter().any(|t| !t.is_finite() || *t > 10000.)
        || times.windows(2).any(|s| s[1] <= s[0])
        || !rtol.is_finite()
        || !atol.is_finite()
        || rtol <= 0.
        || atol <= 0.
    {
        return Err("invalid experiment bounds".into());
    }
    let mut buffer = vec![0.; n];
    exp.rhs_into(0., exp.initial_values(), &mut buffer)?;
    let rhs_calls = Cell::new(0usize);
    let jv_calls = Cell::new(0usize);
    let first_error = RefCell::new(None);
    // Diffsol's closure API has no Result channel. Record the first invalid call,
    // propagate NaNs and refuse the entire run even if a later retry converges.
    let rhs = |t: f64, y: &[f64], out: &mut [f64]| {
        rhs_calls.set(rhs_calls.get() + 1);
        if let Err(error) = exp.rhs_into(t, y, out) {
            first_error.borrow_mut().get_or_insert(error);
            out.fill(f64::NAN);
        }
    };
    let problem = OdeBuilder::<NalgebraMat<f64>>::new()
        .rtol(rtol)
        .atol([atol])
        .h0(1e-7)
        .rhs_implicit(
            |y, _, t, out| rhs(t, y, out),
            |y, _, t, v, out| {
                jv_calls.set(jv_calls.get() + 1);
                let norm = |s: &[f64]| s.iter().map(|x| x.abs()).fold(0., f64::max);
                let scale = norm(v);
                if scale == 0. {
                    out.fill(0.);
                    return;
                }
                let h = f64::EPSILON.cbrt() * norm(y).max(1.) / scale;
                let mut plus = [0.; 8];
                let mut minus = [0.; 8];
                let mut fm = [0.; 8];
                for i in 0..n {
                    plus[i] = y[i] + h * v[i];
                    minus[i] = y[i] - h * v[i];
                }
                rhs(t, &plus[..n], out);
                rhs(t, &minus[..n], &mut fm[..n]);
                for i in 0..n {
                    out[i] = (out[i] - fm[i]) / (2. * h);
                }
            },
        )
        .init(|_, _, y| y.copy_from_slice(exp.initial_values()), n)
        .build()?;
    let mut solver = problem.bdf::<NalgebraLU<f64>>()?;
    let solve = solver.solve_dense(&times);
    if let Some(error) = first_error.take() {
        return Err(error.into());
    }
    let (observations, why) = solve?;
    if why != OdeSolverStopReason::TstopReached {
        return Err("BDF stopped before the final observation".into());
    }
    let stats = solver.get_statistics();
    for (j, t) in times.iter().enumerate() {
        print!("{t}");
        for i in 0..n {
            let value = observations[(i, j)];
            if !value.is_finite() {
                return Err("nonfinite BDF output".into());
            }
            print!(",{value}");
        }
        println!();
    }
    println!(
        "DONE {} {} {} {} {} {}",
        stats.number_of_steps,
        stats.number_of_error_test_failures,
        stats.number_of_nonlinear_solver_fails,
        stats.number_of_linear_solver_setups,
        rhs_calls.get(),
        jv_calls.get()
    );
    io::stdout().flush()?;
    // The local controller reads the process memory counters while this state is live.
    io::stdin().read_line(&mut String::new())?;
    Ok(())
}
