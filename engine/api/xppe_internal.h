/* Helpers shared by the engine API's source files (not part of the API). */
#ifndef XPPE_INTERNAL_H
#define XPPE_INTERNAL_H

#include <setjmp.h>
#include <stdio.h>

#include "xpps_embed_internal.h"

int xppe_loaded(void);
int xppe_require_model(void);
/* Require a model whose equations fit the selected XPPAUT method. */
int xppe_require_integrator(void);
#define XPPE_EQ_CHECK_MAX 32
/* 1 if supported here, 0 if outside scope, or a negative engine error. */
int xppe_static_dynamics(const double *x);
struct diagram;
int xpps_refine_double_zero(const struct diagram *point, double *out, int n);
int xppe_hopf_crossing(const struct diagram *point, int refine, double *out, int n);
int xppe_integration_result(int status);
/* Capture requested settings before an integration can change global values.
   A nonzero branch marks a saddle trajectory (stable -1, unstable +1). */
typedef struct {
  int method, nout, poimap, history, cvode_mode, section_variable, section_sign, branch;
  double section_plane, settings[8], pair_error, root_ratio;
} XppeRunContext;
void xppe_record_saddle(const double *x, const double *re, const double *im);
int xppe_right_vector(int n, const double *a, double lambda, double tolerance, double *v);
void xppe_capture_run(XppeRunContext *ctx, int branch);
void xppe_finish_run(const XppeRunContext *ctx, int status);
/* AUTO must interpolate a trajectory, not a result table, Poincare data
   or the prefix of a failed integration. */
void xppe_mark_auto_orbit(void);
int xppe_seed_source(void);
void xppe_set_error(const char *fmt, const char *arg);
/* A source handle owns its variable-length diagnostic until its next edit or free. */
void xppe_set_source_error(const char *message);
int xppe_same_name(const char *a, const char *b);

/* The engine's work folder (xppe_auto_set_workdir), in ASCII; "" if none. */
const char *xppe_workdir(void);

/* fopen() by a UTF-8 name, also on Windows (xppe_file.c). */
FILE *xppe_fopen_utf8(const char *path, const char *mode);
/* Finish or discard an exclusive sibling. Only call close after a successful open. */
FILE *xppe_open_stage(const char *path, char *stage, size_t capacity);
int xppe_close_stage(FILE *fp, const char *stage, const char *path, int commit);

/* Windows: replace a UTF-8 directory path that has non-ASCII characters by
   its short (8.3) name, which is ASCII, for code that reads the ANSI code
   page (XPPAUT's). Left as it is when there is no short name, and elsewhere. */
void xppe_ascii_path(char *path, size_t size);

/* Qualified numeric input for cycle preparation. */
int xppe_set_cycle_option(const char *name, double value);

/* Start and finish a call that may print: resets, then collects, the log. */
void xppe_begin_call(void);
void xppe_end_call(void);

/* Called when the engine aborts inside a guarded region. */
void xppe_mark_broken(void);

/* The result table (xppe_data.c), for the API's other files: start a table
   of nrows rows with these column names, then fill it cell by cell. */
int xppe_result_start(int nrows, int ncols, const char *const *names);
void xppe_result_put(int col, int row, double value);

/* Root loci (xppe_design.c): step i of steps from from to to, the last one
   exactly to; and the n eigenvalues re/im reordered so that each follows
   on from prev (the closest pairs first). */
double xppe_locus_value(double from, double to, int steps, int i);
void xppe_match_eigenvalues(int n, const double *pre, const double *pim, double *re,
                            double *im);

/* Run the statements between XPPE_GUARD_BEGIN and XPPE_GUARD_END in a
   guarded region. If the engine calls exit() inside it, `cleanup` runs and
   the enclosing function returns XPPE_ERR_FATAL. */
#define XPPE_GUARD_BEGIN(cleanup)                                      \
  do {                                                                 \
    jmp_buf guard_jb;                                                  \
    if (setjmp(guard_jb)) {                                            \
      cleanup;                                                         \
      xppe_mark_broken();                                              \
      xppe_end_call();                                                 \
      return XPPE_ERR_FATAL;                                           \
    }                                                                  \
    xpps_guard_set(&guard_jb);

#define XPPE_GUARD_END                                                 \
    xpps_guard_set(NULL);                                              \
  } while (0)

/* Models supported by analysis along a uniformly sampled cycle. */
int xppe_require_phase_model(const char *what);

/* Read-only derivative probes for equilibrium and cycle diagnostics. */
size_t xppe_tangent_bytes(int n);
int xppe_branch_tangent(void *workspace, int n, int parameter, const double *x,
                        const double *f, const double *a, double *da);
int xppe_tangent_at(void *workspace, int n, const double *x, const double *f,
                    double *a, double *noise);

#endif
