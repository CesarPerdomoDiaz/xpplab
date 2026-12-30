//! Lower smooth straight-line postfix expressions to checked register bytecode.
//! All input and intermediate slots are indexed by validated instructions. No
//! model text is executed as native code and arithmetic order is preserved.
use super::{Op, Smooth, Workspace};
use crate::{Dynamics, Error, Experiment, Model};
use std::collections::{hash_map::Entry, HashMap};

// Every physical register is a virtual slot or reuses one. Keep counts
// in usize so a full 65,536-slot program still addresses slot 65,535.
type Slot = u16;
const MAX_REGISTERS: usize = Slot::MAX as usize + 1;
const MAX_INLINED_VISITS: usize = 262_144;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
enum Arithmetic {
    Copy,
    Add,
    Subtract,
    Multiply,
    Divide,
    Power,
    Smooth(Smooth),
    Table(u8),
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
    code: Vec<Allocated>,
    outputs: Vec<Emit>,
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
                Op::Table(i) => {
                    let x = stack.pop().ok_or_else(invalid)?;
                    let index = u8::try_from(i).map_err(|_| invalid())?;
                    self.instruction(Arithmetic::Table(index), x, 0)?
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

#[derive(Debug)]
struct Allocated {
    expr: Instruction,
    dst: Slot,
}

#[derive(Debug)]
struct Emit {
    expr: Instruction,
    end: u16,
}

impl Instruction {
    #[inline]
    fn evaluate(&self, slots: &[f64], tables: &[crate::resources::Table]) -> f64 {
        let x = slots[self.x as usize];
        let y = slots[self.y as usize];
        match self.op {
            Arithmetic::Copy => x,
            Arithmetic::Add => x + y,
            Arithmetic::Subtract => x - y,
            Arithmetic::Multiply => x * y,
            Arithmetic::Divide => x / if y == 0. { 2.23e-15 } else { y },
            Arithmetic::Table(index) => tables[usize::from(index)].sample(x),
            Arithmetic::Power => x.powf(y),
            Arithmetic::Smooth(f) => f.value(x),
        }
    }
}

/// Physical scratch slots are reusable after their last read. Interleave
/// expression outputs with instructions: a fixed expression can be emitted
/// immediately but still feed a later equation. CSE names stay virtual until
/// lowering is complete. Checked operations that might fail are never removed.
fn allocate(
    code: &[Instruction],
    outputs: &[Output],
    inputs: usize,
) -> (Vec<Allocated>, Vec<Emit>, usize) {
    let mut last = vec![usize::MAX; inputs + code.len()];
    let mut start = 0;
    for (i, out) in outputs.iter().enumerate() {
        for (pc, ins) in code[start..out.end].iter().enumerate() {
            let event = start + pc + i;
            last[ins.x as usize] = event;
            last[ins.y as usize] = event;
        }
        last[out.value as usize] = out.end + i;
        start = out.end;
    }
    let mut slots: Vec<_> = (0..last.len()).map(|i| i as Slot).collect();
    let mut free = Vec::new();
    let mut count = inputs;
    let mut allocated = Vec::with_capacity(code.len());
    start = 0;
    let mut emissions = Vec::with_capacity(outputs.len());
    for (i, out) in outputs.iter().enumerate() {
        for (pc, ins) in code[start..out.end].iter().enumerate() {
            let pc = start + pc;
            let event = pc + i;
            let x = slots[ins.x as usize];
            let y = slots[ins.y as usize];
            if ins.x as usize >= inputs && last[ins.x as usize] == event {
                free.push(x);
            }
            if ins.x != ins.y && ins.y as usize >= inputs && last[ins.y as usize] == event {
                free.push(y);
            }
            let dst = free.pop().unwrap_or_else(|| {
                count += 1;
                (count - 1) as Slot
            });
            slots[inputs + pc] = dst;
            allocated.push(Allocated {
                expr: Instruction { op: ins.op, x, y },
                dst,
            });
            // Inlined arguments may have no use when the callee ignores them.
            if last[inputs + pc] == usize::MAX {
                free.push(dst);
            }
        }
        let v = out.value as usize;
        let end = out.end;
        let release = v >= inputs && last[v] == end + i;
        let expr = if release && end > start && v + 1 == inputs + end {
            // The final operation belongs uniquely to this output. Its
            // operands stay live through the check at the expression boundary.
            allocated
                .pop()
                .expect("the last instruction was allocated")
                .expr
        } else {
            Instruction {
                op: Arithmetic::Copy,
                x: slots[v],
                y: 0,
            }
        };
        // The time slot precedes all virtual results, so even a full
        // program has at most u16::MAX instructions before an emission.
        emissions.push(Emit {
            expr,
            end: allocated.len() as u16,
        });
        if release {
            free.push(slots[v]);
        }
        start = end;
    }
    allocated.shrink_to_fit();
    (allocated, emissions, count)
}

impl RegisterPlan {
    pub(crate) fn build(model: &Model) -> Result<Self, Error> {
        if !model.networks.is_empty() {
            return Err(Error::new(
                "direct convolution requires the stack evaluator",
            ));
        }
        if !matches!(model.dynamics(), Dynamics::Ordinary | Dynamics::Hybrid) {
            return Err(Error::new(
                "register evaluator requires deterministic ordinary or hybrid equations",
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
                    if let Entry::Vacant(entry) = literals.entry(v.to_bits()) {
                        let slot =
                            Slot::try_from(first_literal + constants.len()).map_err(|_| {
                                Error::new("register evaluator exceeds its input limit")
                            })?;
                        constants.push(*v);
                        entry.insert(slot);
                    }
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
        let (code, outputs, registers) = allocate(&builder.code, &outputs, first_result);
        let stats = RegisterStats {
            operations,
            shared_operations: builder.reuses,
            source_visits: builder.visits,
            registers,
        };
        Ok(Self {
            constants,
            code,
            outputs,
            fixed_count,
            stats,
        })
    }

    pub(crate) fn evaluate(
        &self,
        time: f64,
        state: &[f64],
        bindings: crate::model::Bindings<'_>,
        out: &mut [f64],
        work: &mut Workspace,
    ) -> Result<(), usize> {
        let parameters = bindings.parameters;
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
            for ins in &self.code[start..usize::from(output.end)] {
                let value = ins.expr.evaluate(slots, bindings.tables);
                if !value.is_finite() {
                    return Err(i);
                }
                slots[ins.dst as usize] = value;
            }
            let value = output.expr.evaluate(slots, bindings.tables);
            if !value.is_finite() {
                return Err(i);
            }
            if i < self.fixed_count {
                work.fixed[i] = value;
            } else {
                out[i - self.fixed_count] = value;
            }
            start = usize::from(output.end);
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn advection_emits_the_final_products_without_round_trips() {
        let mut source = String::from("par gain=8\n");
        for i in 0..1000 {
            source.push_str(&format!("u{i}'=-.1*gain*(u{i}-u{})\n", (i + 999) % 1000));
        }
        source.push_str("done");
        let mut m = Model::parse(&source).unwrap();
        m.compile_rhs().unwrap();
        let plan = m.register_plan.as_ref().unwrap();
        assert_eq!(plan.outputs.len(), 1000);
        assert!(plan
            .outputs
            .iter()
            .all(|out| out.expr.op == Arithmetic::Multiply));
        let bytes = size_of_val(&plan.code[..]) + size_of_val(&plan.outputs[..]);
        assert!(bytes <= 16_008, "the instructions occupy {bytes} bytes");
    }

    #[test]
    fn scratch_and_output_instructions_fit_in_eight_bytes() {
        assert_eq!(size_of::<Slot>(), 2);
        assert!(size_of::<Allocated>() <= 8);
        assert!(size_of::<Emit>() <= 8);
        // The shared sum stays in scratch. The difference is evaluated
        // directly at its own output. The literal is a copy from an input.
        let mut m = Model::parse("x'=x+y\ny'=x+y\nz'=x-y\nw'=1\ndone").unwrap();
        m.compile_rhs().unwrap();
        let plan = m.register_plan.as_ref().unwrap();
        assert_eq!(plan.code.len(), 1);
        assert_eq!(plan.outputs[0].expr.op, Arithmetic::Copy);
        assert_eq!(plan.outputs[1].expr.op, Arithmetic::Copy);
        assert_eq!(plan.outputs[2].expr.op, Arithmetic::Subtract);
        assert_eq!(plan.outputs[3].expr.op, Arithmetic::Copy);
    }
}
