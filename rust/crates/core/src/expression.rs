//! Compile into postfix instructions once. Names resolve to indices in the model schema.
//! Precedence and division by zero follow XPPAUT's parserslow2.c.

use crate::{finite_literal, Error};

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
    Call(usize, usize),
    JumpIfZero(usize),
    Jump(usize),
    Unary(fn(f64) -> f64),
    Binary(fn(f64, f64) -> f64),
    Add,
    Subtract,
    Multiply,
    Divide,
    Power,
}

fn function(name: &str) -> Option<Op> {
    Some(match name {
        "sin" => Op::Unary(f64::sin),
        "cos" => Op::Unary(f64::cos),
        "tan" => Op::Unary(f64::tan),
        "asin" => Op::Unary(f64::asin),
        "acos" => Op::Unary(f64::acos),
        "atan" => Op::Unary(f64::atan),
        "sinh" => Op::Unary(f64::sinh),
        "cosh" => Op::Unary(f64::cosh),
        "tanh" => Op::Unary(f64::tanh),
        "exp" => Op::Unary(f64::exp),
        "ln" | "log" => Op::Unary(f64::ln),
        "log10" => Op::Unary(f64::log10),
        "sqrt" => Op::Unary(f64::sqrt),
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
                Token::Name(&text[start..i])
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
    symbols: &'a Symbols<'a>,
    arguments: &'a [String],
    tokens: &'a [Token<'a>],
    position: usize,
    program: Vec<Op>,
}

impl Compiler<'_> {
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
                self.program.push(Op::Unary(|x| -x));
            }
            Some(Token::Symbol(b'(')) => {
                self.expression(0, depth + 1, true)?;
                self.expect(b')')?;
            }
            Some(Token::Number(value)) => self.program.push(Op::Literal(value)),
            Some(Token::Name(name)) => {
                if name == "if" {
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
    let tokens = tokenize(text)?;
    let mut compiler = Compiler {
        symbols,
        arguments,
        tokens: &tokens,
        position: 0,
        program: Vec::new(),
    };
    compiler.expression(0, 0, true)?;
    if compiler.position != tokens.len() {
        return Err(Error::new("unexpected trailing tokens in expression"));
    }
    Ok(compiler.program)
}

pub(crate) struct Workspace {
    pub fixed: [f64; crate::model::MAX_FIXED],
    stack: [f64; MAX_TOKENS],
}

#[derive(Clone, Copy, Default)]
pub(crate) struct Summary {
    pub cost: usize,
    pub fixed_mask: u64,
    pub time: bool,
    depth: usize,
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
                result.fixed_mask |= child.fixed_mask;
                result.time |= child.time;
                result.depth = result.depth.max(child.depth + 1);
            }
            Op::Fixed(i) => result.fixed_mask |= 1_u64 << i,
            Op::Time => result.time = true,
            _ => {}
        }
    }
    result
}

/// Bound the fully expanded cost, including calls inside untaken branches.
/// A fixed expression cannot use a later fixed slot even indirectly through a function.
pub(crate) fn summaries(functions: &[Vec<Op>]) -> Result<Vec<Summary>, (usize, Error)> {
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
        let s = program_summary(&code[i], results);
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
    for i in 0..functions.len() {
        visit(i, functions, &mut marks, &mut results)?;
    }
    Ok(results)
}

impl Default for Workspace {
    fn default() -> Self {
        Self {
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
        Context {
            time,
            state,
            parameters,
            functions,
            fixed: &self.fixed,
        }
        .eval(program, &[], &mut self.stack)
    }
}

struct Context<'a> {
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
