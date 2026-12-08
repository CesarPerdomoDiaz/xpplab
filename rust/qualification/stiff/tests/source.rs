use std::sync::Arc;
use xpplab_core::{analysis::dual, Experiment, Model};
use xpplab_diffsol_probe::source::{solve_source, LinearSolver, Stop};

fn experiment(source: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(source).unwrap()))
}

#[test]
fn nonlinear_zero_at_start_and_user_function_structure() {
    let exp = experiment("f(a)=a*a\nh=f(x)+y\nx'=h*z\ny'=1\nz'=-z\ninit x=0,y=0,z=1\ndone");
    let rows = dual::jacobian_structure(exp.model()).unwrap();
    assert_eq!(rows, vec![vec![0, 1, 2], vec![], vec![2]]);
    let mut out = vec![0.; 3];
    dual::jacobian_vector(&exp, 0., &[2., 1., 3.], &[4., 5., 6.], &mut out).unwrap();
    assert_eq!(out, [93., 0., -6.]);
    let times = [0., 0.1, 0.5, 1.];
    let dense = solve_source(
        &exp,
        LinearSolver::Dense,
        1e-8,
        1e-12,
        &times,
        100000,
        || false,
    )
    .unwrap();
    let sparse = solve_source(
        &exp,
        LinearSolver::Sparse,
        1e-8,
        1e-12,
        &times,
        100000,
        || false,
    )
    .unwrap();
    assert_eq!(sparse.status, Stop::Completed);
    assert_eq!(dense.status, Stop::Completed);
    assert!(sparse.linear_setups > 0 && sparse.jacobian_products > 0);
    for (a, b) in dense
        .states
        .iter()
        .flatten()
        .zip(sparse.states.iter().flatten())
    {
        assert!((a - b).abs() < 1e-9);
    }
}

#[test]
fn retains_completed_grid_on_domain_failure_cancel_and_budget() {
    let exp = experiment("x'=sqrt(.25-t)\ninit x=0\ndone");
    let times = [0., 0.01, 0.05, 0.1, 0.15, 0.2, 0.24, 0.26, 1.];
    for linear in [LinearSolver::Dense, LinearSolver::Sparse] {
        let run = solve_source(&exp, linear, 1e-8, 1e-12, &times, 100000, || false).unwrap();
        assert!(
            matches!(run.status, Stop::ModelFailure(_)),
            "{:?}",
            run.status
        );
        assert!(run.times.len() >= 4 && *run.times.last().unwrap() < 0.26);
        for (&time, row) in run.times.iter().zip(&run.states) {
            let exact = (0.25_f64.powf(1.5) - (0.25 - time).powf(1.5)) * 2. / 3.;
            assert!((row[0] - exact).abs() < 2e-7);
        }
        let mut polls = 0;
        let cancelled = solve_source(&exp, linear, 1e-8, 1e-12, &times, 100000, || {
            polls += 1;
            polls == 6
        })
        .unwrap();
        assert_eq!(cancelled.status, Stop::Cancelled);
        assert!(cancelled.accepted > 0 && cancelled.states.len() < times.len());
        let limited = solve_source(&exp, linear, 1e-8, 1e-12, &times, 2, || false).unwrap();
        assert_eq!(limited.status, Stop::StepLimit);
        assert_eq!(limited.accepted, 2);
    }
}

#[test]
fn mechanical_and_electrical_stiff_transients() {
    // SI mass-spring with a first-order actuator, x'' + x = 1-exp(-1000t).
    let mechanical = experiment("x'=v\nv'=-x+force\nforce'=1000*(1-force)\ndone");
    // Series RLC charge/current, L=1, R=1001, 1/C=1000. Poles -1 and -1000.
    let circuit = experiment("q'=i\ni'=-1000*q-1001*i\ninit q=1,i=0\ndone");
    let times = [0., 0.0001, 0.001, 0.01, 0.1, 1., 2.];
    for linear in [LinearSolver::Dense, LinearSolver::Sparse] {
        let mech =
            solve_source(&mechanical, linear, 1e-8, 1e-12, &times, 100000, || false).unwrap();
        let rlc = solve_source(&circuit, linear, 1e-8, 1e-12, &times, 100000, || false).unwrap();
        assert_eq!(mech.status, Stop::Completed);
        assert_eq!(rlc.status, Stop::Completed);
        for (j, &t) in times.iter().enumerate() {
            let fast = (-1000. * t).exp();
            let x = 1. - t.cos() + (t.cos() - 1000. * t.sin() - fast) / 1_000_001.;
            let v = t.sin() + (-t.sin() - 1000. * t.cos() + 1000. * fast) / 1_000_001.;
            let wanted = [
                x,
                v,
                1. - fast,
                (1000. * (-t).exp() - fast) / 999.,
                1000. * (fast - (-t).exp()) / 999.,
            ];
            for (value, target) in mech.states[j].iter().chain(&rlc.states[j]).zip(wanted) {
                assert!((*value - target).abs() < 1e-6);
            }
        }
    }
}

#[test]
fn refuses_nonsmooth_sampled_and_discrete_models() {
    for s in [
        "x'=abs(x)\ndone",
        "x'=if(x>0)then(x)else(0)\ndone",
        "x(t+1)=x\ndone",
        "table tab % 10 0 1 t*t\nx'=tab(x)\ndone",
    ] {
        let exp = experiment(s);
        assert!(solve_source(
            &exp,
            LinearSolver::Sparse,
            1e-7,
            1e-10,
            &[0., 1.],
            500,
            || false
        )
        .is_err());
    }
}

#[test]
fn shifted_physical_clock_and_auxiliary_observations() {
    let exp =
        experiment("x'=-40*(x-t*t)+2*t\ninit x=4\naux obs=x+t\naux rate=-40*(x-t*t)+2*t\ndone");
    let grid: Vec<_> = (0..=8192).map(|i| -2. + 6. * i as f64 / 8192.).collect();
    for linear in [LinearSolver::Dense, LinearSolver::Sparse] {
        let run = solve_source(&exp, linear, 1e-9, 1e-12, &grid, 100_000, || false).unwrap();
        assert_eq!(run.status, Stop::Completed);
        assert_eq!(run.times, grid);
        assert_eq!(run.solver_time, 4.);
        for ((&t, row), aux) in grid.iter().zip(&run.states).zip(&run.auxiliary_values) {
            assert!((row[0] - t * t).abs() < 4e-8);
            assert!((aux[0] - (t * t + t)).abs() < 4e-8);
            assert!((aux[1] - 2. * t).abs() < 2e-6);
        }
    }
}

#[test]
fn auxiliary_failure_retains_complete_rows_and_budgets_are_aggregate() {
    for (aux, wanted) in [("sqrt(2-t)", 0), ("sqrt(3.55-t)", 2)] {
        let exp = experiment(&format!("x'=-x\ninit x=1\naux obs={aux}\ndone"));
        let grid = [3., 3.5, 3.75, 4.];
        let run = solve_source(
            &exp,
            LinearSolver::Dense,
            1e-7,
            1e-12,
            &grid,
            100_000,
            || false,
        )
        .unwrap();
        assert!(matches!(run.status, Stop::ModelFailure(_)));
        assert_eq!(run.times, grid[..wanted]);
        assert_eq!(run.states.len(), wanted);
        assert_eq!(run.auxiliary_values.len(), wanted);
    }
    let mut source = String::from("x'=-x\n");
    for i in 0..18 {
        source.push_str(&format!("aux a{i}=x\n"));
    }
    source.push_str("done");
    let exp = experiment(&source);
    let grid: Vec<_> = (0..=50_000).map(|i| i as f64 / 64.).collect();
    assert!(solve_source(
        &exp,
        LinearSolver::Sparse,
        1e-7,
        1e-12,
        &grid,
        100_000,
        || false
    )
    .unwrap_err()
    .to_string()
    .contains("1000000"));
    let collapsed = [-8000., 0., 1e-100, 1.];
    assert!(solve_source(
        &exp,
        LinearSolver::Sparse,
        1e-7,
        1e-12,
        &collapsed,
        100_000,
        || false
    )
    .unwrap_err()
    .to_string()
    .contains("collapse"));
}
