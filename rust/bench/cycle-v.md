# Checked register evaluation

The Cycle V evaluator reuses a temporary after the last instruction or result that reads it. It keeps shared subexpressions alive until every reader finishes, retains the source operand and output ordering, and refreshes lookup tables after parameter changes. It supports the deterministic RHS of eligible event models. Guards, ordered resets and observation sampling still follow the model’s event convention. The CLI, native ABI, Python, MCP, SDL application and Rust browser can explicitly select this evaluator. The stack evaluator remains the default.

## Repeated trajectories

The table gives milliseconds per 301-row trajectory on Windows x86-64, Ryzen 7 8840HS. Warm timings are medians of five repetitions. The first register timing comes from a distinct process, before those repetitions. Register preparation is measured separately. Peak is the operating system’s high-water working set for a fresh register process holding the trajectory. The receipt includes dispersion, first-process results for every evaluator, separate C and stack peak measurements, raw-RHS and fitting timings, compiler flags and versions. [Measurement receipt](cycle-v-registers.json) · [Benchmark procedure](registers.py)

| System | C interpreter | Compiled C | Rust stack | Rust register | First register | Prepare | Register slots, IV → V | Register peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reaction–diffusion, 64 states | 5.00 | 0.52 | 4.11 | 1.15 | 1.27 | 0.135 | 618 → 77 | 5.68 |
| Reaction–diffusion, 256 states | 18.01 | 1.54 | 18.62 | 4.95 | 4.50 | 0.488 | 2442 → 269 | 6.42 |
| Forced oscillator chain, 256 states | 22.71 | 4.64 | 36.59 | 7.09 | 7.19 | 0.751 | 2327 → 280 | 6.37 |
| Advection, 1,000 states | 33.13 | 4.32 | 27.82 | 10.35 | 8.33 | 0.820 | 3004 → 1005 | 8.32 |
| Local functions, 64 states | 8.56 | 1.21 | 6.92 | 2.39 | 2.58 | 0.244 | 1034 → 76 | 5.72 |

One trajectory repaid register preparation in each measured system. Advection retained 999 shared operations. The 1,999 fewer scratch slots save 15,992 bytes of live binary64 workspace. Whole-process memory is dominated by other storage, including trajectories and model construction. Cycle IV measured 9.70 ms and 0.424 ms preparation for advection on its run. This series demonstrates reduced scratch requirements and a warm advantage over the stack on these five models. It supplies no cross-cycle timing improvement for advection. [Earlier measurements](cycle-iv.md)

All four evaluators matched the C trajectory's stored binary32 values on the five fixtures. The two Rust modes also agreed in binary64, including 101 direct RHS vectors at each of two parameter settings per fixture. Both matched all 10,001 C observations on Goodwin and on the galloping trajectory. On their physical sources the stack/register medians were 4.27/2.77 ms and 8.93/3.73 ms respectively. The 32-step immutable source check reproduced the same binary64 CSV bytes in both Rust modes on 106 original sources and on the separately contributed Goodwin oscillator. For 92 of those originals, the frozen Cycle IV register executable accepted the same run and reproduced the same bytes. This check also records the explicit refusal for each ineligible or unparsed source and the source and trajectory digests. Rebuild the CLI and run `python rust/qualification/register_corpus.py --cli PATH --out receipt.json` to repeat it. [Per-source results](../qualification/cycle-v-register-corpus.json)

The scalar code uses checked register instructions. Conditional jumps, random draws, history-dependent equations and direct spatial convolutions need other execution paths. Coverage, small-model preparation and the mixed timing results support keeping selection explicit. Compiled C had the shortest warm trajectory time on all five benchmark fixtures. [Core implementation](../crates/core/src/expression/compiled.rs) · [Repeated execution, parameters, tables and event reset tests](../crates/core/tests/registers.rs)
