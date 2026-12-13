use super::*;
use crate::analysis::periodic::{doubling, ShootingOptions};
pub(super) fn compute(
    exp: &mut Experiment,
    a: &Options,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let parameter = a.required("--vary")?;
    let seed = exp.initial_values().to_vec();
    let amplitude = finite(a.required("--amplitude")?)?;
    let grid = a.count("--grid", 512)?;
    let tolerance = a.value("--tol", 1e-9)?;
    let result = doubling::switch(
        exp,
        &seed,
        finite(a.required("--period")?)?,
        parameter,
        amplitude,
        ShootingOptions {
            steps: grid,
            tolerance,
            ..Default::default()
        },
        cancel,
    )?;
    let orbit = result.orbit;
    let json = format!(
        r#""method":"half_period_displacement","termination":"completed","parameter":{},"amplitude":{amplitude},"grid":{grid},"tolerance":{tolerance},"orbit_parameter":{},"parent_period":{},"parent_multiplier":{},"period":{},"state":{},"half_period_separation":{},"residual":{},"multipliers":{},"stability":{},"times":{},"samples":{}"#,
        quote(parameter),
        result.parameter,
        result.parent_period,
        result.parent_multiplier,
        orbit.period,
        numbers(&orbit.state),
        result.separation,
        orbit.residual,
        pairs(&orbit.multipliers),
        quote(orbit.stability),
        numbers(&orbit.times),
        matrix(&orbit.samples)
    );
    Ok(Report {
        json,
        columns: columns("time", exp.model().states()),
        rows: table(&orbit.times, &orbit.samples),
        complete: true,
        summary: format!(
            "Doubled cycle at {} = {:.7}, period {:.7}",
            parameter, result.parameter, orbit.period
        ),
    })
}
