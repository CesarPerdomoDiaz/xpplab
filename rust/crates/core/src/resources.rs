//! Logical resource names are supplied by the embedding caller. No ambient I/O in core.
use crate::expression::{compile, program_summary, Op, Summary, Symbols, Workspace};
use crate::{source_fingerprint, Error, Model, MAX_SOURCE_BYTES};
use std::collections::{BTreeMap, BTreeSet};
use std::sync::Arc;

impl Model {
    /// Changing a parameter may require new numerical samples for a formula table.
    pub fn refreshes_parameter_tables(&self) -> bool {
        self.auto_evaluate_tables && self.tables.iter().any(|t| t.parameter_dependent())
    }
}

const MAX_FILES: usize = 32;
const MAX_BUNDLE: usize = 512 * 1024;
const MAX_POINTS: usize = 4096;

#[derive(Debug, Clone)]
pub(crate) struct Table {
    lo: f64,
    hi: f64,
    dx: f64,
    y: Arc<[f64]>,
    formula_text: Option<String>,
    formula: Option<Arc<Formula>>,
}
#[derive(Debug)]
struct Formula {
    code: Vec<Op>,
    parameters: BTreeSet<usize>,
}
impl Table {
    pub(crate) fn samples(&self) -> &[f64] {
        &self.y
    }
    pub fn sample(&self, x: f64) -> f64 {
        let last = self.y.len() - 1;
        let slot = ((x - self.lo) / self.dx).trunc();
        if slot < 0. {
            return self.y[0] + (self.y[1] - self.y[0]) * (x - self.lo) / self.dx;
        }
        if slot >= last as f64 {
            return self.y[last] + (self.y[last] - self.y[last - 1]) * (x - self.hi) / self.dx;
        }
        let i = slot as usize;
        self.y[i] + (self.y[i + 1] - self.y[i]) * (x - (self.lo + i as f64 * self.dx)) / self.dx
    }
    fn grid(n: &str, lo: &str, hi: &str) -> Result<(usize, f64, f64, f64), Error> {
        let n = n
            .parse::<usize>()
            .ok()
            .filter(|n| (2..=MAX_POINTS).contains(n))
            .ok_or_else(|| Error::new("table needs 2 to 4096 uniformly spaced samples"))?;
        let (lo, hi) = (crate::finite_literal(lo)?, crate::finite_literal(hi)?);
        let dx = (hi - lo) / (n - 1) as f64;
        if !dx.is_finite() || dx <= 0. {
            return Err(Error::new("invalid table grid"));
        }
        Ok((n, lo, hi, dx))
    }
    fn file(content: &str) -> Result<Self, Error> {
        let lines: Vec<_> = content.lines().map(str::trim).collect();
        if lines.len() < 3 {
            return Err(Error::new("truncated uniform table header"));
        }
        let (n, lo, hi, dx) = Self::grid(lines[0], lines[1], lines[2])?;
        if lines.len() != n + 3 {
            return Err(Error::new("table sample count differs from header"));
        }
        let y = lines[3..]
            .iter()
            .map(|s| crate::finite_literal(s))
            .collect::<Result<_, _>>()?;
        Ok(Self {
            lo,
            hi,
            dx,
            y,
            formula_text: None,
            formula: None,
        })
    }
    fn formula(spec: &str) -> Result<Self, Error> {
        let mut tokens = spec.split_whitespace();
        let err = || Error::new("expected table name % count lower upper formula");
        let (n, lo, hi, dx) = Self::grid(
            tokens.next().ok_or_else(err)?,
            tokens.next().ok_or_else(err)?,
            tokens.next().ok_or_else(err)?,
        )?;
        let text = tokens.collect::<Vec<_>>().join(" ").to_ascii_lowercase();
        Ok(Self {
            lo,
            hi,
            dx,
            y: vec![0.; n].into(),
            formula_text: Some(text),
            formula: None,
        })
    }

    pub(crate) fn bind(
        &mut self,
        symbols: &Symbols,
        functions: &[Vec<Op>],
        summary: &[Summary],
        parameters: &[f64],
    ) -> Result<(), Error> {
        let Some(text) = self.formula_text.take() else {
            return Ok(());
        };
        let code = compile(&text, symbols, &[])?;
        if self
            .y
            .len()
            .saturating_mul(program_summary(&code, summary).cost)
            > 1_000_000
        {
            return Err(Error::new("formula table exceeds evaluation budget"));
        }
        let mut deps = BTreeSet::new();
        let mut visited = BTreeSet::new();
        let mut pending = vec![code.as_slice()];
        while let Some(program) = pending.pop() {
            for op in program {
                match *op {
                    Op::Parameter(i) => {deps.insert(i);}
                    Op::Call(i,_) if visited.insert(i) => {pending.push(&functions[i]);}
                    Op::State(_) | Op::Fixed(_) | Op::Wiener(_) | Op::Reaction(_) |
                    Op::Delayed(_,_) | Op::Table(_) | Op::Network(_,_) => return Err(Error::new("table formulas require deterministic functions of the grid coordinate and parameters")),
                    _ => {}
                }
            }
        }
        self.formula = Some(Arc::new(Formula {
            code,
            parameters: deps,
        }));
        self.resample(parameters, functions)
    }

    pub(crate) fn parameter_dependent(&self) -> bool {
        self.formula
            .as_ref()
            .is_some_and(|f| !f.parameters.is_empty())
    }

    pub(crate) fn affected(&self, before: &[f64], after: &[f64]) -> bool {
        self.formula.as_ref().is_some_and(|f| {
            f.parameters
                .iter()
                .any(|&i| before[i].to_bits() != after[i].to_bits())
        })
    }

    pub(crate) fn resample(
        &mut self,
        parameters: &[f64],
        functions: &[Vec<Op>],
    ) -> Result<(), Error> {
        let f = self
            .formula
            .as_ref()
            .expect("only bound formulas are resampled");
        let mut work = Workspace::default();
        self.y = (0..self.y.len())
            .map(|i| {
                work.evaluate(
                    &f.code,
                    self.lo + i as f64 * self.dx,
                    &[],
                    parameters,
                    functions,
                )
                .ok_or_else(|| Error::new("nonfinite formula table sample"))
            })
            .collect::<Result<_, _>>()?;
        Ok(())
    }
}
fn valid_name(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 192
        && s.split('/').all(|c| {
            !c.is_empty()
                && c != "."
                && c != ".."
                && !c.ends_with('.')
                && c.bytes()
                    .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'.' | b'-'))
        })
}

pub(crate) fn parse_bundle(source: &str, resources: &[(String, String)]) -> Result<Model, Error> {
    let mut names = BTreeSet::new();
    if resources.len() > MAX_FILES
        || resources
            .iter()
            .map(|(n, v)| n.len() + v.len())
            .sum::<usize>()
            > MAX_BUNDLE
    {
        return Err(Error::new("resource bundle size limit exceeded"));
    }
    for (n, v) in resources {
        if !valid_name(n)
            || v.len() > MAX_SOURCE_BYTES
            || v.contains('\0')
            || !names.insert(n.to_ascii_lowercase())
        {
            return Err(Error::new(
                "invalid or duplicate logical resource name or content",
            ));
        }
    }
    parse(source, &mut |name| {
        resources
            .iter()
            .find(|(k, _)| k == name)
            .map(|(_, v)| v.clone())
            .ok_or_else(|| format!("resource '{name}' was not supplied"))
    })
}
#[derive(Default)]
struct Expansion {
    text: String,
    origins: Vec<(String, usize)>,
    tables: BTreeMap<usize, Table>,
    cache: BTreeMap<String, String>,
    dependencies: BTreeMap<String, String>,
    active: Vec<String>,
    bytes: usize,
}
impl Expansion {
    fn resource(
        &mut self,
        name: &str,
        load: &mut impl FnMut(&str) -> Result<String, String>,
    ) -> Result<String, Error> {
        if !valid_name(name) {
            return Err(Error::new("resource must use a safe relative logical name"));
        }
        if let Some(value) = self.cache.get(name) {
            return Ok(value.clone());
        }
        if self.cache.len() >= MAX_FILES {
            return Err(Error::new("resource file count limit exceeded"));
        }
        let value = load(name).map_err(Error::new)?;
        self.bytes = self.bytes.saturating_add(value.len());
        if value.len() > MAX_SOURCE_BYTES || self.bytes > MAX_BUNDLE || value.contains('\0') {
            return Err(Error::new(
                "resource byte limit exceeded or NUL in resource",
            ));
        }
        self.dependencies
            .insert(name.to_owned(), source_fingerprint(value.as_bytes()));
        self.cache.insert(name.to_owned(), value.clone());
        Ok(value)
    }
    fn add(
        &mut self,
        s: &str,
        owner: &str,
        load: &mut impl FnMut(&str) -> Result<String, String>,
    ) -> Result<(), Error> {
        if s.len() > MAX_SOURCE_BYTES || s.contains('\0') {
            return Err(Error::new("source exceeds 64 KiB or contains a NUL"));
        }
        let mut done = false;
        let mut continued = false;
        for (i, line) in s.lines().enumerate() {
            if !continued && !owner.is_empty() && matches!(line.trim_end(), "done" | "#done") {
                break;
            }
            if !done && !continued {
                if let Some(name) = line.strip_prefix("#include ") {
                    let name = name.trim();
                    if self.active.len() >= 8 || self.active.iter().any(|k| k == name) {
                        return Err(Error::new("include cycle or nesting limit exceeded").at(i + 1));
                    }
                    let value = self.resource(name, load).map_err(|e| e.at(i + 1))?;
                    self.active.push(name.to_owned());
                    self.add(&value, name, load).map_err(|mut error| {
                        error.message = format!("in {name}: {}", error.message);
                        error
                    })?;
                    self.active.pop();
                    continue;
                }
                let mut fields = line.split_whitespace();
                let first = fields.next().unwrap_or("");
                if first.eq_ignore_ascii_case("table") || first.eq_ignore_ascii_case("tabular") {
                    fields
                        .next()
                        .ok_or_else(|| Error::new("table needs a name").at(i + 1))?;
                    let specs = fields.collect::<Vec<_>>();
                    let table = match &specs[..] {
                        ["%", rest @ ..] => Table::formula(&rest.join(" ")),
                        [name] => Table::file(&self.resource(name, load).map_err(|e| e.at(i + 1))?),
                        _ => Err(Error::new("expected a uniform table file or % formula")),
                    }
                    .map_err(|e| e.at(i + 1))?;
                    if self.tables.len() >= 32 {
                        return Err(Error::new("table count limit exceeded").at(i + 1));
                    }
                    self.tables.insert(self.origins.len() + 1, table);
                }
            }
            if !continued && matches!(line.trim().to_ascii_lowercase().as_str(), "done" | "d") {
                done = true;
            }
            continued = line.ends_with('\\');
            if self.text.len() + line.len() + 1 > MAX_SOURCE_BYTES || self.origins.len() >= 8192 {
                return Err(Error::new("expanded source limit exceeded"));
            }
            self.text.push_str(line);
            self.text.push('\n');
            self.origins.push((owner.to_owned(), i + 1));
        }
        Ok(())
    }
}
pub(crate) fn parse(
    source: &str,
    load: &mut impl FnMut(&str) -> Result<String, String>,
) -> Result<Model, Error> {
    if !source.lines().any(|line| {
        line.starts_with("#include ")
            || line.split_whitespace().next().is_some_and(|s| {
                s.eq_ignore_ascii_case("table") || s.eq_ignore_ascii_case("tabular")
            })
    }) {
        return Model::parse_expanded(source, source, BTreeMap::new(), BTreeMap::new());
    }
    let mut expansion = Expansion::default();
    expansion.add(source, "", load)?;
    Model::parse_expanded(&expansion.text, source, expansion.tables, expansion.dependencies).map_err(
        |mut error| {
            if let Some((origin, line)) = error.line.and_then(|n| expansion.origins.get(n - 1)) {
                error.line = Some(*line);
                if !origin.is_empty() {
                    error.message = format!("in {origin}: {}", error.message);
                }
            }
            error
        },
    )
}
