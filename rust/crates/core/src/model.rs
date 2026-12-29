pub(crate) mod algebraic;
mod markov;
mod network;
pub(crate) mod volterra;
use crate::expression::{
    compile, compile_tracked, reserved, Cancellation, Lag, Op, Symbols, Workspace,
};
use crate::{finite_literal, Error};
use std::collections::{BTreeMap, BTreeSet};

pub const MAX_SOURCE_BYTES: usize = 64 * 1024;
const MAX_STATES: usize = 1024;
const MAX_PARAMETERS: usize = 128;
pub(crate) const MAX_FIXED: usize = 1024;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Dynamics {
    Ordinary,
    Algebraic,
    Hybrid,
    Wiener,
    Gillespie,
    Markov,
    Volterra,
    Delay,
}

impl Dynamics {
    pub fn name(self) -> &'static str {
        match self {
            Self::Ordinary => "ordinary",
            Self::Algebraic => "algebraic",
            Self::Hybrid => "hybrid",
            Self::Wiener => "wiener",
            Self::Gillespie => "gillespie",
            Self::Markov => "markov",
            Self::Volterra => "volterra",
            Self::Delay => "delay",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Method {
    Discrete,
    Euler,
    ModifiedEuler,
    Rk4,
    Qualrk,
    Volterra,
}

impl Method {
    pub fn name(self) -> &'static str {
        match self {
            Self::Discrete => "discrete",
            Self::Euler => "euler",
            Self::ModifiedEuler => "modeuler",
            Self::Rk4 => "rk4",
            Self::Qualrk => "qualrk",
            Self::Volterra => "volterra",
        }
    }
    pub fn parse(name: &str) -> Option<Self> {
        Some(match name {
            "d" | "discrete" | "disc" => Self::Discrete,
            "e" | "euler" => Self::Euler,
            "m" | "modeuler" => Self::ModifiedEuler,
            "r" | "rk4" | "rungekutta" => Self::Rk4,
            "q" | "qualrk" | "qualrk4" => Self::Qualrk,
            "volterra" => Self::Volterra,
            _ => return None,
        })
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Settings {
    pub dt: f64,
    /// Duration, measured from t0.
    pub total: f64,
    pub t0: f64,
    pub bound: f64,
    pub maxstor: usize,
    pub method: Method,
    pub nout: usize,
    pub trans: f64,
    /// XPPAUT QUALRK weighted local error tolerance.
    pub tol: f64,
    /// XPPAUT QUALRK minimum proposed internal step.
    pub dtmin: f64,
}

impl Default for Settings {
    fn default() -> Self {
        // XPPAUT load_eqn.c defaults for fixed-step Runge-Kutta.
        Self {
            dt: 0.05,
            total: 20.0,
            t0: 0.0,
            bound: 100.0,
            maxstor: 5000,
            method: Method::Rk4,
            nout: 1,
            trans: 0.,
            tol: 0.001,
            dtmin: 1e-12,
        }
    }
}

#[derive(Clone, Copy)]
pub(crate) struct Bindings<'a> {
    pub(crate) parameters: &'a [f64],
    pub(crate) tables: &'a [crate::resources::Table],
}

/// A compiled definition is immutable and can be shared by independent experiments.
#[derive(Debug)]
pub struct Model {
    pub(crate) algebraic: Option<algebraic::System>,
    pub(crate) volterra: Option<volterra::Kernel>,
    pub(crate) boundaries: Vec<Vec<Op>>,
    pub(crate) boundary_work: usize,
    pub(crate) chains: Vec<markov::Chain>,
    pub(crate) networks: Vec<network::Network>,
    pub(crate) network_values: usize,
    pub(crate) register_plan: Option<crate::expression::compiled::RegisterPlan>,
    dynamics: Dynamics,
    pub(crate) seed: u32,
    pub(crate) noise_count: usize,
    pub(crate) propensities: Vec<Vec<Op>>,
    pub(crate) events: Vec<SourceEvent>,
    pub(crate) lags: Vec<Lag>,
    pub(crate) histories: Vec<Option<Vec<Op>>>,
    pub(crate) max_delay: Option<f64>,
    pub(crate) delay_stage: bool,
    pub(crate) source_sha256: String,
    pub(crate) source_cost: usize,
    sets: BTreeMap<String, Vec<(String, f64)>>,
    interactive_sets: BTreeMap<String, String>,
    notes: Vec<String>,
    dependencies: BTreeMap<String, String>,
    pub(crate) tables: std::sync::Arc<[crate::resources::Table]>,
    pub(crate) auto_evaluate_tables: bool,
    states: Vec<String>,
    parameters: Vec<String>,
    initial_values: Vec<f64>,
    parameter_values: Vec<f64>,
    settings: Settings,
    plot_options: BTreeMap<String, String>,
    pub(crate) equations: Vec<Vec<Op>>,
    pub(crate) fixed: Vec<Vec<Op>>,
    aux_names: Vec<String>,
    aux: Vec<Vec<Op>>,
    pub(crate) functions: Vec<Vec<Op>>,
    uses_time: bool,
    pub(crate) instructions_per_rhs: usize,
    pub(crate) folded_cancellation: Cancellation,
    pub(crate) instructions_per_aux: usize,
}

#[derive(Debug)]
pub(crate) struct SourceEvent {
    pub direction: crate::hybrid::Direction,
    pub guard: Vec<Op>,
    pub reset: Vec<(usize, Vec<Op>)>,
    pub terminal: bool,
}

struct EventText {
    line: usize,
    direction: crate::hybrid::Direction,
    guard: String,
    assignments: String,
}

fn identifier(text: &str) -> bool {
    // Legacy lookup truncates names at MXLEN (10). Refuse ambiguous longer names.
    !text.is_empty()
        && text.len() <= 10
        && text.as_bytes()[0].is_ascii_alphabetic()
        && text.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_')
}

fn name(text: &str) -> Result<String, Error> {
    if identifier(text) && !reserved(text) {
        Ok(text.to_owned())
    } else {
        Err(Error::new(format!(
            "unsupported or reserved identifier '{text}'"
        )))
    }
}

/// Declarations allow commas, whitespace and spaces around the equals sign.
fn assignments(
    mut rest: &str,
    mut visit: impl FnMut(&str, &str) -> Result<(), Error>,
) -> Result<(), Error> {
    loop {
        let (key, rhs) = rest
            .trim_start()
            .split_once('=')
            .ok_or_else(|| Error::new("expected a name=value assignment"))?;
        let rhs = rhs.trim_start();
        let end = rhs
            .find(|c: char| c == ',' || c.is_ascii_whitespace())
            .unwrap_or(rhs.len());
        visit(key.trim_end(), &rhs[..end])?;
        rest = rhs[end..].trim_start();
        if rest.is_empty() {
            return Ok(());
        }
        if let Some(after_comma) = rest.strip_prefix(',') {
            rest = after_comma;
        }
    }
}

#[derive(Default)]
struct Builder {
    solve_names: Vec<String>,
    solve_guesses: Vec<f64>,
    residuals: Vec<(usize, String)>,
    algebraic_options: algebraic::AlgebraicOptions,
    volterra: Option<volterra::Declaration>,
    boundaries: Vec<(usize, String)>,
    chains: Vec<markov::Declaration>,
    networks: Vec<network::Declaration>,
    seed: Option<u32>,
    events: Vec<EventText>,
    noise: Vec<String>,
    reaction: Option<(String, usize, Vec<String>)>,
    histories: BTreeMap<String, (usize, String)>,
    max_delay: Option<f64>,
    delay_stage: bool,
    derived: BTreeSet<String>,
    sets: BTreeMap<String, Vec<(String, f64)>>,
    interactive_sets: BTreeMap<String, String>,
    notes: Vec<String>,
    table_names: Vec<String>,
    tables: Vec<crate::resources::Table>,
    states: Vec<String>,
    parameters: Vec<String>,
    parameter_values: Vec<f64>,
    rhs: Vec<(usize, String)>,
    maps: Option<bool>,
    constants: BTreeMap<String, f64>,
    fixed_names: Vec<String>,
    fixed: Vec<(usize, String)>,
    aux_names: Vec<String>,
    aux: Vec<(usize, String)>,
    signatures: Vec<(String, Vec<String>)>,
    bodies: Vec<(usize, String)>,
    initials: BTreeMap<String, (usize, f64)>,
    settings: Settings,
    seen_options: BTreeSet<String>,
    plot_options: BTreeMap<String, String>,
}

impl Builder {
    fn unique_name(&self, text: &str) -> Result<String, Error> {
        let key = name(text)?;
        if self.states.contains(&key)
            || self.solve_names.contains(&key)
            || self.chains.iter().any(|d| d.name == key)
            || self.networks.iter().any(|d| d.name == key)
            || self.noise.contains(&key)
            || self.reaction.as_ref().is_some_and(|(n, _, _)| n == &key)
            || self.table_names.contains(&key)
            || self.parameters.contains(&key)
            || self.constants.contains_key(&key)
            || self.fixed_names.contains(&key)
            || self.aux_names.contains(&key)
            || self.signatures.iter().any(|(s, _)| s == &key)
        {
            return Err(Error::new(format!("duplicate declaration '{key}'")));
        }
        Ok(key)
    }

    fn initial(&mut self, key: &str, value: &str, line: usize) -> Result<(), Error> {
        let key = name(key)?;
        if self.initials.len() >= MAX_STATES || self.initials.contains_key(&key) {
            return Err(Error::new(format!(
                "duplicate or excessive initial condition '{key}'"
            )));
        }
        self.initials.insert(key, (line, finite_literal(value)?));
        Ok(())
    }

    fn options(&mut self, line: &str) -> Result<(), Error> {
        // The C option reader tokenizes at spaces and commas before splitting at '='.
        if !line.starts_with("@ ") || line.len() >= 250 {
            return Err(Error::new("expected '@ key=value' on a short option line"));
        }
        let mut count = 0;
        for field in line[2..].split([',', ' ']).filter(|s| !s.is_empty()) {
            count += 1;
            let (key, value) = field
                .split_once('=')
                .ok_or_else(|| Error::new("expected an option key=value"))?;
            let canonical = match key {
                "njmp" => "nout",
                "bounds" => "bound",
                "transient" => "trans",
                other => other,
            };
            if !self.seen_options.insert(canonical.to_owned()) {
                return Err(Error::new(format!("duplicate option '{key}'")));
            }
            match key {
                "delay" => {
                    let d = finite_literal(value)?;
                    if d <= 0. {
                        return Err(Error::new("maximum delay must be positive"));
                    }
                    self.max_delay = Some(d);
                }
                "ddehist" => {
                    self.delay_stage = match value {
                        "0" => false,
                        "1" => true,
                        _ => return Err(Error::new("ddehist must be 0 or 1")),
                    }
                }
                "seed" => {
                    self.seed = Some(
                        value
                            .parse::<u32>()
                            .ok()
                            .filter(|n| (1..2147483647).contains(n))
                            .ok_or_else(|| Error::new("unsupported random seed"))?,
                    )
                }
                "newt_tol" | "jac_eps" | "newt_iter" => self.algebraic_options.set(key, value)?,
                "dt" => self.settings.dt = finite_literal(value)?,
                "tol" => self.settings.tol = finite_literal(value)?,
                "dtmin" => self.settings.dtmin = finite_literal(value)?,
                "total" => self.settings.total = finite_literal(value)?,
                "t0" => self.settings.t0 = finite_literal(value)?,
                "bound" | "bounds" => self.settings.bound = finite_literal(value)?,
                "maxstor" => {
                    self.settings.maxstor = value
                        .parse()
                        .map_err(|_| Error::new("expected positive integer maxstor"))?
                }
                "meth" => {
                    self.settings.method = Method::parse(value).ok_or_else(|| {
                        Error::new(format!("unsupported numerical method '{value}'"))
                    })?
                }
                "nout" | "njmp" => {
                    self.settings.nout = value
                        .parse::<u32>()
                        .ok()
                        .filter(|n| *n > 0 && *n <= i32::MAX as u32)
                        .ok_or_else(|| Error::new("expected positive integer nout"))?
                        as usize
                }
                "trans" | "transient" => self.settings.trans = finite_literal(value)?,
                // XPPAUT load_eqn.c uses LT only to set the plotted line type.
                "bell" if matches!(value, "0" | "1") => {
                    self.plot_options.insert(key.to_owned(), value.to_owned());
                }
                "lt" if value.parse::<i32>().is_ok_and(|i| (-5..=1).contains(&i)) => {
                    self.plot_options.insert(key.to_owned(), value.to_owned());
                }
                "xp" | "yp" | "zp" | "xplot" | "yplot" | "zplot" | "xp2" | "yp2" | "xp3"
                | "yp3" | "zp2" | "zp3" | "xp4" | "yp4" | "zp4" | "xp5" | "yp5" | "zp5" | "xp6"
                | "yp6" | "zp6" | "autovar"
                    if identifier(value) =>
                {
                    self.plot_options.insert(key.to_owned(), value.to_owned());
                }
                "xlo" | "xhi" | "ylo" | "yhi" | "xmin" | "xmax" | "ymin" | "ymax" | "zmin"
                | "zmax" | "theta" | "phi" | "nmesh" | "nplot" | "colormap" | "ncdraw"
                | "dfdraw" | "dfgrid" | "runnow" | "autoxmin" | "autoxmax" | "autoymin"
                | "autoymax" | "parmin" | "parmax" | "ds" | "dsmin" | "dsmax" | "npr" | "nmax"
                | "ntst" | "ncol" | "epsl" | "epsu" | "epss" | "autoeval" => {
                    finite_literal(value)?;
                    self.plot_options.insert(key.to_owned(), value.to_owned());
                }
                "axes" if matches!(value, "2" | "3" | "2d" | "3d") => {
                    self.plot_options.insert(key.to_owned(), value.to_owned());
                }
                _ => return Err(Error::new(format!("unsupported option '{field}'"))),
            }
        }
        if count == 0
            || self.settings.dt == 0.0
            || self.settings.trans < 0.
            || self.settings.total < 0.0
            || self.settings.bound <= 0.0
            || self.settings.tol <= 0.0
            || self.settings.dtmin < 0.0
            || self.settings.maxstor == 0
            || self.settings.maxstor > i32::MAX as usize
        {
            return Err(Error::new(
                "invalid settings for forward fixed-step integration",
            ));
        }
        Ok(())
    }

    fn statement(&mut self, text: &str, line: usize) -> Result<(), Error> {
        if text.starts_with('@') {
            return self.options(text);
        }
        if let Some((keyword, rest)) = text.split_once(' ') {
            match keyword {
                "b" | "bdry" | "bndry" => {
                    if self.boundaries.len() >= 16 {
                        return Err(Error::new(
                            "at most 16 two-point boundary conditions are supported",
                        ));
                    }
                    self.boundaries.push((line, rest.trim().to_owned()));
                    return Ok(());
                }
                "global" => {
                    if self.events.len() == 32 {
                        return Err(Error::new("event limit exceeded"));
                    }
                    let (direction, body) = rest
                        .trim()
                        .split_once(char::is_whitespace)
                        .ok_or_else(|| Error::new("expected global direction guard {resets}"))?;
                    let direction = match direction {
                        "1" | "+1" => crate::hybrid::Direction::Rising,
                        "-1" => crate::hybrid::Direction::Falling,
                        "0" => crate::hybrid::Direction::Either,
                        _ => return Err(Error::new("global direction must be -1, 0 or 1")),
                    };
                    let (guard, assignments) = body
                        .trim_end()
                        .strip_suffix('}')
                        .and_then(|s| s.rsplit_once('{'))
                        .ok_or_else(|| Error::new("expected event guard and braced resets"))?;
                    let guard = guard.trim();
                    let guard = guard
                        .strip_prefix('{')
                        .and_then(|s| s.strip_suffix('}'))
                        .unwrap_or(guard);
                    self.events.push(EventText {
                        line,
                        direction,
                        guard: guard.trim().to_owned(),
                        assignments: assignments.to_owned(),
                    });
                    return Ok(());
                }
                "w" | "wiener" => {
                    if rest.trim().is_empty() {
                        return Err(Error::new("Wiener declaration requires at least one name"));
                    }
                    for n in rest
                        .split(|c: char| c == ',' || c.is_ascii_whitespace())
                        .filter(|n| !n.is_empty())
                    {
                        if self.noise.len() >= 16 {
                            return Err(Error::new("Wiener noise limit exceeded"));
                        }
                        self.noise.push(self.unique_name(n)?);
                    }
                    return Ok(());
                }
                "solv" | "solve" => {
                    let (key, guess) = rest.trim().split_once('=').unwrap_or((rest.trim(), "0"));
                    let key = self.unique_name(key.trim())?;
                    if self.solve_names.len() >= algebraic::MAX_ALGEBRAIC {
                        return Err(Error::new("algebraic dimension limit exceeded"));
                    }
                    self.solve_names.push(key);
                    self.solve_guesses
                        .push(finite_literal(guess.trim()).map_err(|_| {
                            Error::new("algebraic initial guesses require finite literals")
                        })?);
                    return Ok(());
                }
                "special" => {
                    let (target, call) = rest
                        .split_once('=')
                        .ok_or_else(|| Error::new("expected special name=gill(0,rates)"))?;
                    let target = self.unique_name(target.trim())?;
                    let call = call.trim();
                    if call.starts_with("conv(") || call.starts_with("fconv(") {
                        if self.networks.len() >= 16 {
                            return Err(Error::new("direct convolution count limit exceeded"));
                        }
                        self.networks
                            .push(network::Declaration::parse(target, call, line)?);
                        return Ok(());
                    }
                    let args = call
                        .trim()
                        .strip_prefix("gill(")
                        .and_then(|s| s.strip_suffix(')'))
                        .ok_or_else(|| {
                            Error::new(
                                "supported special operators are direct conv, fconv and Gillespie",
                            )
                        })?;
                    let (method, rates) = args
                        .split_once(',')
                        .ok_or_else(|| Error::new("expected direct method and propensities"))?;
                    let rates: Vec<_> = rates
                        .split(',')
                        .map(|s| name(s.trim()))
                        .collect::<Result<_, _>>()?;
                    if method.trim() != "0" || rates.len() > 32 || self.reaction.is_some() {
                        return Err(Error::new(
                            "expected one direct Gillespie declaration with at most 32 named rates",
                        ));
                    }
                    self.reaction = Some((target, line, rates));
                    return Ok(());
                }
                "set" => {
                    let (label, values) = rest
                        .trim()
                        .strip_suffix('}')
                        .and_then(|v| v.split_once('{'))
                        .ok_or_else(|| Error::new("expected set name {assignments}"))?;
                    let label = name(label.trim())?;
                    if self.sets.len() + self.interactive_sets.len() >= 128
                        || self.sets.contains_key(&label)
                        || self.interactive_sets.contains_key(&label)
                    {
                        return Err(Error::new("duplicate or excessive named set"));
                    }
                    // XPPAUT executes interactive menu sets only on request.
                    // Preserve the entire action, including mixed parameter and plot changes.
                    if values
                        .split([',', ' '])
                        .filter_map(|s| s.split_once('='))
                        .any(|(key, _)| {
                            matches!(key, "xplot" | "yplot" | "zplot" | "xp" | "yp" | "zp")
                        })
                    {
                        self.interactive_sets.insert(label, values.to_owned());
                        return Ok(());
                    }
                    let mut pairs = Vec::new();
                    assignments(values, |k, v| {
                        let key = name(k)?;
                        if pairs.iter().any(|(s, _)| s == &key) {
                            return Err(Error::new("duplicate named set target"));
                        }
                        pairs.push((key, finite_literal(v)?));
                        Ok(())
                    })?;
                    self.sets.insert(label, pairs);
                    return Ok(());
                }
                "p" | "par" | "param" | "params" | "parameter" | "parameters" => {
                    return assignments(rest, |key, value| {
                        if self.parameters.len() == MAX_PARAMETERS {
                            return Err(Error::new("parameter limit exceeded"));
                        }
                        self.parameters.push(self.unique_name(key)?);
                        self.parameter_values.push(finite_literal(value)?);
                        Ok(())
                    })
                }
                "i" | "init" => {
                    return assignments(rest, |key, value| self.initial(key, value, line))
                }
                "num" | "number" => {
                    return assignments(rest, |key, value| {
                        if self.constants.len() == MAX_PARAMETERS {
                            return Err(Error::new("constant limit exceeded"));
                        }
                        let key = self.unique_name(key)?;
                        self.constants.insert(key, finite_literal(value)?);
                        Ok(())
                    })
                }
                "aux" => {
                    let (key, expr) = rest
                        .split_once('=')
                        .ok_or_else(|| Error::new("expected aux name=expression"))?;
                    if self.aux.len() == MAX_FIXED {
                        return Err(Error::new("auxiliary limit exceeded"));
                    }
                    let key = key.trim();
                    let alias = key == expr.trim() && self.fixed_names.iter().any(|k| k == key);
                    let dotted = key.len() <= 10
                        && key.as_bytes().first().is_some_and(u8::is_ascii_alphabetic)
                        && key.contains('.')
                        && key.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'.');
                    let key = if (alias || dotted) && !self.aux_names.iter().any(|k| k == key) {
                        key.to_owned()
                    } else {
                        self.unique_name(key)?
                    };
                    self.aux_names.push(key);
                    self.aux.push((line, expr.trim().to_owned()));
                    return Ok(());
                }
                _ => {}
            }
        }
        let (left, right) = text
            .split_once('=')
            .ok_or_else(|| Error::new("unsupported model statement"))?;
        let left = left.trim_end();
        let right = right.trim();
        if left == "0" {
            if self.residuals.len() >= algebraic::MAX_ALGEBRAIC {
                return Err(Error::new("algebraic residual count limit exceeded"));
            }
            self.residuals.push((line, right.to_owned()));
            return Ok(());
        }
        if right.contains("int{") || right.contains("int[") {
            let target = left
                .strip_suffix("(t)")
                .or_else(|| left.strip_prefix("volt "))
                .ok_or_else(|| {
                    Error::new("regular Volterra integral requires a scalar u(t) equation")
                })?;
            if self.volterra.is_some() {
                return Err(Error::new("coupled Volterra equations are unsupported"));
            }
            let target = self.unique_name(target.trim())?;
            let (decl, forcing) = volterra::Declaration::parse(&target, right, line)?;
            self.states.push(target);
            self.rhs.push((line, forcing));
            self.volterra = Some(decl);
            return Ok(());
        }
        if let Some(key) = left.strip_suffix("(0)") {
            let key = name(key.trim())?;
            if self
                .histories
                .insert(key, (line, right.to_owned()))
                .is_some()
            {
                return Err(Error::new("duplicate initial/history expression"));
            }
            return Ok(());
        }
        if let Some(key) = left.strip_prefix('!') {
            let key = self.unique_name(key.trim())?;
            if self.fixed.len() >= MAX_FIXED {
                return Err(Error::new("fixed/derived expression limit exceeded"));
            }
            self.derived.insert(key.clone());
            self.fixed_names.push(key);
            self.fixed.push((line, right.to_owned()));
            return Ok(());
        }
        let diff = left
            .strip_suffix('\'')
            .or_else(|| left.strip_prefix('d')?.strip_suffix("/dt"));
        let map = left.strip_suffix("(t+1)");
        if diff.is_none() && map.is_none() {
            if let Some((fname, rest)) = left.split_once('(') {
                let arglist = rest
                    .strip_suffix(')')
                    .ok_or_else(|| Error::new("unsupported function signature"))?;
                let fname = self.unique_name(fname)?;
                let args: Vec<_> = arglist
                    .split(',')
                    .enumerate()
                    .map(|(index, s)| {
                        if s.trim() == "t" || s.trim() == format!("arg{}", index + 1) {
                            Ok(s.trim().to_owned())
                        } else {
                            name(s.trim())
                        }
                    })
                    .collect::<Result<_, _>>()?;
                if self.signatures.len() == 64
                    || args.len() > 9
                    || args.iter().collect::<BTreeSet<_>>().len() != args.len()
                {
                    return Err(Error::new(
                        "duplicate arguments or user-function capacity exceeded",
                    ));
                }
                self.signatures.push((fname, args));
                self.bodies.push((line, right.to_owned()));
            } else {
                if self.fixed.len() == MAX_FIXED {
                    return Err(Error::new("fixed-expression limit exceeded"));
                }
                self.fixed_names.push(self.unique_name(left)?);
                self.fixed.push((line, right.to_owned()));
            }
            return Ok(());
        }
        let is_map = map.is_some();
        if self.maps.replace(is_map).is_some_and(|was| was != is_map) {
            return Err(Error::new(
                "mixed map and differential equations are unsupported",
            ));
        }
        let key = map.or(diff).unwrap();
        if self.states.len() == MAX_STATES {
            return Err(Error::new("state limit exceeded"));
        }
        self.states.push(self.unique_name(key)?);
        self.rhs.push((line, right.to_owned()));
        Ok(())
    }
}

impl Model {
    pub fn parse(source: &str) -> Result<Self, Error> {
        Self::parse_with_resources(source, &[])
    }

    pub fn parse_with_resources(
        source: &str,
        resources: &[(String, String)],
    ) -> Result<Self, Error> {
        crate::resources::parse_bundle(source, resources)
    }

    /// Fetch only explicit named includes or tables, through a caller-authorized resolver.
    pub fn parse_with_resolver(
        source: &str,
        mut load: impl FnMut(&str) -> Result<String, String>,
    ) -> Result<Self, Error> {
        crate::resources::parse(source, &mut load)
    }
    pub fn dependencies(&self) -> &BTreeMap<String, String> {
        &self.dependencies
    }

    pub(crate) fn parse_expanded(
        source: &str,
        original: &str,
        mut supplied: BTreeMap<usize, crate::resources::Table>,
        dependencies: BTreeMap<String, String>,
    ) -> Result<Self, Error> {
        if source.len() > MAX_SOURCE_BYTES || source.contains('\0') {
            return Err(Error::new("source exceeds 64 KiB or contains a NUL"));
        }
        let mut builder = Builder::default();
        let mut done = false;
        let mut lines = source.lines().enumerate();
        while let Some((index, first)) = lines.next() {
            let line = index + 1;
            if first.trim_start().starts_with('#') && !first.trim_start().starts_with("#include") {
                continue;
            }
            let mut original = std::borrow::Cow::Borrowed(first);
            while let Some(prefix) = original.strip_suffix('\\') {
                if prefix.contains('\\') {
                    return Err(Error::new("unsupported embedded line continuation").at(line));
                }
                let (_, next) = lines
                    .next()
                    .ok_or_else(|| Error::new("incomplete line continuation").at(line))?;
                if prefix.len() + next.len() >= 1024 {
                    return Err(Error::new("logical line length limit exceeded").at(line));
                }
                original = std::borrow::Cow::Owned(format!("{prefix}{next}"));
            }
            let text = original.trim_matches([' ', '\t']);
            if original.len() >= 1024 || original.contains('\\') {
                return Err(
                    Error::new("overlong line or unsupported embedded continuation").at(line),
                );
            }
            // XPPAUT only reads numerical options when @ is in column one.
            if text.starts_with('@') && !original.starts_with('@') {
                return Err(Error::new("an option line must start in column one").at(line));
            }
            if text.is_empty() {
                continue;
            }
            if !done && text.starts_with('"') {
                builder.notes.push(text.to_owned());
                continue;
            }
            if !text.starts_with('#') && text.contains("[J") {
                return Err(Error::new("array index j must be lowercase").at(line));
            }
            let text = text.to_ascii_lowercase();
            if text.starts_with("#include") {
                return Err(Error::new("external includes are unsupported").at(line));
            }
            if text.starts_with('#') {
                continue;
            }
            if done {
                return Err(Error::new("unexpected statement after model terminator").at(line));
            }
            if matches!(text.as_str(), "done" | "d") {
                done = true;
                continue;
            }
            if let Some(rest) = text.strip_prefix("markov ") {
                let items = rest.split_whitespace().collect::<Vec<_>>();
                let [target, length] = items.as_slice() else {
                    return Err(Error::new("expected markov name number-of-states").at(line));
                };
                let n = length
                    .parse::<usize>()
                    .ok()
                    .filter(|n| (2..=16).contains(n))
                    .ok_or_else(|| Error::new("Markov chain requires 2..=16 states").at(line))?;
                if builder.chains.len() >= 8 {
                    return Err(Error::new("at most eight Markov chains are supported").at(line));
                }
                let target = builder.unique_name(target).map_err(|e| e.at(line))?;
                builder
                    .chains
                    .push(markov::Declaration::parse(target, n, line, &mut lines)?);
                continue;
            }
            if let Some(table) = supplied.remove(&line) {
                let target = text
                    .split_whitespace()
                    .nth(1)
                    .ok_or_else(|| Error::new("table requires a name").at(line))?;
                let target = builder.unique_name(target).map_err(|e| e.at(line))?;
                if builder.tables.len() >= 32 {
                    return Err(Error::new("table count limit exceeded").at(line));
                }
                builder.table_names.push(target);
                builder.tables.push(table);
                continue;
            }
            if !text.is_ascii() || text.bytes().any(|b| b.is_ascii_control() && b != b'\t') {
                return Err(Error::new("unsupported character in model statement").at(line));
            }
            crate::indices::expand(&text, |s| builder.statement(s, line))
                .map_err(|error| error.at(line))?;
        }
        if !done || builder.states.is_empty() {
            return Err(Error::new(
                "expected differential equations and a final 'done'",
            ));
        }
        if builder.states.len() + builder.chains.len() > MAX_STATES {
            return Err(Error::new(
                "continuous and Markov states exceed state limit",
            ));
        }
        // Historical storage places all chains after the continuous states.
        // Their values change before each ODE step and remain fixed in its stages.
        for d in &builder.chains {
            builder.states.push(d.name.clone());
            builder.rhs.push((d.line, "0".to_owned()));
        }
        let mut initial_values = vec![0.0; builder.states.len()];
        for (key, (line, value)) in &builder.initials {
            let i = builder
                .states
                .iter()
                .position(|v| v == key)
                .ok_or_else(|| {
                    Error::new(format!("initial condition for unknown state '{key}'")).at(*line)
                })?;
            initial_values[i] = *value;
        }
        if builder.maps == Some(true) {
            if builder.seen_options.contains("meth") && builder.settings.method != Method::Discrete
            {
                return Err(Error::new(
                    "map equations conflict with requested continuous method",
                ));
            }
            builder.settings.method = Method::Discrete;
        }
        if builder.settings.method == Method::Discrete {
            builder.settings.dt = 1.;
        }
        if builder.volterra.is_some() {
            if builder.states.len() != 1
                || builder.max_delay.is_some()
                || !builder.boundaries.is_empty()
                || !builder.networks.is_empty()
                || builder.settings.t0 != 0.
                || builder.settings.dt <= 0.
                || builder
                    .histories
                    .values()
                    .any(|(_, s)| finite_literal(s).is_err())
                || (builder.seen_options.contains("meth")
                    && builder.settings.method != Method::Volterra)
            {
                return Err(Error::new("regular Volterra requires a single scalar integral equation with the Volterra method"));
            }
            builder.settings.method = Method::Volterra;
        } else if builder.settings.method == Method::Volterra {
            return Err(Error::new(
                "Volterra method requires a qualified scalar integral equation",
            ));
        }
        for targets in builder.sets.values() {
            if targets
                .iter()
                .any(|(k, _)| !builder.states.contains(k) && !builder.parameters.contains(k))
            {
                return Err(Error::new(
                    "named set contains unsupported option or unknown target",
                ));
            }
        }
        // XPPAUT evaluates derived constants before the ordinary fixed list.
        let mut definitions: Vec<_> = builder.fixed_names.into_iter().zip(builder.fixed).collect();
        definitions.sort_by_key(|(name, _)| !builder.derived.contains(name));
        (builder.fixed_names, builder.fixed) = definitions.into_iter().unzip();
        let mut network_values = 0;
        let network_names = builder
            .networks
            .iter()
            .map(|d| {
                let start = network_values;
                network_values += d.n;
                (d.name.clone(), start, d.n)
            })
            .collect::<Vec<_>>();
        let symbols = Symbols {
            algebraic: &builder.solve_names,
            networks: &network_names,
            states: &builder.states,
            parameters: &builder.parameters,
            fixed: &builder.fixed_names,
            constants: &builder.constants,
            functions: &builder.signatures,
            wiener: &builder.noise,
            reaction: builder
                .reaction
                .as_ref()
                .map(|(n, _, rates)| (n.as_str(), rates.len())),
            tables: &builder.table_names,
        };
        let compile_rows = |rows: &[(usize, String)], cancelled: &mut Cancellation| {
            rows.iter()
                .map(|(line, text)| {
                    compile_tracked(text, &symbols, &[], cancelled).map_err(|e| e.at(*line))
                })
                .collect::<Result<Vec<_>, _>>()
        };
        let constraints = compile_rows(&builder.residuals, &mut Cancellation::default())?;
        if constraints.len() != builder.solve_names.len() {
            return Err(Error::new(
                "expected one algebraic constraint per SOLVE variable",
            ));
        }
        if constraints.is_empty()
            && ["newt_tol", "newt_iter", "jac_eps"]
                .iter()
                .any(|k| builder.seen_options.contains(*k))
        {
            return Err(Error::new("Newton settings require algebraic constraints"));
        }
        let mut folded_cancellation = Cancellation::default();
        let mut equations = compile_rows(&builder.rhs, &mut folded_cancellation)?;
        let mut aux = compile_rows(&builder.aux, &mut Cancellation::default())?;
        let mut fixed = compile_rows(&builder.fixed, &mut folded_cancellation)?;
        let mut function_loss = vec![Cancellation::default(); builder.bodies.len()];
        let mut functions = builder
            .bodies
            .iter()
            .zip(&builder.signatures)
            .zip(&mut function_loss)
            .map(|(((line, text), (_, args)), loss)| {
                compile_tracked(text, &symbols, args, loss).map_err(|e| e.at(*line))
            })
            .collect::<Result<Vec<_>, _>>()?;
        let mut events = Vec::new();
        for declaration in &builder.events {
            let compile = |s: &str| compile(s, &symbols, &[]).map_err(|e| e.at(declaration.line));
            let guard = compile(&declaration.guard)?;
            let mut reset = Vec::new();
            let mut terminal = false;
            for assignment in declaration.assignments.split(';') {
                let (target, expr) = assignment.split_once('=').ok_or_else(|| {
                    Error::new("expected event target=expression").at(declaration.line)
                })?;
                let target = target.trim();
                if target == "arret" && expr.trim() == "1" {
                    terminal = true;
                    continue;
                }
                let i = builder
                    .states
                    .iter()
                    .position(|v| v == target)
                    .ok_or_else(|| {
                        Error::new("event reset requires a state target or arret=1")
                            .at(declaration.line)
                    })?;
                if reset.iter().any(|(k, _)| *k == i) {
                    return Err(Error::new("duplicate event reset target").at(declaration.line));
                }
                reset.push((i, compile(expr.trim())?));
            }
            events.push(SourceEvent {
                direction: declaration.direction,
                guard,
                reset,
                terminal,
            });
        }
        let mut propensities = Vec::new();
        if let Some((_, line, rates)) = &builder.reaction {
            for name in rates {
                propensities.push(compile(name, &symbols, &[]).map_err(|e| e.at(*line))?);
            }
        }
        let mut lags = Vec::new();
        for code in equations
            .iter_mut()
            .chain(&mut fixed)
            .chain(&mut aux)
            .chain(&mut functions)
        {
            for op in code {
                if let Op::Delayed(state, l) = op {
                    let slot = if let Some(i) = lags.iter().position(|v| v == l) {
                        i
                    } else {
                        lags.push(*l);
                        lags.len() - 1
                    };
                    if lags.len() > 16 {
                        return Err(Error::new(
                            "at most 16 distinct constant delays are supported",
                        ));
                    }
                    *state += slot * builder.states.len();
                }
            }
        }
        let mut histories = vec![None; builder.states.len()];
        for (n, (line, src)) in &builder.histories {
            let i = builder
                .states
                .iter()
                .position(|key| key == n)
                .ok_or_else(|| {
                    Error::new("initial/history expression for unknown state").at(*line)
                })?;
            let code = compile(src, &symbols, &[]).map_err(|e| e.at(*line))?;
            if code.iter().any(|op| {
                matches!(
                    op,
                    Op::State(_)
                        | Op::Call(_, _)
                        | Op::Fixed(_)
                        | Op::Algebraic(_)
                        | Op::Wiener(_)
                        | Op::Delayed(_, _)
                        | Op::Reaction(_)
                        | Op::Network(_, _)
                )
            }) {
                return Err(Error::new(
                    "history expressions may refer only to time, literals and parameters",
                )
                .at(*line));
            }
            if builder
                .initials
                .get(n)
                .is_none_or(|(ic_line, _)| ic_line < line)
            {
                initial_values[i]=finite_literal(src).map_err(|_|Error::new("an initial formula requires a following explicit finite init for this state").at(*line))?;
            }
            histories[i] = Some(code);
        }
        let chains = builder
            .chains
            .iter()
            .map(|c| c.bind(&symbols))
            .collect::<Result<Vec<_>, _>>()?;
        for (chain, initial) in chains
            .iter()
            .zip(&initial_values[initial_values.len() - chains.len()..])
        {
            chain.validate(*initial)?;
        }
        if !chains.is_empty() && builder.max_delay.is_some() {
            return Err(Error::new(
                "combined Markov and delayed dynamics are unsupported",
            ));
        }
        let types = [
            (!constraints.is_empty(), Dynamics::Algebraic),
            (builder.volterra.is_some(), Dynamics::Volterra),
            (!events.is_empty(), Dynamics::Hybrid),
            (
                !builder.noise.is_empty() && chains.is_empty(),
                Dynamics::Wiener,
            ),
            (!chains.is_empty(), Dynamics::Markov),
            (!propensities.is_empty(), Dynamics::Gillespie),
            (!lags.is_empty(), Dynamics::Delay),
        ];
        if types.iter().filter(|(present, _)| *present).count() > 1 {
            return Err(Error::new(
                "combined hybrid, delay or stochastic dynamics are not qualified",
            ));
        }
        let dynamics = types
            .iter()
            .find(|(present, _)| *present)
            .map_or(Dynamics::Ordinary, |(_, ty)| *ty);
        match dynamics {
            Dynamics::Hybrid | Dynamics::Delay if builder.settings.method != Method::Rk4 => {
                return Err(Error::new("source hybrid or delayed dynamics require RK4"))
            }
            Dynamics::Wiener if builder.settings.method != Method::Euler => {
                return Err(Error::new("source Wiener equations require Euler"))
            }
            Dynamics::Markov
                if !matches!(builder.settings.method, Method::Rk4 | Method::Euler)
                    || (!builder.noise.is_empty() && builder.settings.method != Method::Euler) =>
            {
                return Err(Error::new(
                    "Markov dynamics require fixed RK4 or Euler, and Wiener forcing requires Euler",
                ));
            }
            Dynamics::Gillespie if builder.settings.method != Method::Discrete => {
                return Err(Error::new(
                    "source Gillespie equations require discrete iteration",
                ))
            }
            Dynamics::Delay if builder.max_delay.is_none() => {
                return Err(Error::new(
                    "source delay needs an explicit positive @ delay bound",
                ))
            }
            _ => {}
        }
        if !propensities.is_empty()
            && fixed
                .iter()
                .flatten()
                .chain(functions.iter().flatten())
                .any(|op| matches!(op, Op::Reaction(_)))
        {
            return Err(Error::new(
                "Gillespie propensities may not read reaction outputs",
            ));
        }
        let summary = crate::expression::tracked_summaries(&functions, &function_loss)
            .map_err(|(i, e)| e.at(builder.bodies[i].0))?;
        // Never charge an auxiliary or an uncalled function against the
        // linearization. Fixed expressions run on every RHS evaluation.
        for op in equations.iter().chain(&fixed).flatten() {
            if let Op::Call(i, _) = op {
                folded_cancellation.include(summary[*i].cancelled);
            }
        }
        let cost = |program: &[Op]| crate::expression::program_summary(program, &summary);
        let volterra = builder
            .volterra
            .as_ref()
            .map(|d| {
                d.bind(&symbols, &equations[0], &functions, &summary)
                    .map_err(|e| e.at(d.line))
            })
            .transpose()?;
        let boundaries = builder
            .boundaries
            .iter()
            .map(|(line, text)| {
                crate::expression::compile_boundary(text, &symbols).map_err(|e| e.at(*line))
            })
            .collect::<Result<Vec<_>, _>>()?;
        if !boundaries.is_empty()
            && (boundaries.len() != builder.states.len()
                || dynamics != Dynamics::Ordinary
                || builder.settings.method == Method::Discrete
                || !builder.networks.is_empty())
        {
            return Err(Error::new("two-point boundary conditions require one condition per ordinary differential state"));
        }
        // A draw uses rates based on the old joint state. Historical references
        // to an earlier stochastic draw, or to a delay inside a rate, are outside
        // this contract. Reject those through user functions and fixed bindings too.
        if !chains.is_empty() {
            for op in chains
                .iter()
                .flat_map(|c| c.rows.iter().flatten().flatten())
                .chain(fixed.iter().flatten())
                .chain(functions.iter().flatten())
            {
                if matches!(
                    op,
                    Op::Wiener(_) | Op::Delayed(_, _) | Op::Reaction(_) | Op::Network(_, _)
                ) {
                    return Err(Error::new("Markov transition rates and fixed/function definitions require deterministic pointwise expressions"));
                }
            }
        }
        let networks = builder
            .networks
            .iter()
            .map(|d| {
                d.bind(&symbols, &builder.tables, &summary)
                    .map_err(|e| e.at(d.line))
            })
            .collect::<Result<Vec<_>, _>>()?;
        if !networks.is_empty() {
            if dynamics != Dynamics::Ordinary {
                return Err(Error::new(
                    "direct convolution is qualified for ordinary dynamics",
                ));
            }
            if fixed.iter().chain(&aux).any(|p| cost(p).network) {
                return Err(Error::new("fixed and auxiliary network lookups depend on historical cached outputs and are unsupported"));
            }
        }
        for table in &mut builder.tables {
            table.bind(&symbols, &functions, &summary, &builder.parameter_values)?;
        }
        let auto_evaluate_tables = match builder.plot_options.get("autoeval").map(String::as_str) {
            None | Some("1") => true,
            Some("0") => false,
            _ => return Err(Error::new("autoeval must be 0 or 1")),
        };
        let mut fixed_cost = 0;
        let mut time_dependent_fixed = crate::expression::FixedRefs::default();
        for (i, program) in fixed.iter().enumerate() {
            if i < builder.derived.len()
                && program.iter().any(|op| {
                    matches!(
                        op,
                        Op::Time
                            | Op::State(_)
                            | Op::Call(_, _)
                            | Op::Algebraic(_)
                            | Op::Wiener(_)
                            | Op::Delayed(_, _)
                            | Op::Reaction(_)
                    )
                })
            {
                return Err(Error::new(
                    "derived parameters may use parameters and earlier derived values only",
                )
                .at(builder.fixed[i].0));
            }
            let s = cost(program);
            if s.fixed_mask.from(i) {
                return Err(Error::new(
                    "fixed expression depends on itself or a later fixed declaration",
                )
                .at(builder.fixed[i].0));
            }
            if s.time || s.fixed_mask.intersects(time_dependent_fixed) {
                time_dependent_fixed.insert(i);
            }
            fixed_cost += s.cost;
        }
        let network_cost = networks
            .iter()
            .fold(0usize, |total, n| total.saturating_add(n.cost));
        let boundary_work = fixed_cost + boundaries.iter().map(|p| cost(p).cost).sum::<usize>();
        let algebraic = if constraints.is_empty() {
            None
        } else {
            if builder.states.len() > 16
                || builder.settings.method != Method::Rk4
                || !builder.tables.is_empty()
                || builder.max_delay.is_some()
            {
                return Err(Error::new("algebraic dynamics require at most 16 differential states, RK4 and smooth local constraints"));
            }
            algebraic::require_smooth(constraints.iter().chain(&fixed).chain(&functions))?;
            let residual_cost =
                fixed_cost + constraints.iter().map(|p| cost(p).cost).sum::<usize>();
            if residual_cost > 4096 {
                return Err(Error::new(
                    "one algebraic residual exceeds the 4096-unit work limit",
                ));
            }
            Some(algebraic::System::new(
                builder.solve_names.clone(),
                builder.solve_guesses,
                constraints,
                builder.algebraic_options,
                residual_cost,
            ))
        };
        let instructions_per_rhs = (fixed_cost
            + equations.iter().map(|p| cost(p).cost).sum::<usize>())
        .saturating_add(network_cost)
        .saturating_add(algebraic.as_ref().map_or(0, |system| system.work_per_rhs));
        let markov_cost: usize = chains
            .iter()
            .map(|c| {
                c.rows
                    .iter()
                    .map(|row| row.iter().map(|p| cost(p).cost).sum::<usize>())
                    .max()
                    .unwrap_or(0)
            })
            .sum();
        let source_cost = fixed_cost
            + markov_cost
            + propensities.iter().map(|p| cost(p).cost).sum::<usize>()
            + events
                .iter()
                .map(|e| {
                    cost(&e.guard).cost + e.reset.iter().map(|(_, p)| cost(p).cost).sum::<usize>()
                })
                .sum::<usize>();
        let instructions_per_aux = if aux.is_empty() {
            0
        } else {
            fixed_cost + aux.iter().map(|p| cost(p).cost).sum::<usize>()
        };
        if instructions_per_rhs
            .max(instructions_per_aux)
            .max(source_cost) as u64
            > crate::simulation::MAX_INSTRUCTIONS
        {
            return Err(Error::new(
                "one compiled evaluation exceeds the expression work limit",
            ));
        }
        let network_uses_time = networks
            .iter()
            .any(|n| n.uses_time(&summary, time_dependent_fixed));
        let rate_uses_time = chains
            .iter()
            .flat_map(|c| c.rows.iter().flatten())
            .any(|p| {
                let s = cost(p);
                s.time || s.fixed_mask.intersects(time_dependent_fixed)
            });
        let uses_time = algebraic.as_ref().is_some_and(|a| {
            a.constraints.iter().any(|p| {
                let s = cost(p);
                s.time || s.fixed_mask.intersects(time_dependent_fixed)
            })
        }) || rate_uses_time
            || network_uses_time
            || equations.iter().any(|program| {
                let summary = cost(program);
                summary.time || summary.fixed_mask.intersects(time_dependent_fixed)
            });
        if builder.settings.method == Method::Qualrk {
            // XPPAUT numerics.c set_method forces NJMP=1 for QUALRK,
            // independently of the order of the source option assignments.
            builder.settings.nout = 1;
        } else if builder.seen_options.contains("tol") || builder.seen_options.contains("dtmin") {
            return Err(Error::new(
                "source TOL and DTMIN are qualified only for QUALRK",
            ));
        }
        let model = Self {
            algebraic,
            volterra,
            boundaries,
            boundary_work,
            chains,
            networks,
            network_values,
            dynamics,
            register_plan: None,
            noise_count: builder.noise.len(),
            propensities,
            events,
            lags,
            histories,
            max_delay: builder.max_delay,
            delay_stage: builder.delay_stage,
            source_sha256: crate::source_fingerprint(original.as_bytes()),
            sets: builder.sets,
            interactive_sets: builder.interactive_sets,
            notes: builder.notes,
            dependencies,
            tables: builder.tables.into(),
            auto_evaluate_tables,
            source_cost,
            seed: builder.seed.unwrap_or(12345678),
            states: builder.states,
            parameters: builder.parameters,
            initial_values,
            parameter_values: builder.parameter_values,
            settings: builder.settings,
            plot_options: builder.plot_options,
            equations,
            instructions_per_rhs,
            folded_cancellation,
            instructions_per_aux,
            fixed,
            aux_names: builder.aux_names,
            aux,
            functions,
            uses_time,
        };
        if model.settings.method == Method::Qualrk {
            model.validate_qualrk()?;
        }
        Ok(model)
    }

    pub(crate) fn validate_qualrk(&self) -> Result<(), Error> {
        let smooth = |op: &Op| {
            matches!(
                op,
                Op::Literal(_)
                    | Op::Time
                    | Op::State(_)
                    | Op::Parameter(_)
                    | Op::Fixed(_)
                    | Op::Argument(_)
                    | Op::Call(_, _)
                    | Op::Smooth(_)
                    | Op::Add
                    | Op::Subtract
                    | Op::Multiply
                    | Op::Divide
                    | Op::Power
            )
        };
        let mut pending = self.fixed.iter().chain(&self.equations).collect::<Vec<_>>();
        let mut visited = vec![false; self.functions.len()];
        let mut eligible = self.dynamics == Dynamics::Ordinary;
        // A plotting function may contain a piecewise expression without
        // changing the dynamics. Only called functions can affect the RHS.
        while let Some(program) = pending.pop() {
            for op in program {
                if let Op::Call(i, _) = *op {
                    if !visited[i] {
                        visited[i] = true;
                        pending.push(&self.functions[i]);
                    }
                }
                eligible &= smooth(op);
            }
        }
        if !eligible {
            return Err(Error::new("QUALRK requires smooth ordinary source equations without events, sampled tables or discontinuous operators"));
        }
        Ok(())
    }

    pub fn states(&self) -> &[String] {
        &self.states
    }
    pub fn dynamics(&self) -> Dynamics {
        self.dynamics
    }
    /// Boundary equations apply to a two-point solve; an ordinary run uses the initial values.
    pub fn boundary_count(&self) -> usize {
        self.boundaries.len()
    }
    /// Spacing of the historical source-initialized Volterra lag table.
    pub fn volterra_lag_dt(&self) -> Option<f64> {
        self.volterra
            .as_ref()
            .and_then(|k| k.lag_dt(self.settings.dt))
    }
    pub fn named_sets(&self) -> &BTreeMap<String, Vec<(String, f64)>> {
        &self.sets
    }
    /// Bodies of inactive menu sets with display commands, keyed by their source names.
    pub fn interactive_sets(&self) -> &BTreeMap<String, String> {
        &self.interactive_sets
    }
    pub fn interactive_notes(&self) -> &[String] {
        &self.notes
    }
    pub(crate) fn fixed_at(
        &self,
        time: f64,
        state: &[f64],
        bindings: Bindings<'_>,
        work: &mut Workspace,
    ) -> Result<(), Error> {
        for (i, code) in self.fixed.iter().enumerate() {
            work.fixed[i] = self
                .scalar(code, time, state, bindings, work)
                .ok_or_else(|| {
                    Error::new(format!("nonfinite fixed expression {} at t={time}", i + 1))
                })?;
        }
        Ok(())
    }
    pub(crate) fn scalar(
        &self,
        code: &[Op],
        time: f64,
        state: &[f64],
        bindings: Bindings<'_>,
        work: &mut Workspace,
    ) -> Option<f64> {
        work.evaluate_with_tables(
            code,
            time,
            state,
            bindings.parameters,
            &self.functions,
            bindings.tables,
        )
    }
    pub fn auxiliaries(&self) -> &[String] {
        &self.aux_names
    }
    pub fn uses_time(&self) -> bool {
        self.uses_time
    }

    fn evaluate(
        &self,
        time: f64,
        state: &[f64],
        bindings: Bindings<'_>,
        out: &mut [f64],
        work: &mut Workspace,
        aux: bool,
    ) -> Result<(), Error> {
        let (exprs, names) = if aux {
            (&self.aux, &self.aux_names)
        } else {
            (&self.equations, &self.states)
        };
        if state.len() != self.states.len()
            || bindings.parameters.len() != self.parameters.len()
            || out.len() != exprs.len()
            || !time.is_finite()
            || state.iter().any(|v| !v.is_finite())
        {
            return Err(Error::new(
                "invalid state, time or buffer length evaluating model",
            ));
        }
        if exprs.is_empty() {
            return Ok(());
        }
        if let Some(system) = &self.algebraic {
            system.initialize(work);
            if !aux {
                system.project(self, time, state, bindings, work)?;
            }
        }
        if !aux {
            if let Some(plan) = &self.register_plan {
                return plan
                    .evaluate(time, state, bindings, out, work)
                    .map_err(|i| {
                        if i < self.fixed.len() {
                            Error::new(format!("nonfinite fixed expression {} at t={time}", i + 1))
                        } else {
                            Error::new(format!(
                                "nonfinite expression in '{}' at t={time}",
                                names[i - self.fixed.len()]
                            ))
                        }
                    });
            }
        }
        if aux || self.algebraic.is_none() {
            self.fixed_at(time, state, bindings, work)?;
        }
        if !aux && !self.networks.is_empty() {
            work.update_networks(self, time, state, bindings)?;
        }
        for ((target, code), name) in out.iter_mut().zip(exprs).zip(names) {
            *target = self
                .scalar(code, time, state, bindings, work)
                .ok_or_else(|| {
                    Error::new(format!("nonfinite expression in '{name}' at t={time}"))
                })?;
        }
        Ok(())
    }
    pub(crate) fn evaluate_rhs(
        &self,
        time: f64,
        state: &[f64],
        bindings: Bindings<'_>,
        out: &mut [f64],
        work: &mut Workspace,
    ) -> Result<(), Error> {
        self.evaluate(time, state, bindings, out, work, false)
    }
    pub(crate) fn evaluate_aux(
        &self,
        time: f64,
        state: &[f64],
        bindings: Bindings<'_>,
        out: &mut [f64],
        work: &mut Workspace,
    ) -> Result<(), Error> {
        self.evaluate(time, state, bindings, out, work, true)
    }
    pub fn parameters(&self) -> &[String] {
        &self.parameters
    }
    pub fn initial_values(&self) -> &[f64] {
        &self.initial_values
    }
    pub fn parameter_values(&self) -> &[f64] {
        &self.parameter_values
    }
    pub fn settings(&self) -> Settings {
        self.settings
    }
    /// Conservative instruction cost for one RHS, including fixed quantities,
    /// bounded reductions and user functions (both arms of conditionals).
    pub fn rhs_work_units(&self) -> usize {
        self.instructions_per_rhs
    }
    /// Recognized plot metadata, preserved separately from numerical options.
    pub fn plot_options(&self) -> &BTreeMap<String, String> {
        &self.plot_options
    }
}
