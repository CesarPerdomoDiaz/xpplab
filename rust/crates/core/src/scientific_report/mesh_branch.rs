use super::*;
use crate::analysis::periodic::{
    mesh_branch::{continue_mesh, Branch, Checkpoint, MeshChange, Method, MAX_CHECKPOINT_BYTES},
    BranchOptions, ShootingOptions,
};

fn initial(exp: &mut Experiment, a: &Options, cancel: &AtomicBool) -> Result<Branch, Error> {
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
    continue_mesh(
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
    )
}

fn decode(text: &str) -> Result<Vec<u8>, Error> {
    if text.len() > MAX_CHECKPOINT_BYTES * 2
        || !text.len().is_multiple_of(2)
        || !text.bytes().all(|b| b.is_ascii_hexdigit())
    {
        return Err(Error::new("expected a bounded hexadecimal mesh checkpoint"));
    }
    Ok((0..text.len())
        .step_by(2)
        .map(|i| u8::from_str_radix(&text[i..i + 2], 16).unwrap())
        .collect())
}

pub(super) fn compute(
    exp: &mut Experiment,
    a: &Options,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let change = match (
        a.0.contains_key("--remesh"),
        a.0.contains_key("--target-defect"),
    ) {
        (false, false) => MeshChange::Keep,
        (true, false) => MeshChange::Intervals(a.count("--remesh", 0)?),
        (false, true) => MeshChange::TargetDefect(a.value("--target-defect", 0.)?),
        _ => return Err(Error::new("choose either --remesh or --target-defect")),
    };
    let mut parent = "null".to_owned();
    let result = if let Some(text) = a.0.get("--checkpoint") {
        if a.0.keys().any(|k| {
            !matches!(
                *k,
                "--checkpoint" | "--steps" | "--remesh" | "--target-defect"
            )
        }) {
            return Err(Error::new("mesh checkpoint supplies its own method, parameter, grid, tolerance, period and step size"));
        }
        let bytes = decode(text)?;
        parent = quote(&crate::source_fingerprint(&bytes));
        Checkpoint::resume_from_bytes(exp, &bytes, a.count("--steps", 8)?, change, cancel)?
    } else {
        if !matches!(change, MeshChange::Keep) {
            return Err(Error::new("changing a branch mesh requires --checkpoint"));
        }
        initial(exp, a, cancel)?
    };
    let (method, passes) = match result.method {
        Method::Multiple => ("multiple", 0),
        Method::Collocation => ("collocation", 0),
        Method::Redistributed(n) => ("collocation", n),
    };
    let settings = result.settings.shooting;
    let period = result.period_guess;
    let ds = result.settings.ds;
    let count = result.settings.points;
    let segments = result.normalized_edges.len() - 1;
    let checkpoint = result.checkpoint.as_ref().map_or_else(
        || "null".into(),
        |saved| {
            let mut hex = String::new();
            for b in saved.to_bytes() {
                write!(&mut hex, "{b:02x}").unwrap();
            }
            quote(&hex)
        },
    );
    let index = result
        .checkpoint_index
        .map_or_else(|| "null".into(), |i| i.to_string());
    let target = match change {
        MeshChange::TargetDefect(t) => t.to_string(),
        _ => "null".into(),
    };
    let checks = array(&result.mesh_checks, |c| {
        format!(
            r#"{{"intervals":{},"period":{},"parameter":{},"scaled_defect":{},"scaled_integrated_defect":{},"correction_norm":{},"tangent_alignment":{},"accepted":{}}}"#,
            c.intervals,
            c.period,
            c.parameter,
            c.scaled_defect,
            c.scaled_integrated_defect,
            c.correction_norm,
            c.tangent_alignment,
            c.accepted
        )
    });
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
        r#""method":"mesh_pseudo_arclength","normalized_edges":{edges},"redistributions":{passes},"discretization":{},"parameter":{},"segments":{segments},"grid":{},"tolerance":{},"period_guess":{period},"ds":{ds},"requested_points":{count},"work_units":{},"checkpoint_format":"XPPMSH01-hex","checkpoint":{checkpoint},"checkpoint_index":{index},"restart_sha256":{parent},"anchor_defect_target":{target},"mesh_checks":{checks},"termination":{},"message":{},"fold_brackets":{brackets},"points":{points}"#,
        quote(method),
        quote(&result.parameter),
        settings.steps,
        settings.tolerance,
        result.work_units,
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
