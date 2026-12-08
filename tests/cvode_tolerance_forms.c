/* Exercise both tolerance forms of the bundled CVODE library. XPPAUT's
   model language exposes SS only. SV accepts a scalar rtol and a vector
   of absolute tolerances in the order of the state variables. */
#include "cvode.h"
#include "cvdense.h"
#include <math.h>
#include <stdio.h>

static void rhs(integer n, real t, N_Vector y, N_Vector dy, void *unused) {
  (void)n; (void)unused;
  N_VIth(dy,0) = -100*(N_VIth(y,0)-cos(t))-sin(t);
  N_VIth(dy,1) = 0;
}

static double solve(int mode, double rtol, double a0, double a1) {
  N_Vector y = N_VNew(2, NULL), atol = N_VNew(2, NULL);
  double t = 0, worst = 0;
  if (!y || !atol) {
    if (y) N_VFree(y);
    if (atol) N_VFree(atol);
    return NAN;
  }
  N_VIth(y,0) = 1; N_VIth(y,1) = 1;
  N_VIth(atol,0) = a0; N_VIth(atol,1) = a1;
  void *mem = CVodeMalloc(2, rhs, t, y, BDF, NEWTON, mode, &rtol,
                          mode == SS ? (void *)&a0 : (void *)atol,
                          NULL, NULL, FALSE, NULL, NULL, NULL);
  if (!mem) worst = NAN;
  else {
    CVDense(mem, NULL, NULL);
    for (int i=1; i<=64; ++i) {
      if (CVode(mem, i/16.0, y, &t, NORMAL) != SUCCESS) { worst = NAN; break; }
      worst = fmax(worst, fabs(N_VIth(y,0)-cos(t)));
    }
  }
  CVodeFree(mem); N_VFree(y); N_VFree(atol);
  return worst;
}

int main(void) {
  double scalar = solve(SS, 1e-7, 1e-11, 0);
  double uniform = solve(SV, 1e-7, 1e-11, 1e-11);
  double tight = solve(SV, 0, 1e-11, 1e-3);
  double loose = solve(SV, 0, 1e-3, 1e-11);
  double loose_rel = solve(SS, 1e-3, 1e-11, 0);
  printf("scalar=%g uniform-vector=%g tight-active=%g loose-active=%g loose-relative=%g\n",
         scalar,uniform,tight,loose,loose_rel);
  return !(scalar == uniform && scalar < 1e-6 && tight < 1e-8 &&
           loose > 100 * tight && loose_rel > 100 * scalar);
}
