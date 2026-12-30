//! Evidence for the parent crossing and both regular daughter arms.
use super::*;
use crate::analysis::branch::{
    switch::{
        switch_equilibrium, Arm, Coefficients, CriticalPoint, ParentSample, Probe, SwitchOptions,
    },
    BranchPoint,
};

fn parent(p: &ParentSample) -> String {
    format!(
        r#"{{"parameter":{},"state":{},"residual":{},"eigenvalue":{},"unstable_complement":{}}}"#,
        p.parameter,
        numbers(&p.state),
        p.residual,
        p.eigenvalue,
        p.unstable_complement
    )
}

fn critical(c: &CriticalPoint) -> String {
    format!(
        r#"{{"point":{},"bracket_width":{},"right_kernel":{},"left_kernel":{},"null_residual":{},"crossing_slopes":{},"alpha":{}}}"#,
        parent(&c.sample),
        c.width,
        numbers(&c.right),
        numbers(&c.left),
        c.null_residual,
        numbers(&c.crossing_slopes),
        c.alpha
    )
}

fn coefficients(v: &Coefficients) -> String {
    format!(
        r#"{{"amplitude":{},"quadratic":{},"cubic":{},"secant_quadratic":{},"secant_cubic":{}}}"#,
        v.amplitude, v.quadratic, v.cubic, v.secant_quadratic, v.secant_cubic
    )
}

fn probe(p: &Probe) -> String {
    format!(
        r#"{{"amplitude":{},"predicted_parameter":{},"parameter":{},"state":{},"residual":{},"parent_residual":{},"eigenvalue":{},"parameter_ratio":{},"mode_ratio":{}}}"#,
        p.amplitude,
        p.predicted_parameter,
        p.parameter,
        numbers(&p.state),
        p.residual,
        p.parent_residual,
        p.eigenvalue,
        p.parameter_ratio,
        p.mode_ratio
    )
}

fn point(p: &BranchPoint) -> String {
    let eq = &p.equilibrium;
    format!(
        r#"{{"parameter":{},"state":{},"tangent":{},"ds":{},"residual":{},"corrector_iterations":{},"eigenvalues":{},"stability":{}}}"#,
        p.parameter,
        numbers(&eq.state),
        numbers(&p.tangent),
        p.step_size,
        eq.residual,
        p.corrector_iterations,
        pairs(&eq.eigenvalues),
        quote(eq.stability)
    )
}

fn arm(a: &Arm) -> String {
    format!(
        r#"{{"sign":{},"parameter_direction":{},"tangent_at_crossing":{},"points":{},"termination":{},"message":{}}}"#,
        a.sign,
        a.parameter_direction,
        numbers(&a.tangent_at_crossing),
        array(&a.points, point),
        quote(a.termination),
        a.message.as_deref().map_or_else(|| "null".into(), quote)
    )
}

pub(super) fn compute(exp: &Experiment, a: &Options, cancel: &AtomicBool) -> Result<Report, Error> {
    let parameter = a.required("--vary")?;
    let settings = SwitchOptions {
        candidate: finite(a.required("--candidate")?)?,
        radius: a.value("--radius", 0.01)?,
        amplitude: a.value("--amplitude", 0.04)?,
        ds: a.value("--ds", 0.025)?,
        points: a.count("--steps", 10)?,
        tolerance: a.value("--tol", 1e-10)?,
    };
    let slope =
        a.0.get("--parent-slope")
            .map(|text| {
                if text.len() > 512 || text.split(',').count() > 8 {
                    return Err(Error::new(
                        "an affine parent has at most eight finite slopes",
                    ));
                }
                text.split(',')
                    .map(finite)
                    .collect::<Result<Vec<_>, Error>>()
            })
            .transpose()?;
    let result = switch_equilibrium(exp, parameter, slope.as_deref(), settings, cancel)?;
    let parent_index = exp
        .model()
        .parameters()
        .iter()
        .position(|k| k.eq_ignore_ascii_case(parameter))
        .unwrap();
    let mut json = format!(
        r#""method":"affine_parent_equilibrium_switch","parameter":{},"candidate":{},"radius":{},"amplitude":{},"ds":{},"points_per_arm":{},"tolerance":{},"work_units":{},"parent":{{"parameter":{},"state":{},"slope":{},"residual":{},"samples":{}}}"#,
        quote(parameter),
        settings.candidate,
        settings.radius,
        settings.amplitude,
        settings.ds,
        settings.points,
        settings.tolerance,
        result.work_units,
        exp.parameter_values()[parent_index],
        numbers(exp.initial_values()),
        numbers(&result.parent_slope),
        result
            .anchor_residual
            .map_or_else(|| "null".into(), |v| v.to_string()),
        array(&result.parent_samples, parent)
    );
    write!(&mut json,
        r#","paired_work":{},"critical":{},"coefficients":{},"probes":{},"family":{},"arms":{},"stage":{},"termination":{},"message":{}"#,
        array(&result.paired_work, u64::to_string),
        result.critical.as_ref().map_or_else(||"null".into(),critical),
        array(&result.coefficients,coefficients),array(&result.probes,probe),
        result.family.map_or_else(||"null".into(),quote),array(&result.arms,arm),
        quote(result.stage),quote(result.termination),result.message.as_deref().map_or_else(||"null".into(),quote)
    ).unwrap();
    let mut labels = columns("parameter", exp.model().states());
    labels.extend([
        "arm_sign".to_owned(),
        "residual".to_owned(),
        "parameter_tangent".to_owned(),
    ]);
    let rows = result
        .arms
        .iter()
        .flat_map(|arm| {
            arm.points.iter().map(|p| {
                let mut row = vec![p.parameter];
                row.extend_from_slice(&p.equilibrium.state);
                row.extend([
                    arm.sign as f64,
                    p.equilibrium.residual,
                    *p.tangent.last().unwrap(),
                ]);
                row
            })
        })
        .collect::<Vec<_>>();
    let summary = format!(
        "Equilibrium switch, {}, {} daughter points, {}",
        result.family.unwrap_or("unresolved family"),
        rows.len(),
        result.termination
    );
    Ok(Report {
        json,
        columns: labels,
        rows,
        summary,
        complete: result.termination == "completed",
    })
}
