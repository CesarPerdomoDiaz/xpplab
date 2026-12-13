use super::*;
use crate::analysis::periodic::{
    phase::{amplitude, response},
    ShootingOptions,
};

pub(super) fn compute(
    exp: &Experiment,
    a: &Options,
    trace: bool,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let period = finite(a.required("--period")?)?;
    let grid = a.count("--grid", 256)?;
    let tolerance = a.value("--tol", 1e-9)?;
    let r = response(
        exp,
        exp.initial_values(),
        period,
        ShootingOptions {
            steps: grid,
            tolerance,
            ..Default::default()
        },
        cancel,
    )?;
    let c = amplitude::chart(exp, &r, cancel)?;
    let prefix = format!(
        r#""grid":{grid},"tolerance":{tolerance},"period":{},"exponent":{},"boundary_error":{}"#,
        r.orbit.period, c.exponent, c.boundary_error
    );
    if trace {
        let phases = a.count("--phases", 4)?;
        let steps = a.count("--steps", 4)?;
        let reach = a.value("--reach", 0.1)?;
        let periods = a.count("--periods", 3)?;
        let curves = amplitude::isochrons(
            exp,
            &r,
            &c,
            amplitude::TraceOptions {
                phases,
                steps,
                reach,
                periods,
            },
            cancel,
        )?;
        let complete = curves.iter().all(|v| v.termination == "completed");
        let body = array(&curves, |curve| {
            let points = array(&curve.points, |p| {
                format!(
                    r#"{{"offset":{},"state":{},"return_distance":{},"phase_residual":{}}}"#,
                    p.offset,
                    numbers(&p.state),
                    p.return_distance,
                    p.phase_residual
                )
            });
            format!(
                r#"{{"phase":{},"termination":{},"message":{},"points":{points}}}"#,
                curve.phase,
                quote(curve.termination),
                curve
                    .message
                    .as_deref()
                    .map_or_else(|| "null".into(), quote)
            )
        });
        let rows = curves
            .iter()
            .flat_map(|v| {
                v.points
                    .iter()
                    .map(|p| vec![v.phase, p.offset, p.state[0], p.state[1], p.return_distance])
            })
            .collect();
        let termination = curves
            .iter()
            .find(|c| c.termination != "completed")
            .map_or("completed", |c| c.termination);
        let json = format!(
            r#"{prefix},"method":"finite_return_isochrons","termination":{},"phases":{phases},"steps":{steps},"reach":{reach},"return_periods":{periods},"curves":{body}"#,
            quote(termination)
        );
        Ok(Report {
            json,
            columns: vec![
                "phase_cycles".into(),
                "offset".into(),
                exp.model().states()[0].clone(),
                exp.model().states()[1].clone(),
                "return_distance".into(),
            ],
            rows,
            summary: format!("{} isochron traces, {termination}", curves.len()),
            complete,
        })
    } else {
        let times = a.required("--times")?;
        if times.len() > 512 * 1024 {
            return Err(Error::new("phase recovery time list exceeds its limit"));
        }
        let times = times
            .split(',')
            .map(finite)
            .collect::<Result<Vec<_>, _>>()?;
        let delta = a
            .required("--delta")?
            .split(',')
            .map(finite)
            .collect::<Result<Vec<_>, _>>()?
            .try_into()
            .map_err(|_| Error::new("phase recovery requires a two-state displacement"))?;
        let index = a.count("--index", 0)?;
        let p = c.recovery(&r, index, delta, &times)?;
        let json = format!(
            r#"{prefix},"method":"first_order_unforced_recovery","termination":"completed","index":{index},"delta":{},"initial_amplitude":{},"phase_shift":{},"gradient":{},"right_function":{},"orbit_times":{},"orbit":{},"elapsed":{},"phase_only":{},"phase_amplitude":{}"#,
            numbers(&delta),
            p.initial_amplitude,
            p.phase_shift,
            matrix(&c.gradient),
            matrix(&c.direction),
            numbers(&r.orbit.times),
            matrix(&r.orbit.samples),
            numbers(&p.elapsed),
            matrix(&p.phase_only),
            matrix(&p.phase_amplitude)
        );
        Ok(Report {
            json,
            columns: columns("elapsed", exp.model().states()),
            rows: table(&times, &p.phase_amplitude),
            summary: format!(
                "First-order recovery with Floquet exponent {:.6}",
                c.exponent
            ),
            complete: true,
        })
    }
}
