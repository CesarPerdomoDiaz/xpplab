use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{
    analysis::periodic::{hopf, phase::locking::Drift},
    Experiment, Model,
};
static RUN: AtomicBool = AtomicBool::new(false);
fn experiment(s: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(s).unwrap()))
}

#[test]
fn three_dimensional_hopf_resolves_quadratic_feedback_under_coordinate_change() {
    // u=x+z, z relaxes toward x²+y². Suppressing z in the center
    // eigenspace would give an incorrect zero cubic coefficient.
    let mut exp = experiment(
        "par a=0,c=-1\nx=u-z\ng=a+c*z\nf=-2*(z-x*x-y*y)\nu'=g*x-2*y+f\ny'=2*x+g*y\nz'=f\ndone",
    );
    for (c, label) in [
        (-1., "supercritical"),
        (1., "subcritical"),
        (0., "unresolved"),
    ] {
        exp.set_parameter("c", c).unwrap();
        let point = hopf::analyze(&mut exp, &[0.; 3], "a", &RUN).unwrap();
        assert_eq!(point.classification, label);
        assert!((point.coefficient - c).abs() < 2e-6, "{point:?}");
        if c != 0. {
            let init =
                hopf::initialize(&mut exp, &[0.; 3], "a", 0.04, Default::default(), &RUN).unwrap();
            let [u, y, z]: [f64; 3] = init.orbit.state.try_into().unwrap();
            let r2 = (u - z).powi(2) + y * y;
            assert!(r2 > 1e-4 && (z - r2).abs() < 2e-8 && (init.parameter + c * r2).abs() < 2e-8);
            assert!((init.orbit.period - std::f64::consts::PI).abs() < 2e-7);
        }
        assert_eq!(exp.parameter_values()[0], 0.);
    }
}
#[test]
fn goodwin_hopf_agrees_with_analytic_derivatives_and_advances_a_cycle() {
    let mut exp = experiment(include_str!("../../../../examples/classics/goodwin.ode"));
    let s = 4_f64.powf(0.1);
    exp.set_parameter("a", 5. * s).unwrap();
    let hb = hopf::analyze(&mut exp, &[s; 3], "a", &RUN).unwrap();
    assert_eq!(hb.classification, "supercritical");
    assert!((hb.omega - 3_f64.sqrt()).abs() < 1e-10);
    // Independent SciPy left/right eigenvectors and exact Taylor series
    // for a/(1+z^10), documented in qualification/goodwin_hopf.py.
    assert!((hb.coefficient + 0.1543385128200975).abs() < 2e-5, "{hb:?}");
    let branch = hopf::initialize(&mut exp, &[s; 3], "a", 0.025, Default::default(), &RUN).unwrap();
    assert!(branch.parameter > 5. * s && branch.orbit.residual < 1e-8);
    assert_eq!(branch.orbit.stability, "stable");
    assert_eq!(exp.parameter_values()[0], 5. * s);
}
#[test]
fn additional_center_modes_and_cancellation_refuse_without_mutation() {
    let mut exp = experiment("par a=0\nx'=a*x-y\ny'=x+a*y\nz'=0\ndone");
    assert!(hopf::analyze(&mut exp, &[0.; 3], "a", &RUN).is_err());
    let cancel = AtomicBool::new(true);
    assert!(hopf::analyze(&mut exp, &[0.; 3], "a", &cancel).is_err());
    assert_eq!(exp.parameter_values()[0], 0.);
}
#[test]
fn normalized_cubics_resolve_three_roots_tangencies_and_grazing_at_the_seam() {
    let drift = Drift::from_odd(&[-21., -1., 1., 21.], 2., 1., 0.).unwrap();
    let locks = drift.locks(&RUN).unwrap();
    let off = 5f64.sqrt() / 6.;
    for (v, (p, s)) in locks.roots.iter().zip([
        ((1.5 - off) / 4., 1),
        (0.375, -1),
        ((1.5 + off) / 4., 1),
        (0.875, -1),
    ]) {
        assert!((v.phase - p).abs() < 1e-15 && v.stability == s);
    }
    assert_eq!(locks.roots.len(), 4);
    let tangent = Drift::from_odd(&[0., 1., 1., 0.], 2., 1., 1.125)
        .unwrap()
        .locks(&RUN)
        .unwrap();
    assert_eq!(
        (tangent.roots[0].phase, tangent.roots[0].stability),
        (0.375, 0)
    );
    let minimum = f64::from_bits(1);
    for mult in [2, 3] {
        let grid = if mult == 2 {
            [0., 1., 0., 1.]
        } else {
            [0., 1., 6., 1.]
        };
        let locks = Drift::from_odd(&grid, 2., 1., minimum)
            .unwrap()
            .locks(&RUN)
            .unwrap();
        let expected = if mult == 2 {
            minimum.sqrt() / 48_f64.sqrt()
        } else {
            minimum.cbrt() / 4.
        };
        assert!(locks.roots[0].phase.to_bits().abs_diff(expected.to_bits()) <= 1);
        assert_eq!(locks.roots[0].stability, 1);
    }
    let small = Drift::from_odd(&[0., 0.25, 0., -0.25], 2., minimum, 0.).unwrap();
    assert!(small.samples().iter().all(|v| *v == 0.));
    assert_eq!(small.locks(&RUN).unwrap().roots.len(), 2);
}
#[test]
fn scaled_integration_is_invariant_to_physical_clock_and_matches_equilibrium() {
    let grid = [0., 1., 0.8125, -0.5, -1., -0.25];
    let times = [0., 0.0625, 0.25, 1., 2.];
    let predict = |unit: f64| {
        Drift::from_odd(&grid, 2., unit, 0.125 * unit)
            .unwrap()
            .integrate(0.1953125, &times.map(|t| t / unit), &RUN)
            .unwrap()
    };
    let reference = predict(1.);
    assert!((0.025..0.026).contains(reference.last().unwrap()));
    assert_eq!(reference, predict(2f64.powi(600)));
    assert_eq!(reference, predict(2f64.powi(-600)));
    assert_eq!(
        Drift::from_odd(&[0.; 4], 1., 0., 0.)
            .unwrap()
            .integrate(0.125, &[-f64::MAX, f64::MAX], &RUN)
            .unwrap(),
        [0.125, 0.125]
    );
}
