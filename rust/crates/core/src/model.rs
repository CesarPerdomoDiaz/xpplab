use crate::expression::{compile, reserved, Op, Symbols, Workspace};
use crate::{finite_literal, Error};
use std::collections::{BTreeMap, BTreeSet};

pub const MAX_SOURCE_BYTES: usize = 64 * 1024;
const MAX_STATES: usize = 64;
const MAX_PARAMETERS: usize = 128;
pub(crate) const MAX_FIXED: usize = 64;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Method {
    Discrete,
    Euler,
    ModifiedEuler,
    Rk4,
}

impl Method {
    pub fn name(self) -> &'static str {
        match self {
            Self::Discrete => "discrete",
            Self::Euler => "euler",
            Self::ModifiedEuler => "modeuler",
            Self::Rk4 => "rk4",
        }
    }
    pub fn parse(name: &str) -> Option<Self> {
        Some(match name {
            "discrete" | "disc" => Self::Discrete,
            "euler" => Self::Euler,
            "modeuler" => Self::ModifiedEuler,
            "rk4" | "rungekutta" => Self::Rk4,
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
        }
    }
}

/// A compiled definition is immutable and can be shared by independent experiments.
#[derive(Debug)]
pub struct Model {
    states: Vec<String>,
    parameters: Vec<String>,
    initial_values: Vec<f64>,
    parameter_values: Vec<f64>,
    settings: Settings,
    plot_options: BTreeMap<String, String>,
    pub(crate) equations: Vec<Vec<Op>>,
    fixed: Vec<Vec<Op>>,
    aux_names: Vec<String>,
    aux: Vec<Vec<Op>>,
    functions: Vec<Vec<Op>>,
    uses_time: bool,
    pub(crate) instructions_per_rhs: usize,
    pub(crate) instructions_per_aux: usize,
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
                "transient" => "trans",
                other => other,
            };
            if !self.seen_options.insert(canonical.to_owned()) {
                return Err(Error::new(format!("duplicate option '{key}'")));
            }
            match key {
                "dt" => self.settings.dt = finite_literal(value)?,
                "total" => self.settings.total = finite_literal(value)?,
                "t0" => self.settings.t0 = finite_literal(value)?,
                "bound" => self.settings.bound = finite_literal(value)?,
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
                "xp" | "yp" | "zp" | "xplot" | "yplot" | "zplot" | "xp2" | "yp2" | "xp3"
                | "yp3"
                    if identifier(value) =>
                {
                    self.plot_options.insert(key.to_owned(), value.to_owned());
                }
                "xlo" | "xhi" | "ylo" | "yhi" | "xmin" | "xmax" | "ymin" | "ymax" | "zmin"
                | "zmax" | "theta" | "phi" | "nmesh" | "nplot" => {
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
                "par" | "param" => {
                    return assignments(rest, |key, value| {
                        if self.parameters.len() == MAX_PARAMETERS {
                            return Err(Error::new("parameter limit exceeded"));
                        }
                        self.parameters.push(self.unique_name(key)?);
                        self.parameter_values.push(finite_literal(value)?);
                        Ok(())
                    })
                }
                "init" => return assignments(rest, |key, value| self.initial(key, value, line)),
                "number" => {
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
                    self.aux_names.push(self.unique_name(key.trim())?);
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
        if let Some(key) = left.strip_suffix("(0)") {
            return self.initial(key, right, line);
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
                    .map(|s| {
                        if s.trim() == "t" {
                            Ok("t".to_owned())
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
        if source.len() > MAX_SOURCE_BYTES || source.contains('\0') {
            return Err(Error::new("source exceeds 64 KiB or contains a NUL"));
        }
        let mut builder = Builder::default();
        let mut done = false;
        let mut lines = source.lines().enumerate();
        while let Some((index, first)) = lines.next() {
            let line = index + 1;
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
        let mut initial_values = vec![0.0; builder.states.len()];
        for (key, (line, value)) in builder.initials {
            let i = builder
                .states
                .iter()
                .position(|v| v == &key)
                .ok_or_else(|| {
                    Error::new(format!("initial condition for unknown state '{key}'")).at(line)
                })?;
            initial_values[i] = value;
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
        let symbols = Symbols {
            states: &builder.states,
            parameters: &builder.parameters,
            fixed: &builder.fixed_names,
            constants: &builder.constants,
            functions: &builder.signatures,
        };
        let compile_rows = |rows: &[(usize, String)]| {
            rows.iter()
                .map(|(line, text)| compile(text, &symbols, &[]).map_err(|e| e.at(*line)))
                .collect::<Result<Vec<_>, _>>()
        };
        let equations = compile_rows(&builder.rhs)?;
        let aux = compile_rows(&builder.aux)?;
        let fixed = compile_rows(&builder.fixed)?;
        let functions = builder
            .bodies
            .iter()
            .zip(&builder.signatures)
            .map(|((line, text), (_, args))| compile(text, &symbols, args).map_err(|e| e.at(*line)))
            .collect::<Result<Vec<_>, _>>()?;
        let summary =
            crate::expression::summaries(&functions).map_err(|(i, e)| e.at(builder.bodies[i].0))?;
        let cost = |program: &[Op]| crate::expression::program_summary(program, &summary);
        let mut fixed_cost = 0;
        let mut time_dependent_fixed = 0_u64;
        for (i, program) in fixed.iter().enumerate() {
            let s = cost(program);
            if s.fixed_mask >> i != 0 {
                return Err(Error::new(
                    "fixed expression depends on itself or a later fixed declaration",
                )
                .at(builder.fixed[i].0));
            }
            if s.time || s.fixed_mask & time_dependent_fixed != 0 {
                time_dependent_fixed |= 1_u64 << i;
            }
            fixed_cost += s.cost;
        }
        let instructions_per_rhs =
            fixed_cost + equations.iter().map(|p| cost(p).cost).sum::<usize>();
        let instructions_per_aux = if aux.is_empty() {
            0
        } else {
            fixed_cost + aux.iter().map(|p| cost(p).cost).sum::<usize>()
        };
        if instructions_per_rhs.max(instructions_per_aux) as u64
            > crate::simulation::MAX_INSTRUCTIONS
        {
            return Err(Error::new(
                "one compiled evaluation exceeds the expression work limit",
            ));
        }
        let uses_time = equations.iter().any(|program| {
            let summary = cost(program);
            summary.time || summary.fixed_mask & time_dependent_fixed != 0
        });
        Ok(Self {
            states: builder.states,
            parameters: builder.parameters,
            initial_values,
            parameter_values: builder.parameter_values,
            settings: builder.settings,
            plot_options: builder.plot_options,
            equations,
            instructions_per_rhs,
            instructions_per_aux,
            fixed,
            aux_names: builder.aux_names,
            aux,
            functions,
            uses_time,
        })
    }

    pub fn states(&self) -> &[String] {
        &self.states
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
        parameters: &[f64],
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
            || parameters.len() != self.parameters.len()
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
        for (i, code) in self.fixed.iter().enumerate() {
            work.fixed[i] = work
                .evaluate(code, time, state, parameters, &self.functions)
                .ok_or_else(|| {
                    Error::new(format!("nonfinite fixed expression {} at t={time}", i + 1))
                })?;
        }
        for ((target, code), name) in out.iter_mut().zip(exprs).zip(names) {
            *target = work
                .evaluate(code, time, state, parameters, &self.functions)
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
        parameters: &[f64],
        out: &mut [f64],
        work: &mut Workspace,
    ) -> Result<(), Error> {
        self.evaluate(time, state, parameters, out, work, false)
    }
    pub(crate) fn evaluate_aux(
        &self,
        time: f64,
        state: &[f64],
        parameters: &[f64],
        out: &mut [f64],
        work: &mut Workspace,
    ) -> Result<(), Error> {
        self.evaluate(time, state, parameters, out, work, true)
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
    /// Recognized plot metadata, preserved separately from numerical options.
    pub fn plot_options(&self) -> &BTreeMap<String, String> {
        &self.plot_options
    }
}
