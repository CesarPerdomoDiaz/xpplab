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
fn legacy_selection_checks_the_common_model_before_launching() {
    let legacy = Backend::Legacy {
        worker: Path::new("unused"),
        library: Path::new("unused"),
    };
    assert!(matches!(
        Experiment::from_source(legacy, "x(t+1)=x+1\ndone"),
        Err(Error::Native(_))
    ));
    assert!(matches!(
        Experiment::from_source(legacy, SOURCE),
        Err(Error::Contract(_))
    ));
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
