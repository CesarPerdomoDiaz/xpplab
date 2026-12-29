/* Private numerical screen for sensitive equilibrium spectra.
   Use the XPPAUT LU routines, with the same state scaling as the fixed
   point correction. No eigenvalue is changed by this check. */
#ifndef XPPE_EQ_BOUNDARY_H
#define XPPE_EQ_BOUNDARY_H

#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "xppe.h"
#include "xppe_internal.h"
#include "gear.h"

/* Invert the real representation [B, wI; -wI, B] of B-iwI, with
   B = S^-1 A S - rI. A real shift only needs the original dimension.
   A power-of-two normalization keeps LU and its inverse in range. */
static int xppe_eq_boundary_lu(int n, const double *a, const double *s,
                               double r, double w, double norm, double tolerance,
                               double *lu) {
  int m = w == 0. ? n : 2*n, power, info;
  int pivot[2*XPPE_EQ_CHECK_MAX];
  double b[2*XPPE_EQ_CHECK_MAX], row[XPPE_EQ_CHECK_MAX] = {0};
  double scaled_norm = frexp(norm, &power);
  if (m > n) memset(lu, 0, (size_t)m*m*sizeof(double));
  for (int i = 0; i < n; ++i) {
    for (int j = 0; j < n; ++j) {
      double z = i == j ? a[i*n+i] - r : a[i*n+j]*(s[j]/s[i]);
      lu[i*m+j] = scalbn(z, -power);
      if (m > n) lu[(i+n)*m+j+n] = lu[i*m+j];
    }
    if (m > n) {
      lu[i*m+i+n] = scalbn(w, -power);
      lu[(i+n)*m+i] = -lu[i*m+i+n];
    }
  }
  sgefa(lu, m, m, pivot, &info);
  if (info != -1) return XPPE_EQ_CONDITION;

  /* The inverse has the same block structure. Only its first n columns
     are needed for every absolute row sum, even for complex shifts. */
  for (int j = 0; j < n; ++j) {
    memset(b, 0, (size_t)m*sizeof(double));
    b[j] = 1.;
    sgesl(lu, m, m, pivot, b, 0);
    for (int i = 0; i < n; ++i) {
      row[i] += fabs(b[i]) + (m > n ? fabs(b[i+n]) : 0.);
      if (!isfinite(row[i])) return XPPE_EQ_NUMERIC;
      if (tolerance*scaled_norm*row[i] >= 1.) return XPPE_EQ_CONDITION;
    }
  }
  return 0;
}

/* Repeated differences can give identical matrices and still agree on
   the wrong stability count for a nonnormal problem. Probe the stability
   boundary at each resolved mode's frequency (flow) or angle (map).
   This local roundoff warning covers only the sampled shifts. The
   64-epsilon threshold uses the largest possible order of the real LU.
   A near-neutral mode is already unresolved by the caller.

   Supply a row-major Jacobian of f (flow) or g (map, before subtracting
   the identity), the state x, and the corresponding real and imaginary
   eigenvalue parts. Return a flag for the existing equilibrium evidence. */
static int xppe_eq_boundary_check(int n, const double *x, const double *a,
                                  const double *re, const double *im,
                                  double band, int discrete) {
  const double tolerance = 64.*DBL_EPSILON;
  double s[XPPE_EQ_CHECK_MAX], off[XPPE_EQ_CHECK_MAX] = {0};
  double real[XPPE_EQ_CHECK_MAX], imag[XPPE_EQ_CHECK_MAX];
  double *lu = NULL;
  int count = 0, flag = 0;
  if (n <= 0 || n > XPPE_EQ_CHECK_MAX || !x || !a || !re || !im ||
      !isfinite(band) || band < 0.) return XPPE_EQ_NUMERIC;
  for (int i = 0; i < n; ++i) {
    if (!isfinite(x[i]) || !isfinite(re[i]) || !isfinite(im[i])) return XPPE_EQ_NUMERIC;
    s[i] = fmax(1., fabs(x[i]));
    double radius = discrete ? hypot(re[i], im[i]) : 0.;
    if (!isfinite(radius)) return XPPE_EQ_NUMERIC;
    if (fabs(discrete ? radius-1. : re[i]) <= band || (discrete && !radius)) continue;
    double r = discrete ? re[i]/radius : 0.;
    double w = discrete ? fabs(im[i])/radius : fabs(im[i]);
    int j = 0;
    while (j < count && (real[j] != r || imag[j] != w)) ++j;
    if (j == count) {
      real[count] = r;
      imag[count++] = w;
    }
  }
  if (!count) return 0;
  for (int i = 0; i < n; ++i) {
    for (int j = 0; j < n; ++j)
      if (i != j) off[i] += fabs(a[i*n+j])*(s[j]/s[i]);
    if (!isfinite(off[i]) || !isfinite(a[i*n+i])) return XPPE_EQ_NUMERIC;
  }
  /* For a flow with many ordinary oscillators, bound all imaginary
     shifts at once. A definite symmetric part, with distance d from
     zero by row dominance, gives sigma_min(A-iwI) >= d. In the real
     representation the infinity norm of the inverse is <= sqrt(2n)/d. */
  if (!discrete && count > 1) {
    double gap = INFINITY, norm = 0., freq = 0.;
    const double sign = a[0] < 0. ? -1. : 1.;
    for (int k = 0; k < count; ++k) freq = fmax(freq, imag[k]);
    for (int i = 0; i < n; ++i) {
      double sum = 0.;
      for (int j = 0; j < n; ++j) {
        if (j == i) continue;
        sum += .5*fabs(a[i*n+j]*(s[j]/s[i]) + a[j*n+i]*(s[i]/s[j]));
      }
      gap = fmin(gap, sign*a[i*n+i] - sum);
      norm = fmax(norm, fabs(a[i*n+i]) + off[i]);
    }
    if (gap > 2.*sqrt(2.*n)*tolerance*(norm + freq)) return 0;
  }
  for (int k = 0; k < count; ++k) {
    double r = real[k], w = imag[k], gap = INFINITY, norm = 0.;
    for (int i = 0; i < n; ++i) {
      double diagonal = fabs(a[i*n+i] - r);
      norm = fmax(norm, diagonal + w + off[i]);
      gap = fmin(gap, hypot(diagonal, w) - off[i]);
    }
    if (!isfinite(norm)) { flag = XPPE_EQ_NUMERIC; break; }
    if (!norm) { flag = XPPE_EQ_CONDITION; break; }
    /* Strict row dominance bounds the complex inverse norm by 1/gap,
       hence the real block inverse norm by sqrt(2)/gap. */
    if (gap > 2.*tolerance*norm) continue;
    if (!lu) {
      lu = malloc((size_t)4*n*n*sizeof(double));
      if (!lu) return XPPE_EQ_NUMERIC;
    }
    flag = xppe_eq_boundary_lu(n, a, s, r, w, norm, tolerance, lu);
    if (flag) break;
  }
  free(lu);
  return flag;
}

#endif
