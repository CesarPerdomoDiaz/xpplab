use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{AdaptiveOptions, Experiment, Model, Termination};

static CANCEL: AtomicBool = AtomicBool::new(false);

fn experiment(source: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(source).unwrap()))
}

#[test]
fn adaptive_dense_search_retains_post_reset_terminal_and_signed_crossings() {
    let m = experiment("x'=1\ny'=0\nz'=0\ninit y=3,z=5\nglobal -1 (x-.21)*(x-.78) {y=z;z=y}\nglobal 1 (x-.21)*(x-.78) {arret=1}\n@ dt=.2,total=1\ndone");
    let options = AdaptiveOptions {
        first_step: 1.,
        max_step: 1.,
        ..Default::default()
    };
    let run = m.dopri5(m.model().settings(), options, &CANCEL).unwrap();
    assert_eq!(run.outcome.termination, Termination::Event(2));
    assert_eq!(run.hits.len(), 2);
    for (hit, expected) in run.hits.iter().zip([0.21, 0.78]) {
        assert!((hit.time - expected).abs() < 2e-14);
    }
    assert_eq!(&run.hits[0].before[1..], &[3., 5.]);
    assert_eq!(&run.hits[0].after[1..], &[5., 5.]);
    assert_eq!(run.outcome.trajectory.times.len(), 5);
    assert!((run.outcome.trajectory.times.last().unwrap() - 0.78).abs() < 2e-14);
    let simultaneous = m
        .dopri5_simultaneous(m.model().settings(), options, &CANCEL)
        .unwrap();
    assert_eq!(&simultaneous.hits[0].after[1..], &[5., 3.]);
}

#[test]
fn resets_schedule_new_guards_and_invalidate_the_endpoint_derivative() {
    let m=experiment("x'=v\nv'=0\nq'=0\ninit v=1\nglobal 1 t-.25 {v=2}\nglobal 1 v-1.5 {q=7}\n@ dt=.25,total=1\ndone");
    let run = m
        .dopri5(
            m.model().settings(),
            AdaptiveOptions {
                first_step: 1.,
                ..Default::default()
            },
            &CANCEL,
        )
        .unwrap();
    assert_eq!(run.outcome.termination, Termination::Completed);
    assert_eq!(run.hits.len(), 2);
    assert_eq!(run.hits[0].time, run.hits[1].time);
    let traj = run.outcome.trajectory;
    assert_eq!(traj.times, [0., 0.25, 0.5, 0.75, 1.]);
    assert_eq!(&traj.values[4..6], &[2., 7.]);
    assert!((traj.values[12] - 1.75).abs() < 2e-14);
    assert_eq!(traj.rhs_evaluations, 2 + 6 * (run.accepted + run.rejected));
}

#[test]
fn adaptive_ball_matches_analytical_impacts_and_coarse_scans_have_limits() {
    let m = experiment(include_str!(
        "../../../../examples/classics/bouncing_ball.ode"
    ));
    let opts = AdaptiveOptions {
        max_step: 0.025,
        ..Default::default()
    };
    let run = m.dopri5(m.model().settings(), opts, &CANCEL).unwrap();
    assert_eq!(run.outcome.termination, Termination::Completed);
    let mut time = (2. / 9.81_f64).sqrt();
    let mut speed = time * 9.81;
    assert!(run.hits.len() > 10);
    for hit in run.hits {
        assert!((hit.time - time).abs() < 1e-10);
        assert!((hit.before[1] + speed).abs() < 1e-9);
        speed *= 0.8;
        assert!((hit.after[1] - speed).abs() < 1e-9);
        time += 2. * speed / 9.81;
    }
    assert!(time > 3.9);
    // Both positive minima and unsampled grazing contacts have no directed crossing.
    // Oscillations in a narrow unsampled peak can still escape the quadratic probe.
    for guard in [
        "(t-.271)^2",
        "(t-.271)^2+.00001",
        "1-2*exp(-((t-.271)/.00001)^2)",
    ] {
        let m = experiment(&format!(
            "x'=1\nglobal 0 {guard} {{arret=1}}\n@ dt=1,total=1\ndone"
        ));
        let single = AdaptiveOptions {
            first_step: 1.,
            max_step: 1.,
            ..Default::default()
        };
        assert!(m
            .dopri5(m.model().settings(), single, &CANCEL)
            .unwrap()
            .hits
            .is_empty());
    }
}

#[test]
fn quadratic_probe_brackets_hidden_close_pairs_respecting_direction_and_scale() {
    for (direction, expected) in [(0, 0.2601), (-1, 0.2601), (1, 0.2602)] {
        for scale in ["1e280", "1", "1e-280"] {
            let m = experiment(&format!(
                "x'=1\nglobal {direction} {scale}*(x-.2601)*(x-.2602) {{arret=1}}\n@ dt=1,total=1\ndone"
            ));
            let single = AdaptiveOptions {
                first_step: 1.,
                max_step: 1.,
                ..Default::default()
            };
            let run = m.dopri5(m.model().settings(), single, &CANCEL).unwrap();
            assert_eq!(run.outcome.termination, Termination::Event(1));
            assert!((run.hits[0].time - expected).abs() < 3e-14);
        }
    }
}
