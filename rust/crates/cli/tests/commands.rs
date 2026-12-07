use std::fs;
use std::path::PathBuf;
use std::process::{Command, Output};
use std::sync::atomic::{AtomicUsize, Ordering};

struct Fixture(PathBuf);

impl Fixture {
    fn new() -> Self {
        static NEXT: AtomicUsize = AtomicUsize::new(0);
        let id = NEXT.fetch_add(1, Ordering::Relaxed);
        let path =
            std::env::temp_dir().join(format!("xpplab-rs-ó-{}-{id}.ode", std::process::id()));
        fs::write(&path, "par rate=1\ninit x=2\nx'=rate*x\ndone\n").unwrap();
        Self(path)
    }

    fn run(&self, command: &str, args: &[&str]) -> Output {
        Command::new(env!("CARGO_BIN_EXE_xpplab-rs"))
            .arg(command)
            .arg(&self.0)
            .args(args)
            .output()
            .unwrap()
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
    }
}

#[test]
fn metadata_rhs_and_trajectory_export_are_usable() {
    let fixture = Fixture::new();
    let metadata = fixture.run("inspect", &[]);
    assert!(metadata.status.success());
    let text = std::str::from_utf8(&metadata.stdout).unwrap();
    assert!(text.contains("\"states\":[\"x\"],\"initial\":[2]"));
    assert!(text.contains("\"parameters\":[\"rate\"],\"parameter_values\":[1]"));
    let rhs = fixture.run(
        "rhs",
        &["--time", "3", "--param", "rate=-1.5", "--initial", "x=4"],
    );
    assert!(rhs.status.success());
    assert_eq!(
        std::str::from_utf8(&rhs.stdout).unwrap().trim(),
        "{\"time\":3,\"rhs\":[-6]}"
    );
    let run = fixture.run("run", &["--dt", "0.01", "--steps", "2"]);
    assert!(run.status.success());
    let csv = std::str::from_utf8(&run.stdout).unwrap();
    assert!(csv.starts_with("time,x\n0,2\n"));
    let records: Vec<_> = csv.lines().collect();
    assert_eq!(records.len(), 4);
    let endpoint: f64 = records[3].split_once(',').unwrap().1.parse().unwrap();
    assert!((endpoint - 2. * 0.02_f64.exp()).abs() < 1e-10);
    assert!(std::str::from_utf8(&run.stderr)
        .unwrap()
        .contains("\"rhs_evaluations\":8"));
}

#[test]
fn sweep_keeps_input_order_and_isolates_failed_cases() {
    let fixture = Fixture::new();
    let args = [
        "--vary",
        "rate",
        "--values",
        "1,999999,-1,1",
        "--steps",
        "2",
        "--dt",
        "0.1",
    ];
    let sequential = fixture.run("sweep", &args);
    let mut parallel_args = args.to_vec();
    parallel_args.extend(["--jobs", "3"]);
    let parallel = fixture.run("sweep", &parallel_args);
    assert!(!parallel.status.success() && !sequential.status.success());
    assert_eq!(sequential.stdout, parallel.stdout);
    let text = std::str::from_utf8(&parallel.stdout).unwrap();
    let records: Vec<_> = text.lines().collect();
    assert_eq!(records.len(), 5);
    assert!(records[1].starts_with("0,1,ok,"));
    assert!(records[2].starts_with("1,999999,error,"));
    assert!(records[3].starts_with("2,-1,ok,"));
    assert_eq!(&records[1][1..], &records[4][1..]);
    assert!(std::str::from_utf8(&parallel.stderr)
        .unwrap()
        .contains("\"failed\":1"));
}

#[test]
fn invalid_overrides_return_no_trajectory() {
    let fixture = Fixture::new();
    for args in [
        vec![
            "--dt", "0.1", "--steps", "4", "--param", "rate=1", "--param", "RATE=2",
        ],
        vec!["--dt", "0.1", "--steps", "4", "--initial", "nope=2"],
        vec!["--dt", "NaN", "--steps", "4"],
    ] {
        let result = fixture.run("run", &args);
        assert!(!result.status.success());
        assert!(result.stdout.is_empty());
        assert!(std::str::from_utf8(&result.stderr)
            .unwrap()
            .starts_with("{\"error\":"));
    }
}

#[test]
fn precancelled_run_reports_zero_observations_and_its_backend() {
    let source = Fixture::new();
    let result = source.run(
        "run",
        &["--steps", "4", "--cancel-file", source.0.to_str().unwrap()],
    );
    assert!(!result.status.success());
    assert_eq!(
        std::str::from_utf8(&result.stdout).unwrap().trim(),
        "time,x"
    );
    let report = std::str::from_utf8(&result.stderr).unwrap();
    assert!(report.contains("\"status\":\"cancelled\"") && report.contains("\"rows\":0"));
}
