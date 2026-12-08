use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Experiment, Method, Model};

fn exp(src: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(src).unwrap()))
}

#[test]
fn finite_sigmoid_tails_preserve_ordinary_evaluation_and_domain_errors() {
    let m = exp("f(u)=1/(1+exp(u))\nx'=f(x)\ndone");
    for x in [-800., -40., -1., 0., 1., 40., 708.] {
        // Compare runtime libm calls on the same platform in optimized builds.
        let x = std::hint::black_box(x);
        assert_eq!(m.rhs(0., &[x]).unwrap()[0], 1. / (1. + x.exp()));
    }
    for x in [710_f64, 720., 740., 800.] {
        let x = std::hint::black_box(x);
        assert_eq!(m.rhs(0., &[x]).unwrap()[0], (-x).exp());
        let j = xpplab_core::analysis::dual::jacobian(&m, 0., &[x]).unwrap();
        assert_eq!(j[0][0], -(-x).exp());
    }
    let j = xpplab_core::analysis::dual::jacobian(&m, 0., &[-40.]).unwrap();
    assert!(j[0][0] < 0.);
    for source in [
        "x'=exp(x)",
        "x'=1/(1+exp(x)+sin(x))",
        "x'=1/(1+exp(sqrt(-1)))",
    ] {
        assert!(exp(&format!("{source}\ndone")).rhs(0., &[800.]).is_err());
    }
}

#[test]
fn fixed_dependencies_and_auxiliary_observations_follow_the_current_stage() {
    let m = Model::parse(
        "par gain=2\nq=gain*x+t\nr=q+1\nx'=r\naux second=2*r\naux first=q\ninit x=1\ndone",
    )
    .unwrap();
    assert_eq!(m.auxiliaries(), ["second", "first"]);
    assert!(m.uses_time());
    let mut e = Experiment::new(Arc::new(m));
    assert_eq!(e.rhs(4., &[3.]).unwrap(), [11.]);
    e.set_parameter("gain", 1.).unwrap();
    let tr = e.integrate(1. / 8., 8, &AtomicBool::new(false)).unwrap();
    for (i, &t) in tr.times.iter().enumerate() {
        // x'=x+t+1, x(0)=1 -> x=3 exp(t)-t-2.
        let x = tr.values[i];
        assert!((x - (3. * t.exp() - t - 2.)).abs() < 2e-5);
        assert_eq!(
            &tr.auxiliary_values[2 * i..2 * i + 2],
            &[2. * (x + t + 1.), x + t]
        );
    }
}

#[test]
fn local_scope_forward_calls_and_eager_arguments() {
    let m =
        exp("par q=17\nnumber c=3\nouter(q,t)=inner(q)+t\ninner(x)=x*c\nx'=outer(2,7)+q+x+t\ndone");
    assert_eq!(m.rhs(2., &[4.]).unwrap(), [36.]);
    let m = exp("a=3*x\nf(u)=u+a\nx'=f(2)\ndone");
    assert_eq!(m.rhs(0., &[4.]).unwrap(), [14.]);
    // Arguments are evaluated even when a formal is unused.
    let m = exp("f(a)=1\nx'=f(sqrt(x))\ndone");
    assert!(m.rhs(0., &[-1.]).is_err());
}

#[test]
fn conditionals_are_lazy_and_comparisons_use_xpp_precedence() {
    let m=exp("x'=if(x>=0)then(if(x==0)then(1)else(sqrt(x)))else(sqrt(-x))\ny'=1+3<2\nz'=(-2&3)|0\nu'=mod(-3,2)\ndone");
    for (x, want) in [(-9., 3.), (0., 1.), (4., 2.)] {
        assert_eq!(m.rhs(0., &[x, 0., 0., 0.]).unwrap(), [want, 1., 1., 1.]);
    }
}

#[test]
fn temporal_dependencies_and_bounded_index_substitution() {
    let m = Model::parse(
        "par p=2\nleft0=0\nu[1..3]'=p*(u[j+1]-u[j])\nu4=0\ninit u[1..3]=1\naux s=u[1]+u[3]\ndone",
    )
    .unwrap();
    assert_eq!(m.states(), ["u1", "u2", "u3"]);
    assert!(!m.uses_time());
    let e = Experiment::new(Arc::new(m));
    assert_eq!(e.rhs(3., e.initial_values()).unwrap(), [0., 0., -2.]);
    let m = Model::parse("x(t+1)=x+1\n@ dt=.3\ndone").unwrap();
    assert_eq!(m.settings().method, Method::Discrete);
    assert_eq!(m.settings().dt, 1.);
}

#[test]
fn fail_closed_for_stale_fixed_values_invalid_scope_and_recursive_calls() {
    for src in [
        "p=q\nq=x\nx'=p", "p=f(x)\nf(z)=q+z\nq=1\nx'=p",
        "p=q\nq=p\nx'=0", "x'=f(x)\nf(z)=g(z)\ng(z)=f(z)",
        "x'=f(1)\nf(a,b)=a+b", "f(a,a)=a\nx'=1",
        "aux a=x\naux b=a+1\nx'=0","aux q=x\nx'=q",
        "number r=2\npar r=3\nx'=r", "x'=f(1)\nf(a)=b",
        "x(t+1)=x+1\ny'=x", "x[0..9999]'=0", "x[j]'=0",
        "f0(a)=a+1\nf1(a)=f0(a)\nf2(a)=f1(a)\nf3(a)=f2(a)\nf4(a)=f3(a)\nf5(a)=f4(a)\nf6(a)=f5(a)\nf7(a)=f6(a)\nf8(a)=f7(a)\nx'=f8(x)",
    ] { assert!(Model::parse(&format!("{src}\ndone")).is_err(),"{src}"); }
}
