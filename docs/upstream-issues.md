# Upstream XPPAUT issues found while building XPP Lab

Bugs found in the XPPAUT 8.0 sources. Fixes made in `engine/xppaut/` are
marked in the code with an `XPP Lab fix:` comment. Everything here is
worth reporting to Bard Ermentrout.

## Fixed

| File | Problem | Fix | Effect on results |
|---|---|---|---|
| `autlib1.c` `swpnt()` | After taking a branch point, AUTO copied one extra entry from the queue. At its 20-point capacity the source lay outside the arrays. | Shift only the remaining entries. | The order and values of the queued branches stay the same. |
| `autlib1.c` `adptds()` | With `ITNW` set to 1 or 2, AUTO treated exhausted Newton attempts as fast successes and could retry forever at `DSMAX`. A zero step could also repeat if `DSMIN` underflowed. | Distinguish retries from successful solves. Require a finite, nonzero decrease in step magnitude on every retry. | Failed corrections shorten the signed step or stop at `MX`. Adaptation after success is unchanged. |
| `autlib1.c` `swprc()` | The Newton loop for the second point of a switched branch incremented an unrelated, uninitialised variable. A failed correction could run forever. A successful one leaked the predictor. | Increment the tested counter and free the predictor on success. | A switch that exhausts `ITNW` can retry with a smaller step or stop at `MX`. Corrections within the budget keep the same values. |
| `autlib1.c` `wrtsp8()` and `wrtbv8()` | Adjacent five-column fields merged when a value filled its field. For a planar cycle at `NTST=2500`, `NCOL=4`, the header read `110001` for `1 10001` and `320010` for `3 20010`. | Reserve a space between each pair of integers. Retain the old padding where it already separated fields. | Large meshes and five-digit labels can be saved and reopened. Ordinary headers are byte-identical. Ambiguous old records are still rejected. |
| `auto_nox.c` `add_point()` and `new_info()` | The label buffer lacked space for five digits plus a terminator. The status line could also overrun its buffer for large numbers. | Allow room for signed integers and bound both writes. | Labels 10000 and higher fit without changing the branch or its numerical values. |
| `autlib1.c` `findlb()` | On the first record the backward seek skipped byte zero. Periodic branch −12345 resumed as −2345. | Save the position before reading each header and restore it before selecting a matching record. | The original branch number survives restart. A failed search leaves the previous selection intact. |
| `autlib4.c` `flowkm`, `autlib1.c` `fnspbv`, `autevd.c` `send_mult` | A failed SVD or generalized eigenvalue calculation could leave numerical entries in the reported cycle spectrum. An infinite mode had a finite placeholder. | Communicate a missing spectrum to the diagram on failure. The evidence reader also recognises the historical placeholder. | Successful spectra keep their original values and order. The failed measurement can no longer support a stability verdict. |
| `auto_nox.c` `open_auto()` and `create_auto_file_name()` | Building scratch paths leaked both name copies and could overflow a 200-byte buffer for long filenames. | Use local storage and check suffix and work directory lengths before starting. | Refuse paths that do not fit. No numerical change. |
| `load_eqn.c`, `integrate.c`, `storage.c` and `browse.c` | With `MAXSTOR=1` the initial condition used the last slot and all later samples were silently dropped. A preset could raise the limit past the allocation. Lowering the limit then raising it could shrink the previous run's columns. | Validate positive whole row counts, grow before storing when already full, reserve space for presets and keep physical capacity separate from the requested size. Retain the old allocation on a failed resize. | The one-slot case retains all samples. The previous run survives resizing. No change to solver arithmetic. |
| `auto_nox.c` `load_auto_orbitx()`, `move_to_label()` and `get_a_row()` | Import could exceed the allocated time series, reuse the previous run on a missing label or read incomplete samples. | Check the label, dimensions, full mesh and storage capacity before writing. Report the required row count. | A complete orbit still uses the original mesh and samples. A refused import keeps the previous run. |
| `diagram.c` `load_diagram()` | A failed conversion could reuse fields from the previous point or leave the read loop stuck. | Check every conversion and return an error on short input. The embedding API also checks the entire file before installing any records. | Valid diagrams and numerical calculations are unchanged. |
| `auto_nox.c` `save_q_file()` and `make_q_file()` | Reading past EOF copied the last line of the restart stream a second time. Repeated saves could accumulate stray rows. | Copy only lines returned by `fgets`. | Restart records keep their original numbers and length. No change to trajectories. |
| `diagram.c` `load_diagram()` | The first saved row inherited the last run's curve flag. Every row inherited its calculation type. Reopening an equilibrium branch after a two-parameter run moved its first point to the wrong parameter plane. | Restore both fields from each saved record. | The original and reopened traversals agree. Diagram format, solver arithmetic and restart data are unchanged. |
| `load_eqn.c`, `form_ode.c`, `comline.c`, `tabular.c` | Parser exits bypassed file closure in embedded use. Every rejected equation could leave a stream open and lock the source on Windows. | Track only model inputs in the embedded engine and close outstanding streams on return from the load guard. | No equation or solver changes. Standalone input still uses the C runtime directly. |
| `nullcline.c` `fnull()` and `stor_null()` | Map contours used the next value itself. They crossed at (−2, 3) for an affine map with a fixed point at (2, −1). An invalid field or the 10,000-segment limit could also leave a plausible partial curve. | Evaluate the displacement for maps and signal nonfinite values and overflow to the embedding. | Map contours now use the same zero condition as the directional field. Finite, complete flow contours use the original equations. |
| `gear.c` `do_sing()` and `do_sing_info()` | Inverse iteration could receive the transpose and a diagonal overwritten during the eigenvalue solve. For the saddle with rows (1, 4) and (0, −2), the outgoing ray pointed along (3, 4). | Restore the entire original row-major Jacobian before requesting the right eigenvectors. | Outgoing points follow (1, 0), incoming points (−4, 3). The root, eigenvalues and ordinary integrations are unchanged. Saddle overlays and their stopping times can change. |
| `gear.c` `do_sing_info()` | Failure of an optional eigenvector erased a successful root and spectrum. One real eigenvalue could also initiate a curve on a higher-dimensional side, or a forward map update could be plotted at negative time. | Give the direction solve its own error flag. For the embedded saddle query require a one-dimensional side with an opposite sign present. Omit stable map branches. | Sweeps keep valid roots even without a direction. A map needs an inverse for stable shooting. |
| `gear.c` `get_evec()` and `pr_evec()` | A singular first pivot looked successful. Inverse iteration could normalize a zero vector, accept the closest wrong eigenvalue or return starts equal to the equilibrium. | Fail on any singular pivot or invalid scale. Test the original eigenvector residual and both start offsets. | A missing direction stays missing. The checked query also detects a new solve or a change of parameters before a saved direction is used. |
| `integrate.c` `usual_integrate_stuff()` | A branch stopped on the first step had a stored initial point but no last sample time. | Record the time of that initial point along with the sample. | The API reports the retained time separately from the failed step. Sample values are unchanged. |
| `gear.c` `do_sing_info()` | An allocation failure returned without setting the error flag. Nonfinite Jacobians or spectra could reach stability classification. | Set the error flag, reject nonfinite data and restore the old guess on failure. | Valid roots and finite spectra are unchanged. A failed search leaves a missing row in a sweep. |
| `odesol2.c` `symplect3()` | A file or batch method selection could bypass the menu check for an even dimension. The last update then accessed a nonexistent paired velocity. | Reject an incomplete pair before the first substep. | Valid pairs and all reference trajectories are unchanged. The embedding separately checks the split equations before integration. |
| `load_eqn.c`, `set_option()` | A malformed or fractional `SEED` was truncated by `atoi`. A negative value was ignored and the generator modulus 2147483647 produced a zero variate followed by the stream for seed one. | Reject invalid option values at model load, on explicit assignment and in named presets. | Seeds 0 through 2147483646 keep their original sequence. Zero and one remain equivalent. A user parameter or initial condition named `seed` still takes precedence in assignments. |
| `markov.c`, `nsrand48()` | Reseeding after an odd number of Gaussian draws reused a spare variate from the previous stream. A three-step Euler Wiener run with step 0.1 and seed 17 ended at 0.998179, then 0.724966 after resetting the same seed. | Invalidate the cached Box–Muller partner on every reseed, including a named preset. | Explicit replays again start from the first Gaussian for that seed. Unseeded runs continue to consume the same stream and spare variates. The generator and integrators are unchanged. |
| `simplenet.c`, `integrate.c`, `markov.c` | Gillespie outputs could contain heap contents at model load, the last event at a fresh start, or the previous waiting increment after absorption. | Initialize the event record, clear it at each fresh start and return a zero applied increment when no reaction fires. | Both shipped positive-rate networks retain all subsequent values. A clock accumulated from the event increments stops at the last firing in an absorbing state. [Reproduction and stock patch](development/gillespie-events.md) |
| `autlib1.c`, `gogoauto.c` | Several distinct stops share the same EP label. A diagram can survive a failed correction or guarded exit. | Capture the exact AUTO stopping predicate before the label is written and record guarded numerical aborts separately. | No step, label, restart or point is changed. The new API 31 query reports a reason for the last run. |
| `delay_handle.c`, embedding option setter | Changing the integration step in a loaded delay model could wrap the old history grid too early. The original interactive step editor already resized the grid. | Allocate the replacement history with the new step and maximum delay, then retire the previous allocation. | Runtime refinement of a linear ramp now returns the exact delayed position. The arithmetic for a fixed grid stays the same. |
| `integrate.c`, `main.c`, `gear.c` | Silent integration reported success after solver failures, including Gear's repeated local-error rejection at first order. Finite stored samples could describe only part of the requested run. | Propagate the batch outcome and preserve the first failure in a range. Report Gear's rejected step and scaled error before restoring its history. | The solver arithmetic and stored trajectories are unchanged. The batch executable exits with code 3 on incomplete integration. |
| `autlib1.c`, `fnspbv()` | The collocation pencil could put the transverse Floquet multiplier of a planar cycle on the wrong side of +1. The Linux Morris–Lecar run reported 0.999837 at periodic point 224. An independent periodic solve gives 1.001657 on that small cycle. | Integrate the Jacobian trace on the accepted orbit with AUTO's mesh and quadrature for ordinary two-state autonomous periodic continuation. Keep the deflated phase estimate for AUTO's accuracy check. | The Windows benchmark changes 32 periodic stability signs. All 2,049 parameter values, extrema, norms, periods, types and labels match their previous values. The general multidimensional Floquet solver remains in use. |
| `autevd.c`, `diagram.c`, `auto_nox.c` | A periodic restart inherited the last equilibrium's spectrum because the diagram saved its initial row before AUTO calculated new multipliers. | Attach each measured spectrum only to its own branch and point. Mark missing components as NaN, including initial rows in older saved diagrams, and omit them from the stability plot. | Actual measured spectra survive save/load. Initial points and runs with detection disabled explicitly have no measurement. |
| `auto_nox.c` `do_auto()`, `autlib1.c` `newlab()` | A new start (steady states, orbits, a BVP) overwrites the `.s` file, AUTO's restart data, even when the diagram is kept (`auto_new_ss()` has the `APPEND` for that commented out), and reads an empty `fort.3`, so it numbers its labels and its branch from 1 again. **A diagram of two runs had two points labelled 2, and the first run's points could not be continued**: their label reached the second run's point, or no restart data at all (found while writing the `auto reset` reference page) | Three switches that the C API sets before each run when the diagram is kept: append to the `.s` file, and the diagram's highest label and branch as floors for `newlab()`. They are 0 in XPPAUT's own runs | Labels and branches no longer repeat, and every labelled point continues from its own data |
| `integrate.c` `init_ar_ic()` | `ar_ic[i].var[i]=0` writes past the 20-byte `var` field for `i >= 20` (found with `-fsanitize=bounds-strict`) | `var[0]` | None: it only wrote zeros into zero-initialised memory |
| `gogoauto.c` `go_go_auto()` | Windows text mode could move the restart reader to the wrong record when it sought backwards through `fort.3`. | Open `fort.3` in binary mode. The embedding also reads `.auto` archives in binary mode and writes native line endings to the extracted restart file. | LF and CRLF archives preserve the same numeric records and labels. |
| `auto_nox.c` `close_auto()` | `fort.8` is never closed before it is renamed to `model.s`. POSIX renames the open file and leaves its tail unflushed; Windows cannot rename it at all, so the `.s` restart file was missing | Close `fort.8` first | `.s` files are complete on every platform |
| `auto_nox.c` `renamef()` | On Windows `rename()` fails when the target exists | Remove the target first (Windows only) | Repeated AUTO runs update `.b`/`.d`/`.s` |
| `extra.c` `add_export_list()` | `malloc(strlen(s))` then `strcpy()`: one byte too few for the terminating zero, so **every model with an `export` statement corrupts the heap**. On Linux, glibc aborts (`buffer overflow detected` in fortified builds, `free(): invalid pointer` or a crash later); Windows does not notice (found with AddressSanitizer) | `malloc(strlen(s)+1)` | Models with `export` (the `efm` family, `koho`, `minode`, `tstdll`) run on Linux. Output unchanged on Windows |
| `simplenet.c` `evaluate_network()` | The delayed networks `delmmult` and `delsparse` pass `get_delay()` an index into `variables[]`, where `t` is entry 0, but `get_delay()` expects the 0-based ODE index (the parser's `delay()` passes `variable-1`). So **each term used the delayed value of the next variable, `u[j+1]`, instead of `u[j]`**, and the last one read past the delay buffer (found with AddressSanitizer on `tstdel.ode`) | Subtract 1 | Changes results for models that couple through `delmmult` or `delsparse`: they now compute what XPPAUT's documentation says. The examples set the coupling to 0, so their output is unchanged |
| `simplenet.c` `add_spec_fun()` | The message printed when a `delmmult` network is added has one `%s` too few for its arguments, so the `%s` for the delay name received `indname`, which `delmmult` never sets: **an uninitialised string was printed** (found with Valgrind on `tstdel.ode`) | Drop the extra argument | None: only the text of a log message changes |
| `form_ode.c` `read_a_line()` | When a model file ends without `done`, the last `fgets()` reads nothing and the line buffer is used as it was: uninitialised, or in practice often still holding the previous line, **which is then parsed a second time**. When it came out empty, the code read `s[-1]`, the byte before the buffer, and could overwrite it (found with AddressSanitizer and Valgrind on `hedge.ode` and `osc.ode`) | Treat end of file as an empty line; check the line is not empty before looking at its last character | All example models give the same output. Broken models can report a different error: `hedge.ode` (`x'=` with nothing on the right) used to fail with a spurious "duplicate" from re-reading `y'=eps*x`, and now reports the empty right-hand side |
| `load_eqn.c` `set_option()` | Option names are matched by prefix and the shorter name is tested first, so `HISTLO2`, `HISTHI2`, `HISTBINS2`, `HISTCOL2` and `SPECCOL2` set `HISTLO`, `HISTHI`, `HISTBINS`, `HISTCOL` and `SPECCOL` instead: the second column of a 2-D histogram or cross spectrum could never be chosen in batch mode (found while checking XPP Lab's spectra against batch post-processing) | Test that the longer name does not match | Models that use these options get the histogram or spectrum they ask for; no example uses them |
| `aniparse.c` `add_ani_rline()` | A named colour is stored as `+index` where every other animation command stores `-index`, and a positive value is taken for a compiled colour formula. So `rline ...;$RED` evaluated a bogus formula; only `$BLACK` (index 0) worked (found while writing the animator) | Store `-index` | `rline` draws in the colour asked for |
| `form_ode.c` `find_ker()` | The exponent of a singular Volterra kernel, `int[mu]{...}`, is copied into a buffer without a terminating zero and read with `atof()`, which runs on into uninitialised stack. **Now and then mu picks up stray digits** (found with Valgrind; see `mlvolt.ode` below) | Terminate the buffer | Models with `int[mu]` give the same result on every run, the one they gave most of the time |
| `form_ode.c` `do_new_parser()` | After a line with no statements, the Markov clean-up tests `v`, which was never set (found with Valgrind) | Zero `v` first | None |
| `autlib1.c` `fnhbae()` | The eigenvalue array has `ndim` entries, `eig()` fills the first `ndm`, and `send_eigen()` reads all `ndim`, so XPPAUT's copy of the eigenvalues ends in uninitialised values (found with Valgrind) | `calloc` the array | None: XPPAUT uses only the first `NODE` eigenvalues, for stability |
| `form_ode.c` `compile_em()` | The name taken from an `init` statement goes into `char name[10]`, one byte short for a name of 10 characters, which XPPAUT allows. The terminating zero lands in the next buffer, `tmp`, and `convert(name,tmp)` then copies the name onto itself without end. **Optimised builds overrun the stack and crash; unoptimised ones carry on but silently drop the initial values after that name on the line** (found with ModelDB model 112079, `init ... inhibitedA=1.0, D=0.1, ...`) | Make `name` and `tmp` as long as a line | Models with 10-character names in `init` run, with every initial value set. Nothing else changes |
| `cv2.c` `end_cv()` | With `meth=cvode`, `integrate()` stops at once when `dt` is below `dtmin` and calls `end_cv()`, which frees CVODE's state. On a first run nothing was allocated yet, so **`N_VFree(NULL)` crashes**; `end_cv()` also left its pointers set, so a second call would free them twice (found with ModelDB model 136097, `dt=0.00001`, `dtmin=0.0001`) | Free only what is allocated, and clear the pointers | These models stop with "Integration not completed", as XPPAUT intends, instead of crashing. Nothing else changes |
| `extra.c` `add_export_list()` | When the library named by an `export` statement cannot be loaded, `my_fun()` leaves the output array alone, and `do_in_out()` copies it into the exported variables at every step. The array comes from `malloc()`, so **those variables take whatever the heap held**: usually zero, but not always (found when `efmx.ode`, `getfrefm.ode`, `koho.ode`, `tstdll.ode` and others came out different from run to run in a checkout without their `.so` files) | `calloc` the array | Exported outputs of a missing library are always zero, the value they had in the recorded outputs |
| `volterra2.c` `volterra()`, `init_sums()`, `volt_step()` | `allocate_volterra()` allocates the history `Memory[]` only when the model has integrals (`NKernel > 0`), but the Volterra method reads and writes it for every model. So **choosing `meth=volterra` for a model without integrals crashes XPPAUT** on the first step, on every platform (found with XPP Lab's parity check, `tests/parity.py`, on `lecar.ode`; unmodified XPPAUT crashes the same way in batch mode) | Without integrals, keep no history | Such models run: the method is then the implicit trapezoidal rule (on `lecar.ode` within 5e-4 of RK4 at dt = 0.05, and 4 times closer at dt = 0.025). Models with integrals are unchanged |
| `diagram.c` `save_diagram()`, `auto_nox.c` `save_auto_numerics()`, `save_auto_graph()` | AUTO > File > Save diagram writes the diagram's points with `%g` and `%f`, and AUTO's settings with `%g`. So **a diagram loaded back has 6 significant digits, and its eigenvalues 6 decimals**: a small eigenvalue reads back as 0, and the settings (DS, Par min and max) come back rounded (found while adding saving and loading diagrams to XPP Lab) | Write every number with `%.17g`; the loaders read `%lg`, so both XPPAUT and XPP Lab read old and new files | A loaded diagram is the one saved. Stability, kept in the sign of an integer, was not affected; continuing from a loaded label, which uses AUTO's restart data, neither |
| `autlib5.c` `inho()` | `blhme_1.ieigc`, the flags that tell `eigho()` whether it has seen an eigenvector before (tested against 0), is allocated with `malloc` and never set, so **a homoclinic or heteroclinic start branches on uninitialised memory** and may keep the wrong sign for an eigenvector (found with Valgrind running the homoclinic test) | Set both flags to 0, as `beyn_1.iflag` already is | Homoclinic starts give the same result on every run. No example model uses homoclinic AUTO, so the golden outputs are unchanged |
| `load_eqn.c` (opening the model), `form_ode.c` `do_new_parser()` callers (`include` files) | Windows `fopen()` interprets a UTF-8 model or include filename such as `lécar.ode` using the ANSI code page (#72) | Open these paths through the embedding layer's `xpps_fopen()` | The embedding API reads model and include files by their UTF-8 names |
| `comline.c` `if_needed_load_set()`, `parserslow2.c` `add_file_table()`, `tabular.c` `load_table()` | Windows `fopen()` also misreads UTF-8 settings and table names. The table parser strips every non-ASCII byte from its filename before reaching the filesystem (#338) | Route both embedded opens through `xpps_fopen()`, preserve UTF-8 bytes for embedded file tables, and check the pathname against its destination size. The Python loader passes the filesystem-encoded path for `-setfile` | Direct C and Python regressions load a genuine inverted-pendulum settings snapshot and an external table from a Unicode directory. The table-driven solution matches its analytical value at every stored time |

### How `mlvolt.ode` came to give different results from run to run

In unmodified XPPAUT, a few runs in a hundred of `ode/mlvolt.ode` give a
trajectory that is wrong from the first output step. The cause is the
`find_ker()` bug above: the kernel `int[.5]{...}` has a singular exponent
μ = 0.5, read with `atof()` from a buffer that was never terminated. When
the stack byte after the `5` happened to be a digit, μ became `.57...`
instead. Filling the stack with zeros or a fixed pattern always gave the
usual result, which is why that probe found nothing. Valgrind named the
line. With the fix, 150 runs in a row are identical; without it, 4 of 150
differed, each one differently.

## Behaviour that changes only when embedded

The embedded data browser tracks when its output table is reset, refreshed
or replaced. API 28 uses this revision to associate solver diagnostics
with the retained integration. The counters do not take part in solver
calculations or change stored values.

These guards are active only under the library API (`xpps_embedded`).
Standalone builds behave exactly like XPPAUT.

- Dialog primitives (`pop_up_list`, `two_choice`, `respond_box`,
  `do_string_box`, `new_string`, `get_dialog`, `get_mouse_xy`, `rubber`)
  take their answers from a queue instead of waiting for input. Under the
  null X server they would otherwise spin forever.
- `exit()` returns to the API call instead of ending the process. In
  XPPAUT itself, an AUTO failure such as the singular matrix in `ge()`
  closes the whole program.
- Inside a continuation, `exit()` ends only that continuation
  (`go_go_auto_guarded()` in `gogoauto.c`, called from `do_auto()`): AUTO's
  files are closed, `close_auto()` runs as after a normal run, and the
  points computed so far stay in the diagram. Before this guard, the
  "Division by Zero, exiting" of `ge()` at a singular matrix left the engine
  unusable until the model was loaded again. That happened in 7 example
  models (`chemotax`, `forcpend`, `kohonen`, `phsmod`, `phssimp`, `torus`,
  `waterwheel`), and in XPPAUT it closes the program.
- The `@ logfile=...` option is ignored: the log goes to the API
  (`xppe_log()`, the app's Command Window) instead of a file.

## Open

### The delay interpolation duplicates its leftmost history value

In `delay_handle.c:get_delay`, the cubic interpolant uses four distinct
abscissae, but `n0=n1` supplies the same history value for its first two
ordinates. For the manufactured history `x(t)=t`, an integer-step delay
reproduces the line. A half-step-offset delay returns a value too large by
`DT/16`, the error predicted by the Lagrange weights. Five refinements
reproduce the linear error law. The shipped cavity also has an initial
field discontinuity and sensitive mechanical feedback. The linear-history
control isolates an error in the interpolator but cannot assign the entire
late cavity discrepancy to it. [Cavity experiments](design/trajectory-differences.md#optical-cavity-history-and-convergence)

The opt-in `DDEHIST=1` mode uses the tagged 8.4.2 timestamp and four
distinct history samples. The original model setting remains available
as `DDEHIST=0`. [Stage-relative interpolation and comparisons](development/upstream-qualification.md#delayed-history)

### Any backslash continues a line, even in a comment

The documentation says lines "can be continued with the standard backslash
character". `read_a_line()` in `form_ode.c` treats a backslash *anywhere*
in a line as a continuation: it cuts the line there and appends the next
one. A comment that contains one, such as `# ghat \equiv 0`, therefore
swallows the line after it. In ModelDB model 185334 that line is an
equation, so XPPAUT finds 8 equations for 9 boundary conditions and stops.
XPP Lab keeps this behaviour, since changing the continuation rule could
change how other files parse; see [ModelDB models](development/modeldb.md).

### AUTO leaves the parameters at its last trial values

XPPAUT's AUTO interface writes each of AUTO's trial parameter values into
the model before evaluating it, and keeps the last one when AUTO stops.
That value can be anything:

- **NaN**, when AUTO's Newton steps diverge and it stops with MX. That
  happens at once for `coaster2D.ode`, whose steady states are not isolated
  (`X`, `Z` and `L` can rest at any value).
- **A value far outside the window**, when a step jumps: `6x6.ode` on Windows left
  `a = -1.27e6`, since AUTO checks Par min/max only after the step.

Every later run of the model is then garbage, and a second continuation
starts from it. Found from a user report (issue #8). Running AUTO on every
example model and parameter, as the app's *Follow steady states* does,
showed NaN or infinity left behind in 103 runs of 39 models: every roller
coaster, `duck`, `kepler`, `mlvolt`, `pend-cart1`, the Rössler models and
more.

XPP Lab leaves `auto_nox.c` alone. The engine API's `xppe_auto_run()`
puts the parameters back to the values they had before the run. The
diagram and AUTO's restart data keep every point, and grabbing a point
still moves the model onto it. The app's bifurcation plot fits its axes to
the points inside the window AUTO was asked to cover, so a stray end point
no longer sets the scale.

### The Liapunov exponent is computed from the single-precision stored run

`hrw_liapunov()` in `adj2.c` (stocHastic > Liapunov, also with a Range)
integrates each output step again from the stored point, moved by
`NEWT_ERR` (`JAC_EPS`, 0.001), and compares the result with the next
stored point. XPPAUT stores runs as `float`, times included. Once the time
or a variable is large, the rounding of the stored values and of the step
length is comparable to the perturbation, and the exponent is wrong:
`lorenz.ode` to t = 1000 gives 7.6 (the exponent is about 0.9), `vdp.ode`,
a limit cycle, to t = 5000 gives -2.5, and a chaotic forced pendulum run
for 1500 periods of its force (to t = 14000) gives -0.185 instead of about
0.11. A folded variable (`fold=`) jumps by its period at every turn: the
same pendulum with `fold=th` gives 1.47. Several methods make it worse
even for short runs (Lorenz to t = 200 after a transient of 20: 42 with
`gear`, 57 with `2rb`, 189 with `adams`, 110 with `cvode`, against 0.88
with `rk4`). `one_step_int()` is called with `istart = 1`, which `gear()`
takes as "continue", and with CVODE every step allocates new memory
without freeing the old.

XPP Lab leaves `adj2.c` alone. The engine API's `xppe_lyapunov_integrate()`
applies the same method during an integration from the initial
conditions, in double precision, starting each method afresh at each step;
the app, Python's `Model.lyapunov()` and the MCP server use it.
`xppe_lyapunov()` and `Model.lyapunov(stored=True)` still give XPPAUT's
number.

### The Volterra history has room for 50 variables

`parserslow2.c` defines `double *Memory[MAXKER]` (50 entries), while
`volterra2.c` declares it `extern double *Memory[MAXODE]` and fills one
entry for every variable, fixed variable and Markov variable. A model with
integrals and more than 50 of those together would write past the array.
No example comes near that; it was found while fixing the crash above and
has not been seen to happen.

### Compiler warnings that may be real bugs

- `auto_nox.c:2393`: argument 2 of `do_auto` is given a pointer where an
  integer is expected.
- `auto_nox.c:1231`: a self-comparison that is always false.
- `auto_nox.c:1116`, `1187`: `x`, `y1` and `y2` may be used uninitialised.
- `auto_x11.c:793`: `dx` and `dy` are used uninitialised (GUI code).
- `simplenet.c:301`, `comline.c:481`, `gogoauto.c:525`: functions declared
  to return a value can fall off the end without returning one.
