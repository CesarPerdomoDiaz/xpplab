use super::*;
use crate::analysis::{control::linearize_mimo, section::poincare};

pub(super) fn section(exp: &Experiment, a: &Options, cancel: &AtomicBool) -> Result<Report, Error> {
    let axis = a.required("--axis")?.to_ascii_lowercase();
    let i = exp
        .model()
        .states()
        .iter()
        .position(|v| *v == axis)
        .ok_or_else(|| Error::new("unknown physical state"))?;
    let level = a.value("--level", 0.)?;
    let direction = a.0.get("--direction").copied().unwrap_or("rising");
    let rising = match direction {
        "rising" => true,
        "falling" => false,
        _ => return Err(Error::new("unknown crossing direction")),
    };
    let mut s = studies::configured_settings(exp, a)?;
    s.nout = a.count("--nout", s.nout)?;
    s.trans = a.value("--trans", s.trans)?;
    s.dt = a.value("--dt", s.dt)?;
    s.total = a.value("--total", s.total)?;
    s = exp.growing_storage(s)?;
    let r = poincare(exp, s, i, level, rising, cancel)?;
    if r.times.len().saturating_mul(1 + exp.initial_values().len()) > 300_000 {
        return Err(Error::new(
            "section report exceeds the observation budget; reduce the duration",
        ));
    }
    let period = r
        .mean_period
        .map_or_else(|| "null".to_owned(), |p| p.to_string());
    let json = format!(
        r#""method":{},"localization":"stored_sample_linear_interpolation","termination":"completed","dt":{},"nout":{},"total":{},"t0":{},"trans":{},"bound":{},"axis":{},"level":{level},"direction":{},"observations":{},"times":{},"points":{},"return_intervals":{},"mean_period":{period}"#,
        quote(s.method.name()),
        s.dt,
        s.nout,
        s.total,
        s.t0,
        s.trans,
        s.bound,
        quote(&axis),
        quote(direction),
        r.observations,
        numbers(&r.times),
        matrix(&r.states),
        numbers(&r.intervals)
    );
    Ok(Report {
        json,
        columns: columns("crossing_time", exp.model().states()),
        rows: table(&r.times, &r.states),
        summary: format!(
            "{} {direction} crossings of {axis} = {level}",
            r.times.len()
        ),
        complete: true,
    })
}
pub(super) fn mimo(
    exp: &mut Experiment,
    a: &Options,
    cancel: &AtomicBool,
) -> Result<Report, Error> {
    let inputs = a.required("--inputs")?.split(',').collect::<Vec<_>>();
    let outputs = a.required("--outputs")?.split(',').collect::<Vec<_>>();
    if inputs.len() > 8 || outputs.len() > 8 {
        return Err(Error::new("at most eight MIMO input/output channels"));
    }
    let system = linearize_mimo(exp, &inputs, &outputs)?;
    let mut response = Vec::new();
    let mut rows = Vec::new();
    let mut labels = vec!["omega".to_owned()];
    for out in &outputs {
        for input in &inputs {
            labels.extend([format!("Re_{out}_{input}"), format!("Im_{out}_{input}")]);
        }
    }
    if let Some(text) = a.0.get("--omega") {
        let ws = text.split(',').map(finite).collect::<Result<Vec<_>, _>>()?;
        if ws.len() > 256 {
            return Err(Error::new("frequency limit is 256"));
        }
        for w in ws {
            if cancel.load(Ordering::Acquire) {
                return Err(Error::new("frequency response cancelled"));
            }
            let (re, im) = system.frequency_response(w)?;
            response.push(format!(
                r#"{{"omega":{w},"real":{},"imaginary":{}}}"#,
                matrix(&re),
                matrix(&im)
            ));
            let mut row = vec![w];
            for (r, i) in re.iter().flatten().zip(im.iter().flatten()) {
                row.extend([r, i]);
            }
            rows.push(row);
        }
    }
    let json = format!(
        r#""method":"state_space_linearization","termination":"completed","inputs":{},"outputs":{},"operating_residual":{},"A":{},"B":{},"controllability_rank":{},"observability_rank":{},"frequency_response":[{}]"#,
        array(&inputs, |s| quote(s)),
        array(&outputs, |s| quote(s)),
        system.operating_residual,
        matrix(&system.a),
        matrix(&system.b),
        system.controllability_rank,
        system.observability_rank,
        response.join(",")
    );
    Ok(Report {
        json,
        columns: labels,
        rows,
        summary: format!(
            "{} inputs, {} outputs, controllability rank {}, observability rank {}",
            inputs.len(),
            outputs.len(),
            system.controllability_rank,
            system.observability_rank
        ),
        complete: true,
    })
}
