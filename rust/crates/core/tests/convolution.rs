use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Experiment, Model};

fn example(mode: &str, functional: bool) -> String {
    let operator = if functional {
        format!("fconv({mode},4,1,w,p0,u0,f)")
    } else {
        format!("conv({mode},4,1,w,u0)")
    };
    format!("par scale=1\ntable w % 3 10 12 scale*(t-8)\nf(pre,post)=pre+10*post\nspecial z={operator}\nu[0..3]'=z([j])\np[0..3]'=0\ninit u0=1,u1=3,u2=5,u3=7,p0=2,p1=4,p2=6,p3=8\ndone")
}

#[test]
fn raw_samples_orientation_boundaries_and_pre_post_arguments() {
    // Raw kernel [2,3,4], deliberately sampled at coordinates 10..12.
    for (mode, direct, effective_weights) in [
        ("even", [21., 31., 49., 51.], [9., 9., 9., 9.]),
        ("zero", [15., 31., 49., 31.], [7., 9., 9., 5.]),
        ("periodic", [29., 31., 49., 35.], [9., 9., 9., 9.]),
    ] {
        for functional in [false, true] {
            let mut experiment =
                Experiment::new(Arc::new(Model::parse(&example(mode, functional)).unwrap()));
            let expected: Vec<_> = direct
                .iter()
                .enumerate()
                .map(|(i, d)| {
                    d + if functional {
                        effective_weights[i] * 10. * (2. + 2. * i as f64)
                    } else {
                        0.
                    }
                })
                .collect();
            assert_eq!(
                experiment.rhs(0., experiment.initial_values()).unwrap()[..4],
                expected
            );
            experiment.set_parameter("scale", 2.).unwrap();
            assert_eq!(
                experiment.rhs(0., experiment.initial_values()).unwrap()[..4],
                expected.iter().map(|x| 2. * x).collect::<Vec<_>>()
            );
        }
    }
}

#[test]
fn bounds_invalid_dependencies_and_historical_auxiliary_cache() {
    let original = example("even", false);
    for (a, b) in [
        ("4,1,w,u0", "4,4,w,u0"),
        ("4,1,w,u0", "4,2,w,u0"),
        ("4,1,w,u0", "4,1,w,p1"),
        ("done", "aux old=z(0)\ndone"),
        ("done", "later=z(0)\ndone"),
        ("conv(even,4,1,w,u0)", "fconv(even,4,1,w,p0,u0,f)\ng=z(1)"),
    ] {
        assert!(Model::parse(&original.replace(a, b)).is_err(), "{b}");
    }
    let model = Model::parse(&original.replace("z([j])", "z([j]-0.75)+z(8)+z(-2)")).unwrap();
    let e = Experiment::new(Arc::new(model));
    assert_eq!(
        e.rhs(0., e.initial_values()).unwrap()[..4],
        [21., 21., 31., 49.]
    );
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn explicit_work_limits_preserve_default_guards_and_cancellation() {
    let model = Arc::new(
        Model::parse(include_str!("../../../../engine/xppaut/ode/kuramot100.ode")).unwrap(),
    );
    let units = model.rhs_work_units() as u64;
    let exp = Experiment::new(model.clone());
    let settings = model.settings();
    let go = AtomicBool::new(false);
    assert_eq!(units, 190_800);
    assert!(exp
        .run(settings, &go)
        .unwrap_err()
        .message
        .contains("1526400000"));
    assert!(exp
        .run_with_work_limit(settings, Some(1), &go, 4 * units - 1)
        .is_err());
    assert_eq!(
        exp.run_with_work_limit(settings, Some(1), &go, 4 * units)
            .unwrap()
            .trajectory
            .steps,
        1
    );
    assert!(exp
        .run_with_work_limit(settings, None, &go, 4_000_000_001)
        .is_err());
    let stopped = exp
        .run_with_work_limit(settings, None, &AtomicBool::new(true), 1_526_400_000)
        .unwrap();
    assert_eq!(stopped.termination, xpplab_core::Termination::Cancelled);
    assert_eq!(stopped.trajectory.steps, 0);
}
