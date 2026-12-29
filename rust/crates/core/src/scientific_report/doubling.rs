use super::*;
use crate::analysis::periodic::{doubling, ShootingOptions};

fn value(v: Option<f64>) -> String {
    v.map_or_else(|| "null".to_owned(), |x| x.to_string())
}

fn evidence(p: &doubling::Evidence) -> String {
    format!(
        r#"{{"parameter":{},"state":{},"period":{},"residual":{},"phase_residual":{},"multipliers":{},"neutral_index":{},"critical_index":{},"neutral_error":{},"neutral_flow_error":{},"resolution":{},"unstable_complement":{},"stability":{}}}"#,
        p.parameter,
        numbers(&p.state),
        p.period,
        p.residual,
        p.phase_residual,
        pairs(&p.multipliers),
        p.neutral_index,
        p.critical_index,
        p.neutral_error,
        p.neutral_flow_error,
        p.resolution,
        p.unstable_complement,
        quote(p.stability)
    )
}

fn grid_evidence(g: &doubling::GridEvidence) -> String {
    let slopes = g
        .crossing_slopes
        .map_or_else(|| "null".to_owned(), |v| numbers(&v));
    let higher = array(&g.higher_returns, |(k, r)| {
        format!(r#"{{"divisor":{k},"ratio":{r}}}"#)
    });
    let daughters = array(&g.daughters, |d| {
        format!(
            r#"{{"amplitude":{},"point":{},"half_period_separation":{},"minimum_separation":{},"parameter_ratio":{},"multiplier_ratio":{}}}"#,
            d.amplitude,
            evidence(&d.point),
            d.separation,
            d.minimum_separation,
            d.parameter_ratio,
            value(d.multiplier_ratio)
        )
    });
    format!(
        r#"{{"parent_grid":{},"daughter_grid":{},"parent":{},"shortest_return_ratio":{},"higher_returns":{higher},"crossing_slopes":{slopes},"daughters":{daughters}}}"#,
        g.daughter_steps / 2,
        g.daughter_steps,
        array(&g.parent, evidence),
        value(g.shortest_return_ratio)
    )
}

fn verification(v: &doubling::Verification, radius: f64, guess: f64) -> String {
    format!(
        r#","period_guess":{guess},"stage":{},"message":{},"work_units":{},"family":{},"verification":{{"radius":{radius},"parent_parameter":{},"center_margin":{},"minimum_shift":{},"waveform_errors":{},"grids":{}}}"#,
        quote(v.stage),
        v.message.as_deref().map_or_else(|| "null".into(), quote),
        v.work_units,
        v.family.map_or_else(|| "null".into(), quote),
        v.parent_parameter,
        value(v.center_margin),
        value(v.minimum_shift),
        numbers(&v.waveform_errors),
        array(&v.grids, grid_evidence)
    )
}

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
    let period = finite(a.required("--period")?)?;
    let options = ShootingOptions {
        steps: grid,
        tolerance,
        ..Default::default()
    };
    let mut extra = String::new();
    let result = if let Some(text) = a.0.get("--verify-radius") {
        let radius = finite(text)?;
        let checked = doubling::switch_verified(
            exp,
            &seed,
            period,
            parameter,
            amplitude,
            doubling::VerificationOptions {
                shooting: options,
                radius,
            },
            cancel,
        )?;
        extra = verification(&checked, radius, period);
        let Some(orbit) = checked.result else {
            // Keep the measurements and the failed stage. An unverified
            // candidate is never exposed as a trajectory or a starting orbit.
            let json = format!(
                r#""method":"half_period_displacement","termination":{},"parameter":{},"amplitude":{amplitude},"grid":{grid},"tolerance":{tolerance}{extra},"orbit_parameter":null,"period":null,"state":null,"half_period_separation":null,"residual":null,"multipliers":[],"stability":"unresolved","times":[],"samples":[]"#,
                quote(checked.termination),
                quote(parameter)
            );
            return Ok(Report {
                json,
                columns: columns("time", exp.model().states()),
                rows: vec![],
                complete: false,
                summary: format!(
                    "Period-doubling verification {} at {}. {}",
                    checked.termination,
                    checked.stage,
                    checked.message.as_deref().unwrap_or_default()
                ),
            });
        };
        orbit
    } else {
        doubling::switch(exp, &seed, period, parameter, amplitude, options, cancel)?
    };
    let orbit = result.orbit;
    let json = format!(
        r#""method":"half_period_displacement","termination":"completed","parameter":{},"amplitude":{amplitude},"grid":{grid},"tolerance":{tolerance},"orbit_parameter":{},"parent_period":{},"parent_multiplier":{},"period":{},"state":{},"half_period_separation":{},"residual":{},"multipliers":{},"stability":{},"times":{},"samples":{}{extra}"#,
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
