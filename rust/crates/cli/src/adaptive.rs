use super::CliResult;
use std::sync::atomic::AtomicBool;
use xpplab_core::{AdaptiveOptions, AdaptiveRun, Experiment, Settings};

pub(super) fn run(
    experiment: &Experiment,
    mut settings: Settings,
    steps: Option<usize>,
    method: &str,
    options: AdaptiveOptions,
    cancelled: &AtomicBool,
) -> CliResult<AdaptiveRun> {
    if let Some(steps) = steps {
        settings.total = settings.dt.abs() * steps as f64;
    }
    (if method == "dopri5" {
        experiment.dopri5(settings, options, cancelled)
    } else {
        experiment.adaptive(settings, options, cancelled)
    })
    .map_err(|e| e.to_string())
}
