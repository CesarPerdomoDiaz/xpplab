/*
 * Phase-plane tools for the engine API (see xppe.h): the vector field and
 * XPPAUT's own nullcline algorithm, with the plot window passed in instead
 * of read from XPPAUT's graphics state.
 */
#include <math.h>
#include <setjmp.h>
#include <stdlib.h>
#include <string.h>

#include "xppe.h"
#include "xppe_internal.h"

#include "xpplim.h"

#define MAX_NULL 10000 /* as in nullcline.c */

extern int NODE, NMarkov, FIX_VAR, NEQ, N_plist, *plotlist;
extern double last_ic[MAXODE];
extern int (*rhs)();
void extra(double *y, double t, int nod, int neq);
extern int null_ix, null_iy, WHICH_CRV;
extern float *NTop, *NBot;

void set_ivar(int i, double value);
void new_nullcline(int course, double xlo, double ylo, double xhi,
                   double yhi, float *stor, int *npts);

int xppe_rhs(double t, const double *x, double *dxdt) {
  double y[MAXODE];
  int rc;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  memcpy(y, x, sizeof(double) * (size_t)NODE);
  XPPE_GUARD_BEGIN((void)0);
  rhs(t, y, dxdt, NODE);
  XPPE_GUARD_END;
  return XPPE_OK;
}

/* A row of output as XPPAUT stores one (send_output() in integrate.c):
   extra() computes the fixed quantities and the auxiliaries from the
   state; Markov variables keep their initial values. */
int xppe_columns_at(double t, const double *x, double *out, int n) {
  double y[MAXODE];
  int rc, i, j, ncols;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  ncols = xppe_count(XPPE_COLUMNS);
  if (!x || !out || n < ncols) {
    xppe_set_error("give the state and room for every output column", NULL);
    return XPPE_ERR_RANGE;
  }
  memset(y, 0, sizeof y);
  memcpy(y, x, sizeof(double) * (size_t)NODE);
  for (i = NODE; i < NODE + NMarkov; i++) y[i] = last_ic[i];
  XPPE_GUARD_BEGIN((void)0);
  extra(y, t, NODE, NEQ);
  XPPE_GUARD_END;
  for (i = 0; i < ncols; i++) {
    j = N_plist > 0 ? plotlist[i] : i;
    out[i] = j == 0 ? t : y[j - 1];
  }
  return ncols;
}

/* ---- Global flags ----------------------------------------------------------- */

int xpplab_flag_count(void);
const char *xpplab_flag_condition(int i, int *sign);
int xpplab_halt_flag(void);

int xppe_flag_count(void) { return xppe_loaded() ? xpplab_flag_count() : 0; }

const char *xppe_flag_condition(int i, int *sign) {
  if (!xppe_loaded()) return NULL;
  return xpplab_flag_condition(i, sign);
}

int xppe_halt_flag(void) { return xppe_loaded() ? xpplab_halt_flag() : 0; }

/* ---- Invariant manifolds of saddles ------------------------------------- */

/* After xppe_equilibrium() finds a saddle with a one-dimensional stable or
   unstable direction, do_sing_info() (gear.c) leaves starting points just
   off the equilibrium along each eigenvector in ShootIC, with ShootType +1
   (unstable) or -1 (stable). */
extern double ShootIC[8][MAXODE];
extern int ShootIndex, ShootType[8];
extern int METHOD, STORFLAG, MyStart, storind, RANGE_FLAG, DelayErr, POIEXT;
extern double DELTA_T, T0, MyTime;
int usual_integrate_stuff(double *x);
void reset_browser(void);

/* Another search, including the last trial of a parameter range, can
   replace ShootIC. A changed vector field can also invalidate its rays. */
extern unsigned long xpplab_shoot_revision;
extern int NUPAR;
extern char upar_names[MAXPAR][11];
static struct {
  int ready, method;
  unsigned long revision;
  double step, parameters[MAXPAR];
} saddle;

void xppe_record_saddle(int solved) {
  saddle.ready = 0;
  if (!solved || ShootIndex <= 0 || ShootIndex > 8 || ShootIndex % 2 ||
      NUPAR < 0 || NUPAR > MAXPAR) return;
  for (int j = 0; j < NUPAR; ++j)
    if (xppe_get(upar_names[j], &saddle.parameters[j]) != XPPE_OK) return;
  saddle.revision = xpplab_shoot_revision;
  saddle.method = METHOD;
  saddle.step = fabs(DELTA_T);
  saddle.ready = 1;
}

int xppe_manifold_count(void) {
  if (!xppe_loaded() || !saddle.ready || saddle.revision != xpplab_shoot_revision ||
      METHOD != saddle.method || fabs(DELTA_T) != saddle.step) return 0;
  for (int j = 0; j < NUPAR; ++j) {
    double value;
    if (xppe_get(upar_names[j], &value) != XPPE_OK || value != saddle.parameters[j]) return 0;
  }
  return ShootIndex;
}

/* Integrate manifold branch k (forward in time for an unstable branch,
   backward for a stable one), as save_batch_shoot() in gear.c does. The
   result replaces the current run: read it with xppe_rows/xppe_column. */
int xppe_manifold(int k, int *type) {
  XppeRunContext ctx;
  double x[MAXODE], olddt = DELTA_T;
  int rc;
  if ((rc = xppe_require_integrator()) != XPPE_OK) return rc;
  if (k < 0 || k >= xppe_manifold_count()) {
    xppe_set_error("no such manifold branch; find a saddle first", NULL);
    return XPPE_ERR_RANGE;
  }
  if (METHOD == 0 && ShootType[k] < 0) {
    xppe_set_error("a stable branch requires an inverse map", NULL);
    return XPPE_ERR_STATE;
  }
  memcpy(x, ShootIC[k], sizeof(double) * (size_t)NODE);
  if (type) *type = ShootType[k];
  xppe_begin_call();
  XPPE_GUARD_BEGIN((DELTA_T = olddt));
  MyStart = 1;
  RANGE_FLAG = 0;
  DelayErr = 0;
  MyTime = T0;
  STORFLAG = 1;
  POIEXT = 0;
  storind = 0;
  reset_browser();
  DELTA_T = ShootType[k] > 0 ? fabs(DELTA_T) : -fabs(DELTA_T);
  xppe_capture_run(&ctx, ShootType[k]);
  for (int j = 0; j < NODE; ++j)
    if ((float)ShootIC[k][j] != (float)ShootIC[k ^ 1][j]) ctx.pair_visible = 1;
  rc = usual_integrate_stuff(x);
  XPPE_GUARD_END;
  DELTA_T = olddt;
  xppe_end_call();
  xppe_finish_run(&ctx, rc);
  return xppe_integration_result(rc);
}

/* Mirrors new_clines_com(0) in nullcline.c for one of the two curves. */
int xppe_nullcline(int which, int ix, int iy, double xlo, double xhi,
                   double ylo, double yhi, int grid, float *segments,
                   int max_segments) {
  float *store, *top, *bot, *old_top = NTop, *old_bot = NBot;
  int i, n = 0, rc;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if (ix < 0 || iy < 0 || ix >= NODE || iy >= NODE || ix == iy || grid < 2 ||
      (which != 0 && which != 1)) {
    xppe_set_error("bad nullcline request", NULL);
    return XPPE_ERR_RANGE;
  }
  store = malloc(sizeof(float) * 4 * MAX_NULL);
  top = malloc(sizeof(float) * (size_t)(grid + 1));
  bot = malloc(sizeof(float) * (size_t)(grid + 1));
  if (!store || !top || !bot) {
    free(store);
    free(top);
    free(bot);
    xppe_set_error("out of memory", NULL);
    return XPPE_ERR_RANGE;
  }
  xppe_begin_call();
  XPPE_GUARD_BEGIN((NTop = old_top, NBot = old_bot));
  for (i = NODE; i < NODE + NMarkov; i++) set_ivar(i + 1 + FIX_VAR, last_ic[i]);
  NTop = top;
  NBot = bot;
  null_ix = ix + 1; /* XPPAUT numbers variables from 1; 0 is time */
  null_iy = iy + 1;
  WHICH_CRV = which == 0 ? null_ix : null_iy;
  new_nullcline(grid, (float)xlo, (float)ylo, (float)xhi, (float)yhi, store,
                &n);
  XPPE_GUARD_END;
  NTop = old_top;
  NBot = old_bot;
  if (n > max_segments) n = max_segments;
  if (segments) memcpy(segments, store, sizeof(float) * 4 * (size_t)n);
  free(store);
  free(top);
  free(bot);
  xppe_end_call();
  return n;
}
