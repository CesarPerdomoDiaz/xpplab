use super::*;
use crate::{
    analysis::periodic::{Restart, ShootingOptions},
    periodic_report::{self, Branch, Solution},
};

pub(super) fn compute(
    exp: &mut Experiment,
    hash: &str,
    a: &Options,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let vector = |key: &str| -> Result<Vec<f64>, Error> {
        let v = a.required(key)?;
        if v.len() > 1024 || v.split(',').count() > 10 {
            return Err(Error::new("periodic restart vector too long"));
        }
        v.split(',').map(finite).collect()
    };
    let period = finite(a.required("--period")?)?;
    let checkpoint = Restart {
        state: vector("--entry")?,
        period,
        parameter: finite(a.required("--value")?)?,
        phase_anchor: vector("--anchor")?,
        phase_normal: vector("--normal")?,
        tangent: vector("--tangent")?,
        next_step: finite(a.required("--next-step")?)?,
    };
    let settings = ShootingOptions {
        steps: a.count("--grid", 256)?,
        tolerance: a.value("--tol", 1e-9)?,
        ..Default::default()
    };
    let b = Branch {
        parameter: a.required("--vary")?,
        ds: finite(a.required("--ds")?)?,
        points: a.count("--steps", 2)?,
    };
    let report = periodic_report::solve_from(
        exp,
        hash,
        period,
        settings,
        Some(b),
        Some(&checkpoint),
        cancel,
    )?;
    let Solution::Branch(branch) = report.solution else {
        unreachable!()
    };
    let rows = branch
        .points
        .iter()
        .map(|p| vec![p.parameter, p.period, p.residual])
        .collect();
    Ok(Report {
        json: report.json,
        columns: vec!["parameter".into(), "period".into(), "residual".into()],
        rows,
        summary: format!("Restarted {} periodic points", branch.points.len()),
        complete: branch.termination == "completed",
    })
}
