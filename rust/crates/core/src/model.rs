use crate::expression::{compile, reserved, Op};
use crate::{finite_literal, Error};
use std::collections::{BTreeMap, BTreeSet};

pub const MAX_SOURCE_BYTES: usize = 64 * 1024;
const MAX_STATES: usize = 64;
const MAX_PARAMETERS: usize = 128;

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Settings {
    pub dt: f64,
    /// Duration, measured from t0.
    pub total: f64,
    pub t0: f64,
    pub bound: f64,
    pub maxstor: usize,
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
    pub(crate) instructions_per_rhs: usize,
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
    initials: BTreeMap<String, (usize, f64)>,
    settings: Settings,
    seen_options: BTreeSet<String>,
    plot_options: BTreeMap<String, String>,
}

impl Builder {
    fn unique_name(&self, text: &str) -> Result<String, Error> {
        let key = name(text)?;
        if self.states.contains(&key) || self.parameters.contains(&key) {
            return Err(Error::new(format!("duplicate state or parameter '{key}'")));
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
            if !self.seen_options.insert(key.to_owned()) {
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
                "meth" if value == "rungekutta" => {}
                "nout" if value == "1" => {}
                "trans" if finite_literal(value)? == 0.0 => {}
                "xp" | "yp" | "zp" if identifier(value) => {
                    self.plot_options.insert(key.to_owned(), value.to_owned());
                }
                "xlo" | "xhi" | "ylo" | "yhi" => {
                    finite_literal(value)?;
                    self.plot_options.insert(key.to_owned(), value.to_owned());
                }
                _ => return Err(Error::new(format!("unsupported option '{field}'"))),
            }
        }
        if count == 0
            || self.settings.dt <= 0.0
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
        let key = left
            .strip_suffix('\'')
            .or_else(|| left.strip_prefix('d')?.strip_suffix("/dt"))
            .ok_or_else(|| {
                Error::new("expected a differential equation; unsupported model statement")
            })?;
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
        for (index, original) in source.lines().enumerate() {
            let line = index + 1;
            let text = original.trim_matches([' ', '\t']);
            if original.len() >= 1024 || text.ends_with('\\') {
                return Err(Error::new("overlong or continued line is unsupported").at(line));
            }
            // XPPAUT only reads numerical options when @ is in column one.
            if text.starts_with('@') && !original.starts_with('@') {
                return Err(Error::new("an option line must start in column one").at(line));
            }
            if text.is_empty() {
                continue;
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
            builder
                .statement(&text, line)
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
        let equations: Vec<_> = builder
            .rhs
            .iter()
            .map(|(line, text)| {
                compile(text, &builder.states, &builder.parameters).map_err(|error| error.at(*line))
            })
            .collect::<Result<_, _>>()?;
        let instructions_per_rhs = equations.iter().map(Vec::len).sum();
        Ok(Self {
            states: builder.states,
            parameters: builder.parameters,
            initial_values,
            parameter_values: builder.parameter_values,
            settings: builder.settings,
            plot_options: builder.plot_options,
            equations,
            instructions_per_rhs,
        })
    }

    pub fn states(&self) -> &[String] {
        &self.states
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
