use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Experiment, Model, RhsWorkspace, Termination};

const COUPLED:&str="x'=z+2*q\nmarkov z 2\n{0}{1}\n{1}{0}\nmarkov q 2\n{0}{z}\n{1-z}{0}\n@ meth=euler,dt=1,total=4\ndone";
const CHAIN: &str =
    "x'=0\nmarkov c 3\n{0}{.1}{.2}\n{.3}{0}{.1}\n{.2}{.2}{0}\n@ meth=euler,dt=1,total=40\ndone";
fn sample(exp: &Experiment, n: usize) -> Vec<f64> {
    exp.run_steps(exp.model().settings(), n, &AtomicBool::new(false))
        .unwrap()
        .trajectory
        .values
}

#[test]
fn all_chains_read_the_old_state_and_odes_use_the_new_state() {
    let e = Experiment::new(Arc::new(Model::parse(COUPLED).unwrap()));
    assert_eq!(
        sample(&e, 4),
        [0., 0., 0., 1., 1., 0., 3., 0., 1., 4., 1., 0., 6., 0., 1.]
    );
    assert!(e.rhs(0., e.initial_values()).is_err());
    assert!(e
        .rhs_with_workspace(
            0.,
            e.initial_values(),
            &mut [0.; 3],
            &mut RhsWorkspace::default()
        )
        .is_err());
}

#[test]
fn independent_seeds_and_exactly_absorbing_rows() {
    let shared = Arc::new(Model::parse(CHAIN).unwrap());
    let one = Experiment::new(shared);
    let mut two = one.clone();
    two.set_seed(17).unwrap();
    let a = sample(&one, 100);
    let b = sample(&two, 100);
    assert_ne!(a, b);
    std::thread::scope(|s| {
        let other = s.spawn(|| sample(&two, 100));
        assert_eq!(sample(&one, 100), a);
        assert_eq!(other.join().unwrap(), b);
    });
    let mut e = Experiment::new(Arc::new(
        Model::parse(&CHAIN.replace("{.2}{.2}{0}", "{0}{0}{0}")).unwrap(),
    ));
    e.set_initial("c", 2.).unwrap();
    assert!(e.set_initial("c", 1.3).is_err());
    assert!(sample(&e, 50).chunks_exact(2).all(|row| row[1] == 2.));
}

#[test]
fn invalid_rates_retain_the_preceding_trajectory() {
    for bad in ["1.1", "-1", "1/(t-t)*1e300"] {
        let text=format!("x'=1\nmarkov z 2\n{{0}}{{if(t<2)then(0)else({bad})}}\n{{0}}{{0}}\n@ dt=1,total=8,meth=euler\ndone");
        let e = Experiment::new(Arc::new(Model::parse(&text).unwrap()));
        let r = e
            .run(e.model().settings(), &AtomicBool::new(false))
            .unwrap();
        assert_eq!(r.termination, Termination::NumericalFailure);
        assert_eq!(r.trajectory.times, [0., 1., 2.]);
    }
}
