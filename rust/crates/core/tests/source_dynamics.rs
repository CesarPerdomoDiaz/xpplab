use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Dynamics, Experiment, Model, Termination};

static CANCEL: AtomicBool = AtomicBool::new(false);
fn exp(text: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(text).unwrap()))
}

#[test]
fn logical_resources_interpolate_extrapolate_and_record_content_identity() {
    let text="#include constants.inc\ntable tab input.dat\ntable square % 3 0 2 t^2\nx'=gain*tab(x)+square(t)\ninit x=1\ndone";
    let resources = [
        (
            "constants.inc".to_owned(),
            "!gain=k+1\np k=2\n#done\nignored".to_owned(),
        ),
        ("input.dat".to_owned(), "3\n0\n2\n2\n4\n6\n".to_owned()),
    ];
    let m = Model::parse_with_resources(text, &resources).unwrap();
    assert_eq!(
        m.dependencies()["input.dat"],
        xpplab_core::source_fingerprint(resources[1].1.as_bytes())
    );
    assert_eq!(m.dependencies().len(), 2);
    let mut e = Experiment::new(Arc::new(m));
    assert_eq!(e.rhs(1.5, &[0.5]).unwrap(), [11.5]);
    e.set_parameter("k", 1.).unwrap();
    assert_eq!(e.rhs(3., &[-2.]).unwrap(), [3.]);
    assert!(Model::parse(text).is_err());
    for bad in ["../bad", "/root", "c:/path", "a\\b"] {
        assert!(
            Model::parse_with_resolver(&format!("#include {bad}\nx'=0\ndone"), |_| panic!(
                "invalid name reached resolver"
            ))
            .is_err()
        );
    }
    let cycle = [("a".to_owned(), "#include a".to_owned())];
    assert!(Model::parse_with_resources("#include a\nx'=0\ndone", &cycle).is_err());
    let failure = Model::parse_with_resources(
        "#include a\nx'=0\ndone",
        &[("a".into(), "# line\ny'=missing".into())],
    )
    .unwrap_err();
    assert_eq!(failure.line, Some(2));
    assert!(failure.to_string().contains("in a"));
}

#[test]
fn index_sums_and_derived_parameters_follow_overrides_and_set_ownership() {
    let mut e=exp("par k=2\n!gain=k*k\nx[1..3]'=gain\ninit x[1..3]=1\naux total=sum(0,2)of(shift(x1,i'))\nset high {k=3,x1=2}\ndone");
    let fresh = exp("x'=0\ndone");
    assert_eq!(e.rhs(0., &[1.; 3]).unwrap(), [4.; 3]);
    assert_eq!(e.auxiliaries_at(0., &[1., 2., 3.]).unwrap(), [6.]);
    e.apply_set("HIGH").unwrap();
    assert_eq!(e.rhs(0., e.initial_values()).unwrap(), [9.; 3]);
    assert_eq!(e.initial_values(), [2., 1., 1.]);
    assert!(fresh.model().named_sets().is_empty());
    for src in [
        "x'=sum(0,512)of(1)",
        "x'=sum(0,1)of(shift(x,i'))",
        "x'=delay(x,t+1)",
        "x'=sum(2,1)of(1)",
    ] {
        assert!(Model::parse(&format!("{src}\ndone")).is_err());
    }
}

#[test]
fn source_events_record_both_sides_and_make_assignment_order_explicit() {
    let e=exp("x'=1\ny'=0\nz'=0\ninit y=3,z=5\nglobal 1 x-.37 {y=z;z=y}\nglobal -1 .37-x {y=y+1}\nglobal 0 x-.61 {arret=1}\n@ dt=.1,total=1\ndone");
    assert_eq!(e.model().dynamics(), Dynamics::Hybrid);
    let s = e.model().settings();
    let ordered = e.source_hybrid(s, &CANCEL).unwrap();
    let simultaneous = e.source_hybrid_simultaneous(s, &CANCEL).unwrap();
    assert_eq!(ordered.hits.len(), 3);
    assert_eq!(
        ordered.hits.iter().map(|h| h.event).collect::<Vec<_>>(),
        [1, 2, 3]
    );
    assert!((ordered.hits[0].time - 0.37).abs() < 2e-15);
    assert_eq!(&ordered.hits[0].before[1..], &[3., 5.]);
    assert_eq!(&ordered.hits[0].after[1..], &[5., 5.]);
    assert_eq!(&ordered.hits[1].after[1..], &[6., 5.]);
    assert_eq!(&simultaneous.hits[0].after[1..], &[5., 3.]);
    let direct = e.run(s, &CANCEL).unwrap();
    assert_eq!(direct.termination, Termination::Event(3));
    assert!((direct.solver_time - 0.61).abs() < 2e-15);
}

#[test]
fn bouncing_ball_matches_successive_analytical_impacts_and_replays() {
    let e = exp(include_str!(
        "../../../../examples/classics/bouncing_ball.ode"
    ));
    let result = e.source_hybrid(e.model().settings(), &CANCEL).unwrap();
    assert_eq!(result.outcome.termination, Termination::Completed);
    let first = (2.0_f64 / 9.81).sqrt();
    let mut t = first;
    let mut speed = 9.81 * first;
    for hit in &result.hits {
        assert!((hit.time - t).abs() < 2e-12);
        assert!((hit.before[1] + speed).abs() < 2e-11);
        speed *= 0.8;
        assert_eq!(hit.after[0], 0.);
        assert!((hit.after[1] - speed).abs() < 2e-11);
        t += 2. * speed / 9.81;
    }
    assert!(result.hits.len() > 10 && t > 3.9);
    let replay = e.source_hybrid(e.model().settings(), &CANCEL).unwrap();
    assert_eq!(
        replay.hits.last().unwrap().time,
        result.hits.last().unwrap().time
    );
    for guard in ["(x-.25)^2", "(x-.25)*(x-.75)"] {
        let missed = exp(&format!(
            "x'=1\nglobal 0 {guard} {{arret=1}}\n@ dt=1,total=1\ndone"
        ));
        assert!(missed
            .source_hybrid(missed.model().settings(), &CANCEL)
            .unwrap()
            .hits
            .is_empty());
    }
}

#[test]
fn gillespie_source_frequencies_waiting_times_absorption_and_conservation() {
    let mut e=exp("special z=gill(0,r1,r2)\npar k=1\nr1=k\nr2=3*k\ntr'=tr+z(0)\na'=a+z(1)\nb'=b+z(2)\n@ meth=discrete,total=20000,nout=20000,bound=100000\ndone");
    assert!(e.rhs(0., e.initial_values()).is_err());
    let out = e.run(e.model().settings(), &CANCEL).unwrap();
    assert_eq!(out.termination, Termination::Completed);
    assert_eq!(&out.trajectory.values[..3], &[0., 0., 0.]);
    let y = &out.trajectory.values[3..];
    assert_eq!(y[1] + y[2], 20000.);
    assert!((y[1] / 20000. - 0.25).abs() < 0.015);
    assert!((y[0] / 20000. - 0.25).abs() < 0.01);
    e.set_parameter("k", 0.).unwrap();
    assert_eq!(
        e.run(e.model().settings(), &CANCEL)
            .unwrap()
            .trajectory
            .values,
        [0.; 6]
    );
}

#[test]
fn independent_wiener_ensemble_matches_euler_moments_and_parallel_reordering() {
    let m = Arc::new(
        Model::parse(include_str!(
            "../../../../examples/classics/ornstein_uhlenbeck.ode"
        ))
        .unwrap(),
    );
    let sample = |seed: u32| {
        let mut e = Experiment::new(m.clone());
        e.set_seed(seed).unwrap();
        let mut s = m.settings();
        s.nout = 500;
        *e.run(s, &CANCEL).unwrap().trajectory.values.last().unwrap()
    };
    let values: Vec<_> = (1..=512).map(&sample).collect();
    std::thread::scope(|scope| {
        let first = scope.spawn(|| (1..=8).rev().map(&sample).collect::<Vec<_>>());
        let second = scope.spawn(|| (9..=16).rev().map(&sample).collect::<Vec<_>>());
        assert!(first
            .join()
            .unwrap()
            .into_iter()
            .rev()
            .eq(values[..8].iter().copied()));
        assert!(second
            .join()
            .unwrap()
            .into_iter()
            .rev()
            .eq(values[8..16].iter().copied()));
    });
    let mean = values.iter().sum::<f64>() / 512.;
    let variance = values.iter().map(|x| (x - mean).powi(2)).sum::<f64>() / 511.;
    let a = 0.99_f64;
    let expected_mean = 2. * a.powi(500);
    let expected_variance = 0.25 * 0.01 * (1. - a.powi(1000)) / (1. - a * a);
    assert!((mean - expected_mean).abs() < 0.055);
    assert!((variance - expected_variance).abs() < 0.032);
}

#[test]
fn coupled_stage_relative_delays_with_parameter_lags_and_prescribed_history() {
    let mut e=exp("par lag=1\nx'=exp(lag)*delay(y,lag)\ny'=exp(.5)*delay(x,.5)\nx(0)=exp(t)\ny(0)=exp(t)\ninit x=1,y=1\n@ delay=2,ddehist=1,dt=.1,total=2\ndone");
    assert!(e.rhs(0., &[1., 1.]).is_err());
    for lag in [1., 0.025] {
        e.set_parameter("lag", lag).unwrap();
        let mut previous = f64::INFINITY;
        for dt in [0.125, 0.0625, 0.03125] {
            let mut s = e.model().settings();
            s.dt = dt;
            let out = e.run(s, &CANCEL).unwrap();
            assert_eq!(out.termination, Termination::Completed);
            let error = out
                .trajectory
                .values
                .chunks_exact(2)
                .zip(&out.trajectory.times)
                .flat_map(|(y, t)| y.iter().map(move |v| (v - t.exp()).abs()))
                .fold(0., f64::max);
            assert!(
                error < previous && error < 0.003,
                "lag={lag} dt={dt} error={error}"
            );
            previous = error;
        }
    }
    e.set_parameter("lag", 3.).unwrap();
    assert!(e.run(e.model().settings(), &CANCEL).is_err());
}
