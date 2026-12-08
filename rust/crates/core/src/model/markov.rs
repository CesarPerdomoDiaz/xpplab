use crate::expression::{compile, Op, Symbols};
use crate::Error;

pub(super) struct Declaration {
    pub name: String,
    pub line: usize,
    rows: Vec<(usize, Vec<String>)>,
}

impl Declaration {
    pub fn parse<'a>(
        name: String,
        n: usize,
        line: usize,
        lines: &mut impl Iterator<Item = (usize, &'a str)>,
    ) -> Result<Self, Error> {
        let mut rows = Vec::with_capacity(n);
        for _ in 0..n {
            let (i, raw) = lines
                .next()
                .ok_or_else(|| Error::new("truncated Markov rate matrix").at(line))?;
            if raw.len() >= 250 || !raw.is_ascii() {
                return Err(
                    Error::new("Markov matrix rows require short ASCII expressions").at(i + 1),
                );
            }
            let mut s = raw.trim();
            let mut row = Vec::with_capacity(n);
            for _ in 0..n {
                let (expr, tail) = s
                    .strip_prefix('{')
                    .and_then(|v| v.split_once('}'))
                    .ok_or_else(|| Error::new("each Markov matrix entry needs braces").at(i + 1))?;
                row.push(expr.trim().to_ascii_lowercase());
                s = tail.trim_start();
            }
            if !s.is_empty() {
                return Err(Error::new("excess entries in Markov matrix row").at(i + 1));
            }
            rows.push((i + 1, row));
        }
        Ok(Self { name, line, rows })
    }

    pub fn bind(&self, symbols: &Symbols) -> Result<Chain, Error> {
        let rows = self
            .rows
            .iter()
            .map(|(line, row)| {
                row.iter()
                    .map(|s| compile(s, symbols, &[]).map_err(|e| e.at(*line)))
                    .collect::<Result<Vec<_>, _>>()
            })
            .collect::<Result<_, _>>()?;
        Ok(Chain { rows })
    }
}

#[derive(Debug)]
pub(crate) struct Chain {
    pub rows: Vec<Vec<Vec<Op>>>,
}
impl Chain {
    pub fn validate(&self, state: f64) -> Result<(), Error> {
        if state.fract() != 0. || state < 0. || state >= self.rows.len() as f64 {
            return Err(Error::new(
                "Markov state must be an integer in its declared range",
            ));
        }
        Ok(())
    }
    pub fn next(
        &self,
        old: usize,
        dt: f64,
        coin: f64,
        mut eval: impl FnMut(&[Op]) -> Option<f64>,
    ) -> Result<f64, Error> {
        let mut selected = None;
        let mut probability = 0.;
        for (i, rate) in self.rows[old].iter().enumerate() {
            if i == old {
                continue;
            }
            let r = eval(rate).filter(|x| *x >= 0.).ok_or_else(|| {
                Error::new("Markov transition rate must be finite and nonnegative")
            })?;
            probability += r * dt;
            if selected.is_none() && coin <= probability {
                selected = Some(i);
            }
        }
        if probability > 1. {
            return Err(Error::new(
                "Markov exit probability exceeds one per time step; reduce DT",
            ));
        }
        Ok(selected.unwrap_or(old) as f64)
    }
}
