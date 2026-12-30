use std::{
    f64::consts::TAU,
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{continue_orbits, resume_orbits, BranchOptions, Restart, ShootingOptions},
    Experiment, Model,
};
#[test]
fn segmented_run_matches_uninterrupted_across_fold_and_rejects_bad_checkpoint() {
    let source = "par a=-.2\ns=x*x+y*y\ng=a+s-s*s\nx'=g*x-y\ny'=x+g*y\ndone";
    let mut exp = Experiment::new(Arc::new(Model::parse(source).unwrap()));
    let seed = [((1. + 0.2f64.sqrt()) / 2.).sqrt(), 0.];
    let opts = |points| BranchOptions {
        shooting: ShootingOptions {
            steps: 128,
            tolerance: 1e-10,
            ..Default::default()
        },
        ds: -0.02,
        points,
    };
    let cancel = AtomicBool::new(false);
    let whole = continue_orbits(&mut exp, &seed, TAU, "a", opts(18), &cancel).unwrap();
    let prefix = continue_orbits(&mut exp, &seed, TAU, "a", opts(6), &cancel).unwrap();
    let last = prefix.points.last().unwrap();
    let mut restart = Restart {
        state: last.state.clone(),
        period: last.period,
        parameter: last.parameter,
        phase_anchor: prefix.phase_anchor,
        phase_normal: prefix.phase_normal,
        tangent: last.tangent.clone().unwrap(),
        next_step: last.next_step.unwrap(),
    };
    let tail = resume_orbits(&mut exp, "a", &restart, opts(13), &cancel).unwrap();
    assert_eq!(tail.termination, "completed");
    assert_eq!(tail.points.len(), 13);
    for (a, b) in tail.points.iter().zip(&whole.points[5..]) {
        assert_eq!(a.period, b.period);
        assert_eq!(a.state, b.state);
        assert_eq!(a.parameter, b.parameter);
        assert_eq!(a.tangent, b.tangent);
        assert_eq!(a.next_step, b.next_step);
    }
    assert_eq!(exp.parameter_values()[0], -0.2);
    restart.state[0] += 0.01;
    assert!(resume_orbits(&mut exp, "a", &restart, opts(3), &cancel).is_err());
    restart.state[0] -= 0.01;
    restart.tangent.rotate_left(1);
    assert!(resume_orbits(&mut exp, "a", &restart, opts(3), &cancel).is_err());
}

#[test]
fn fresh_and_restarted_single_shooting_do_not_repeat_a_stationary_predictor() {
    let source = "par a=1\ng=a-(x*x+y*y)\nx'=g*x-y\ny'=x+g*y\ninit x=1,y=0\ndone";
    let mut exp = Experiment::new(Arc::new(Model::parse(source).unwrap()));
    let seed = [1., 0.];
    let opts = BranchOptions {
        shooting: ShootingOptions {
            tolerance: 1e-10,
            ..Default::default()
        },
        ds: 1e-50,
        points: 5,
    };
    let go = AtomicBool::new(false);
    let prefix = continue_orbits(&mut exp, &seed, TAU, "a", opts, &go).unwrap();
    let first = &prefix.points[0];
    assert_eq!(first.stability, "stable");
    let checkpoint = Restart {
        state: first.state.clone(),
        period: first.period,
        parameter: first.parameter,
        phase_anchor: prefix.phase_anchor.clone(),
        phase_normal: prefix.phase_normal.clone(),
        tangent: first.tangent.clone().unwrap(),
        next_step: first.next_step.unwrap(),
    };
    let tail = resume_orbits(&mut exp, "a", &checkpoint, opts, &go).unwrap();
    for branch in [prefix, tail] {
        assert_eq!(branch.termination, "correction_failure");
        assert!(branch.message.unwrap().contains("coordinate precision"));
        assert_eq!(branch.points.len(), 1);
        assert!(branch.fold_brackets.is_empty());
        assert!(branch.special_points.is_empty());
    }
    assert_eq!(exp.parameter_values(), [1.]);
}
