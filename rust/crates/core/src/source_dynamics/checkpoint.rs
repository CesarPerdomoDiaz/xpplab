//! Fixed-grid source DDE restart. Store newest-first ring ordinates so its head index is portable.
use super::HistoryGrid;
use crate::simulation::{StepWorkspace, MAX_INSTRUCTIONS};
use crate::{source_fingerprint, Dynamics, Error, Experiment, Method, Settings, Termination};
use std::sync::atomic::{AtomicBool, Ordering};

const MAGIC: &[u8; 8] = b"XPPDDE01";
const HEADER: usize = 8 + 64 + 8 + 8;
const DIGEST: usize = 64;
const MAX_STEPS: usize = 1_000_000;
pub const MAX_CHECKPOINT_BYTES: usize = HEADER + 4_000_000 * 8 + DIGEST;

#[derive(Debug)]
pub struct DelayProgress {
    pub termination: Termination,
    pub message: Option<String>,
    /// Fully committed steps during this call.
    pub steps: usize,
    /// Includes stages of any attempted but uncommitted final step.
    pub rhs_evaluations: usize,
}

pub struct DelaySession {
    exp: Experiment,
    settings: Settings,
    workspace: StepWorkspace,
    state: Vec<f64>,
    aux: Vec<f64>,
    steps: usize,
    identity: String,
}

fn number(bytes: &mut Vec<u8>, value: u64) {
    bytes.extend_from_slice(&value.to_le_bytes());
}
fn bytes_for_identity(bytes: &mut Vec<u8>, value: &[u8]) {
    number(bytes, value.len() as u64);
    bytes.extend_from_slice(value);
}
fn identity(exp: &Experiment, s: Settings, ring: &HistoryGrid) -> String {
    let model = exp.model();
    let mut bytes = MAGIC.to_vec();
    bytes_for_identity(
        &mut bytes,
        model.delay_source_sha256.as_ref().unwrap().as_bytes(),
    );
    number(&mut bytes, model.dependencies().len() as u64);
    for (name, hash) in model.dependencies() {
        bytes_for_identity(&mut bytes, name.as_bytes());
        bytes_for_identity(&mut bytes, hash.as_bytes());
    }
    for list in [
        exp.parameter_values(),
        exp.initial_values(),
        ring.lags.as_slice(),
    ] {
        number(&mut bytes, list.len() as u64);
        for x in list {
            number(&mut bytes, x.to_bits());
        }
    }
    for table in exp.bindings().tables {
        number(&mut bytes, table.samples().len() as u64);
        for value in table.samples() {
            number(&mut bytes, value.to_bits());
        }
    }
    for x in [s.t0, s.dt, s.bound] {
        number(&mut bytes, x.to_bits());
    }
    number(&mut bytes, ring.stage as u64);
    number(&mut bytes, ring.slots as u64);
    number(&mut bytes, ring.states as u64);
    number(&mut bytes, model.register_stats().is_some() as u64);
    source_fingerprint(&bytes)
}

impl DelaySession {
    /// Retain the source experiment's complete history. This API observes every step.
    pub fn new(exp: &Experiment, s: Settings) -> Result<Self, Error> {
        if exp.model().dynamics() != Dynamics::Delay || s.method != Method::Rk4 {
            return Err(Error::new(
                "source delay checkpoints require a fixed-grid RK4 delay model",
            ));
        }
        exp.validate_settings(s)?;
        let n = exp.initial_values().len();
        let ring =
            HistoryGrid::new(exp, s)?.ok_or_else(|| Error::new("missing source delay history"))?;
        let identity = identity(exp, s, &ring);
        let mut workspace = StepWorkspace::new(n);
        workspace.history = Some(ring);
        let mut session = Self {
            exp: exp.clone(),
            settings: s,
            workspace,
            state: exp.initial_values().to_vec(),
            aux: vec![0.; exp.model().auxiliaries().len()],
            steps: 0,
            identity,
        };
        session.observe().map_err(|(_, e)| e)?;
        Ok(session)
    }
    fn observe(&mut self) -> Result<(), (Termination, Error)> {
        let time = self.time();
        if self
            .state
            .iter()
            .any(|v| !v.is_finite() || v.abs() > self.settings.bound)
        {
            return Err((
                Termination::Bound,
                Error::new("delay checkpoint state exceeds BOUND or is nonfinite"),
            ));
        }
        if !self.aux.is_empty() {
            let w = &mut self.workspace;
            w.history
                .as_ref()
                .unwrap()
                .sample(time, &mut w.evaluator.external);
            self.exp
                .model()
                .evaluate_aux(
                    time,
                    &self.state,
                    self.exp.bindings(),
                    &mut self.aux,
                    &mut w.evaluator,
                )
                .map_err(|e| (Termination::NumericalFailure, e))?;
            if self
                .aux
                .iter()
                .any(|v| !v.is_finite() || v.abs() > self.settings.bound)
            {
                return Err((
                    Termination::Bound,
                    Error::new("delay checkpoint auxiliary exceeds BOUND or is nonfinite"),
                ));
            }
        }
        Ok(())
    }
    pub fn time(&self) -> f64 {
        self.workspace.history.as_ref().unwrap().latest
    }
    pub fn state(&self) -> &[f64] {
        &self.state
    }
    pub fn auxiliaries(&self) -> &[f64] {
        &self.aux
    }
    pub fn total_steps(&self) -> usize {
        self.steps
    }
    pub fn identity(&self) -> &str {
        &self.identity
    }
    pub fn interpolation(&self) -> &'static str {
        if self.workspace.history.as_ref().unwrap().stage {
            "stage_relative_cubic"
        } else {
            "xppaut8_history"
        }
    }

    /// Continue by whole forward steps. A failed stage or observation leaves the previous
    /// accepted time, state, auxiliary row and full history available for checkpointing.
    pub fn advance(&mut self, count: usize, cancel: &AtomicBool) -> Result<DelayProgress, Error> {
        let model = self.exp.model();
        let samples = model.lags.len() * self.state.len();
        let cost = 4 * (model.instructions_per_rhs + samples)
            + model.instructions_per_aux
            + if self.aux.is_empty() { 0 } else { samples };
        if count > MAX_STEPS - self.steps || count as u64 * cost as u64 > MAX_INSTRUCTIONS {
            return Err(Error::new(
                "delay session exceeds its step or per-call work limit",
            ));
        }
        let mut out = DelayProgress {
            termination: Termination::Completed,
            message: None,
            steps: 0,
            rhs_evaluations: 0,
        };
        let mut candidate = self.state.clone();
        let mut previous_aux = self.aux.clone();
        let mut old_slot = vec![0.; self.state.len()];
        for _ in 0..count {
            if cancel.load(Ordering::Acquire) {
                out.termination = Termination::Cancelled;
                break;
            }
            let t = self.time();
            let next = t + self.settings.dt;
            if !next.is_finite() || next <= t {
                out.termination = Termination::NumericalFailure;
                out.message = Some("delay clock failed to advance".into());
                break;
            }
            candidate.copy_from_slice(&self.state);
            if let Err(e) = self.exp.advance(
                Method::Rk4,
                t,
                self.settings.dt,
                &mut candidate,
                &mut self.workspace,
                &mut out.rhs_evaluations,
            ) {
                out.termination = Termination::NumericalFailure;
                out.message = Some(e.to_string());
                break;
            }
            if candidate
                .iter()
                .any(|v| !v.is_finite() || v.abs() > self.settings.bound)
            {
                out.termination = if candidate.iter().all(|v| v.is_finite()) {
                    Termination::Bound
                } else {
                    Termination::NumericalFailure
                };
                out.message = Some("delay candidate state is nonfinite or exceeds BOUND".into());
                break;
            }
            let ring = self.workspace.history.as_mut().unwrap();
            let head = ring.head;
            let index = ((head + ring.slots - 1) % ring.slots) * ring.states;
            old_slot.copy_from_slice(&ring.data[index..index + ring.states]);
            ring.push(next, &candidate);
            std::mem::swap(&mut self.state, &mut candidate);
            previous_aux.copy_from_slice(&self.aux);
            if let Err((reason, e)) = self.observe() {
                let ring = self.workspace.history.as_mut().unwrap();
                ring.data[index..index + ring.states].copy_from_slice(&old_slot);
                ring.head = head;
                ring.latest = t;
                std::mem::swap(&mut self.state, &mut candidate);
                self.aux.copy_from_slice(&previous_aux);
                out.termination = reason;
                out.message = Some(e.to_string());
                break;
            }
            self.steps += 1;
            out.steps += 1;
        }
        Ok(out)
    }

    /// Versioned little-endian binary64 record with a SHA-256 checksum over header and payload.
    pub fn checkpoint(&self) -> Vec<u8> {
        let ring = self.workspace.history.as_ref().unwrap();
        let mut bytes = Vec::with_capacity(HEADER + ring.data.len() * 8 + DIGEST);
        bytes.extend_from_slice(MAGIC);
        bytes.extend_from_slice(self.identity.as_bytes());
        number(&mut bytes, self.steps as u64);
        number(&mut bytes, ring.latest.to_bits());
        for slot in 0..ring.slots {
            let i = ((ring.head + slot) % ring.slots) * ring.states;
            for x in &ring.data[i..i + ring.states] {
                number(&mut bytes, x.to_bits());
            }
        }
        let digest = source_fingerprint(&bytes);
        bytes.extend_from_slice(digest.as_bytes());
        bytes
    }
    /// Rebuild the declared model layout and check every value before accepting a saved history.
    pub fn restore(exp: &Experiment, s: Settings, bytes: &[u8]) -> Result<Self, Error> {
        if bytes.len() < HEADER + DIGEST
            || bytes.len() > MAX_CHECKPOINT_BYTES
            || &bytes[..8] != MAGIC
        {
            return Err(Error::new("invalid delay checkpoint version or size"));
        }
        let end = bytes.len() - DIGEST;
        if source_fingerprint(&bytes[..end]).as_bytes() != &bytes[end..] {
            return Err(Error::new("delay checkpoint checksum mismatch"));
        }
        let mut session = Self::new(exp, s)?;
        if session.identity.as_bytes() != &bytes[8..72] {
            return Err(Error::new(
                "delay checkpoint model, resources, parameters, initial values or grid differ",
            ));
        }
        let word = |src: &[u8]| u64::from_le_bytes(src.try_into().unwrap());
        let steps = word(&bytes[72..80]);
        let time = f64::from_bits(word(&bytes[80..88]));
        let ring = session.workspace.history.as_mut().unwrap();
        if end != HEADER + ring.data.len() * 8 || steps > MAX_STEPS as u64 || !time.is_finite() {
            return Err(Error::new(
                "invalid delay checkpoint dimension, step count or time",
            ));
        }
        // The source RK4 driver advances by repeated addition, including decimal grids.
        let mut expected = s.t0;
        for _ in 0..steps {
            let next = expected + s.dt;
            if next <= expected || !next.is_finite() {
                return Err(Error::new("invalid delay checkpoint clock"));
            }
            expected = next;
        }
        if expected.to_bits() != time.to_bits() {
            return Err(Error::new("inconsistent delay checkpoint clock"));
        }
        for (v, b) in ring.data.iter_mut().zip(bytes[HEADER..end].chunks_exact(8)) {
            *v = f64::from_bits(word(b));
            if !v.is_finite() {
                return Err(Error::new("nonfinite delay checkpoint history"));
            }
        }
        ring.head = 0;
        ring.latest = time;
        session.state.copy_from_slice(&ring.data[..ring.states]);
        session.steps = steps as usize;
        session.observe().map_err(|(_, e)| e)?;
        Ok(session)
    }
}
