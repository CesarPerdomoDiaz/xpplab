//! Forward-mode differentiation of the compiled straight-line real expression.
//! Comparisons, jumps, sampled tables and nonsmooth operators have no derivative
//! rule here. Zero-denominator XPPAUT substitution is also explicitly refused.
use crate::{expression::Op, Dynamics, Error, Experiment, Model};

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
    model: &'a Model,
    parameters: &'a [f64],
    algebraic: &'a [f64],
    algebraic_axis: Option<usize>,
    state: &'a [f64],
    time: f64,
    direction: &'a [f64],
    fixed: Vec<Dual>,
}
impl Context<'_> {
    fn evaluate(&self, code: &[Op], args: &[Dual]) -> Result<Dual, Error> {
        let mut stack: Vec<Dual> = Vec::with_capacity(code.len());
        for &op in code {
            let result = match op {
                Op::Time => Dual::constant(self.time),
                Op::Literal(v) => Dual::constant(v),
                Op::Parameter(i) => Dual::constant(self.parameters[i]),
                Op::Algebraic(i) => Dual {
                    value: self.algebraic[i],
                    derivative: f64::from(self.algebraic_axis == Some(i)),
                    variable: self.algebraic_axis == Some(i),
                },
                Op::State(i) => Dual {
                    value: self.state[i],
                    derivative: self.direction[i],
                    variable: self.direction[i] != 0.,
                },
                Op::Fixed(i) => *self
                    .fixed
                    .get(i)
                    .ok_or_else(|| Error::new("unresolved fixed dependency"))?,
                Op::Argument(i) => args[i],
                Op::Call(i, argc) => {
                    let first = stack.len() - argc;
                    let result = self.evaluate(&self.model.functions[i], &stack[first..])?;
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
    bounded_jacobian(exp, time, state, 8)
}

pub(super) fn bounded_jacobian(
    exp: &Experiment,
    time: f64,
    state: &[f64],
    limit: usize,
) -> Result<Vec<Vec<f64>>, Error> {
    let model = exp.model();
    let n = state.len();
    if !(1..=limit).contains(&n)
        || n != model.states().len()
        || model.dynamics() != Dynamics::Ordinary
        || !time.is_finite()
        || state.iter().any(|v| !v.is_finite())
    {
        return Err(Error::new(format!(
            "AD requires a finite ordinary model state of dimension 1 through {limit}"
        )));
    }
    let mut jac = vec![vec![0.; n]; n];
    let mut direction = vec![0.; n];
    let mut product = vec![0.; n];
    for column in 0..n {
        direction[column] = 1.;
        jacobian_vector(exp, time, state, &direction, &mut product)?;
        for (row, value) in jac.iter_mut().zip(&product) {
            row[column] = *value;
        }
        direction[column] = 0.;
    }
    Ok(jac)
}

/// Apply the smooth state Jacobian in a single forward pass. Variables,
/// fixed expressions and user calls have the same ordering as in the RHS.
/// This matrix-free operation is bounded independently of dense eigensolvers.
pub fn jacobian_vector(
    exp: &Experiment,
    time: f64,
    state: &[f64],
    direction: &[f64],
    out: &mut [f64],
) -> Result<(), Error> {
    let model = exp.model();
    let n = model.states().len();
    if model.dynamics() != Dynamics::Ordinary
        || !(1..=512).contains(&n)
        || state.len() != n
        || direction.len() != n
        || out.len() != n
        || !time.is_finite()
        || state.iter().chain(direction).any(|x| !x.is_finite())
    {
        return Err(Error::new("Jacobian product requires finite ordinary states and a matching direction of dimension 1 through 512"));
    }
    let mut ctx = Context {
        model,
        parameters: exp.parameter_values(),
        algebraic: &[],
        algebraic_axis: None,
        state,
        time,
        direction,
        fixed: Vec::with_capacity(model.fixed.len()),
    };
    for code in &model.fixed {
        let val = ctx.evaluate(code, &[])?;
        ctx.fixed.push(val);
    }
    for (row, code) in model.equations.iter().enumerate() {
        out[row] = ctx
            .evaluate(code, &[])
            .map_err(|e| Error::new(format!("{} in '{}' at t={time}", e, model.states()[row])))?
            .derivative;
    }
    Ok(())
}

/// Conservative, state-independent Jacobian structure, one sorted column list
/// per RHS row. Includes dependencies of all evaluated call arguments, fixed
/// expressions and nested user functions, including algebraic cancellations.
/// Sampled tables and nonsmooth or conditional programs receive a diagnostic.
pub fn jacobian_structure(model: &Model) -> Result<Vec<Vec<usize>>, Error> {
    type Mask = [u64; 8];
    fn collect(code: &[Op], model: &Model, fixed: &[Mask], mask: &mut Mask) -> Result<(), Error> {
        for &op in code {
            match op {
                Op::State(i) => mask[i / 64] |= 1 << (i % 64),
                Op::Fixed(i) => {
                    let dependency = fixed.get(i).ok_or_else(|| Error::new("unresolved fixed dependency"))?;
                    for (word, other) in mask.iter_mut().zip(dependency) { *word |= other; }
                }
                Op::Call(i, _) => collect(&model.functions[i], model, fixed, mask)?,
                Op::Literal(_) | Op::Time | Op::Parameter(_) | Op::Argument(_) | Op::Smooth(_)
                | Op::Add | Op::Subtract | Op::Multiply | Op::Divide | Op::Power => {}
                _ => return Err(Error::new("Jacobian structure requires smooth straight-line expressions without sampled tables")),
            }
        }
        Ok(())
    }
    let n = model.states().len();
    if model.dynamics() != Dynamics::Ordinary || !(1..=512).contains(&n) {
        return Err(Error::new(
            "Jacobian structure requires 1 through 512 ordinary states",
        ));
    }
    let mut fixed = Vec::with_capacity(model.fixed.len());
    for code in &model.fixed {
        let mut mask = [0; 8];
        collect(code, model, &fixed, &mut mask)?;
        fixed.push(mask);
    }
    model
        .equations
        .iter()
        .map(|code| {
            let mut mask = [0; 8];
            collect(code, model, &fixed, &mut mask)?;
            Ok((0..n)
                .filter(|i| mask[i / 64] & (1 << (i % 64)) != 0)
                .collect())
        })
        .collect()
}

/// Local algebraic constraint Jacobian shares the ordinary smooth dual rules.
pub(crate) fn algebraic_jacobian(
    model: &Model,
    state: &[f64],
    parameters: &[f64],
    time: f64,
    algebraic: &[f64],
    constraints: &[Vec<Op>],
) -> Result<Vec<Vec<f64>>, Error> {
    let n = algebraic.len();
    let mut matrix = vec![vec![0.; n]; n];
    let direction = [0.; 16];
    for column in 0..n {
        let mut ctx = Context {
            model,
            parameters,
            algebraic,
            algebraic_axis: Some(column),
            state,
            time,
            direction: &direction[..state.len()],
            fixed: Vec::with_capacity(model.fixed.len()),
        };
        for code in &model.fixed {
            let value = ctx.evaluate(code, &[])?;
            ctx.fixed.push(value);
        }
        for (row, code) in matrix.iter_mut().zip(constraints) {
            row[column] = ctx.evaluate(code, &[])?.derivative;
        }
    }
    Ok(matrix)
}
