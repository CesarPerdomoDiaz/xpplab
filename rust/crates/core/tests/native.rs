use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Experiment, Model};

fn experiment(source: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(source).unwrap()))
}

fn run(exp: &Experiment, dt: f64, steps: usize) -> xpplab_core::Trajectory {
    exp.integrate(dt, steps, &AtomicBool::new(false)).unwrap()
}

#[test]
fn names_defaults_forward_references_and_time() {
    let m = Model::parse("# model\r\nINIT V = -2 X=3\r\ndX/dt = Rate * V + t\r\nV'=X\r\nparam RATE=0.25\r\n@ t0=2,dt=.125,total=4,xp=x,yp=v\r\nD\r\n").unwrap();
    assert_eq!(m.states(), ["x", "v"]);
    assert_eq!(m.parameters(), ["rate"]);
    assert_eq!(m.plot_options()["yp"], "v");
    let exp = Experiment::new(Arc::new(m));
    assert_eq!(exp.rhs(2., exp.initial_values()).unwrap(), [1.5, 3.]);
    assert_eq!(run(&exp, 1., 0).times, [2.]);
    let m = Model::parse("v'=x\nx'=v\nx(0)=1\ndone").unwrap();
    assert_eq!(m.initial_values(), [0., 1.]);
    assert_eq!(m.settings().dt, 0.05);
    assert_eq!(m.settings().total, 20.0);
}

#[test]
fn stock_expression_order_and_special_values() {
    let exp = experiment("x'=-2^2\ny'=2^3**2\nz'=1/(-0)\nv'=atan2(1,2)+heav(0)+sign(-2)\nw'=2^(-3)+sin(pi/2)+log(exp(1))+max(2,min(-4,1))\ndone");
    let out = exp.rhs(0., exp.initial_values()).unwrap();
    assert_eq!(&out[..3], &[-4., 64., 1. / 2.23e-15]);
    assert!((out[3] - 1.0_f64.atan2(2.)).abs() < 3e-16);
    assert!((out[4] - 4.125).abs() < 1e-14);
}

#[test]
fn fourth_order_decay_convergence() {
    let exp = experiment("par rate=1\nx'=-rate*x\ninit x=1\ndone");
    let endpoint_error = |n: usize| {
        let tr = run(&exp, 1. / n as f64, n);
        assert_eq!(tr.times.len(), n + 1);
        assert_eq!(tr.steps, n);
        assert_eq!(tr.rhs_evaluations, 4 * n);
        (tr.values[n] - (-1_f64).exp()).abs()
    };
    for n in [8, 16, 32] {
        let ratio = endpoint_error(n) / endpoint_error(2 * n);
        assert!((15.0..18.0).contains(&ratio), "{ratio}");
    }
}

#[test]
fn logistic_and_oscillator_match_closed_forms_at_every_sample() {
    let exp = experiment(
        "x'=rate*x*(1-x/carrying)\nparam rate = .5, carrying=3\ninit x=1\n@ dt=.01,total=2\ndone",
    );
    let tr = run(&exp, 0.01, 200);
    for (i, t) in tr.times.iter().enumerate() {
        assert!((tr.values[i] - 3. / (1. + 2. * (-0.5 * t).exp())).abs() < 1e-11);
    }
    let exp = experiment("x'=v\nv'=-x\ninit x=1\ndone");
    let tr = run(&exp, 0.01, 500);
    for (&t, y) in tr.times.iter().zip(tr.values.chunks_exact(2)) {
        assert!((y[0] - t.cos()).abs() < 5e-10);
        assert!((y[1] + t.sin()).abs() < 5e-10);
    }
}

#[test]
fn matched_linear_forcing_with_nonzero_start_time() {
    let exp = experiment("dx/dt=3*t^2-2*t+1\nx(0)=6\n@ t0=2\ndone");
    let tr = run(&exp, 1. / 16., 16);
    for (&t, &x) in tr.times.iter().zip(&tr.values) {
        assert!((x - (t.powi(3) - t * t + t)).abs() < 1e-13);
    }
}

#[test]
fn experiments_keep_their_own_configuration_on_failure_and_retry() {
    let m = Arc::new(Model::parse("par rate=1\nx'=rate*x\ninit x=1\ndone").unwrap());
    let mut a = Experiment::new(m.clone());
    let b = Experiment::new(m);
    a.set_initial("X", -2.).unwrap();
    a.set_parameter("Rate", 3.).unwrap();
    assert!(a.set_parameter("rate", f64::NAN).is_err());
    assert!(a.set_initial("rate", 9.).is_err());
    assert_eq!(a.rhs(0., a.initial_values()).unwrap(), [-6.]);
    assert_eq!(b.rhs(0., b.initial_values()).unwrap(), [1.]);
    let expected = run(&a, 0.125, 4);
    assert!(a.integrate(0.125, 4, &AtomicBool::new(true)).is_err());
    assert!(a.integrate(1., 4, &AtomicBool::new(false)).is_err());
    assert_eq!(run(&a, 0.125, 4).values, expected.values);
    assert_eq!(b.parameter_values(), [1.]);
}

#[test]
fn unimplemented_statements_and_invalid_declarations_report_line_numbers() {
    for unsupported in [
        "wiener x",
        "global -2 x-1 {x=0}",
        "y(t+1)=y+1",
        "aux q=unknown",
        "y=y+1",
        "#include equations.ode",
        "init y=3",
        "init x=0,x=1",
        "par pi=3",
        "par x=3",
        "init x=1e999",
        "par k=3*n",
        "z'=pow(x,2)",
        "y'=x*-2",
        "y'=2^+1",
        "y'=1b",
        "y'=x x",
        "y'=max(1)",
        "y'=cos(1,2)",
        "v'=1 # drop",
        "@ meth=gear",
        "@ dt=.01,total=1,nout=0",
        "@dt=.1",
        "@ dt = .1",
        "@ dt=0",
        "@ total=nan",
        "@ maxstor=0",
        "@ maxstor=2147483648",
        "  @ dt=.1",
        "\t@ dt=.1",
        "par\tk=2",
        "init\tx=2",
        "@ dt=.2,dt=.5",
        "par deliberatelylong=9",
        "par a=2,,b=3",
        "par sign=1",
        "par arg1=0",
        "y'=ran(1)",
        "x'=2",
    ] {
        let src = format!("x'=1\n{unsupported}\ndone");
        let err = Model::parse(&src).unwrap_err();
        assert_eq!(err.line, Some(2), "{unsupported}: {err}");
    }
    for text in ["done", "x'=0", "x'=0\ndone\ny'=0", "x'=0\0\ndone"] {
        assert!(Model::parse(text).is_err(), "{text}");
    }
}

#[test]
fn input_work_storage_and_ieee_failures_are_bounded() {
    let src = format!("x'={}x{}\ndone", "(".repeat(80), ")".repeat(80));
    assert!(Model::parse(&src)
        .unwrap_err()
        .to_string()
        .contains("nesting"));
    let src = format!("x'=1{}\ndone", "+1".repeat(120));
    assert!(Model::parse(&src)
        .unwrap_err()
        .to_string()
        .contains("token limit"));
    let exp = experiment("x'=sqrt(x)\n@ maxstor=3\ndone");
    assert!(exp.rhs(0., &[f64::NAN]).is_err());
    assert!(exp.rhs(0., &[-1.]).is_err());
    assert!(exp.rhs(0., &[]).is_err());
    assert!(exp.rhs(f64::INFINITY, &[0.]).is_err());
    assert!(exp.rhs_into(0., &[1.], &mut []).is_err());
    for (dt, steps) in [(0., 1), (-1., 1), (f64::NAN, 1), (1., usize::MAX), (1., 3)] {
        assert!(exp.integrate(dt, steps, &AtomicBool::new(false)).is_err());
    }
    assert_eq!(run(&exp, 0.125, 2).times, [0., 0.125, 0.25]);
    let exp = experiment("x'=0\n@ t0=1e30\ndone");
    assert!(exp
        .integrate(0.01, 1, &AtomicBool::new(false))
        .unwrap_err()
        .message
        .contains("time"));
}

#[test]
fn generated_expressions_agree_with_direct_evaluation() {
    // Cover a deterministic grid of independent parameters, states and times.
    for op in ["+", "-", "*", "/"] {
        let mut exp = experiment(&format!("x'=(x{op}k)*t\npar k=1\ndone"));
        for i in -8..=8 {
            for j in -8..=8 {
                let (x, k) = (f64::from(i) / 4., f64::from(j) / 4.);
                exp.set_parameter("k", k).unwrap();
                let ans = match op {
                    "+" => x + k,
                    "-" => x - k,
                    "*" => x * k,
                    _ => x / if k == 0. { 2.23e-15 } else { k },
                };
                assert_eq!(exp.rhs(1.25, &[x]).unwrap()[0], ans * 1.25);
            }
        }
    }
}
