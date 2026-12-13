//! Common report contract for native clients and WebAssembly. Array order follows source states.
use crate::analysis::periodic::{
    continue_orbits, shoot, BranchOptions, PeriodicBranch, PeriodicOrbit, ShootingOptions,
};
use crate::{Error, Experiment};
use std::fmt::Write;
use std::sync::atomic::AtomicBool;

fn quote(value: &str) -> String {
    let mut out = String::from("\"");
    for ch in value.chars() {
        match ch {
            '"' | '\\' => {
                out.push('\\');
                out.push(ch);
            }
            c if c.is_control() => write!(&mut out, "\\u{:04x}", c as u32).unwrap(),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn array<T>(values: &[T], element: impl Fn(&T) -> String) -> String {
    format!(
        "[{}]",
        values.iter().map(element).collect::<Vec<_>>().join(",")
    )
}
fn number(x: &f64) -> String {
    x.to_string()
}
fn row(values: &[f64]) -> String {
    array(values, number)
}
fn pair(p: &(f64, f64)) -> String {
    format!("[{},{}]", p.0, p.1)
}

pub enum Solution {
    Orbit(PeriodicOrbit),
    Branch(PeriodicBranch),
}

pub struct Report {
    pub json: String,
    pub solution: Solution,
}

pub struct Branch<'a> {
    pub parameter: &'a str,
    pub ds: f64,
    pub points: usize,
}

/// Solve from the experiment's current state and parameters, preserving their
/// input values in the receipt even when continuation changes the experiment.
pub fn solve(
    exp: &mut Experiment,
    hash: &str,
    period: f64,
    options: ShootingOptions,
    branch: Option<Branch<'_>>,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    solve_from(exp, hash, period, options, branch, None, cancel)
}

pub(crate) fn solve_from(
    exp: &mut Experiment,
    hash: &str,
    period: f64,
    options: ShootingOptions,
    branch: Option<Branch<'_>>,
    restart: Option<&crate::analysis::periodic::Restart>,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let model = exp.model();
    let states = array(model.states(), |s| quote(s));
    let parameters = array(model.parameters(), |s| quote(s));
    let dependencies = model
        .dependencies()
        .iter()
        .map(|(k, v)| format!("{}:{}", quote(k), quote(v)))
        .collect::<Vec<_>>()
        .join(",");
    let seed = exp.initial_values().to_vec();
    let pars = row(exp.parameter_values());
    let prefix = format!(
        r#""schema_version":1,"backend":"rust","source_sha256":{},"dependencies":{{{dependencies}}},"states":{states},"parameters":{parameters},"parameter_values":{pars},"initial":{},"period_guess":{period},"grid":{},"tolerance":{},"max_iterations":{}"#,
        quote(hash),
        row(&seed),
        options.steps,
        options.tolerance,
        options.max_iterations
    );
    if let Some(b) = branch {
        let settings = BranchOptions {
            shooting: options,
            ds: b.ds,
            points: b.points,
        };
        let branch = if let Some(r) = restart {
            crate::analysis::periodic::resume_orbits(exp, b.parameter, r, settings, cancel)?
        } else {
            continue_orbits(exp, &seed, period, b.parameter, settings, cancel)?
        };
        let points = array(&branch.points, |p| {
            format!(
                r#"{{"parameter":{},"state":{},"period":{},"minima":{},"maxima":{},"multipliers":{},"stability":{},"residual":{},"tangent":{},"next_step":{}}}"#,
                p.parameter,
                row(&p.state),
                p.period,
                row(&p.minima),
                row(&p.maxima),
                array(&p.multipliers, pair),
                quote(p.stability),
                p.residual,
                p.tangent.as_ref().map_or_else(|| "null".into(), |v| row(v)),
                p.next_step.map_or_else(|| "null".into(), |v| v.to_string())
            )
        });
        let folds = array(&branch.fold_brackets, |(a, b)| format!("[{a},{b}]"));
        let specials = array(&branch.special_points, mesh::special);
        let localized_folds = format!(
            "[{}]",
            branch
                .special_points
                .iter()
                .filter(|x| x.kind == "fold" && x.status == "localized")
                .map(mesh::special)
                .collect::<Vec<_>>()
                .join(",")
        );
        let message = branch
            .message
            .as_deref()
            .map_or_else(|| "null".into(), quote);
        let json = format!(
            r#"{{{prefix},"analysis":"periodic_branch","method":"pseudo_arclength_single_shooting_rk4","parameter":{},"ds":{},"requested_points":{},"phase_anchor":{},"phase_normal":{},"termination":{},"message":{message},"points":{points},"fold_brackets":{folds},"localized_folds":{localized_folds},"special_points":{specials}}}"#,
            quote(b.parameter),
            b.ds,
            b.points,
            row(&branch.phase_anchor),
            row(&branch.phase_normal),
            quote(branch.termination)
        );
        Ok(Report {
            json,
            solution: Solution::Branch(branch),
        })
    } else {
        let orbit = shoot(exp, &seed, period, options, cancel)?;
        let json = format!(
            r#"{{{prefix},"analysis":"periodic_orbit","method":"phase_fixed_single_shooting_rk4",{}}}"#,
            orbit_fields(&orbit)
        );
        Ok(Report {
            json,
            solution: Solution::Orbit(orbit),
        })
    }
}

fn orbit_fields(o: &PeriodicOrbit) -> String {
    let condition = o
        .bordered_condition
        .map_or_else(|| "null".into(), |v| v.to_string());
    format!(
        r#""state":{},"period":{},"residual":{},"phase_residual":{},"iterations":{},"monodromy":{},"multipliers":{},"neutral_index":{},"neutral_error":{},"neutral_flow_error":{},"bordered_condition":{},"stability":{},"times":{},"samples":{},"divergence_integral":{},"evaluations":{},"phase_slope":{}"#,
        row(&o.state),
        o.period,
        o.residual,
        o.phase_residual,
        o.iterations,
        array(&o.monodromy, |r| row(r)),
        array(&o.multipliers, pair),
        o.neutral_index,
        o.neutral_error,
        o.neutral_flow_error,
        condition,
        quote(o.stability),
        row(&o.times),
        array(&o.samples, |r| row(r)),
        o.divergence_integral,
        o.evaluations,
        o.phase_slope
    )
}

mod mesh;
pub use mesh::{collocation, collocation_result, multiple, multiple_result};
