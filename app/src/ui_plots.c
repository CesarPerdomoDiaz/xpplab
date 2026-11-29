/* Time series and phase-plane plots. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <SDL3/SDL.h>

#include "export.h"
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

/* The many runs (Workspace > Many runs), coloured by how each ended: the
   flag that stopped it, or the direction it was shot in. */
static ImVec4_c ending_colour(const RunSet *r, int i) {
  static const unsigned c[] = {0x2ca02c, 0xd62728, 0x1f77b4, 0x7f7f7f, 0x9467bd,
                               0xff7f0e, 0x8c564b, 0xe377c2};
  int k = r->shoot ? i / 2 : r->event[i];
  return HEX(c[((k % 8) + 8) % 8]);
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
    ImPlot_PlotLine_doublePtrdoublePtr(id, t->cols[xc], t->cols[yc], t->nrows,
                                       Spec(ending_colour(r, i), 1.0f));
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
  ui_view_hint(&time_view, "Drag to pan, scroll to zoom, right-click for options.");

  if (ImPlot_BeginPlot("##time", V2(-1, -1), ImPlotFlags_NoTitle)) {
    /* The axes fit the data, run after run, until the user zooms in. */
    fit = ui_view_follow(a, &time_view, "t", NULL) ? ImPlotAxisFlags_AutoFit : 0;
    ImPlot_SetupAxes("t", NULL, fit, fit);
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

static void draw_dirfield(App *a, ImPlotRect_c lim) {
  enum { N = 21 };
  static double xs[N * N * 2], ys[N * N * 2];
  double *x = malloc(sizeof(double) * (size_t)a->nvars);
  double *f = malloc(sizeof(double) * (size_t)a->nvars);
  double dx = (lim.X.Max - lim.X.Min) / (N - 1);
  double dy = (lim.Y.Max - lim.Y.Min) / (N - 1);
  double len = 0.4 * (dx < dy ? dx : dy);
  int i, j, n = 0;
  if (!x || !f) {
    free(x);
    free(f);
    return;
  }
  for (i = 0; i < N; i++)
    for (j = 0; j < N; j++) {
      double px = lim.X.Min + i * dx, py = lim.Y.Min + j * dy, u, v, m;
      memcpy(x, a->ic, sizeof(double) * (size_t)a->nvars);
      x[a->pp.xvar] = px;
      x[a->pp.yvar] = py;
      if (a->eng->api.xppe_rhs(0.0, x, f) != XPPE_OK) continue;
      if (a->meth == 0) { /* maps: show the displacement */
        f[a->pp.xvar] -= px;
        f[a->pp.yvar] -= py;
      }
      u = f[a->pp.xvar] / dx;
      v = f[a->pp.yvar] / dy;
      m = sqrt(u * u + v * v);
      if (!(m > 0) || !isfinite(m)) continue;
      /* An arrow of fixed screen length, centred on the grid point. */
      xs[n] = px - 0.5 * len * (u / m) * (dx / (dx < dy ? dx : dy));
      ys[n] = py - 0.5 * len * (v / m) * (dy / (dx < dy ? dx : dy));
      xs[n + 1] = px + 0.5 * len * (u / m) * (dx / (dx < dy ? dx : dy));
      ys[n + 1] = py + 0.5 * len * (v / m) * (dy / (dx < dy ? dx : dy));
      n += 2;
    }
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
  free(x);
  free(f);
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
    ImPlot_PlotLine_doublePtrdoublePtr(
        e->manifold_type[k] > 0 ? "unstable manifold" : "stable manifold",
        t->cols[jx], t->cols[jy], t->nrows,
        Spec(e->manifold_type[k] > 0 ? HEX(0xff7f0e) : HEX(0x9467bd), 1.6f));
  }
}

static void draw_equilibria(App *a) {
  int i;
  for (i = 0; i < a->neq; i++) {
    Equilibrium *e = &a->eq[i];
    double x = e->x[a->pp.xvar], y = e->x[a->pp.yvar];
    draw_manifolds(a, e);
    bool stable = e->unstable == 0;
    ImPlotSpec_c s = SpecMarker(stable ? HEX(0x000000) : HEX(0xffffff),
                                ImPlotMarker_Circle, 5.5f);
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
  Tooltip("Thicker gold: where dx/dt = 0. Plum: where dy/dt = 0. "
          "Equilibria are where they cross (N N).");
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
  compact = igGetContentRegionAvail().x < 25 * igGetFontSize();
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
  if (a->nvars == 2) {
    phase_same_line("Phase analysis...", button);
    phase_tools(a);
  }
  phase_same_line("Export...", button);
  ui_export_button(a, FIG_PHASE);
  phase_same_line("Annotate...", button);
  ui_notes_menu(a, FIG_PHASE);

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
    if (p->nullclines) {
      if (p->nc_dirty || lim.X.Min != p->xlo || lim.X.Max != p->xhi ||
          lim.Y.Min != p->ylo || lim.Y.Max != p->yhi)
        if (!igIsMouseDragging(ImGuiMouseButton_Left, -1))
          app_nullclines(a, lim.X.Min, lim.X.Max, lim.Y.Min, lim.Y.Max);
      draw_nullclines(a);
    }
    if (p->dirfield) draw_dirfield(a, lim);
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
      ImPlot_PlotLine_doublePtrdoublePtr(id, t->cols[fx], t->cols[fy], t->nrows,
                                         Spec(faded(palette[0]), 1.0f));
    }
    draw_many(a, column_of_var(a, p->xvar), column_of_var(a, p->yvar));
    if (jx > 0 && jy > 0) {
      ImPlot_PlotLine_doublePtrdoublePtr("trajectory", a->traj.cols[jx],
                                         a->traj.cols[jy], a->traj.nrows,
                                         Spec(palette[0], 2.0f));
      {
        double x0 = a->traj.cols[jx][0], y0 = a->traj.cols[jy][0];
        ImPlot_PlotScatter_doublePtrdoublePtr(
            "##start", &x0, &y0, 1, SpecMarker(palette[0], ImPlotMarker_Square, 3));
      }
    }
    if (p->show_equilibria) draw_equilibria(a);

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
