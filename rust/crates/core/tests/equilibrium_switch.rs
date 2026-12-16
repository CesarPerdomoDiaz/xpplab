//! Signed daughter branches, isolated modes, numerical refusals and replay.
use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{
    analysis::branch::{
        switch::{switch_equilibrium, SwitchOptions, SwitchReport},
        trace_branch,
    },
    Experiment, Model,
};

static GO: AtomicBool = AtomicBool::new(false);

fn model(rhs: &str) -> Experiment {
    let source = format!("par a=-.4\nx'={rhs}\ndone\n");
    Experiment::new(Arc::new(Model::parse(&source).unwrap()))
}

fn options() -> SwitchOptions {
    SwitchOptions {
        candidate: 0.,
        radius: 0.01,
        amplitude: 0.04,
        ds: 0.025,
        points: 12,
        tolerance: 1e-10,
    }
}

fn run(exp: &Experiment, slope: Option<&[f64]>, settings: SwitchOptions) -> SwitchReport {
    switch_equilibrium(exp, "a", slope, settings, &GO).unwrap()
}

fn close(a: f64, b: f64, tol: f64) {
    assert!((a - b).abs() <= tol, "{a} ≠ {b}, tolerance {tol}");
}

fn completed(out: &SwitchReport, family: &str) {
    assert_eq!(out.termination, "completed", "{:?}", out.message);
    assert_eq!(out.family, Some(family));
    assert_eq!(out.parent_samples.len(), 7);
    assert_eq!(out.coefficients.len(), 3);
    assert_eq!(out.probes.len(), 6);
    assert_eq!(out.arms.len(), 2);
    assert_eq!(out.paired_work.len(), out.options.points);
    assert_eq!(out.paired_work.last(), Some(&out.work_units));
    assert!(out.paired_work.windows(2).all(|p| p[0] < p[1]));
    for (arm, sign) in out.arms.iter().zip([-1_i8, 1]) {
        assert_eq!(arm.sign, sign);
        assert_eq!(arm.termination, "completed");
        assert_eq!(arm.points.len(), out.options.points);
        assert_eq!(arm.points[0].step_size, 0.);
        for p in &arm.points {
            assert!(p.equilibrium.residual <= out.options.tolerance);
            close(p.tangent.iter().map(|t| t * t).sum(), 1., 1e-14);
        }
    }
}

#[test]
fn both_parameter_directions_are_independent_of_kernel_orientation() {
    for (rhs, order, factor, stability) in [
        ("x*(a-x*x)", 2, 1., "stable"),
        ("x*(a+x*x)", 2, -1., "unstable"),
        ("x*(a-x)", 1, 1., "stable"),
        ("x*(a+x)", 1, -1., "unstable"),
    ] {
        let exp = model(rhs);
        let out = run(&exp, None, options());
        let family = if order == 2 {
            "pitchfork_like"
        } else {
            "transcritical_like"
        };
        completed(&out, family);
        assert_eq!(exp.parameter_values(), &[-0.4]);
        assert_eq!(exp.initial_values(), &[0.]);
        let c = out.critical.unwrap();
        assert_eq!(c.sample.parameter, 0.);
        assert_eq!(c.right, vec![1.]);
        assert_eq!(c.left, vec![1.]);
        for probe in &out.probes {
            close(probe.parameter_ratio, 1., 1e-9);
            close(probe.mode_ratio, 1., 1e-9);
        }
        for arm in &out.arms {
            let sign = arm.sign as f64;
            let direction = factor * sign.powi(order);
            assert_eq!(arm.parameter_direction as f64, direction);
            let denominator = if order == 2 { 1. } else { 2_f64.sqrt() };
            close(arm.tangent_at_crossing[0], sign / denominator, 1e-14);
            close(
                arm.tangent_at_crossing[1],
                if order == 2 {
                    0.
                } else {
                    direction / denominator
                },
                1e-14,
            );
            let mut last = 0.;
            for p in &arm.points {
                let x = p.equilibrium.state[0];
                assert!(x * sign > last);
                last = x * sign;
                close(p.parameter, factor * x.powi(order), 2e-9);
                close(
                    p.tangent[1],
                    p.tangent[0] * order as f64 * factor * x.powi(order - 1),
                    1e-7,
                );
                close(
                    p.equilibrium.eigenvalues[0].0,
                    -(order as f64) * p.parameter,
                    3e-9,
                );
                let label = if order == 2 || sign > 0. {
                    stability
                } else if stability == "stable" {
                    "unstable"
                } else {
                    "stable"
                };
                assert_eq!(p.equilibrium.stability, label);
            }
        }
    }
}

#[test]
fn moving_parent_and_off_center_crossing_use_physical_tangents() {
    let mut exp = model("(x-2*a)*(a-.003-(x-2*a)^2)");
    exp.set_initial("x", -0.8).unwrap();
    let wrong = run(&exp, None, options());
    assert_eq!(wrong.stage, "parent");
    assert!(wrong.arms.is_empty());
    let out = run(&exp, Some(&[2.]), options());
    completed(&out, "pitchfork_like");
    let c = out.critical.unwrap();
    close(c.sample.parameter, 0.003, 2e-14);
    close(c.sample.state[0], 0.006, 4e-14);
    assert!(c.width < 2e-14);
    for arm in out.arms {
        assert_eq!(arm.parameter_direction, 1);
        for p in arm.points {
            let u = p.equilibrium.state[0] - 2. * p.parameter;
            close(p.parameter, 0.003 + u * u, 2e-9);
            assert!(u * arm.sign as f64 > 0.);
        }
    }
    let mut diagonal = model("x*(a-x)");
    diagonal.set_initial("x", -0.4).unwrap();
    let out = run(&diagonal, Some(&[1.]), options());
    completed(&out, "transcritical_like");
    for arm in out.arms {
        assert_eq!(arm.parameter_direction, -arm.sign);
        close(arm.tangent_at_crossing[0], 0., 1e-12);
        close(arm.tangent_at_crossing[1], -(arm.sign as f64), 1e-12);
        for p in arm.points {
            close(p.equilibrium.state[0], 0., 1e-12);
        }
    }
}

#[test]
fn reduction_includes_range_correction_and_nonorthogonal_null_vectors() {
    let out = run(&model("a*x-x*y\ny'=-y+x*x"), None, options());
    completed(&out, "pitchfork_like");
    for coefficient in &out.coefficients {
        close(coefficient.cubic, -1., 1e-8);
        close(coefficient.secant_cubic, -1., 1e-8);
    }
    for p in out.arms.iter().flat_map(|arm| &arm.points) {
        let state = &p.equilibrium.state;
        close(state[1], state[0] * state[0], 1e-10);
        close(p.parameter, state[1], 2e-9);
    }
    let shear = run(&model("x*(a-x*x)+y\ny'=-y"), None, options());
    completed(&shear, "pitchfork_like");
    let c = shear.critical.unwrap();
    assert_eq!(c.right, vec![1., 0.]);
    assert_eq!(c.left, vec![1., 1.]);
    let unstable = run(&model("x*(a-x*x)\ny'=y"), None, options());
    completed(&unstable, "pitchfork_like");
    assert_eq!(unstable.critical.unwrap().sample.unstable_complement, 1);
    assert!(unstable
        .arms
        .iter()
        .flat_map(|a| &a.points)
        .all(|p| p.equilibrium.stability == "saddle"));
}

#[test]
fn ambiguous_families_never_publish_a_single_sided_success() {
    for (rhs, stage) in [
        ("a-x*x", "parent"),
        ("x*(a-x*x)+1e-13", "parent"),
        ("x*(a-abs(x))", "parent"),
        ("x*(a*a-x*x)", "parent"),
        ("x*(a-x*x)\ny'=y*(a-y*y)", "parent"),
        ("x*a+y\ny'=a*y", "parent"),
        ("x*(a-x*x)\ny'=-z\nz'=y", "parent"),
        ("x*(a*a*a-x*x)", "kernel"),
        ("x*(a-.008-x*x)", "kernel"),
        ("x*(a-x*x)+25*y\ny'=-y", "kernel"),
        ("x*(a-x*x*x*x)", "reduction"),
        ("x*(a-1e-8*x-x*x)", "reduction"),
        ("a*x", "reduction"),
        ("x*(a-x*x)\ny'=(x-.025)*y", "daughter_correction"),
        ("x*(a-x*x+20*a*x)", "daughter_correction"),
    ] {
        let out = run(&model(rhs), None, options());
        assert_eq!(out.termination, "unresolved", "{rhs} {:?}", out.message);
        assert_eq!(out.stage, stage, "{rhs} {:?}", out.message);
        assert!(out.family.is_none() && out.arms.is_empty() && out.paired_work.is_empty());
        assert!(out.message.is_some());
    }
}

#[test]
fn continuation_keeps_valid_prefix_when_only_one_arm_loses_regularity() {
    let exp = model("x*(a-x*x)\ny'=(x-.125)*y");
    let out = run(
        &exp,
        None,
        SwitchOptions {
            points: 25,
            ..options()
        },
    );
    assert_eq!(out.termination, "partial", "{:?}", out.message);
    assert_eq!(out.arms[0].termination, "completed");
    assert_eq!(out.arms[0].points.len(), 25);
    let stopped = &out.arms[1];
    assert_eq!(stopped.termination, "correction_failure");
    assert!(stopped
        .message
        .as_ref()
        .unwrap()
        .contains("unstable dimension"));
    assert_eq!(out.paired_work.len(), stopped.points.len());
    assert!(stopped.points.len() > 2);
    assert!(stopped
        .points
        .iter()
        .all(|p| p.equilibrium.state[0] < 0.125));
    let domain = run(
        &model("x*(a-x*x)*sqrt(.04-x*x)"),
        None,
        SwitchOptions {
            points: 32,
            ..options()
        },
    );
    assert_eq!(domain.termination, "partial");
    for arm in domain.arms {
        assert!(!arm.points.is_empty() && arm.points.len() < 32);
        assert!(arm.message.is_some());
        assert!(arm
            .points
            .iter()
            .all(|p| p.equilibrium.state[0].abs() < 0.2));
    }
}

#[test]
fn saved_regular_endpoint_also_starts_an_ordinary_trace() {
    let mut exp = model("x*(a-x*x)");
    let out = run(&exp, None, options());
    for arm in out.arms {
        let point = &arm.points[4];
        exp.set_initial("x", point.equilibrium.state[0]).unwrap();
        exp.set_parameter("a", point.parameter).unwrap();
        let other = trace_branch(
            &mut exp,
            "a",
            options().ds,
            6,
            options().tolerance,
            false,
            Some(&point.tangent),
        )
        .unwrap();
        assert_eq!(other.points.len(), 7);
        for (resumed, expected) in other.points.iter().zip(&arm.points[4..]) {
            close(resumed.parameter, expected.parameter, 2e-13);
            close(
                resumed.equilibrium.state[0],
                expected.equilibrium.state[0],
                2e-13,
            );
        }
    }
}

#[test]
fn invalid_controls_and_cancelled_requests_cannot_mutate_the_experiment() {
    let exp = model("x*(a-x*x)");
    for opts in [
        SwitchOptions {
            candidate: f64::NAN,
            ..options()
        },
        SwitchOptions {
            radius: 0.,
            ..options()
        },
        SwitchOptions {
            amplitude: f64::INFINITY,
            ..options()
        },
        SwitchOptions {
            ds: -0.01,
            ..options()
        },
        SwitchOptions {
            points: 129,
            ..options()
        },
        SwitchOptions {
            tolerance: 1e-15,
            ..options()
        },
    ] {
        assert!(switch_equilibrium(&exp, "a", None, opts, &GO).is_err());
    }
    for slope in [&[][..], &[1., 2.], &[f64::NAN]] {
        assert!(switch_equilibrium(&exp, "a", Some(slope), options(), &GO).is_err());
    }
    for rhs in ["t*x", "a*x\nglobal 1 x-1 {x=0}", "a*x\n@ meth=discrete"] {
        assert!(
            switch_equilibrium(&model(rhs), "a", None, options(), &GO).is_err(),
            "{rhs}"
        );
    }
    let cancelled = switch_equilibrium(&exp, "a", None, options(), &AtomicBool::new(true)).unwrap();
    assert_eq!(cancelled.termination, "cancelled");
    assert_eq!(cancelled.work_units, 0);
    assert!(cancelled.arms.is_empty());
    assert_eq!(exp.parameter_values(), &[-0.4]);
    assert_eq!(exp.initial_values(), &[0.]);
}
