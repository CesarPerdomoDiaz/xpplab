/* Stored samples only. Neither selecting nor comparing a row runs the solver. */
#ifndef XPPS_PLOT_CURSOR_H
#define XPPS_PLOT_CURSOR_H

#include <math.h>
#include <string.h>

#include "app.h"

/* Collect hover input after axis setup. Apply it on the next frame so the
   readouts and both plots see the same sample regardless of drawing order. */
static inline void cursor_sync(PlotCursor *c, int frame, int rows, int frozen) {
  if (c->hover_frame > 0 && c->hover_frame == frame - 1) {
    if (!c->hold) c->row = c->hover;
    c->hover_frame = 0;
  }
  if (c->row >= rows) c->row = rows - 1;
  if (c->row < 0) c->row = 0;
  if (c->frozen > frozen) c->frozen = 0;
}

static inline void cursor_step(PlotCursor *c, int rows, int direction) {
  if (direction < 0 && c->row > 0) c->row--;
  if (direction > 0 && c->row + 1 < rows) c->row++;
  c->hold = true;
}

/* Distances in screen pixels allow different axis scales and units.
   The first row wins a tie (a repeated point or a self-intersection). */
typedef struct {
  int row;
  double distance2;
} PlotPick;

static inline void cursor_consider(PlotPick *pick, int row, double dx, double dy) {
  double d = dx * dx + dy * dy;
  if (isfinite(d) && (pick->row < 0 || d < pick->distance2)) {
    pick->row = row;
    pick->distance2 = d;
  }
}

static inline int cursor_column(const Trajectory *t, const char *name) {
  for (int j = 1; j < t->ncols; ++j)
    if (strcmp(t->names[j], name) == 0) return j;
  return -1;
}

/* Row numbers, nearest neighbours and interpolated values can all give
   misleading differences. Require a unique exact coordinate in each run,
   including for backwards integration and non-monotone output. */
typedef struct {
  int row;
  const char *reason;
} PlotMatch;

static inline PlotMatch cursor_match(const Trajectory *t, int row, const Trajectory *f) {
  if (!f) return (PlotMatch){-1, NULL};
  if (t->poincare_mode == 3 || f->poincare_mode == 3)
    return (PlotMatch){-1, "Return intervals are not timestamps."};
  if (t->discrete != f->discrete)
    return (PlotMatch){-1, "Iterations and times differ."};
  if (t->poincare_mode != f->poincare_mode ||
      (t->poincare_mode &&
       (t->section_variable != f->section_variable || t->section_sign != f->section_sign ||
        (t->poincare_mode == 1 && t->section_plane != f->section_plane))))
    return (PlotMatch){-1, "Different Poincaré settings."};
  if (row < 0 || row >= t->nrows || !isfinite(t->cols[0][row]))
    return (PlotMatch){-1, "No finite coordinate."};
  double x = t->cols[0][row];
  int match = -1;
  for (int i = 0; i < f->nrows; ++i) {
    if (f->cols[0][i] != x) continue;
    if (match >= 0) return (PlotMatch){-1, "Repeated coordinate in frozen run."};
    match = i;
  }
  if (match < 0)
    return (PlotMatch){-1, t->discrete ? "No exact iteration match." : "No exact time match."};
  for (int i = 0; i < t->nrows; ++i)
    if (i != row && t->cols[0][i] == x)
      return (PlotMatch){-1, "Repeated coordinate in current run."};
  return (PlotMatch){match, NULL};
}

#endif
