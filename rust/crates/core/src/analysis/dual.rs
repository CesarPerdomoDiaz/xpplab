//! Forward-mode differentiation of the compiled straight-line real expression.
//! Comparisons, jumps, sampled tables and nonsmooth operators have no derivative
//! rule here. Zero-denominator XPPAUT substitution is also explicitly refused.
use crate::{expression::Op, Dynamics, Error, Experiment, Model};

enum Rounding {
    StartRow,
    ValueSum(f64, f64),
    DerivativeSum(f64, f64),
    Gain(f64),
}
use Rounding::{DerivativeSum, Gain, ValueSum};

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
    fn power(self, y: Self, observe: &mut impl FnMut(Rounding)) -> Result<Self, Error> {
        let x = self.value;
        let value = x.powf(y.value);
        let derivative = if x > 0. {
            let a = value * (y.derivative * x.ln());
            let b = y.value * x.powf(y.value - 1.) * self.derivative;
            observe(DerivativeSum(a, b));
            a + b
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
    fixed: &'a mut Vec<Dual>,
}
impl Context<'_> {
    // Arguments remain below the callee's frame on the same value stack.
    // Store their offset so stack growth cannot invalidate the caller.
    fn evaluate(
        &self,
        code: &[Op],
        args: usize,
        stack: &mut Vec<Dual>,
        observe: &mut impl FnMut(Rounding),
    ) -> Result<Dual, Error> {
        let frame = stack.len();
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
                Op::Argument(i) => stack[args + i],
                Op::Call(i, argc) => {
                    let first = stack.len() - argc;
                    let result = self.evaluate(&self.model.functions[i], first, stack, observe)?;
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
                        Op::Add => {
                            observe(ValueSum(x.value, y.value));
                            observe(DerivativeSum(x.derivative, y.derivative));
                            (x.value + y.value, x.derivative + y.derivative)
                        }
                        Op::Subtract => {
                            observe(ValueSum(x.value, -y.value));
                            observe(DerivativeSum(x.derivative, -y.derivative));
                            (x.value - y.value, x.derivative - y.derivative)
                        }
                        Op::Multiply => {
                            observe(Gain(x.value.abs().max(y.value.abs())));
                            let (a, b) = (x.derivative * y.value, x.value * y.derivative);
                            observe(DerivativeSum(a, b));
                            (x.value * y.value, a + b)
                        }
                        Op::Divide => {
                            if y.value == 0. {
                                return Err(Error::new(
                                    "division derivative undefined at zero denominator",
                                ));
                            }
                            let v = x.value / y.value;
                            observe(Gain(v.abs().max(1.) / y.value.abs()));
                            observe(DerivativeSum(x.derivative, -v * y.derivative));
                            (v, (x.derivative - v * y.derivative) / y.value)
                        }
                        Op::Power => {
                            let v = x.power(y, observe)?;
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
        debug_assert_eq!(stack.len(), frame + 1);
        Ok(stack.pop().expect("compiled expression produces one value"))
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
    let mut jac = Jacobian::default();
    jac.fill(exp, time, state, limit)?;
    Ok(jac.matrix)
}

/// A slope swallowed by large opposing terms can fool both finite
/// differences and ordinary dual numbers. Track the scale of cancellation
/// during this check only. Other AD callers instantiate a no-op observer.
pub(super) fn equilibrium_error(
    exp: &Experiment,
    time: f64,
    state: &[f64],
    measured: &[Vec<f64>],
) -> Result<f64, Error> {
    let width = super::norm(state).max(1.);
    let mut cancelled = crate::expression::Cancellation::default();
    let n = state.len();
    let mut scratch = Scratch::default();
    let mut direction = [0.; 8];
    let mut product = [0.; 8];
    let mut spread = [0.; 8];
    let mut gain = 1.;
    let mut observe = |term| match term {
        Rounding::StartRow => gain = 1.,
        ValueSum(a, b) => {
            gain = 1.;
            cancelled.sum(a, b, width);
        }
        DerivativeSum(a, b) => cancelled.sum(a, b, 1.),
        Gain(factor) => cancelled.amplify(&mut gain, factor),
    };
    for column in 0..n {
        direction[column] = 1.;
        scratch.apply(
            exp,
            time,
            state,
            &direction[..n],
            &mut product[..n],
            &mut observe,
        )?;
        direction[column] = 0.;
        for row in 0..n {
            spread[row] += (product[row] - measured[row][column]).abs();
        }
    }
    Ok(super::norm(&spread)
        + 64. * f64::EPSILON * n as f64 * cancelled.scale(exp.model().folded_cancellation))
}

fn ignore_rounding(_: Rounding) {}

/// Reuse allocation across columns, stages and Newton iterations. Every
/// evaluation resets its direction and recomputes all numerical values.
#[derive(Default)]
pub(super) struct Jacobian {
    scratch: Scratch,
    matrix: Vec<Vec<f64>>,
    direction: Vec<f64>,
    product: Vec<f64>,
}

impl Jacobian {
    pub(super) fn evaluate(
        &mut self,
        exp: &Experiment,
        time: f64,
        state: &[f64],
    ) -> Result<&[Vec<f64>], Error> {
        self.fill(exp, time, state, 8)?;
        Ok(&self.matrix)
    }

    fn fill(
        &mut self,
        exp: &Experiment,
        time: f64,
        state: &[f64],
        limit: usize,
    ) -> Result<(), Error> {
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
        if self.matrix.len() != n {
            self.matrix = vec![vec![0.; n]; n];
            self.direction.resize(n, 0.);
            self.product.resize(n, 0.);
        }
        // A previous solve may have stopped on a domain error mid-column.
        self.direction.fill(0.);
        for column in 0..n {
            self.direction[column] = 1.;
            self.scratch.apply(
                exp,
                time,
                state,
                &self.direction,
                &mut self.product,
                &mut ignore_rounding,
            )?;
            for (row, value) in self.matrix.iter_mut().zip(&self.product) {
                row[column] = *value;
            }
            self.direction[column] = 0.;
        }
        Ok(())
    }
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
    Scratch::default().apply(exp, time, state, direction, out, &mut ignore_rounding)
}

#[derive(Default)]
struct Scratch {
    stack: Vec<Dual>,
    fixed: Vec<Dual>,
}
impl Scratch {
    fn apply(
        &mut self,
        exp: &Experiment,
        time: f64,
        state: &[f64],
        direction: &[f64],
        out: &mut [f64],
        observe: &mut impl FnMut(Rounding),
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
        self.stack.clear();
        self.fixed.clear();
        let ctx = Context {
            model,
            parameters: exp.parameter_values(),
            algebraic: &[],
            algebraic_axis: None,
            state,
            time,
            direction,
            fixed: &mut self.fixed,
        };
        for code in &model.fixed {
            observe(Rounding::StartRow);
            let val = ctx.evaluate(code, 0, &mut self.stack, observe)?;
            ctx.fixed.push(val);
        }
        for (row, code) in model.equations.iter().enumerate() {
            observe(Rounding::StartRow);
            out[row] = ctx
                .evaluate(code, 0, &mut self.stack, observe)
                .map_err(|e| Error::new(format!("{} in '{}' at t={time}", e, model.states()[row])))?
                .derivative;
        }
        Ok(())
    }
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
    let mut fixed = Vec::with_capacity(model.fixed.len());
    let mut stack = Vec::new();
    for column in 0..n {
        fixed.clear();
        let ctx = Context {
            model,
            parameters,
            algebraic,
            algebraic_axis: Some(column),
            state,
            time,
            direction: &direction[..state.len()],
            fixed: &mut fixed,
        };
        for code in &model.fixed {
            let value = ctx.evaluate(code, 0, &mut stack, &mut ignore_rounding)?;
            ctx.fixed.push(value);
        }
        for (row, code) in matrix.iter_mut().zip(constraints) {
            row[column] = ctx
                .evaluate(code, 0, &mut stack, &mut ignore_rounding)?
                .derivative;
        }
    }
    Ok(matrix)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Arc;

    fn experiment(source: &str) -> Experiment {
        Experiment::new(Arc::new(Model::parse(source).unwrap()))
    }

    #[test]
    fn repeated_columns_survive_nested_calls_a_failed_direction_and_dimension_changes() {
        let mut jac = Jacobian::default();
        let mut model=experiment("par a=2\nf(u,v)=u*u+v\nh(u,v)=f(u,v)*f(v,u)+u\nq=a*(x+y)\nx'=h(x,y)\ny'=q+h(y,x)\ndone");
        let power = experiment("x'=x^y\ny'=x+y\ndone");
        let scalar = experiment("z'=z*z\ndone");
        for (x, y, a) in [(2., -3., 2.), (-1., 4., 0.5), (0., -2., -1.)] {
            model.set_parameter("a", a).unwrap();
            let p = x * x + y;
            let r = y * y + x;
            let dx = 2. * x * r + p;
            let dy = r + 2. * y * p;
            let exact = vec![vec![dx + 1., dy], vec![dx + a, dy + a + 1.]];
            assert_eq!(jac.evaluate(&model, 0., &[x, y]).unwrap(), exact);
            // Column one is valid. Column two tries to vary the exponent
            // of a negative base and leaves stack and direction work in use.
            assert!(jac.evaluate(&power, 0., &[-1., 2.]).is_err());
            assert_eq!(jac.evaluate(&model, 0., &[x, y]).unwrap(), exact);
            assert_eq!(jac.evaluate(&scalar, 0., &[3.]).unwrap(), [vec![6.]]);
        }
    }
}
