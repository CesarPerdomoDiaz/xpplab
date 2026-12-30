/* Independent local checks on a root returned by XPPAUT's Sing pts.
   The reported root, Newton settings and original spectrum stay unchanged.
   Reuse the engine linearization, XPPAUT eigen() and XPPAUT's LU routines. */
#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "xppe.h"
#include "xppe_internal.h"
#include "gear.h"
#include "xppe_eq_boundary.h"

extern int NODE, METHOD;

#define CHECK_MAX XPPE_EQ_CHECK_MAX

static double margin(double re, double im) {
  return METHOD == 0 ? hypot(re, im) - 1.0 : re;
}

static double scale(double value) {
  return fmax(1.0, fabs(value));
}

#include "xppe_eq_tangent.h"

static int finite_array(int n, const double *v) {
  for (int j = 0; j < n; ++j)
    if (!isfinite(v[j])) return 0;
  return 1;
}

/* J is the derivative of f for a flow or g-I for a fixed point of g.
   In coordinates scaled by S_ii = max(1, |x_i|), estimate the size of the
   next Newton correction and compute 1 / (||S^-1 J S||inf ||S^-1 J^-1 S||inf).
   A small residual can be uninformative near a multiple root. */
static int correction(int n, const double *x, const double *residual,
                      const double *a, double *lu, double *out) {
  int pivots[CHECK_MAX], info;
  double norm = 0, inverse = 0, step = 0;
  double row[CHECK_MAX] = {0}, b[CHECK_MAX];
  for (int i = 0; i < n; ++i) {
    double sum = 0;
    b[i] = residual[i] / scale(x[i]);
    for (int j = 0; j < n; ++j) {
      double z = a[i*n+j] - (METHOD == 0 && i == j ? 1.0 : 0.0);
      lu[i*n+j] = z * (scale(x[j]) / scale(x[i]));
      sum += fabs(lu[i*n+j]);
    }
    if (!isfinite(sum)) return XPPE_EQ_NUMERIC;
    norm = fmax(norm, sum);
  }
  sgefa(lu, n, n, pivots, &info);
  if (info != -1) {
    out[XPPE_EQ_RCOND] = 0;
    return XPPE_EQ_CONDITION;
  }
  sgesl(lu, n, n, pivots, b, 0);
  if (!finite_array(n, b)) return XPPE_EQ_NUMERIC;
  for (int i = 0; i < n; ++i) step = fmax(step, fabs(b[i]));
  out[XPPE_EQ_SCALED_CORRECTION] = step;
  for (int j = 0; j < n; ++j) {
    memset(b, 0, sizeof(double) * (size_t)n);
    b[j] = 1;
    sgesl(lu, n, n, pivots, b, 0);
    if (!finite_array(n, b)) return XPPE_EQ_NUMERIC;
    for (int i = 0; i < n; ++i) row[i] += fabs(b[i]);
  }
  for (int i = 0; i < n; ++i) inverse = fmax(inverse, row[i]);
  if (!(norm > 0) || !(inverse > 0)) return XPPE_EQ_NUMERIC;
  out[XPPE_EQ_RCOND] = 1.0 / (norm * inverse);
  if (!isfinite(out[XPPE_EQ_RCOND])) return XPPE_EQ_NUMERIC;
  return (step > sqrt(DBL_EPSILON) ? XPPE_EQ_CORRECTION : 0) |
         (out[XPPE_EQ_RCOND] < sqrt(DBL_EPSILON) ? XPPE_EQ_CONDITION : 0);
}

static double distance(int n, const double *rr, const double *ri,
                       const double *sr, const double *si) {
  double worst = 0;
  for (int i = 0; i < n; ++i) {
    double d = hypot(rr[i]-sr[i], ri[i]-si[i]);
    if (!isfinite(d)) return INFINITY;
    worst = fmax(worst, d);
  }
  return worst;
}

static int at_point(const double *x, const double *re, const double *im,
                    double *checked_re, double *checked_im, double *out, int len) {
  int rc = xppe_require_model();
  if (rc != XPPE_OK) return rc;
  int n = NODE;
  if (!x || !re || !im || !checked_re || !checked_im || !out || len < XPPE_EQ_EVIDENCE ||
      !finite_array(n, x) || !finite_array(n, re) || !finite_array(n, im)) {
    xppe_set_error("give a finite equilibrium, its finite spectrum and all evidence buffers", NULL);
    return XPPE_ERR_RANGE;
  }
  for (int j = 0; j < XPPE_EQ_EVIDENCE; ++j) out[j] = NAN;
  for (int j = 0; j < n; ++j) checked_re[j] = checked_im[j] = NAN;
  rc = xppe_static_dynamics(x);
  if (rc < 0) return rc;
  if (!rc) {
    out[XPPE_EQ_FLAGS] = XPPE_EQ_UNSUPPORTED;
    return XPPE_OK;
  }

  double *a = malloc(sizeof(double) * (size_t)(3*n*n));
  if (!a) {
    xppe_set_error("out of memory for the equilibrium check", NULL);
    return XPPE_ERR_RANGE;
  }
  double *work = a + n*n, *tangent = work + n*n;
  double noise[CHECK_MAX] = {0};
  double f[CHECK_MAX], rr[CHECK_MAX], ri[CHECK_MAX], sr[CHECK_MAX], si[CHECK_MAX];
  double tr[CHECK_MAX], ti[CHECK_MAX];
  double residual = 0, scaled = 0, norm = 0, derivative_error = 0;
  double difference = 0, closest = INFINITY, separation = INFINITY;
  int flags = 0, stable = 0, unstable = 0;
  rc = xppe_rhs(0., x, f);
  if (rc != XPPE_OK) goto unavailable;
  int local_flags = eq_tangent(n, x, f, tangent, noise);
  if (local_flags == XPPE_EQ_UNSUPPORTED || local_flags < 0) {
    free(a);
    if (local_flags < 0) return local_flags;
    out[XPPE_EQ_FLAGS] = XPPE_EQ_UNSUPPORTED;
    return XPPE_OK;
  }
  flags |= local_flags;
  for (int i = 0; i < n; ++i) {
    if (METHOD == 0) f[i] -= x[i];
    if (!isfinite(f[i])) goto unavailable;
    residual = fmax(residual, fabs(f[i]));
    scaled = fmax(scaled, fabs(f[i]) / scale(x[i]));
  }
  out[XPPE_EQ_RESIDUAL_INF] = residual;
  out[XPPE_EQ_SCALED_RESIDUAL] = scaled;
  if (scaled > sqrt(DBL_EPSILON)) flags |= XPPE_EQ_RESIDUAL;

  rc = xppe_linearize(x, 0, NULL, 0, a, NULL, work, NULL);
  if (rc != XPPE_OK || !finite_array(n*n, a) || !finite_array(n*n, work)) goto unavailable;
  for (int i = 0; i < n; ++i) {
    double r = 0, e = 0, discrepancy = local_flags ? 0 : noise[i];
    for (int j = 0; j < n; ++j) {
      double factor = scale(x[j]) / scale(x[i]);
      r += fabs(a[i*n+j]) * factor;
      e += fabs(work[i*n+j]) * factor;
      if (!local_flags) discrepancy += fabs(a[i*n+j] - tangent[i*n+j]) * factor;
    }
    if (!isfinite(r) || !isfinite(e) || !isfinite(discrepancy)) goto unavailable;
    norm = fmax(norm, r);
    derivative_error = fmax(derivative_error, fmax(e, discrepancy));
  }
  flags |= correction(n, x, f, a, work, out);
  rc = xppe_eigenvalues(n, a, rr, ri);
  if (rc != XPPE_OK) goto unavailable;
  xppe_match_eigenvalues(n, re, im, rr, ri);
  double raw = distance(n, re, im, rr, ri);
  if (!isfinite(raw)) goto unavailable;
  out[XPPE_EQ_RAW_DIFFERENCE] = raw;
  for (int i = 0; i < n; ++i) {
    checked_re[i] = rr[i];
    checked_im[i] = ri[i];
  }

  /* A small matrix discrepancy can still move a sensitive eigenvalue.
     Keep the local check separate from the two repeat measurements. */
  if (!local_flags) {
    rc = xppe_eigenvalues(n, tangent, tr, ti);
    if (rc != XPPE_OK) goto unavailable;
    xppe_match_eigenvalues(n, rr, ri, tr, ti);
    derivative_error = fmax(derivative_error, distance(n, rr, ri, tr, ti));
  }

  /* Repeat at two fixed central steps independently of Ridders' chosen
     extrapolation. Match complete spectra, without assuming a fixed order. */
  for (int k = 0; k < 2; ++k) {
    rc = xppe_linearize(x, 0, NULL, k ? 5e-5 : 1e-4, work, NULL, NULL, NULL);
    if (rc != XPPE_OK || !finite_array(n*n, work)) goto unavailable;
    rc = xppe_eigenvalues(n, work, sr, si);
    if (rc != XPPE_OK) goto unavailable;
    xppe_match_eigenvalues(n, rr, ri, sr, si);
    difference = fmax(difference, distance(n, rr, ri, sr, si));
  }
  double floor = 8.0 * sqrt(DBL_EPSILON) * fmax(1., norm);
  double band = fmax(floor, fmax(2.*raw, 4.*fmax(difference, derivative_error)));
  if (!isfinite(band)) goto unavailable;
  out[XPPE_EQ_REPEAT_DIFFERENCE] = difference;
  out[XPPE_EQ_BAND] = band;
  for (int i = 0; i < n; ++i) {
    double original = margin(re[i], im[i]), checked = margin(rr[i], ri[i]);
    if (!isfinite(original) || !isfinite(checked)) goto unavailable;
    closest = fmin(closest, fabs(checked));
    if (fabs(checked) <= band) flags |= XPPE_EQ_NEUTRAL;
    if ((checked > 0) != (original > 0) || (checked < 0) != (original < 0))
      flags |= XPPE_EQ_DISAGREE;
    if (checked < 0) ++stable;
    if (checked > 0) ++unstable;
    for (int j = 0; j < i; ++j) {
      double d = hypot(rr[i]-rr[j], ri[i]-ri[j]);
      if (!isfinite(d)) goto unavailable;
      separation = fmin(separation, d);
    }
  }
  out[XPPE_EQ_MARGIN] = closest;
  flags |= xppe_eq_boundary_check(n, x, a, rr, ri, band, METHOD == 0);
  /* The crossing check admits a single neutral pair. Do not let that
     hide an unreliable companion in either independent linearization. */
  if (!local_flags && !(flags & (XPPE_EQ_CONDITION | XPPE_EQ_NUMERIC)) &&
      memcmp(a, tangent, (size_t)n*n*sizeof(double)))
    flags |= xppe_eq_boundary_check(n, x, tangent, tr, ti, band, METHOD == 0);
  if (n > 1) {
    out[XPPE_EQ_SEPARATION] = separation;
    if (separation <= 2.*band) flags |= XPPE_EQ_CLUSTER;
  }
  if (!(flags & ~XPPE_EQ_CLUSTER)) {
    out[XPPE_EQ_STABLE] = stable;
    out[XPPE_EQ_UNSTABLE] = unstable;
  }
  out[XPPE_EQ_FLAGS] = flags;
  free(a);
  return XPPE_OK;

unavailable:
  free(a);
  if (rc != XPPE_OK && rc != XPPE_ERR_NUMERIC) return rc;
  out[XPPE_EQ_FLAGS] = flags | XPPE_EQ_NUMERIC;
  return XPPE_OK;
}

int xppe_equilibrium_check(const double *x, const double *re, const double *im,
                           double *checked_re, double *checked_im, double *out, int len) {
  int rc = at_point(x, re, im, checked_re, checked_im, out, len);
  if (rc != XPPE_OK || len < XPPE_EQ_POINT + NODE) return rc;

  int n = NODE;
  for (int j = 0; j < 5; ++j) out[XPPE_EQ_RAW_FLAGS+j] = out[j];
  out[XPPE_EQ_DRIFT] = 0;
  memcpy(out + XPPE_EQ_POINT, x, sizeof(double) * (size_t)n);
  int flags = (int)out[XPPE_EQ_FLAGS];
  /* An uncertain sign, a singular Jacobian or a failed check cannot be
     resolved by moving the evaluation point. For an expressly requested
     local check, only revisit regular roots whose spectrum is separated
     from the stability boundary. A cluster can still hide the spectral
     type. Never discard that warning on a subsequent evaluation. Bound
     the estimated and observed displacement by a central-difference
     scale, independent of the model's possibly loose Newton tolerance. */
  double radius = cbrt(DBL_EPSILON);
  const int accuracy = XPPE_EQ_RESIDUAL | XPPE_EQ_CORRECTION;
  if (n > CHECK_MAX || !(flags & accuracy) || (flags & ~(accuracy | XPPE_EQ_CLUSTER)) ||
      !(out[XPPE_EQ_SCALED_CORRECTION] <= radius)) return XPPE_OK;
  double z[CHECK_MAX], work[CHECK_MAX*CHECK_MAX + 5*CHECK_MAX], drift = 0;
  int ierr = 1;
  memcpy(z, x, sizeof(double) * (size_t)n);
  XPPE_GUARD_BEGIN((void)0);
  rooter(z, 1e-12, 1e-5, radius, work, &ierr, 12, n);
  XPPE_GUARD_END;
  if (ierr || !finite_array(n, z)) return XPPE_OK;
  for (int j = 0; j < n; ++j)
    drift = fmax(drift, fabs(z[j]-x[j]) / scale(x[j]));
  if (!(drift > 0) || drift > radius) return XPPE_OK;

  /* Repeat every screen, still matching the original XPPAUT eigenvalues.
     A second failed evaluation never replaces or upgrades the first. */
  double trial[XPPE_EQ_EVIDENCE], rr[CHECK_MAX], ri[CHECK_MAX];
  rc = at_point(z, re, im, rr, ri, trial, XPPE_EQ_EVIDENCE);
  if (rc != XPPE_OK || ((int)trial[XPPE_EQ_FLAGS] & ~XPPE_EQ_CLUSTER) ||
      trial[XPPE_EQ_SCALED_CORRECTION] >= out[XPPE_EQ_SCALED_CORRECTION] ||
      trial[XPPE_EQ_SCALED_RESIDUAL] >= out[XPPE_EQ_SCALED_RESIDUAL]) return rc;
  trial[XPPE_EQ_FLAGS] = (int)trial[XPPE_EQ_FLAGS] | (flags & XPPE_EQ_CLUSTER);
  memcpy(out, trial, sizeof trial);
  memcpy(out + XPPE_EQ_POINT, z, sizeof(double) * (size_t)n);
  memcpy(checked_re, rr, sizeof(double) * (size_t)n);
  memcpy(checked_im, ri, sizeof(double) * (size_t)n);
  out[XPPE_EQ_DRIFT] = drift;
  return XPPE_OK;
}
