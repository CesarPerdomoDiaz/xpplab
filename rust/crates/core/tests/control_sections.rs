use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{
    analysis::{control::linearize_mimo, section::poincare},
    Experiment, Model,
};

fn exp(source: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(source).unwrap()))
}

#[test]
fn combined_channels_can_reach_and_observe_independent_modes() {
    let mut study = exp("par u=0,v=0\nx'=-x+u\ny'=-y+v\ndone");
    let single = linearize_mimo(&mut study, &["u"], &["x"]).unwrap();
    assert_eq!(
        (single.controllability_rank, single.observability_rank),
        (1, 1)
    );
    let both = linearize_mimo(&mut study, &["u", "v"], &["y", "x"]).unwrap();
    assert_eq!((both.controllability_rank, both.observability_rank), (2, 2));
    let (a, b) = both.frequency_response(1.).unwrap();
    assert_eq!(a, [vec![0., 0.5], vec![0.5, 0.]]);
    assert_eq!(b, [vec![0., -0.5], vec![-0.5, 0.]]);
    assert!(linearize_mimo(&mut study, &["u", "U"], &["x"]).is_err());
    let mut marginal = exp("p k=1\nx'=k\ndone");
    assert!(linearize_mimo(&mut marginal, &["k"], &["x"])
        .unwrap()
        .frequency_response(0.)
        .is_err());
}

#[test]
fn finite_large_actuators_preserve_the_rank_of_a_shared_input() {
    let mut study = exp("par u=0\nx'=1.4e308*u\ny'=1.4e308*u\ndone");
    let system = linearize_mimo(&mut study, &["u"], &["x", "y"]).unwrap();
    assert_eq!(system.controllability_rank, 1);
    assert_eq!(system.observability_rank, 2);
}

#[test]
fn isolated_exact_crossing_and_grazing_are_distinguished() {
    let token = AtomicBool::new(false);
    let tangent = exp("x'=2*(t-1)\ninit x=1\n@ dt=.5,total=2\ndone");
    for rising in [false, true] {
        assert!(
            poincare(&tangent, tangent.model().settings(), 0, 0., rising, &token)
                .unwrap()
                .times
                .is_empty()
        );
    }
    let clock = exp("x'=1\ninit x=-1\n@ dt=.5,total=2\ndone");
    let hit = poincare(&clock, clock.model().settings(), 0, 0., true, &token).unwrap();
    assert_eq!(hit.times, [1.]);
    assert_eq!(hit.mean_period, None);
    assert_eq!(hit.states, [vec![0.]]);
}
