use std::sync::Arc;
use xpplab_core::{
    analysis::{
        branch::continue_equilibria,
        equilibrium,
        field::{planar_field, scalar_nullcline},
        jacobian,
    },
    Experiment, Model,
};

fn experiment(src: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(src).unwrap()))
}

#[test]
fn analytical_linear_spectra_and_failures() {
    for (field, expected, stability) in [
        ("x'=-2*x-y\ny'=x-2*y", [(-2., 1.), (-2., -1.)], "stable"),
        ("x'=3*x+y\ny'=3*y", [(3., 0.), (3., 0.)], "unstable"),
        ("x'=-2*x\ny'=y", [(-2., 0.), (1., 0.)], "saddle"),
        (
            "x'=y\ny'=-x",
            [(0., 1.), (0., -1.)],
            "nonhyperbolic_or_unresolved",
        ),
    ] {
        let exp = experiment(&format!("{field}\ninit x=1,y=2\ndone"));
        let eq = equilibrium(&exp, exp.initial_values(), 1e-10).unwrap();
        assert_eq!(eq.stability, stability);
        for (z, w) in eq.eigenvalues.iter().zip(expected) {
            assert!(
                (z.0 - w.0).abs() < 2e-8 && (z.1 - w.1).abs() < 1e-8,
                "{z:?} vs {w:?}"
            );
        }
        assert!(eq.residual <= 1e-10);
    }
    for src in [
        "x'=1+x*x\ndone",
        "x'=1\ndone",
        "x'=t-x\ndone",
        "x(t+1)=x\n@ meth=discrete\ndone",
    ] {
        let exp = experiment(src);
        assert!(equilibrium(&exp, &[0.], 1e-10).is_err());
    }
    let flat = experiment("x'=x+y-1\ny'=x+y-2\ndone");
    assert!(equilibrium(&flat, &[0., 0.], 1e-11).is_err());
    let exp = experiment("x'=x*y\ny'=x*x-y\ndone");
    let j = jacobian(&exp, 0., &[2., 3.]).unwrap();
    for (a, b) in j.iter().flatten().zip([3., 2., 4., -1.]) {
        assert!((a - b).abs() < 1e-9);
    }
    assert!(jacobian(&exp, 0., &[]).is_err());
}

#[test]
fn nullclines_and_direction_vectors_use_physical_coordinates() {
    let exp = experiment("x'=2*x-y\ny'=1-x-y\ndone");
    let field = planar_field(&exp, 0., [-1., 2.], [-1., 2.], 12).unwrap();
    assert_eq!(field.vectors.len(), 169);
    assert!(!field.segments.is_empty() && field.flat_triangles.is_empty());
    for (component, a, b) in field.segments {
        for [x, y] in [a, b] {
            assert!([2. * x - y, 1. - x - y][component].abs() < 1e-12);
        }
    }
    let scalar = experiment("x'=x*x-2\ndone");
    let roots = scalar_nullcline(&scalar, 0., [-2., 2.], 13, 1e-12).unwrap();
    assert_eq!(roots.len(), 2);
    assert!((roots[0] + 2f64.sqrt()).abs() < 1e-12 && (roots[1] - 2f64.sqrt()).abs() < 1e-12);
    let zero = experiment("x'=0\ny'=1\ndone");
    assert_eq!(
        planar_field(&zero, 0., [0., 1.], [0., 1.], 2)
            .unwrap()
            .flat_triangles
            .len(),
        8
    );
}

#[test]
fn scalar_and_planar_folds_reverse_parameter_direction_and_stability() {
    for model in [
        "par mu=1\nx'=mu-x*x\ninit x=1\ndone",
        "par mu=1\nx'=mu-x*x\ny'=-y+x\ninit x=1,y=1\ndone",
    ] {
        let mut exp = experiment(model);
        let points = continue_equilibria(&mut exp, "mu", -0.05, 85, 1e-10).unwrap();
        assert_eq!(exp.parameter_values(), &[1.]);
        assert_eq!(points.len(), 86);
        assert!(
            points
                .iter()
                .map(|p| p.parameter)
                .fold(f64::INFINITY, f64::min)
                < 0.001
        );
        assert!(points.last().unwrap().equilibrium.state[0] < -1.);
        assert!(points.windows(2).any(|p| p[1].parameter > p[0].parameter));
        assert!(points
            .iter()
            .all(|p| (p.parameter - p.equilibrium.state[0].powi(2)).abs() < 1.1e-10));
        assert_eq!(points[0].equilibrium.stability, "stable");
        assert_ne!(points.last().unwrap().equilibrium.stability, "stable");
    }
}
#[test]
fn autonomous_equilibria_ignore_purely_observational_time_dependencies() {
    // All fixed expressions still evaluate numerically. Autonomy follows the
    // RHS dependency graph, including nested function calls and fixed references.
    let e = experiment("stamp(a)=a+t\nh=stamp(x)\nx'=-x\naux q=h\ndone");
    assert!(!e.model().uses_time());
    assert_eq!(equilibrium(&e, &[1.], 1e-10).unwrap().stability, "stable");
    let e = experiment("stamp(a)=a+t\nh=stamp(x)\nf(a)=h+a\nx'=f(x)\ndone");
    assert!(e.model().uses_time());
    assert!(equilibrium(&e, &[0.], 1e-10).is_err());
}

#[test]
fn continuation_reports_unrepresentable_arclength_and_restores_parameter() {
    let mut exp = experiment("par mu=1\nx'=mu-x\ninit x=1\ndone");
    let err = continue_equilibria(&mut exp, "mu", 1e-30, 3, 1e-10).unwrap_err();
    assert!(err.to_string().contains("cannot advance"));
    assert_eq!(exp.parameter_values(), &[1.]);
}

#[test]
fn grid_budget_counts_nested_calls_in_fixed_expressions() {
    let mut source = String::from("a0(v)=v+1\n");
    for i in 1..=5 {
        let p = i - 1;
        source.push_str(&format!(
            "a{i}(v)=a{p}(v)+a{p}(v)+a{p}(v)+a{p}(v)+a{p}(v)\n"
        ));
    }
    source.push_str("f=a5(x)\nx'=f\ny'=0\ndone");
    let exp = experiment(&source);
    let err = planar_field(&exp, 0., [0., 1.], [0., 1.], 128).unwrap_err();
    assert!(err.to_string().contains("work budget"));
    assert_eq!(
        planar_field(&exp, 0., [0., 1.], [0., 1.], 1)
            .unwrap()
            .vectors
            .len(),
        4
    );
}
#[test]
fn scalar_crossings_remain_localized_when_the_field_is_rescaled() {
    let tol = 1e-10;
    for scale in ["1", "1e-14", "-1e-14", "1e6"] {
        let exp = experiment(&format!("x'={scale}*(x-0.3)\ndone"));
        let roots = scalar_nullcline(&exp, 0., [0., 1.], 1, tol).unwrap();
        assert_eq!(roots.len(), 1, "scale {scale}");
        assert!((roots[0] - 0.3).abs() <= tol, "{scale} gave {roots:?}");
        assert!(exp.rhs(0., &roots).unwrap()[0].abs() <= tol);
    }

    // Two roots on mesh nodes and one non-grid crossing. Report each once.
    let exp = experiment("x'=1e-14*x*(x-0.3)*(x-1)\ndone");
    let roots = scalar_nullcline(&exp, 0., [0., 1.], 8, tol).unwrap();
    assert_eq!(roots.len(), 3);
    assert_eq!((roots[0], roots[2]), (0., 1.));
    assert!((roots[1] - 0.3).abs() <= tol);

    // A narrow bracket alone is insufficient at a sign jump.
    let jump = experiment("x'=if(x>0.3)then(1)else(-1)\ndone");
    assert!(scalar_nullcline(&jump, 0., [0., 1.], 1, tol)
        .unwrap()
        .is_empty());
}

#[test]
fn scalar_zero_interval_is_reported_as_unresolved() {
    let exp = experiment("x'=0\ndone");
    assert!(scalar_nullcline(&exp, 0., [-1., 1.], 4, 1e-10)
        .unwrap_err()
        .to_string()
        .contains("isolated roots"));
}

#[test]
fn observation_work_includes_nested_calls_and_depends_on_sampling() {
    use std::sync::atomic::AtomicBool;
    let mut source = String::from("a0(v)=v+1\n");
    for i in 1..=5 {
        let p = i - 1;
        source.push_str(&format!(
            "a{i}(v)=a{p}(v)+a{p}(v)+a{p}(v)+a{p}(v)+a{p}(v)\n"
        ));
    }
    source.push_str("x'=0\naux q=a5(x)\n@ bound=1000000,maxstor=10000\ndone");
    let e = experiment(&source);
    let mut s = e.model().settings();
    let cancel = AtomicBool::new(false);
    assert!(e
        .run_steps(s, 9000, &cancel)
        .unwrap_err()
        .to_string()
        .contains("work limit"));
    s.nout = 9000;
    let r = e.run_steps(s, 9000, &cancel).unwrap();
    assert_eq!(r.trajectory.auxiliary_values, [3125., 3125.]);
}
#[test]
fn discontinuities_and_corners_do_not_report_spurious_equilibrium_stability() {
    for s in [
        "x'=if(x>0)then(-1)else(x)\ndone",
        "x'=-2*x+abs(x)\ndone",
        "x'=sign(x)*sqrt(abs(x))\ndone",
    ] {
        let e = experiment(s);
        let err = equilibrium(&e, &[0.], 1e-10).unwrap_err();
        assert!(err.to_string().contains("one-sided derivatives"), "{err}");
    }
    let smooth = experiment("x'=x*x\ndone");
    assert_eq!(
        equilibrium(&smooth, &[0.], 1e-10).unwrap().stability,
        "nonhyperbolic_or_unresolved"
    );
}

#[test]
fn scalar_scan_distinguishes_small_jumps_repeated_zeros_and_near_misses() {
    use xpplab_core::analysis::field::scan_scalar;
    let scan = |expression: &str| {
        let e = experiment(&format!("x'={expression}\ndone"));
        scan_scalar(&e, 0., [0., 1.], 8, 1e-10).unwrap()
    };
    for expression in [
        "if(x>0.3)then(1e-16)else(-1e-14)",
        "1e-14*(heav(x-.3)-.5)",
        "if(x<.3)then(x-.3-1e-14)else(x-.3+1e-14)",
        "1e-30/(x*x-.1)",
        // The XPPAUT evaluator regularizes an exact zero divisor. The
        // finite value at x = 0.3 must still fail the decay test.
        "1e-30/(x-.3)",
    ] {
        let s = scan(expression);
        assert!(s.roots.is_empty(), "{expression}: {s:?}");
        assert_eq!(s.unresolved_crossings.len(), 1);
    }
    for expression in ["(x-.3)^2", "-(x-.3)^4", "1e-18*(x-.3)^2", "abs(x-.3)"] {
        let s = scan(expression);
        assert_eq!(s.roots, vec![0.3], "{expression}: {s:?}");
        assert!(s.possible_contacts.is_empty());
    }
    let s = scan("(x-.3)^2+1e-18");
    assert!(s.roots.is_empty());
    assert_eq!(s.possible_contacts.len(), 1);
    assert!((s.possible_contacts[0].0 - 0.3).abs() < 1e-9);
    assert!(s.possible_contacts[0].1 > 0.);
    let pair = scan("(x-.292)*(x-.318)");
    assert!(pair.roots.is_empty());
    assert_eq!(pair.unresolved_crossings.len(), 2);
}

#[test]
fn isolated_sample_requires_decay_on_both_sides_of_an_exact_zero() {
    use xpplab_core::analysis::field::scan_scalar;
    for cells in [1, 8, 13] {
        for field in [
            "sign(x-.5)",
            "1e-18*sign(x-.5)",
            "if(x>.5)then(1)else(x-.5)",
            "if(abs(x-.5)<.001)then(0)else(sign(x-.5))",
        ] {
            let exp = experiment(&format!("x'={field}\ndone"));
            let s = scan_scalar(&exp, 0., [0., 1.], cells, 1e-10).unwrap();
            assert!(s.roots.is_empty(), "{field}, {cells}: {s:?}");
            assert_eq!(s.unresolved_zeros, [0.5], "{field}, {cells}: {s:?}");
        }
    }
    for field in ["(x-.5)/(x-.5)", "1e-15*(x-.5)/(x-.5)"] {
        let exp = experiment(&format!("x'={field}\ndone"));
        let s = scan_scalar(&exp, 0., [0., 1.], 8, 1e-10).unwrap();
        assert!(s.roots.is_empty());
        assert_eq!(s.unresolved_zeros, [0.5]);
    }
    let exp = experiment("x'=x*(x-.5)^2*(1-x)\ndone");
    let s = scan_scalar(&exp, 0., [0., 1.], 8, 1e-10).unwrap();
    assert_eq!(s.roots, [0., 0.5, 1.]);
    assert!(s.unresolved_zeros.is_empty());
}
