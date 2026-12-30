//! Direct spatial sums from XPPAUT simplenet.c. The kernel is a vector of
//! raw table samples; its coordinate grid and normalization belong to the author.
use crate::expression::{Summary, Symbols};
use crate::resources::Table;
use crate::Error;

#[derive(Clone, Copy)]
enum Boundary {
    Even,
    Zero,
    Periodic,
}

pub(crate) struct Declaration {
    pub name: String,
    pub n: usize,
    boundary: Boundary,
    radius: usize,
    weights: String,
    post: String,
    functional: Option<(String, String)>,
    pub line: usize,
}

impl Declaration {
    pub fn parse(name: String, call: &str, line: usize) -> Result<Self, Error> {
        let parts = call
            .strip_suffix(')')
            .and_then(|s| s.split_once('('))
            .ok_or_else(|| Error::new("expected a direct convolution declaration"))?;
        let args: Vec<_> = parts.1.split(',').map(str::trim).collect();
        let (mode, n, radius, weights, post, functional) = match (parts.0, args.as_slice()) {
            ("conv", &[mode,n,r,w,p]) => (mode,n,r,w,p,None),
            ("fconv", &[mode,n,r,w,p,q,f]) => (mode,n,r,w,p,Some((q.to_owned(), f.to_owned()))),
            _ => return Err(Error::new("expected conv(boundary,n,radius,table,root) or fconv(boundary,n,radius,table,post,pre,function)")),
        };
        let boundary = match mode {
            "even" => Boundary::Even,
            "zero" | "0" => Boundary::Zero,
            "period" | "periodic" => Boundary::Periodic,
            _ => {
                return Err(Error::new(
                    "direct convolution requires even, zero or periodic boundaries",
                ))
            }
        };
        let n = n
            .parse::<usize>()
            .ok()
            .filter(|n| (2..=1024).contains(n))
            .ok_or_else(|| Error::new("convolution length must be 2..=1024"))?;
        let radius = radius
            .parse::<usize>()
            .ok()
            .filter(|r| (1..n).contains(r))
            .ok_or_else(|| {
                Error::new("convolution radius must be positive and smaller than its length")
            })?;
        Ok(Self {
            name,
            n,
            boundary,
            radius,
            weights: weights.into(),
            post: post.into(),
            functional,
            line,
        })
    }

    pub fn bind(
        &self,
        symbols: &Symbols,
        tables: &[Table],
        functions: &[Summary],
    ) -> Result<Network, Error> {
        let n = self.n;
        let root = |s: &str| {
            for (names, state) in [(symbols.states, true), (symbols.fixed, false)] {
                if let Some(start) = names.iter().position(|v| v == s) {
                    if start + n <= names.len() {
                        return Ok(if state {
                            Root::State(start)
                        } else {
                            Root::Fixed(start)
                        });
                    }
                }
            }
            Err(Error::new(format!(
                "convolution root '{s}' must span {n} contiguous states or fixed values"
            )))
        };
        let table = symbols
            .tables
            .iter()
            .position(|v| v == &self.weights)
            .ok_or_else(|| Error::new("convolution requires a declared kernel table"))?;
        let width = 2 * self.radius + 1;
        if tables[table].samples().len() < width {
            return Err(Error::new(
                "convolution kernel has fewer than 2*radius+1 samples",
            ));
        }
        let post = root(&self.post)?;
        let mut pre = post;
        let mut function = None;
        let mut per_term = 2;
        if let Some((q, f)) = &self.functional {
            pre = root(q)?;
            let i = symbols
                .functions
                .iter()
                .position(|(name, args)| name == f && args.len() == 2)
                .ok_or_else(|| {
                    Error::new("functional convolution requires a declared two-argument function")
                })?;
            if functions[i].network {
                return Err(Error::new(
                    "convolution functions cannot depend on network outputs",
                ));
            }
            function = Some(i);
            per_term += functions[i].cost;
        }
        let n_i = n as isize;
        let radius = self.radius as isize;
        // All rows use shifted windows of a single padded vector. Even reflection
        // mirrors about the endpoint sites (does not duplicate either endpoint).
        let sites = (-radius..n_i + radius)
            .map(|k| match self.boundary {
                Boundary::Zero if !(0..n_i).contains(&k) => None,
                Boundary::Even if k < 0 => Some((-k) as usize),
                Boundary::Even if k >= n_i => Some((2 * n_i - 2 - k) as usize),
                Boundary::Periodic => Some(k.rem_euclid(n_i) as usize),
                _ => Some(k as usize),
            })
            .collect();
        Ok(Network {
            n,
            width,
            table,
            post,
            pre,
            function,
            sites,
            cost: (n * width).saturating_mul(per_term),
        })
    }
}

#[derive(Debug, Clone, Copy)]
enum Root {
    State(usize),
    Fixed(usize),
}
impl Root {
    fn values<'a>(self, state: &'a [f64], fixed: &'a [f64], n: usize) -> &'a [f64] {
        match self {
            Self::State(i) => &state[i..i + n],
            Self::Fixed(i) => &fixed[i..i + n],
        }
    }
}

#[derive(Debug)]
pub(crate) struct Network {
    pub n: usize,
    width: usize,
    table: usize,
    post: Root,
    pre: Root,
    function: Option<usize>,
    sites: Vec<Option<usize>>,
    pub cost: usize,
}
impl Network {
    pub fn uses_time(&self, functions: &[Summary], fixed: crate::expression::FixedRefs) -> bool {
        [self.pre, self.post]
            .into_iter()
            .any(|root| matches!(root,Root::Fixed(i) if (i..i+self.n).any(|j|fixed.contains(j))))
            || self
                .function
                .is_some_and(|f| functions[f].time || functions[f].fixed_mask.intersects(fixed))
    }
    pub fn evaluate(
        &self,
        state: &[f64],
        fixed: &[f64],
        tables: &[Table],
        out: &mut [f64],
        mut apply: impl FnMut(usize, [f64; 2]) -> Option<f64>,
    ) -> Option<()> {
        let weights = &tables[self.table].samples()[..self.width];
        let post = self.post.values(state, fixed, self.n);
        let pre = self.pre.values(state, fixed, self.n);
        for (i, target) in out.iter_mut().enumerate() {
            let sites = &self.sites[i..i + self.width];
            let mut sum = 0.;
            for (w, site) in weights.iter().zip(sites) {
                if let Some(k) = *site {
                    let y = if let Some(function) = self.function {
                        // XPPAUT passes the presynaptic neighbor first and the
                        // local postsynaptic value second to the user function.
                        apply(function, [pre[k], post[i]])?
                    } else {
                        pre[k]
                    };
                    sum += w * y;
                }
            }
            if !sum.is_finite() {
                return None;
            }
            *target = sum;
        }
        Some(())
    }
}
