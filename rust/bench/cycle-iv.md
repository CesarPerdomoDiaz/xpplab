# Checked register evaluation of native right-hand sides

The opt-in register evaluator reduced the median RK4 runtime on all five 64–1,000-state workloads and both original nonlinear models on this Windows workstation. The generated C kernels retained the lowest warm runtime on all five generated problems. The register setup paid for itself within the first 300-step trajectory in each of those five cases. [Raw observations, program hashes and host configuration](cycle-iv-registers.json)

## Four evaluator paths on identical observations

Each model used 300 classical RK4 steps at dt = 0.02 and recorded all 301 time points. Times are milliseconds. Each cell gives the median and median absolute deviation across five repetitions under ordinary OS scheduling. Each repetition started fresh processes. The controller rotated their order and recorded a separate first invocation. The C probe measured the interpreter first within its paired timing process. The Rust benchmark reused caller-owned scratch in both modes. The indirect effect of dispatch, expression reuse, memory traffic and function inlining is included in these timings. [Four-way controller](registers.py) · [Rust benchmark](scientific.rs)

| System | C interpreter | Compiled C | Rust stack | Rust register |
| --- | ---: | ---: | ---: | ---: |
| Reaction–diffusion, 64 states | 6.29 ± 1.02 | 0.66 ± 0.08 | 4.20 ± 0.09 | 1.50 ± 0.05 |
| Reaction–diffusion, 256 states | 19.82 ± 0.38 | 1.39 ± 0.10 | 18.47 ± 1.09 | 5.56 ± 0.14 |
| Forced oscillator chain, 256 states | 20.94 ± 0.26 | 4.28 ± 0.09 | 20.01 ± 0.28 | 7.73 ± 0.43 |
| Advection, 1,000 states | 31.95 ± 0.38 | 3.99 ± 0.20 | 25.53 ± 0.71 | 9.70 ± 0.39 |
| User functions, 64 states | 11.50 ± 1.19 | 1.49 ± 0.14 | 9.55 ± 0.46 | 4.87 ± 0.98 |

The table below gives median milliseconds for 20,000 RHS evaluations and for estimating the gain from the first observed state. In each cell, the first number is the RHS time and the second is the ten-trial identification time. The two-stage search recovered 3.75 in all four engines on every repetition, with identical ten-element arrays of squared-error losses.

| System | C interpreter | Compiled C | Rust stack | Rust register |
| --- | ---: | ---: | ---: | ---: |
| Reaction–diffusion, 64 states | 86.2 / 64.7 | 2.6 / 9.5 | 74.1 / 46.8 | 22.0 / 14.4 |
| Reaction–diffusion, 256 states | 307.3 / 197.7 | 8.9 / 16.2 | 294.1 / 169.8 | 83.2 / 53.5 |
| Forced oscillator chain, 256 states | 311.7 / 208.8 | 46.1 / 46.8 | 300.4 / 197.0 | 116.4 / 71.1 |
| Advection, 1,000 states | 476.4 / 337.4 | 17.4 / 41.5 | 395.7 / 265.0 | 114.1 / 96.6 |
| User functions, 64 states | 160.7 / 109.5 | 12.8 / 18.7 | 152.7 / 103.6 | 63.9 / 37.2 |

The five systems recorded the same complete binary32 trajectories in all four evaluators. The two Rust modes also produced identical binary64 trajectory serializations. At gains 8 and 4, every engine evaluated the same 101 seeded vectors at times 0 through 6.25 per gain, with identical binary64 output on this host. The generated C probe also compared its raw RHS against its interpreter on every stored state. Across the 1,000-state advection case, the register plan shared 999 arithmetic results and evaluated 2,001 distinct arithmetic instructions per RHS. The source stream had 7,000 postfix instructions including operand loads. [Scientific fixtures](../../tools/benchmark_compiled_rhs.py) · [C checks](../../tools/compiled_rhs/probe.c)

## Preparation and memory

C model loading times the public loader after opening a fresh private engine. Rust parsing starts after reading the source and excludes construction of experiment scratch. Compiled C setup includes source emission, an external GCC invocation and kernel loading. Register setup lowers the validated model inside the process. Break-even divides the respective setup time by the median saving per trajectory over its own interpreter, rounding up. The generated DLL was built once per model, so the C setup number is one observation.

| System | C model load, ms | Rust model parse, ms¹ | C kernel setup, ms | Register setup, ms | Break-even, C / Rust trajectories |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reaction–diffusion, 64 states | 3.65 | 0.35 | 326 | 0.115 | 58 / 1 |
| Reaction–diffusion, 256 states | 11.11 | 1.39 | 547 | 0.358 | 30 / 1 |
| Forced oscillator chain, 256 states | 11.94 | 1.37 | 738 | 0.388 | 45 / 1 |
| Advection, 1,000 states | 43.90 | 10.54 | 1251 | 0.424 | 45 / 1 |
| User functions, 64 states | 3.76 | 0.42 | 241 | 0.261 | 25 / 1 |

¹ Median parse time from the Rust stack process. The separate register-process parse observations are in the receipt.

The following process peak working sets include code, model data and the stored trajectory. Each entry is one fresh process running the corresponding 301-row problem. The C probe reads the OS high-water mark. On Windows the Rust controller reads the OS peak while the process still holds the full trajectory. This test measures resident memory. The receipt separately reports peak working sets for the longer timing processes.

| System | C interpreter, MiB | Compiled C, MiB | Rust stack, MiB | Rust register, MiB |
| --- | ---: | ---: | ---: | ---: |
| Reaction–diffusion, 64 states | 7.45 | 7.54 | 5.56 | 6.09 |
| Reaction–diffusion, 256 states | 10.20 | 10.24 | 6.20 | 6.32 |
| Forced oscillator chain, 256 states | 10.29 | 10.33 | 6.21 | 6.29 |
| Advection, 1,000 states | 20.19 | 20.26 | 8.09 | 8.19 |
| User functions, 64 states | 7.38 | 7.44 | 5.64 | 5.65 |

On the original square-prism galloping source at wind = 45 and initial q = 11, all time and state columns matched C's 10,001 stored rows for both Rust modes. Stack RK4 took 16.76 ± 0.89 ms and register RK4 took 7.01 ± 0.09 ms. The unmodified Goodwin oscillator used its source defaults and also matched C's 10,001 rows. Stack and register times were 7.38 ± 0.14 and 5.03 ± 0.30 ms. These physical-source runs used a maximum storage capacity of 50,000 rows. [Square-prism model](../../examples/studies/square-prism-galloping/prism.ode) · [Goodwin model](../../examples/classics/goodwin.ode)

## Execution scope

`xpplab-rs run MODEL --evaluator register` and `xpplab-rs rhs MODEL --evaluator register` select the plan explicitly. Through the Rust API, call `Model::compile_rhs()` before sharing the immutable model, and retain an `RhsWorkspace` for repeated direct RHS calls. Each RK stage refreshes time, states, parameters and fixed expressions. Common subexpressions are shared within that evaluation. Operands retain source order, signed zeros and the historical zero-divisor rule. The evaluator checks intermediate values and preserves the failing equation and previously written outputs. Auxiliary evaluation and derivatives continue to use their existing instructions. [Lowering and execution](../crates/core/src/expression/compiled.rs) · [Failure, scoped reuse and bounded-work tests](../crates/core/tests/registers.rs)

The register backend accepts straight-line deterministic arithmetic, supported smooth intrinsics, local functions and fixed definitions. Conditional jumps, table lookups, source delay, stochastic draws, event models and unsupported opaque intrinsics produce an eligibility diagnostic. Lowering is limited to 65,536 slots and 262,144 expanded postfix visits. The Rust process interprets numeric instructions and requires no compiler or executable-memory allocation. Scalar CSE is effective on repeated local stencil and coupling terms. SIMD packing would need lane-by-lane error ordering and signed-zero controls. The current benchmark supplies scalar evidence. Sparse Jacobian structure is independently available to the bounded implicit solver. [Sparse source BDF study](../qualification/stiff/source-bdf.md)

A machine-code backend remains a separate experiment. Cranelift offers Rust integration and native code generation for several 64-bit architectures, including x86-64 and AArch64. Its code generator uses Apache-2.0 WITH LLVM-exception. LLVM also supports ahead-of-time and runtime compilation and publishes its license and exceptions. Either integration would add compiler build and target support costs. A JIT would also introduce executable-memory management, resource limits for compilation, verification of generated code and an executable-code boundary. Browser deployment would require a separately qualified WebAssembly path. Only the emitted C kernel's setup and warm execution were measured here. Cranelift and LLVM would need their own per-model compilation, memory, failure-semantics and bitwise parity measurements. [Cranelift](https://cranelift.dev/) · [Cranelift codegen manifest](https://github.com/bytecodealliance/wasmtime/blob/main/cranelift/codegen/Cargo.toml) · [LLVM licensing](https://llvm.org/docs/DeveloperPolicy.html#copyright-license-and-patents) · [XPPLab compiled C design](../../docs/design/compiled-engine.md)

## Reproduction

The receipt used Windows x86-64 build 26300, Ryzen 7 8840HS (8 cores, 16 logical processors), 15.3 GiB RAM, Rust 1.90.0 GNU release profile, GCC 16.2.0, Python 3.12.10 and NumPy 2.4.4. The C kernels used `-O2 -fno-fast-math -ffp-contract=off -fno-builtin`. Operating-system page caching and scheduling apply. The following commands show a Linux path layout. On Windows select the corresponding DLL and executable paths and put UCRT64 GCC on PATH. The Python controller uses NumPy and psutil.

```sh
cmake -S tools/compiled_rhs -B build/probe -DCMAKE_BUILD_TYPE=Release
cmake --build build/probe --target rhs_probe xppe --parallel
(cd rust && cargo build --locked --offline --release -p xpplab-core --example scientific-bench && cargo build --locked --offline --release -p xpplab-cli)
python rust/bench/registers.py --engine build/probe/xpplab/engine/libxppe.so --probe build/probe/rhs_probe --cli rust/target/release/xpplab-rs --native rust/target/release/examples/scientific-bench --compiler gcc --repeats 5 --out build/register-benchmark.json
```
