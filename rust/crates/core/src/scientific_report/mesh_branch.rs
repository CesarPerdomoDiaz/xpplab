use super::*;
use crate::analysis::periodic::{
    mesh_branch::{continue_mesh, Method},
    BranchOptions, ShootingOptions,
};

pub(super) fn compute(
    exp: &mut Experiment,
    a: &Options,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let method = a.required("--method")?;
    let passes = a.count("--redistributions", 0)?;
    let selection = match method {
        "multiple" if passes > 0 => return Err(Error::new("redistribution requires collocation")),
        "collocation" if passes > 0 => Method::Redistributed(passes),
        "multiple" => Method::Multiple,
        "collocation" => Method::Collocation,
        _ => {
            return Err(Error::new(
                "mesh branch method must be multiple or collocation",
            ))
        }
    };
    let parameter = a.required("--vary")?;
    let period = finite(a.required("--period")?)?;
    let segments = a.count("--segments", 8)?;
    let ds = finite(a.required("--ds")?)?;
    let count = a.count("--steps", 8)?;
    let settings = ShootingOptions {
        steps: a.count("--grid", 256)?,
        tolerance: a.value("--tol", 1e-9)?,
        ..Default::default()
    };
    let result = continue_mesh(
        exp,
        parameter,
        period,
        selection,
        segments,
        BranchOptions {
            shooting: settings,
            ds,
            points: count,
        },
        cancel,
    )?;
    let points = array(&result.points, |p| {
        format!(
            r#"{{"parameter":{},"period":{},"residual":{},"nodes":{},"parameter_tangent":{}}}"#,
            p.parameter,
            p.period,
            p.residual,
            matrix(&p.nodes),
            p.tangent_parameter
                .map_or_else(|| "null".into(), |x| x.to_string())
        )
    });
    let brackets = array(&result.fold_brackets, |v| format!("[{},{}]", v[0], v[1]));
    let edges = array(&result.normalized_edges, |v| v.to_string());
    let json = format!(
        r#""method":"mesh_pseudo_arclength","normalized_edges":{edges},"redistributions":{passes},"discretization":{},"parameter":{},"segments":{segments},"grid":{},"tolerance":{},"period_guess":{period},"ds":{ds},"requested_points":{count},"termination":{},"message":{},"fold_brackets":{brackets},"points":{points}"#,
        quote(method),
        quote(parameter),
        settings.steps,
        settings.tolerance,
        quote(result.termination),
        result
            .message
            .as_ref()
            .map_or_else(|| "null".into(), |m| quote(m))
    );
    let rows = result
        .points
        .iter()
        .map(|p| vec![p.parameter, p.period, p.residual])
        .collect();
    Ok(Report {
        json,
        columns: vec!["parameter".into(), "period".into(), "residual".into()],
        rows,
        summary: format!(
            "{} corrected {method} points, {}",
            result.points.len(),
            result.termination
        ),
        complete: result.termination == "completed",
    })
}
