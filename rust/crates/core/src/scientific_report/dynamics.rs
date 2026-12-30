use super::*;
use crate::{
    analysis::{
        lyapunov,
        periodic::{hopf, phase, ShootingOptions},
    },
    Method,
};

pub(super) fn mesh(
    exp: &Experiment,
    hash: &str,
    op: &str,
    a: &Options,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    use crate::periodic_report::{collocation_result, multiple_result};
    let mut opts = shooting(a)?;
    opts.max_iterations = a.count("--iterations", opts.max_iterations)?;
    let period = finite(a.required("--period")?)?;
    let collocation = op == "periodic-collocation";
    let segments = a.count("--segments", if collocation { 16 } else { 4 })?;
    let nodes = mesh_nodes(a)?;
    let (json, result) = if collocation {
        collocation_result(
            exp,
            hash,
            period,
            opts,
            crate::analysis::periodic::collocation::MeshPlan {
                intervals: segments,
                refinements: a.count("--refinements", 1)?,
                redistributions: a.count("--redistributions", 0)?,
            },
            nodes.as_deref(),
            cancel,
        )?
    } else {
        multiple_result(exp, hash, period, opts, segments, nodes.as_deref(), cancel)?
    };
    let (columns, rows) = if let Some(o) = result.orbit {
        (
            columns("time", exp.model().states()),
            table(&o.times, &o.samples),
        )
    } else {
        let coordinates = (0..result.nodes.len())
            .map(|i| i as f64)
            .collect::<Vec<_>>();
        (
            columns("node", exp.model().states()),
            table(&coordinates, &result.nodes),
        )
    };
    Ok(Report {
        json,
        columns,
        rows,
        summary: format!(
            "{op}: {}, period {:.8}, {} nodes",
            result.termination,
            result.period,
            result.nodes.len()
        ),
        complete: result.termination == "completed",
    })
}

pub(super) fn mesh_nodes(a: &Options) -> Result<Option<Vec<Vec<f64>>>, Error> {
    a.0.get("--nodes")
        .map(|text| {
            if text.len() > 64 * 1024 || text.split(';').count() > 256 {
                return Err(Error::new("mesh seed exceeds 64 KiB or 256 nodes"));
            }
            text.split(';')
                .map(|r| {
                    if r.split(',').count() > 8 {
                        return Err(Error::new("at most eight values per node"));
                    }
                    r.split(',').map(finite).collect()
                })
                .collect::<Result<Vec<Vec<f64>>, Error>>()
        })
        .transpose()
}

pub(super) fn spectrum(
    exp: &Experiment,
    a: &Options,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let s = exp.model().settings();
    let o = lyapunov::Options {
        duration: finite(a.required("--duration")?)?,
        interval: finite(a.required("--interval")?)?,
        transient: a.value("--transient", 0.)?,
        step: a.value(
            "--dt",
            if s.method == Method::Discrete {
                1.
            } else {
                s.dt.abs()
            },
        )?,
    };
    let r = lyapunov::measure(exp, o, cancel)?;
    let records = array(&r.rows, |row| {
        format!(
            r#"{{"elapsed":{},"rates":{},"mean_divergence":{}}}"#,
            row.elapsed,
            numbers(&row.rates),
            row.mean_divergence
                .map_or_else(|| "null".into(), |x| x.to_string())
        )
    });
    let unit = if r.is_map { "iteration" } else { "model_time" };
    let json = format!(
        r#""method":"tangent_qr","factorization":"{}","max_orthogonality_error":{},"second_half_start":{},"second_half_rates":{},"time_unit":"{unit}","t0":{},"duration":{},"transient":{},"interval":{},"step":{},"steps":{},"evaluations":{},"termination":{},"message":{},"rows":{records}"#,
        if exp.initial_values().len() > 8 {
            "householder"
        } else {
            "two_pass_mgs"
        },
        r.max_orthogonality_error,
        r.second_half_start
            .map_or_else(|| "null".into(), |v| v.to_string()),
        r.second_half_rates
            .as_ref()
            .map_or_else(|| "null".into(), |v| numbers(v)),
        s.t0,
        o.duration,
        o.transient,
        o.interval,
        o.step,
        r.steps,
        r.evaluations,
        quote(r.termination),
        r.message.as_deref().map_or_else(|| "null".into(), quote)
    );
    let cols = (1..=exp.initial_values().len())
        .map(|i| format!("lambda_{i}"))
        .collect::<Vec<_>>();
    let summary = format!(
        "Finite-time Lyapunov spectrum: {} QR observations, {}",
        r.rows.len(),
        r.termination
    );
    let rows = r
        .rows
        .into_iter()
        .map(|p| std::iter::once(p.elapsed).chain(p.rates).collect())
        .collect();
    Ok(Report {
        json,
        columns: columns(unit, &cols),
        rows,
        summary,
        complete: r.termination == "completed",
    })
}
fn shooting(a: &Options) -> Result<ShootingOptions, Error> {
    let defaults = ShootingOptions::default();
    Ok(ShootingOptions {
        steps: a.count("--grid", defaults.steps)?,
        tolerance: a.value("--tol", defaults.tolerance)?,
        ..defaults
    })
}
pub(super) fn phase(
    exp: &Experiment,
    a: &Options,
    interaction: bool,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let opts = shooting(a)?;
    let guess = finite(a.required("--period")?)?;
    let r = phase::response(exp, exp.initial_values(), guess, opts, cancel)?;
    let orb = &r.orbit;
    let base = format!(
        r#""period_guess":{guess},"grid":{},"tolerance":{},"period":{},"residual":{},"boundary_error":{},"normalization_error":{},"evaluations":{},"termination":"completed""#,
        opts.steps,
        opts.tolerance,
        orb.period,
        orb.residual,
        r.boundary_error,
        r.normalization_error,
        r.evaluations
    );
    if interaction {
        let text = a.required("--matrix")?;
        if text.len() > 8000 {
            return Err(Error::new("coupling matrix is too large"));
        }
        let k = text
            .split(';')
            .map(|r| r.split(',').map(finite).collect::<Result<Vec<_>, _>>())
            .collect::<Result<Vec<_>, _>>()?;
        let detuning = a.value("--detuning", 0.)?;
        let strength = a.value("--strength", 1.)?;
        let function =
            r.diffusive_scaled(&k, a.count("--lags", 64)?, detuning, strength, cancel)?;
        let locks = array(&function.locks, |l| {
            format!(r#"{{"lag":{},"stability":{}}}"#, l.lag, quote(l.stability))
        });
        let json = format!(
            r#"{base},"method":"diffusive_phase_interaction","matrix":{},"detuning":{detuning},"strength":{strength},"status":{},"lags":{},"interaction":{},"relative_drift":{},"locks":{locks}"#,
            matrix(&k),
            quote(function.status),
            numbers(&function.lags),
            numbers(&function.h),
            numbers(&function.relative_drift)
        );
        let summary = format!(
            "Phase interaction: {} locks, {}",
            function.locks.len(),
            function.status
        );
        let rows = function
            .lags
            .iter()
            .zip(function.h)
            .zip(function.relative_drift)
            .map(|((&t, h), d)| vec![t, h, d])
            .collect();
        return Ok(Report {
            json,
            columns: vec!["lag".into(), "interaction".into(), "relative_drift".into()],
            rows,
            summary,
            complete: true,
        });
    }
    let json = format!(
        r#"{base},"method":"discrete_adjoint_rk4","times":{},"samples":{},"adjoint":{}"#,
        numbers(&orb.times),
        matrix(&orb.samples),
        matrix(&r.adjoint)
    );
    let names = exp
        .model()
        .states()
        .iter()
        .map(|x| format!("Z_{x}"))
        .collect::<Vec<_>>();
    Ok(Report {
        json,
        columns: columns("time", &names),
        rows: table(&orb.times, &r.adjoint),
        summary: format!(
            "Phase response: period {:.8}, endpoint error {:.3e}",
            orb.period, r.boundary_error
        ),
        complete: true,
    })
}
pub(super) fn drift(a: &Options, cancel: &AtomicBool) -> Result<Report, Error> {
    let read = |s: &str| -> Result<Vec<f64>, Error> {
        if s.len() > 256 * 1024 || s.split(',').count() > 16384 {
            return Err(Error::new(
                "phase arrays are limited to 16384 values and 256 KiB",
            ));
        }
        s.split(',').map(finite).collect()
    };
    let odd = read(a.required("--odd")?)?;
    let period = finite(a.required("--period")?)?;
    let strength = a.value("--strength", 1.)?;
    let detuning = a.value("--detuning", 0.)?;
    let initial = a.value("--phase", 0.)?;
    let drift = phase::locking::Drift::from_odd(&odd, period, strength, detuning)?;
    let times =
        a.0.get("--times")
            .map(|v| read(v))
            .transpose()?
            .unwrap_or_default();
    let phases = if times.is_empty() {
        vec![]
    } else {
        drift.integrate(initial, &times, cancel)?
    };
    let result = drift.locks(cancel)?;
    let samples = drift.samples();
    let locks = array(&result.roots, |r| {
        format!(r#"{{"phase":{},"stability":{}}}"#, r.phase, r.stability)
    });
    let json = format!(
        r#""method":"periodic_catmull_rom","termination":"completed","period":{period},"strength":{strength},"detuning":{detuning},"initial_phase":{initial},"phase_unit":"cycles","drift_unit":"cycles/model_time","h_odd":{},"drift_samples":{},"regime":{},"locks":{locks},"times":{},"phases":{}"#,
        numbers(&odd),
        numbers(&samples),
        quote(result.regime),
        numbers(&times),
        numbers(&phases)
    );
    let (columns, rows) = if times.is_empty() {
        (
            vec!["phase".into(), "drift".into()],
            samples
                .iter()
                .enumerate()
                .map(|(i, &s)| vec![i as f64 / samples.len() as f64, s])
                .collect(),
        )
    } else {
        (
            vec!["time".into(), "phase".into()],
            times
                .into_iter()
                .zip(phases)
                .map(|(t, p)| vec![t, p])
                .collect(),
        )
    };
    Ok(Report {
        json,
        columns,
        rows,
        summary: format!("{} phase locks, {}", result.roots.len(), result.regime),
        complete: true,
    })
}

pub(super) fn hopf(
    exp: &mut Experiment,
    a: &Options,
    orbit: bool,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let parameter = a.required("--vary")?;
    let eq = exp.initial_values().to_vec();
    let mut extra = String::new();
    let critical = if orbit {
        let amplitude = finite(a.required("--amplitude")?)?;
        let opt = shooting(a)?;
        let r = hopf::initialize(exp, &eq, parameter, amplitude, opt, cancel)?;
        let o = r.orbit;
        extra = format!(
            r#","amplitude":{amplitude},"grid":{},"tolerance":{},"orbit_parameter":{},"state":{},"period":{},"multipliers":{},"stability":{},"residual":{},"neutral_error":{}"#,
            opt.steps,
            opt.tolerance,
            r.parameter,
            numbers(&o.state),
            o.period,
            pairs(&o.multipliers),
            quote(o.stability),
            o.residual,
            o.neutral_error
        );
        r.hopf
    } else {
        hopf::analyze(exp, &eq, parameter, cancel)?
    };
    let q = &critical;
    let json = format!(
        r#""method":"first_lyapunov_coefficient","termination":"completed","parameter":{},"equilibrium":{},"omega":{},"real_part":{},"equilibrium_residual":{},"crossing_speed":{},"coefficient":{},"resolution":{},"coefficients":{},"classification":{},"eigenvector":{}{extra}"#,
        quote(parameter),
        numbers(&eq),
        q.omega,
        q.real_part,
        q.equilibrium_residual,
        q.crossing_speed,
        q.coefficient,
        q.resolution,
        numbers(&q.coefficients),
        quote(q.classification),
        pairs(&q.eigenvector)
    );
    Ok(Report {
        json,
        columns: vec!["resolution_index".into(), "coefficient".into()],
        rows: q
            .coefficients
            .iter()
            .enumerate()
            .map(|(i, &v)| vec![i as f64, v])
            .collect(),
        summary: format!(
            "Hopf {}: l1 {:.8}, frequency {:.8}",
            q.classification, q.coefficient, q.omega
        ),
        complete: true,
    })
}
