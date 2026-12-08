//! Forward-mode differentiation of the compiled straight-line real expression.
//! Comparisons, jumps, sampled tables and nonsmooth operators have no derivative
//! rule here. Zero-denominator XPPAUT substitution is also explicitly refused.
use crate::{expression::Op, Dynamics, Error, Experiment};

#[derive(Clone, Copy)]
struct Dual {
    value: f64,
    derivative: f64,
    variable: bool,
}
impl Dual {
    fn constant(value: f64) -> Self {
        Self {
            value,
            derivative: 0.,
            variable: false,
        }
    }
    fn power(self, y: Self) -> Result<Self, Error> {
        let x = self.value;
        let value = x.powf(y.value);
        let derivative = if x > 0. {
            value * (y.derivative * x.ln()) + y.value * x.powf(y.value - 1.) * self.derivative
        } else if y.variable || y.value.fract() != 0. || (x == 0. && y.value < 1.) {
            return Err(Error::new(
                "power derivative unresolved on nonpositive base",
            ));
        } else if x == 0. && y.value == 1. {
            self.derivative
        } else {
            y.value * x.powf(y.value - 1.) * self.derivative
        };
        Ok(Self {
            value,
            derivative,
            variable: self.variable || y.variable,
        })
    }
}
struct Context<'a> {
    exp: &'a Experiment,
    state: &'a [f64],
    time: f64,
    column: usize,
    fixed: Vec<Dual>,
}
impl Context<'_> {
    fn evaluate(&self, code: &[Op], args: &[Dual]) -> Result<Dual, Error> {
        let mut stack: Vec<Dual> = Vec::with_capacity(code.len());
        for &op in code {
            let result = match op {
                Op::Time => Dual::constant(self.time),
                Op::Literal(v) => Dual::constant(v),
                Op::Parameter(i) => Dual::constant(self.exp.parameter_values()[i]),
                Op::State(i) => Dual {
                    value: self.state[i],
                    derivative: f64::from(i == self.column),
                    variable: i == self.column,
                },
                Op::Fixed(i) => *self
                    .fixed
                    .get(i)
                    .ok_or_else(|| Error::new("unresolved fixed dependency"))?,
                Op::Argument(i) => args[i],
                Op::Call(i, argc) => {
                    let first = stack.len() - argc;
                    let result = self.evaluate(&self.exp.model().functions[i], &stack[first..])?;
                    stack.truncate(first);
                    result
                }
                Op::Smooth(f) => {
                    let x = stack.pop().unwrap();
                    let value = f.value(x.value);
                    Dual {
                        value,
                        derivative: f.derivative(x.value, value) * x.derivative,
                        variable: x.variable,
                    }
                }
                Op::Add | Op::Subtract | Op::Multiply | Op::Divide | Op::Power => {
                    let y = stack.pop().unwrap();
                    let x = stack.pop().unwrap();
                    let (value, derivative) = match op {
                        Op::Add => (x.value + y.value, x.derivative + y.derivative),
                        Op::Subtract => (x.value - y.value, x.derivative - y.derivative),
                        Op::Multiply => (
                            x.value * y.value,
                            x.derivative * y.value + x.value * y.derivative,
                        ),
                        Op::Divide => {
                            if y.value == 0. {
                                return Err(Error::new(
                                    "division derivative undefined at zero denominator",
                                ));
                            }
                            let v = x.value / y.value;
                            (v, (x.derivative - v * y.derivative) / y.value)
                        }
                        Op::Power => {
                            let v = x.power(y)?;
                            (v.value, v.derivative)
                        }
                        _ => unreachable!(),
                    };
                    Dual {
                        value,
                        derivative,
                        variable: x.variable || y.variable,
                    }
                }
                _ => {
                    return Err(Error::new(
                        "automatic differentiation requires a smooth straight-line expression",
                    ))
                }
            };
            if !result.value.is_finite() || !result.derivative.is_finite() {
                return Err(Error::new("nonfinite value or derivative"));
            }
            stack.push(result);
        }
        Ok(stack[0])
    }
}

/// Compute a local state Jacobian for up to eight smooth states. Each column
/// receives a unit perturbation in derivative space, with no numerical step size.
pub fn jacobian(exp: &Experiment, time: f64, state: &[f64]) -> Result<Vec<Vec<f64>>, Error> {
    let model = exp.model();
    let n = state.len();
    if !(1..=8).contains(&n)
        || n != model.states().len()
        || model.dynamics() != Dynamics::Ordinary
        || !time.is_finite()
        || state.iter().any(|v| !v.is_finite())
    {
        return Err(Error::new(
            "AD requires a finite ordinary model state of dimension 1 through 8",
        ));
    }
    let mut jac = vec![vec![0.; n]; n];
    for column in 0..n {
        let mut ctx = Context {
            exp,
            state,
            time,
            column,
            fixed: Vec::with_capacity(model.fixed.len()),
        };
        for code in &model.fixed {
            let val = ctx.evaluate(code, &[])?;
            ctx.fixed.push(val);
        }
        for (row, code) in model.equations.iter().enumerate() {
            jac[row][column] = ctx.evaluate(code, &[])?.derivative;
        }
    }
    Ok(jac)
}
