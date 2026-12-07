#ifndef XPPS_HOPF_PROJECTION_H
#define XPPS_HOPF_PROJECTION_H

/* Internal result at one directional finite-difference step. */
typedef struct {
  double l1, omega, roundoff, equilibrium_residual, real_part;
  double qr[2], qi[2], pr[2], pi[2];
} xpps_hopf_projection;

int xpps_planar_hopf_step(const double *x, double h, xpps_hopf_projection *result);
#endif
