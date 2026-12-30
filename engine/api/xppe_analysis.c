/*
 * Phase-plane tools for the engine API (see xppe.h): the vector field and
 * XPPAUT's own nullcline algorithm, with the plot window passed in instead
 * of read from XPPAUT's graphics state.
 */
#include <float.h>
#include <limits.h>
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

/* Mirrors new_clines_com(0) in nullcline.c for one of the two curves. */
int xppe_nullcline(int which, int ix, int iy, double xlo, double xhi,
                   double ylo, double yhi, int grid, float *segments,
                   int max_segments) {
  extern int xpplab_null_status;
  float *store, *top, *bot, *old_top = NTop, *old_bot = NBot;
  int i, n = 0, rc;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if (ix < 0 || iy < 0 || ix >= NODE || iy >= NODE || ix == iy || grid < 2 ||
      (which != 0 && which != 1) || max_segments < 0 || grid == INT_MAX ||
      !isfinite(xlo) || !isfinite(xhi) || !isfinite(ylo) || !isfinite(yhi) ||
      fabs(xlo) > FLT_MAX || fabs(xhi) > FLT_MAX || fabs(ylo) > FLT_MAX || fabs(yhi) > FLT_MAX ||
      fabs(xhi-xlo) > FLT_MAX || fabs(yhi-ylo) > FLT_MAX ||
      (float)xlo == (float)xhi || (float)ylo == (float)yhi) {
    xppe_set_error("bad nullcline request", NULL);
    return XPPE_ERR_RANGE;
  }
  float dx = ((float)xhi-(float)xlo)/grid, dy = ((float)yhi-(float)ylo)/grid;
  if ((float)xlo+dx == (float)xlo || (float)xhi-dx == (float)xhi ||
      (float)ylo+dy == (float)ylo || (float)yhi-dy == (float)yhi) {
    xppe_set_error("nullcline grid is too fine for binary32 coordinates", NULL);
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
  XPPE_GUARD_BEGIN((NTop = old_top, NBot = old_bot, free(store), free(top), free(bot)));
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
  if (xpplab_null_status) {
    free(store);
    free(top);
    free(bot);
    xppe_end_call();
    xppe_set_error(xpplab_null_status == 1 ?
                   "nullcline exceeds 10000 segments. Narrow the window or use a coarser grid" :
                   "nullcline field is nonfinite or outside the output range. Check the window", NULL);
    return XPPE_ERR_NUMERIC;
  }
  if (n > max_segments) n = max_segments;
  if (segments) memcpy(segments, store, sizeof(float) * 4 * (size_t)n);
  free(store);
  free(top);
  free(bot);
  xppe_end_call();
  return n;
}
