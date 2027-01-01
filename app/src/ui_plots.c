/* Time series and phase-plane plots. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <SDL3/SDL.h>

#include "export.h"
#include "gui_backend.h"
#include "plot_cursor.h"
#include "ui.h"

static const ImVec4_c palette[] = {
    {0.12f, 0.47f, 0.71f, 1}, {0.84f, 0.15f, 0.16f, 1}, {0.17f, 0.63f, 0.17f, 1},
    {0.58f, 0.40f, 0.74f, 1}, {1.00f, 0.50f, 0.05f, 1}, {0.55f, 0.34f, 0.29f, 1},
    {0.89f, 0.47f, 0.76f, 1}, {0.50f, 0.50f, 0.50f, 1}, {0.74f, 0.74f, 0.13f, 1},
    {0.09f, 0.75f, 0.81f, 1}};
#define NPAL ((int)(sizeof palette / sizeof palette[0]))

static ImVec4_c faded(ImVec4_c c) {
  c.w = 0.35f;
  return c;
}

/* ---- Time series ---------------------------------------------------------- */

static PlotView time_view;

static PlotMatch cursor_controls(App *a, int where);
static void cursor_draw(App *a, int where, int x, int y, PlotMatch match);

/* The many runs (Workspace > Many runs), coloured by how each ended: the
   flag that stopped it, or the direction it was shot in. */
static ImVec4_c ending_colour(const RunSet *r, int i) {
  static const unsigned c[] = {0x2ca02c, 0xd62728, 0x1f77b4, 0x7f7f7f, 0x9467bd,
                               0xff7f0e, 0x8c564b, 0xe377c2};
  int k = r->shoot ? i / 2 : r->event[i];
  return HEX(c[((k % 8) + 8) % 8]);
}

/* In a phase plane the samples of a map can alternate across the fixed
   point. Connecting them would add states that were never visited. */
static void draw_path(const char *id, const Trajectory *t, int x, int y,
                      ImVec4_c color, float width) {
  if (t->nrows <= 0) return;
  if (t->discrete && x != 0)
    ImPlot_PlotScatter_doublePtrdoublePtr(id, t->cols[x], t->cols[y], t->nrows,
                                         SpecMarker(color, ImPlotMarker_Circle, 3));
  else
    ImPlot_PlotLine_doublePtrdoublePtr(id, t->cols[x], t->cols[y], t->nrows,
                                      Spec(color, width));
}

static void draw_many(App *a, int xc, int yc) {
  RunSet *r = &a->many;
  int i;
  bool shown[64] = {0};
  if (!r->show || xc < 0 || yc < 0) return;
  for (i = 0; i < r->n; i++) {
    const Trajectory *t = &r->runs[i];
    char id[96];
    int e = r->shoot ? i / 2 : r->event[i];
    if (xc >= t->ncols || yc >= t->ncols) continue;
    if (e >= 0 && e < 64 && !shown[e]) {
      if (r->shoot) snprintf(id, sizeof id, "eigenvalue %.4g##m%d", r->lambda[i], i);
      else if (e == 0) snprintf(id, sizeof id, "ran to the end##m%d", i);
      else snprintf(id, sizeof id, "stopped by flag %d##m%d", e, i);
      shown[e] = true;
    } else
      snprintf(id, sizeof id, "##m%d", i);
    draw_path(id, t, xc, yc, ending_colour(r, i), 1.0f);
  }
}

void ui_time_plot(App *a) {
  int j, k;
  ImPlotAxisFlags fit;
  if (!igBegin(WIN_TIME, &a->show_time, 0)) {
    igEnd();
    return;
  }
  if (!a->model_ok) {
    igTextDisabled("Open a model to see its solution here.");
    igEnd();
    return;
  }
  if (Button("Variables...")) igOpenPopup_Str("cols", 0);
  Tooltip("Choose which variables to plot.");
  if (igBeginPopup("cols", 0)) {
    for (j = 1; j < a->ncols; j++) igCheckbox(a->cols[j], &a->plot_col[j]);
    igEndPopup();
  }
  igSameLine(0, -1);
  {
    static unsigned fitted;
    if (Button("Fit") || fitted != a->fit_serial) {
      time_view.zoomed = false;
      ImPlot_SetNextAxesToFit();
    }
    fitted = a->fit_serial;
  }
  Tooltip("Fit the axes to the data and keep them fitted as it changes "
          "(W F). Double-click the plot does the same.");
  igSameLine(0, -1);
  ui_export_button(a, FIG_TIME);
  igSameLine(0, -1);
  ui_notes_menu(a, FIG_TIME);
  PlotMatch match = cursor_controls(a, FIG_TIME);
  if (!a->plot_cursor.linked)
    ui_view_hint(&time_view, "Drag to pan, scroll to zoom, right-click for options.");

  if (ImPlot_BeginPlot("##time", V2(-1, -1), ImPlotFlags_NoTitle)) {
    /* The axes fit the data, run after run, until the user zooms in. */
    fit = ui_view_follow(a, &time_view, "t", NULL) ? ImPlotAxisFlags_AutoFit : 0;
    ImPlot_SetupAxes("t", NULL, fit, fit);
    gui_space_y_ticks();
    ImPlot_SetupLegend(ImPlotLocation_NorthEast, 0);
    for (k = 0; k < a->nfrozen; k++) {
      Trajectory *t = &a->frozen[k];
      for (j = 1; j < t->ncols && j < a->ncols; j++) {
        char id[96];
        if (!a->plot_col[j]) continue;
        snprintf(id, sizeof id, "##f%d_%d", k, j);
        ImPlot_PlotLine_doublePtrdoublePtr(id, t->cols[0], t->cols[j], t->nrows,
                                           Spec(faded(palette[(j - 1) % NPAL]),
                                                1.0f));
      }
    }
    for (j = 1; j < a->ncols; j++)
      if (a->plot_col[j]) {
        draw_many(a, 0, j);
        break; /* the first variable shown: many runs of all are a tangle */
      }
    if (a->have_traj)
      for (j = 1; j < a->traj.ncols; j++) {
        if (!a->plot_col[j]) continue;
        ImPlot_PlotLine_doublePtrdoublePtr(a->traj.names[j], a->traj.cols[0],
                                           a->traj.cols[j], a->traj.nrows,
                                           Spec(palette[(j - 1) % NPAL], 2.0f));
      }
    cursor_draw(a, FIG_TIME, 0, 0, match);
    ui_notes_draw(a, FIG_TIME);
    ui_figure_limits(FIG_TIME);
    ui_view_end(&time_view, false);
    ImPlot_EndPlot();
    ui_figure_rect(FIG_TIME);
  }
  igEnd();
}

/* ---- Array plot ------------------------------------------------------------ */

/* XPPAUT's array plot: many variables (say, the cells of a chain) against
   time, as colours. */
void ui_array_plot(App *a) {
  enum { MAXT = 800 };
  static double *grid;
  static size_t grid_cap;
  static PlotView view;
  int first, last, rows, cols, i, j, step;
  ImPlotAxisFlags fit;
  double lo = 1e300, hi = -1e300;
  if (!igBegin(WIN_ARRAY, &a->show_array, 0)) {
    igEnd();
    return;
  }
  if (!a->have_traj || a->ncols < 3) {
    igTextDisabled("Run a model with several variables to see them as an array.");
    igEnd();
    return;
  }
  if (a->array_first < 1 || a->array_first >= a->ncols) a->array_first = 1;
  if (a->array_last < a->array_first || a->array_last >= a->ncols)
    a->array_last = a->nvars < a->ncols ? a->nvars : a->ncols - 1;
  igSetNextItemWidth(110);
  Combo("from", &a->array_first, a->cols, a->ncols);
  igSameLine(0, -1);
  igSetNextItemWidth(110);
  Combo("to", &a->array_last, a->cols, a->ncols);
  igSameLine(0, -1);
  {
    static unsigned fitted;
    if (Button("Fit") || fitted != a->fit_serial) view.zoomed = false;
    fitted = a->fit_serial;
  }
  Tooltip("Fit the axes to the data and keep them fitted as it changes. "
          "Double-click the plot does the same.");
  ui_view_hint(&view, NULL);
  if (a->array_first < 1) a->array_first = 1;
  if (a->array_last < a->array_first) a->array_last = a->array_first;
  first = a->array_first;
  last = a->array_last;
  rows = last - first + 1;
  step = a->traj.nrows > MAXT ? (a->traj.nrows + MAXT - 1) / MAXT : 1;
  cols = (a->traj.nrows + step - 1) / step;
  if ((size_t)rows * (size_t)cols > grid_cap) {
    free(grid);
    grid_cap = (size_t)rows * (size_t)cols;
    grid = malloc(sizeof(double) * grid_cap);
  }
  if (!grid || cols < 1) {
    igEnd();
    return;
  }
  /* Row 0 is drawn at the top: put the last variable there. */
  for (i = 0; i < rows; i++)
    for (j = 0; j < cols; j++) {
      double v = a->traj.cols[last - i][j * step];
      grid[(size_t)i * cols + j] = v;
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
  if (!(hi > lo)) hi = lo + 1;
  if (ImPlot_BeginPlot("##array", V2(-90, -1), ImPlotFlags_NoTitle | ImPlotFlags_NoLegend)) {
    ImPlotPoint_c bmin = {a->traj.cols[0][0], first - 0.5};
    ImPlotPoint_c bmax = {a->traj.cols[0][a->traj.nrows - 1], last + 0.5};
    fit = ui_view_follow(a, &view, "t", "variable") ? ImPlotAxisFlags_AutoFit : 0;
    ImPlot_SetupAxes("t", "variable", fit, fit);
    ImPlot_PushColormap_PlotColormap(ImPlotColormap_Viridis);
    ImPlot_PlotHeatmap_doublePtr("##heat", grid, rows, cols, lo, hi, NULL, bmin, bmax,
                                 Spec(V4(0, 0, 0, -1), 1.0f));
    ImPlot_PopColormap(1);
    ui_view_end(&view, false);
    ImPlot_EndPlot();
  }
  igSameLine(0, -1);
  ImPlot_ColormapScale("##scale", lo, hi, V2(80, -1), "%g", 0, ImPlotColormap_Viridis);
  igEnd();
}

/* ---- Phase plane ---------------------------------------------------------- */

static void draw_dirfield(App *a) {
  const double *xs = a->pp.field_x, *ys = a->pp.field_y;
  int n = a->pp.field_n;
  {
    ImPlotSpec_c s = Spec(a->dark ? V4(0.7f, 0.7f, 0.75f, 0.8f)
                                  : V4(0.45f, 0.45f, 0.5f, 0.8f),
                          1.0f);
    s.Flags = ImPlotLineFlags_Segments;
    ImPlot_PlotLine_doublePtrdoublePtr("##dirfield", xs, ys, n, s);
    /* A dot at the head of each arrow shows the direction. */
    {
      ImPlotSpec_c h = SpecMarker(s.LineColor, ImPlotMarker_Circle, 1.8f);
      h.Offset = 0;
      h.Stride = (int)(2 * sizeof(double));
      h.LineWeight = 0;
      ImPlot_PlotScatter_doublePtrdoublePtr("##heads", xs + 1, ys + 1, n / 2, h);
    }
  }
}

static ImVec4_c nullcline_color(const App *a, bool y) {
  if (y) return HEX(a->dark ? PHASE_Y_NULL_DARK : PHASE_Y_NULL_LIGHT);
  return HEX(a->dark ? PHASE_X_NULL_DARK : PHASE_X_NULL_LIGHT);
}

static void draw_nullclines(App *a) {
  PhasePlane *p = &a->pp;
  ImPlotSpec_c s;
  char label[96];
  if (p->ncx_n > 0) {
    s = Spec(nullcline_color(a, false), PHASE_X_NULL_WIDTH);
    s.Flags = ImPlotLineFlags_Segments;
    s.Stride = (int)(2 * sizeof(float));
    snprintf(label, sizeof label, "%s nullcline", a->vars[p->xvar]);
    ImPlot_PlotLine_FloatPtrFloatPtr(label, p->ncx, p->ncx + 1, 2 * p->ncx_n, s);
  }
  if (p->ncy_n > 0) {
    s = Spec(nullcline_color(a, true), PHASE_Y_NULL_WIDTH);
    s.Flags = ImPlotLineFlags_Segments;
    s.Stride = (int)(2 * sizeof(float));
    snprintf(label, sizeof label, "%s nullcline", a->vars[p->yvar]);
    ImPlot_PlotLine_FloatPtrFloatPtr(label, p->ncy, p->ncy + 1, 2 * p->ncy_n, s);
  }
}

/* Frozen nullclines: all faded, or one of them as strong as the live ones,
   its label in the legend. */
static void draw_frozen_nullclines(App *a) {
  PhasePlane *p = &a->pp;
  ImVec4_c xcolor = nullcline_color(a, false), ycolor = nullcline_color(a, true);
  int k;
  for (k = 0; k < p->nfrozen; k++) {
    FrozenNullclines *f = &p->frozen[k];
    bool one = p->show_frozen == k + 1;
    ImPlotSpec_c s;
    char label[200];
    if (p->show_frozen && !one) continue;
    s = Spec(one ? xcolor : faded(xcolor), one ? PHASE_X_NULL_WIDTH : 1.6f);
    s.Flags = ImPlotLineFlags_Segments;
    s.Stride = (int)(2 * sizeof(float));
    if (one)
      snprintf(label, sizeof label, "%s nullcline, %s", a->vars[p->xvar], f->label);
    else
      snprintf(label, sizeof label, "frozen %s nullclines", a->vars[p->xvar]);
    if (f->nx > 0) ImPlot_PlotLine_FloatPtrFloatPtr(label, f->x, f->x + 1, 2 * f->nx, s);
    s.LineColor = one ? ycolor : faded(ycolor);
    s.LineWeight = one ? PHASE_Y_NULL_WIDTH : 1.2f;
    if (one)
      snprintf(label, sizeof label, "%s nullcline, %s", a->vars[p->yvar], f->label);
    else
      snprintf(label, sizeof label, "frozen %s nullclines", a->vars[p->yvar]);
    if (f->ny > 0) ImPlot_PlotLine_FloatPtrFloatPtr(label, f->y, f->y + 1, 2 * f->ny, s);
  }
}

/* XPPAUT's Nullcline > Freeze: keep these, keep them over a parameter
   range, show them one at a time, delete them. */
static void freeze_menu(App *a) {
  PhasePlane *p = &a->pp;
  if (Button("Freeze...")) igOpenPopup_Str("freeze", 0);
  Tooltip("Keep nullclines on the plot while you change a parameter, to see "
          "how they move (XPPAUT's Nullcline > Freeze).");
  if (!igBeginPopup("freeze", 0)) return;
  if (igMenuItem_Bool("Freeze these nullclines", NULL, false, true))
    app_command(a, "nullclines freeze");
  igSeparatorText("For several values of a parameter");
  if (a->npars > 0) {
    if (p->fr_par < 0 || p->fr_par >= a->npars) p->fr_par = 0;
    if (p->fr_steps < 1) {
      p->fr_steps = 5;
      p->fr_from = a->par[p->fr_par].lo;
      p->fr_to = a->par[p->fr_par].hi;
    }
    igSetNextItemWidth(120);
    if (Combo("Parameter", &p->fr_par, a->pars, a->npars)) {
      p->fr_from = a->par[p->fr_par].lo;
      p->fr_to = a->par[p->fr_par].hi;
    }
    igSetNextItemWidth(120);
    igInputDouble("From", &p->fr_from, 0, 0, "%.6g", 0);
    igSetNextItemWidth(120);
    igInputDouble("To", &p->fr_to, 0, 0, "%.6g", 0);
    igSetNextItemWidth(120);
    igInputInt("Values", &p->fr_steps, 1, 5, 0);
    if (p->fr_steps < 1) p->fr_steps = 1;
    if (p->fr_steps > 100) p->fr_steps = 100;
    if (Button("Freeze them")) {
      char cmd[256], n[2][64];
      app_format_double(n[0], sizeof n[0], p->fr_from);
      app_format_double(n[1], sizeof n[1], p->fr_to);
      snprintf(cmd, sizeof cmd, "nullclines freeze %s %s %s %d", a->pars[p->fr_par], n[0],
               n[1], p->fr_steps);
      app_command(a, cmd);
    }
    Tooltip("XPPAUT's Freeze > Range: the parameter takes each value in turn, "
            "from From to To, and the nullclines for each are kept. The "
            "parameter is put back afterwards.");
  }
  if (p->nfrozen > 0) {
    char fmt[96];
    igSeparatorText("Frozen");
    if (p->show_frozen > 0 && p->show_frozen <= p->nfrozen)
      snprintf(fmt, sizeof fmt, "%%d of %d: %s", p->nfrozen, p->frozen[p->show_frozen - 1].label);
    else
      snprintf(fmt, sizeof fmt, "all %d", p->nfrozen);
    igSetNextItemWidth(200);
    if (igSliderInt("Show", &p->show_frozen, 0, p->nfrozen, fmt, 0)) p->play = false;
    Tooltip("Show one set alone, or all of them (0).");
    igSameLine(0, -1);
    if (igCheckbox("Play", &p->play)) p->play_last = 0;
    Tooltip("Step through them one at a time (XPPAUT's Freeze > Animate).");
    if (Button("Delete them")) app_command(a, "nullclines unfreeze");
  }
  igEndPopup();
}

static void draw_manifolds(App *a, Equilibrium *e) {
  int k, j, jx, jy;
  for (k = 0; k < e->nmanifolds; k++) {
    Trajectory *t = &e->manifold[k];
    jx = jy = -1;
    for (j = 1; j < t->ncols; j++) {
      if (SDL_strcasecmp(t->names[j], a->vars[a->pp.xvar]) == 0) jx = j;
      if (SDL_strcasecmp(t->names[j], a->vars[a->pp.yvar]) == 0) jy = j;
    }
    if (jx < 0 || jy < 0) continue;
    draw_path(e->manifold_type[k] > 0 ? "unstable manifold" : "stable manifold",
              t, jx, jy, e->manifold_type[k] > 0 ? HEX(0xff7f0e) : HEX(0x9467bd), 1.6f);
  }
}

static void draw_equilibria(App *a) {
  int i;
  for (i = 0; i < a->neq; i++) {
    Equilibrium *e = &a->eq[i];
    double x = e->x[a->pp.xvar], y = e->x[a->pp.yvar];
    bool current = app_equilibrium_current(a, e);
    if (current) draw_manifolds(a, e);
    bool unresolved = e->unstable < 0;
    ImPlotSpec_c s = SpecMarker(!current ? HEX(0xb7c0cc) : unresolved ? HEX(0xf0ad41) :
                                e->unstable == 0 ? HEX(0x000000) : HEX(0xffffff),
                                !current ? ImPlotMarker_Square :
                                unresolved ? ImPlotMarker_Diamond : ImPlotMarker_Circle, 5.5f);
    s.MarkerLineColor = HEX(0x000000);
    s.LineWeight = 1.5f;
    ImPlot_PlotScatter_doublePtrdoublePtr("##eq", &x, &y, 1, s);
  }
}

static int column_of_var(App *a, int v) {
  int j;
  for (j = 1; j < a->ncols; j++)
    if (SDL_strcasecmp(a->cols[j], a->vars[v]) == 0) return j;
  return -1;
}

/* Leave the next control on its own line when it would cross the panel. */
static void phase_same_line(const char *label, float chrome) {
  float width = igCalcTextSize(label, NULL, true, -1).x + chrome;
  float gap = igGetStyle()->ItemSpacing.x;
  float right = igGetCursorScreenPos().x + igGetContentRegionAvail().x;
  if (igGetItemRectMax().x + gap + width <= right) igSameLine(0, gap);
}

static const char *cursor_coordinate(const Trajectory *t) {
  if (t->poincare_mode == 3) return "Interval";
  return t->discrete ? "Iteration" : "t";
}

static void cursor_values(const App *a, const Trajectory *f, PlotMatch match) {
  const Trajectory *t = &a->traj;
  const PlotCursor *c = &a->plot_cursor;
  ImVec2_c size = igGetMainViewport()->WorkSize;
  igSetNextWindowSizeConstraints(V2(0, 0), V2(size.x * .9f, size.y * .8f), NULL, NULL);
  if (!igBeginPopup("sample_values", ImGuiWindowFlags_HorizontalScrollbar)) return;
  igText("Row %d    %s = %.17g", c->row + 1, cursor_coordinate(t), t->cols[0][c->row]);
  if (match.reason) igText("Frozen #%d: %s", c->frozen, match.reason);
  if (match.row >= 0)
    igText("Frozen #%d, row %d    Difference = current - frozen", c->frozen, match.row + 1);
  if (igBeginTable("sample_columns", match.row >= 0 ? 4 : 2,
                   ImGuiTableFlags_RowBg | ImGuiTableFlags_SizingFixedFit, V2(0, 0), 0)) {
    igTableSetupColumn("Variable", 0, 0, 0);
    igTableSetupColumn("Current", 0, 0, 0);
    if (match.row >= 0) {
      igTableSetupColumn("Frozen", 0, 0, 0);
      igTableSetupColumn("Difference", 0, 0, 0);
    }
    igTableHeadersRow();
    for (int j = 1; j < t->ncols; ++j) {
      double v = t->cols[j][c->row];
      igTableNextColumn();
      igText("%s", t->names[j]);
      igTableNextColumn();
      igText("%.12g", v);
      if (match.row < 0) continue;
      int k = cursor_column(f, t->names[j]);
      double w = k < 0 ? NAN : f->cols[k][match.row];
      igTableNextColumn();
      if (k < 0) igText("Missing");
      else igText("%.12g", w);
      igTableNextColumn();
      if (isfinite(v) && isfinite(w) && isfinite(v - w)) igText("%.12g", v - w);
      else igText("Unavailable");
    }
    igEndTable();
  }
  if (f && t->par && f->par && t->npar == a->npars && f->npar == a->npars) {
    bool first = true;
    for (int j = 0; j < a->npars; ++j) {
      if (t->par[j] == f->par[j]) continue;
      if (first) igSeparatorText("Changed parameters");
      first = false;
      igText("%s    current %.12g    frozen %.12g", a->pars[j], t->par[j], f->par[j]);
    }
  }
  igEndPopup();
}

/* Use spare space for live values without moving the plot as numbers grow. */
static void cursor_readout(App *a, int where) {
  const Trajectory *t = &a->traj;
  int row = a->plot_cursor.row;
  int cols[2] = {-1, -1};
  phase_same_line("", 13 * igGetFontSize());
  igText("%s = %.8g", cursor_coordinate(t), t->cols[0][row]);
  if (where == FIG_PHASE) {
    cols[0] = column_of_var(a, a->pp.xvar);
    cols[1] = column_of_var(a, a->pp.yvar);
    if (cols[0] < 0 || cols[1] < 0) {
      TextWrapped("A phase axis is missing from this run.");
      return;
    }
  } else {
    for (int j = 1, n = 0; j < t->ncols && n < 2; ++j)
      if (a->plot_col[j]) cols[n++] = j;
  }
  for (int i = 0; i < 2 && cols[i] > 0; ++i) {
    char label[96];
    int j = cols[i];
    snprintf(label, sizeof label, "%s = %.7g", t->names[j], t->cols[j][row]);
    float width = igGetCursorScreenPos().x + igGetContentRegionAvail().x -
                  igGetItemRectMax().x - igGetStyle()->ItemSpacing.x;
    if (igCalcTextSize(label, NULL, false, -1).x > width) break;
    igSameLine(0, -1);
    igText("%s", label);
  }
}

static PlotMatch cursor_controls(App *a, int where) {
  PlotCursor *c = &a->plot_cursor;
  const Trajectory *t = &a->traj;
  float checkbox = igGetFrameHeight() + igGetStyle()->ItemInnerSpacing.x;
  float em = igGetFontSize();
  char label[144];
  phase_same_line("Link samples", checkbox);
  igCheckbox("Link samples", &c->linked);
  Tooltip("Move over either plot to inspect a stored row in both. Clicks keep their usual "
          "meaning. Ctrl+Space toggles Hold. Ctrl+Left/Right steps one row.");
  if (!c->linked) return (PlotMatch){-1, NULL};
  cursor_sync(c, igGetFrameCount(), a->have_traj ? t->nrows : 0, a->nfrozen);
  if (!a->have_traj || !t->nrows) {
    igTextDisabled("Run the model to inspect samples.");
    return (PlotMatch){-1, NULL};
  }
  if (igIsWindowFocused(0) && !igGetIO_Nil()->WantTextInput && !igIsAnyItemActive()) {
    if (igShortcut_Nil(ImGuiMod_Ctrl | ImGuiKey_Space, 0)) c->hold = !c->hold;
    if (igShortcut_Nil(ImGuiMod_Ctrl | ImGuiKey_LeftArrow, ImGuiInputFlags_Repeat))
      cursor_step(c, t->nrows, -1);
    if (igShortcut_Nil(ImGuiMod_Ctrl | ImGuiKey_RightArrow, ImGuiInputFlags_Repeat))
      cursor_step(c, t->nrows, 1);
  }
  igCheckbox("Hold", &c->hold);
  Tooltip("Keep this row while moving the mouse. Ctrl+Space toggles Hold.");
  int row = c->row + 1;
  phase_same_line("", 10 * em);
  igSetNextItemWidth(10 * em);
  snprintf(label, sizeof label, "Row %%d / %d", t->nrows);
  if (igSliderInt("##sample_row", &row, 1, t->nrows, label, ImGuiSliderFlags_AlwaysClamp)) {
    c->row = row - 1;
    c->hold = true;
  }
  Tooltip("Drag or Ctrl+click to enter a row. Ctrl+Left/Right steps and holds.");
  if (a->nfrozen) {
    phase_same_line("", 8 * em);
    igSetNextItemWidth(8 * em);
    snprintf(label, sizeof label, "Frozen #%d", c->frozen);
    if (igBeginCombo("##compare", c->frozen ? label : "Compare...", 0)) {
      if (igSelectable_Bool("Current only", !c->frozen, 0, V2(0, 0))) c->frozen = 0;
      for (int k = 0; k < a->nfrozen; ++k) {
        snprintf(label, sizeof label, "Frozen #%d  %s", k + 1, a->frozen[k].label);
        if (igSelectable_Bool(label, c->frozen == k + 1, 0, V2(0, 0))) c->frozen = k + 1;
      }
      igEndCombo();
    }
    Tooltip("Compare a frozen curve at the exact same time or iteration. No interpolation.");
  }
  const Trajectory *f = c->frozen ? &a->frozen[c->frozen - 1] : NULL;
  PlotMatch match = cursor_match(t, c->row, f);
  phase_same_line("Values...", 2 * igGetStyle()->FramePadding.x);
  if (Button("Values...")) igOpenPopup_Str("sample_values", 0);
  Tooltip("Circles mark the current row. Squares mark the matched frozen row. "
          "See stored values, differences and changes in the run parameters.");
  cursor_values(a, f, match);
  cursor_readout(a, where);
  if (match.reason) TextWrapped(match.reason);
  if (match.row >= 0) igText("Exact match at frozen row %d", match.row + 1);
  return match;
}

/* Overlay the markers directly, so they cannot affect fitting or the legend.
   Never project a nonfinite or off-screen value through a log or zoomed axis. */
static bool cursor_inside(double x, ImPlotRange_c range) {
  return isfinite(x) && x >= range.Min && x <= range.Max;
}

static void cursor_marker(ImPlotRect_c limits, double x, double y, bool frozen) {
  if (!cursor_inside(x, limits.X) || !cursor_inside(y, limits.Y)) return;
  ImVec2_c p = ImPlot_PlotToPixels_double(x, y, ImAxis_X1, ImAxis_Y1);
  if (!isfinite(p.x) || !isfinite(p.y)) return;
  ImDrawList *draw = ImPlot_GetPlotDrawList();
  float r = igGetFontSize() * (frozen ? .5f : .32f);
  for (int i = 0; i < 2; ++i) {
    ImU32 color = igGetColorU32_Vec4(HEX(i ? 0xffffff : 0x141414));
    float width = i ? 1.5f : 4;
    if (frozen)
      ImDrawList_AddRect(draw, V2(p.x - r, p.y - r), V2(p.x + r, p.y + r), color, 0, width, 0);
    else
      ImDrawList_AddCircle(draw, p, r, color, 0, width, 0);
  }
}

static bool cursor_visible(const char *id) {
  ImPlotItem *item = ImPlot_GetItem(id);
  return item && item->Show;
}

static void cursor_draw(App *a, int where, int x, int y, PlotMatch match) {
  PlotCursor *c = &a->plot_cursor;
  const Trajectory *t = &a->traj;
  bool phase = where == FIG_PHASE;
  if (!c->linked || !a->have_traj || !t->nrows || x < 0 || y < 0) return;
  if (phase && !cursor_visible("trajectory")) return;
  ImPlotRect_c limits = ImPlot_GetPlotLimits(ImAxis_X1, ImAxis_Y1);
  ImVec2_c pos = ImPlot_GetPlotPos(), size = ImPlot_GetPlotSize();
  ImVec2_c delta = igGetIO_Nil()->MouseDelta;
  /* ImPlot's overlapping controls delay its hover flag by a frame. Check
     the plot bounds directly so a single mouse move can select a row. */
  if (!c->hold && (delta.x || delta.y) && igIsWindowHovered(0) &&
      igIsMouseHoveringRect(pos, V2(pos.x + size.x, pos.y + size.y), true) &&
      !igIsAnyMouseDown() && !ImPlot_IsPlotSelected() && !app_note_armed(a, where) &&
      !(phase && a->pp.pick_phase)) {
    PlotPick pick = {-1, 0};
    ImVec2_c mouse = igGetMousePos();
    for (int i = 0; i < t->nrows; ++i) {
      double u = t->cols[x][i], v = phase ? t->cols[y][i] : limits.Y.Min;
      if (!cursor_inside(u, limits.X) || !cursor_inside(v, limits.Y)) continue;
      ImVec2_c p = ImPlot_PlotToPixels_double(u, v, ImAxis_X1, ImAxis_Y1);
      cursor_consider(&pick, i, p.x - mouse.x, phase ? p.y - mouse.y : 0);
    }
    if (pick.row >= 0) {
      c->hover = pick.row;
      c->hover_frame = igGetFrameCount();
    }
  }
  const Trajectory *f = match.row >= 0 ? &a->frozen[c->frozen - 1] : NULL;
  double u = t->cols[x][c->row];
  if (!phase && !cursor_inside(u, limits.X)) return;
  ImPlot_PushPlotClipRect(0);
  if (phase) {
    cursor_marker(limits, u, t->cols[y][c->row], false);
    if (f) {
      int fx = cursor_column(f, t->names[x]), fy = cursor_column(f, t->names[y]);
      if (fx > 0 && fy > 0)
        cursor_marker(limits, f->cols[fx][match.row], f->cols[fy][match.row], true);
    }
  } else {
    float px = ImPlot_PlotToPixels_double(u, limits.Y.Min, ImAxis_X1, ImAxis_Y1).x;
    if (isfinite(px))
      ImDrawList_AddLineV(ImPlot_GetPlotDrawList(), px, pos.y, pos.y + size.y,
                          igGetColorU32_Col(ImGuiCol_Text, .65f), 1.5f, 0);
    for (int j = 1; j < t->ncols; ++j) {
      if (!a->plot_col[j] || !cursor_visible(t->names[j])) continue;
      cursor_marker(limits, u, t->cols[j][c->row], false);
      int k = f ? cursor_column(f, t->names[j]) : -1;
      if (k > 0) cursor_marker(limits, u, f->cols[k][match.row], true);
    }
  }
  ImPlot_PopPlotClipRect();
}

static void phase_options(App *a, bool inline_controls) {
  PhasePlane *p = &a->pp;
  ImGuiStyle *style = igGetStyle();
  const float button = 2 * style->FramePadding.x;
  const float checkbox = igGetFrameHeight() + style->ItemInnerSpacing.x;
  if (inline_controls) phase_same_line("Nullclines", checkbox);
  if (igCheckbox("Nullclines", &p->nullclines)) {
    p->nc_dirty = true;
    a->echo.nc_written = false;
  }
  Tooltip("Gold and plum mark zeros of the two derivatives (N N). "
          "Use Equilibrium to check an apparent crossing.");
  if (inline_controls) {
    phase_same_line("Freeze...", button);
    freeze_menu(a);
  }
  if (inline_controls) phase_same_line("Flow", checkbox);
  igCheckbox("Flow", &p->dirfield);
  Tooltip("The direction field (D D).");
  if (inline_controls) phase_same_line("Click to start", checkbox);
  igCheckbox("Click to start", &p->click_to_start);
  Tooltip("Click anywhere in the plot to start a trajectory there, like "
          "XPPAUT's Initial conds > Mouse.");
  if (p->click_to_start) {
    if (inline_controls) phase_same_line("Keep each", checkbox);
    igCheckbox("Keep each", &p->click_keep);
    Tooltip("Every click adds a trajectory and the earlier ones stay, so a few "
            "clicks sketch the phase portrait (XPPAUT's Initial conds > mIce). "
            "Erase (E) clears them; up to 16 are kept.");
  }
  if (inline_controls) phase_same_line("All equilibria", button);
  if (Button("All equilibria")) {
    app_command(a, "eq all");
    if (!inline_controls) igCloseCurrentPopup();
  }
  Tooltip("Look for every equilibrium in this window from 100 random "
          "starting points, and mark each with its stability (XPPAUT's Sing "
          "pts > Monte Carlo; eq all N for more points).");
}

static void phase_tools(App *a) {
  PhasePlane *p = &a->pp;
  if (Button("Phase analysis...")) igOpenPopup_Str("phase_analysis", 0);
  Tooltip("Prepare a planar cycle, measure phase at a point, or draw isochrons.");
  if (igBeginPopup("phase_analysis", 0)) {
    bool can_pick = a->have_traj && p->xvar != p->yvar;
    igBeginDisabled(!can_pick);
    if (igMenuItem_Bool("Measure phase by clicking", NULL, p->pick_phase, true)) {
      p->pick_phase = !p->pick_phase;
      if (p->pick_phase) a->an.phase_result[0] = '\0';
    }
    igEndDisabled();
    if (!can_pick) igTextDisabled("Run the model and choose different plot axes.");
    igSeparator();
    int tool = -1;
    if (igMenuItem_Bool("Phase response curves", NULL, false, true)) tool = AN_PRC;
    if (igMenuItem_Bool("Phase of a point", NULL, false, true)) tool = AN_PHASE;
    if (igMenuItem_Bool("Isochrons", NULL, false, true)) tool = AN_ISOCHRONS;
    if (igMenuItem_Bool("Phase reduction", NULL, false, true)) tool = AN_PHASE_REDUCTION;
    if (tool >= 0) {
      p->pick_phase = false;
      a->an.tool = tool;
      a->show_analysis = true;
      snprintf(a->focus, sizeof a->focus, "analysis");
    }
    igEndPopup();
  }
}

void ui_phase_plot(App *a) {
  PhasePlane *p = &a->pp;
  ImGuiStyle *style = igGetStyle();
  const float axis_width = 4.8f * igGetFontSize();
  const float axis = axis_width + style->ItemInnerSpacing.x;
  const float button = 2 * style->FramePadding.x;
  bool compact;
  int k;
  if (!igBegin(WIN_PHASE, &a->show_phase, 0)) {
    igEnd();
    return;
  }
  if (!a->model_ok || a->nvars < 2) {
    igTextDisabled(a->model_ok ? "The phase plane needs at least two variables."
                               : "Open a model to see its phase plane here.");
    igEnd();
    return;
  }
  compact = igGetContentRegionAvail().x < 40 * igGetFontSize();
  igSetNextItemWidth(axis_width);
  if (Combo("x", &p->xvar, a->vars, a->nvars)) {
    p->nc_dirty = true;
    app_unfreeze_nullclines(a); /* they belong to the other plane */
  }
  phase_same_line("y", axis);
  igSetNextItemWidth(axis_width);
  if (Combo("y", &p->yvar, a->vars, a->nvars)) {
    p->nc_dirty = true;
    app_unfreeze_nullclines(a);
  }
  phase_same_line("Fit", button);
  {
    static unsigned fitted;
    if (Button("Fit") || fitted != a->fit_serial) {
      ImPlot_SetNextAxesToFit();
      p->set_window = false; /* a model's window not yet applied would undo it */
    }
    fitted = a->fit_serial;
  }
  if (compact) {
    phase_same_line("Freeze...", button);
    freeze_menu(a);
    phase_same_line("Plot options...", button);
    if (Button("Plot options...")) igOpenPopup_Str("phase_options", 0);
    Tooltip("Show overlays, choose how clicks start runs, and find equilibria.");
    if (igBeginPopup("phase_options", 0)) {
      phase_options(a, false);
      igEndPopup();
    }
  } else {
    phase_options(a, true);
  }
  if (a->neq) {
    phase_same_line("Equilibrium checks...", button);
    if (Button("Equilibrium checks...")) app_equilibrium_details(a, a->selected_eq);
    Tooltip("Filled circles are stable, open circles unstable. A diamond marks unresolved "
            "stability. Squares come from earlier parameters or a different map setting.");
  }
  if (a->nvars == 2) {
    phase_same_line("Phase analysis...", button);
    phase_tools(a);
  }
  phase_same_line("Export...", button);
  ui_export_button(a, FIG_PHASE);
  phase_same_line("Annotate...", button);
  ui_notes_menu(a, FIG_PHASE);
  PlotMatch match = cursor_controls(a, FIG_PHASE);

  if (p->pick_phase && (!a->have_traj || p->xvar == p->yvar ||
                       (igIsWindowFocused(0) && igIsKeyPressed_Bool(ImGuiKey_Escape, false))))
    p->pick_phase = false;
  if (p->pick_phase) {
    TextWrapped("Click a point to measure phase on the stored cycle. Esc cancels.");
    if (a->an.phase_result[0] && a->an.phase_run_serial == a->run_serial)
      TextWrapped(a->an.phase_result);
  }

  if (ImPlot_BeginPlot("##phase", V2(-1, -1), ImPlotFlags_NoTitle)) {
    ImPlotRect_c lim;
    int jx = -1, jy = -1;
    ImPlot_SetupAxes(a->vars[p->xvar], a->vars[p->yvar], 0, 0);
    gui_space_y_ticks();
    if (p->set_window) {
      ImPlot_SetupAxesLimits(p->win_xlo, p->win_xhi, p->win_ylo, p->win_yhi,
                             ImPlotCond_Always);
      p->set_window = false;
    }
    if (a->have_traj) {
      jx = column_of_var(a, p->xvar);
      jy = column_of_var(a, p->yvar);
    }
    ImPlot_SetupFinish();
    lim = ImPlot_GetPlotLimits(ImAxis_X1, ImAxis_Y1);

    if (p->play && p->nfrozen > 1) {
      p->play_last += igGetIO_Nil()->DeltaTime;
      if (p->play_last >= 0.5) {
        p->play_last = 0;
        p->show_frozen = p->show_frozen % p->nfrozen + 1;
      }
    }
    draw_frozen_nullclines(a);
    {
      double window[4] = {lim.X.Min, lim.X.Max, lim.Y.Min, lim.Y.Max};
      app_phase_overlays(a, window, igIsMouseDragging(ImGuiMouseButton_Left, -1));
    }
    if (p->nullclines) draw_nullclines(a);
    if (p->dirfield) draw_dirfield(a);
    for (k = 0; k < a->nfrozen; k++) {
      Trajectory *t = &a->frozen[k];
      int fx = -1, fy = -1, j;
      char id[32];
      for (j = 1; j < t->ncols; j++) {
        if (SDL_strcasecmp(t->names[j], a->vars[p->xvar]) == 0) fx = j;
        if (SDL_strcasecmp(t->names[j], a->vars[p->yvar]) == 0) fy = j;
      }
      if (fx < 0 || fy < 0) continue;
      snprintf(id, sizeof id, "##fr%d", k);
      draw_path(id, t, fx, fy, faded(palette[0]), 1.0f);
    }
    draw_many(a, column_of_var(a, p->xvar), column_of_var(a, p->yvar));
    if (jx > 0 && jy > 0 && a->traj.nrows > 0) {
      draw_path("trajectory", &a->traj, jx, jy, palette[0], 2.0f);
      {
        double x0 = a->traj.cols[jx][0], y0 = a->traj.cols[jy][0];
        ImPlot_PlotScatter_doublePtrdoublePtr(
            "##start", &x0, &y0, 1, SpecMarker(palette[0], ImPlotMarker_Square, 3));
      }
    }
    if (p->show_equilibria) draw_equilibria(a);
    cursor_draw(a, FIG_PHASE, jx, jy, match);

    /* An explicit phase pick takes precedence over click-to-start. */
    if ((p->pick_phase || p->click_to_start) && !app_note_armed(a, FIG_PHASE) &&
        ImPlot_IsPlotHovered() &&
        igIsMouseReleased_Nil(ImGuiMouseButton_Left)) {
      ImVec2_c drag = igGetMouseDragDelta(ImGuiMouseButton_Left, 0);
      if (fabsf(drag.x) < 3 && fabsf(drag.y) < 3) {
        ImPlotPoint_c m = ImPlot_GetPlotMousePos(ImAxis_X1, ImAxis_Y1);
        if (p->pick_phase) {
          double point[2];
          point[p->xvar] = m.x;
          point[p->yvar] = m.y;
          if (app_asymptotic_phase(a, point, a->an.phase_delta, a->an.phase_tmax))
            p->pick_phase = false;
        } else {
          app_click_start(a, m.x, m.y);
        }
      }
    }
    ui_notes_draw(a, FIG_PHASE);
    ui_figure_limits(FIG_PHASE);
    ImPlot_EndPlot();
    ui_figure_rect(FIG_PHASE);
  }
  igEnd();
}
