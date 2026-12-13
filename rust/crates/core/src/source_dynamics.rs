//! Source-level numerical declarations. Each run owns its random stream or history grid.
pub(crate) mod checkpoint;
use crate::expression::{Lag, Workspace};
use crate::gillespie::{DirectEvents, RandomStream};
use crate::hybrid::{Event, HybridRun};
use crate::{Dynamics, Error, Experiment, Method, Settings};
use std::cell::{Cell, RefCell};
use std::sync::atomic::AtomicBool;

impl Experiment {
    /// Bracketed RK4 guard locations, including immutable pre-reset and post-reset values.
    pub fn source_hybrid(
        &self,
        settings: Settings,
        cancelled: &AtomicBool,
    ) -> Result<HybridRun, Error> {
        self.with_source_events(true, |events| self.hybrid(settings, events, cancelled))
    }

    /// Use the same refined event location, evaluating every assignment within a guard
    /// against its immutable pre-reset state. XPPAUT source assignments are ordered.
    pub fn source_hybrid_simultaneous(
        &self,
        settings: Settings,
        cancelled: &AtomicBool,
    ) -> Result<HybridRun, Error> {
        self.with_source_events(false, |events| self.hybrid(settings, events, cancelled))
    }

    pub(crate) fn with_source_events<R>(
        &self,
        ordered: bool,
        run: impl FnOnce(&[Event<'_>]) -> Result<R, Error>,
    ) -> Result<R, Error> {
        let model = self.model();
        if model.dynamics() != Dynamics::Hybrid {
            return Err(Error::new("source has no qualified global events"));
        }
        let workspace = RefCell::new(Workspace::default());
        let remaining = Cell::new(crate::simulation::MAX_INSTRUCTIONS as usize);
        let prepare = |time, state: &[f64], work: &mut Workspace| {
            let Some(left) = remaining.get().checked_sub(model.source_cost) else {
                return false;
            };
            remaining.set(left);
            model.fixed_at(time, state, self.bindings(), work).is_ok()
        };
        let guards: Vec<_> = model
            .events
            .iter()
            .map(|event| {
                let prepare = &prepare;
                let workspace = &workspace;
                move |t, y: &[f64]| {
                    let mut work = workspace.borrow_mut();
                    if !prepare(t, y, &mut work) {
                        return f64::NAN;
                    }
                    model
                        .scalar(&event.guard, t, y, self.bindings(), &mut work)
                        .unwrap_or(f64::NAN)
                }
            })
            .collect();
        let resets: Vec<_> = model
            .events
            .iter()
            .map(|event| {
                let prepare = &prepare;
                let workspace = &workspace;
                move |t, y: &[f64], out: &mut [f64]| {
                    let mut work = workspace.borrow_mut();
                    if !prepare(t, y, &mut work) {
                        out.fill(f64::NAN);
                        return;
                    }
                    for (i, p) in &event.reset {
                        let value = model
                            .scalar(
                                p,
                                t,
                                if ordered { out } else { y },
                                self.bindings(),
                                &mut work,
                            )
                            .unwrap_or(f64::NAN);
                        out[*i] = value;
                    }
                }
            })
            .collect();
        let callbacks: Vec<_> = model
            .events
            .iter()
            .enumerate()
            .map(|(i, e)| Event {
                direction: e.direction,
                guard: &guards[i],
                reset: &resets[i],
                terminal: e.terminal,
            })
            .collect();
        run(&callbacks)
    }
}

pub(crate) enum Stochastic {
    None,
    Draws {
        rng: Box<RandomStream>,
        spare: Option<f64>,
        count: usize,
        updated_chains: Vec<f64>,
    },
    Reactions {
        events: Box<DirectEvents>,
        rates: Vec<f64>,
    },
}

impl Stochastic {
    pub fn new(exp: &Experiment, s: Settings) -> Result<Self, Error> {
        let model = exp.model();
        match model.dynamics() {
            Dynamics::Wiener | Dynamics::Markov => {
                if s.dt <= 0.
                    || !matches!(s.method, Method::Rk4 | Method::Euler)
                    || (model.noise_count != 0 && s.method != Method::Euler)
                {
                    return Err(Error::new("stochastic source requires forward RK4 or Euler, with Euler for Wiener forcing"));
                }
                for (chain, initial) in model
                    .chains
                    .iter()
                    .zip(&exp.initial_values()[exp.initial_values().len() - model.chains.len()..])
                {
                    chain.validate(*initial)?;
                }
                Ok(Self::Draws {
                    rng: Box::new(RandomStream::new(exp.seed())?),
                    spare: None,
                    count: model.noise_count,
                    updated_chains: vec![0.; model.chains.len()],
                })
            }
            Dynamics::Gillespie if s.method == Method::Discrete && s.dt > 0. => {
                Ok(Self::Reactions {
                    events: Box::new(DirectEvents::new(exp.seed(), model.propensities.len())?),
                    rates: vec![0.; model.propensities.len()],
                })
            }
            Dynamics::Gillespie => Err(Error::new(
                "stochastic source requires its forward declared solver family",
            )),
            _ => Ok(Self::None),
        }
    }
    pub fn initialize(&self, w: &mut Workspace) {
        match self {
            Self::None => {}
            Self::Draws { count, .. } => w.external.resize(*count, 0.),
            Self::Reactions { rates, .. } => w.external.resize(rates.len() + 1, 0.),
        }
    }
    pub fn prepare(
        &mut self,
        exp: &Experiment,
        time: f64,
        dt: f64,
        state: &mut [f64],
        w: &mut Workspace,
    ) -> Result<(), Error> {
        match self {
            Self::None => {}
            Self::Draws {
                rng,
                spare,
                updated_chains,
                ..
            } => {
                if !updated_chains.is_empty() {
                    let model = exp.model();
                    model.fixed_at(time, state, exp.bindings(), w)?;
                    let start = state.len() - updated_chains.len();
                    // markov.c draws one uniform even for absorbing states. All
                    // chains see the same old vector, then Wiener draws follow.
                    for (i, (next, chain)) in
                        updated_chains.iter_mut().zip(&model.chains).enumerate()
                    {
                        *next =
                            chain.next(state[start + i] as usize, dt, rng.uniform(), |code| {
                                model.scalar(code, time, state, exp.bindings(), w)
                            })?;
                    }
                    state[start..].copy_from_slice(updated_chains);
                }
                for slot in &mut w.external {
                    let z = if let Some(z) = spare.take() {
                        z
                    } else {
                        let mut sample = None;
                        for _ in 0..1024 {
                            let a = 2. * rng.uniform() - 1.;
                            let b = 2. * rng.uniform() - 1.;
                            let r = a * a + b * b;
                            if r > 0. && r < 1. {
                                let f = (-2. * r.ln() / r).sqrt();
                                *spare = Some(a * f);
                                sample = Some(b * f);
                                break;
                            }
                        }
                        sample
                            .ok_or_else(|| Error::new("normal rejection-sampling limit reached"))?
                    };
                    *slot = z / dt.sqrt();
                }
            }
            Self::Reactions { events, rates } => {
                let model = exp.model();
                model.fixed_at(time, state, exp.bindings(), w)?;
                for (rate, code) in rates.iter_mut().zip(&model.propensities) {
                    *rate = model
                        .scalar(code, time, state, exp.bindings(), w)
                        .ok_or_else(|| Error::new("nonfinite Gillespie propensity"))?;
                }
                let firing = events.next_event(rates)?;
                w.external.fill(0.);
                w.external[0] = firing.increment;
                if let Some(i) = firing.channel {
                    w.external[i + 1] = 1.;
                }
            }
        }
        Ok(())
    }
}

/// Both grids match engine/xppaut/delay_handle.c. The historical 8.0 grid
/// stores a duplicate initial point; its delay coordinate stays fixed through each RK stage.
pub(crate) struct HistoryGrid {
    data: Vec<f64>,
    slots: usize,
    states: usize,
    head: usize,
    latest: f64,
    dt: f64,
    lags: Vec<f64>,
    stage: bool,
}
impl HistoryGrid {
    pub fn new(exp: &Experiment, s: Settings) -> Result<Option<Self>, Error> {
        let model = exp.model();
        if model.lags.is_empty() {
            return Ok(None);
        }
        let lags: Vec<_> = model
            .lags
            .iter()
            .map(|&l| match l {
                Lag::Literal(v) => v,
                Lag::Parameter(i) => exp.parameter_values()[i],
            })
            .collect();
        let max = model.max_delay.unwrap();
        if s.method != Method::Rk4
            || s.dt <= 0.
            || lags.iter().any(|&v| !v.is_finite() || v <= 0. || v > max)
        {
            return Err(Error::new(
                "delay execution requires forward RK4 and lag inside the declared history bound",
            ));
        }
        let mut n = max / s.dt;
        if model.delay_stage {
            n = (n - 1e-9).ceil().max(4.) + 3.;
        }
        let states = exp.initial_values().len();
        if !n.is_finite() || n >= ((4_000_000 / states).min(1_000_000)) as f64 {
            return Err(Error::new("delay history storage limit exceeded"));
        }
        let slots = n as usize + 1;
        if slots.saturating_mul(
            model
                .histories
                .iter()
                .map(|p| p.as_ref().map_or(1, Vec::len))
                .sum(),
        ) > crate::simulation::MAX_INSTRUCTIONS as usize
        {
            return Err(Error::new(
                "initial delay history exceeds evaluation budget",
            ));
        }
        let mut ring = Self {
            data: vec![0.; slots * states],
            slots,
            states,
            head: 0,
            latest: s.t0,
            dt: s.dt,
            lags,
            stage: model.delay_stage,
        };
        let mut y = vec![0.; states];
        let mut w = Workspace::default();
        for j in (0..slots).rev() {
            let t = s.t0 - s.dt * j as f64;
            for (dest, code) in y.iter_mut().zip(&model.histories) {
                *dest = if let Some(code) = code {
                    model
                        .scalar(code, t, &[], exp.bindings(), &mut w)
                        .ok_or_else(|| Error::new("nonfinite initial delay history"))?
                } else {
                    0.
                };
            }
            ring.push(t, &y);
        }
        if ring.stage {
            ring.data[ring.head * states..(ring.head + 1) * states]
                .copy_from_slice(exp.initial_values());
        } else {
            ring.push(s.t0, exp.initial_values());
        }
        Ok(Some(ring))
    }
    pub fn push(&mut self, t: f64, y: &[f64]) {
        self.head = (self.head + self.slots - 1) % self.slots;
        self.data[self.head * self.states..(self.head + 1) * self.states].copy_from_slice(y);
        self.latest = t;
    }
    pub fn sample(&self, t: f64, out: &mut Vec<f64>) {
        out.resize(self.states * self.lags.len(), 0.);
        for (lag, dest) in self.lags.iter().zip(out.chunks_exact_mut(self.states)) {
            self.sample_lag(t, *lag, dest);
        }
    }
    fn sample_lag(&self, t: f64, lag: f64, out: &mut [f64]) {
        let at = |j: usize, i: usize| self.data[((self.head + j) % self.slots) * self.states + i];
        if self.stage {
            let offset = t - self.latest;
            let offset = if offset < 0. || offset > self.dt * (1. + 1e-6) {
                0.
            } else {
                offset
            };
            let s = (lag - offset) / self.dt;
            let k = (s.floor() - 1.).max(0.).min((self.slots - 4) as f64) as usize;
            let u = s - k as f64;
            for (i, dest) in out.iter_mut().enumerate() {
                *dest = -(u - 1.) * (u - 2.) * (u - 3.) / 6. * at(k, i)
                    + u * (u - 2.) * (u - 3.) / 2. * at(k + 1, i)
                    - u * (u - 1.) * (u - 3.) / 2. * at(k + 2, i)
                    + u * (u - 1.) * (u - 2.) / 6. * at(k + 3, i);
            }
        } else {
            let k = (lag / self.dt) as usize;
            let b = k as f64 * self.dt;
            let coords = [b - self.dt, b, b + self.dt, b + self.dt + self.dt];
            let mut nearest = 0;
            for j in 1..4 {
                if (coords[j] - lag).abs() < (coords[nearest] - lag).abs() {
                    nearest = j;
                }
            }
            for (i, dest) in out.iter_mut().enumerate() {
                // In the historical routine n0 == n1. Preserve that duplicate ordinate.
                let mut c = [at(k, i), at(k, i), at(k + 1, i), at(k + 2, i)];
                let mut d = c;
                let mut ns = nearest as isize;
                let mut value = c[nearest];
                for m in 1..4 {
                    for j in 0..4 - m {
                        let lo = coords[j] - lag;
                        let hi = coords[j + m] - lag;
                        let f = (c[j + 1] - d[j]) / (lo - hi);
                        d[j] = hi * f;
                        c[j] = lo * f;
                    }
                    if 2 * ns < (4 - m) as isize {
                        value += c[ns as usize];
                    } else {
                        ns -= 1;
                        value += d[ns as usize];
                    }
                }
                *dest = value;
            }
        }
    }
}
