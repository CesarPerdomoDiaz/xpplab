# Storage and timing of checked register programs

The opt-in Rust evaluator prepares a register program once, then uses it
at every right-hand-side evaluation. In the earlier [Cycle V
benchmarks](cycle-v.md), reusing temporary registers reduced scratch
space but gave mixed timing results. This study looks at the size of
the **program** and measures repeated execution against the integrated
revision `55e701afbbc4e9b1a216ae2603e1203ad3cbc268`. C remains the default
engine. Within Rust, the stack evaluator remains the default.

## What changed

The [checked program](../crates/core/src/expression/compiled.rs) can
address up to 65,536 virtual slots, including time, states, parameters
and constants. Slot numbers 0 through 65,535 fit in 16 bits. Counts
and last-use positions still use `usize`. A program occupying the final
slot can have more than 65,535 events because equation boundaries count
as uses. The time slot also guarantees that the number of arithmetic
instructions fits in 16 bits. The parser accepts up to 32 tables, so
a checked byte suffices for a table index.

An instruction can write its result directly to an equation output
when it is the final operation of the expression and no later use needs
that value. A shared result remains in scratch. Constants, previously
computed values and outputs whose final instruction evaluates an
ignored function argument use an explicit copy. Operations remain in
source order, with a finite check on every arithmetic result. This
preserves the first failed expression, the output prefix, signed zeros
and XPPAUT's zero-denominator convention.

On the pinned Rust 1.90.0 x86-64 Windows MSVC build, a stored arithmetic
instruction occupied 32 bytes before and 8 after this change. An output
record occupied 16 and 8 bytes respectively. In the 1,000-state
advection benchmark the 2,001 arithmetic instructions and 1,000 output
records formerly occupied 80,032 bytes. Now 1,001 intermediate
instructions and 1,000 terminal products occupy 16,008 bytes, a reduction
of about 80%. These counts exclude vector headers, unused capacity,
scratch, constants, source, trajectories and compiler temporaries.
We did not measure whole-process memory here. The code layout is private
and can vary by target and compiler.

The [tests](../crates/core/tests/registers.rs) cover the final available
slot, refusal of the next one, the last allowed table and repeated
parameter changes. They compare partial writes and error identities
when an output or a discarded argument overflows, then reuse the same
workspace for a successful call. Internal tests bound the sizes of the
instruction records and the advection program.

## Numerical checks and timing design

The [comparison driver](checked.py) first checks trajectories and raw
vectors. Five generated systems use the [same source generator](../../tools/benchmark_compiled_rhs.py)
and explicit RK4 settings as the previous register study. The grid
runs from 0 to 6 at step 0.02 and stores 301 rows. Two physical models,
[Goodwin](../../examples/classics/goodwin.ode) and the [galloping
prism](../../examples/studies/square-prism-galloping/prism.ode), each
supply 10,001 rows. The driver requires the CSV bytes from both
register builds to agree with the current Rust stack, and every stored
time and state to match the production C interpreter after rounding to
binary32. It also checks 101 direct RHS vectors at each of two parameter
settings per generated model. The same deterministic inputs drive the
[existing native harness](scientific.rs) in both builds.

For every timed run of a generated system, register counts, operations,
shared operations, postfix visit counts and all ten parameter-search
losses must agree between both builds. The fitted gain must equal 3.75.
Raw timing covers 20,000 calls using a reusable workspace. A fit covers
ten trajectories and their loss calculations. The physical cases
measure preparation and a single trajectory. Preparation excludes
parsing. Each run uses a fresh process and excludes process launch.
The driver discards one pair per case, alternates which executable runs
first, then reports medians, median absolute deviations, paired ratios
and counts of faster pairs.
A same-binary control repeats the protocol to estimate run-to-run
variation. The harness records system-wide CPU utilization for each
pair. It does not isolate a core or control clock frequency.

With the optional `--native-batch 8`, the driver also holds three
model handles open for each case. The current stack trajectory must
match stored C output in binary32. The timed interval covers eight
Python `run()` calls on an already loaded register model, including
the returned Python data. After timing, each result must be finite,
complete and identical at binary64 precision to the current stack.
One warm-up batch per register handle precedes the measured pairs.

## Windows measurements, 29 December 2026

A Ryzen 5 5500 with six physical cores, twelve logical processors and
15.9 GiB RAM ran Windows build 26300. Both builds used the Rust 1.90.0
MSVC release profile. The C engine exposed API 33. Python 3.12.10 and
NumPy 2.5.5 ran the comparison. The first 20-pair comparison had
system-wide CPU utilization averaging 42–63% by case. A separate
20-pair run of the identical current executable on both sides averaged
52–79%. CPU utilization includes the benchmark itself.

Each entry in the first table is the median of 20 paired elapsed-time
ratios, previous divided by current. A ratio above 1 favors the current
build. The number in parentheses counts pairs favoring the current
build. The control column uses the identical executable for both runs
of a single trajectory.

| Model, states | Preparation | Raw RHS | Trajectory | Fit | Control |
|---|---:|---:|---:|---:|---:|
| Reaction–diffusion, 64 | 1.342 (16) | 1.101 (16) | 0.990 (10) | 0.959 (8) | 1.001 |
| Reaction–diffusion, 256 | 1.302 (16) | 0.978 (9) | 1.079 (12) | 1.043 (12) | 0.956 |
| Driven oscillators, 256 | 1.275 (17) | 1.062 (15) | 1.042 (11) | 1.046 (13) | 0.996 |
| Advection, 1,000 | 1.193 (12) | 1.188 (19) | 1.212 (15) | 1.103 (13) | 1.018 |
| Local functions, 64 | 1.550 (17) | 0.996 (10) | 1.088 (13) | 1.181 (16) | 1.040 |
| Goodwin | 1.001 (10) | — | 0.996 (10) | — | 1.011 |
| Galloping prism | 1.283 (13) | — | 0.995 (9) | — | 0.954 |

Advection gave the clearest raw RHS improvement. The median for 20,000
calls went from 130.339 to 110.705 ms. The paired ratio had a median
absolute deviation of 0.081. The identical-binary control gave a median
ratio of 0.975 and a deviation of 0.146. Trajectory medians went from
9.285 to 8.633 ms, with a paired ratio deviation of 0.185. The ratio
of two separate medians can differ from the median of paired ratios.
On this host, C and Rust agreed to the last bit for all 1,010 raw
vectors. The cross-engine acceptance criterion uses binary32.

A preliminary 10-pair comparison had near 100% CPU utilization in
several cases. Goodwin and prism trajectory ratios of 0.893 and 0.875
appeared alongside identical-binary ratios of 0.784 and 1.223. The
20-pair observations provide no clear evidence of a change to those
two small models. The later control on 64-state reaction–diffusion
gave a fit ratio of 1.115, with 16 of 20 pairs favoring the second
label. Several apparent timing gains or losses are inconclusive.
These samples support a smaller program and a useful result on
advection. They do not establish a general execution speedup, a memory
reduction for the whole application or an advantage over compiled C.

The [frozen corpus check](../qualification/register_corpus.py) reproduced
the exact same short-grid CSV bytes for both register builds and the
current stack on 106 of 206 original sources plus the separately
contributed Goodwin model. The recorded source checks refused 71
originals. The register evaluator declined another 29. No reference
data or selection rules changed.

### Prepared native models

A second 20-pair experiment used the same harness followed by eight
calls per batch on loaded models. The harness observed an advection
raw RHS ratio of 1.179 (19 pairs faster), trajectory ratio of 1.157
(15) and fit ratio of 1.118 (18). Average system utilization reached
69–99% across harness cases. The loaded calls below averaged 83–99%
and the corresponding identical-library controls averaged 69–86%.
Both columns of times are medians in milliseconds per complete Python
call, with conversion and result allocation included.

| Model, states | Previous | Current | Paired ratio | Faster pairs | Control ratio |
|---|---:|---:|---:|---:|---:|
| Reaction–diffusion, 64 | 2.603 | 2.881 | 0.861 | 6 | 1.005 |
| Reaction–diffusion, 256 | 10.554 | 10.873 | 0.968 | 8 | 0.998 |
| Driven oscillators, 256 | 14.182 | 14.506 | 0.963 | 6 | 1.021 |
| Advection, 1,000 | 16.688 | 15.949 | 1.067 | 12 | 1.056 |
| Local functions, 64 | 5.382 | 5.486 | 0.996 | 10 | 1.039 |
| Goodwin | 5.017 | 4.765 | 1.051 | 17 | 1.009 |
| Galloping prism | 7.409 | 7.405 | 0.987 | 10 | 1.027 |

The 64-state reaction–diffusion model was slower in the loaded test.
A follow-up used 30 pairs of 16 calls on that same case, with four
library combinations in sequence. The paired median was 0.955 for
previous/current, 1.020 for previous/previous, 1.005 for current/current
and 1.036 for current/previous. The current build was faster in 9 of
30 pairs under each order, suggesting a cost of roughly 4% in this
setting. Average CPU utilization ranged from 84% to 90%. The loaded
advection gain was close to its control. Treat both observations as
specific to this build, workload and host.

## Reproduction on Linux and Windows

Use two checkouts with unchanged release settings and Rust 1.90.0.
The baseline is `55e701afbbc4e9b1a216ae2603e1203ad3cbc268`. Use distinct
Cargo target directories. From the repository root in **each checkout**,
build the same release targets. The native library is needed only for
`--native-batch`.

```sh
cargo build --offline --locked --release --manifest-path rust/Cargo.toml -p xpplab-core --example scientific-bench
cargo build --offline --locked --release --manifest-path rust/Cargo.toml -p xpplab-cli -p xpplab-native
```

Build the production C engine from the current checkout. The following
examples assume the CMake build directory is `build/c`.

```sh
cmake -S . -B build/c -DCMAKE_BUILD_TYPE=Release -DXPPS_BUILD_APP=OFF
cmake --build build/c --config Release --target xppe
```

The driver imports the source Python package and needs NumPy and
psutil. Each directory given to `--before` or `--after` must contain `xpplab-rs` and
`examples/scientific-bench`, with `.exe` suffixes on Windows. The driver
writes JSON with source and binary hashes, timing samples, observed
ratios, average system CPU usage per pair and numerical checks. The output
location must be writable and its parent directory must exist.

On Linux, assuming the baseline lives in `../baseline`, run from the
current repository root.

```sh
python rust/bench/checked.py --before ../baseline/rust/target/release --after rust/target/release --engine build/c/engine/libxppe.so --repeats 20 --native-batch 8 --out rust/target/checked.json
python rust/qualification/register_corpus.py --cli rust/target/release/xpplab-rs --previous ../baseline/rust/target/release/xpplab-rs --out rust/target/checked-corpus.json
```

On Windows, use PowerShell and the corresponding DLL. UCRT64 builds
may need the compiler runtime directory on `PATH`. Adjust the engine
path for the active CMake generator.

```powershell
python rust/bench/checked.py --before ../baseline/rust/target/release --after rust/target/release --engine build/c/engine/libxppe.dll --repeats 20 --native-batch 8 --out rust/target/checked.json
python rust/qualification/register_corpus.py --cli rust/target/release/xpplab-rs.exe --previous ../baseline/rust/target/release/xpplab-rs.exe --out rust/target/checked-corpus.json
```

To reproduce the loaded follow-up, use `--native-batch 16 --repeats 30`,
run the four directory combinations above with separate output files,
and inspect `models["reaction-diffusion-64"]["loaded"]`. The driver
includes all seven cases by default. To estimate timing noise, run
`checked.py` again with the same current
release directory for both inputs and a different output file. Expect
`same_binary_control` to be true. Compare measurements only on the same
host with similar background activity. The timings are descriptive and
do not gate scientific acceptance.
