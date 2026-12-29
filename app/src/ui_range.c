/* The measured Range lives independently of the controls for the next run. */
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ui.h"

/* Blue below zero, white at zero, red above: ImPlot's RdBu the other way
   round, so that chaotic runs (a positive Liapunov exponent) show red. */
static ImPlotColormap blue_red(void) {
#define RGB(r, g, b) (0xFF000000u | (ImU32)(b) << 16 | (ImU32)(g) << 8 | (ImU32)(r))
  static const ImU32 cols[] = {
      RGB(5, 48, 97),     RGB(33, 102, 172),  RGB(67, 147, 195), RGB(146, 197, 222),
      RGB(209, 229, 240), RGB(247, 247, 247), RGB(253, 219, 199), RGB(244, 165, 130),
      RGB(214, 96, 77),   RGB(178, 24, 43),   RGB(103, 0, 31)};
#undef RGB
  ImPlotColormap c = ImPlot_GetColormapIndex("BlueRed");
  return c >= 0 ? c : ImPlot_AddColormap_U32Ptr("BlueRed", cols, 11, false);
}

static void capture_plot(SweepUI *s) {
  ui_plot_rect(s->plot);
  ImPlot_EndPlot();
  ui_visible_rect(s->plot, s->visible);
  s->visible_frame = igGetFrameCount();
}

static ImVec2_c pixel(double x, double y) {
  return ImPlot_PlotToPixels_double(x, y, ImAxis_X1, ImAxis_Y1);
}

/* Retain row-major order even when the displayed axes run backwards.
   An index axis keeps repeated or unresolvable positions distinct. */
typedef struct {
  double origin, step, low, high;
  int count;
  char label[APP_NAME_LEN + 24];
} GridAxis;

static GridAxis grid_axis(const App *a, int axis) {
  const SweepUI *s = &a->sw;
  GridAxis d;
  d.count = axis ? s->n2 : s->n1;
  d.origin = s->start[axis];
  d.step = (s->end[axis] - d.origin) / (d.count - 1);
  double lo = fmin(d.origin, s->end[axis]) - .5 * fabs(d.step);
  double hi = fmax(d.origin, s->end[axis]) + .5 * fabs(d.step);
  bool index = !isfinite(hi - lo) || !(hi > lo) ||
               fabs(d.step) <= 8 * DBL_EPSILON * fmax(fabs(lo), fabs(hi));
  if (index) {
    d.origin = d.step = 1.;
    lo = .5;
    hi = d.count + .5;
  }
  d.low = lo;
  d.high = hi;
  snprintf(d.label, sizeof d.label, "%s%s", app_range_axis(a, axis), index ? " (index)" : "");
  return d;
}

static int cell_at(const GridAxis *d, double value) {
  double pos = (value - d->origin) / d->step + .5;
  return pos >= 0. && pos < d->count ? (int)pos : -1;
}

static double measure(const SweepUI *s, int i) {
  if (s->result_mode == SWEEP_LYAPUNOV || s->show == 1) return s->ymax[i];
  return s->show == 2 ? s->ymin[i] : s->ymax[i] - s->ymin[i];
}

static void grid_rect(const SweepUI *s, int i, const GridAxis *x, const GridAxis *y,
                      ImVec2_c *lo, ImVec2_c *hi) {
  double u = x->origin + (i % s->n1) * x->step;
  double v = y->origin + (i / s->n1) * y->step;
  double dx = .5 * fabs(x->step), dy = .5 * fabs(y->step);
  *lo = pixel(u - dx, v + dy);
  *hi = pixel(u + dx, v - dy);
}

/* Group by sign for a constant number of draw calls. No lines bridge
   Newton jumps or missing rows. */
static void draw_range_equilibria(App *a, int col) {
  const Trajectory *t = &a->sw.eqt;
  double *x = malloc(2 * sizeof(double) * (size_t)t->nrows);
  if (!x) return;
  double *y = x + t->nrows;
  for (int kind = EQ_RANGE_UNRESOLVED; kind <= EQ_RANGE_UNSTABLE; ++kind) {
    int count = 0;
    for (int i = 0; i < t->nrows; ++i) {
      if (app_range_stability(a, i) != kind) continue;
      x[count] = t->cols[0][i];
      y[count++] = t->cols[col][i];
    }
    if (count) {
      bool stable = kind == EQ_RANGE_STABLE, unknown = kind == EQ_RANGE_UNRESOLVED;
      ImVec4_c colour = unknown ? HEX(0xcc8422) : stable ? COL_STABLE_EQ :
                         a->dark ? HEX(0xe0e0e0) : COL_UNSTABLE_EQ;
      ImPlot_PlotScatter_doublePtrdoublePtr(
          unknown ? "unresolved" : stable ? "stable" : "unstable", x, y, count,
          SpecMarker(colour, unknown ? ImPlotMarker_Diamond :
                     stable ? ImPlotMarker_Circle : ImPlotMarker_Up, .27f * igGetFontSize()));
    }
  }
  free(x);
}

static void grid_map(App *a) {
  SweepUI *s = &a->sw;
  bool lyap = s->result_mode == SWEEP_LYAPUNOV;
  static PlotView view;
  GridAxis x = grid_axis(a, 0), y = grid_axis(a, 1);
  double lo = INFINITY, hi = -INFINITY;
  for (int i = 0; i < s->n; i++) {
    double v = measure(s, i);
    if (!isfinite(v)) continue;
    lo = fmin(lo, v);
    hi = fmax(hi, v);
  }
  if (lyap && isfinite(lo)) {
    hi = fmax(fabs(lo), fabs(hi));
    lo = -hi;
  }
  if (!(hi > lo)) {
    double middle = isfinite(hi) ? hi : 0.;
    double radius = fmax(.5, fabs(middle) * .01);
    lo = middle - radius;
    hi = middle + radius;
  }
  float h = fmaxf(igGetContentRegionAvail().y, 5.f * igGetFontSize());
  bool scale = s->n && igGetContentRegionAvail().x > 20.f * igGetFontSize();
  float key = scale ? 4.6f * igGetFontSize() : 0;
  ImPlotColormap map = lyap ? blue_red() : ImPlotColormap_Viridis;
  if (ImPlot_BeginPlot("##grid", V2(scale ? -key - igGetStyle()->ItemSpacing.x : -1, h),
                       ImPlotFlags_NoTitle | ImPlotFlags_NoLegend | ImPlotFlags_NoMouseText)) {
    bool fit = ui_view_follow(a, &view, x.label, y.label);
    ImPlot_SetupAxes(x.label, y.label, 0, 0);
    if (fit) ImPlot_SetupAxesLimits(x.low, x.high, y.low, y.high, ImPlotCond_Always);
    ImPlot_SetupFinish();
    ImDrawList *draw = ImPlot_GetPlotDrawList();
    ImPlot_PushPlotClipRect(0);
    ImU32 white = igGetColorU32_Vec4(HEX(0xffffff)), black = igGetColorU32_Vec4(HEX(0x151515));
    /* Only completed cells receive a colour. No allocation proportional
       to the unvisited tail, and missing values never enter the scale. */
    ImVec2_c min, max;
    for (int i = 0; i < s->n; ++i) {
      double v = measure(s, i);
      if (!isfinite(v)) continue;
      grid_rect(s, i, &x, &y, &min, &max);
      ImDrawList_AddRectFilled(draw, min, max,
          ImPlot_SampleColormapU32((float)((v - lo) / (hi - lo)), map), 0, 0);
    }
    if (s->n < app_range_count(s)) {
      grid_rect(s, s->n, &x, &y, &min, &max);
      ImU32 fail = igGetColorU32_Vec4(a->dark ? HEX(0xff9f83) : HEX(0xb22a1b));
      ImDrawList_AddLine(draw, min, max, fail, 3.f, 0);
      ImDrawList_AddLine(draw, V2(min.x, max.y), V2(max.x, min.y), fail, 3.f, 0);
    }
    if (ImPlot_IsPlotHovered()) {
      ImPlotPoint_c m = ImPlot_GetPlotMousePos(ImAxis_X1, ImAxis_Y1);
      int c = cell_at(&x, m.x), r = cell_at(&y, m.y);
      if (c >= 0 && r >= 0) {
        int i = r * s->n1 + c;
        if (igIsMouseClicked_Bool(ImGuiMouseButton_Left, false)) s->row = i + 1;
        igBeginTooltip();
        igText("Row %d   %s", i + 1, app_range_status(a, i));
        igText("%s %.12g   %s %.12g", app_range_axis(a, 0), app_range_coordinate(s, i, 0),
               app_range_axis(a, 1), app_range_coordinate(s, i, 1));
        if (i < s->n) igText("%s %.12g", lyap ? "Liapunov" : s->show == 1 ? "Max" :
                             s->show == 2 ? "Min" : "Max - min", measure(s, i));
        igEndTooltip();
      }
    }
    grid_rect(s, s->row - 1, &x, &y, &min, &max);
    ImDrawList_AddRect(draw, min, max, black, 0, 4.f, 0);
    ImDrawList_AddRect(draw, min, max, white, 0, 2.f, 0);
    ImPlot_PopPlotClipRect();
    ui_view_end(&view, true);
    capture_plot(s);
  }
  if (scale) {
    igSameLine(0, -1);
    ImPlot_ColormapScale("##scale", lo, hi, V2(key, h), "%.3g", 0, map);
  }
}

static void select_series(App *a, int col) {
  SweepUI *s = &a->sw;
  ImVec2_c m = igGetMousePos();
  bool eq = s->result_mode == SWEEP_EQUILIBRIA, extent = s->result_mode == SWEEP_MAXMIN;
  if (ImPlot_IsPlotHovered() && igIsMouseClicked_Bool(ImGuiMouseButton_Left, false)) {
    double best = INFINITY;
    for (int i = 0; i < s->n; ++i) {
      double y = eq ? s->eqt.cols[col][i] : s->ymax[i];
      ImVec2_c p = pixel(s->x[i], isfinite(y) ? y : 0.);
      double dy = isfinite(y) ? fabs(p.y - m.y) : igGetFontSize();
      if (extent) dy = fmin(dy, fabs(pixel(s->x[i], s->ymin[i]).y - m.y));
      double d = hypot(p.x - m.x, dy);
      if (d < best) {
        best = d;
        s->row = i + 1;
      }
    }
  }
  int i = s->row - 1;
  double x = app_range_coordinate(s, i, 0);
  double y = i >= s->n ? NAN : eq ? s->eqt.cols[col][i] : s->ymax[i];
  ImPlot_PushPlotClipRect(0);
  ImVec2_c top = ImPlot_GetPlotPos(), size = ImPlot_GetPlotSize();
  ImDrawList *draw = ImPlot_GetPlotDrawList();
  ImU32 guide = igGetColorU32_Col(ImGuiCol_Text, .45f);
  ImU32 text = igGetColorU32_Col(ImGuiCol_Text, 1.f);
  float px = pixel(x, 0.).x;
  ImDrawList_AddLine(draw, V2(px, top.y), V2(px, top.y + size.y), guide, 1.5f, 0);
  if (eq) {
    for (int k = 0; k < s->n; ++k) {
      if (app_range_stability(a, k) != EQ_RANGE_FAILED) continue;
      float u = pixel(s->x[k], 0.).x;
      float r = .22f * igGetFontSize(), v = top.y + size.y - r - 2;
      ImDrawList_AddLine(draw, V2(u-r, v-r), V2(u+r, v+r), text, 2.f, 0);
      ImDrawList_AddLine(draw, V2(u+r, v-r), V2(u-r, v+r), text, 2.f, 0);
    }
  }
  if (isfinite(y)) {
    float r = .46f * igGetFontSize();
    ImDrawList_AddCircle(draw, pixel(x, y), r, text, 24, 1.6f, 0);
    if (extent) ImDrawList_AddCircle(draw, pixel(x, s->ymin[i]), r, text, 24, 1.6f, 0);
  }
  ImPlot_PopPlotClipRect();
}

static void series_plot(App *a) {
  SweepUI *s = &a->sw;
  bool eq = s->result_mode == SWEEP_EQUILIBRIA, lyap = s->result_mode == SWEEP_LYAPUNOV;
  if (!s->n) {
    TextWrapped("The first trial failed. No measured points are available.");
    return;
  }
  static PlotView view;
  const char *xl = app_range_axis(a, 0);
  const char *yl = lyap ? "Liapunov exponent" : a->vars[s->result_var];
  float h = fmaxf(igGetContentRegionAvail().y, 5.f * igGetFontSize());
  if (!ImPlot_BeginPlot("##sweep", V2(-1, h), ImPlotFlags_NoTitle | ImPlotFlags_NoLegend)) return;
  bool fit = ui_view_follow(a, &view, xl, yl);
  double lo = fmin(s->start[0], s->end[0]), hi = fmax(s->start[0], s->end[0]);
  double pad = lo < hi ? (hi - lo) * .06 : fmax(.01, .01 * fabs(hi));
  bool span = lo - pad < hi + pad && isfinite(hi + pad - (lo - pad));
  ImPlot_SetupAxes(xl, yl, fit && !span ? ImPlotAxisFlags_AutoFit : 0,
                   fit ? ImPlotAxisFlags_AutoFit : 0);
  if (fit && span) ImPlot_SetupAxisLimits(ImAxis_X1, lo - pad, hi + pad, ImPlotCond_Always);
  if (eq) {
    draw_range_equilibria(a, s->result_var + 1);
  } else if (lyap) {
    double zero = 0;
    ImPlotSpec_c line = Spec(V4(.5f, .5f, .5f, .6f), 1.f);
    line.Flags = ImPlotInfLinesFlags_Horizontal;
    ImPlot_PlotInfLines_doublePtr("##zero", &zero, 1, line);
    ImPlot_PlotLine_doublePtrdoublePtr("lyap", s->x, s->ymax, s->n,
              SpecMarker(HEX(0xd62728), ImPlotMarker_Circle, .22f * igGetFontSize()));
  } else {
    ImPlot_PlotScatter_doublePtrdoublePtr("max", s->x, s->ymax, s->n,
              SpecMarker(HEX(0x1f77b4), ImPlotMarker_Up, .27f * igGetFontSize()));
    ImPlot_PlotScatter_doublePtrdoublePtr("min", s->x, s->ymin, s->n,
              SpecMarker(HEX(0xd62728), ImPlotMarker_Down, .27f * igGetFontSize()));
  }
  select_series(a, s->result_var + 1);
  ui_view_end(&view, true);
  capture_plot(s);
}

static bool issue(const App *a, int i) {
  return app_range_stability(a, i) <= EQ_RANGE_UNRESOLVED;
}

static void range_controls(App *a, int count) {
  SweepUI *s = &a->sw;
  float em = igGetFontSize(), width = igGetContentRegionAvail().x / em;
  bool eq = s->result_mode == SWEEP_EQUILIBRIA;
  bool grid = s->result_kind == 2;
  bool checks = eq && s->eqt.ncols > a->nvars + 3;
  if (s->row < 1 || s->row > count) s->row = 1;
  if (eq) {
    igSetNextItemWidth(fminf(width * .29f, 9.f) * em);
    Combo("##Equilibrium variable", &s->result_var, a->vars, a->nvars);
    Tooltip("Choose the plotted coordinate. Every state is retained in the table.");
  } else if (grid && s->result_mode == SWEEP_MAXMIN) {
    static const char *shows[] = {"Max - min", "Max", "Min"};
    igSetNextItemWidth(fminf(width * .32f, 9.f) * em);
    igCombo_Str_arr("##Measure", &s->show, shows, 3, -1);
  } else {
    igTextUnformatted(s->result_mode == SWEEP_MAXMIN ? "Max / min" : "Liapunov", NULL);
  }
  if (width > 18) igSameLine(0, -1);
  if (igButton("Inspect", V2(0, 0))) {
    app_range_inspect(a, s->row);
    a->show_console = true;
    snprintf(a->focus, sizeof a->focus, "console");
  }
  Tooltip("Print this row and its numerical checks in the command window and session script.");
  if (width > 13) igSameLine(0, -1);
  if (igButton("Export", V2(0, 0))) igOpenPopup_Str("Range export", 0);
  if (igBeginPopup("Range export", 0)) {
    if (igMenuItem_Bool("Recorded rows...", NULL, false, s->n > 0)) ui_dialog_range(a, false);
    if (eq && igMenuItem_Bool("Rows with checks...", NULL, false, checks)) ui_dialog_range(a, true);
    igEndPopup();
  }
  if (width > 28) igSameLine(0, -1);
  if (eq) {
    int index = s->row % count, visited = 0;
    while (visited < count && !issue(a, index)) {
      if (++index == count) index = 0;
      ++visited;
    }
    igBeginDisabled(visited == count);
    if (igButton("Next issue", V2(0, 0))) s->row = index + 1;
    igEndDisabled();
    Tooltip("Go to the next unresolved or missing equilibrium, wrapping to the first.");
  } else {
    igText("%d / %d", s->n, count);
    Tooltip("Completed trials / planned trials.");
  }
  char label[80];
  snprintf(label, sizeof label, "Row %%d of %d", count);
  igSetNextItemWidth(-1);
  igSliderInt("##range-row", &s->row, 1, count, label, ImGuiSliderFlags_AlwaysClamp);
  Tooltip("Use the arrow keys to inspect neighbours. Ctrl+click to type a row number.");
  int i = s->row - 1;
  char value[192] = "", detail[240] = "";
  if (s->result_kind)
    snprintf(value, sizeof value, "    %s = %.9g", app_range_axis(a, 1), app_range_coordinate(s, i, 1));
  if (eq && app_range_stability(a, i) != EQ_RANGE_FAILED)
    snprintf(value, sizeof value, "    %s = %.9g", a->vars[s->result_var], s->eqt.cols[s->result_var + 1][i]);
  igTextWrapped("%s = %.9g%s    %s", app_range_axis(a, 0),
                app_range_coordinate(s, i, 0), value, app_range_status(a, i));
  if (eq) {
    int offset = a->nvars + 3;
    if (app_range_stability(a, i) == EQ_RANGE_FAILED)
      snprintf(detail, sizeof detail, "Search failed. The cross shows the trial, with no root value.");
    else if (checks && isfinite(s->eqt.cols[offset + XPPE_EQ_MARGIN][i]))
      snprintf(detail, sizeof detail, "Margin %.3g    Band %.3g",
               s->eqt.cols[offset + XPPE_EQ_MARGIN][i], s->eqt.cols[offset + XPPE_EQ_BAND][i]);
    else snprintf(detail, sizeof detail, "Stability checks unavailable for this row.");
  } else if (i >= s->n) {
    snprintf(detail, sizeof detail, "Stopped at row %d. %s", s->n + 1,
             grid ? "Cross = failed. Blank = not run." : "Only completed rows are plotted.");
  } else if (s->result_mode == SWEEP_LYAPUNOV) {
    snprintf(detail, sizeof detail, "Liapunov exponent %.9g", s->ymax[i]);
  } else {
    snprintf(detail, sizeof detail, "%s    Max %.9g    Min %.9g    Span %.9g",
             a->vars[s->result_var], s->ymax[i], s->ymin[i], s->ymax[i] - s->ymin[i]);
  }
  igTextWrapped("%s", detail);
  if (eq && width > 40)
    TextWrapped("Circle stable    Triangle unstable    Diamond unresolved    Cross no root");
  else if (grid && s->n < count && i < s->n && width > 30)
    TextWrapped("Cross failed    Blank not run");
  else if (!grid && !eq && s->result_mode == SWEEP_MAXMIN && width > 40)
    TextWrapped("Up triangle maximum    Down triangle minimum");
}

void ui_range(App *a) {
  if (igBegin(WIN_RANGE, &a->show_range, 0)) {
    int count = app_range_count(&a->sw);
    if (count) {
      range_controls(a, count);
      if (a->sw.result_kind == 2) grid_map(a);
      else series_plot(a);
    } else {
      TextWrapped("Choose a parameter or an initial value in Workspace > Range. Measure a "
                  "variable, the Liapunov exponent or the equilibria. Kept trajectories "
                  "appear on the time and phase plots.");
      if (igButton("Open Range controls", V2(0, 0))) {
        a->show_workspace = true;
        a->sw.reveal = true;
        snprintf(a->focus, sizeof a->focus, "workspace");
      }
    }
  }
  igEnd();
}
