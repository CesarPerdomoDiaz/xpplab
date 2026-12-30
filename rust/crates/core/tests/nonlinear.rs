use std::{
    f64::consts::TAU,
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::{
        lyapunov::{measure, Options},
        periodic::{phase::response, ShootingOptions},
    },
    Experiment, Model,
};
static RUN: AtomicBool = AtomicBool::new(false);
fn model(src: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(src).unwrap()))
}
fn close(x: f64, y: f64, tol: f64) {
    assert!((x - y).abs() < tol, "{x} vs {y} ({tol})");
}

#[test]
fn qr_maps_iterate_and_forced_flows_use_physical_time() {
    let exp = model("x(t+1)=.8*x\ny(t+1)=-1.2*y\ndone");
    let opts = Options {
        duration: 63.,
        transient: 53.,
        step: 1.,
        interval: 4.,
    };
    let m = measure(&exp, opts, &RUN).unwrap();
    let last = m.rows.last().unwrap();
    assert_eq!(last.elapsed, 63.);
    assert_eq!(m.steps, 116);
    close(last.rates[0], 1.2f64.ln(), 1e-10);
    close(last.rates[1], 0.8f64.ln(), 1e-10);
    assert_eq!(last.mean_divergence, None);
    // Both map tangent growth rates are representable even though summing the
    // diagonal would overflow. Flow divergence has no role for a map.
    let large = model("x(t+1)=1e308*x\ny(t+1)=1e308*y\ninit x=0,y=0\ndone");
    let one = measure(
        &large,
        Options {
            duration: 1.,
            transient: 0.,
            interval: 1.,
            step: 1.,
        },
        &RUN,
    )
    .unwrap();
    for v in &one.rows[0].rates {
        close(*v, 1e308f64.ln(), 1e-10);
    }
    assert!(measure(
        &exp,
        Options {
            interval: 0.25,
            ..opts
        },
        &RUN
    )
    .is_err());
    let exp = model("x'=(-.2+.02*t)*x\ninit x=0\n@ t0=3\ndone");
    let s = measure(
        &exp,
        Options {
            duration: 7.11,
            transient: 1.25,
            interval: 0.6,
            step: 0.025,
        },
        &RUN,
    )
    .unwrap();
    for row in &s.rows {
        let exact = -0.2 + 0.02 * (3. + 1.25 + row.elapsed / 2.);
        close(row.rates[0], exact, 1e-10);
        close(row.mean_divergence.unwrap(), exact, 1e-12);
    }
    assert_eq!(s.rows.last().unwrap().elapsed, 7.11);
}
#[test]
fn qr_neutral_linear_rate_and_rank_collapse() {
    let exp = model("a'=.25*a\nb'=0\nc'=-.5*c\nd'=-d\ne'=-2*e\ninit a=0,b=0,c=0,d=0,e=0\ndone");
    let s = measure(
        &exp,
        Options {
            duration: 160.,
            transient: 20.,
            step: 0.025,
            interval: 1.,
        },
        &RUN,
    )
    .unwrap();
    let last = s.rows.last().unwrap();
    for (x, w) in last.rates.iter().zip([0.25, 0., -0.5, -1., -2.]) {
        close(*x, w, 5e-7);
    }
    close(last.mean_divergence.unwrap(), -3.25, 1e-11);
    let exp = model("x(t+1)=0\ndone");
    assert!(measure(
        &exp,
        Options {
            duration: 4.,
            transient: 0.,
            step: 1.,
            interval: 1.
        },
        &RUN
    )
    .unwrap_err()
    .message
    .contains("collapsed"));
}
#[test]
fn qr_respects_limits_and_preserves_a_valid_prefix() {
    let exp = model("x'=x\ninit x=1\n@ bound=2\ndone");
    let opts = Options {
        duration: 3.,
        transient: 0.,
        step: 0.01,
        interval: 0.1,
    };
    let s = measure(&exp, opts, &RUN).unwrap();
    assert_eq!(s.termination, "numerical_failure");
    close(s.rows.last().unwrap().elapsed, 0.6, 1e-12);
    let cancelled = measure(&exp, opts, &AtomicBool::new(true)).unwrap();
    assert_eq!(cancelled.termination, "cancelled");
    assert!(cancelled.rows.is_empty());
    assert_eq!(cancelled.steps, 0);
    assert_eq!(cancelled.evaluations, 0);
    assert!(measure(
        &exp,
        Options {
            duration: f64::MAX,
            ..opts
        },
        &RUN
    )
    .is_err());
}
#[test]
fn logarithmic_isochrons_and_diffusive_phase_locks() {
    let mut exp = model(include_str!("../../../../tests/models/lambda_omega.ode"));
    exp.set_parameter("w", 1.5).unwrap();
    let prc = response(&exp, &[1., 0.], TAU / 1.5, ShootingOptions::default(), &RUN).unwrap();
    for (z, x) in prc.adjoint.iter().zip(&prc.orbit.samples) {
        close(z[0], (-1.5 * x[0] - x[1]) / 1.5, 2e-6);
        close(z[1], (x[0] - 1.5 * x[1]) / 1.5, 2e-6);
    }
    assert!(prc.boundary_error < 1e-6 && prc.normalization_error < 1e-6);
    let k = [vec![1., 0.], vec![0., 1.]];
    let interaction = prc.diffusive(&k, 64, 0., &RUN).unwrap();
    for (lag, h) in interaction.lags.iter().zip(interaction.h) {
        let psi = 1.5 * lag;
        close(h, (psi.sin() - 1.5 * (psi.cos() - 1.)) / 1.5, 2e-6);
    }
    assert_eq!(interaction.locks.len(), 2);
    close(interaction.locks[0].lag, 0., 1e-9);
    assert_eq!(interaction.locks[0].stability, "stable");
    assert_eq!(interaction.locks[1].stability, "unstable");
    assert!(prc.diffusive(&k, 64, 1.9, &RUN).unwrap().locks.is_empty());
    assert_eq!(
        prc.diffusive(&[vec![0., 0.], vec![0., 0.]], 64, 0., &RUN)
            .unwrap()
            .status,
        "continuum_or_below_resolution"
    );
}
#[test]
fn phase_requires_a_stable_orbit() {
    let exp = model("g=x*x+y*y-1\nx'=g*x-y\ny'=x+g*y\ndone");
    let err = response(
        &exp,
        &[1., 0.],
        TAU,
        ShootingOptions {
            steps: 512,
            ..Default::default()
        },
        &RUN,
    )
    .unwrap_err();
    assert!(err.message.contains("attracting"), "{err}");
}
