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
fn unicode_model_and_resource_directory_preserve_source_bytes_and_table_values() {
    let dir = std::env::temp_dir().join(format!("xpplab-José-λ-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    let path = dir.join("oscilación.ode");
    let source =
        "# cálculo\r\ntable drive data.tab\r\nx'=drive(t)\r\n@ dt=.125,total=2\r\ndone\r\n";
    fs::write(&path, source).unwrap();
    fs::write(dir.join("data.tab"), "3\n0\n2\n1\n3\n5\n").unwrap();
    let execute = |cmd, opts: &[&str]| {
        Command::new(env!("CARGO_BIN_EXE_xpplab-rs"))
            .env("XPPLAB_RUST_RESOURCE_DIR", &dir)
            .arg(cmd)
            .arg(&path)
            .args(opts)
            .output()
            .unwrap()
    };
    let copy = execute("source", &["copy"]);
    assert!(copy.status.success());
    assert_eq!(copy.stdout, source.as_bytes());
    let run = execute("run", &[]);
    let text = std::str::from_utf8(&run.stdout).unwrap();
    assert!(run.status.success(), "{:?}", run.stderr);
    let rows: Vec<_> = text
        .lines()
        .skip(1)
        .map(|s| s.split_once(',').unwrap())
        .collect();
    assert_eq!(rows.len(), 17);
    for (i, (t, x)) in rows.into_iter().enumerate() {
        let expected = i as f64 / 8.;
        assert_eq!(t.parse::<f64>().unwrap(), expected);
        let analytical = expected + expected * expected;
        let observed = x.parse::<f64>().unwrap();
        assert_eq!(observed as f32, analytical as f32);
        assert!((observed - analytical).abs() <= 8. * f64::EPSILON * analytical.max(1.));
    }
    fs::remove_file(path).unwrap();
    fs::remove_file(dir.join("data.tab")).unwrap();
    fs::remove_dir(dir).unwrap();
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
    for evaluator in ["stack", "register"] {
        let explicit = fixture.run("rhs", &["--time", "3", "--evaluator", evaluator]);
        assert!(explicit.status.success());
        assert_eq!(
            std::str::from_utf8(&explicit.stdout).unwrap().trim(),
            format!("{{\"time\":3,\"rhs\":[2],\"evaluator\":\"{evaluator}\"}}")
        );
    }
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
