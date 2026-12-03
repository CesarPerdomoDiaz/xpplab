/* Sample only visible overlays whose inputs have changed. The UI thread takes
   the samples after processing edits, so a previous drag cannot finish late. */
#include "app.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

static void direction_field(App *a, const double w[4]) {
  PhasePlane *p = &a->pp;
  double dx = (w[1] - w[0]) / (APP_FIELD_GRID - 1);
  double dy = (w[3] - w[2]) / (APP_FIELD_GRID - 1);
  double *x = malloc(sizeof(double) * (size_t)a->nvars);
  double *f = malloc(sizeof(double) * (size_t)a->nvars);
  int i, j;
  p->field_n = 0;
  if (x && f) {
    memcpy(x, a->ic, sizeof(double) * (size_t)a->nvars);
    for (i = 0; i < APP_FIELD_GRID; i++)
      for (j = 0; j < APP_FIELD_GRID; j++) {
        double px = w[0] + i * dx, py = w[2] + j * dy;
        double u, v, m;
        int n = p->field_n;
        x[p->xvar] = px;
        x[p->yvar] = py;
        if (a->eng->api.xppe_rhs(0, x, f) != XPPE_OK) continue;
        u = (f[p->xvar] - (a->meth == 0 ? px : 0)) / dx;
        v = (f[p->yvar] - (a->meth == 0 ? py : 0)) / dy;
        m = hypot(u, v);
        if (!(m > 0) || !isfinite(m)) continue;
        /* Fixed length in grid cells, centred at the sample. */
        p->field_x[n] = px - 0.2 * (u / m) * dx;
        p->field_y[n] = py - 0.2 * (v / m) * dy;
        p->field_x[n + 1] = px + 0.2 * (u / m) * dx;
        p->field_y[n + 1] = py + 0.2 * (v / m) * dy;
        p->field_n += 2;
      }
    memcpy(p->field_window, w, sizeof p->field_window);
    p->field_xvar = p->xvar;
    p->field_yvar = p->yvar;
    p->field_dirty = false;
  }
  free(f);
  free(x);
}

void app_phase_overlays(App *a, const double w[4], bool dragging) {
  PhasePlane *p = &a->pp;
  int grid = dragging && p->grid > 32 ? 32 : p->grid;
  if (p->xvar == p->yvar || !(w[1] > w[0] && w[3] > w[2])) {
    p->ncx_n = p->ncy_n = p->field_n = 0;
    p->nc_dirty = p->field_dirty = true;
    return;
  }
  if (p->nullclines && (p->nc_dirty || p->xlo != w[0] || p->xhi != w[1] ||
                         p->ylo != w[2] || p->yhi != w[3] ||
                         (!dragging && p->nc_grid != grid)))
    app_compute_nullclines(a, w[0], w[1], w[2], w[3], grid);
  if (p->dirfield && (p->field_dirty || p->xvar != p->field_xvar ||
                      p->yvar != p->field_yvar ||
                      memcmp(w, p->field_window, sizeof p->field_window)))
    direction_field(a, w);
}
