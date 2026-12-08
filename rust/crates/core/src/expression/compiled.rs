//! Lower smooth straight-line postfix expressions to checked register bytecode.
//! All input and intermediate slots are indexed by validated instructions. No
//! model text is executed as native code and arithmetic order is preserved.
use super::{Op, Smooth, Workspace};
use crate::{Dynamics, Error, Experiment, Model};
use std::collections::HashMap;

const MAX_REGISTERS: usize = 65_536;
const MAX_INLINED_VISITS: usize = 262_144;
type Slot = u32;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
enum Arithmetic {
    Add,
    Subtract,
    Multiply,
    Divide,
    Power,
    Smooth(Smooth),
}
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
struct Instruction {
    op: Arithmetic,
    x: Slot,
    y: Slot,
}

#[derive(Debug)]
struct Output {
    /// End of the ordered instruction interval for this expression.
    end: usize,
    value: Slot,
}

#[derive(Debug, Clone, Copy)]
pub struct RegisterStats {
    /// Instructions in the original postfix stream, including inlined calls.
    pub source_visits: usize,
    /// Unique arithmetic operations executed per complete RHS.
    pub operations: usize,
    pub shared_operations: usize,
    pub registers: usize,
}

#[derive(Debug)]
pub(crate) struct RegisterPlan {
    constants: Vec<f64>,
    code: Vec<Instruction>,
    outputs: Vec<Output>,
    fixed_count: usize,
    stats: RegisterStats,
}

struct Builder<'a> {
    functions: &'a [Vec<Op>],
    /// Constant keys retain signed-zero and exact source literal bits.
    literals: HashMap<u64, Slot>,
    fixed: Vec<Slot>,
    state_count: usize,
    first_result: usize,
    code: Vec<Instruction>,
    shared: HashMap<Instruction, Slot>,
    visits: usize,
    reuses: usize,
}

impl Builder<'_> {
    fn expression(&mut self, code: &[Op], args: &[Slot]) -> Result<Slot, Error> {
        let mut stack = Vec::with_capacity(code.len());
        let invalid = || Error::new("invalid internal program in register lowering");
        for &op in code {
            self.visits += 1;
            if self.visits > MAX_INLINED_VISITS {
                return Err(Error::new(
                    "register lowering exceeds the expanded program limit",
                ));
            }
            let result = match op {
                Op::Time => 0,
                Op::State(i) => (1 + i) as Slot,
                Op::Parameter(i) => (1 + self.state_count + i) as Slot,
                Op::Literal(v) => *self.literals.get(&v.to_bits()).ok_or_else(invalid)?,
                Op::Fixed(i) => *self.fixed.get(i).ok_or_else(invalid)?,
                Op::Argument(i) => *args.get(i).ok_or_else(invalid)?,
                Op::Call(i, argc) => {
                    let first = stack.len().checked_sub(argc).ok_or_else(invalid)?;
                    let value = self.expression(&self.functions[i], &stack[first..])?;
                    stack.truncate(first);
                    value
                }
                Op::Smooth(f) => {
                    let x = stack.pop().ok_or_else(invalid)?;
                    self.instruction(Arithmetic::Smooth(f), x, 0)?
                }
                Op::Add | Op::Subtract | Op::Multiply | Op::Divide | Op::Power => {
                    let y = stack.pop().ok_or_else(invalid)?;
                    let x = stack.pop().ok_or_else(invalid)?;
                    let operator = match op {
                        Op::Add => Arithmetic::Add,
                        Op::Subtract => Arithmetic::Subtract,
                        Op::Multiply => Arithmetic::Multiply,
                        Op::Divide => Arithmetic::Divide,
                        Op::Power => Arithmetic::Power,
                        _ => unreachable!(),
                    };
                    self.instruction(operator, x, y)?
                }
                _ => {
                    return Err(Error::new(
                        "register evaluator requires straight-line arithmetic and supported smooth functions",
                    ))
                }
            };
            stack.push(result);
        }
        if stack.len() != 1 {
            return Err(invalid());
        }
        Ok(stack[0])
    }
    fn instruction(&mut self, op: Arithmetic, x: Slot, y: Slot) -> Result<Slot, Error> {
        let instr = Instruction { op, x, y };
        if let Some(&known) = self.shared.get(&instr) {
            self.reuses += 1;
            return Ok(known);
        }
        let index = self.first_result + self.code.len();
        if index >= MAX_REGISTERS {
            return Err(Error::new(
                "register evaluator exceeds its scratch-space limit",
            ));
        }
        self.shared.insert(instr, index as Slot);
        self.code.push(instr);
        Ok(index as Slot)
    }
}

impl RegisterPlan {
    pub(crate) fn build(model: &Model) -> Result<Self, Error> {
        if !model.networks.is_empty() {
            return Err(Error::new(
                "direct convolution requires the stack evaluator",
            ));
        }
        if model.dynamics() != Dynamics::Ordinary {
            return Err(Error::new(
                "register evaluator requires ordinary deterministic equations",
            ));
        }
        let first_literal = 1 + model.states().len() + model.parameters().len();
        let mut constants = Vec::new();
        let mut literals = HashMap::new();
        for program in model
            .fixed
            .iter()
            .chain(&model.equations)
            .chain(&model.functions)
        {
            for op in program {
                if let Op::Literal(v) = op {
                    literals.entry(v.to_bits()).or_insert_with(|| {
                        let slot = first_literal + constants.len();
                        constants.push(*v);
                        slot as Slot
                    });
                }
            }
        }
        let first_result = first_literal + constants.len();
        if first_result > MAX_REGISTERS {
            return Err(Error::new("register evaluator exceeds its input limit"));
        }
        let mut builder = Builder {
            functions: &model.functions,
            literals,
            fixed: Vec::new(),
            state_count: model.states().len(),
            first_result,
            code: Vec::new(),
            shared: HashMap::new(),
            visits: 0,
            reuses: 0,
        };
        let fixed_count = model.fixed.len();
        let mut outputs = Vec::with_capacity(fixed_count + model.states().len());
        for (i, program) in model.fixed.iter().chain(&model.equations).enumerate() {
            let slot = builder.expression(program, &[])?;
            if i < fixed_count {
                builder.fixed.push(slot);
            }
            outputs.push(Output {
                end: builder.code.len(),
                value: slot,
            });
        }
        let operations = builder.code.len();
        let stats = RegisterStats {
            operations,
            shared_operations: builder.reuses,
            source_visits: builder.visits,
            registers: first_result + operations,
        };
        Ok(Self {
            constants,
            code: builder.code,
            outputs,
            fixed_count,
            stats,
        })
    }

    pub(crate) fn evaluate(
        &self,
        time: f64,
        state: &[f64],
        parameters: &[f64],
        out: &mut [f64],
        work: &mut Workspace,
    ) -> Result<(), usize> {
        let slots = &mut work.registers;
        slots.resize(self.stats.registers, 0.);
        slots[0] = time;
        let param_start = 1 + state.len();
        let constant_start = param_start + parameters.len();
        let first_result = constant_start + self.constants.len();
        slots[1..param_start].copy_from_slice(state);
        slots[param_start..constant_start].copy_from_slice(parameters);
        slots[constant_start..first_result].copy_from_slice(&self.constants);
        let mut start = 0;
        for (i, output) in self.outputs.iter().enumerate() {
            for (pc, ins) in self.code[start..output.end].iter().enumerate() {
                let x = slots[ins.x as usize];
                let y = slots[ins.y as usize];
                let value = match ins.op {
                    Arithmetic::Add => x + y,
                    Arithmetic::Subtract => x - y,
                    Arithmetic::Multiply => x * y,
                    Arithmetic::Divide => x / if y == 0. { 2.23e-15 } else { y },
                    Arithmetic::Power => x.powf(y),
                    Arithmetic::Smooth(f) => f.value(x),
                };
                if !value.is_finite() {
                    return Err(i);
                }
                slots[first_result + start + pc] = value;
            }
            let value = slots[output.value as usize];
            if !value.is_finite() {
                return Err(i);
            }
            if i < self.fixed_count {
                work.fixed[i] = value;
            } else {
                out[i - self.fixed_count] = value;
            }
            start = output.end;
        }
        Ok(())
    }
}

/// Caller-owned scratch for repeated RHS calls. It holds no model references or
/// parameter values between evaluations that affect the next result.
#[derive(Default)]
pub struct RhsWorkspace(Workspace);
impl Model {
    /// Opt in to the bounded, checked register evaluator for this model's fixed
    /// and state equations. A refusal leaves the current evaluator unchanged.
    pub fn compile_rhs(&mut self) -> Result<RegisterStats, Error> {
        if let Some(plan) = &self.register_plan {
            return Ok(plan.stats);
        }
        let plan = RegisterPlan::build(self)?;
        let stats = plan.stats;
        self.register_plan = Some(plan);
        Ok(stats)
    }

    pub fn register_stats(&self) -> Option<RegisterStats> {
        self.register_plan.as_ref().map(|plan| plan.stats)
    }
}
impl Experiment {
    pub fn rhs_with_workspace(
        &self,
        time: f64,
        state: &[f64],
        out: &mut [f64],
        work: &mut RhsWorkspace,
    ) -> Result<(), Error> {
        if !matches!(
            self.model().dynamics(),
            Dynamics::Ordinary | Dynamics::Hybrid
        ) {
            return Err(Error::new(
                "pointwise RHS requires the run's random stream or historical state",
            ));
        }
        if state.len() != self.initial_values().len() || out.len() != state.len() {
            return Err(Error::new(
                "RHS buffer length does not match model state count",
            ));
        }
        self.evaluate(time, state, out, &mut work.0)
    }
}
