//! Exact spectra of similar triangular flows. No numerical eigensolver
//! supplies the expected signs.
use std::sync::Arc;
use xpplab_core::{
    analysis::{branch::continue_equilibria, equilibrium, Equilibrium},
    Experiment, Model,
};

const UNKNOWN: &str = "nonhyperbolic_or_unresolved";
const ALPHA: f64 = 1. / 131072.;
const BETA: f64 = -1. / 4096.;

fn model(source: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(source).unwrap()))
}

fn solve(exp: &Experiment) -> Equilibrium {
    equilibrium(exp, exp.initial_values(), 1e-10).unwrap()
}

// T has diagonal a+j*b and unit superdiagonal. First left-multiply by
// S=I+s*e[k-1,0], then right-multiply by its inverse I-s*e[k-1,0].
// Optionally realify S*T*S^-1 + 2i*I. Clock scaling and index order
// must preserve the stable, growing and marginal subspaces.
fn flow(k: usize, a: f64, b: f64, s: f64, complex: bool, clock: f64, order: usize) -> String {
    let mut t = vec![vec![0.; k]; k];
    for (j, row) in t.iter_mut().enumerate() {
        row[j] = a + j as f64 * b;
        if j + 1 < k {
            row[j + 1] = 1.;
        }
    }
    let top = t[0].clone();
    for (v, w) in t[k - 1].iter_mut().zip(top) {
        *v += s * w;
    }
    for row in &mut t {
        row[0] -= s * row[k - 1];
    }
    let n = if complex { k * 2 } else { k };
    let permute = |j| match order {
        1 => j / 2 + j % 2 * k,
        2 => n - 1 - j,
        _ => j,
    };
    let mut source = String::new();
    for i in 0..n {
        source.push_str(&format!("x{i}'="));
        let r = permute(i);
        for j in 0..n {
            let c = permute(j);
            let value = clock
                * if r / k == c / k {
                    t[r % k][c % k]
                } else if r % k == c % k {
                    if r < k {
                        -2.
                    } else {
                        2.
                    }
                } else {
                    0.
                };
            if value != 0. {
                if value > 0. && !source.ends_with('=') {
                    source.push('+');
                }
                source.push_str(&format!("{value:.17e}*x{j}"));
            }
        }
        source.push('\n');
    }
    source.push_str("done\n");
    source
}

#[test]
fn nearly_defective_imaginary_pair_keeps_the_raw_evidence() {
    for a in [-ALPHA, 0., ALPHA] {
        let exp = model(&flow(4, a, BETA, 1., true, 1., 0));
        let eq = solve(&exp);
        // z = (1,0,0,1) obeys z'=(a+2i)z exactly in block coordinates.
        assert_eq!(
            exp.rhs(0., &[1., 0., 0., 1., 0., 0., 0., 0.]).unwrap(),
            [a, 0., 0., a, 2., 0., 0., 2.]
        );
        assert_eq!(eq.stability, UNKNOWN);
        assert_eq!(eq.residual, 0.);
        assert_eq!(eq.iterations, 0);
        assert_eq!(eq.jacobian.len(), 8);
        assert_eq!(eq.eigenvalues.len(), 8);
        assert!(eq
            .eigenvalues
            .iter()
            .all(|(r, i)| r.is_finite() && i.is_finite()));
    }
    let map = flow(6, -1. - 1. / 4096., 1. / 512., 1., false, 1., 0).replace('\'', "(t+1)");
    let exp = model(&map);
    let error = equilibrium(&exp, exp.initial_values(), 1e-10).unwrap_err();
    assert!(error.to_string().contains("continuous vector field"));
}

#[test]
fn cancellation_can_fool_both_differences_and_forward_ad() {
    for (rhs, raw) in [
        ("(1e15+2*x)-1e15-x", -1.),
        ("(1e15-2*x)-1e15+x", 1.),
        ("(1e15+x)-1e15-x", -1.),
        ("(2^60*x+2*x)-2^60*x-x", -1.),
        ("(2^60+2-2^60)*x-x", -1.),
        ("2^60*((x+2^(-60)*x)-x)-.5*x", -0.5),
        ("2^60*(1+2^(-60)-1)*x-.5*x", -0.5),
        ("((x+1e-18*x)-x)/1e-18-.5*x", -0.5),
        ("2^30*((x+2^(-60)*x)-x)*2^30-.5*x", -0.5),
        ("2^30*(1+2^(-60)-1)*2^30*x-.5*x", -0.5),
        ("(1+2^(-60)-1)*x/2^(-30)/2^(-30)-.5*x", -0.5),
        ("2^53*(1+3*2^(-54)-1)*x-1.75*x", 0.25),
    ] {
        let eq = solve(&model(&format!("x'={rhs}\ndone")));
        assert_eq!(eq.stability, UNKNOWN, "{rhs}");
        assert_eq!(eq.eigenvalues, [(eq.jacobian[0][0], 0.)]);
        assert!((eq.eigenvalues[0].0 - raw).abs() <= 4. * f64::EPSILON);
    }
    // sqrt(2)^2 - 2 vanishes exactly. A rounded coefficient can
    // instead give a spurious growing mode when rescaled.
    for p in ["2", "p"] {
        let exp = model(&format!("par p=2\nx'=2^60*(sqrt({p})^2-{p})*x-.5*x\ndone"));
        let eq = solve(&exp);
        assert!(eq.stability == UNKNOWN || eq.stability == "stable");
    }
    let mut exp = model("par u=.5\nx'=(1e15+2*x)-1e15-u*x\ndone");
    let branch = continue_equilibria(&mut exp, "u", 0.05, 3, 1e-10).unwrap();
    assert!(branch.iter().all(|p| p.equilibrium.stability == UNKNOWN));
    assert_eq!(exp.parameter_values(), [0.5]);
}

#[test]
fn require_resolved_sides_for_crossings_and_resolved_daughters_for_switches() {
    use std::sync::atomic::AtomicBool;
    use xpplab_core::analysis::branch::{
        switch::{switch_equilibrium, SwitchOptions},
        trace_branch,
    };
    // True rates are a+2 throughout. The computed rates pass through zero.
    let folded = "(2^60+2-2^60)*x+x*(a-x*x)";
    for rhs in [folded, "(1e15+2*x)-1e15+a*x-y\ny'=(1e15+2*y)-1e15+a*y+x"] {
        let mut exp = model(&format!("par a=-.4\nx'={rhs}\ndone"));
        let branch = trace_branch(&mut exp, "a", 0.061, 10, 1e-10, true, None).unwrap();
        assert_eq!(branch.points.len(), 11);
        assert!(branch
            .points
            .iter()
            .all(|p| p.equilibrium.stability == UNKNOWN));
        assert!(branch.special.is_empty());
    }
    let exp = model(&format!("par a=-.4\nx'={folded}\ndone"));
    let report = switch_equilibrium(
        &exp,
        "a",
        None,
        SwitchOptions {
            candidate: 0.,
            radius: 0.01,
            amplitude: 0.04,
            ds: 0.025,
            points: 4,
            tolerance: 1e-10,
        },
        &AtomicBool::new(false),
    )
    .unwrap();
    assert_eq!(report.termination, "unresolved");
    assert_eq!(report.parent_samples.len(), 7);
    assert!(report.family.is_none() && report.arms.is_empty());
    assert!(report.message.unwrap().contains("stability"));

    // One point lands exactly on a genuine spectral crossing.
    for (a, after_step) in [(-0.125, 0), (-0.12500000001, 1)] {
        let mut exp = model("par a=-.125\nx'=a*x-y\ny'=x+a*y\ndone");
        exp.set_parameter("a", a).unwrap();
        let branch = trace_branch(&mut exp, "a", 0.125, 2, 1e-10, true, None).unwrap();
        assert_eq!(branch.points[1].equilibrium.stability, UNKNOWN);
        assert_eq!(branch.special.len(), 1);
        let crossing = &branch.special[0];
        assert_eq!(crossing.kind, "oscillatory_spectral_crossing");
        assert_eq!(crossing.after_step, after_step);
        assert!(crossing.point.parameter.abs() < 1e-7);
        assert!(branch.points[after_step].parameter <= crossing.point.parameter);
        assert!(crossing.point.parameter <= branch.points[after_step + 1].parameter);
    }
}

#[test]
fn small_and_repeated_modes_obey_the_resolution_screen() {
    for (field, expected) in [
        ("x'=-1e-9*x", "stable"),
        ("x'=-x+1e-20*x", "stable"),
        ("x'=1-x\ninit x=1", "stable"),
        ("x'=2-x*x\ny'=-y\ninit x=1.4142135623730951", "stable"),
        ("x'=-x-y/3\ny'=6*x-y+1.0000000000000007*y", "stable"),
        ("x'=1e-11*x", UNKNOWN),
        ("x'=-x+1000*y\ny'=-.001*x-y", "stable"),
        ("x'=-x+1e8*y\ny'=-1e-8*x-y", UNKNOWN),
        ("x'=3*x+y\ny'=3*y", "unstable"),
        ("x'=x+y\ny'=-y", "saddle"),
        ("x'=if(x>0)then(-x)else(-x)", UNKNOWN),
    ] {
        let eq = solve(&model(&format!("{field}\ndone")));
        assert_eq!(eq.stability, expected, "{field}");
    }
}

#[test]
fn literal_cancellation_survives_folding_without_an_evaluator_change() {
    let literal = "x'=(2^60+2-2^60)*x-x\ndone";
    let explicit = "x'=0*x-x\ndone";
    let mut plans = Vec::new();
    for (source, sign) in [(literal, UNKNOWN), (explicit, "stable")] {
        let mut m = Model::parse(source).unwrap();
        let stats = m.compile_rhs().unwrap();
        plans.push((
            m.rhs_work_units(),
            stats.source_visits,
            stats.operations,
            stats.shared_operations,
            stats.registers,
        ));
        let reg = Experiment::new(Arc::new(m));
        let stack = model(source);
        for x in [-1.0_f64, -0., 0., 0.125] {
            let expected = 0. * x - x;
            assert_eq!(reg.rhs(0., &[x]).unwrap()[0].to_bits(), expected.to_bits());
            assert_eq!(
                stack.rhs(0., &[x]).unwrap()[0].to_bits(),
                expected.to_bits()
            );
        }
        assert_eq!(solve(&reg).stability, sign);
        assert_eq!(solve(&stack).stability, sign);
    }
    assert_eq!(plans[0], plans[1]);
    let functions = "drop(q)=(2^60+2-2^60)*q\npass(q)=drop(q)\n";
    for (src, sign) in [
        ("x'=pass(x)-x", UNKNOWN),
        ("h=2^60+2-2^60\nx'=h*x-x", UNKNOWN),
        ("x'=-x\naux obs=pass(x)", "stable"),
        ("x'=-x\naux obs=2^60+2-2^60", "stable"),
    ] {
        let exp = model(&format!("{functions}{src}\ndone"));
        assert_eq!(solve(&exp).stability, sign);
    }
}

#[derive(Default, Debug)]
struct Counts {
    correct: usize,
    withheld: usize,
    wrong: usize,
    wrong_count: usize,
}

impl Counts {
    fn check(&mut self, source: String, k: usize, a: f64, b: f64) {
        let eq = solve(&model(&source));
        let rates = (0..k).map(|i| a + i as f64 * b);
        let growing = rates.clone().filter(|x| *x > 0.).count();
        let expected = if rates.clone().any(|x| x == 0.) {
            UNKNOWN
        } else if growing == 0 {
            "stable"
        } else if growing == k {
            "unstable"
        } else {
            "saddle"
        };
        if eq.stability == UNKNOWN {
            self.withheld += 1;
        } else if eq.stability != expected {
            self.wrong += 1;
        } else {
            self.correct += 1;
            let measured = eq.eigenvalues.iter().filter(|x| x.0 > 0.).count();
            if measured != growing * (eq.state.len() / k) {
                self.wrong_count += 1;
            }
        }
    }
}

#[test]
fn compare_signs_with_analytic_controls() {
    let mut pairs = Counts::default();
    let mut real = Counts::default();
    let mut ordinary = Counts::default();
    let mut jordan = Counts::default();
    for k in [3, 4] {
        for order in 0..3 {
            for s in [0., 1., -2., 32.] {
                for clock in [1. / 256., 1., 256.] {
                    let tiny = 2.0_f64.powi(-30);
                    for a in [-tiny, -ALPHA, 0., tiny, ALPHA, 1. / 8192.] {
                        pairs.check(flow(k, a, BETA, s, true, clock, order), k, a, BETA);
                    }
                }
            }
        }
    }
    for k in [4, 6, 8] {
        for order in [0, 2] {
            for s in [0., 1., -2., 32.] {
                for a in [-1. / 65536., -1. / 4096., 0., 1. / 4096., 1. / 256.] {
                    let b = -1. / 512.;
                    real.check(flow(k, a, b, s, false, 1., order), k, a, b);
                }
            }
        }
    }
    for k in [2, 3, 4] {
        for order in [0, 1] {
            for s in [0., 1., 8.] {
                for a in [-1., -0.1, 0.1, 1.] {
                    for b in [-0.25, 0., 0.25] {
                        ordinary.check(flow(k, a, b, s, true, 1., order), k, a, b);
                    }
                }
            }
        }
    }
    for k in 2..=8 {
        for a in [-2., -0.05, -0.5, 0.5, 2.] {
            jordan.check(flow(k, a, 0., 0., false, 1., 0), k, a, 0.);
        }
    }
    println!("complex {pairs:?}\nreal {real:?}\nordinary {ordinary:?}\nJordan {jordan:?}");
    assert_eq!(ordinary.correct, 216);
    assert_eq!(jordan.correct, 35);
    for counts in [pairs, real, ordinary, jordan] {
        assert_eq!(counts.wrong, 0);
        assert_eq!(counts.wrong_count, 0);
    }
}

#[cfg(not(debug_assertions))]
#[test]
#[ignore = "release timing on already-compiled models"]
fn time_equilibrium() {
    use std::{hint::black_box, time::Instant};
    let controls = [
        ("scalar", model("x'=.25-x*x\ninit x=.7\ndone"), 10000),
        ("planar", model("x'=-x+1000*y\ny'=-.001*x-y\ndone"), 10000),
        (
            "lorenz",
            model("x'=10*(y-x)\ny'=28*x-y-x*z\nz'=x*y-8*z/3\ndone"),
            4000,
        ),
        (
            "ordinary",
            model(&flow(4, -1., -0.25, 1., true, 1., 0)),
            300,
        ),
        (
            "clustered",
            model(&flow(4, ALPHA, BETA, 1., true, 1., 0)),
            300,
        ),
    ];
    for (name, exp, n) in controls {
        for _ in 0..20 {
            black_box(solve(&exp));
        }
        let start = Instant::now();
        for _ in 0..n {
            black_box(solve(&exp));
        }
        println!(
            "{name}: {:.3} us/solve",
            start.elapsed().as_secs_f64() * 1e6 / f64::from(n)
        );
    }
}
