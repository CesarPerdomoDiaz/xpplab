use super::*;
use crate::analysis::periodic::{
    mesh_branch::{
        continue_mesh_guarded, Branch, Checkpoint, HalfPeriodCheck, MeshChange, MeshCheck,
        MeshStart, Method, PlanarEstimate, PlanarGrid, PlanarReport, Point, SegmentGuards,
        TurnReport, MAX_CHECKPOINT_BYTES,
    },
    BranchOptions, ShootingOptions,
};

fn initial(
    exp: &mut Experiment,
    a: &Options,
    nodes: Option<&[Vec<f64>]>,
    knots: Option<&[f64]>,
    guards: SegmentGuards,
    cancel: &AtomicBool,
) -> Result<Branch, Error> {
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
    continue_mesh_guarded(
        exp,
        parameter,
        period,
        MeshStart {
            method: selection,
            segments,
            nodes,
            knots,
        },
        BranchOptions {
            shooting: settings,
            ds,
            points: count,
        },
        guards,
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

fn point(p: &Point) -> String {
    format!(
        r#"{{"parameter":{},"period":{},"residual":{},"nodes":{},"parameter_tangent":{}}}"#,
        p.parameter,
        p.period,
        p.residual,
        matrix(&p.nodes),
        p.tangent_parameter
            .map_or_else(|| "null".into(), |x| x.to_string())
    )
}

fn defect_checks(checks: &[MeshCheck]) -> String {
    array(checks, |c| {
        format!(
            r#"{{"period":{},"parameter":{},"scaled_defect":{},"scaled_integrated_defect":{},"accepted":{}}}"#,
            c.period, c.parameter, c.scaled_defect, c.scaled_integrated_defect, c.accepted
        )
    })
}

fn half_period_checks(checks: &[HalfPeriodCheck]) -> String {
    array(checks, |c| {
        format!(
            r#"{{"period":{},"parameter":{},"at_section":{},"minimum":{},"maximum":{},"minimum_node":{},"accepted":{}}}"#,
            c.period, c.parameter, c.at_section, c.minimum, c.maximum, c.minimum_node, c.accepted
        )
    })
}

fn turns(report: &TurnReport) -> String {
    let unresolved = report
        .unresolved_bracket
        .map_or_else(|| "null".to_owned(), |[i, j]| format!("[{i},{j}]"));
    let turns = array(&report.turns, |t| {
        let [i, j] = t.bracket;
        format!(
            r#"{{"bracket":[{i},{j}],"kind":{},"width":{},"endpoint_slopes":{},"bisections":{},"point":{}}}"#,
            quote(t.kind),
            t.width,
            numbers(&t.endpoint_slopes),
            t.bisections,
            point(&t.point)
        )
    });
    let mut checks = if report.defect_checks.is_empty() {
        String::new()
    } else {
        format!(
            r#","defect_checks":{}"#,
            defect_checks(&report.defect_checks)
        )
    };
    if !report.half_period_checks.is_empty() {
        write!(
            &mut checks,
            r#","half_period_checks":{}"#,
            half_period_checks(&report.half_period_checks)
        )
        .unwrap();
    }
    format!(
        r#"{{"requested_width":{},"work_units":{},"unresolved_bracket":{unresolved},"turns":{turns}{checks}}}"#,
        report.tolerance, report.work_units
    )
}

fn optional_number(value: Option<f64>) -> String {
    value.map_or_else(|| "null".to_owned(), |v| v.to_string())
}

fn planar_grid(grid: &Option<PlanarGrid>) -> String {
    let Some(g) = grid else {
        return "null".to_owned();
    };
    format!(
        r#"{{"log_multiplier":{},"projected_log_multiplier":{},"projection_error_sum":{},"scaled_endpoint_error":{},"scaled_endpoint_sum":{},"neutral_transport_error":{},"neutral_transport_sum":{}}}"#,
        g.log_multiplier,
        optional_number(g.projected_log_multiplier),
        optional_number(g.projection_error_sum),
        g.scaled_endpoint_error,
        g.scaled_endpoint_sum,
        g.neutral_transport_error,
        g.neutral_transport_sum
    )
}

fn estimate(p: &PlanarEstimate) -> String {
    format!(
        r#"{{"stability":{},"message":{},"transverse_multiplier":{},"log_grid_difference":{},"log_resolution_margin":{},"coarse":{},"fine":{}}}"#,
        quote(p.stability),
        p.message
            .as_deref()
            .map_or_else(|| "null".to_owned(), quote),
        optional_number(p.transverse_multiplier),
        optional_number(p.log_grid_difference),
        optional_number(p.log_resolution_margin),
        planar_grid(&p.coarse),
        planar_grid(&p.fine)
    )
}

fn planar(report: &PlanarReport) -> String {
    let projections = if report.blocks_per_interval == 1 {
        String::new()
    } else {
        format!(r#""blocks_per_interval":{},"#, report.blocks_per_interval)
    };
    format!(
        r#"{{"method":"segmented_rk4_divergence",{projections}"coarse_grid":{},"fine_grid":{},"work_units":{},"termination":{},"message":{},"points":{},"turns":{}}}"#,
        report.fine_grid / 2,
        report.fine_grid,
        report.work_units,
        quote(report.termination),
        report
            .message
            .as_deref()
            .map_or_else(|| "null".to_owned(), quote),
        array(&report.points, estimate),
        array(&report.turns, estimate)
    )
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
    if a.0.contains_key("--stability-blocks") && !a.0.contains_key("--stability-grid") {
        return Err(Error::new(
            "planar stability blocks require --stability-grid",
        ));
    }
    let blocks = a.count("--stability-blocks", 1)?;
    let stability_grid = if a.0.contains_key("--stability-grid") {
        let grid = a.count("--stability-grid", 0)?;
        PlanarReport::validate_grid(grid, blocks, 1)?;
        if exp.initial_values().len() != 2
            || exp.model().dynamics() != crate::Dynamics::Ordinary
            || exp.model().uses_time()
        {
            return Err(Error::new(
                "planar stability requires a smooth autonomous two-state ODE",
            ));
        }
        Some(grid)
    } else {
        None
    };
    let guards = SegmentGuards {
        guard_defect: a.0.get("--guard-defect").map(|v| finite(v)).transpose()?,
        min_half_period_separation: a
            .0
            .get("--min-half-period-separation")
            .map(|v| finite(v))
            .transpose()?,
    };
    let mut nodes = None;
    let mut knots = None;
    let mut result = if let Some(text) = a.0.get("--checkpoint") {
        if a.0.keys().any(|k| {
            !matches!(
                *k,
                "--checkpoint"
                    | "--steps"
                    | "--remesh"
                    | "--target-defect"
                    | "--turn-tol"
                    | "--stability-grid"
                    | "--stability-blocks"
                    | "--guard-defect"
                    | "--min-half-period-separation"
            )
        }) {
            return Err(Error::new("mesh checkpoint supplies its own method, parameter, grid, tolerance, period and step size"));
        }
        let bytes = decode(text)?;
        parent = quote(&crate::source_fingerprint(&bytes));
        Checkpoint::resume_from_bytes_with_guards(
            exp,
            &bytes,
            a.count("--steps", 8)?,
            change,
            guards,
            cancel,
        )?
    } else {
        if !matches!(change, MeshChange::Keep) {
            return Err(Error::new("changing a branch mesh requires --checkpoint"));
        }
        // Even maximum-size binary64 guesses fit alongside normal settings
        // on a Windows command line. Bound the text before splitting it.
        if a.0.get("--nodes").is_some_and(|s| s.len() > 14 * 1024) {
            return Err(Error::new("branch nodes exceed 14 KiB"));
        }
        nodes = dynamics::mesh_nodes(a)?;
        if let Some(text) = a.0.get("--knots") {
            if text.len() > 7 * 1024 || text.split(',').count() > 257 {
                return Err(Error::new("mesh knots exceed 7 KiB or 257 boundaries"));
            }
            knots = Some(text.split(',').map(finite).collect::<Result<Vec<_>, _>>()?);
        }
        initial(exp, a, nodes.as_deref(), knots.as_deref(), guards, cancel)?
    };
    let trace_termination = quote(result.termination);
    let mut localization = "null".to_owned();
    let mut localized = None;
    if let Some(value) = a.0.get("--turn-tol") {
        let tolerance = finite(value)?;
        if result.termination == "completed" {
            let report = result.localize_turns(tolerance, cancel)?;
            result.work_units += report.work_units;
            localization = turns(&report);
            if let Some(reason) = &report.message {
                result.termination = if reason.contains("cancelled") {
                    "cancelled"
                } else if reason.contains("budget") {
                    "work_limit"
                } else {
                    "turn_unresolved"
                };
                result.message = Some(reason.clone());
            }
            localized = Some(report);
        }
    }
    let mut stability = None;
    if let Some(grid) = stability_grid {
        let report = if matches!(result.termination, "completed" | "turn_unresolved") {
            result.planar_stability_with(grid, blocks, localized.as_ref(), cancel)?
        } else {
            PlanarReport::validate_grid(grid, blocks, result.normalized_edges.len() - 1)?;
            PlanarReport {
                fine_grid: grid,
                blocks_per_interval: blocks,
                points: vec![],
                turns: vec![],
                termination: "trace_incomplete",
                message: Some("planar stability skipped after an incomplete run".into()),
                work_units: 0,
            }
        };
        result.work_units += report.work_units;
        if report.termination != "completed" && report.termination != "trace_incomplete" {
            result.termination = report.termination;
            result.message = report.message.clone();
        }
        stability = Some(planar(&report));
    }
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
    let points = array(&result.points, point);
    let brackets = array(&result.fold_brackets, |v| format!("[{},{}]", v[0], v[1]));
    let edges = array(&result.normalized_edges, |v| v.to_string());
    let mut json = format!(
        r#""method":"mesh_pseudo_arclength","normalized_edges":{edges},"redistributions":{passes},"discretization":{},"parameter":{},"segments":{segments},"grid":{},"tolerance":{},"period_guess":{period},"ds":{ds},"requested_points":{count},"work_units":{},"checkpoint_format":"XPPMSH01-hex","checkpoint":{checkpoint},"checkpoint_index":{index},"restart_sha256":{parent},"anchor_defect_target":{target},"mesh_checks":{checks},"trace_termination":{trace_termination},"turn_localization":{localization},"termination":{},"message":{},"fold_brackets":{brackets},"points":{points}"#,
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
    if let Some(nodes) = nodes {
        let times = knots.as_deref().map_or_else(|| "null".to_owned(), numbers);
        write!(
            &mut json,
            r#","mesh_seed":{{"phase_anchor":"initial_values","nodes":{},"knots":{times}}}"#,
            matrix(&nodes)
        )
        .unwrap();
    }
    if let Some(guard) = &result.defect_guard {
        let suggestion = guard
            .suggested_intervals
            .map_or_else(|| "null".to_owned(), |m| m.to_string());
        let checks = defect_checks(&guard.checks);
        write!(&mut json,
            r#","defect_guard":{{"target":{},"scales":{},"checks":{checks},"suggested_intervals":{suggestion}}}"#,
            guard.target, numbers(&guard.scales)
        ).unwrap();
    }
    if let Some(guard) = &result.half_period_guard {
        write!(
            &mut json,
            r#","half_period_guard":{{"target":{},"checks":{}}}"#,
            guard.target,
            half_period_checks(&guard.checks)
        )
        .unwrap();
    }
    if let Some(stability) = stability {
        write!(&mut json, r#","planar_stability":{stability}"#).unwrap();
    }
    let mut columns = vec!["parameter".into(), "period".into(), "residual".into()];
    if result.half_period_guard.is_some() {
        columns.push("min_half_period_separation".into());
    }
    let rows = result
        .points
        .iter()
        .enumerate()
        .map(|(i, p)| {
            let mut row = vec![p.parameter, p.period, p.residual];
            if let Some(guard) = &result.half_period_guard {
                row.push(guard.checks[i].minimum);
            }
            row
        })
        .collect();
    Ok(Report {
        json,
        columns,
        rows,
        summary: format!(
            "{} corrected {method} points, {}",
            result.points.len(),
            result.termination
        ),
        complete: result.termination == "completed",
    })
}
