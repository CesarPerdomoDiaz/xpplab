# Design: a compiled engine for large models

This proposal describes an isolated experiment for evaluating XPPAUT
expressions. The first implementation uses an explicit opt-in batch
tool and a system C compiler. XPPAUT's interpreted evaluator remains the
reference for every supported opcode, parameter and stored trajectory.

## Conventions

- The right-hand side is `my_rhs` in the XPPAUT source. The reported
  fraction includes the engine's fixed quantities, networks and other
  work performed by that function.
- Benchmark an unchanged interpreter and an experimental evaluator
  with identical models, integrators, settings, inputs and output.
- Compare raw right-hand sides and stored trajectories before
  interpreting any speed measurement.

## 1. Reproducible baseline

The repository provides a fixture generator, integration timers,
raw stored arrays and comparisons with known solutions. The first
measurements used GCC 16.2 on Windows with floating-point contraction
disabled. The 1,000-state fixtures spent these shares in the measured
regions. [Benchmark commands and results](../development/engine-benchmarks.md)

| Workload | Right-hand side | CVODE factorization and backsolve |
| --- | ---: | ---: |
| Diffusion, RK4 | 92.5% | |
| Phase ring, RK4 | 93.6% | |
| Diffusion, dense CVODE | 49.7% | 41.5% |
| Diffusion, banded CVODE | 51.5% | 17.8% |

The dense and banded CVODE runs stored identical values for the tested
diffusion chains. With 1,000 states, their median times were 570–611 ms and
28–29 ms respectively. A known Jacobian bandwidth already gives a useful
improvement for this model. The explicit fixtures are the first targets
for an expression experiment because their right-hand sides account for
most of the integration time.

Measure the compiled path on small and large fixtures, with explicit and
implicit solvers, and with changed parameters. Report compilation cost,
peak memory, first-run time, repeated-run time and matching raw arrays
separately. Use the interpreter's results as the acceptance criterion.
The reproducible baseline is the performance evidence for this proposal.

## 2. The rule about numbers

The interpreter stays the default. `golden.py check` keeps reporting
`{"nooutput": 10, "ok": 187}` with no change in any of its checksums. The
compiled path is opt-in: with the option off nothing changes, not a byte of
output, and the code of the interpreter is not touched.

### What "checked against XPPAUT's" means

**Criterion.** For every example model that runs under the golden check,
the compiled path, run the way `golden.py` runs the interpreter, writes
output whose rows are equal to the interpreter's: the same SHA-256 over the
rows' numbers (`digest()` in `tests/golden.py`), with no tolerance. Because
a chaotic or long run can turn a one-bit difference into a different
answer, a second, finer test is made without integration: at the stored
states of the golden run and at 100 random points near them, `xppe_rhs`
(`engine/api/xppe.h`) with the compiled path and with the interpreter must
return the same 64-bit patterns for every component, for every model, and
likewise the auxiliaries and the fixed variables.

A model that fails the second test on some platform is not given a
tolerance silently. It is listed in the note and in the docs as "not
bit-identical on <platform>", with the largest difference seen, and the
compiled path refuses to run it on that platform (it falls back to the
interpreter, see point 4). A relative tolerance on trajectories is not a
criterion: for a stiff or chaotic model it measures the model, not the code.

### Same order of operations

`eval_rpn` (`engine/xppaut/parserslow2.c`) is a stack machine: each
postfix symbol does one operation on doubles, in the order of the parsed
list. The generated code must be one statement per symbol, in that order,
with a named temporary for each result: `t3 = t1 * t2;` and never
`a*b+c*d` written in one expression. Rules that follow from reading
`eval_rpn`:

- Addition, subtraction and multiplication are the plain operations
  (`FUN2TYPE`, entries 0, 1 and 2). **Division is not plain**: if the
  divisor is exactly zero it is replaced by `DOUB_EPS` (entry 3). The
  generated code must do the same.
- Numbers are not re-parsed: `NUMSYM` carries the 64 bits of the double, so
  the generated code must write literals that are exact, with
  `%a` (hexadecimal floats) or 17 significant digits.
- `^` is `pow`, `mod` is the engine's `pmod`, `max` and `min` are the
  engine's functions, the comparisons return 1.0 or 0.0, and `if(...)then(...)else(...)` evaluates only
  the chosen branch (`MYIF`, `MYTHEN`): a branch the interpreter skips must
  not run, because it could have a side effect (`ran()`, `delay`).
- `sum(lo,hi)of(...)` adds in increasing order from 0.0: one sequential
  accumulator, not a vectorised or reassociated sum.

### Floating-point contraction

The engine is built with `-ffp-contract=off` (`engine/CMakeLists.txt`). On
arm64 Apple Clang otherwise fuses `a*b - c` into one fused multiply-add and
the numbers move; this was found when the macOS build was first compared with
unmodified XPPAUT (`docs/development/macos.md`). The generated code needs
the same, and more:

- `-ffp-contract=off` on every compiler, written in the generator's command
  line and again as `#pragma STDC FP_CONTRACT OFF` at the top of the file
  (GCC ignores that pragma, Clang honours it, so both are there).
- No `-ffast-math`, `-Ofast`, `-funsafe-math-optimizations`,
  `-fassociative-math`, `-freciprocal-math`; `-fno-math-errno` is not needed.
- No x87 on 32-bit x86: only SSE2 and arm64 are supported
  (`FLT_EVAL_METHOD` 0), which are the three platforms of the release.
- `-fno-builtin`, so the compiler does not fold `sin(0.5)` at compile time
  with its own correctly rounded library (MPFR in GCC) where the run-time
  library may differ in the last bit.

If the compiler offers no switch for contraction (some embedded ones simply
do not fuse, TinyCC among them), the test above is what decides.

### The math library

The interpreter calls the library through the tables `fun1[]` and `fun2[]`
(`one_arg()` and `two_args()` in `parserslow2.c`): `sin`, `cos`, `tan`,
`exp`, `log`, `log10`, `pow`, `atan2`, `erf`, `lgamma`, `poidev`, the Bessel
functions and so on. Libraries differ in the last bit: glibc, the Windows
UCRT and Apple's libm do not give the same `sin` or `pow` for every input.
**So the generated code does not link its own libm.** It receives the engine's
table as a pointer and calls through it. Then every library call is the
engine's own function, in the same process, on every platform, and the
library question disappears for the compiled path. Only operations that are exactly specified by
IEEE 754 (`+ − × ÷`, `sqrt`, `fabs`, `floor`) may be written inline. Calling through a pointer costs a few
nanoseconds per call, small beside `sin`.

### Bit-identical results across toolchains

Bitwise agreement is a testable requirement for each supported
compiler, platform and expression form. Compare the right-hand side at
the initial state, at perturbed states and at representative stored
points. On divergence the interpreter supplies the result. Keep the
zero-tolerance acceptance check for the compiled path.

## 3. Compilation options

Use the system C compiler for the isolated experiment. Generate C from
validated internal opcodes and numeric constants, pass arguments
without a shell and load the result from an owner-controlled output
directory. Record compiler and linker flags. Run the experiment only
when explicitly selected. The regular Python and desktop installations
continue to use the interpreter without compiler dependencies.

An ahead-of-time kernel is an option for a small set of known model
families. Its numerical and timing tests can run as part of a normal
build. An embedded compiler is a later decision. Before selecting one,
measure its generated code, compile latency and distribution footprint,
and review the license and platform loading requirements of the exact
version. Test both macOS architectures where libraries are distributed.

## 4. What is compiled, and from what

**Source of truth: XPPAUT's parser.** The generator reads the postfix
arrays that the engine has already built, `my_ode[i]` (equations,
fixed variables and auxiliaries) and the other `int *` command arrays, and
turns each symbol into a C statement. It does not read `.ode` text, so a
parsing question has one answer. What the symbols are is defined in
`engine/xppaut/parserslow.h` and `parser.h`: `NUMSYM`, `ENDEXP`, and the
codes `COM(type, index)` with `MAXTYPE = 20000000`: `CONTYPE`
(parameters and constants), `VARTYPE` (variables), `FUN1TYPE`, `FUN2TYPE`,
`UFUNTYPE`, `USTACKTYPE`, `TABTYPE`, `VECTYPE`, `NETTYPE`, `KERTYPE`,
`SCONTYPE` and `SVARTYPE`.

What the generated code has to handle, from reading `engine/xppaut/`:

| Feature | Where in the engine | What generated code does |
|---|---|---|
| Order of evaluation | `my_rhs()` in `my_rhs.c`: variables set, fixed variables `NODE..NODE+FIX_VAR`, `eval_all_nets()`, `do_daes()`, `do_in_out()`, then the ODEs | Reproduce this order exactly. A first version may compile only the fixed variables and the ODE loop, and call the engine's own routines for the rest. |
| Fixed variables and auxiliaries | Fixed variables are in `my_ode` after the ODEs and are stored in `variables[i+1]` by `my_rhs`, `set_fix_rhs`, `fix_only`; auxiliaries are evaluated by `extra()` for the output | Generate three entry points: the RHS, `fix_only`, `extra`. They share the same statements. |
| Parameters | `CONTYPE` reads `constants[in]` at run time | Read `constants[k]` through a pointer, never fold it. A parameter changed between runs (the `set` commands, `many`, `range`, the API's `values`) needs no recompiling. |
| Variables and time | `variables[]`, with `variables[0]` = t | The same array, passed in. |
| `sum(lo,hi)of(...)`, the index `i'` | `SUMSYM`, `ENDSUM`; the index is `constants[SumIndex]`, set before every term | A loop with one accumulator from 0.0, and the index variable written to `constants[SumIndex]` because user functions and `shift` read it. |
| `shift(x0, n)` and `ishift` | `do_shift()`: `(variable index) + n`, with a bounds test (`> MAXODE` gives 0.0, negative gives 0.0) | The same test, on the same `variables[]`. |
| Arrays `[j=0..N]` | Expanded by the loader into one equation per element | Nothing special: the generator sees N equations. A 1000-cell model is 1000 statements per equation form, so the generated file is long (compile time is the cost of the system compiler for 2000 equations: not measured, to measure in piece 2). |
| Tables | `TABTYPE`, `lookup()` in `tabular.c`, with linear, cubic or x-y interpolation and an "undefined" case that returns 0.0 | Call the engine's `lookup`. Do not inline it. |
| User functions | `UFUNTYPE`: arguments are pushed on `ustack`, `ENDFUN` pops them, the body is `ufun[in]` evaluated recursively | Inline each call as a block, or call a generated function; arguments in named temporaries. Recursion in `ufun` is not generated in the first version. |
| Delays | `ENDDELAY`, `ENDDELSHFT`, `do_delay()`, `get_delay()` in `delay_handle.c`; `DelayFlag`, `del_stab_flag`, `delay_stab_eval()` | Call the engine's functions. The interpolation history stays in the engine. First version: refuse models with delays that use `del_stab_flag` (the stability branch). |
| Markov variables | `markov.c`: `update_markov()` evaluates the fixed variables and then `new_state()` with `ndrand48()` after each step; the transition rates are their own postfix arrays | Not in the RHS. Compile the rate expressions at most; the random draw order must not change. First version: refuse. |
| `global` flags | `flags.c`: `compile_flags()` makes `comcond` and `comrhs` arrays; events change variables and parameters, and `one_flag_step()` finds the crossing | The conditions and events are evaluated between integrator steps, not inside the RHS. They stay interpreted in the first version, and the compiled RHS must see the parameters they change, which it does because it reads `constants[]`. |
| Networks, `vector_value`, `network_value` | `eval_all_nets()`, `simplenet.c` | Call the engine's functions. |
| `export` and DLLs | `do_in_out()`, `my_fun()` in `extra.c` | Keep calling it in the same place. |
| Random numbers | `ran`, `normal` and `poidev` use the engine's `ndrand48()` state | Call the engine's functions in the same order, so the stream is the same. |
| `SETVAR`/`ENDSET` (`set(...)`) | `ENDSET` writes into `variables[]` from inside an expression | Refused in the first version (a side effect in an expression). |
| Mouse and animation constants (`mouse_x`, ...) | Ordinary entries of `constants[]` | Read like parameters. |

**First version: what is refused or falls back to the interpreter.** The
whole model falls back (with the message of point 3), not one equation,
when it has: a Markov variable, a `global` flag that is not only a
parameter or variable assignment, `set(...)`, a recursive user function,
delays with the stability flag, a Volterra kernel (`KERTYPE`), or a model
with more than one data structure the generator does not know (new symbol
types found by a check that fails when `parser.h` gains a code the
generator has no case for). Models that use `export` keep it. It also falls back for the
integration methods in which the RHS is not the main cost (CVODE, Gear, the
stiff solvers): the option is accepted, there is nothing to gain, and a
message says so. The one-step methods and `dp5`, `dp83`, `rb23`, discrete,
Euler, `modified Euler` and Runge-Kutta are compiled.

Which numbers are used by AUTO: `xppe_auto.c` calls the same `my_rhs`, so a
compiled RHS speeds up the Jacobian by finite differences too. Not measured here; to test in piece 6.

## 5. What users see

- **Python:** `m.compile()` returns `True` or `False` and the reason;
  `xs.load(path, compiled=True)` does it at load. `m.compiled` tells
  whether the compiled path is in use. Off by default.
- **App:** a check box *Compiled engine* in the numerics window, and the
  command `compile on|off` (a reference page like the others, `docs/reference/`).
  The state is shown in the status line: *interpreter* or *compiled*.
- **Batch tool:** `xppaut-headless --compiled model.ode -silent`. Without the option nothing changes.
- **The echo line** (`app/src/echo.c`): `m.compile()` is written when the
  action succeeds, so the saved script reproduces the run; `tests/replay.py`
  gets a case that fails if the line is missing.
- **The cached file:** the generated C source and the library are kept in
  the user's cache directory (`%LOCALAPPDATA%\xpplab\compiled` on Windows,
  `~/Library/Caches/xpplab` on macOS, `$XDG_CACHE_HOME/xpplab` on Linux),
  named by the SHA-256 of: the postfix arrays, the symbol tables, the
  compiler's name and version, the generator's version and the API
  version. It is rebuilt when any of these changes, which is when the model's equations change, and
  not when parameters, initial conditions or numerical options change. Files older than 30 days and
  beyond 100 MB are removed on start. Paths are UTF-8 on Windows, like
  every file-opening function of the engine.
- **Security.** Compiling a model file runs a compiler on text from the
  file and loads the result into the process: loading it is running code.
  The generator only emits statements from the fixed set of symbols above
  and writes numbers, never strings of the model, into the C file (names
  appear in comments with every character outside `[A-Za-z0-9_]`
  replaced). `export` already loads a library chosen by a model file; the
  compiled path adds no such choice. The library is written only into the cache
  directory with the owner's permissions, and its name is the hash, so that
  another model cannot replace it; the engine checks that the file's hash
  matches before it loads it. The option is off by default and is never turned on by a model file. On
  macOS it needs the entitlements discussed in point 3. `SECURITY.md` gets a paragraph.

## 6. How it will be tested, and the pieces

**Tests.**

- Every golden example through the compiled path: `golden.py check
  --compiled` runs all 197 models with the option on and demands the same
  statuses and digests as the reference (`{"nooutput": 10, "ok": 187}`,
  with the compiled count shown beside it: models that fall back are listed,
  and the list is part of the reference so that a model that stops being compiled fails the check).
- The finer test of point 2: `xppe_rhs`, the fixed variables and the
  auxiliaries equal bit for bit between the two paths at the stored points
  of each golden run and at 100 random points, for every model that is
  compiled.
- Every integration method that the first version compiles, on one model
  each (the same for AUTO's Jacobian).
- A parameter changed between runs (no recompilation, new answer equal to
  the interpreter's), and the same model run twice in a row.
- The fallbacks: no compiler (`PATH` emptied), a compiler that fails, a model
  that is refused, a library with the wrong hash; each must give the
  interpreter's numbers and the message.
- A model in a folder with a non-ASCII name.
- CI on Windows, Linux and macOS (arm64), where the compiled golden check
  is a separate step; a platform that cannot compile (no compiler on the
  runner) must be tested with the compiler present, which the runners have.
  The check is the one that finds the contraction problem of arm64.

**Development order**

1. **Interpreter measurements.** The linked benchmark supplies the
   reference fixtures and raw numerical checks. Include the banded
   CVODE result when comparing implicit workloads.
2. **Isolated evaluator.** Generate a C function from the existing
   postfix representation in a batch experiment. Start with a declared
   subset of pure arithmetic and approved math operations. Capture
   compilation latency and memory separately from warm execution.
3. **Broader comparison.** Add fixed quantities, representative
   coupling expressions and changed parameters. Require zero
   differing bits on the accepted scope before evaluating timing.
4. **Fallback and caching.** Exercise missing tools, compiler
   failure, unsupported operations and invalid cache contents. Keep
   the interpreter available for every model.
5. **Python, app and deployment.** Consider public controls and
   packaging after the experiment demonstrates a repeatable practical
   improvement and its supported scope has been validated.
