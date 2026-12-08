# Larger native model benchmarks

A Windows x86-64 Ryzen 7 8840HS ran four fixed-step systems with 301 stored observations per case. Each Rust trajectory matched C at binary32 precision in every time and state column. The identification task recovered gain 3.75 with identical loss values across the ten trial gains. Each executable parsed its model once per invocation. Timings below are the median and median absolute deviation across three repetitions after a separately recorded first invocation. The C kernel was emitted and compiled once per model. The same numerical task and matched data precede each timing comparison. [Source generator and controller](large_systems.py) · [Raw samples, model and executable hashes](large-windows.json)

| System | Ordinary C run, ms | Compiled C run, ms | Rust run, ms | C emit + compile, s | C break-even, runs |
| --- | ---: | ---: | ---: | ---: | ---: |
| 64-state reaction–diffusion | 5.79 ± 0.29 | 0.73 ± 0.10 | 5.37 ± 0.52 | 0.33 | 65 |
| 256-state reaction–diffusion | 23.44 ± 2.36 | 1.97 ± 0.47 | 18.88 ± 0.08 | 0.72 | 34 |
| 256 forced-oscillator states | 30.48 ± 0.19 | 5.75 ± 0.18 | 21.92 ± 1.48 | 0.82 | 33 |
| 1,000-state periodic advection | 40.50 ± 4.40 | 4.26 ± 0.04 | 36.08 ± 9.63 | 1.28 | 36 |

Break-even rounds up (emit + compile + load time) divided by the median per-run saving over the ordinary C interpreter. It assumes an eligible cached kernel, one machine and unchanged source. For the advection workload, sampled median process peak working sets were 10.36 MiB for the Rust benchmark and 22.80 MiB for the combined interpreter/compiled C measurement. These figures include process code, model and stored trajectories. The controller also records wall time, process peak samples, parser time, 20,000 RHS evaluations and the full identification workload. State and instruction limits exclude the larger models from the Cycle II Rust executable.

The Cycle II Rust median for the common 64-state control was 4.86 ms. The current median of 5.37 ms provides no evidence of a speedup from constant folding on this workload. Folding uses finite compile-time literal subexpressions and leaves conditional bytecode offsets intact. Common-subexpression elimination needs explicit stage, fixed-expression and floating-point semantics. The measured lead of compiled C on these repeated large systems supports retaining the optional C route while testing changes to native evaluation. [Cycle II controls](cycle-ii.md)

The Python transport and rendering measurements use separate workloads. On a 4,097-row NumPy result, the measured native ABI and subprocess medians were 0.935 ms and 22.827 ms. In the matched GUI, the warm SDL native, SDL subprocess and egui submit-to-collection medians were 0.390, 186.317 and 0.367 ms. Their process launch-to-exit medians were 0.520, 2.268 and 0.664 seconds. The egui process had the largest sampled parent working set, 96.1 MiB. Parsing points and process boundaries differ and are documented with the raw measurements. [Python measurements](../python/bench-windows.json) · [GUI controls and limitations](../qualification/gui/README.md#cycle-iii-native-model-application)
