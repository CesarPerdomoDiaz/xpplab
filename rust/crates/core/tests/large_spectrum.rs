use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{
    analysis::lyapunov::{measure, Options},
    Experiment, Model,
};
#[test]
fn twelve_map_exponents_include_true_neutral_and_close_rates() {
    // Upper-triangular, nondiagonal map. Eigenvalue moduli analytically give
    // the asymptotic spectrum per iteration, independent of frame orientation.
    let rates: [f64; 12] = [
        1.2, 1.15, 1.1, 1.05, 1.02, 1.0, 0.985, 0.96, 0.93, 0.90, 0.86, 0.8,
    ];
    let mut source = String::new();
    for (i, r) in rates.iter().enumerate() {
        let mix = if i + 1 < rates.len() {
            format!("+0.075*x{}", i + 1)
        } else {
            String::new()
        };
        source.push_str(&format!("x{i}(t+1)={r}*x{i}{mix}\n"));
    }
    source.push_str("@ meth=discrete\ndone\n");
    let exp = Experiment::new(Arc::new(Model::parse(&source).unwrap()));
    let result = measure(
        &exp,
        Options {
            transient: 2000.,
            duration: 300.,
            interval: 5.,
            step: 1.,
        },
        &AtomicBool::new(false),
    )
    .unwrap();
    assert_eq!(result.termination, "completed");
    assert!(result.max_orthogonality_error < 2e-14);
    for values in [
        &result.rows.last().unwrap().rates,
        result.second_half_rates.as_ref().unwrap(),
    ] {
        for (x, r) in values.iter().zip(rates) {
            assert!((x - r.ln()).abs() < 1e-8, "{x} vs {}", r.ln());
        }
    }
    assert_eq!(result.second_half_start, Some(150.));
}
