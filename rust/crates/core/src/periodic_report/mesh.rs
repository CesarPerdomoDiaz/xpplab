use super::{array, orbit_fields, pair, quote, row};
use crate::{
    analysis::periodic::{
        multiple::{shoot_multiple, MeshOrbit},
        ShootingOptions,
    },
    Error, Experiment,
};
use std::sync::atomic::AtomicBool;

fn optional(x: Option<f64>) -> String {
    x.map_or_else(|| "null".into(), |x| x.to_string())
}
fn matrix(x: &[Vec<f64>]) -> String {
    array(x, |v| row(v))
}
pub(super) fn special(p: &crate::analysis::periodic::SpecialPoint) -> String {
    let point = |s: &crate::analysis::periodic::Localized| {
        format!(
            r#"{{"parameter":{},"period":{},"state":{},"multipliers":{},"test_value":{},"residual":{},"phase_residual":{},"arclength_width":{},"slope":{}}}"#,
            s.parameter,
            s.period,
            row(&s.state),
            array(&s.multipliers, pair),
            s.test_value,
            s.residual,
            s.phase_residual,
            s.arclength_width,
            s.slope
        )
    };
    format!(
        r#"{{"kind":{},"bracket":[{},{}],"status":{},"message":{},"coarse":{},"refined":{},"parameter_mesh_shift":{}}}"#,
        quote(p.kind),
        p.bracket.0,
        p.bracket.1,
        quote(p.status),
        p.message.as_deref().map_or_else(|| "null".into(), quote),
        p.coarse.as_ref().map_or_else(|| "null".into(), point),
        p.refined.as_ref().map_or_else(|| "null".into(), point),
        optional(p.parameter_mesh_shift)
    )
}
pub(super) fn fields(out: &MeshOrbit) -> String {
    let orbit = out
        .orbit
        .as_ref()
        .map_or_else(|| "null".into(), |o| format!("{{{}}}", orbit_fields(o)));
    let transverse=out.transverse.as_ref().map_or_else(||"null".into(),|s|format!(r#"{{"method":{},"neutral_mode":"autonomous_time_shift","multipliers":{},"projected_multipliers":{},"log_moduli":{},"neutral_transport_error":{},"neutral_transport_sum":{},"planar_divergence_log_multiplier":{}}}"#,quote(if s.planar_divergence.is_some(){"planar_liouville"}else{"segmented_tangent_quotient"}),array(&s.multipliers,pair),array(&s.projected_multipliers,pair),array(&s.log_moduli,|v|optional(*v)),s.neutral_transport_error,s.neutral_transport_sum,optional(s.planar_divergence)));
    format!(
        r#""termination":{},"message":{},"nodes":{},"period":{},"residual":{},"phase_residual":{},"iterations":{},"evaluations":{},"residual_history":{},"step_factors":{},"segment_residuals":{},"segment_matrices":{},"scaled_condition":{},"smallest_pivot":{},"jacobian_nonzeros":{},"transverse":{},"orbit":{}"#,
        quote(out.termination),
        out.message.as_deref().map_or_else(|| "null".into(), quote),
        matrix(&out.nodes),
        out.period,
        optional(out.residual),
        optional(out.phase_residual),
        out.step_factors.len(),
        out.evaluations,
        row(&out.residual_history),
        row(&out.step_factors),
        row(&out.segment_residuals),
        array(&out.segment_matrices, |mat| matrix(mat)),
        optional(out.scaled_condition),
        optional(out.smallest_pivot),
        out.jacobian_nonzeros,
        transverse,
        orbit
    )
}
pub(super) fn prefix(
    exp: &Experiment,
    hash: &str,
    period: f64,
    options: ShootingOptions,
    segments: usize,
    nodes: Option<&[Vec<f64>]>,
) -> String {
    let m = exp.model();
    let dependencies = m
        .dependencies()
        .iter()
        .map(|(k, v)| format!("{}:{}", quote(k), quote(v)))
        .collect::<Vec<_>>()
        .join(",");
    format!(
        r#""schema_version":1,"backend":"rust","output_precision":"binary64","rhs_evaluator":"{}","source_sha256":{},"dependencies":{{{dependencies}}},"states":{},"parameters":{},"parameter_values":{},"initial":{},"period_guess":{period},"grid":{},"segments":{segments},"tolerance":{},"max_iterations":{},"node_seed":{}"#,
        if m.register_stats().is_some() {
            "register"
        } else {
            "stack"
        },
        quote(hash),
        array(m.states(), |s| quote(s)),
        array(m.parameters(), |s| quote(s)),
        row(exp.parameter_values()),
        row(exp.initial_values()),
        options.steps,
        options.tolerance,
        options.max_iterations,
        nodes.map_or_else(|| "null".into(), matrix)
    )
}

pub fn multiple(
    exp: &Experiment,
    hash: &str,
    period: f64,
    options: ShootingOptions,
    segments: usize,
    nodes: Option<&[Vec<f64>]>,
    cancel: &AtomicBool,
) -> Result<String, Error> {
    multiple_result(exp, hash, period, options, segments, nodes, cancel).map(|p| p.0)
}
pub fn multiple_result(
    exp: &Experiment,
    hash: &str,
    period: f64,
    options: ShootingOptions,
    segments: usize,
    nodes: Option<&[Vec<f64>]>,
    cancel: &AtomicBool,
) -> Result<(String, MeshOrbit), Error> {
    let out = shoot_multiple(
        exp,
        exp.initial_values(),
        period,
        options,
        segments,
        nodes,
        cancel,
    )?;
    let json = format!(
        r#"{{{},"analysis":"periodic_multiple","method":"multiple_shooting_rk4",{}}}"#,
        prefix(exp, hash, period, options, segments, nodes),
        fields(&out)
    );
    Ok((json, out))
}

/// (initial intervals, number of uniform mesh doublings).
pub fn collocation(
    exp: &Experiment,
    hash: &str,
    period: f64,
    options: ShootingOptions,
    mesh: (usize, usize),
    nodes: Option<&[Vec<f64>]>,
    cancel: &AtomicBool,
) -> Result<String, Error> {
    collocation_result(exp, hash, period, options, mesh, nodes, cancel).map(|p| p.0)
}
pub fn collocation_result(
    exp: &Experiment,
    hash: &str,
    period: f64,
    options: ShootingOptions,
    mesh: impl Into<crate::analysis::periodic::collocation::MeshPlan>,
    nodes: Option<&[Vec<f64>]>,
    cancel: &AtomicBool,
) -> Result<(String, MeshOrbit), Error> {
    let mesh = mesh.into();
    let cells = mesh.intervals;
    let refinements = mesh.refinements;
    let redistributions = mesh.redistributions;
    let result = crate::analysis::periodic::collocation::collocate(
        exp,
        exp.initial_values(),
        period,
        options,
        mesh,
        nodes,
        cancel,
    )?;
    let history = array(&result.refinement, |p| {
        format!(
            r#"{{"intervals":{},"period":{},"collocation_residual":{},"off_node_defect":{},"period_change":{},"aligned_node_change":{}}}"#,
            p.intervals,
            p.period,
            p.max_collocation_defect,
            p.max_between_node_defect,
            optional(p.period_change),
            optional(p.aligned_node_change)
        )
    });
    let json = format!(
        r#"{{{},"analysis":"periodic_collocation","method":"hermite_simpson_lobatto_iiia","requested_refinements":{refinements},"requested_redistributions":{redistributions},"normalized_edges":{},"refinement":{history},"integrated_defect":{},{}}}"#,
        prefix(exp, hash, period, options, cells, nodes),
        row(&result.edges),
        optional(result.integrated_defect),
        fields(&result.solution)
    );
    Ok((json, result.solution))
}
