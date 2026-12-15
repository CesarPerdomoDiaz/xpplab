use std::fs;
use std::path::PathBuf;
use xpplab_legacy::{Error, LegacyModel, NameList, Termination};

const SOURCE: &[u8] =
    b"# decay\npar k=1\ninit x=1\nx'=-k*x\n@ dt=.01,total=1,meth=rungekutta,nmax=20\ndone\n";

struct Fixture(PathBuf);
impl Fixture {
    fn new() -> Self {
        let path =
            std::env::temp_dir().join(format!("xpplab-rust-legacy-test-{}", std::process::id()));
        fs::create_dir(&path).unwrap();
        fs::write(path.join("decay.ode"), SOURCE).unwrap();
        Self(path)
    }
    fn open(&self) -> LegacyModel {
        LegacyModel::open(
            std::env::var_os("XPPLAB_RUST_WORKER").expect("build the C adapter worker first"),
            std::env::var_os("XPPLAB_RUST_ENGINE")
                .expect("set the API 30 through 32 C library path"),
            self.0.join("decay.ode"),
        )
        .unwrap()
    }
}
impl Drop for Fixture {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.0).unwrap();
    }
}

#[test]
#[ignore = "requires a built XPP Lab API 30 through 32 library and xpplab-rust-worker"]
fn real_engine_ownership_results_and_edits() {
    let fixture = Fixture::new();
    let mut a = fixture.open();
    let mut b = fixture.open();
    assert!(a.names(NameList::Variables).unwrap()[0].eq_ignore_ascii_case("x"));
    assert!(a.names(NameList::Parameters).unwrap()[0].eq_ignore_ascii_case("k"));
    assert!(matches!(
        a.get("missing"),
        Err(Error::Engine { code: -4, .. })
    ));
    assert!(a.rhs(0.0, &[]).is_err());
    a.set("k", "2").unwrap();
    assert_eq!(a.rhs(0.0, &[3.0]).unwrap(), vec![-6.0]);
    assert_eq!(b.get("k").unwrap(), 1.0);

    let run = a.run().unwrap();
    assert!(matches!(run.termination, Termination::Success));
    assert!(run.diagnostics_json.unwrap().contains("solver_time"));
    assert_eq!(run.trajectory.rows, 101);
    assert!((run.trajectory.columns[1].values[100] - (-2.0_f64).exp()).abs() < 1e-7);
    let histogram = a.histogram("x", 8, 0.0, 1.1).unwrap();
    assert_eq!(histogram.columns[1].name, "count");
    // XPPAUT returns nbins + 1 grid points, including the upper edge.
    assert_eq!(histogram.rows, 9);

    {
        let mut source = a.source(SOURCE).unwrap();
        let (revision, bytes) = source.snapshot().unwrap();
        assert_eq!(bytes, SOURCE);
        assert!(source.edit_parameter(revision, "k", "3").unwrap());
        assert!(source.edit_parameter(revision, "k", "4").is_err());
        let (edited, bytes) = source.snapshot().unwrap();
        assert!(bytes.windows(7).any(|s| s == b"par k=3"));
        assert!(source.undo(edited).unwrap());
        let (undone, bytes) = source.snapshot().unwrap();
        assert_eq!(bytes, SOURCE);
        assert!(source.redo(undone).unwrap());
    }
    // Editing a draft must not retroactively alter the compiled C model.
    assert_eq!(a.get("k").unwrap(), 2.0);
    a.set("k", "-2").unwrap();
    a.set("bound", "1.5").unwrap();
    let stopped = a.run().unwrap();
    assert!(matches!(stopped.termination, Termination::Bound(_)));
    assert!(stopped.trajectory.rows > 0 && stopped.trajectory.rows < 101);
    a.close().unwrap();
    assert_eq!(run.trajectory.columns[0].values[100], 1.0);

    b.set("x", "0").unwrap();
    let mut auto = b.auto();
    assert!(auto.setting("DS").unwrap().is_finite());
    let count = auto.equilibria("k").unwrap();
    assert!(count > 1);
    let first = auto.point(0).unwrap();
    let last = auto.point(count - 1).unwrap();
    assert!(!first.periodic);
    assert!((first.primary_parameter - 1.0).abs() < 1e-8);
    assert_eq!(first.branch, last.branch);
    assert_ne!(first.primary_parameter, last.primary_parameter);
    assert!(auto.point(count).is_err());
    auto.reset().unwrap();
    b.close().unwrap();
}
