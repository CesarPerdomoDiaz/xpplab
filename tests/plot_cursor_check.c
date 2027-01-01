/* Linked plot selection and exact frozen comparisons, without a desktop. */
#include <stdio.h>

#include "plot_cursor.h"

static int failures;

static void check(bool result, const char *description) {
  if (result) return;
  fprintf(stderr, "FAIL: %s\n", description);
  failures++;
}

static void no_match(Trajectory *current, int row, Trajectory *frozen, const char *why) {
  PlotMatch m = cursor_match(current, row, frozen);
  check(m.row < 0 && m.reason && m.reason[0], why);
}

int main(void) {
  PlotPick p = {-1, 0};
  cursor_consider(&p, 0, NAN, 0);
  cursor_consider(&p, 1, 0, INFINITY);
  check(p.row == -1, "invalid samples skipped");
  cursor_consider(&p, 2, 1, 8);
  cursor_consider(&p, 3, 3, 4);
  cursor_consider(&p, 4, -4, 3);
  check(p.row == 3, "nearest point in both dimensions, first row wins a tie");
  PlotCursor c = {.linked = true, .hover = p.row, .hover_frame = 11, .frozen = 2};
  cursor_sync(&c, 11, 5, 2);
  check(c.row == 0, "selection unchanged for second plot in same frame");
  cursor_sync(&c, 12, 5, 2);
  check(c.row == 3 && c.frozen == 2, "hover shared on next frame");
  cursor_step(&c, 5, 1);
  cursor_step(&c, 5, 1);
  c.hover_frame = 12;
  cursor_sync(&c, 13, 5, 2);
  check(c.hold && c.row == 4, "stepping holds selection at last row");
  cursor_sync(&c, 14, 2, 0);
  check(c.row == 1 && c.frozen == 0, "shorter rerun after erase");
  cursor_step(&c, 2, -1);
  cursor_step(&c, 2, -1);
  check(c.row == 0, "stepping stops at first row");

  double times[] = {0, 1, 2, 3}, backwards[] = {3, 2, 1.5, 1, 0};
  double *current_cols[] = {times}, *frozen_cols[] = {backwards};
  char names[][APP_NAME_LEN] = {"T", "Y", "X"};
  Trajectory t = {.nrows = 4, .cols = current_cols};
  Trajectory f = {.nrows = 5, .cols = frozen_cols, .ncols = 3, .names = names};
  check(cursor_column(&f, "X") == 2 && cursor_column(&f, "Z") == -1,
        "named column lookup and missing variable");
  PlotMatch m = cursor_match(&t, 1, &f);
  check(m.row == 3 && !m.reason, "match a stored time across unequal reversed grids");
  backwards[3] = nextafter(1., 2.);
  no_match(&t, 1, &f, "nearby time is not a match");
  backwards[3] = 2;
  no_match(&t, 2, &f, "duplicate frozen time");
  backwards[3] = 1;
  times[1] = 2;
  no_match(&t, 2, &f, "duplicate current time");
  times[1] = NAN;
  no_match(&t, 1, &f, "non-finite current time");
  no_match(&t, 4, &f, "outside current run");
  t.discrete = true;
  no_match(&t, 2, &f, "iteration vs time");
  f.discrete = true;
  check(cursor_match(&t, 2, &f).row == 1, "same map iteration");
  t.discrete = f.discrete = false;
  t.poincare_mode = 1;
  no_match(&t, 2, &f, "section vs trajectory");
  f.poincare_mode = 1;
  f.section_plane = 1;
  no_match(&t, 2, &f, "different section planes");
  t.section_plane = 1;
  check(cursor_match(&t, 2, &f).row == 1, "same crossing time and plane");
  t.section_sign = -1;
  no_match(&t, 2, &f, "different crossing directions");
  t.poincare_mode = f.poincare_mode = 3;
  t.section_sign = 0;
  no_match(&t, 2, &f, "return intervals are not timestamps");
  if (!failures) puts("Linked plot cursor checks passed.");
  return failures != 0;
}
