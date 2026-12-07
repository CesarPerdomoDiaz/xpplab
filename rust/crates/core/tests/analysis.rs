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
