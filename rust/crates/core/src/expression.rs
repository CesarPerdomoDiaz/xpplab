//! Compile into postfix instructions once. Names resolve to indices in the model schema.
//! Precedence and division by zero follow XPPAUT's parserslow2.c.

pub(crate) mod compiled;
mod smooth;
use crate::{finite_literal, Error};
use smooth::Smooth;

const MAX_TOKENS: usize = 192;
const MAX_DEPTH: usize = 32;

#[derive(Debug, Clone, Copy)]
pub(crate) enum Op {
    Literal(f64),
    Time,
    State(usize),
    Parameter(usize),
    Fixed(usize),
    Argument(usize),
    Algebraic(usize),
    Wiener(usize),
    Reaction(usize),
    Table(usize),
    Network(usize, usize),
    Endpoint(usize),
    Delayed(usize, Lag),
    Call(usize, usize),
    JumpIfZero(usize),
    Jump(usize),
    Smooth(Smooth),
    Unary(fn(f64) -> f64),
    Binary(fn(f64, f64) -> f64),
    Add,
    Subtract,
    Multiply,
    Divide,
    Power,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub(crate) enum Lag {
    Literal(f64),
    Parameter(usize),
}

fn function(name: &str) -> Option<Op> {
    Some(match name {
        "sin" => Op::Smooth(Smooth::Sin),
        "cos" => Op::Smooth(Smooth::Cos),
        "tan" => Op::Smooth(Smooth::Tan),
        "asin" => Op::Smooth(Smooth::Asin),
        "acos" => Op::Smooth(Smooth::Acos),
        "atan" => Op::Smooth(Smooth::Atan),
        "sinh" => Op::Smooth(Smooth::Sinh),
        "cosh" => Op::Smooth(Smooth::Cosh),
        "tanh" => Op::Smooth(Smooth::Tanh),
        "exp" => Op::Smooth(Smooth::Exp),
        "ln" | "log" => Op::Smooth(Smooth::Ln),
        "log10" => Op::Smooth(Smooth::Log10),
        "sqrt" => Op::Smooth(Smooth::Sqrt),
        "abs" => Op::Unary(f64::abs),
        "flr" => Op::Unary(f64::floor),
        "heav" => Op::Unary(|x| if x < 0.0 { 0.0 } else { 1.0 }),
        "sign" => Op::Unary(|x| if x == 0.0 { 0.0 } else { x.signum() }),
        "atan2" => Op::Binary(f64::atan2),
        "mod" => Op::Binary(|x, y| {
            let r = x % y;
            if r < 0. {
                r + y
            } else {
                r
            }
        }),
        "min" => Op::Binary(|x, y| if x < y { x } else { y }),
        "max" => Op::Binary(|x, y| if x > y { x } else { y }),
        _ => return None,
    })
}

pub(crate) fn reserved(name: &str) -> bool {
    function(name).is_some()
        || matches!(
            name,
            "t" | "pi"
                | "start"
                | "end"
                | "mod"
                | "delay"
                | "ran"
                | "if"
                | "then"
                | "else"
                | "not"
                | "normal"
                | "besselj"
                | "bessely"
                | "nxxqq"
                | "erf"
                | "erfc"
                | "sum"
                | "of"
                | "shift"
                | "del_shft"
                | "hom_bcs"
                | "ishift"
                | "poisson"
                | "set"
                | "besseli"
                | "lgamma"
                | "besselis"
                | "mouse_x"
                | "mouse_y"
                | "mouse_vx"
                | "mouse_vy"
        )
        || name
            .strip_prefix("arg")
            .is_some_and(|suffix| suffix.parse::<u8>().is_ok_and(|n| (1..=20).contains(&n)))
}

#[derive(Debug, Clone, Copy, PartialEq)]
enum Token<'a> {
    Primed(&'a str),
    Number(f64),
    Name(&'a str),
    Symbol(u8),
}

const LE: u8 = 128;
const GE: u8 = 129;
const EQ: u8 = 130;
const NE: u8 = 131;

pub(crate) struct Symbols<'a> {
    pub states: &'a [String],
    pub parameters: &'a [String],
    pub fixed: &'a [String],
    pub constants: &'a std::collections::BTreeMap<String, f64>,
    pub functions: &'a [(String, Vec<String>)],
    pub algebraic: &'a [String],
    pub wiener: &'a [String],
    pub reaction: Option<(&'a str, usize)>,
    pub tables: &'a [String],
    pub networks: &'a [(String, usize, usize)],
}

fn tokenize(text: &str) -> Result<Vec<Token<'_>>, Error> {
    let bytes = text.as_bytes();
    let mut tokens = Vec::new();
    let mut i = 0;
    while i < bytes.len() {
        let start = i;
        let c = bytes[i];
        i += 1;
        let token = match c {
            b' ' | b'\t' => continue,
            b'a'..=b'z' => {
                while bytes
                    .get(i)
                    .is_some_and(|c| c.is_ascii_alphanumeric() || *c == b'_')
                {
                    i += 1;
                }
                if bytes.get(i) == Some(&b'\'') {
                    let name = &text[start..i];
                    i += 1;
                    Token::Primed(name)
                } else {
                    Token::Name(&text[start..i])
                }
            }
            b'0'..=b'9' | b'.' => {
                while bytes
                    .get(i)
                    .is_some_and(|c| c.is_ascii_digit() || *c == b'.')
                {
                    i += 1;
                }
                if bytes.get(i) == Some(&b'e') {
                    i += 1;
                    if matches!(bytes.get(i), Some(b'+' | b'-')) {
                        i += 1;
                    }
                    while bytes.get(i).is_some_and(u8::is_ascii_digit) {
                        i += 1;
                    }
                }
                Token::Number(finite_literal(&text[start..i])?)
            }
            b'*' if bytes.get(i) == Some(&b'*') => {
                i += 1;
                Token::Symbol(b'^')
            }
            b'<' | b'>' | b'=' | b'!' if bytes.get(i) == Some(&b'=') => {
                i += 1;
                Token::Symbol(match c {
                    b'<' => LE,
                    b'>' => GE,
                    b'=' => EQ,
                    _ => NE,
                })
            }
            b'+' | b'-' | b'*' | b'/' | b'^' | b'(' | b')' | b',' | b'<' | b'>' | b'&' | b'|' => {
                Token::Symbol(c)
            }
            _ => return Err(Error::new("unsupported character in expression")),
        };
        if tokens.len() == MAX_TOKENS {
            return Err(Error::new("expression token limit exceeded"));
        }
        tokens.push(token);
    }
    Ok(tokens)
}

struct Compiler<'a> {
    endpoints: bool,
    symbols: &'a Symbols<'a>,
    arguments: &'a [String],
    tokens: &'a [Token<'a>],
    position: usize,
    program: Vec<Op>,
    index: Option<i32>,
}

impl Compiler<'_> {
    fn static_integer(&mut self, depth: usize) -> Result<i32, Error> {
        let start = self.program.len();
        self.expression(0, depth + 1, true)?;
        let code = self.program.split_off(start);
        if code.iter().any(|op| {
            !matches!(
                op,
                Op::Literal(_)
                    | Op::Add
                    | Op::Subtract
                    | Op::Multiply
                    | Op::Divide
                    | Op::Power
                    | Op::Smooth(_)
                    | Op::Unary(_)
                    | Op::Binary(_)
            )
        }) {
            return Err(Error::new("index must be constant at model compilation"));
        }
        let v = Workspace::default()
            .evaluate(&code, 0., &[], &[], &[])
            .ok_or_else(|| Error::new("nonfinite index"))?;
        if v.fract() != 0. || v.abs() > 65535. {
            return Err(Error::new("index must be a bounded integer"));
        }
        Ok(v as i32)
    }

    fn sum(&mut self, depth: usize) -> Result<(), Error> {
        if self.index.is_some() {
            return Err(Error::new("nested sums are not qualified"));
        }
        self.expect(b'(')?;
        let lo = self.static_integer(depth)?;
        self.expect(b',')?;
        let hi = self.static_integer(depth)?;
        self.expect(b')')?;
        if hi < lo || hi - lo >= 512 {
            return Err(Error::new(
                "sum requires an ordered range of at most 512 terms",
            ));
        }
        if self.tokens.get(self.position) != Some(&Token::Name("of")) {
            return Err(Error::new("sum requires of(expression)"));
        }
        self.position += 1;
        self.expect(b'(')?;
        let start = self.position;
        self.program.push(Op::Literal(0.));
        for i in lo..=hi {
            self.index = Some(i);
            self.position = start;
            self.expression(0, depth + 1, true)?;
            self.program.push(Op::Add);
            if self.program.len() > 32768 {
                return Err(Error::new("expanded expression work limit exceeded"));
            }
        }
        self.index = None;
        self.expect(b')')
    }
    fn expect(&mut self, symbol: u8) -> Result<(), Error> {
        if self.tokens.get(self.position) != Some(&Token::Symbol(symbol)) {
            return Err(Error::new(format!("expected '{}'", char::from(symbol))));
        }
        self.position += 1;
        Ok(())
    }

    fn expression(&mut self, minimum: u8, depth: usize, allow_negate: bool) -> Result<(), Error> {
        if depth > MAX_DEPTH {
            return Err(Error::new("expression nesting limit exceeded"));
        }
        let token = self.tokens.get(self.position).copied();
        self.position += 1;
        match token {
            Some(Token::Symbol(b'-')) if allow_negate => {
                self.expression(7, depth + 1, false)?;
                self.program.push(Op::Smooth(Smooth::Neg));
            }
            Some(Token::Symbol(b'(')) => {
                self.expression(0, depth + 1, true)?;
                self.expect(b')')?;
            }
            Some(Token::Number(value)) => self.program.push(Op::Literal(value)),
            Some(Token::Primed("i")) if self.index.is_some() => {
                self.program.push(Op::Literal(self.index.unwrap() as f64))
            }
            Some(Token::Primed(name)) if self.endpoints => {
                let i = if name == "t" {
                    self.symbols.states.len()
                } else {
                    self.symbols.states.iter().position(|v|v==name)
                        .ok_or_else(||Error::new("only a differential state or time may be primed in a boundary condition"))?
                };
                self.program.push(Op::Endpoint(i));
            }
            Some(Token::Primed(_)) => {
                return Err(Error::new(
                    "primed variables require a boundary condition, or i' in a sum",
                ))
            }
            Some(Token::Name(name)) => {
                if name == "sum" {
                    self.sum(depth)?;
                } else if name == "if" {
                    self.expect(b'(')?;
                    self.expression(0, depth + 1, true)?;
                    self.expect(b')')?;
                    let cond = self.program.len();
                    self.program.push(Op::JumpIfZero(0));
                    self.clause("then", depth)?;
                    let end = self.program.len();
                    self.program.push(Op::Jump(0));
                    self.program[cond] = Op::JumpIfZero(self.program.len());
                    self.clause("else", depth)?;
                    self.program[end] = Op::Jump(self.program.len());
                } else {
                    let op = if let Some(i) = self.arguments.iter().position(|v| v == name) {
                        Op::Argument(i)
                    } else if let Some(i) = self.symbols.tables.iter().position(|v| v == name) {
                        self.expect(b'(')?;
                        self.expression(0, depth + 1, true)?;
                        self.expect(b')')?;
                        Op::Table(i)
                    } else if name == "shift" {
                        self.expect(b'(')?;
                        let Some(Token::Name(base)) = self.tokens.get(self.position).copied()
                        else {
                            return Err(Error::new("shift requires a named base"));
                        };
                        self.position += 1;
                        self.expect(b',')?;
                        let offset = self.static_integer(depth)?;
                        self.expect(b')')?;
                        let slot = |names: &[String]| {
                            names
                                .iter()
                                .position(|v| v == base)
                                .and_then(|i| i.checked_add_signed(offset as isize))
                                .filter(|&i| i < names.len())
                        };
                        if let Some(i) = slot(self.symbols.states) {
                            Op::State(i)
                        } else if let Some(i) = slot(self.symbols.fixed) {
                            Op::Fixed(i)
                        } else {
                            return Err(Error::new(
                                "shift crosses a declaration group or uses an unknown base",
                            ));
                        }
                    } else if name == "delay" {
                        self.expect(b'(')?;
                        let Some(Token::Name(slot)) = self.tokens.get(self.position) else {
                            return Err(Error::new("delay requires a declared state"));
                        };
                        if self.arguments.iter().any(|v| v == slot) {
                            return Err(Error::new("delay target cannot be a function argument"));
                        }
                        let i = self
                            .symbols
                            .states
                            .iter()
                            .position(|v| v == slot)
                            .ok_or_else(|| Error::new("delay requires a declared state"))?;
                        self.position += 1;
                        self.expect(b',')?;
                        let lag = match self.tokens.get(self.position) {
                            Some(Token::Number(n)) if *n > 0. => Lag::Literal(*n),
                            Some(Token::Name(s)) => Lag::Parameter(
                                self.symbols
                                    .parameters
                                    .iter()
                                    .position(|p| p == s)
                                    .ok_or_else(|| {
                                        Error::new(
                                            "delay requires a constant positive lag or parameter",
                                        )
                                    })?,
                            ),
                            _ => {
                                return Err(Error::new(
                                    "delay requires a constant positive lag or parameter",
                                ))
                            }
                        };
                        self.position += 1;
                        self.expect(b')')?;
                        Op::Delayed(i, lag)
                    } else if let Some(&(_, offset, n)) =
                        self.symbols.networks.iter().find(|(s, _, _)| s == name)
                    {
                        self.expect(b'(')?;
                        self.expression(0, depth + 1, true)?;
                        self.expect(b')')?;
                        Op::Network(offset, n)
                    } else if let Some(i) = self.symbols.algebraic.iter().position(|v| v == name) {
                        Op::Algebraic(i)
                    } else if let Some(i) = self.symbols.wiener.iter().position(|v| v == name) {
                        Op::Wiener(i)
                    } else if let Some((_, count)) =
                        self.symbols.reaction.filter(|(n, _)| *n == name)
                    {
                        self.expect(b'(')?;
                        let Some(Token::Number(i)) = self.tokens.get(self.position).copied() else {
                            return Err(Error::new(
                                "Gillespie output requires a literal channel index",
                            ));
                        };
                        if i.fract() != 0. || i < 0. || i > count as f64 {
                            return Err(Error::new(
                                "Gillespie output index outside declared channels",
                            ));
                        }
                        self.position += 1;
                        self.expect(b')')?;
                        Op::Reaction(i as usize)
                    } else if let Some(op) = function(name) {
                        self.expect(b'(')?;
                        self.expression(0, depth + 1, true)?;
                        if matches!(op, Op::Binary(_)) {
                            self.expect(b',')?;
                            self.expression(0, depth + 1, true)?;
                        }
                        self.expect(b')')?;
                        op
                    } else if name == "pi" {
                        Op::Literal(std::f64::consts::PI)
                    } else if name == "t" {
                        Op::Time
                    } else if let Some(i) = self.symbols.states.iter().position(|v| v == name) {
                        Op::State(i)
                    } else if let Some(i) = self.symbols.parameters.iter().position(|v| v == name) {
                        Op::Parameter(i)
                    } else if let Some(i) = self.symbols.fixed.iter().position(|v| v == name) {
                        Op::Fixed(i)
                    } else if let Some(&v) = self.symbols.constants.get(name) {
                        Op::Literal(v)
                    } else if let Some(i) =
                        self.symbols.functions.iter().position(|(v, _)| v == name)
                    {
                        let argc = self.symbols.functions[i].1.len();
                        self.expect(b'(')?;
                        for j in 0..argc {
                            if j > 0 {
                                self.expect(b',')?;
                            }
                            self.expression(0, depth + 1, true)?;
                        }
                        self.expect(b')')?;
                        Op::Call(i, argc)
                    } else {
                        return Err(Error::new(format!(
                            "unknown or unsupported symbol '{name}'"
                        )));
                    };
                    self.program.push(op);
                }
            }
            _ => {
                return Err(Error::new(
                    "expected a value, function or parenthesized expression",
                ))
            }
        }
        while let Some(&Token::Symbol(c)) = self.tokens.get(self.position) {
            let (priority, op) = match c {
                b'+' => (4, Op::Add),
                b'-' => (4, Op::Subtract),
                b'*' => (6, Op::Multiply),
                b'/' => (6, Op::Divide),
                b'^' => (7, Op::Power),
                b'<' => (7, Op::Binary(|x, y| u8::from(x < y) as f64)),
                b'>' => (7, Op::Binary(|x, y| u8::from(x > y) as f64)),
                LE => (7, Op::Binary(|x, y| u8::from(x <= y) as f64)),
                GE => (7, Op::Binary(|x, y| u8::from(x >= y) as f64)),
                EQ => (7, Op::Binary(|x, y| u8::from(x == y) as f64)),
                NE => (7, Op::Binary(|x, y| u8::from(x != y) as f64)),
                b'&' => (6, Op::Binary(|x, y| u8::from(x != 0. && y != 0.) as f64)),
                b'|' => (4, Op::Binary(|x, y| u8::from(x != 0. || y != 0.) as f64)),
                _ => break,
            };
            if priority < minimum {
                break;
            }
            self.position += 1;
            // Equal priorities associate left, including chained powers.
            self.expression(priority + 1, depth + 1, false)?;
            self.program.push(op);
        }
        Ok(())
    }

    fn clause(&mut self, word: &str, depth: usize) -> Result<(), Error> {
        if self.tokens.get(self.position) != Some(&Token::Name(word)) {
            return Err(Error::new(format!("expected {word}")));
        }
        self.position += 1;
        self.expect(b'(')?;
        self.expression(0, depth + 1, true)?;
        self.expect(b')')
    }
}

pub(crate) fn compile(
    text: &str,
    symbols: &Symbols<'_>,
    arguments: &[String],
) -> Result<Vec<Op>, Error> {
    compile_program(
        text,
        symbols,
        arguments,
        false,
        &mut Cancellation::default(),
    )
}

/// Remember cancellation during compilation without changing the instructions
/// produced by constant folding or the work charged by either evaluator.
pub(crate) fn compile_tracked(
    text: &str,
    symbols: &Symbols<'_>,
    arguments: &[String],
    cancelled: &mut Cancellation,
) -> Result<Vec<Op>, Error> {
    compile_program(text, symbols, arguments, false, cancelled)
}
pub(crate) fn compile_boundary(text: &str, symbols: &Symbols<'_>) -> Result<Vec<Op>, Error> {
    compile_program(text, symbols, &[], true, &mut Cancellation::default())
}
fn compile_program(
    text: &str,
    symbols: &Symbols<'_>,
    arguments: &[String],
    endpoints: bool,
    cancelled: &mut Cancellation,
) -> Result<Vec<Op>, Error> {
    let tokens = tokenize(text)?;
    // Both historical neural-wave models declare 1/(1+exp(u)) as a
    // function. Recognize the complete expression, leaving all other
    // intermediate overflow and domain checks in place.
    let logistic = inverse_logistic_argument(&tokens);
    let body = logistic.unwrap_or(&tokens);
    let mut compiler = Compiler {
        endpoints,
        symbols,
        arguments,
        tokens: body,
        position: 0,
        program: Vec::new(),
        index: None,
    };
    compiler.expression(0, if logistic.is_some() { 2 } else { 0 }, true)?;
    if compiler.position != body.len() {
        return Err(Error::new("unexpected trailing tokens in expression"));
    }
    if logistic.is_some() {
        compiler.program.push(Op::Smooth(Smooth::InverseLogistic));
    }
    Ok(fold_literals(compiler.program, cancelled))
}

fn inverse_logistic_argument<'a, 's>(tokens: &'a [Token<'s>]) -> Option<&'a [Token<'s>]> {
    use Token::{Name, Number, Symbol};
    let [Number(1.0), Symbol(b'/'), Symbol(b'('), Number(1.0), Symbol(b'+'), Name("exp"), Symbol(b'('), body @ .., Symbol(b')'), Symbol(b')')] =
        tokens
    else {
        return None;
    };
    // An earlier close belongs to exp, e.g. 1/(1+exp(x)+sin(y)).
    let mut depth = 0usize;
    for token in body {
        match token {
            Symbol(b'(') => depth += 1,
            Symbol(b')') => depth = depth.checked_sub(1)?,
            _ => (),
        }
    }
    (depth == 0 && !body.is_empty()).then_some(body)
}

/// Estimate cancellation and its amplification by multiplication or
/// division. The two maxima can come from different subexpressions.
#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct Cancellation {
    magnitude: f64,
    gain: f64,
}
impl Cancellation {
    pub fn sum(&mut self, a: f64, b: f64, width: f64) {
        if a.is_sign_negative() != b.is_sign_negative() {
            self.magnitude = self.magnitude.max(a.abs().min(b.abs()) / width);
        }
    }

    // Successive products or quotients can amplify a lost addend
    // even when no individual factor is large enough to flag it.
    pub fn amplify(&mut self, product: &mut f64, factor: f64) {
        *product *= factor.max(1.);
        self.gain = self.gain.max(*product);
    }

    pub fn include(&mut self, other: Self) {
        self.magnitude = self.magnitude.max(other.magnitude);
        self.gain = self.gain.max(other.gain);
    }

    pub fn scale(self, folded: Self) -> f64 {
        let magnitude = self.magnitude.max(folded.magnitude);
        if magnitude == 0. {
            0.
        } else {
            magnitude * self.gain.max(1.) * folded.gain.max(1.)
        }
    }
}

fn fold_literals(program: Vec<Op>, cancelled: &mut Cancellation) -> Vec<Op> {
    // Branch targets use instruction indices. Preserve branch programs intact.
    if program
        .iter()
        .any(|op| matches!(op, Op::Jump(_) | Op::JumpIfZero(_)))
    {
        return program;
    }
    let mut folded = Vec::with_capacity(program.len());
    let mut product = 1.;
    for op in program {
        if matches!(op, Op::Add | Op::Subtract) {
            product = 1.;
        }
        let value = match (&folded[..], op) {
            ([.., Op::Literal(x)], Op::Smooth(f)) => Some((1, f.value(*x))),
            ([.., Op::Literal(x)], Op::Unary(f)) => Some((1, f(*x))),
            ([.., Op::Literal(x), Op::Literal(y)], op) => match op {
                Op::Add => {
                    cancelled.sum(*x, *y, 1.);
                    Some((2, x + y))
                }
                Op::Subtract => {
                    cancelled.sum(*x, -*y, 1.);
                    Some((2, x - y))
                }
                Op::Multiply => {
                    cancelled.amplify(&mut product, x.abs().max(y.abs()));
                    Some((2, x * y))
                }
                Op::Divide => {
                    let denominator = if *y == 0. { 2.23e-15 } else { *y };
                    let value = x / denominator;
                    cancelled.amplify(&mut product, value.abs().max(1.) / denominator.abs());
                    Some((2, value))
                }
                Op::Power => Some((2, x.powf(*y))),
                Op::Binary(f) => Some((2, f(*x, *y))),
                _ => None,
            },
            _ => None,
        };
        if let Some((n, v)) = value.filter(|(_, v)| v.is_finite()) {
            folded.truncate(folded.len() - n);
            folded.push(Op::Literal(v));
        } else {
            folded.push(op);
        }
    }
    folded
}

pub(crate) struct Workspace {
    registers: Vec<f64>,
    pub external: Vec<f64>,
    pub algebraic_bound: Option<f64>,
    networks: Vec<f64>,
    pub fixed: [f64; crate::model::MAX_FIXED],
    stack: [f64; MAX_TOKENS],
}

#[derive(Clone, Copy, Default)]
pub(crate) struct Summary {
    pub cost: usize,
    pub fixed_mask: FixedRefs,
    pub cancelled: Cancellation,
    pub time: bool,
    pub network: bool,
    depth: usize,
}
#[derive(Clone, Copy, Default)]
pub(crate) struct FixedRefs([u64; crate::model::MAX_FIXED / 64]);
impl FixedRefs {
    pub fn contains(self, i: usize) -> bool {
        self.0[i / 64] & (1 << (i % 64)) != 0
    }
    pub fn insert(&mut self, i: usize) {
        self.0[i / 64] |= 1 << (i % 64);
    }
    fn extend(&mut self, other: Self) {
        for (v, w) in self.0.iter_mut().zip(other.0) {
            *v |= w;
        }
    }
    pub fn intersects(self, other: Self) -> bool {
        self.0.iter().zip(other.0).any(|(x, y)| x & y != 0)
    }
    pub fn from(self, i: usize) -> bool {
        self.0[i / 64] >> (i % 64) != 0 || self.0[i / 64 + 1..].iter().any(|&v| v != 0)
    }
}

pub(crate) fn program_summary(code: &[Op], functions: &[Summary]) -> Summary {
    let mut result = Summary {
        cost: code.len(),
        ..Summary::default()
    };
    for op in code {
        match *op {
            Op::Call(i, _) => {
                let child = functions[i];
                result.cost += child.cost;
                result.cancelled.include(child.cancelled);
                result.fixed_mask.extend(child.fixed_mask);
                result.time |= child.time;
                result.network |= child.network;
                result.depth = result.depth.max(child.depth + 1);
            }
            Op::Fixed(i) => result.fixed_mask.insert(i),
            Op::Time => result.time = true,
            Op::Network(_, _) => result.network = true,
            _ => {}
        }
    }
    result
}

/// Bound the fully expanded cost, including calls inside untaken branches.
/// A fixed expression cannot use a later fixed slot even indirectly through a function.
pub(crate) fn summaries(functions: &[Vec<Op>]) -> Result<Vec<Summary>, (usize, Error)> {
    tracked_summaries(functions, &[])
}

pub(crate) fn tracked_summaries(
    functions: &[Vec<Op>],
    cancelled: &[Cancellation],
) -> Result<Vec<Summary>, (usize, Error)> {
    fn visit(
        i: usize,
        code: &[Vec<Op>],
        marks: &mut [u8],
        results: &mut [Summary],
    ) -> Result<(), (usize, Error)> {
        match marks[i] {
            1 => return Err((i, Error::new("recursive user functions are unsupported"))),
            2 => return Ok(()),
            _ => {}
        }
        marks[i] = 1;
        for op in &code[i] {
            if let Op::Call(j, _) = op {
                visit(*j, code, marks, results)?;
            }
        }
        let mut s = program_summary(&code[i], results);
        s.cancelled.include(results[i].cancelled);
        if s.depth >= 8 || s.cost > 32_768 {
            return Err((
                i,
                Error::new("user function exceeds nested-call depth or work limit"),
            ));
        }
        results[i] = s;
        marks[i] = 2;
        Ok(())
    }
    let mut marks = vec![0; functions.len()];
    let mut results = vec![Summary::default(); functions.len()];
    for (summary, &loss) in results.iter_mut().zip(cancelled) {
        summary.cancelled = loss;
    }
    for i in 0..functions.len() {
        visit(i, functions, &mut marks, &mut results)?;
    }
    Ok(results)
}

impl Default for Workspace {
    fn default() -> Self {
        Self {
            registers: Vec::new(),
            external: Vec::new(),
            algebraic_bound: None,
            networks: Vec::new(),
            fixed: [0.; crate::model::MAX_FIXED],
            stack: [0.; MAX_TOKENS],
        }
    }
}

impl Workspace {
    pub(crate) fn evaluate(
        &mut self,
        program: &[Op],
        time: f64,
        state: &[f64],
        parameters: &[f64],
        functions: &[Vec<Op>],
    ) -> Option<f64> {
        self.evaluate_with_tables(program, time, state, parameters, functions, &[])
    }
    pub(crate) fn evaluate_with_tables(
        &mut self,
        program: &[Op],
        time: f64,
        state: &[f64],
        parameters: &[f64],
        functions: &[Vec<Op>],
        tables: &[crate::resources::Table],
    ) -> Option<f64> {
        Context {
            time,
            state,
            parameters,
            functions,
            fixed: &self.fixed,
            external: &self.external,
            networks: &self.networks,
            tables,
        }
        .eval(program, &[], &mut self.stack)
    }
    pub(crate) fn update_networks(
        &mut self,
        model: &crate::Model,
        time: f64,
        state: &[f64],
        bindings: crate::model::Bindings<'_>,
    ) -> Result<(), Error> {
        self.networks.resize(model.network_values, 0.);
        let context = Context {
            time,
            state,
            parameters: bindings.parameters,
            functions: &model.functions,
            fixed: &self.fixed,
            external: &self.external,
            networks: &[],
            tables: bindings.tables,
        };
        let mut output = self.networks.as_mut_slice();
        for network in &model.networks {
            let (rows, rest) = output.split_at_mut(network.n);
            network
                .evaluate(state, &self.fixed, bindings.tables, rows, |f, args| {
                    context.eval(&model.functions[f], &args, &mut self.stack)
                })
                .ok_or_else(|| Error::new(format!("nonfinite direct convolution at t={time}")))?;
            output = rest;
        }
        Ok(())
    }
}

struct Context<'a> {
    networks: &'a [f64],
    tables: &'a [crate::resources::Table],
    external: &'a [f64],
    time: f64,
    state: &'a [f64],
    parameters: &'a [f64],
    functions: &'a [Vec<Op>],
    fixed: &'a [f64],
}
impl Context<'_> {
    fn eval(&self, program: &[Op], args: &[f64], stack: &mut [f64; MAX_TOKENS]) -> Option<f64> {
        let mut len = 0;
        let mut pc = 0;
        while let Some(&op) = program.get(pc) {
            pc += 1;
            // Only compile() builds programs. Each expression pushes one value and
            // emits at most one instruction per token. Resolved indices are private.
            let result = match op {
                Op::Literal(x) => x,
                Op::Time => self.time,
                Op::State(i) => self.state[i],
                Op::Parameter(i) => self.parameters[i],
                Op::Argument(i) => args[i],
                Op::Network(offset, n) => {
                    len -= 1;
                    let index = stack[len].trunc();
                    if index < i32::MIN as f64 || index > i32::MAX as f64 {
                        return None;
                    }
                    if index < 0. || index >= n as f64 {
                        0.
                    } else {
                        *self.networks.get(offset + index as usize)?
                    }
                }
                Op::Table(i) => {
                    len -= 1;
                    self.tables.get(i)?.sample(stack[len])
                }
                Op::Algebraic(i)
                | Op::Wiener(i)
                | Op::Reaction(i)
                | Op::Delayed(i, _)
                | Op::Endpoint(i) => *self.external.get(i)?,
                Op::Fixed(i) => self.fixed[i],
                Op::Jump(i) => {
                    pc = i;
                    continue;
                }
                Op::JumpIfZero(i) => {
                    len -= 1;
                    if stack[len] == 0. {
                        pc = i;
                    }
                    continue;
                }
                Op::Call(i, argc) => {
                    len -= argc;
                    self.call(&self.functions[i], &stack[len..len + argc])?
                }
                Op::Smooth(f) => {
                    len -= 1;
                    f.value(stack[len])
                }
                Op::Unary(f) => {
                    len -= 1;
                    f(stack[len])
                }
                _ => {
                    len -= 2;
                    let (x, y) = (stack[len], stack[len + 1]);
                    match op {
                        Op::Add => x + y,
                        Op::Subtract => x - y,
                        Op::Multiply => x * y,
                        Op::Divide => x / if y == 0.0 { 2.23e-15 } else { y },
                        Op::Power => x.powf(y),
                        Op::Binary(f) => f(x, y),
                        _ => unreachable!(),
                    }
                }
            };
            if !result.is_finite() {
                return None;
            }
            stack[len] = result;
            len += 1;
        }
        Some(stack[0])
    }

    // Keep the child stack off the non-call hot path. The validated call graph
    // bounds recursion depth and expanded instruction count before execution.
    #[inline(never)]
    fn call(&self, code: &[Op], args: &[f64]) -> Option<f64> {
        self.eval(code, args, &mut [0.; MAX_TOKENS])
    }
}
