//! Shared scientific reports for model clients. No filesystem or ambient state.
use crate::{Error, Experiment};
use std::collections::BTreeMap;
use std::fmt::Write;
use std::sync::atomic::{AtomicBool, Ordering};
mod amplitude;
mod boundary;
mod doubling;
mod dynamics;
mod equilibrium_switch;
mod linear;
mod mesh_branch;
mod session;
mod statistics;
mod studies;

pub struct Report {
    pub json: String,
    /// The primary numerical table, including its independent coordinate in column zero.
    pub columns: Vec<String>,
    pub rows: Vec<Vec<f64>>,
    pub summary: String,
    pub complete: bool,
}

impl Report {
    /// Worker payload. Columns match the ABI's primary numerical table.
    pub fn to_browser_json(&self) -> String {
        format!(
            r#"{{"science":{},"table":{{"names":{},"values":{}}},"summary":{}}}"#,
            self.json,
            names(&self.columns),
            matrix(&self.rows),
            quote(&self.summary)
        )
    }
}
fn quote(s: &str) -> String {
    let mut out = String::from("\"");
    for c in s.chars() {
        match c {
            '"' | '\\' => {
                out.push('\\');
                out.push(c);
            }
            c if c.is_control() => write!(&mut out, "\\u{:04x}", c as u32).unwrap(),
            _ => out.push(c),
        }
    }
    out.push('"');
    out
}
fn array<T>(xs: &[T], element: impl Fn(&T) -> String) -> String {
    format!("[{}]", xs.iter().map(element).collect::<Vec<_>>().join(","))
}
fn numbers(xs: &[f64]) -> String {
    array(xs, |x| x.to_string())
}
fn names(xs: &[String]) -> String {
    array(xs, |x| quote(x))
}
fn matrix(xs: &[Vec<f64>]) -> String {
    array(xs, |x| numbers(x))
}
fn pairs(xs: &[(f64, f64)]) -> String {
    array(xs, |(x, y)| format!("[{x},{y}]"))
}
fn table(coordinate: &[f64], values: &[Vec<f64>]) -> Vec<Vec<f64>> {
    coordinate
        .iter()
        .zip(values)
        .map(|(&t, row)| std::iter::once(t).chain(row.iter().copied()).collect())
        .collect()
}
fn columns(first: &str, rest: &[String]) -> Vec<String> {
    std::iter::once(first.to_owned())
        .chain(rest.iter().cloned())
        .collect()
}
fn finite(text: &str) -> Result<f64, Error> {
    text.parse::<f64>()
        .ok()
        .filter(|x| x.is_finite())
        .ok_or_else(|| Error::new("expected a finite number"))
}

struct Options<'a>(BTreeMap<&'a str, &'a str>);
impl<'a> Options<'a> {
    fn required(&self, key: &str) -> Result<&'a str, Error> {
        self.0
            .get(key)
            .copied()
            .ok_or_else(|| Error::new(format!("missing {key}")))
    }
    fn value(&self, key: &str, default: f64) -> Result<f64, Error> {
        self.0.get(key).map_or(Ok(default), |v| finite(v))
    }
    fn count(&self, key: &str, default: usize) -> Result<usize, Error> {
        self.0.get(key).map_or(Ok(default), |v| {
            v.parse().map_err(|_| Error::new(format!("invalid {key}")))
        })
    }
}
fn allowed(op: &str) -> Option<&'static [&'static str]> {
    Some(match op {
        "periodic-multiple" => &[
            "--period",
            "--grid",
            "--tol",
            "--segments",
            "--iterations",
            "--nodes",
        ],
        "periodic-collocation" => &[
            "--period",
            "--grid",
            "--tol",
            "--segments",
            "--iterations",
            "--nodes",
            "--refinements",
            "--redistributions",
        ],
        "bvp" => &["--t0", "--end", "--grid", "--tol", "--iterations"],
        "switch-equilibrium" => &[
            "--vary",
            "--candidate",
            "--radius",
            "--amplitude",
            "--parent-slope",
            "--ds",
            "--steps",
            "--tol",
        ],
        "periodic-double" => &[
            "--vary",
            "--period",
            "--amplitude",
            "--grid",
            "--tol",
            "--verify-radius",
        ],
        "periodic-restart" => &[
            "--vary",
            "--period",
            "--ds",
            "--steps",
            "--grid",
            "--tol",
            "--entry",
            "--value",
            "--anchor",
            "--normal",
            "--tangent",
            "--next-step",
        ],
        "spectrum" => &["--duration", "--interval", "--dt", "--transient"],
        "mesh-branch" => &[
            "--checkpoint",
            "--nodes",
            "--knots",
            "--remesh",
            "--target-defect",
            "--guard-defect",
            "--min-half-period-separation",
            "--stability-grid",
            "--stability-blocks",
            "--turn-tol",
            "--redistributions",
            "--method",
            "--vary",
            "--period",
            "--segments",
            "--grid",
            "--tol",
            "--ds",
            "--steps",
        ],
        "phase-amplitude" => &[
            "--period", "--grid", "--tol", "--index", "--delta", "--times",
        ],
        "isochrons" => &[
            "--period",
            "--grid",
            "--tol",
            "--phases",
            "--steps",
            "--reach",
            "--periods",
        ],
        "phase-response" => &["--period", "--grid", "--tol"],
        "phase-interaction" => &[
            "--period",
            "--grid",
            "--tol",
            "--matrix",
            "--lags",
            "--detuning",
            "--strength",
        ],
        "phase-drift" => &[
            "--odd",
            "--period",
            "--strength",
            "--detuning",
            "--phase",
            "--times",
        ],
        "hopf" => &["--vary"],
        "hopf-orbit" => &["--vary", "--period", "--grid", "--tol", "--amplitude"],
        "section" => &[
            "--axis",
            "--level",
            "--direction",
            "--dt",
            "--total",
            "--method",
            "--t0",
            "--bound",
            "--nout",
            "--trans",
        ],
        "study" => &[
            "--kind", "--name", "--values", "--dt", "--steps", "--method", "--t0", "--bound",
        ],
        "convergence" => &["--levels", "--dt", "--steps", "--method", "--t0", "--bound"],
        "statistics" => &[
            "--x",
            "--y",
            "--max-lag",
            "--bins",
            "--frequencies",
            "--method",
            "--t0",
            "--bound",
            "--dt",
            "--steps",
        ],
        "mimo" => &["--inputs", "--outputs", "--omega"],
        _ => return None,
    })
}
pub fn supports(operation: &str) -> bool {
    allowed(operation).is_some()
        && !matches!(operation, "periodic-multiple" | "periodic-collocation")
}
pub fn compute(
    exp: &mut Experiment,
    hash: &str,
    op: &str,
    args: &[(&str, &str)],
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let allowed = allowed(op).ok_or_else(|| Error::new("unknown scientific operation"))?;
    let mut opts = Options(BTreeMap::new());
    for &(k, v) in args {
        if !allowed.contains(&k) || opts.0.insert(k, v).is_some() {
            return Err(Error::new(format!(
                "unknown or repeated scientific option {k}"
            )));
        }
    }
    if op == "bvp" {
        return boundary::compute(exp, hash, &opts, cancel);
    }
    if op == "periodic-restart" {
        return session::compute(exp, hash, &opts, cancel);
    }
    if matches!(op, "periodic-multiple" | "periodic-collocation") {
        return dynamics::mesh(exp, hash, op, &opts, cancel);
    }
    if cancel.load(Ordering::Acquire)
        && !(op == "periodic-double" && opts.0.contains_key("--verify-radius"))
        && !matches!(
            op,
            "spectrum" | "study" | "statistics" | "convergence" | "switch-equilibrium"
        )
    {
        return Err(Error::new("scientific request cancelled"));
    }
    let model = exp.model();
    let deps = model
        .dependencies()
        .iter()
        .map(|(k, v)| format!("{}:{}", quote(k), quote(v)))
        .collect::<Vec<_>>()
        .join(",");
    let analysis = if op == "section" {
        "sampled_section"
    } else {
        op
    };
    let evaluator = if model.register_stats().is_some() {
        "register"
    } else {
        "stack"
    };
    let header = format!(
        r#"{{"schema_version":1,"backend":"rust","analysis":{},"source_sha256":{},"dependencies":{{{deps}}},"output_precision":"binary64","rhs_evaluator":"{evaluator}","states":{},"parameters":{},"parameter_values":{},"initial":{}"#,
        quote(analysis),
        quote(hash),
        names(model.states()),
        names(model.parameters()),
        numbers(exp.parameter_values()),
        numbers(exp.initial_values())
    );
    let mut report = match op {
        "switch-equilibrium" => equilibrium_switch::compute(exp, &opts, cancel)?,
        "periodic-double" => doubling::compute(exp, &opts, cancel)?,
        "phase-amplitude" | "isochrons" => {
            amplitude::compute(exp, &opts, op == "isochrons", cancel)?
        }
        "mesh-branch" => mesh_branch::compute(exp, &opts, cancel)?,
        "spectrum" => dynamics::spectrum(exp, &opts, cancel)?,
        "phase-response" | "phase-interaction" => {
            dynamics::phase(exp, &opts, op == "phase-interaction", cancel)?
        }
        "phase-drift" => dynamics::drift(&opts, cancel)?,
        "hopf" | "hopf-orbit" => dynamics::hopf(exp, &opts, op == "hopf-orbit", cancel)?,
        "section" => linear::section(exp, &opts, cancel)?,
        "study" => studies::study(exp, &opts, cancel)?,
        "convergence" => studies::convergence(exp, &opts, cancel)?,
        "statistics" => statistics::analyze(exp, &opts, cancel)?,
        "mimo" => linear::mimo(exp, &opts, cancel)?,
        _ => unreachable!(),
    };
    report.json = format!("{header},{}}}", report.json);
    if report.json.len() > 8 * 1024 * 1024 {
        return Err(Error::new(
            "scientific report exceeds 8 MiB; use a smaller grid",
        ));
    }
    Ok(report)
}
