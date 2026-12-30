/*
 * xppe.h - the XPPAUT engine API.
 *
 * One loaded engine image holds one model, because XPPAUT keeps its state
 * in global variables. To work with several models, or to load a second
 * model, load another copy of the engine library (libxpp does this for
 * you; see xpp.h).
 *
 * Every call returns XPPE_OK (0) or a negative XPPE_ERR_* code. Text that
 * the engine printed during the last call is available from xppe_log().
 * If the engine hits a fatal error (where XPPAUT would have exited), the
 * call returns XPPE_ERR_FATAL and the image refuses further work: load a
 * fresh copy.
 */
#ifndef XPPE_H
#define XPPE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#if defined(_WIN32) && defined(XPPE_BUILD_SHARED)
#define XPPE_API __declspec(dllexport)
#elif defined(__GNUC__) && defined(XPPE_BUILD_SHARED)
#define XPPE_API __attribute__((visibility("default")))
#else
#define XPPE_API
#endif

#define XPPE_API_VERSION 38

enum {
  XPPE_OK = 0,
  XPPE_ERR_STATE = -1,   /* no model loaded, already loaded, or broken */
  XPPE_ERR_LOAD = -2,    /* the model file could not be read or parsed */
  XPPE_ERR_FATAL = -3,   /* the engine aborted; this image is unusable */
  XPPE_ERR_NAME = -4,    /* no variable, parameter or option of that name */
  XPPE_ERR_RANGE = -5,   /* index or size out of range */
  XPPE_ERR_NUMERIC = -6, /* the computation did not converge or failed */
  XPPE_ERR_BOUND = -7    /* an integrated variable or auxiliary exceeded BOUND */
};

/* Name lists, for xppe_count() and xppe_name(). */
enum {
  XPPE_VARIABLES = 0,  /* state variables: ODEs/maps, then Markov variables */
  XPPE_PARAMETERS = 1, /* parameters declared with "par" */
  XPPE_COLUMNS = 2,    /* output columns: "T", variables, then auxiliaries */
  XPPE_SETS = 3        /* named parameter sets ("set" statements) */
};

XPPE_API int xppe_api_version(void);
XPPE_API const char *xppe_version(void);

/* Load a model file. options are extra XPPAUT command-line options, such
   as {"-setfile", "lecar.set"}; pass 0 and NULL for none. */
XPPE_API int xppe_load(const char *ode_path, int noptions,
                       const char *const *options);

/* Everything the engine printed during the last call (never NULL). */
XPPE_API const char *xppe_log(void);
/* A one-line description of the last error (never NULL). */
XPPE_API const char *xppe_error(void);

/* Source editing is independent of the loaded model. A source handle owns
   its bytes and history. Spans are half-open byte ranges and line numbers
   start at one. Source text is borrowed until the next accepted edit or free. */
typedef struct XppeModelSource XppeModelSource;
typedef struct { size_t start, end; } XppeSourceSpan;
typedef struct { XppeSourceSpan name, value; } XppeSourceField;
typedef struct {
  int kind;
  XppeSourceSpan span;
  size_t first_line, line_count, field_count;
} XppeSourceItem;

enum {
  XPPE_SOURCE_OPAQUE, XPPE_SOURCE_BLANK, XPPE_SOURCE_COMMENT,
  XPPE_SOURCE_DONE, XPPE_SOURCE_TRAILER, XPPE_SOURCE_DIFFERENTIAL,
  XPPE_SOURCE_MAP, XPPE_SOURCE_FIXED, XPPE_SOURCE_AUXILIARY,
  XPPE_SOURCE_PARAMETER, XPPE_SOURCE_INITIAL, XPPE_SOURCE_OPTION,
  XPPE_SOURCE_RESIDUAL, XPPE_SOURCE_SOLVE, XPPE_SOURCE_CONSTANT, XPPE_SOURCE_FUNCTION
};

XPPE_API int xppe_model_parse(const char *bytes, size_t length,
                              XppeModelSource **out);
XPPE_API void xppe_model_free(XppeModelSource *source);
XPPE_API const char *xppe_model_text(const XppeModelSource *source, size_t *length);
XPPE_API size_t xppe_model_items(const XppeModelSource *source);
XPPE_API int xppe_model_item(const XppeModelSource *source, size_t index,
                             XppeSourceItem *out);
XPPE_API int xppe_model_field(const XppeModelSource *source, size_t item,
                              size_t index, XppeSourceField *out);
XPPE_API uint64_t xppe_model_revision(const XppeModelSource *source);
/* Edit one existing numeric parameter, constant, initial condition, or integration
   option (DT, DTMIN, DTMAX, T0, TOTAL, TRANS, BOUND, TOL, ATOL, NOUT). Undo and redo
   use the same revision check. Return 1 if changed, 0 for a no-op or empty
   history, or an XPPE_ERR_* code. Rejected actions change nothing. */
XPPE_API int xppe_model_edit_number(XppeModelSource *source, uint64_t revision,
                                    int kind, const char *name, const char *value);
/* Replace a supported differential, map, fixed or auxiliary expression at
   a one-based line. Only the right-hand side changes. The result is a draft
   and must still pass XPPAUT's parser on load. Uses the same undo history. */
XPPE_API int xppe_model_edit_expression(XppeModelSource *source, uint64_t revision,
                                       size_t line, const char *expression);
/* Insert one supported declaration at the end of the editable source. */
XPPE_API int xppe_model_insert(XppeModelSource *source, uint64_t revision, const char *declaration);
/* Remove a named declaration when no other supported statement uses it. */
XPPE_API int xppe_model_remove(XppeModelSource *source, uint64_t revision, int kind, const char *name);
/* Replace supported references with the declared parameter literal and remove
   the definition as one source edit. Refusals report physical source lines. */
XPPE_API int xppe_model_inline_parameter(XppeModelSource *source, uint64_t revision, const char *name);
/* Rename a named definition and its unambiguous supported references. */
XPPE_API int xppe_model_rename(XppeModelSource *source, uint64_t revision, int kind,
                              const char *name, const char *replacement);
XPPE_API int xppe_model_undo(XppeModelSource *source, uint64_t revision);
XPPE_API int xppe_model_redo(XppeModelSource *source, uint64_t revision);

XPPE_API int xppe_count(int list);
XPPE_API const char *xppe_name(int list, int index);

/* Read a variable's initial condition, a parameter, or a numerical option
   (TOTAL, DT, T0, TRANS, BOUND, TOL, ATOL, CVODEOLD, DTMIN, DTMAX, NOUT, MAXSTOR,
   METH, DELAY, NEWT_TOL, NEWT_ITER, JAC_EPS, ...) or plot setting from the
   ODE file (XLO, XHI, YLO, YHI, XP, YP; for 3D also ZP, AXES (5 = 3D),
   VIEW_THETA, VIEW_PHI, XMIN ... ZMAX). Names ignore case. */
XPPE_API int xppe_get(const char *name, double *value);
/* Set an initial condition, parameter or option exactly as a "set"
   statement or an ODE-file "@" line would. value is text so that options
   like METH=stiff work. MAXSTOR is a positive integer in rows.
   Adjusting it leaves the current trajectory intact. Model variables
   and parameters take precedence over the storage option. */
XPPE_API int xppe_set(const char *name, const char *value);
XPPE_API int xppe_set_number(const char *name, double value);
/* API 36. Read a built-in option or write a numerical solver option
   even when its spelling is also a state or parameter name. As in
   xppe_set, pass METH, POIMAP and POIVAR by name. */
XPPE_API int xppe_get_option(const char *name, double *value);
XPPE_API int xppe_set_option(const char *name, const char *value);
/* Apply the named set from the model file. */
XPPE_API int xppe_apply_set(const char *set_name);

/* Integrate from the current initial conditions, exactly as XPPAUT's batch
   mode does. A numerical failure returns XPPE_ERR_NUMERIC, and a BOUND
   crossing returns XPPE_ERR_BOUND. xppe_error() describes the stop.
   xppe_rows() and xppe_column() can still read any retained prefix. An
   intentional model event is successful; xppe_halt_flag() identifies it. */
XPPE_API int xppe_run(void);
/* JSON diagnostics for the current ordinary xppe_run() output or, from
   API 37, xppe_manifold() output ("manifold" is "stable" or "unstable"
   and dt includes the direction of integration). For a manifold, pair_visible
   indicates whether the two initial states differ at output precision.
   From API 38 the stored displacements must also be accurate to 10%
   of the intended offsets. See pair_error and root_ratio below.
   NULL before
   a run, after another operation replaces the table, or for a range or
   ensemble. The engine owns the string; copy it to keep a snapshot.
   solver_time is the time recorded by the integrator, including a failed
   attempt. last_sample_time is the absolute time of the final retained sample,
   or null when no row was stored. The JSON snapshot can additionally
   identify the Poincare mode (0 ordinary, 1 section, 2 extrema, 3 return
   intervals), variable index, crossing sign and plane as poincare_mode,
   poincare_variable, poincare_sign and poincare_plane. history_required
   identifies runs that require past states for a restart. Read optional
   fields by name when supporting older libraries. Since API version 28. */
enum { XPPE_RUN_COMPLETED, XPPE_RUN_EVENT, XPPE_RUN_SECTION, XPPE_RUN_BOUND, XPPE_RUN_FAILED };
typedef struct {
  double requested_end_time, solver_time, last_sample_time; /* NAN if no last sample */
  int status, event, samples;
} XppeRunInfo;
/* info may be NULL. C callers can also read times and status directly. */
XPPE_API const char *xppe_run_diagnostics(XppeRunInfo *info);
XPPE_API int xppe_rows(void);
/* Copy output column col (0 = time) into out, which holds n values.
   Returns the number of values copied. col = -1 always gives time, even
   when the model's "only" statement leaves time out of the columns. */
XPPE_API int xppe_column(int col, double *out, int n);
/* Start the next run where the last one ended (Initial conds > Last): the
   final state, in double precision, becomes the initial condition. */
XPPE_API int xppe_ic_last(void);
/* Initial conds > Shift: as xppe_ic_last(), and T0 becomes the time the
   last run ended, so that the time goes on (it matters for models that
   depend on t). Since API version 5. */
XPPE_API int xppe_ic_shift(void);
/* Initial conds > File: read the initial conditions from a text file, the
   first numbers in it, one per ODE variable in order (as XPPAUT reads
   them; commas and semicolons may separate them too). Returns the number
   of values read; a file with fewer numbers than variables changes nothing
   and gives XPPE_ERR_RANGE, one that cannot be opened XPPE_ERR_LOAD. Since
   API version 5. */
XPPE_API int xppe_ic_file(const char *path);
/* Initial conds > formUla: give a variable ("V") or a range of them in
   XPPAUT's array form ("u[1..20]") the value of a formula in the model's
   parameters and functions. In the array form, [j] in the formula stands
   for the index ([j+1] and [j-1] work too), so "u[1..20]" with
   "sin(2*pi*[j]/20)" sets u1 ... u20. A variable named in the formula is
   its initial value as it was before the call ("W" with "V/10"), not what
   the last run left. Returns the number of values set; a name that is not
   a variable, or a formula XPPAUT cannot evaluate, changes nothing. Since
   API version 5. */
XPPE_API int xppe_ic_formula(const char *target, const char *formula);

/* Numerics > stocHastic > Compute: run the model `trials` times (at least
   2) from the same initial conditions, the random numbers of wiener and
   ran() going on from run to run, and keep the mean and the variance of
   every output column at each time, as XPPAUT's batch mode computes them
   with @ stoch=1 (in single precision). Returns the number of rows; the
   last run stays as the current run. It uses XPPAUT's range options
   (RANGEOVER, RANGESTEP, ...), which keep the values it gives them. Since
   API version 6. */
XPPE_API int xppe_ensemble(int trials);
/* Column col of the last ensemble, numbered as for xppe_column(): its mean
   (which = 0) or its variance (which = 1). Since API version 6. */
XPPE_API int xppe_ensemble_column(int col, int which, double *out, int n);

/* Newton's method for an equilibrium starting from x (length = number of
   ODE variables). On success x holds the equilibrium and re/im the
   eigenvalues of the Jacobian there. */
XPPE_API int xppe_equilibrium(double *x, double *re, double *im);

/* API 33. Check an existing XPPAUT root and its raw spectrum at the
   current parameter values. x, re, im and the two separate output arrays
   have NODE entries. The second spectrum uses the Ridders linearization,
   checked at two central difference scales. With XPPE_EQ_EVIDENCE doubles,
   only the supplied point is tested. With XPPE_EQ_POINT + NODE doubles
   or more, also retain the original checks and optionally verify a nearby
   root with XPPAUT rooter() when only the residual or correction blocks
   the stability decision. The spectral cluster warning is retained.
   A nonzero drift identifies a separate verified state at XPPE_EQ_POINT.
   The original root and spectrum stay untouched. Unavailable fields are NaN.
   XPPE_EQ_RCOND concerns the root equations. XPPE_EQ_CONDITION also
   covers a sensitive spectrum at sampled stability-boundary shifts.
   XPPE_OK reports completion of the check, not a stability verdict.
   Read the flags. Only XPPE_EQ_CLUSTER alone permits a stability count
   with the individual spectral types unresolved. These checks are
   empirical screens, not enclosures of the mathematical eigenvalues.
   Stop-only flags are screened near the equilibrium. The verdict applies
   to the local flow before a stop. State and parameter resets are excluded. */
enum {
  XPPE_EQ_UNSUPPORTED = 1, XPPE_EQ_RESIDUAL = 2, XPPE_EQ_CORRECTION = 4,
  XPPE_EQ_CONDITION = 8, XPPE_EQ_NEUTRAL = 16, XPPE_EQ_DISAGREE = 32,
  XPPE_EQ_CLUSTER = 64, XPPE_EQ_NUMERIC = 128
};
enum {
  XPPE_EQ_FLAGS, XPPE_EQ_RESIDUAL_INF, XPPE_EQ_SCALED_RESIDUAL,
  XPPE_EQ_SCALED_CORRECTION, XPPE_EQ_RCOND, XPPE_EQ_RAW_DIFFERENCE,
  XPPE_EQ_REPEAT_DIFFERENCE, XPPE_EQ_BAND, XPPE_EQ_MARGIN, XPPE_EQ_STABLE,
  XPPE_EQ_UNSTABLE, XPPE_EQ_SEPARATION, XPPE_EQ_EVIDENCE,
  XPPE_EQ_RAW_FLAGS = XPPE_EQ_EVIDENCE, XPPE_EQ_RAW_RESIDUAL,
  XPPE_EQ_RAW_SCALED_RESIDUAL, XPPE_EQ_RAW_CORRECTION, XPPE_EQ_RAW_RCOND,
  XPPE_EQ_DRIFT, XPPE_EQ_POINT
};
XPPE_API int xppe_equilibrium_check(const double *x, const double *re, const double *im,
                                    double *checked_re, double *checked_im,
                                    double *evidence, int len);

/* The right-hand side of the ODEs at time t and state x (one value per
   ODE variable). For maps it is the next state. */
XPPE_API int xppe_rhs(double t, const double *x, double *dxdt);

/* The output columns (as xppe_name(XPPE_COLUMNS, i) names them: T, the
   variables, the auxiliaries) at time t and state x (one value per ODE
   variable; Markov variables take their initial values), computed as
   XPPAUT computes a stored row. out holds n >= xppe_count(XPPE_COLUMNS)
   values. Returns the number of columns written. Since API version 8. */
XPPE_API int xppe_columns_at(double t, const double *x, double *out, int n);

/* Global flags, the model's "global sign condition {events}" lines, in
   their order. xppe_flag_condition() gives flag i's condition as written
   (NULL if there is no such flag) and its sign: 1 when the condition
   crosses zero going up, -1 going down, 0 either way. xppe_halt_flag()
   tells which flag stopped the last xppe_run() or xppe_manifold() run by a
   halting event ({arret=1}): its number counted from 1, or 0 when the run
   was not stopped by a flag. Since API version 8. */
XPPE_API int xppe_flag_count(void);
XPPE_API const char *xppe_flag_condition(int i, int *sign);
XPPE_API int xppe_halt_flag(void);

/* Nullcline of variable `which` (0: the x-variable, 1: the y-variable) in
   the plane of ODE variables ix and iy (0-based) over the given window, on
   a grid x grid mesh, by XPPAUT's own contouring. API 38 uses the
   displacement F_i(x)-x_i for maps and rejects incomplete internal
   contours and nonfinite fields. Flow contours use f_i(x). Writes up to
   max_segments line segments as (x1, y1, x2, y2) quadruples and returns
   their number. */
XPPE_API int xppe_nullcline(int which, int ix, int iy, double xlo, double xhi,
                            double ylo, double yhi, int grid, float *segments,
                            int max_segments);

/* Stable and unstable manifolds of a saddle. After xppe_equilibrium() finds
   a saddle with a one-dimensional stable or unstable direction, there are
   xppe_manifold_count() branches (two per direction). xppe_manifold(k)
   integrates branch k (backward in time for stable branches) and leaves it
   as the current run; *type is +1 for unstable, -1 for stable.
   Maps provide only forward unstable directions. Missing or inaccurate
   inverse iterations yield no branch for that direction. Recompute the
   saddle after another root search, or a method, parameter or step change.
   From API 38, use the checked point and extrapolated Jacobian on the
   supported models. Diagnostics include pair_error and root_ratio with
   the same definitions as for xppe_shoot_starts() below. */
XPPE_API int xppe_manifold_count(void);

/* API 38. After xppe_equilibrium(), get both starts for each selected
   real right eigendirection of the checked root. Flows can use either
   sign. A map only offers forward iterates for abs(multiplier) > 1.
   eps is the Euclidean length of the requested offset. Supply n rows
   of XPPE_SHOOT_START + 2*n doubles for n variables (up to 32).
   Returns the number of directions, zero if none, or a negative error.
   Each row contains the eigenvalue, the scaled root correction divided
   by the scaled offset, the worst relative displacement error in the
   binary32 output, then the two n-vectors (+ before -). Output error
   above 0.1 means the starting pair is poorly represented. */
enum { XPPE_SHOOT_UNSTABLE, XPPE_SHOOT_STABLE, XPPE_SHOOT_BOTH };
enum { XPPE_SHOOT_RATE, XPPE_SHOOT_ROOT_RATIO, XPPE_SHOOT_OUTPUT_ERROR, XPPE_SHOOT_START };
XPPE_API int xppe_shoot_starts(double eps, int directions, double *out, int length);
/* A branch stopped by BOUND retains its points and returns XPPE_ERR_BOUND. */
XPPE_API int xppe_manifold(int k, int *type);

/* Equilibria as a parameter changes (XPPAUT's Sing pts > Range): for each
   of the n values in turn, the parameter takes it and Newton's method
   starts from the last equilibrium found (the first time from guess, one
   value per ODE variable). Result table: the parameter, each variable,
   then "unstable" and "stable", the numbers of eigenvalues with positive
   and negative real parts (for maps, outside and inside the unit circle).
   A row where Newton's method failed holds NaN after the parameter. The
   parameter is restored afterwards. Since API version 3. From version
   34, if a generated label in either range or the parameter locus has
   the same name as the parameter or state (ignoring case), the generated
   label alone gains an "xpplab_result_" prefix. */
XPPE_API int xppe_equilibrium_sweep(const char *parameter, const double *values,
                                    int n, const double *guess);
/* API 34. Same searches, guesses and raw columns. Append the evidence
   at each parameter before advancing to the next root. Offset each
   XPPE_EQ_* field by NODE + 3. This includes XPPE_EQ_POINT + j for
   each checked coordinate. The verified point is never carried into the
   next search. Failed searches have NaN in every column except the input.
   A finite raw root with NaN checked counts has unresolved stability.
   Markov states have no equilibrium equation and are unsupported. */
XPPE_API int xppe_checked_equilibrium_sweep(const char *parameter, const double *values,
                                            int n, const double *guess);
/* Root locus over a parameter: the same steps as xppe_equilibrium_sweep()
   for steps values evenly from from to to (the last exactly to), keeping
   the eigenvalues at each equilibrium. Each step's eigenvalues are put in
   the order that follows on from the last good step (the closest pairs
   first), so that a column follows one eigenvalue. Result table: the
   parameter, each variable, then re1, im1, re2, im2, ...; NaN after the
   parameter where Newton's method failed. The parameter is restored
   afterwards. Since API version 11. */
XPPE_API int xppe_parameter_locus(const char *parameter, double from, double to,
                                  int steps, const double *guess);

/* Every equilibrium Newton's method finds from `guesses` random starting
   points in a box (XPPAUT's Sing pts > Monte Carlo): lo and hi give the
   box's edges, one value per ODE variable. Two equilibria closer than
   `tolerance` (the sum of the absolute differences) count as one. Returns
   how many were found, at most 400; xppe_found_equilibrium(i, ...) gives
   equilibrium i and the eigenvalues there. The random numbers come from
   XPPAUT's generator, so the same calls find the same equilibria. Since
   API version 3. */
XPPE_API int xppe_find_equilibria(int guesses, double tolerance,
                                  const double *lo, const double *hi);
XPPE_API int xppe_found_equilibrium(int i, double *x, double *re, double *im);

/* ---- Linearisation and control ------------------------------------------
 *
 * The linear system dx' = A dx + B du around a point of the model, for
 * control design. Matrices are row-major. Since API version 7.
 */

/* Linearise the right-hand side at the state x (one value per variable,
   n = xppe_count(XPPE_VARIABLES), at t = 0; Markov variables get zero rows
   and columns). A (n x n) receives the Jacobian, B (n x ninputs) the
   derivatives with respect to the parameters named in inputs, one column
   each. They are central differences extrapolated to zero step (Ridders'
   method, from three starting steps, each entry keeping the estimate with
   the smallest error), so no step has to be chosen; A_error and B_error
   (either may be NULL) receive those error estimates. step > 0 takes a
   single central difference with that relative step instead, and the
   errors are NaN. For a map, A and B are the derivatives of the map. The
   parameters keep their values. */
XPPE_API int xppe_linearize(const double *x, int ninputs,
                            const char *const *inputs, double step, double *A,
                            double *B, double *A_error, double *B_error);
/* The eigenvalues of the n x n matrix a, by XPPAUT's own routine (EISPACK's
   orthes and hqr, as Sing pts uses), in the order it finds them. */
XPPE_API int xppe_eigenvalues(int n, const double *a, double *re, double *im);

/* Rightmost distinct characteristic roots from supplied (m+1) row-major
   n*n matrices A0,A1,...,Am and m positive lags, without loading a model.
   1 <= n <= 16, 0 <= m <= 32, 10 <= mesh <= 40, n*(mesh+1) <= 256
   for m>0. ev has 2*requested slots [re,im,...], polished has requested
   slots. positive counts distinct candidates with Re>1e-9, including
   those outside the requested output. An infinite spectrum is sampled.
   No output arrays are modified on failure. */
XPPE_API int xppe_delay_roots(int n, int m, const double *matrices, const double *lags,
                              int mesh, int requested, double *ev, int *polished,
                              int *found, int *positive);
/* The eigenvector of the n x n matrix a for its real eigenvalue lambda, by
   XPPAUT's inverse iteration (get_evec in gear.c, which Sing pts uses to
   draw invariant sets), scaled to unit length. Its sign is whatever the
   iteration gives. Since API version 8. */
XPPE_API int xppe_eigenvector(int n, const double *a, double lambda, double *v);
/* The controllability matrix C = [B, AB, ..., A^(n-1) B] of n states and m
   inputs (A n x n, B n x m): C is n x (n m). sv receives its n singular
   values, largest first. Returns the rank: the number of singular values
   above tol, or with tol <= 0 above max(n, n m) * 1e-8 times the largest
   (the derivatives are good to about 1e-10). With m = 0 the rank is 0 and
   nothing is written. */
XPPE_API int xppe_controllability(int n, int m, const double *A,
                                  const double *B, double tol, double *C,
                                  double *sv);
/* The feedback gain K (m x n) for which A - B K has the n poles re + i im
   (complex ones in conjugate pairs; for a map, inside the unit circle for
   a stable loop). With one input it is Ackermann's formula, the only gain
   there is; with several, the method of Kautsky, Nichols and Van Dooren,
   which spends the spare inputs on well-conditioned eigenvectors (a pole
   may then be repeated up to m times). Refuses, with XPPE_ERR_NUMERIC, a
   pair (A, B) that is not controllable by xppe_controllability()'s rank.
   Since API version 10. */
XPPE_API int xppe_place_poles(int n, int m, const double *A, const double *B,
                              const double *re, const double *im, double *K);
/* The closed-loop model: the .ode text source with each of the m inputs
   taken off its parameter line (p, par, param or parameters) and defined
   instead as the fixed variable u = u0 - K (x - x*), where x are the n states
   (their names in states) and x* the point. The laws use only the states, so
   they stand first, after the comments that open the file, and every fixed
   variable that uses an input sees them; a law longer than XPPAUT reads on
   one line is written as partial sums (fixed variables named kf1a1, kf1a2,
   ..., with x's added to kf if the model has such names). The rest of the
   text is kept. Writes at most size bytes of the text, ending with a NUL, to
   out (size 0 writes nothing) and returns the text's full length, like
   snprintf; or an error: XPPE_ERR_NAME for an input not on a parameter line,
   XPPE_ERR_RANGE for one on a line continued with a backslash. Since API
   version 10. */
XPPE_API int xppe_closed_loop(const char *source, int m,
                              const char *const *inputs, const double *u0,
                              int n, const char *const *states,
                              const double *x, const double *K, char *out,
                              int size);
/* Root locus over a gain: the eigenvalues of A - g B K (K m x n) for steps
   gains g evenly from from to to (the last exactly to), written to gains
   (may be NULL) and to re and im, steps x n each, row by row. Each row is
   put in the order that follows on from the row before (the closest pairs
   first), so that a column follows one eigenvalue. Since API version 11. */
XPPE_API int xppe_gain_locus(int n, int m, const double *A, const double *B,
                             const double *K, double from, double to, int steps,
                             double *gains, double *re, double *im);
/* Optimal control (the linear-quadratic regulator): the gain K (m x n) of
   the feedback du = -K dx that minimises the integral of dx^T Q dx +
   du^T R du (discrete != 0: a map, the sum over its steps), with Q (n x n)
   symmetric and R (m x m) symmetric positive definite. P (n x n, may be
   NULL) receives the stabilising solution of the Riccati equation, from
   the matrix sign function of the Hamiltonian (continuous) or the
   doubling algorithm (discrete). Refuses, with XPPE_ERR_NUMERIC, a problem
   whose solution does not stabilise A - B K (an unstable mode the inputs
   cannot move, or that Q does not see). Since API version 12. */
XPPE_API int xppe_lqr(int n, int m, const double *A, const double *B,
                      const double *Q, const double *R, int discrete,
                      double *K, double *P);

/* ---- Data analysis --------------------------------------------------------
 *
 * XPPAUT's Numerics > stocHastic tools and Numerics > Averaging, applied
 * to the current run by XPPAUT's own routines. Columns are named as in the
 * data browser: "T", a variable or an auxiliary (names ignore case).
 *
 * The tools that produce a table leave it in the result table, read with
 * xppe_result_rows(), xppe_result_count(), xppe_result_name() and
 * xppe_result_column(). The run itself is not changed.
 */

/* Fourier series of a column over the run: freq, cos, sin (Fourier). */
XPPE_API int xppe_fourier(const char *column);
/* The same as amplitude and phase: freq, amplitude, phase (Power). The log
   reports a0 and the L2 norm. */
XPPE_API int xppe_power(const char *column);
/* Spectral density by Welch's method, windows of window_length points with
   50% overlap (Spec.dns): type 0 power spectral density of column, 1 cross
   spectrum and 2 coherence of column and column2. window: 0 square,
   1 Parzen, 2 Hamming, 3 Bartlett, 4 Hann. Result: freq, then power,
   cross or coherence. */
XPPE_API int xppe_spectrum(int type, const char *column, const char *column2,
                           int window_length, int window);
/* Histogram of a column in nbins bins from lo to hi, counting only the
   points where condition (an expression; "" for all) is nonzero: bin,
   count (Histogram). */
XPPE_API int xppe_histogram(const char *column, int nbins, double lo,
                            double hi, const char *condition);
/* Two-dimensional histogram of columns x and y: x, y, count (2D-hist). */
XPPE_API int xppe_histogram2d(const char *x, int nx, double xlo, double xhi,
                              const char *y, int ny, double ylo, double yhi);
/* Histogram of all pairwise differences of a column: difference, count
   (stAutocor). */
XPPE_API int xppe_autocorrelation(const char *column, int nbins, double lo,
                                  double hi);
/* Cross-correlation of two columns (the same column twice gives the
   autocorrelation) over about nbins lags, computed directly or (use_fft)
   by FFT: lag, correlation (Xcorrel). */
XPPE_API int xppe_correlation(const char *column, const char *column2,
                              int nbins, int use_fft);
/* Mean and standard deviation of a column (Mean). */
XPPE_API int xppe_mean(const char *column, double *mean, double *sd);
/* The largest Liapunov exponent along the current run (Liapunov). XPPAUT
   computes it from the stored run, which is in single precision, times
   included, so it goes wrong in long runs (Lorenz to t = 1000), for large
   or folded variables and with some methods; xppe_lyapunov_integrate()
   does not. */
XPPE_API int xppe_lyapunov(double *exponent);
/* The largest Liapunov exponent of a run from the initial conditions,
   computed during the integration in double precision by XPPAUT's method:
   a copy perturbed by eps (JAC_EPS when eps <= 0) is stepped along with the
   state by the current method, and after each output step (DT times NOUT)
   the log of its growth is added up and the copy put back at the distance
   eps. Steps before TRANS do not count; the integration stops where a run
   would stop, when a variable passes BOUND. The last run is left as it
   was. Refuses delay equations, Volterra integrals and noise (wiener,
   Markov variables). Since API version 9. */
XPPE_API int xppe_lyapunov_integrate(double eps, double *exponent);
/* Full finite-time QR spectrum from the current double-precision initial
   conditions. Transient is discarded; duration is measured, with QR at
   intervals <= interval. Flows use adaptive DP5(4) with atol=rtol=tolerance;
   maps use whole iterations and report natural logarithmic rates per iterate.
   Result columns: elapsed time (or iterations), lambda1..lambdaN in
   descending order at each sample, and mean_divergence for flows.
   Up to 1000 cumulative samples including the final one; failures clear
   this operation's table. See docs/development/lyapunov-spectrum.md. */
XPPE_API int xppe_lyapunov_spectrum(double duration, double transient,
                                    double interval, double tolerance);

/* The adjoint of the linearised equations along the current run, which
   must be exactly one period of a stable limit cycle (Averaging > New
   adjoint). Its column for a variable is the infinitesimal phase response
   curve to perturbations of that variable. Result: T, then one column per
   ODE variable. max_iterations and tolerance replace XPPAUT's defaults (20
   and 1e-3) when positive. */
XPPE_API int xppe_adjoint(int max_iterations, double tolerance);
/* The averaged interaction function H(phi) for weak coupling, after
   xppe_adjoint() on the same run (Averaging > Make H). coupling gives one
   formula per ODE variable, n of them; primed names such as V' stand for
   the other oscillator's variables. Result: phi, H, and for three or more
   columns also Hodd and Heven. */
XPPE_API int xppe_hfunction(int n, const char *const *coupling);
/* The asymptotic phase of the state x (one value per ODE variable), by
   forward integration (docs/design/isochrons.md, method A). Works on the
   cycle and adjoint of the last run, as xppe_hfunction() does: the run must
   still be the one-period run that xppe_adjoint() used. The state is stepped
   with the current method, one output step (DT times NOUT) at a time, until
   it is within delta of the stored cycle (a polyline through the stored
   points); the time taken is elapsed (a multiple of the output step). phase
   is theta/T in [0, 1), the point of the cycle the state ends up synchronised
   with, where phase 0 is the first stored point of the run (XPPAUT stores a
   point once |t| >= TRANS, so that is the first output time with |t| >=
   TRANS), with the correction Z(theta_c) . (end state - gamma(theta_c)) / T
   for the end state's distance from the cycle: its error is of order delta
   squared (plus the integration error and the spacing of the stored cycle),
   where without it is of order delta. phase or elapsed may be NULL. Refuses,
   with an error and no number (XPPE_ERR_STATE): no adjoint, a run that is not
   that period, or DT or NOUT changed since it; delays, Volterra integrals,
   noise and maps; global flags and folded variables (@ fold), which reset or
   fold the stored cycle but not the free integration. Also: delta <= 0 or
   tmax <= 0 (XPPE_ERR_RANGE); and a state that has not come within delta of
   the cycle by tmax or leaves BOUND, where the phase is undefined, near the
   boundary of the basin (XPPE_ERR_NUMERIC). A huge or infinite tmax means no
   limit in practice (the count of steps is capped at INT_MAX). The run is
   left as it was. Since API version 14. */
XPPE_API int xppe_asymptotic_phase(const double *x, double delta, double tmax,
                                   double *phase, double *elapsed);
/* The phase-reduced model of two weakly coupled copies of the model
   (docs/design/isochrons.md, method D), for the coupling formulas as in
   xppe_hfunction() (n of them, one per ODE variable). Works on the cycle and
   adjoint of the last run, which must still be the one-period run that
   xppe_adjoint() used. H is xppe_hfunction()'s column; H_odd and H_even are
   its columns when it returns them (more than two equations), else
   0.5 (H[k] -/+ H[m-1-k]) on the m stored points. Result table, m rows (the
   last is phase T, the period, the first point repeated): phase (time units,
   0 to T), Z_<var> for each ODE variable (the adjoint), H, H_odd, H_even,
   then locked and stable. The first rows of locked and stable list the locked
   states, the rest are NaN: locked is the phase difference phi = theta_2 -
   theta_1 in [0, T), where d phi/dt = -2 eps H_odd(phi), and stable is 1 if
   the state is stable for eps > 0 (H_odd'(phi) > 0) and 0 if it is unstable.
   They are the sign changes of H_odd, in increasing phi, each refined by
   secant steps on a periodic cubic through the grid values; 0 and T/2 are
   always among them (by symmetry), other zeros need an H_odd with more
   structure. Refuses, with an error and no table (XPPE_ERR_STATE): no
   adjoint (an unstable cycle has none), a run that is not that period, or DT
   or NOUT changed since it; delays, Volterra integrals, noise and maps; and
   what xppe_hfunction() refuses. The run is left as it was. Since API
   version 16. */
XPPE_API int xppe_phase_model(int n, const char *const *coupling);

/* Integrate the first-order phase difference on the supplied output times,
 * starting at observed[0]. H_odd has grid points over one period with the
 * duplicate endpoint omitted. Detuning and phase differences are in cycles
 * per time unit and cycles respectively. Both amplitude columns are optional.
 * The result is time, reduced, observed, phase_error, and any amplitudes. */
XPPE_API int xppe_phase_comparison(int nphase, const double *h_odd, double period,
                                   double strength, double detuning, int nrows,
                                   const double *time, const double *observed,
                                   const double *amplitude1, const double *amplitude2);

/* Find isolated zeros of the same periodic cubic drift as phase_comparison.
 * The table lists phase (0 to 1 cycle, including the repeated endpoint)
 * and drift (cycles/time). Its locked and stability columns list isolated
 * roots in increasing phase in [0,1), and +1 for a stable, -1 for an
 * unstable or 0 for a nonhyperbolic root. Shorter columns are NaN-padded.
 * Constant drift has no isolated roots, including when every phase is
 * stationary. Roots and slopes are classified before rounding drift to
 * binary64, so isolated locks can coexist with zero sampled drift. A partly
 * stationary interval or a rootless nonzero drift that rounds to zero at
 * every node returns XPPE_ERR_RANGE. Since API version 25. */
XPPE_API int xppe_phase_locks(int nphase, const double *h_odd, double period,
                              double strength, double detuning);

/* Isochrons of the planar limit cycle of the last run (method B of
   docs/design/isochrons.md), the curves of constant asymptotic phase, for
   count phases equally spaced in [0, 1), phase 0 being the first stored
   point as for xppe_asymptotic_phase(). Works on the cycle and adjoint of
   the last run, as that function does, and with the same refusals
   (XPPE_ERR_STATE), and also refuses a model whose ODE variables are not
   two, and a cycle that is not stable (XPPE_ERR_NUMERIC). The Floquet
   multiplier of the cycle, from the divergence integral on the stored
   points, is returned in lambda (may be NULL).
   Each curve starts on the linear isochron {Z . v = 0} at the cycle point,
   on both sides, and is continued by integrating start points backward for
   whole periods with XPPAUT's own method for the current model (DELTA_T
   negated; the run, the variables, the parameters and DELTA_T are left as
   they were). It is refined until neighbouring points are at most spacing
   apart and cut where a variable passes BOUND, where its arc length from
   the cycle point passes length, after max_periods periods, or at
   max_points points. offset is the distance of the far end of the linear
   segment (the start points lie between offset times lambda and offset); a
   phase error of order offset squared. Zero or negative: max_periods 100,
   offset 1e-4, spacing length / 100. A finite length > 0, max_points >= 5
   and count >= 1 are required (XPPE_ERR_RANGE).
   A curve reaches at most about offset * lambda^(-max_periods) from the
   cycle (about 0.017 with the defaults for lambda = 0.95): for a weakly
   attracting cycle, raise offset or max_periods.
   The run must be one period: its two ends must agree to 1e-3 of the
   cycle's extent (XPPE_ERR_STATE otherwise), since each backward period
   lasts the run's length. The model must be autonomous: like XPPAUT's
   adjoint, the multiplier and the backward flow take the right-hand side
   at t = T0 whatever the phase.
   Any method but Gear and Rosenbrock (2rb), whose XPPAUT steppers do not
   integrate backward in time (XPPE_ERR_STATE).
   Result: columns phase (theta / T in [0, 1)), then the two variables: one
   polyline per phase, from the outer end of the side with the negative
   offsets to the cycle point to the outer end of the other, with a row of
   NaN between polylines. Since API version 17. */
XPPE_API int xppe_isochrons(int count, double length, int max_points,
                            int max_periods, double offset, double spacing,
                            double *lambda);

/* Least-squares fit of parameters and initial conditions to data with
   XPPAUT's Levenberg-Marquardt (stocHastic > fIt data). file holds npts
   rows of ncols numbers, time first; npts or ncols below 1 counts them
   from the file. Lines without a leading number (a header, as the app's
   export writes) are skipped and commas or semicolons separate numbers
   too: such a file is read through a plain copy, fit-data.dat in the work
   folder, and counted whatever npts and ncols say. variables names the ODE
   variables to
   fit and columns their columns in the file (from 2), both comma-separated;
   parameters lists the parameters and initial conditions to vary.
   tolerance, epsilon and max_iterations replace XPPAUT's defaults (1e-3,
   1e-5, 20) when positive. On success the model holds the fitted values. */
XPPE_API int xppe_fit(const char *file, int npts, int ncols,
                      const char *variables, const char *columns,
                      const char *parameters, double tolerance,
                      double epsilon, int max_iterations);

/* The table left by the last analysis. */
XPPE_API int xppe_result_rows(void);
XPPE_API int xppe_result_count(void);
XPPE_API const char *xppe_result_name(int col);
XPPE_API int xppe_result_column(int col, double *out, int n);

/* ---- Boundary-value problems ------------------------------------------------
 *
 * For models with "bndry" statements (the number is xppe_bvp_count()),
 * XPPAUT's shooting method adjusts the initial conditions so that the
 * solution over [T0, T0 + TOTAL] satisfies the boundary conditions
 * (Bndryval > No show). On success the initial conditions hold the answer
 * and the solution is the current run. max_iterations, tolerance and
 * epsilon replace BVP_MAXIT, BVP_TOL and BVP_EPS when positive.
 */
XPPE_API int xppe_bvp_count(void);
XPPE_API int xppe_bvp(int max_iterations, double tolerance, double epsilon);

/* ---- The animator -----------------------------------------------------------
 *
 * XPPAUT's .ani files, parsed by XPPAUT. xppe_ani_frame(row) evaluates every
 * command at that row of the current run (row 0 also evaluates the
 * "permanent" ones) and returns the number of shapes, read with
 * xppe_ani_get(). Coordinates are in the animation's window, from
 * xppe_ani_window() ("dimension"; 0..1 by default), with y upwards.
 */
enum {
  XPPE_ANI_LINE = 0,    /* (x1,y1)-(x2,y2) */
  XPPE_ANI_RECT = 1,    /* corners (x1,y1) and (x2,y2) */
  XPPE_ANI_ELLIPSE = 2, /* centre (x1,y1), radii x2 and y2 (circles too) */
  XPPE_ANI_TEXT = 3,    /* text at (x1,y1) */
  XPPE_ANI_COMET = 4,   /* the newest point (x1,y1) of a trail of `trail` */
  XPPE_ANI_NULLCLINE = 5 /* xnull or ynull: `trail` segments, see
                            xppe_ani_segments(); colour as for lines */
};

typedef struct {
  int shape;     /* XPPE_ANI_* */
  int command;   /* index of the command in the file (comets' trails) */
  int filled;
  double x1, y1, x2, y2;
  int color;     /* XPPAUT colour: 0 black, 20-29 red .. purple; -1: level */
  double level;  /* for computed colours: 0..1 along XPPAUT's colour scale */
  int thickness; /* line width; for comets below 0, dots of that radius */
  int trail;
  int font_size; /* 0-4 */
  int serif;
  char text[128];
} xppe_ani_item;

XPPE_API int xppe_ani_load(const char *path); /* returns the command count */
XPPE_API int xppe_ani_window(double *xlo, double *ylo, double *xhi,
                             double *yhi);
XPPE_API int xppe_ani_frame(int row);
XPPE_API int xppe_ani_get(int i, xppe_ani_item *out);

/* Nullclines and grab points (since API version 15).
 *
 * xnull and ynull draw the nullclines XPPAUT keeps: who = -1 the current
 * ones, k >= 0 the k-th frozen set (counted from 0). xppe_ani_nullclines()
 * computes them as Nullcline > New and > Range do, in the plane of ODE
 * variables ix and iy (0-based) over the box (x1,y1)-(x2,y2) of the file's
 * first xnull or ynull command, on a grid x grid mesh. With a parameter and
 * steps > 0 it also replaces the frozen sets by steps+1 of them, for the
 * parameter at plo, ..., phi (it is put back). It returns the number of
 * frozen sets. xppe_ani_frame() then gives each xnull and ynull command one
 * XPPE_ANI_NULLCLINE item, with no segments when its set exists but is empty
 * (the current ones before they are computed, or k equal to the number of
 * frozen sets), and no item at all for k beyond that, or for any k >= 0
 * before a nullcline has been computed;
 * xppe_ani_segments() copies the segments of item i as (x1, y1, x2, y2)
 * quadruples, up to max, and returns their number (all of them if out is
 * NULL). As XPPAUT draws them, the box maps onto 0..1 in the animation's
 * coordinates, whatever "dimension" says.
 *
 * The grab points follow the animator's Grab mode. Call xppe_ani_frame(0)
 * first, as the Grab button shows the first frame. xppe_ani_grab_point()
 * gives the position and tolerance of point i at the state of the last frame.
 * xppe_ani_grab_begin(x, y, &index) is the mouse press: *index is the
 * nearest point within its tolerance, or -1, in which case the next two
 * calls do nothing. xppe_ani_grab_move(x, y, dt) is a mouse move, dt seconds
 * after the last event: it sets mouse_x, mouse_y, mouse_vx and mouse_vy and
 * runs the point's first {...}; it returns 1 if a point is grabbed (0
 * otherwise). Call xppe_ani_frame(0) to see the result.
 * xppe_ani_grab_end(&index, &runnow) is the release: it runs the second
 * {...}, makes the values initial conditions and gives the index of the
 * point (-1 if none was grabbed). *runnow is 1 when the file asks for a run
 * (runnow=1); the caller then calls xppe_run(). */
XPPE_API int xppe_ani_segments(int i, double *out, int max);
/* The shapes for the values the variables have now, without taking them from
   the run: what the animator draws while a grab point is dragged. */
XPPE_API int xppe_ani_frame_current(void);
/* The shapes for the initial conditions, as XPPAUT's Grab button shows them
   (it does not need a run): grab points are searched and dragged from this
   frame, so a grab that did not run is kept by the next. */
XPPE_API int xppe_ani_frame_initial(void);
XPPE_API int xppe_ani_nullclines(int ix, int iy, int grid, const char *param,
                                 int steps, double plo, double phi);
XPPE_API int xppe_ani_grab_count(void);
XPPE_API int xppe_ani_grab_point(int i, double *x, double *y, double *tol);
XPPE_API int xppe_ani_grab_begin(double x, double y, int *index);
XPPE_API int xppe_ani_grab_move(double x, double y, double dt);
XPPE_API int xppe_ani_grab_end(int *index, int *runnow);

/* ---- AUTO continuation ----------------------------------------------------
 *
 * The same continuation XPPAUT runs from its AUTO window, driven by calls:
 *
 *   xppe_auto_parameters("iapp", NULL);   choose what to vary
 *   xppe_auto_set("DS", 0.02);            numerics, as in the AutoNum dialog
 *   xppe_auto_run("s");                   start: steady-state branch
 *   xppe_auto_grab(2);                    pick labelled point 2 (say, HB)
 *   xppe_auto_run("p");                   periodic orbits from the Hopf
 *
 * xppe_auto_run(choice) behaves like XPPAUT's Run button. `choice` is the
 * key you would press in the menu XPPAUT shows next:
 *
 *   nothing grabbed:  s steady state, p periodic, b boundary value,
 *                     h homoclinic, e heteroclinic (maps need no choice)
 *   Hopf (HB):        p periodic, e extend, n new point, t two-parameter
 *   period doubling:  d doubling, t two-parameter, f fixed period, e extend
 *   torus (TR):       t two-parameter, f fixed period, e extend
 *   periodic point:   e extend, f fixed period
 *   branch point:     s switch, e extend, n new point, t two-parameter
 *   limit point and ordinary steady states need no choice.
 *   API 35: "resume" after selecting a supported two-parameter label and
 *   its two recorded axes uses the matching XPPAUT continuation menu.
 *   Choose DS with care. Its sign determines the initial orientation of
 *   the new run, which can retrace an existing arc.
 */

/* Numerical settings: NTST, NMAX, NPR, DS, DSMIN, DSMAX, PARMIN, PARMAX,
   NORMMIN, NORMMAX, NCOL, EPSL, EPSU, EPSS, IAD, MXBF, IID, ITMX, ITNW,
   NWTN, IADS, SUPPBP. API 32 rejects nonfinite numbers, fractional or
   out-of-range counts and unsupported mesh orders with XPPE_ERR_RANGE.
   NCOL is 2..7, NPR may be zero, and correction tolerances must be
   positive. A rejected setting leaves the old value intact. */
XPPE_API int xppe_auto_get(const char *name, double *value);
XPPE_API int xppe_auto_set(const char *name, double value);
/* The main continuation parameter and, for two-parameter runs, the second
   one (may be NULL). If rows exist, their parameter slots are immutable.
   Choose parameters in those slots or save and reset the diagram first.
   Rejection leaves the active parameters and the slots unchanged. */
XPPE_API int xppe_auto_parameters(const char *main_par, const char *second_par);
/* AUTO's scratch and output files (fort.*, model.b/.d/.s) go here. */
XPPE_API int xppe_auto_set_workdir(const char *dir);
/* Forget the bifurcation diagram. */
XPPE_API int xppe_auto_reset(void);
XPPE_API int xppe_auto_run(const char *choice);

/* API 37. Inspect the current trajectory before a periodic start, without
   changing the diagram, selection, parameters, or trajectory. Supply at
   least XPPE_SEED_COUNT doubles. COLUMN is the one-based state index of
   the largest endpoint discrepancy relative to that state's excursion.
   TIME_ERROR is the largest deviation from a uniform grid divided by
   the period. IMPORTED is one for an orbit read from AUTO's restart data.
   Success means a usable initial guess, not a periodic solution or a
   minimal period. With nothing grabbed, xppe_auto_run("p") applies the
   same checks. Continuing from an HB does not use a trajectory. */
enum {
  XPPE_SEED_SAMPLES, XPPE_SEED_PERIOD, XPPE_SEED_TIME_ERROR,
  XPPE_SEED_CLOSURE, XPPE_SEED_COLUMN, XPPE_SEED_MOVING, XPPE_SEED_IMPORTED,
  XPPE_SEED_COUNT
};
XPPE_API int xppe_auto_seed(double *out, int length);
/* Like xppe_auto_run, and answers the dialog some starts open (homoclinic and
   heteroclinic: "Homoclinic info") with `form`, "label=value;label=value",
   for example "dim unstable=1;dim stable=1;X_L=0.14;Y_L=0". */
XPPE_API int xppe_auto_run_form(const char *choice, const char *form);
/* API 31. Last AUTO run in this image. Read-only static code, independent
   of the log and unchanged by point reads. A reset or diagram load clears
   it. Ordered stops: parameter_min, parameter_max, norm_min, norm_max,
   step_limit, user_target. Partial runs: corrector_failure, numerical_failure,
   cancelled. Also not_run, no_points, unknown. On multi-branch runs a
   failure takes precedence over later ordinary stops. XPPE_OK still means
   diagram points are available, even after an early stop. */
XPPE_API const char *xppe_auto_termination(void);
/* API 32. Read-only static strings for a zero-based diagram row. Both
   return NULL on a bad index. The endpoint code uses the run vocabulary
   above, or "" if no stop was recorded at that row (including old files).
   A guarded abort can end a run without writing an endpoint. */
XPPE_API const char *xppe_auto_point_termination(int i);
/* AUTO's signed flag as "stable" or "unstable" on a measured, one-parameter
   point. "unknown" for MX, two-parameter curves and missing spectra. This
   is a report of AUTO's flag. For orbits, use XPPE_AUTO_FLOQUET
   to check whether the transverse signs are numerically separated. */
XPPE_API const char *xppe_auto_point_stability(int i);
/* API 35. Available two-parameter restart for a labelled output point or
   ordinary endpoint. Static "hopf-curve", "fold-curve", "cycle-fold-curve"
   or "fixed-period". "" when unsupported, NULL on an invalid index.
   This checks the diagram record only. Missing restart data or a failure
   of the corrector can still prevent the next run. */
XPPE_API const char *xppe_auto_point_restart(int i);
/* Select the point with this label as the start of the next run. */
XPPE_API int xppe_auto_grab(int label);
XPPE_API int xppe_auto_ungrab(void);

/* XPPAUT's AUTO > File > Save diagram and Load diagram: an .auto file holds
   AUTO's settings, the diagram and AUTO's restart data, so a loaded
   diagram's labelled points can be grabbed and continued. Loading replaces
   the diagram. Files open in XPPAUT both ways. Since API version 4.
   API 35 validates the labelled restart records and adds optional
   checks on the model, settings, diagram and restart vectors. It stores
   the axis order, tolerances and collocation order. Parameters outside AUTO's eight slots must
   match the selected point before a restart. Saving retains each run's
   fixed values even after a parameter edit.
   Check xppe_log() for legacy files. A legacy
   diagram with missing slots or restart data is for inspection only. */
XPPE_API int xppe_auto_save(const char *path);
XPPE_API int xppe_auto_load(const char *path);
/* Import orbit: the periodic orbit at a labelled point, one period from
   AUTO's restart data, becomes the current run (read it with
   xppe_column()). Since API version 4. An incomplete orbit or one
   requiring more than MAXSTOR rows leaves the previous run in place. */
XPPE_API int xppe_auto_orbit(int label);
/* Integrate one uniformly sampled period from a stable labelled AUTO
   orbit. Success keeps the branch parameters, DT and NOUT active for
   analysis. Initial conditions, TOTAL, T0 and TRANS are restored. */
XPPE_API int xppe_auto_prepare_cycle(int label, int intervals);

/* AUTO works with up to 8 of the model's parameters ("slots"). */
XPPE_API int xppe_auto_parameter_count(void);
XPPE_API const char *xppe_auto_parameter_name(int slot);
/* Slot of the main (which=0) or secondary (which=1) parameter. */
XPPE_API int xppe_auto_main_slot(int which);

typedef struct {
  int branch;        /* AUTO branch number; negative for periodic orbits */
  int point;         /* point number on the branch; negative when stable */
  int type;          /* AUTO type code (itp) */
  int label;         /* label of a special or saved point, else 0 */
  int stable;        /* 1 if stable */
  int periodic;      /* 1 for a periodic orbit, 0 for an equilibrium */
  int two_parameter; /* nonzero for points of a two-parameter curve */
  int par1_slot, par2_slot;
  double par1, par2; /* values of the main and secondary parameters */
  double norm;       /* L2 norm of the solution, as AUTO reports it */
  double period;     /* period of the orbit (periodic points) */
  char type_name[4]; /* "HB", "LP", "BP", "PD", "TR", "EP", "UZ", "MX", "" */
} xppe_auto_point_info;

/* Per-point arrays, for xppe_auto_point_data(). If AUTO did not calculate
   the spectrum for a point (including a periodic restart), both EIG arrays
   contain NaN. */
enum {
  XPPE_AUTO_U0 = 0,     /* the solution (start of the orbit) */
  XPPE_AUTO_UMAX = 1,   /* maximum of each variable over the orbit */
  XPPE_AUTO_UMIN = 2,   /* minimum of each variable over the orbit */
  XPPE_AUTO_UMEAN = 3,  /* mean of each variable over the orbit */
  XPPE_AUTO_EIG_RE = 4, /* eigenvalues or Floquet multipliers, real part */
  XPPE_AUTO_EIG_IM = 5, /* ... imaginary part */
  XPPE_AUTO_PARAMS = 6, /* the values of all AUTO parameter slots */
  XPPE_AUTO_HOPF = 7,  /* planar HB projection at the point's saved parameters */
  XPPE_AUTO_DOUBLE_ZERO = 8, /* local planar Hopf-curve refinement */
  XPPE_AUTO_MODEL_PARAMS = 9, /* API 35. Model order, including fixed values.
                                 Zero if they are unknown. */
  XPPE_AUTO_FLOQUET = 10, /* API 36. XPPE_FL_COUNT fields on periodic rows,
                             zero fields for a steady point. */
  XPPE_AUTO_VARIATIONAL = 11, /* API 36. XPPE_VAR_COUNT fields when both
                                 independent variational runs succeeded. */
  XPPE_AUTO_PHASE_READY = 12, /* API 36. One number. Does the evidence support
                                attempting a new uniform-time integration?
                                This does not classify the stored point. */
  XPPE_AUTO_HB_WINDOW = 13, /* API 37. XPPE_HW_FIELDS or zero if no
                                candidate interval ends at this row. */
  XPPE_AUTO_HB_CHECK = 14   /* API 37. XPPE_HC_POINT + NODE fields for a
                                separately checked oscillatory crossing. */
};

/* Equilibrium spectra are stored as exp(lambda). PHASE therefore lies
   in (0, pi) and may be aliased. The two rows and their parameter
   coordinates follow continuation order, which can be decreasing.
   Both row indices are zero-based. LABEL is zero and NATIVE is NaN
   without a measured AUTO HB in this interval. COMPANION is NaN for
   a planar problem. One interval may contain several changing pairs.
   No computed annotation inserts an AUTO point or a restart label. */
enum {
  XPPE_HW_FIRST, XPPE_HW_LAST, XPPE_HW_P0, XPPE_HW_P1,
  XPPE_HW_RATE0, XPPE_HW_RATE1, XPPE_HW_PHASE0, XPPE_HW_PHASE1,
  XPPE_HW_PAIRS, XPPE_HW_LABEL, XPPE_HW_NATIVE, XPPE_HW_COMPANION,
  XPPE_HW_FIELDS
};
/* Local refinement on a smooth equilibrium branch. SLOPE and COARSE
   use the two smallest resolved symmetric spacings out of SCALES.
   LOCAL differentiates the compiled equations along the equilibrium.
   SCALE is the empirical spectral
   warning band converted to parameter units. It is not a rigorous bound.
   A successful check alone cannot certify nonlinear Hopf criticality. */
enum {
  XPPE_HC_PARAMETER, XPPE_HC_FREQUENCY, XPPE_HC_RATE, XPPE_HC_BAND,
  XPPE_HC_SLOPE, XPPE_HC_COARSE, XPPE_HC_SPACING, XPPE_HC_SCALE,
  XPPE_HC_RESIDUAL, XPPE_HC_RCOND, XPPE_HC_COMPANION,
  XPPE_HC_UNSTABLE_OTHERS, XPPE_HC_EVALUATIONS, XPPE_HC_LOCAL,
  XPPE_HC_SCALES, XPPE_HC_POINT,
  XPPE_HC_MAX_STATES = 32
};

/* Resolution screen on an autonomous cycle. Any flag withholds a verdict.
   Neither a zero mask nor the measured band proves convergence. Unavailable
   values are NaN. Raw signed point numbers and stored multipliers survive. */
enum {
  XPPE_FL_UNSUPPORTED = 1, /* smooth autonomous one-parameter cycle required */
  XPPE_FL_MISSING = 2,     /* incomplete or failed eigensolve */
  XPPE_FL_PHASE = 4,       /* phase estimate too far from +1 */
  XPPE_FL_NEAR = 8,        /* another multiplier near the unit circle */
  XPPE_FL_CONFLICT = 16,   /* raw flag differs from measured transverse signs */
  XPPE_FL_CRITICAL = 32,   /* labelled LP, BP, PD or TR */
  XPPE_FL_CONSTANT = 64,   /* no resolved excursion in the saved state */
  XPPE_FL_UNCHECKED = 128, /* missing higher-dimensional variational evidence */
  XPPE_FL_DISPUTED = 256   /* variational checks do not resolve the sign */
};
enum {
  XPPE_FL_FLAGS,
  XPPE_FL_PHASE_ERROR,     /* |mu[0] - 1|, using the deflated phase slot */
  XPPE_FL_BAND,            /* 8 * max(sqrt(DBL_EPSILON), phase error) */
  XPPE_FL_NEAREST,         /* zero-based nonphase index nearest the circle */
  XPPE_FL_GAP,             /* min_j>0 | |mu[j]| - 1 | */
  XPPE_FL_RADIUS,          /* max_j>0 |mu[j]| */
  XPPE_FL_OUTSIDE,         /* raw number of transverse moduli above one */
  XPPE_FL_COUNT
};

/* Two DOP853 integrations of the flow and its tangent on AUTO's accepted
   cycle, starting at different mesh knots. These are checks only. Distances
   between two spectra match complex modes one to one, with each distance
   divided by max(1, modulus of reference). */
enum {
  XPPE_VAR_DIFFERENCE,     /* maximum matched distance to AUTO */
  XPPE_VAR_REPEAT,         /* distance between the two integrations */
  XPPE_VAR_CLOSURE,        /* worst scaled state mismatch at a mesh knot */
  XPPE_VAR_DETERMINANT,    /* relative error in Liouville's identity */
  XPPE_VAR_CLEARANCE,      /* minimum normalized transverse gap */
  XPPE_VAR_BAND,           /* normalized numerical warning band */
  XPPE_VAR_RADIUS,         /* transverse spectral radius of second run */
  XPPE_VAR_OUTSIDE,        /* number outside in second run, excluding phase */
  XPPE_VAR_PHASE,          /* worst distance from expected phase mode */
  XPPE_VAR_EVALUATIONS,    /* combined right-hand side evaluation count */
  XPPE_VAR_COUNT
};

enum {
  XPPE_AUTO_HOPF_CURVE = 3  /* two_parameter field for XPPAUT's HB2 curve */
};
/* Double-zero refinement for a labelled point on a planar two-parameter
   Hopf curve. The first four entries are the two state components and two
   active parameters in AUTO order. The estimate is separate from the diagram.
   A nonzero CANDIDATE means the regularity and quadratic checks resolved
   numerically. It does not certify the bifurcation or a homoclinic branch. */
enum {
  XPPE_DZ_X, XPPE_DZ_Y, XPPE_DZ_PAR1, XPPE_DZ_PAR2,
  XPPE_DZ_SEED_X, XPPE_DZ_SEED_Y, XPPE_DZ_SEED_PAR1, XPPE_DZ_SEED_PAR2,
  XPPE_DZ_OMEGA, XPPE_DZ_ROWS, XPPE_DZ_PREDICTION_SPREAD, XPPE_DZ_CORRECTION,
  XPPE_DZ_STEP_SPREAD, XPPE_DZ_RESIDUAL, XPPE_DZ_TRACE, XPPE_DZ_DETERMINANT,
  XPPE_DZ_J_NORM, XPPE_DZ_REGULARITY, XPPE_DZ_QX, XPPE_DZ_QY,
  XPPE_DZ_A, XPPE_DZ_B, XPPE_DZ_A_RESOLUTION, XPPE_DZ_B_RESOLUTION,
  XPPE_DZ_CANDIDATE, XPPE_DZ_REGULARITY_RESOLUTION, XPPE_DZ_COUNT
};

/* XPPE_AUTO_HOPF result indices. L1 is the finest of three directional
   difference estimates. SIGN is -1, 0 (unresolved), or +1. Each real or
   imaginary part of an eigenvector is a pair of state components. */
enum {
  XPPE_HOPF_OMEGA, XPPE_HOPF_L1, XPPE_HOPF_RESOLUTION, XPPE_HOPF_COARSE,
  XPPE_HOPF_MEDIUM, XPPE_HOPF_FINE_STEP, XPPE_HOPF_EQUILIBRIUM_RESIDUAL,
  XPPE_HOPF_REAL_PART, XPPE_HOPF_Q_RE, XPPE_HOPF_Q_IM=10,
  XPPE_HOPF_P_RE=12, XPPE_HOPF_P_IM=14, XPPE_HOPF_SIGN=16,
  XPPE_HOPF_COUNT=17
};

XPPE_API int xppe_auto_count(void);
XPPE_API int xppe_auto_point(int index, xppe_auto_point_info *info);
XPPE_API int xppe_auto_point_data(int index, int what, double *out, int n);

/* A MATLAB Level 5 MAT-file (little-endian, uncompressed, fixed header text,
   so the same data gives the same bytes): one double column vector of nrows
   values per column, named after names[] (made valid MATLAB names: every
   character that is not a letter, digit or underscore becomes "_"; "x" goes
   in front if the name does not start with a letter; names are cut to 63
   characters; a MATLAB keyword such as end gets "_" added; repeated names get
   _2, _3, ...), and, when nparams > 0, a 1-by-1 struct "params" with a field
   per pnames[] holding pvalues[]. */
XPPE_API int xppe_write_mat(const char *path, int ncols,
                            const char *const *names,
                            const double *const *cols, int nrows, int nparams,
                            const char *const *pnames, const double *pvalues);

#ifdef __cplusplus
}
#endif

#endif
