//! Nonsingular scalar linear Volterra equations of the second kind. The
//! two endpoint half-weights follow XPPAUT volterra2.c with exponent mu=0.
use crate::expression::{
    compile, compile_boundary, program_summary, Op, Summary, Symbols, Workspace,
};
use crate::{Error, Experiment, Settings};
use std::sync::atomic::{AtomicBool, Ordering};

pub(super) struct Declaration {
    kernel: String,
    convolution: bool,
    sign: f64,
    pub line: usize,
}

impl Declaration {
    /// Accept an additive final regular integral of the unknown. Reject mixed
    /// and nonlinear equations before compiling any piece as an ordinary RHS.
    pub fn parse(name: &str, rhs: &str, line: usize) -> Result<(Self, String), Error> {
        let err = || {
            Error::new("Volterra requires a scalar forcing plus or minus one regular linear int{kernel*state} or int{kernel#state}")
        };
        let (prefix, body) = rhs.split_once("int{").ok_or_else(err)?;
        let body = body.strip_suffix('}').ok_or_else(err)?.trim();
        if body.contains(['{', '}']) {
            return Err(err());
        }
        let (left, sign) = match prefix.trim_end() {
            "" => ("0", 1.),
            "-" => ("0", -1.),
            s if s.ends_with('+') => (s[..s.len() - 1].trim_end(), 1.),
            s if s.ends_with('-') => (s[..s.len() - 1].trim_end(), -1.),
            _ => return Err(err()),
        };
        let (kernel, convolution) = if let Some((k, y)) = body.split_once('#') {
            if y.trim() != name {
                return Err(err());
            }
            (k.trim(), true)
        } else if body == name {
            ("1", false)
        } else {
            // Only a product at the outermost expression level has the
            // factorization K(t,s)*u(s). A sum such as 1+t*u is affine.
            let mut depth = 0isize;
            let mut factors = Vec::new();
            for (i, b) in body.bytes().enumerate() {
                match b {
                    b'(' => depth += 1,
                    b')' => depth -= 1,
                    b'*' if depth == 0 => factors.push(i),
                    b'+' | b'-'
                        if depth == 0
                            && i > 0
                            && !matches!(body.as_bytes()[i - 1], b'e' | b'E') =>
                    {
                        return Err(err())
                    }
                    _ => {}
                }
                if depth < 0 {
                    return Err(err());
                }
            }
            if depth != 0 {
                return Err(err());
            }
            let end = *factors.last().ok_or_else(err)?;
            let first = factors[0];
            if body[end + 1..].trim() == name {
                (body[..end].trim(), false)
            } else if body[..first].trim() == name {
                (body[first + 1..].trim(), false)
            } else {
                return Err(err());
            }
        };
        Ok((
            Self {
                kernel: kernel.into(),
                convolution,
                sign,
                line,
            },
            left.into(),
        ))
    }

    pub fn bind(
        &self,
        symbols: &Symbols,
        forcing: &[Op],
        functions: &[Vec<Op>],
        summaries: &[Summary],
    ) -> Result<Kernel, Error> {
        let code = if self.convolution {
            compile(&self.kernel, symbols, &[])?
        } else {
            compile_boundary(&self.kernel, symbols)?
        };
        let mut visited = vec![false; functions.len()];
        let mut pending = vec![code.as_slice(), forcing];
        while let Some(p) = pending.pop() {
            for op in p {
                match *op{
                    Op::Call(i,_) if !visited[i]=>{visited[i]=true;pending.push(&functions[i]);}
                    Op::State(_)|Op::Fixed(_)|Op::Network(_,_)|Op::Wiener(_)|Op::Delayed(_,_)|Op::Reaction(_)|Op::Endpoint(0)=>
                        return Err(Error::new("scalar Volterra forcing and kernel may depend only on time coordinates, parameters and their functions")),
                    _=>{}
                }
            }
        }
        Ok(Kernel {
            work: program_summary(&code, summaries).cost,
            code,
            convolution: self.convolution,
            sign: self.sign,
        })
    }
}

#[derive(Debug)]
pub(crate) struct Kernel {
    code: Vec<Op>,
    convolution: bool,
    sign: f64,
    work: usize,
}
impl Kernel {
    pub fn lag_dt(&self, dt: f64) -> Option<f64> {
        self.convolution.then_some(dt)
    }
    pub fn history_work(&self, steps: usize) -> Result<u64, Error> {
        // XPPAUT's default circular memory holds 4000 time levels. This
        // implementation retains the entire interval, without history loss.
        if steps > 3999 {
            return Err(Error::new(
                "Volterra needs its full history; at most 3999 forward intervals are supported",
            ));
        }
        let n = steps as u64;
        let terms = n * (n + 3) / 2;
        let evaluations = if self.convolution { n + 1 } else { terms };
        Ok(terms * 3 + evaluations * self.work as u64)
    }
}

pub(crate) struct History {
    values: Vec<f64>,
    lags: Vec<f64>,
}
impl History {
    pub fn new(steps: usize) -> Self {
        Self {
            values: Vec::with_capacity(steps + 1),
            lags: Vec::new(),
        }
    }
    pub fn step(
        &mut self,
        exp: &Experiment,
        s: Settings,
        time: f64,
        cancel: &AtomicBool,
        work: &mut Workspace,
    ) -> Result<f64, Error> {
        let model = exp.model();
        let kernel = model.volterra.as_ref().unwrap();
        let bindings = exp.bindings();
        let err = || Error::new("nonfinite Volterra forcing or kernel");
        let forcing = |t, w: &mut Workspace| {
            model
                .scalar(&model.equations[0], t, &[], bindings, w)
                .ok_or_else(err)
        };
        // C stores the user IC in row zero, then starts its integration memory
        // from the equation at t0 with all integral values zero.
        if self.values.is_empty() {
            self.values.push(forcing(s.t0, work)?);
        }
        let n = self.values.len();
        let t = s.dt * n as f64;
        work.external.resize(2, 0.);
        let evaluate = |t, tp, bindings, w: &mut Workspace| {
            w.external[1] = tp;
            model
                .scalar(&kernel.code, t, &[], bindings, w)
                .ok_or_else(err)
        };
        if kernel.convolution {
            while self.lags.len() <= n {
                // alloc_kernels() samples the lag table when loading the
                // source. XPPE run-time DT and parameter setters do not
                // regenerate it. Both its grid and parameter snapshot
                // therefore come from the compiled model.
                let lag = self.lags.len() as f64 * model.settings().dt;
                let source = super::Bindings {
                    parameters: model.parameter_values(),
                    tables: &model.tables,
                };
                self.lags.push(evaluate(lag, 0., source, work)?);
            }
        }
        let mut sum = 0.;
        let mut tp = 0.;
        for (j, &y) in self.values.iter().enumerate() {
            if j % 128 == 0 && cancel.load(Ordering::Relaxed) {
                return Err(Error::new("Volterra history evaluation cancelled"));
            }
            let k = if kernel.convolution {
                self.lags[n - j]
            } else {
                evaluate(t, tp, bindings, work)?
            };
            let weight = if j == 0 { s.dt * 0.5 } else { s.dt };
            sum += weight * y * k;
            tp += s.dt;
        }
        let k = if kernel.convolution {
            self.lags[0]
        } else {
            evaluate(time, time, bindings, work)?
        };
        let diagonal = 1. - kernel.sign * s.dt * 0.5 * k;
        if !diagonal.is_finite()
            || diagonal.abs() <= 64. * f64::EPSILON * (1. + (s.dt * 0.5 * k).abs())
        {
            return Err(Error::new(
                "singular implicit Volterra endpoint coefficient",
            ));
        }
        let next = (forcing(time, work)? + kernel.sign * sum) / diagonal;
        if !next.is_finite() {
            return Err(err());
        }
        self.values.push(next);
        Ok(next)
    }
}
