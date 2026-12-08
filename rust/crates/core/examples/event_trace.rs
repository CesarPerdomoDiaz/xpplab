//! Write full precision observation and reset ledgers for qualification.
use std::io::{BufWriter, Write};
use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{AdaptiveOptions, Experiment, Model, Termination};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let a: Vec<_> = std::env::args().skip(1).collect();
    if !(4..=5).contains(&a.len()) {
        return Err(
            "usage: event_trace SOURCE historical|refined|dopri5 SAMPLES.csv HITS.csv".into(),
        );
    }
    let source = std::fs::read_to_string(&a[0])?;
    let model = Arc::new(Model::parse(&source)?);
    let exp = Experiment::new(model.clone());
    let mut s = exp.growing_storage(model.settings())?;
    let cancel = AtomicBool::new(false);
    // Fixed-step XPPAUT finishes the output block containing the last nominal step.
    let steps = ((s.total + 0.1 * s.dt) / s.dt).floor() as usize;
    let grid_duration = (steps.div_ceil(s.nout) * s.nout) as f64 * s.dt;
    let (result, hits) = match a[1].as_str() {
        "historical" => {
            let run = exp.source_hybrid_xppaut8(s, &cancel)?;
            (run.outcome, run.hits)
        }
        "refined" => {
            s.total = grid_duration;
            let run = exp.source_hybrid(s, &cancel)?;
            (run.outcome, run.hits)
        }
        "dopri5" => {
            s.total = grid_duration;
            let run = exp.dopri5(
                s,
                AdaptiveOptions {
                    atol: 1e-11,
                    rtol: 1e-9,
                    first_step: s.dt.min(0.01),
                    max_step: a.get(4).map(|v| v.parse()).transpose()?.unwrap_or(s.dt),
                    ..Default::default()
                },
                &cancel,
            )?;
            (run.outcome, run.hits)
        }
        _ => return Err("unknown crossing convention".into()),
    };
    let mut output = BufWriter::new(std::fs::File::create(&a[2])?);
    let tr = &result.trajectory;
    let (n, m) = (model.states().len(), model.auxiliaries().len());
    for (i, t) in tr.times.iter().enumerate() {
        write!(output, "{t:.17e}")?;
        for v in tr.values[i * n..(i + 1) * n]
            .iter()
            .chain(&tr.auxiliary_values[i * m..(i + 1) * m])
        {
            write!(output, ",{v:.17e}")?;
        }
        writeln!(output)?;
    }
    output.flush()?;
    let mut ledger = BufWriter::new(std::fs::File::create(&a[3])?);
    for h in hits {
        write!(ledger, "{},{:.17e}", h.event, h.time)?;
        for v in h.before.iter().chain(&h.after) {
            write!(ledger, ",{v:.17e}")?;
        }
        writeln!(ledger)?;
    }
    ledger.flush()?;
    if result.termination != Termination::Completed {
        return Err(format!("{:?}: {:?}", result.termination, result.message).into());
    }
    Ok(())
}
