use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Experiment, Model, RhsWorkspace, Termination};

fn engines(source: &str) -> (Experiment, Experiment) {
    let before = Model::parse(source).unwrap();
    let mut after = Model::parse(source).unwrap();
    let first = after.compile_rhs().unwrap();
    let second = after.compile_rhs().unwrap();
    assert_eq!(first.registers, second.registers);
    (
        Experiment::new(Arc::new(before)),
        Experiment::new(Arc::new(after)),
    )
}
fn bits(v: &[f64]) -> Vec<u64> {
    v.iter().map(|x| x.to_bits()).collect()
}

#[test]
fn shared_values_update_on_every_time_state_parameter_and_stage() {
    let src="par gain=.2\ndecay(q)=q/(1+q*q)+.01*exp(-q*q)\nwave(q)=decay(q)+sin(t)\ncommon=gain*(x-y)\nx'=wave(x)+common\ny'=wave(x)-common\naux total=common+x+y\ninit x=.1,y=-.2\n@ dt=.005,total=.5\ndone";
    let (mut stack, mut register) = engines(src);
    let stats = register.model().register_stats().unwrap();
    assert!(stats.shared_operations > 2 && stats.operations < stats.source_visits);
    let mut work = RhsWorkspace::default();
    for gain in [1.25, 0., 0.5, -1.] {
        stack.set_parameter("gain", gain).unwrap();
        register.set_parameter("gain", gain).unwrap();
        for (t, x) in [(0., [0.1, -0.2]), (0.5, [-0., 0.]), (6., [-2., 4.])] {
            let expected = stack.rhs(t, &x).unwrap();
            let mut out = [0., 0.];
            register
                .rhs_with_workspace(t, &x, &mut out, &mut work)
                .unwrap();
            assert_eq!(bits(&expected), bits(&out));
        }
        let base = stack
            .run(stack.model().settings(), &AtomicBool::new(false))
            .unwrap();
        let fast = register
            .run(register.model().settings(), &AtomicBool::new(false))
            .unwrap();
        assert_eq!(base.termination, Termination::Completed);
        assert_eq!(fast.termination, Termination::Completed);
        assert_eq!(bits(&base.trajectory.values), bits(&fast.trajectory.values));
        assert_eq!(
            bits(&base.trajectory.auxiliary_values),
            bits(&fast.trajectory.auxiliary_values)
        );
    }
}

#[test]
fn zero_denominator_signed_zero_and_saturation_preserve_bits() {
    let (s, r) = engines("foo(q)=1/(1+exp(q))\nx'=2/(x-x)\ny'=-0*y\nz'=foo(z)\ndone");
    for z in [0., 1000., -1000.] {
        let x = [-0., 1., z];
        assert_eq!(bits(&s.rhs(0., &x).unwrap()), bits(&r.rhs(0., &x).unwrap()));
    }
}

#[test]
fn failures_preserve_name_and_partial_output_in_evaluation_order() {
    for src in [
        "x'=1\ny'=exp(x)\ndone",
        "bad=exp(x)\nx'=1\ny'=0\ndone",
        "ignore(q)=1\nx'=1\ny'=ignore(exp(x))\ndone",
    ] {
        let (s, r) = engines(src);
        let mut a = [35., 47.];
        let mut b = a;
        let error = s.rhs_into(0., &[1000., 0.], &mut a).unwrap_err();
        assert_eq!(r.rhs_into(0., &[1000., 0.], &mut b).unwrap_err(), error);
        assert_eq!(bits(&a), bits(&b));
    }
}
#[test]
fn refused_register_program_keeps_the_canonical_interpreter() {
    for src in ["x'=if(x>0)then(log(x))else(42)\ndone", "x'=abs(x)\ndone"] {
        let mut m = Model::parse(src).unwrap();
        assert!(m.compile_rhs().is_err());
        assert!(m.register_stats().is_none());
    }
    let (s, r) = engines("x(t+1)=.1*x+y\ny(t+1)=x-y\ndone");
    assert_eq!(
        bits(&s.rhs(0., &[0.2, 0.5]).unwrap()),
        bits(&r.rhs(0., &[0.2, 0.5]).unwrap())
    );
}

#[test]
fn expanded_call_limit_leaves_a_valid_model_executable() {
    let mut source = String::from("f0(q)=q*.5\n");
    for level in 1..=7 {
        let previous = level - 1;
        source.push_str(&format!("f{level}(q)=f{previous}(q)+f{previous}(q)\n"));
    }
    for i in 0..512 {
        source.push_str(&format!("x{i}'=f7(x{i})\n"));
    }
    source.push_str("done\n");
    let mut model = Model::parse(&source).unwrap();
    assert!(model
        .compile_rhs()
        .unwrap_err()
        .to_string()
        .contains("expanded program limit"));
    assert!(model.register_stats().is_none());
    let experiment = Experiment::new(Arc::new(model));
    assert_eq!(experiment.rhs(0., &[1.; 512]).unwrap(), vec![64.; 512]);
}

#[test]
fn compact_registers_track_shared_endpoints_parameter_tables_and_hybrid_resets() {
    let src="par gain=1\ntable tab % 17 -2 2 gain*t\nf=tab(x)+.25\nx'=f+f\ny'=f-f\naux total=tab(y)+f\nglobal 1 x-.6 {x=0}\ninit x=.11,y=0\n@ dt=.01,total=1\ndone";
    let (mut stack, mut registers) = engines(src);
    for gain in [1.5, 0.5, -1.] {
        stack.set_parameter("gain", gain).unwrap();
        registers.set_parameter("gain", gain).unwrap();
        let a = stack
            .run(stack.model().settings(), &AtomicBool::new(false))
            .unwrap();
        let b = registers
            .run(registers.model().settings(), &AtomicBool::new(false))
            .unwrap();
        assert_eq!(a.termination, Termination::Completed);
        assert_eq!(b.termination, a.termination);
        assert_eq!(bits(&a.trajectory.values), bits(&b.trajectory.values));
        assert_eq!(
            bits(&a.trajectory.auxiliary_values),
            bits(&b.trajectory.auxiliary_values)
        );
    }
    let mut large = String::new();
    for i in 0..256 {
        large.push_str(&format!("x{i}'=(x{i}+1)*(x{i}-2)+sin(x{i})\n"));
    }
    large.push_str("done");
    let mut m = Model::parse(&large).unwrap();
    let stats = m.compile_rhs().unwrap();
    assert!(stats.operations >= 1000 && stats.registers < 270);
}
