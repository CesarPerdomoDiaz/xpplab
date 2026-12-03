/* Drive successive frames of the desktop overlay cache with a known vector
   field. Count evaluations as well as checking the actual rendered segments. */
#include "app.h"
#include <math.h>
#include <stdio.h>

static int samples, contours, failures;
static double gain = 1;

static int rhs(double t, const double *x, double *f) {
  (void)t;
  samples++;
  f[0] = gain;
  f[1] = x[2];
  f[2] = 0;
  return XPPE_OK;
}

bool app_compute_nullclines(App *a, double xlo, double xhi, double ylo, double yhi, int grid) {
  contours++;
  a->pp.xlo = xlo;
  a->pp.xhi = xhi;
  a->pp.ylo = ylo;
  a->pp.yhi = yhi;
  a->pp.nc_grid = grid;
  a->pp.nc_dirty = false;
  return true;
}

static void check(bool result, const char *what) {
  if (!result) {
    fprintf(stderr, "FAIL: %s\n", what);
    failures++;
  }
}

int main(void) {
  static App a;
  xpp_instance engine = {0};
  double ic[] = {0, 0, 0}, w[] = {-1, 1, -1, 1};
  int field = APP_FIELD_GRID * APP_FIELD_GRID;
  engine.api.xppe_rhs = rhs;
  a.eng = &engine;
  a.ic = ic;
  a.nvars = 3;
  a.meth = 3;
  a.pp.yvar = 1;
  a.pp.grid = 100;
  a.pp.nullclines = a.pp.dirfield = true;
  app_phase_overlays(&a, w, false);
  check(samples == field && contours == 1 && a.pp.nc_grid == 100, "initial full overlays");
  check(a.pp.field_n == 2 * field && a.pp.field_x[1] > a.pp.field_x[0] &&
        a.pp.field_y[1] == a.pp.field_y[0], "positive horizontal arrows");
  app_phase_overlays(&a, w, true);
  check(samples == field && contours == 1, "idle drag does no work");
  gain = -1;
  ic[2] = 1;
  a.pp.nc_dirty = a.pp.field_dirty = true;
  app_phase_overlays(&a, w, true);
  check(samples == 2 * field && contours == 2 && a.pp.nc_grid == 32, "edited drag preview");
  check(a.pp.field_x[1] < a.pp.field_x[0] && a.pp.field_y[1] > a.pp.field_y[0],
        "edited gain and off-plane IC in arrow");
  gain = 1;
  a.pp.nc_dirty = a.pp.field_dirty = true;
  app_phase_overlays(&a, w, true);
  check(a.pp.field_x[1] > a.pp.field_x[0], "latest edit replaces previous direction");
  app_phase_overlays(&a, w, false);
  app_phase_overlays(&a, w, false);
  check(samples == 3 * field && contours == 4 && a.pp.nc_grid == 100, "one full refresh on release");
  w[1] = 3;
  app_phase_overlays(&a, w, false);
  check(samples == 4 * field && contours == 5, "viewport invalidates both");
  a.pp.yvar = 0;
  app_phase_overlays(&a, w, false);
  check(!a.pp.field_n && a.pp.nc_dirty, "same axes leave no previous overlay");
  a.pp.yvar = 2;
  app_phase_overlays(&a, w, false);
  check(samples == 5 * field && a.pp.field_y[1] == a.pp.field_y[0], "new projection");
  a.pp.nullclines = a.pp.dirfield = false;
  a.pp.nc_dirty = a.pp.field_dirty = true;
  app_phase_overlays(&a, w, false);
  check(samples == 5 * field && contours == 6, "hidden overlays do no work");
  return failures != 0;
}
