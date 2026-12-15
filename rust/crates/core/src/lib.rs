//! Experimental XPPAUT model subset with owned, double-precision RK4 execution.
#![forbid(unsafe_code)]

pub mod analysis;
mod event_mode;
mod expression;
pub use event_mode::EventMode;
pub use expression::compiled::{RegisterStats, RhsWorkspace};
mod fingerprint;
pub mod gillespie;
mod indices;
pub use fingerprint::source_fingerprint;
mod adaptive;
pub mod delay;
pub mod hybrid;
mod model;
pub mod periodic_report;
mod qualrk;
mod resources;
pub mod scientific_report;
mod simulation;
pub mod source;
mod source_dynamics;
pub use adaptive::{AdaptiveOptions, AdaptiveRun};

use std::fmt;

pub use model::algebraic::AlgebraicOptions;
pub use model::{Dynamics, Method, Model, Settings, MAX_SOURCE_BYTES};
pub use simulation::{Experiment, RunOutcome, Termination, Trajectory};

impl Experiment {
    /// Conservative compiled expression work needed for one complete auxiliary row.
    pub fn auxiliary_work_per_observation(&self) -> usize {
        self.model().instructions_per_aux
    }
}

/// Parse errors carry the source line. Runtime errors describe the failed operation.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Error {
    pub line: Option<usize>,
    pub message: String,
}

impl Error {
    fn new(message: impl Into<String>) -> Self {
        Self {
            line: None,
            message: message.into(),
        }
    }

    fn at(mut self, line: usize) -> Self {
        self.line = Some(line);
        self
    }
}

impl fmt::Display for Error {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        if let Some(line) = self.line {
            write!(out, "line {line}: ")?;
        }
        out.write_str(&self.message)
    }
}

impl std::error::Error for Error {}

fn finite_literal(text: &str) -> Result<f64, Error> {
    // At most 38 characters also fits the legacy expression literal buffer.
    if text.len() <= 38 {
        if let Ok(value) = text.parse::<f64>() {
            if value.is_finite() {
                return Ok(value);
            }
        }
    }
    Err(Error::new(format!(
        "expected a finite numerical literal, found '{text}'"
    )))
}
