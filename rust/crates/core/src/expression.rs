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
            b'+' | b'-' | b'*' | b'/' | b'^' | b'(' | b')' | b',' => Token::Symbol(c),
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
    states: &'a [String],
    parameters: &'a [String],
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
                let op = if let Some(op) = function(name) {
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
                } else if let Some(i) = self.states.iter().position(|v| v == name) {
                    Op::State(i)
                } else if let Some(i) = self.parameters.iter().position(|v| v == name) {
                    Op::Parameter(i)
                } else {
                    return Err(Error::new(format!(
                        "unknown or unsupported symbol '{name}'"
                    )));
                };
                self.program.push(op);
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
}

pub(crate) fn compile(
    text: &str,
    states: &[String],
    parameters: &[String],
) -> Result<Vec<Op>, Error> {
    let tokens = tokenize(text)?;
    let mut compiler = Compiler {
        states,
        parameters,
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

pub(crate) struct Workspace([f64; MAX_TOKENS]);

impl Default for Workspace {
    fn default() -> Self {
        Self([0.0; MAX_TOKENS])
    }
}

impl Workspace {
    pub(crate) fn evaluate(
        &mut self,
        program: &[Op],
        time: f64,
        state: &[f64],
        parameters: &[f64],
    ) -> Option<f64> {
        let stack = &mut self.0;
        let mut len = 0;
        for &op in program {
            // Only compile() builds programs. Each expression pushes one value and
            // emits at most one instruction per token. Resolved indices are private.
            let result = match op {
                Op::Literal(x) => x,
                Op::Time => time,
                Op::State(i) => state[i],
                Op::Parameter(i) => parameters[i],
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
}
