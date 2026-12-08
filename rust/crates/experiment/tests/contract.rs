use std::path::{Path, PathBuf};
use xpplab_experiment::{Backend, BackendKind, Error, Experiment};

const SOURCE: &str =
    "# driven oscillator\r\nPAR Gain=3\r\ninit X=2,V=-.25\r\nX'=Gain*V+t\r\nV'=-Gain*X\r\ndone\r\n";

#[test]
fn explicit_native_selection_and_finite_rhs_contract() {
    let mut run = Experiment::from_source(Backend::Native, SOURCE).unwrap();
    assert_eq!(run.backend(), BackendKind::Native);
    assert_eq!(run.states()[0].name, "x");
    assert_eq!(run.states()[1].default, -0.25);
    assert_eq!(run.parameters()[0].name, "gain");
    assert_eq!(run.parameters()[0].default, 3.0);
    assert_eq!(run.rhs(0.5, &[2.0, -0.25]).unwrap(), [-0.25, -6.0]);
    assert!(matches!(run.rhs(0.0, &[]), Err(Error::Contract(_))));
    assert!(matches!(
        run.rhs(f64::NAN, &[2.0, -0.25]),
        Err(Error::Contract(_))
    ));
    assert!(matches!(
        run.rhs(0.0, &[f64::INFINITY, 0.0]),
        Err(Error::Contract(_))
    ));
    assert_eq!(run.states()[0].default, 2.0);
}

#[test]
fn native_deadline_and_caller_cancellation_have_distinct_reasons() {
    use std::sync::atomic::{AtomicBool, Ordering};
    use std::time::{Duration, Instant};
    use xpplab_experiment::Status;

    let source = "x'=-x\ninit x=1\n@ total=1,dt=.000001,nout=1000\ndone";
    let mut model = Experiment::from_source(Backend::Native, source).unwrap();
    let flag = AtomicBool::new(false);
    let run = model
        .run_with_deadline(&flag, Some(Instant::now() + Duration::from_millis(5)))
        .unwrap();
    assert_eq!(run.status, Status::Deadline);
    std::thread::scope(|scope| {
        scope.spawn(|| {
            std::thread::sleep(Duration::from_millis(5));
            flag.store(true, Ordering::Release);
        });
        let run = model
            .run_with_deadline(&flag, Some(Instant::now() + Duration::from_secs(30)))
            .unwrap();
        assert_eq!(run.status, Status::Cancelled);
    });
}

#[test]
fn legacy_selection_requires_absolute_worker_paths_before_launching() {
    let legacy = Backend::Legacy {
        worker: Path::new("unused"),
        library: Path::new("unused"),
    };
    assert!(matches!(
        Experiment::from_source(legacy, "x(t+1)=x+1\ndone"),
        Err(Error::Contract(_))
    ));
    assert!(matches!(
        Experiment::from_source(legacy, SOURCE),
        Err(Error::Contract(_))
    ));
}

#[test]
#[ignore = "requires XPPLAB_RUST_ENGINE and XPPLAB_RUST_WORKER"]
fn legacy_only_reports_selected_auxiliaries_in_output_order() {
    let worker = PathBuf::from(std::env::var_os("XPPLAB_RUST_WORKER").unwrap());
    let library = PathBuf::from(std::env::var_os("XPPLAB_RUST_ENGINE").unwrap());
    let backend = Backend::Legacy {
        worker: &worker,
        library: &library,
    };
    let source = "x'=1\ny'=0\naux first=x+1\naux second=x+2\naux hidden=y\nonly second,x,first\n@ total=1,dt=.5\ndone";
    let mut model = Experiment::from_source(backend, source).unwrap();
    assert_eq!(model.auxiliaries(), ["second", "first"]);
    let run = model
        .run(&std::sync::atomic::AtomicBool::new(false))
        .unwrap();
    assert_eq!(run.auxiliaries, ["second", "first"]);
    let names: Vec<_> = run
        .trajectory
        .columns
        .iter()
        .map(|c| c.name.to_ascii_lowercase())
        .collect();
    assert_eq!(names, ["second", "x", "first"]);
    assert_eq!(run.trajectory.columns[0].values, [2., 2.5, 3.]);
}

#[test]
#[ignore = "requires XPPLAB_RUST_ENGINE and XPPLAB_RUST_WORKER"]
fn real_backends_agree_on_inspection_and_vector_fields() {
    let worker = PathBuf::from(std::env::var_os("XPPLAB_RUST_WORKER").unwrap());
    let library = PathBuf::from(std::env::var_os("XPPLAB_RUST_ENGINE").unwrap());
    let c = Backend::Legacy {
        worker: &worker,
        library: &library,
    };
    let mut native = Experiment::from_source(Backend::Native, SOURCE).unwrap();
    let mut legacy = Experiment::from_source(c, SOURCE).unwrap();
    assert_eq!(legacy.backend(), BackendKind::Legacy);
    assert_eq!(legacy.states(), native.states());
    assert_eq!(legacy.parameters(), native.parameters());
    for (time, state) in [(0.0, [2.0, -0.25]), (1.25, [-3.0, 4.0]), (-2.0, [1.0, 0.0])] {
        let expected = [3.0 * state[1] + time, -3.0 * state[0]];
        assert_eq!(legacy.rhs(time, &state).unwrap(), expected);
        assert_eq!(native.rhs(time, &state).unwrap(), expected);
    }
    for backend in [Backend::Native, c] {
        let mut bad = Experiment::from_source(backend, "x'=sqrt(x)\ndone\n").unwrap();
        assert!(bad.rhs(0.0, &[-1.0]).is_err());
        assert_eq!(bad.rhs(0.0, &[4.0]).unwrap(), [2.0]);
    }
}

#[test]
#[ignore = "requires XPPLAB_RUST_ENGINE and XPPLAB_RUST_WORKER"]
fn real_runs_compare_sampling_termination_maps_and_auxiliary_values() {
    use std::sync::atomic::AtomicBool;
    use xpplab_experiment::{Precision, Status};
    let worker = PathBuf::from(std::env::var_os("XPPLAB_RUST_WORKER").unwrap());
    let library = PathBuf::from(std::env::var_os("XPPLAB_RUST_ENGINE").unwrap());
    let c = Backend::Legacy {
        worker: &worker,
        library: &library,
    };
    let cancel = AtomicBool::new(false);
    let sources=[
        ("x(t+1)=-y\ny(t+1)=x\ninit x=1,y=0\naux r=x*x+y*y\n@ total=8000,meth=discrete,maxstor=8100\ndone",8001),
        ("x(t+1)=1-1.4*x^2+y\ny(t+1)=.3*x\n@ meth=discrete,total=20\ndone",21),
        ("x(t+1)=3*x*(1-x)\ninit x=.25\n@ meth=discrete,total=20\ndone",21),
        ("x'=-x+t\ninit x=1\naux q=x+t\n@ meth=euler,dt=-.125,t0=2,total=.625,nout=2,trans=1.375\ndone",3),
        ("x'=x+t\ninit x=1\n@ meth=modeuler,dt=.125,total=1\ndone",9),
    ];
    for (source, count) in sources {
        let rust = Experiment::from_source(Backend::Native, source)
            .unwrap()
            .run(&cancel)
            .unwrap();
        let legacy = Experiment::from_source(c, source)
            .unwrap()
            .run(&cancel)
            .unwrap();
        assert_eq!(rust.auxiliaries, legacy.auxiliaries);
        assert_eq!(rust.status, Status::Completed);
        assert_eq!(legacy.status, rust.status);
        assert_eq!(rust.source_fingerprint, legacy.source_fingerprint);
        assert_eq!(rust.requested_end, legacy.requested_end);
        assert_eq!(rust.solver_time, legacy.solver_time);
        assert_eq!(rust.last_sample_time, legacy.last_sample_time);
        assert_eq!(rust.precision, Precision::Binary64);
        assert_eq!(legacy.precision, Precision::Binary32Widened);
        assert_eq!(rust.trajectory.rows, count);
        assert_eq!(legacy.trajectory.rows, count);
        assert_eq!(
            rust.trajectory.columns.len(),
            legacy.trajectory.columns.len()
        );
        for (r, c) in rust
            .trajectory
            .columns
            .iter()
            .zip(&legacy.trajectory.columns)
        {
            assert!(r.name.eq_ignore_ascii_case(&c.name));
            for (i, (a, b)) in r.values.iter().zip(&c.values).enumerate() {
                assert_eq!(f64::from(*a as f32), *b, "{} row {i}", r.name);
            }
        }
    }
}

#[test]
#[ignore = "requires XPPLAB_RUST_ENGINE and XPPLAB_RUST_WORKER"]
fn terminal_events_and_retired_worker_leave_other_experiments_intact() {
    use std::sync::atomic::AtomicBool;
    use std::time::{Duration, Instant};
    use xpplab_experiment::Status;
    let worker = PathBuf::from(std::env::var_os("XPPLAB_RUST_WORKER").unwrap());
    let library = PathBuf::from(std::env::var_os("XPPLAB_RUST_ENGINE").unwrap());
    let c = Backend::Legacy {
        worker: &worker,
        library: &library,
    };
    let cancel = AtomicBool::new(false);
    let event = "x'=1\nglobal 1 x-.37 {arret=1}\n@ dt=.1,total=1\ndone";
    let mut native = Experiment::from_source(Backend::Native, event).unwrap();
    let refined = native.run(&cancel).unwrap();
    assert_eq!(refined.status, Status::Event(1));
    assert!((refined.solver_time.unwrap() - 0.37).abs() < 2e-15);
    let mut events = Experiment::from_source(c, event).unwrap();
    let first = events.run(&cancel).unwrap();
    assert_eq!(first.status, Status::Event(1));
    let mut slow = Experiment::from_source(
        c,
        "x'=-x\ninit x=1\n@ dt=.00000001,total=1,nout=10000\ndone",
    )
    .unwrap();
    let stopped = slow
        .run_with_deadline(&cancel, Some(Instant::now() + Duration::from_millis(25)))
        .unwrap();
    assert_eq!(stopped.status, Status::Deadline);
    assert!(slow.run(&cancel).is_err());
    assert_eq!(
        events.run(&cancel).unwrap().trajectory.rows,
        first.trajectory.rows
    );
    assert!(first.solver_time.unwrap() < 1.0);
}
#[test]
#[ignore = "requires XPPLAB_RUST_ENGINE and XPPLAB_RUST_WORKER"]
fn stage_relative_delay_and_legacy_history_have_distinct_qualified_results() {
    use std::sync::atomic::AtomicBool;
    use xpplab_core::{delay::ConstantDelay, Settings};
    use xpplab_experiment::Status;
    let worker = PathBuf::from(std::env::var_os("XPPLAB_RUST_WORKER").unwrap());
    let library = PathBuf::from(std::env::var_os("XPPLAB_RUST_ENGINE").unwrap());
    let c = Backend::Legacy {
        worker: &worker,
        library: &library,
    };
    let native = ConstantDelay {
        lag: 1.,
        initial: &[1.],
        history: &|t, y| y[0] = t.exp(),
        rhs: &|_, _, d, r| r[0] = std::f64::consts::E * d[0],
    };
    let cancel = AtomicBool::new(false);
    for dt in [0.2, 0.1, 0.05] {
        let rust = native
            .rk4_stage_history(
                Settings {
                    dt,
                    total: 3.,
                    ..Default::default()
                },
                &cancel,
            )
            .unwrap();
        let body=format!("x'=exp(1)*delay(x,1)\nx(0)=exp(t)\ninit x=1\n@ delay=2,total=3,dt={dt},meth=rungekutta");
        let mut errors = [0.0_f64; 2];
        let mut delta = 0.0_f64;
        for (mode, err) in errors.iter_mut().enumerate() {
            let source = format!("{body},ddehist={mode}\ndone\n");
            let run = Experiment::from_source(c, &source)
                .unwrap()
                .run(&cancel)
                .unwrap();
            assert_eq!(run.status, Status::Completed);
            assert_eq!(run.trajectory.rows, rust.trajectory.times.len());
            for ((&t, &x), &rx) in run.trajectory.columns[0]
                .values
                .iter()
                .zip(&run.trajectory.columns[1].values)
                .zip(&rust.trajectory.values)
            {
                *err = err.max((x / t.exp() - 1.).abs());
                if mode == 1 {
                    delta = delta.max((x / rx - 1.).abs());
                }
            }
        }
        eprintln!("C delay dt={dt} historical/stage relative errors {errors:?} delta {delta}");
        let envelope = 4.2e-5 * (dt / 0.2_f64).powi(4) + 2e-7;
        assert!(delta < envelope && errors[1] < envelope && errors[0] > 1e-3);
        if dt == 0.05 {
            assert!((errors[0] - 0.01593).abs() < 1e-5);
        }
    }
    for lag in [0.175, 0.35] {
        let rhs = |t: f64, _: &[f64], d: &[f64], r: &mut [f64]| {
            r[0] = d[0] - (t + 2. - lag).powi(3) + 3. * (t + 2.).powi(2)
        };
        let dd = ConstantDelay {
            lag,
            initial: &[8.],
            history: &|t, y| y[0] = (t + 2.).powi(3),
            rhs: &rhs,
        };
        let native = dd
            .rk4_stage_history(
                Settings {
                    dt: 0.1,
                    total: 1.,
                    ..Default::default()
                },
                &cancel,
            )
            .unwrap();
        let body=format!("par tau={lag}\nx'=delay(x,tau)-(t+2-tau)^3+3*(t+2)^2\nx(0)=(t+2)^3\ninit x=8\n@ ddehist=1,delay=.35,total=1,dt=.1,meth=rungekutta\ndone");
        let run = Experiment::from_source(c, &body)
            .unwrap()
            .run(&cancel)
            .unwrap();
        assert_eq!(run.status, Status::Completed);
        for ((&t, &x), &rx) in run.trajectory.columns[0]
            .values
            .iter()
            .zip(&run.trajectory.columns[1].values)
            .zip(&native.trajectory.values)
        {
            assert!((x / (t + 2.).powi(3) - 1.).abs() < 2e-7);
            assert!((x / rx - 1.).abs() < 2e-7);
        }
    }
}
