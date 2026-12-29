/* Numerical evidence for a spectrum already computed by XPPAUT.
   This screen never moves a point, edits the raw flag or locates an
   event. Its clearance test is a warning rule, not an error bound. */
#ifndef XPPE_AUTO_FLOQUET_H
#define XPPE_AUTO_FLOQUET_H

#include <float.h>
#include <math.h>
#include "xppe.h"

static int xppe_screen_floquet(int n, int flags, int raw_stable,
                               const double *re, const double *im,
                               double out[XPPE_FL_COUNT]) {
  for (int j = 0; j < XPPE_FL_COUNT; ++j) out[j] = NAN;
  if (n < 2) flags |= XPPE_FL_UNSUPPORTED;
  for (int j = 0; j < n; ++j) {
    /* FLOWKM writes (1e30, 1e30) for an infinite generalized eigenvalue. */
    if (!isfinite(re[j]) || !isfinite(im[j]) || (re[j] == 1e30 && im[j] == 1e30))
      flags |= XPPE_FL_MISSING;
  }
  if (n >= 2 && !(flags & XPPE_FL_MISSING)) {
    /* send_mult receives FLOWKM's deflated phase estimate in slot zero,
       before AUTO sorts anything. Never silently take a transverse
       multiplier as a better phase estimate near a fold. */
    const double phase = hypot(re[0] - 1., im[0]);
    const double band = 8. * fmax(sqrt(DBL_EPSILON), phase);
    double closest = INFINITY, radius = 0.;
    int nearest = 0, outside = 0;
    for (int j = 1; j < n; ++j) {
      double r = hypot(re[j], im[j]), gap = fabs(r - 1.);
      if (!isfinite(r)) flags |= XPPE_FL_MISSING;
      if (r > radius) radius = r;
      if (r > 1.) ++outside;
      if (gap < closest) {
        closest = gap;
        nearest = j;
      }
    }
    if (!isfinite(phase) || !isfinite(band) || !nearest) flags |= XPPE_FL_MISSING;
    if (!(flags & XPPE_FL_MISSING)) {
      /* AUTO resumes suspended cycle detection below phase error .01.
         The additional clearance test screens ambiguous radial signs. */
      if (phase >= .01) flags |= XPPE_FL_PHASE;
      if (closest <= band) flags |= XPPE_FL_NEAR;
      if (raw_stable != (outside == 0)) flags |= XPPE_FL_CONFLICT;
      out[XPPE_FL_PHASE_ERROR] = phase;
      out[XPPE_FL_BAND] = band;
      out[XPPE_FL_NEAREST] = nearest;
      out[XPPE_FL_GAP] = closest;
      out[XPPE_FL_RADIUS] = radius;
      out[XPPE_FL_OUTSIDE] = outside;
    }
  }
  out[XPPE_FL_FLAGS] = flags;
  return flags;
}

#endif
