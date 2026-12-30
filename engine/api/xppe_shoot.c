/* Right eigendirections of a checked XPPAUT equilibrium. The original
   Newton solve and spectrum remain available separately. A direction
   needs the local matrix, even if a rough one gives the same eigenvalues. */
#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "xppe.h"
#include "xppe_internal.h"
#include "xpplim.h"

#define LIMIT XPPE_EQ_CHECK_MAX
#define WIDTH (XPPE_SHOOT_START + 2 * LIMIT)

extern int NODE, NUPAR, METHOD, STORFLAG, MyStart, storind, RANGE_FLAG, DelayErr, POIEXT;
extern double DELTA_T, T0, MyTime, EVEC_ERR;
extern int EVEC_ITER;
extern unsigned long xpplab_shoot_revision;
extern char upar_names[MAXPAR][11];
int usual_integrate_stuff(double *x);
void reset_browser(void);

/* Private to one engine instance. A sweep can run its own last Newton
   solve and then restore the original parameters. Invalidate those rays
   on a changed solve as well as a changed field. */
static struct {
  int ready, method, count, iterations;
  unsigned long revision;
  double step, tolerance, parameters[MAXPAR];
  double point[LIMIT], re[LIMIT], im[LIMIT], pairs[2*WIDTH];
} root;

void xppe_record_saddle(const double *x, const double *re, const double *im) {
  root.ready = 0;
  if (!x || NODE < 1 || NODE > LIMIT || NUPAR < 0 || NUPAR > MAXPAR) return;
  for (int j = 0; j < NUPAR; ++j)
    if (xppe_get(upar_names[j], &root.parameters[j]) != XPPE_OK) return;
  root.revision = xpplab_shoot_revision;
  root.method = METHOD;
  root.step = fabs(DELTA_T);
  root.tolerance = EVEC_ERR;
  root.iterations = EVEC_ITER;
  root.count = -1;
  memcpy(root.point, x, NODE*sizeof(double));
  memcpy(root.re, re, NODE*sizeof(double));
  memcpy(root.im, im, NODE*sizeof(double));
  root.ready = 1;
}

static int current(void) {
  if (!xppe_loaded() || !root.ready || root.revision != xpplab_shoot_revision ||
      METHOD != root.method || fabs(DELTA_T) != root.step ||
      EVEC_ERR != root.tolerance || EVEC_ITER != root.iterations) return 0;
  for (int j = 0; j < NUPAR; ++j) {
    double value;
    if (xppe_get(upar_names[j], &value) != XPPE_OK || value != root.parameters[j]) return 0;
  }
  return 1;
}

static double scale(double x) { return fmax(1., fabs(x)); }

static int growing(double rate) {
  return METHOD == 0 ? fabs(rate) > 1. : rate > 0.;
}

/* Compare both signed displacements to the intended vector, in native
   units and in the units of the equilibrium check. A tiny orthogonal
   component that survived rounding is not enough to distinguish a pair. */
static double pair_error(int n, const double *x, const double *v, const double *pair,
                         double norm, double scaled, int stored) {
  double worst = 0.;
  for (int k = 0; k < 2; ++k)
    for (int j = 0; j < n; ++j) {
      double z = pair[k*n+j];
      double actual = stored ? (double)(float)z - (double)(float)x[j] : z - x[j];
      double error = fabs(actual - (k ? -v[j] : v[j]));
      if (!isfinite(error)) return INFINITY;
      worst = fmax(worst, fmax(error / norm, (error / scale(x[j])) / scaled));
    }
  return worst;
}

static int make_pair(const double *a, const double *local, const double *x,
                     double correction, double rate, double eps, int automatic,
                     double *row) {
  const int n = NODE;
  double v[LIMIT], norm = 0., scaled = 0., residual = 0., scaled_residual = 0.;
  /* A small shift reduces leakage into other coordinates in inverse
     iteration. Respect a tighter requested accuracy and the iteration cap. */
  int rc = xppe_right_vector(n, a, rate, fmin(EVEC_ERR, 1.e-5), v);
  if (rc != XPPE_OK) return rc;
  for (int i = 0; i < n; ++i) {
    double r = -rate*v[i];
    for (int j = 0; j < n; ++j) r += local[i*n+j]*v[j];
    if (!isfinite(r)) goto inaccurate;
    norm = fmax(norm, fabs(v[i]));
    scaled = fmax(scaled, fabs(v[i]) / scale(x[i]));
    residual = fmax(residual, fabs(r));
    scaled_residual = fmax(scaled_residual, fabs(r) / scale(x[i]));
  }
  /* A small residual on the extrapolated matrix alone can be misleading.
     Check the independent derivative of the compiled expressions too. */
  if (!(norm > 0. && scaled > 0.) ||
      fmax(residual/norm, scaled_residual/scaled) > 8.*sqrt(DBL_EPSILON)*scale(rate))
    goto inaccurate;
  if (automatic) eps /= norm; /* Sing pts uses max component = 0.1 |dt|. */
  norm *= eps;
  scaled *= eps;
  double *pair = row + XPPE_SHOOT_START;
  if (!(norm > 0. && scaled > 0. && isfinite(norm) && isfinite(scaled))) goto collapsed;
  for (int i = 0; i < n; ++i) {
    v[i] *= eps;
    double p = x[i] + v[i], q = x[i] - v[i];
    if (!isfinite(p) || !isfinite(q) || !isfinite(v[i]) ||
        fabs(p) > FLT_MAX || fabs(q) > FLT_MAX || fabs(x[i]) > FLT_MAX) goto collapsed;
    pair[i] = p;
    pair[n+i] = q;
  }
  if (pair_error(n, x, v, pair, norm, scaled, 0) > .1) goto collapsed;
  if (!isfinite(correction) || correction > .1*scaled) {
    xppe_set_error("the estimated root correction is too large for this offset. "
                   "Tighten NEWT_TOL or increase the offset", NULL);
    return XPPE_ERR_NUMERIC;
  }
  row[XPPE_SHOOT_RATE] = rate;
  row[XPPE_SHOOT_ROOT_RATIO] = correction / scaled;
  row[XPPE_SHOOT_OUTPUT_ERROR] = pair_error(n, x, v, pair, norm, scaled, 1);
  if (!isfinite(row[XPPE_SHOOT_OUTPUT_ERROR])) goto collapsed;
  return XPPE_OK;

inaccurate:
  xppe_set_error("the direction failed its independent right eigenvector check", NULL);
  return XPPE_ERR_NUMERIC;
collapsed:
  xppe_set_error("the requested step does not give a distinct finite starting point "
                 "in the intended direction within the output range", NULL);
  return XPPE_ERR_RANGE;
}

static int starts(double eps, int directions, double *out, int automatic) {
  const int n = NODE, width = XPPE_SHOOT_START + 2*n;
  double d[XPPE_EQ_POINT + LIMIT], re[LIMIT], im[LIMIT], a[LIMIT*LIMIT];
  double f[LIMIT], local[LIMIT*LIMIT], noise[LIMIT] = {0};
  int rc = xppe_equilibrium_check(root.point, root.re, root.im, re, im, d, XPPE_EQ_POINT + n);
  if (rc != XPPE_OK) return rc;
  if ((int)d[XPPE_EQ_FLAGS] & ~(automatic ? XPPE_EQ_CLUSTER : 0)) {
    xppe_set_error("shooting requires resolved stability and separated eigenvalues. Inspect eq first.", NULL);
    return XPPE_ERR_STATE;
  }
  int unstable = (int)d[XPPE_EQ_UNSTABLE], stable = n - unstable;
  if (automatic && (!unstable || !stable)) return 0;
  const double *x = d + XPPE_EQ_POINT;
  rc = xppe_linearize(x, 0, NULL, 0., a, NULL, NULL, NULL);
  if (rc != XPPE_OK) return rc;
  rc = xppe_rhs(0., x, f);
  if (rc != XPPE_OK) return rc;
  void *scratch = malloc(xppe_tangent_bytes(n));
  if (!scratch) {
    xppe_set_error("out of memory for the direction check", NULL);
    return XPPE_ERR_RANGE;
  }
  rc = xppe_tangent_at(scratch, n, x, f, local, noise);
  free(scratch);
  if (rc != XPPE_OK) {
    xppe_set_error("unavailable derivative at the shooting point", NULL);
    return XPPE_ERR_NUMERIC;
  }
  /* Retain the public shoot order of the linearization. Automatic
     branches use XPPAUT's unstable pair first, then the stable pair. */
  rc = xppe_eigenvalues(n, a, re, im);
  if (rc != XPPE_OK) return rc;
  int count = 0;
  for (int pass = 0; pass < (automatic ? 2 : 1); ++pass) {
    for (int i = 0; i < n; ++i) {
      if (im[i] != 0.) continue;
      int forward = growing(re[i]);
      if (automatic) {
        if (forward != (pass == 0) || (forward ? unstable : stable) != 1 ||
            (METHOD == 0 && !forward)) continue;
      } else if (directions != XPPE_SHOOT_BOTH &&
                 forward != (directions == XPPE_SHOOT_UNSTABLE)) continue;
      if (count >= (automatic ? 2 : n)) return XPPE_ERR_NUMERIC;
      rc = make_pair(a, local, x, d[XPPE_EQ_SCALED_CORRECTION], re[i], eps, automatic,
                     out + count*width);
      if (rc != XPPE_OK) {
        if (!automatic) return rc;
        continue; /* Keep any independently verified opposite direction. */
      }
      ++count;
    }
  }
  return count;
}

int xppe_shoot_starts(double eps, int directions, double *out, int length) {
  int rc = xppe_require_model();
  if (rc != XPPE_OK) return rc;
  if (NODE < 1 || NODE > LIMIT || !out || length < NODE*(XPPE_SHOOT_START + 2*NODE) ||
      !isfinite(eps) || eps <= 0. || directions < XPPE_SHOOT_UNSTABLE ||
      directions > XPPE_SHOOT_BOTH) {
    xppe_set_error("give a finite positive offset and space for both starts in up to 32 states", NULL);
    return XPPE_ERR_RANGE;
  }
  if (METHOD == 0 && directions != XPPE_SHOOT_UNSTABLE) {
    xppe_set_error("stable shooting requires an inverse map. Choose unstable directions.", NULL);
    return XPPE_ERR_STATE;
  }
  if (!current()) {
    xppe_set_error("find an equilibrium with the current parameters and method first", NULL);
    return XPPE_ERR_STATE;
  }
  return starts(eps, directions, out, 0);
}

int xppe_manifold_count(void) {
  if (!current()) return 0;
  if (root.count < 0) {
    int pairs = starts(.1*root.step, XPPE_SHOOT_BOTH, root.pairs, 1);
    root.count = pairs > 0 ? 2*pairs : 0;
  }
  return root.count;
}

int xppe_manifold(int k, int *type) {
  XppeRunContext ctx;
  double x[MAXODE], olddt = DELTA_T;
  int rc = xppe_require_integrator();
  if (rc != XPPE_OK) return rc;
  if (k < 0 || k >= xppe_manifold_count()) {
    xppe_set_error("no such manifold branch, find a saddle first", NULL);
    return XPPE_ERR_RANGE;
  }
  double *row = root.pairs + (k/2)*(XPPE_SHOOT_START + 2*NODE);
  int sign = growing(row[XPPE_SHOOT_RATE]) ? 1 : -1;
  memcpy(x, row + XPPE_SHOOT_START + (k%2)*NODE, NODE*sizeof(double));
  if (type) *type = sign;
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
  DELTA_T = sign*fabs(DELTA_T);
  xppe_capture_run(&ctx, sign);
  ctx.pair_error = row[XPPE_SHOOT_OUTPUT_ERROR];
  ctx.root_ratio = row[XPPE_SHOOT_ROOT_RATIO];
  rc = usual_integrate_stuff(x);
  XPPE_GUARD_END;
  DELTA_T = olddt;
  xppe_end_call();
  xppe_finish_run(&ctx, rc);
  return xppe_integration_result(rc);
}
