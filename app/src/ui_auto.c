/* The bifurcation (AUTO) window. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "export.h"
#include "gui_backend.h"
#include "ui.h"

static const char *describe(const xppe_auto_point_info *p) {
  const char *t = p->type_name;
  if (!strcmp(t, "HB")) return "Hopf bifurcation";
  if (!strcmp(t, "LP")) return p->periodic ? "fold of limit cycles" : "fold (saddle-node)";
  if (!strcmp(t, "BP")) return "branch point";
  if (!strcmp(t, "PD")) return "period doubling";
  if (!strcmp(t, "TR")) return "torus bifurcation";
  if (!strcmp(t, "EP")) return "end point";
  if (!strcmp(t, "UZ")) return "user point";
  if (!strcmp(t, "MX")) return "no convergence";
  return "";
}

static double yvalue(App *a, int i, int which) {
  const xppe_auto_point_info *p = &a->au.info[i];
  int v = a->au.yvar;
  if (v < 0) return p->norm;
  return which == 0 ? a->au.umax[(size_t)i * a->nvars + v]
                    : a->au.umin[(size_t)i * a->nvars + v];
}

/* ImPlot has no dashed lines: draw the dashes in screen space, so they
   keep the same length at any zoom. */
static void plot_dashed(const double *xs, const double *ys, int n, ImVec4_c color,
                        float weight) {
  const float on = 6.0f, off = 4.0f;
  ImDrawList *dl;
  ImU32 col = igColorConvertFloat4ToU32(color);
  float phase = 0; /* distance into the current on+off cycle */
  int i;
  if (n < 2) return;
  dl = ImPlot_GetPlotDrawList();
  ImPlot_PushPlotClipRect(0);
  for (i = 1; i < n; i++) {
    ImVec2_c p = ImPlot_PlotToPixels_double(xs[i - 1], ys[i - 1], ImAxis_X1, ImAxis_Y1);
    ImVec2_c q = ImPlot_PlotToPixels_double(xs[i], ys[i], ImAxis_X1, ImAxis_Y1);
    float dx = q.x - p.x, dy = q.y - p.y, len = sqrtf(dx * dx + dy * dy), s = 0;
    if (!(len > 0) || len > 1e5f) continue;
    while (s < len) {
      float left = phase < on ? on - phase : on + off - phase;
      float step = left < len - s ? left : len - s;
      if (phase < on)
        ImDrawList_AddLine(dl, V2(p.x + dx * s / len, p.y + dy * s / len),
                           V2(p.x + dx * (s + step) / len, p.y + dy * (s + step) / len),
                           col, weight, 0);
      s += step;
      phase += step;
      if (phase >= on + off) phase = 0;
    }
  }
  ImPlot_PopPlotClipRect();
}

/* Draw runs of consecutive points with the same branch and stability. */
static void draw_branches(App *a, bool two_param) {
  AutoUI *u = &a->au;
  int i = 0, n = u->count;
  double *xs = malloc(sizeof(double) * (size_t)(n + 1));
  double *ys = malloc(sizeof(double) * (size_t)(n + 1));
  double *ys2 = malloc(sizeof(double) * (size_t)(n + 1));
  if (!xs || !ys || !ys2) goto done;
  while (i < n) {
    const xppe_auto_point_info *p0 = &u->info[i];
    int j = i, m = 0;
    int status = app_auto_stability(u, i);
    bool per = p0->periodic, st = status == 1;
    if (!app_auto_visible(u, i, two_param)) {
      i++;
      continue;
    }
    /* Start with the previous point of the same branch, so runs join up. */
    if (app_auto_follows(u, i)) {
      xs[m] = u->info[i - 1].par1;
      ys[m] = two_param ? u->info[i - 1].par2 : yvalue(a, i - 1, 0);
      ys2[m] = two_param ? 0 : yvalue(a, i - 1, 1);
      m++;
    }
    while (j < n && app_auto_stability(u, j) == status &&
           (j == i || app_auto_follows(u, j))) {
      xs[m] = u->info[j].par1;
      ys[m] = two_param ? u->info[j].par2 : yvalue(a, j, 0);
      ys2[m] = two_param ? 0 : yvalue(a, j, 1);
      m++;
      j++;
    }
    {
      ImVec4_c c = two_param ? HEX(0x9467bd)
                             : status < 0 ? HEX(0x808080)
                             : per ? (st ? COL_STABLE_PER : COL_UNSTABLE_PER)
                                   : (st ? COL_STABLE_EQ : COL_UNSTABLE_EQ);
      bool both = per && !two_param && a->au.yvar >= 0;
      if (m == 1) {
        ImPlotSpec_c dot = SpecMarker(c, ImPlotMarker_Circle, 3.2f);
        ImPlot_PlotScatter_doublePtrdoublePtr("##singleton", xs, ys, 1, dot);
        if (both) ImPlot_PlotScatter_doublePtrdoublePtr("##singleton2", xs, ys2, 1, dot);
      } else if (st || two_param || status < 0) {
        ImPlotSpec_c s = Spec(c, status < 0 && !two_param ? 1.2f : 2.2f);
        ImPlot_PlotLine_doublePtrdoublePtr("##br", xs, ys, m, s);
        if (both) ImPlot_PlotLine_doublePtrdoublePtr("##br2", xs, ys2, m, s);
      } else {
        /* Unstable: dashed. An invisible line keeps the axes fitting. */
        ImPlotSpec_c s = Spec(V4(0, 0, 0, 0), 0.0f);
        ImPlot_PlotLine_doublePtrdoublePtr("##bru", xs, ys, m, s);
        plot_dashed(xs, ys, m, c, 1.4f);
        if (both) {
          ImPlot_PlotLine_doublePtrdoublePtr("##bru2", xs, ys2, m, s);
          plot_dashed(xs, ys2, m, c, 1.4f);
        }
      }
    }
    i = j > i ? j : i + 1;
  }
done:
  free(xs);
  free(ys);
  free(ys2);
}

enum { AUTO_POINT_LABELS = 256 };

typedef struct {
  ImVec2_c top, bottom;
} LabelBounds;

static void draw_point_label(const char *text, ImVec2_c pixel, LabelBounds plot,
                             LabelBounds *labels, int *count) {
  if (*count == AUTO_POINT_LABELS || !isfinite(pixel.x) || !isfinite(pixel.y) ||
      pixel.x < plot.top.x || pixel.x > plot.bottom.x ||
      pixel.y < plot.top.y || pixel.y > plot.bottom.y) return;
  const float gap = 0.5f * igGetFontSize();
  ImVec2_c size = igCalcTextSize(text, NULL, false, -1);
  const bool left = pixel.x + gap + size.x > plot.bottom.x;
  const bool below = pixel.y - gap - size.y < plot.top.y;
  ImVec2_c top = V2(left ? pixel.x - gap - size.x : pixel.x + gap,
                    below ? pixel.y + gap : pixel.y - gap - size.y);
  LabelBounds box = {top, V2(top.x + size.x, top.y + size.y)};
  if (box.top.x < plot.top.x || box.bottom.y > plot.bottom.y) return;
  const float padding = 2;
  for (int i = 0; i < *count; ++i) {
    LabelBounds other = labels[i];
    if (box.top.x < other.bottom.x + padding && box.bottom.x + padding > other.top.x &&
        box.top.y < other.bottom.y + padding && box.bottom.y + padding > other.top.y)
      return;
  }
  labels[(*count)++] = box;
  ImDrawList_AddText_Vec2(ImPlot_GetPlotDrawList(), top,
                         igGetColorU32_Col(ImGuiCol_Text, 1), text, NULL);
}

static void draw_special(App *a, bool two_param) {
  AutoUI *u = &a->au;
  ImVec2_c marked[AUTO_POINT_LABELS];
  char marked_type[AUTO_POINT_LABELS][4];
  LabelBounds labels[AUTO_POINT_LABELS];
  int marks = 0, label_count = 0;
  ImVec2_c top = ImPlot_GetPlotPos(), size = ImPlot_GetPlotSize();
  LabelBounds plot = {top, V2(top.x + size.x, top.y + size.y)};
  /* Reserve the selected point's label before placing any nearby labels. */
  if (u->selected >= 0 && u->selected < u->count) {
    const xppe_auto_point_info *p = &u->info[u->selected];
    if (app_auto_visible(u, u->selected, two_param)) {
      char label[32];
      if (p->label)
        snprintf(label, sizeof label, "%s #%d", p->type_name[0] ? p->type_name : "Point", p->label);
      else
        snprintf(label, sizeof label, "Row %d", u->selected + 1);
      double y = two_param ? p->par2 : yvalue(a, u->selected, 0);
      draw_point_label(label, ImPlot_PlotToPixels_double(p->par1, y, ImAxis_X1, ImAxis_Y1),
                       plot, labels, &label_count);
    }
  }
  for (int i = 0; i < u->count; ++i) {
    const xppe_auto_point_info *p = &u->info[i];
    bool selected = i == u->selected;
    if (!app_auto_visible(u, i, two_param) || ((!p->label || !p->type_name[0]) && !selected))
      continue;
    double x = p->par1, y = two_param ? p->par2 : yvalue(a, i, 0);
    ImVec2_c pixel = ImPlot_PlotToPixels_double(x, y, ImAxis_X1, ImAxis_Y1);
    bool repeated = false, named = p->type_name[0] && strcmp(p->type_name, "EP") != 0;
    /* Preserve separate markers for different point types. Repeated
       crossings of the same type share a marker at this zoom. */
    if (named)
      for (int k = 0; k < marks && !repeated; ++k)
        repeated = fabsf(marked[k].x - pixel.x) < 18 && fabsf(marked[k].y - pixel.y) < 14 &&
                   strcmp(marked_type[k], p->type_name) == 0;
    if (repeated && !selected) continue;
    ImPlotSpec_c style = SpecMarker(selected ? HEX(0xffd600) : COL_SPECIAL, ImPlotMarker_Circle,
                                   selected ? 6.0f : 4.0f);
    ImPlot_PlotScatter_doublePtrdoublePtr("##sp", &x, &y, 1, style);
    if (named && !repeated && marks < AUTO_POINT_LABELS) {
      marked[marks] = pixel;
      snprintf(marked_type[marks++], sizeof marked_type[0], "%s", p->type_name);
    }
    if (named && !selected)
      draw_point_label(p->type_name, pixel, plot, labels, &label_count);
  }
}

/* Select by screen distance. For a periodic orbit the lower envelope
   identifies the same saved row as the upper envelope. */
static int nearby_point(App *a, bool two, float radius) {
  const AutoUI *u = &a->au;
  ImVec2_c m = igGetMousePos();
  int pick = -1;
  float best = radius * radius;
  for (int i = 0; i < u->count; ++i) {
    if (!app_auto_visible(u, i, two)) continue;
    const xppe_auto_point_info *p = &u->info[i];
    int sides = (!two && p->periodic && u->yvar >= 0) ? 2 : 1;
    for (int j = 0; j < sides; ++j) {
      double y = two ? p->par2 : yvalue(a, i, j);
      ImVec2_c pt = ImPlot_PlotToPixels_double(p->par1, y, ImAxis_X1, ImAxis_Y1);
      float dx = pt.x - m.x, dy = pt.y - m.y;
      float distance = dx * dx + dy * dy;
      if (distance < best || (distance == best && pick >= 0 && p->label && !u->info[pick].label)) {
        best = distance;
        pick = i;
      }
    }
  }
  return pick;
}

static void traversal_controls(App *a, bool two) {
  AutoUI *u = &a->au;
  int row = u->view_row[two] - 1;
  if (row < 0 || row >= u->count) return;
  const xppe_auto_point_info *p = &u->info[row];
  int t = u->diagnostics[row].traversal;
  char current[140];
  const char *xname = app_auto_axis(a, two, false);
  const char *yname = two ? app_auto_axis(a, true, true) : "";
  snprintf(current, sizeof current, "%s%s%s   %s %d   Branch %d", xname,
           two ? " / " : "", yname, u->only[two] ? "Only" : "Traversal", t, p->branch);
  float em = igGetFontSize(), w = igGetContentRegionAvail().x;
  bool wide = w > 26 * em;
  igSetNextItemWidth(wide ? w - 9 * em : -1);
  if (igBeginCombo("##traversals", current, ImGuiComboFlags_HeightLarge)) {
    for (int i = 0; i < u->count;) {
      const xppe_auto_point_info *first = &u->info[i];
      int j = i + 1;
      while (j < u->count && app_auto_follows(u, j)) ++j;
      if (u->diagnostics[i].two_axes == two) {
        char label[240];
        const char *x = a->eng->api.xppe_auto_parameter_name(first->par1_slot);
        const char *y = two ? a->eng->api.xppe_auto_parameter_name(first->par2_slot) : NULL;
        const char *reason = u->diagnostics[j - 1].stop;
        snprintf(label, sizeof label, "%d    %s%s%s    Branch %d    Rows %d-%d    %s",
                 u->diagnostics[i].traversal, x ? x : "?", y ? " / " : "", y ? y : "",
                 first->branch, i + 1, j, *reason ? reason : "unknown stop");
        if (igSelectable_Bool(label, t == u->diagnostics[i].traversal, 0, V2(0, 0))) {
          app_auto_view(a, j - 1, u->only[two] != 0);
          row = j - 1;
          xname = app_auto_axis(a, two, false);
          yname = two ? app_auto_axis(a, true, true) : "";
        }
      }
      i = j;
    }
    igEndCombo();
  }
  Tooltip("Each traversal follows one continuous set of AUTO rows. Opposite arms can share a branch.");
  if (wide) igSameLine(0, -1);
  if (Button(u->only[two] ? "All on axes" : "Isolate")) app_auto_view(a, row, !u->only[two]);
  Tooltip("Show this traversal alone or all traversals with the same axes. CSV retains all rows.");
  if (u->selected >= 0 && app_auto_visible(u, u->selected, two)) {
    int i = u->selected, choice = i + 1;
    int lo = i, hi = i;
    while (lo > 0 && app_auto_follows(u, lo)) --lo;
    while (hi + 1 < u->count && app_auto_follows(u, hi + 1)) ++hi;
    igSetNextItemWidth(wide ? w * .32f : -1);
    if (igSliderInt("##auto-row", &choice, lo + 1, hi + 1, "Row %d", ImGuiSliderFlags_AlwaysClamp))
      app_auto_view(a, choice - 1, u->only[two] != 0);
    Tooltip("Move through this traversal with the arrow keys. Ctrl+click to type a row number.");
    if (wide) igSameLine(0, -1);
    i = u->selected;
    const AutoDiagnostic *d = &u->diagnostics[i];
    p = &u->info[i];
    double ordinate = two ? p->par2 : yvalue(a, i, 0);
    const char *axis = two ? yname : u->yvar < 0 ? "norm" : a->vars[u->yvar];
    igTextWrapped("%s %.7g    %s %.7g    %s", xname, p->par1, axis, ordinate,
                  *d->stop ? d->stop : d->stability);
    if (igIsItemHovered(0))
      igSetTooltip("Row %d   Branch %d   Point %d\n%s = %.17g\n%s = %.17g\nStability: %s\nStop: %s",
                   i + 1, p->branch, p->point, xname, p->par1, axis, ordinate, d->stability,
                   *d->stop ? d->stop : "none recorded");
  }
  if (!two && app_auto_visible(u, u->crossing_row - 1, false)) {
    igTextWrapped("Diamond: linear crossing at %s %.9g", xname, u->crossing[XPPE_HC_PARAMETER]);
    Tooltip("Independent local estimate. Only original AUTO labels can be continued.");
  }
  if (two && app_auto_visible(u, u->estimate_row - 1, true)) {
    const double *r = u->estimate;
    igTextWrapped("Diamond: %s    %s %.9g    %s %.9g",
                  r[XPPE_DZ_CANDIDATE] ? "BT candidate" : "unresolved limit",
                  xname, r[XPPE_DZ_PAR1], yname, r[XPPE_DZ_PAR2]);
    Tooltip("Local estimate only. A diamond is not an AUTO label or a restart point.");
  }
}

/* Is point i inside the window AUTO was asked to cover? AUTO checks Par
   min/max and Norm max only after a step, so a step that jumps far (6x6.ode
   jumps from a = 0.26 to a = -1.3e6) leaves one stray end point outside. */
static bool in_window(App *a, int i, bool two_param) {
  const AutoUI *u = &a->au;
  const xppe_auto_point_info *p = &u->info[i];
  /* Keep a whole isolated traversal and the selected row in view. A new
     parameter window cannot limit the interior of a previous traversal. */
  if (u->only[two_param] || i == u->selected || app_auto_follows(u, i + 1) ||
      u->main_par != app_find_par(a, app_auto_axis(a, two_param, false))) return true;
  double margin = 0.1 * (u->num.parmax - u->num.parmin);
  if (u->num.parmax > u->num.parmin &&
      (p->par1 < u->num.parmin - margin || p->par1 > u->num.parmax + margin))
    return false;
  return two_param || !(u->num.normmax > 0) || p->norm <= u->num.normmax;
}

/* The finite extent of the diagram's points along x and y: those inside
   AUTO's window, or all of them when none is. */
static void diagram_extent(App *a, bool two_param, double *xlo, double *xhi,
                           double *ylo, double *yhi) {
  AutoUI *u = &a->au;
  int i, k, pass;
  for (pass = 0; pass < 2; pass++) {
    *xlo = *ylo = HUGE_VAL;
    *xhi = *yhi = -HUGE_VAL;
    for (i = 0; i < u->count; i++) {
      const xppe_auto_point_info *p = &u->info[i];
      double y[2];
      if (!app_auto_visible(u, i, two_param) || !isfinite(p->par1)) continue;
      if (pass == 0 && !in_window(a, i, two_param)) continue;
      y[0] = two_param ? p->par2 : yvalue(a, i, 0);
      y[1] = two_param ? p->par2 : yvalue(a, i, 1);
      *xlo = fmin(*xlo, p->par1);
      *xhi = fmax(*xhi, p->par1);
      for (k = 0; k < 2; k++)
        if (isfinite(y[k])) {
          *ylo = fmin(*ylo, y[k]);
          *yhi = fmax(*yhi, y[k]);
        }
    }
    if (*xlo <= *xhi) return;
  }
}

/* Fit an axis to [lo, hi] with a margin, but never to a span of rounding
   noise: points that all share one value (a branch that stopped at once)
   would make the axis zoom into nothing, label every tick alike and fly
   off at a pan or a zoom. Such an axis shows a window around the value. */
static void fit_axis(ImAxis axis, double lo, double hi) {
  double mid = 0.5 * (lo + hi), d;
  if (!(lo <= hi)) return;   /* nothing to fit: ImPlot's own default */
  if (hi - lo <= 1e-6 * fmax(1.0, fabs(mid)))
    d = fmax(0.05 * fabs(mid), 1e-3);
  else
    d = 0.55 * (hi - lo);
  ImPlot_SetupAxisLimits(axis, mid - d, mid + d, ImPlotCond_Always);
}

/* The one- and two-parameter diagrams' views. */
static PlotView diagram_view[2];

static void diagram_plot(App *a, bool two_param) {
  char ylabel[96];
  AutoUI *u = &a->au;
  PlotView *v = &diagram_view[two_param];
  /* Keep the plot and its axis labels above the fold at large text
     sizes. The full row selector is one action away. */
  int row = u->view_row[two_param] - 1;
  if (row >= 0 && row < u->count && igGetContentRegionAvail().y < 18 * igGetFontSize()) {
    char label[80];
    snprintf(label, sizeof label, "Row %d...###rows", row + 1);
    if (Button(label)) igOpenPopup_Str("row-selector", 0);
    Tooltip("Inspect this point, choose another traversal or isolate this one.");
    igSetNextWindowSize(V2(fminf(32 * igGetFontSize(), .95f * igGetMainViewport()->WorkSize.x), 0),
                        ImGuiCond_Always);
    if (igBeginPopup("row-selector", 0)) {
      traversal_controls(a, two_param);
      if (Button("Back to plot")) igCloseCurrentPopup();
      igEndPopup();
    }
    if (igGetContentRegionAvail().x > 24 * igGetFontSize()) igSameLine(0, -1);
  } else
    traversal_controls(a, two_param);
  const char *xname = app_auto_axis(a, two_param, false);
  int plotted_parameter = app_find_par(a, xname);
  bool show_range = !two_param && !u->only[0] && a->sw.n > 0 &&
                    a->sw.result_mode == SWEEP_EQUILIBRIA &&
                    u->yvar >= 0 && u->yvar < a->nvars &&
                    a->sw.eqt.ncols > a->nvars + 1 && plotted_parameter >= 0 &&
                    app_find_par(a, a->sw.eqt.names[0]) == plotted_parameter;
  ui_export_button(a, two_param ? FIG_AUTO2 : FIG_AUTO);
  igSameLine(0, -1);
  ui_notes_menu(a, two_param ? FIG_AUTO2 : FIG_AUTO);
  igSameLine(0, -1);
  {
    static unsigned fitted[2];
    if (Button("Fit") || fitted[two_param] != a->fit_serial) v->zoomed = false;
    fitted[two_param] = a->fit_serial;
  }
  Tooltip("Fit the axes to the diagram and keep them fitted as it grows. "
          "Double-click the plot does the same.");
  ui_view_hint(v, NULL);
  if (two_param)
    snprintf(ylabel, sizeof ylabel, "%s", app_auto_axis(a, true, true));
  else if (u->yvar < 0)
    snprintf(ylabel, sizeof ylabel, "norm");
  else
    snprintf(ylabel, sizeof ylabel, "%s (max / min)", a->vars[u->yvar]);
  float plot_height = fmaxf(8 * igGetFontSize(), igGetContentRegionAvail().y);
  if (ImPlot_BeginPlot(two_param ? "##auto2" : "##auto", V2(-1, plot_height),
                       ImPlotFlags_NoTitle | ImPlotFlags_NoLegend)) {
    /* The axes follow the diagram's points inside AUTO's window, as
       autofit did, without a stray end point or rounding noise taking
       over the scale; once the user zooms in, they stay put. */
    double xlo, xhi, ylo, yhi;
    bool follow = ui_view_follow(a, v, xname, ylabel);
    ImPlot_SetupAxes(xname, ylabel, ImPlotAxisFlags_None, ImPlotAxisFlags_None);
    gui_space_y_ticks();
    if (follow) {
      diagram_extent(a, two_param, &xlo, &xhi, &ylo, &yhi);
      double cx, cy;
      if (!two_param && app_crossing_marker(a, &cx, &cy, NULL, 0)) {
        xlo = fmin(xlo, cx);
        xhi = fmax(xhi, cx);
        ylo = fmin(ylo, cy);
        yhi = fmax(yhi, cy);
      }
      if (two_param && app_auto_visible(u, u->estimate_row - 1, true)) {
        xlo = fmin(xlo, u->estimate[XPPE_DZ_PAR1]);
        xhi = fmax(xhi, u->estimate[XPPE_DZ_PAR1]);
        ylo = fmin(ylo, u->estimate[XPPE_DZ_PAR2]);
        yhi = fmax(yhi, u->estimate[XPPE_DZ_PAR2]);
      }
      if (!two_param && a->sw.n > 0 && a->sw.result_mode == SWEEP_MAXMIN && a->sw.result_kind == 0 && !a->sw.over_ic &&
          !u->only[0] && a->sw.par == plotted_parameter && u->yvar == a->sw.var) {
        int k;
        for (k = 0; k < a->sw.n; k++) {
          if (isfinite(a->sw.x[k])) {
            xlo = fmin(xlo, a->sw.x[k]);
            xhi = fmax(xhi, a->sw.x[k]);
          }
          if (isfinite(a->sw.ymax[k])) yhi = fmax(yhi, a->sw.ymax[k]);
          if (isfinite(a->sw.ymin[k])) ylo = fmin(ylo, a->sw.ymin[k]);
        }
      }
      if (show_range) {
        const Trajectory *t = &a->sw.eqt;
        for (int k = 0; k < t->nrows; ++k) {
          if (app_range_stability(a, k) == EQ_RANGE_FAILED) continue;
          xlo = fmin(xlo, t->cols[0][k]);
          xhi = fmax(xhi, t->cols[0][k]);
          ylo = fmin(ylo, t->cols[u->yvar + 1][k]);
          yhi = fmax(yhi, t->cols[u->yvar + 1][k]);
        }
      }
      fit_axis(ImAxis_X1, xlo, xhi);
      fit_axis(ImAxis_Y1, ylo, yhi);
    }
    /* A brute-force sweep of the same parameter and variable, for
       comparison: simulations should sit on the stable branches. */
    if (!two_param && a->sw.n > 0 && a->sw.result_mode == SWEEP_MAXMIN && a->sw.result_kind == 0 &&
        !a->sw.over_ic && !u->only[0] && a->sw.par == plotted_parameter && u->yvar == a->sw.var) {
      ImPlotSpec_c s = SpecMarker(V4(0.5f, 0.5f, 0.5f, 0.7f), ImPlotMarker_Circle, 2.2f);
      ImPlot_PlotScatter_doublePtrdoublePtr("##swmax", a->sw.x, a->sw.ymax, a->sw.n, s);
      ImPlot_PlotScatter_doublePtrdoublePtr("##swmin", a->sw.x, a->sw.ymin, a->sw.n, s);
    }
    /* Equilibria followed over the same parameter (Range > Equilibria):
       each one a dot in AUTO's colours, on AUTO's branches where they
       agree. */
    if (show_range) {
      const Trajectory *t = &a->sw.eqt;
      for (int k = 0; k < t->nrows; ++k) {
        int status = app_range_stability(a, k);
        if (status == EQ_RANGE_FAILED) continue;
        bool unknown = status == EQ_RANGE_UNRESOLVED, stable = status == EQ_RANGE_STABLE;
        ImVec4_c colour = unknown ? HEX(0xcc8422) : stable ? COL_STABLE_EQ :
                           a->dark ? HEX(0xe0e0e0) : COL_UNSTABLE_EQ;
        ImPlot_PlotScatter_doublePtrdoublePtr(
            unknown ? "##eq?" : stable ? "##eqs" : "##equ",
            &t->cols[0][k], &t->cols[u->yvar + 1][k], 1,
            SpecMarker(colour, unknown ? ImPlotMarker_Diamond :
                       stable ? ImPlotMarker_Circle : ImPlotMarker_Up, .24f * igGetFontSize()));
      }
    }
    draw_branches(a, two_param);
    draw_special(a, two_param);
    double cx, cy;
    if (!two_param && app_crossing_marker(a, &cx, &cy, NULL, 0))
      ImPlot_PlotScatter_doublePtrdoublePtr(
          "##linear-crossing", &cx, &cy, 1, SpecMarker(HEX(0x167b86), ImPlotMarker_Diamond,
                                                         .52f * igGetFontSize()));
    if (two_param && app_auto_visible(u, u->estimate_row - 1, true)) {
      double *r = u->estimate;
      ImPlot_PlotScatter_doublePtrdoublePtr(
          "##double-zero", r + XPPE_DZ_PAR1, r + XPPE_DZ_PAR2, 1,
          SpecMarker(r[XPPE_DZ_CANDIDATE] ? HEX(0x13796b) : HEX(0x9b580f),
                     ImPlotMarker_Diamond, .52f * igGetFontSize()));
    }
    if (!app_note_armed(a, two_param ? FIG_AUTO2 : FIG_AUTO) && ImPlot_IsPlotHovered()) {
      bool click = igIsMouseClicked_Bool(ImGuiMouseButton_Left, false);
      int pick = nearby_point(a, two_param, (click ? 1.f : .66f) * igGetFontSize());
      if (pick >= 0) {
        const xppe_auto_point_info *p = &u->info[pick];
        if (click) app_auto_view(a, pick, u->only[two_param] != 0);
        else {
          const AutoDiagnostic *d = &u->diagnostics[pick];
          igBeginTooltip();
          igText("Row %d    Branch %d    Traversal %d", pick + 1, p->branch, d->traversal);
          if (p->label) igText("%s #%d    %s", p->type_name[0] ? p->type_name : "Point",
                               p->label, describe(p));
          igText("%s = %.12g", xname, p->par1);
          if (two_param) igText("%s = %.12g", ylabel, p->par2);
          else if (p->periodic && u->yvar >= 0)
            igText("%s min %.12g    max %.12g", a->vars[u->yvar], yvalue(a, pick, 1), yvalue(a, pick, 0));
          else igText("%s = %.12g", u->yvar < 0 ? "norm" : a->vars[u->yvar], yvalue(a, pick, 0));
          if (p->periodic) igText("Period = %.12g", p->period);
          igText("Stability: %s", d->stability);
          if (*d->stop) igText("Stop: %s", d->stop);
          igEndTooltip();
        }
      }
    }
    ui_notes_draw(a, two_param ? FIG_AUTO2 : FIG_AUTO);
    ui_figure_limits(two_param ? FIG_AUTO2 : FIG_AUTO);
    ui_view_end(v, false);
    ImPlot_EndPlot();
    ui_figure_rect(two_param ? FIG_AUTO2 : FIG_AUTO);
  }
}

static void controls(App *a) {
  AutoUI *u = &a->au;
  int nmax = u->num.nmax, npr = u->num.npr, ntst = u->num.ntst;
  bool numerics;
  igSeparatorText("Next continuation");
  igSetNextItemWidth(-6 * igGetFontSize());
  int previous = u->main_par;
  Combo("Parameter", &u->main_par, a->pars, a->npars);
  if (u->main_par != previous && u->main_par == u->second_par) u->second_par = previous;
  Tooltip("The parameter to vary on the next run. Use the traversal list to view existing rows.");
  igSetNextItemWidth(-6 * igGetFontSize());
  Combo("2nd param.", &u->second_par, a->pars, a->npars);
  Tooltip("The second parameter, used for two-parameter curves (folds, Hopf "
          "points...).");
  igSetNextItemWidth(-6 * igGetFontSize());
  {
    int choice = u->yvar + 1, i;
    const char *prev = u->yvar < 0 ? "norm" : a->vars[u->yvar];
    if (igBeginCombo("Plot", prev, 0)) {
      if (igSelectable_Bool("norm", choice == 0, 0, V2(0, 0))) u->yvar = -1;
      for (i = 0; i < a->nvars; i++)
        if (igSelectable_Bool(a->vars[i], u->yvar == i, 0, V2(0, 0))) u->yvar = i;
      igEndCombo();
    }
  }
  Tooltip("The vertical axis: a variable (its max and min for orbits) or "
          "the norm of the solution.");

  numerics = igCollapsingHeader_TreeNodeFlags("Numerics", ImGuiTreeNodeFlags_DefaultOpen |
                                                              ImGuiTreeNodeFlags_AllowOverlap);
  DocHover("auto set");
  DocButton(a, "auto set");
  if (numerics) {
    igSetNextItemWidth(-6 * igGetFontSize());
    igInputDouble("Step DS", &u->num.ds, 0, 0, "%.4g", 0);
    Tooltip("The first step. Its sign sets the direction: make it negative "
            "to go towards smaller parameter values.");
    igSetNextItemWidth(-6 * igGetFontSize());
    igInputDouble("DS min", &u->num.dsmin, 0, 0, "%.4g", 0);
    igSetNextItemWidth(-6 * igGetFontSize());
    igInputDouble("DS max", &u->num.dsmax, 0, 0, "%.4g", 0);
    Tooltip("Largest step. Smaller values give smoother, slower curves.");
    igSetNextItemWidth(-6 * igGetFontSize());
    igInputDouble("Par min", &u->num.parmin, 0, 0, "%.4g", 0);
    igSetNextItemWidth(-6 * igGetFontSize());
    igInputDouble("Par max", &u->num.parmax, 0, 0, "%.4g", 0);
    Tooltip("AUTO stops when the parameter leaves [Par min, Par max].");
    igSetNextItemWidth(-6 * igGetFontSize());
    if (igInputInt("Max steps", &nmax, 10, 100, 0)) u->num.nmax = nmax < 1 ? 1 : nmax;
    Tooltip("NMAX: the most steps along one branch.");
    igSetNextItemWidth(-6 * igGetFontSize());
    if (igInputInt("Label every", &npr, 10, 100, 0)) u->num.npr = npr < 0 ? 0 : npr;
    Tooltip("NPR: also save a labelled point every N steps, so you can restart "
            "from there.");
    igSetNextItemWidth(-6 * igGetFontSize());
    if (igInputInt("Mesh NTST", &ntst, 1, 5, 0)) u->num.ntst = ntst < 2 ? 2 : ntst;
    Tooltip("Mesh intervals for periodic orbits. Increase it for orbits with "
            "sharp features.");
    if (igTreeNode_Str("Precision and limits")) {
      igSetNextItemWidth(-6 * igGetFontSize());
      igInputDouble("Norm min", &u->num.normmin, 0, 0, "%.6g", 0);
      igSetNextItemWidth(-6 * igGetFontSize());
      igInputDouble("Norm max", &u->num.normmax, 0, 0, "%.6g", 0);
      Tooltip("Stop if the solution norm goes outside these bounds.");
      igSetNextItemWidth(-6 * igGetFontSize());
      igInputInt("NCOL", &u->num.ncol, 1, 1, 0);
      Tooltip("Collocation points per mesh interval, from 2 to 7.");
      igSetNextItemWidth(-6 * igGetFontSize());
      igInputInt("IAD", &u->num.iad, 1, 1, 0);
      Tooltip("Adapt the orbit mesh every IAD steps. Zero retains the current mesh.");
      igSetNextItemWidth(-6 * igGetFontSize());
      igInputInt("IADS", &u->num.iads, 1, 1, 0);
      Tooltip("Adjust the continuation step every IADS steps. Zero disables step adjustment.");
      igSetNextItemWidth(-6 * igGetFontSize());
      igInputInt("MXBF", &u->num.mxbf, 1, 1, 0);
      Tooltip("Limit automatic branch switches on steady states. Zero follows only the parent.");
      igSetNextItemWidth(-6 * igGetFontSize());
      igInputDouble("EPSL", &u->num.epsl, 0, 0, "%.6g", 0);
      Tooltip("Relative tolerance for the free parameter correction.");
      igSetNextItemWidth(-6 * igGetFontSize());
      igInputDouble("EPSU", &u->num.epsu, 0, 0, "%.6g", 0);
      Tooltip("Relative tolerance for the solution correction.");
      igSetNextItemWidth(-6 * igGetFontSize());
      igInputDouble("EPSS", &u->num.epss, 0, 0, "%.6g", 0);
      Tooltip("Tolerance used to locate a special point. Compare with a smaller DS max.");
      igSetNextItemWidth(-6 * igGetFontSize());
      igInputInt("ITMX", &u->num.itmx, 1, 5, 0);
      Tooltip("Maximum iterations to locate a special point.");
      igSetNextItemWidth(-6 * igGetFontSize());
      igInputInt("ITNW", &u->num.itnw, 1, 5, 0);
      Tooltip("Maximum Newton iterations per correction.");
      igTreePop();
    }
  }

  igSpacing();
  igPushStyleColor_Vec4(ImGuiCol_Button, HEX(0x1565c0));
  igPushStyleColor_Vec4(ImGuiCol_ButtonHovered, HEX(0x1976d2));
  igPushStyleColor_Vec4(ImGuiCol_Text, HEX(0xffffff));
  /* each action, and beside it a "?" that opens its reference page */
  if (ButtonW("Follow steady states", -DocWidth())) app_auto_equilibria(a);
  igPopStyleColor(3);
  Tooltip("Find the equilibrium near the current initial values, then follow "
          "it as the parameter changes, detecting folds, Hopf and branch "
          "points.");
  DocHover("auto steady");
  DocButton(a, "auto steady");
  if (ButtonW("Start from one cycle", -DocWidth())) app_auto_cycle(a);
  Tooltip("Run the current initial values for one period from time zero. "
          "Check the endpoint gap and continue the orbit in the selected parameter.");
  DocHover("auto cycle");
  DocButton(a, "auto cycle");
  if (a->au.cycle_status[0]) igTextWrapped("%s", a->au.cycle_status);
  if (ButtonW("Clear diagram", -DocWidth())) app_auto_reset(a);
  DocHover("auto reset");
  DocButton(a, "auto reset");
  {
    float w = (igGetContentRegionAvail().x - 2 * DocWidth() - igGetStyle()->ItemSpacing.x) / 2;
    igBeginDisabled(a->au.count == 0);
    if (ButtonW("Save...", w)) ui_dialog_auto_file(a, true);
    igEndDisabled();
    Tooltip("Save the diagram as an .auto file, with AUTO's settings and its "
            "restart data (XPPAUT's AUTO > File > Save diagram).");
    DocHover("auto save");
    igSameLine(0, -1);
    if (ButtonW("?##doc auto save", igGetFrameHeight())) app_command(a, "doc auto save");
    DocHover("auto save");
    Tooltip("Open the reference page of Save (doc auto save).");
    igSameLine(0, -1);
    if (ButtonW("Open...", w)) ui_dialog_auto_file(a, false);
    Tooltip("Open a diagram saved here or by XPPAUT. It replaces the one "
            "shown. Continue labelled points with matching restart data.");
    DocHover("auto load");
    DocButton(a, "auto load");
  }
}

static void points_table(App *a) {
  AutoUI *u = &a->au;
  int i, shown = 0;
  ImGuiTableFlags tf = ImGuiTableFlags_RowBg | ImGuiTableFlags_ScrollY |
                       ImGuiTableFlags_BordersInnerV;
  igSeparatorText("Special points");
  if (u->count == 0) {
    TextWrapped("No diagram yet. Press 'Follow steady states'.");
    return;
  }
  if (!igBeginTable("pts", 4, tf, V2(0, igGetTextLineHeightWithSpacing() * 9), 0))
    return;
  igTableSetupColumn("#", ImGuiTableColumnFlags_WidthFixed, 2.8f * igGetFontSize(), 0);
  igTableSetupColumn("Type", ImGuiTableColumnFlags_WidthFixed, 2.6f * igGetFontSize(), 0);
  igTableSetupColumn("Value", ImGuiTableColumnFlags_WidthStretch, 0, 0);
  igTableSetupColumn("Stable", ImGuiTableColumnFlags_WidthFixed, 4.5f * igGetFontSize(), 0);
  igTableSetupScrollFreeze(0, 1);
  igTableHeadersRow();
  for (i = 0; i < u->count; i++) {
    const xppe_auto_point_info *p = &u->info[i];
    char lab[16];
    if (!p->label || !p->type_name[0]) continue;
    shown++;
    igTableNextRow(0, 0);
    igTableSetColumnIndex(0);
    snprintf(lab, sizeof lab, "%d##p%d", p->label, i);
    if (igSelectable_Bool(lab, u->selected == i,
                          ImGuiSelectableFlags_SpanAllColumns, V2(0, 0))) {
      app_auto_view(a, i, false);
      u->focus_plane = u->diagnostics[i].two_axes ? 2 : 1;
    }
    if (igIsItemHovered(ImGuiHoveredFlags_DelayShort)) {
      igSetTooltip("%s %s at %s = %.8g%s", describe(p),
                   p->periodic ? "(periodic orbit)" : "(steady state)",
                   a->eng->api.xppe_auto_parameter_name(p->par1_slot), p->par1,
                   p->periodic ? "" : "");
    }
    igTableSetColumnIndex(1);
    igTextUnformatted(p->type_name, NULL);
    igTableSetColumnIndex(2);
    igText("%.6g", p->par1);
    igTableSetColumnIndex(3);
    if (!strcmp(u->diagnostics[i].stability, "unknown"))
      igTextDisabled("unknown");
    else
      igTextColored(p->stable ? HEX(0x2e7d32) : HEX(0xc62828), "%s",
                    p->stable ? "yes" : "no");
  }
  igEndTable();
  if (!shown) igTextDisabled("No special points on this diagram.");
}

static void crossing_selector(App *a) {
  AutoUI *u = &a->au;
  if (!u->crossings) return;
  char preview[80];
  snprintf(preview, sizeof preview, "Check crossings (%d)", u->crossings);
  igSetNextItemWidth(-DocWidth());
  if (igBeginCombo("##crossings", preview, ImGuiComboFlags_HeightLarge)) {
    for (int i = 0; i < u->count; ++i) {
      const AutoDiagnostic *d = &u->diagnostics[i];
      if (!d->crossing_first) continue;
      const xppe_auto_point_info *p = &u->info[i];
      char item[190], label[48] = "no HB";
      if (d->crossing_label) snprintf(label, sizeof label, "HB #%d", d->crossing_label);
      snprintf(item, sizeof item, "Rows %d-%d   %s   %s", d->crossing_first, i+1,
               a->eng->api.xppe_auto_parameter_name(p->par1_slot), label);
      if (igSelectable_Bool(item, u->crossing_attempt == i+1, 0, V2(0, 0)))
        app_auto_crossing(a, i);
      if (igIsItemHovered(0))
        igSetTooltip("From %.12g to %.12g\nChanging pairs: %d\nCheck this local interval without adding a label.",
                     u->info[d->crossing_first-1].par1, p->par1, d->crossing_pairs);
    }
    igEndCombo();
  }
  Tooltip("Check sign changes of oscillatory pairs, including those without an AUTO label.");
  DocButton(a, "auto crossing");
  if (u->selected < 0 || u->crossing_attempt != u->selected+1) return;
  if (u->crossing_error[0]) {
    igTextWrapped("%s", u->crossing_error);
    TextWrapped("Check smaller DS and DS max and tighter solver tolerances.");
  } else if (u->crossing_row) {
    const double *r = u->crossing;
    igSeparatorText("Linear crossing");
    igTextWrapped("%s %.9g    Scale %.3g", app_auto_axis(a, false, false),
                  r[XPPE_HC_PARAMETER], r[XPPE_HC_SCALE]);
    igTextWrapped("Angular frequency %.8g", r[XPPE_HC_FREQUENCY]);
    igTextWrapped("Rate slope %.7g", r[XPPE_HC_SLOPE]);
    if (isfinite(r[XPPE_HC_COMPANION]))
      igTextWrapped("Other unstable modes %.0f", r[XPPE_HC_UNSTABLE_OTHERS]);
    if (igTreeNode_Str("Crossing evidence")) {
      igTextWrapped("Growth %.4g    Band %.4g", r[XPPE_HC_RATE], r[XPPE_HC_BAND]);
      igTextWrapped("Coarser slope %.9g    Local tangent %.9g", r[XPPE_HC_COARSE], r[XPPE_HC_LOCAL]);
      igTextWrapped("Spacing %.4g    %.0f scales", r[XPPE_HC_SPACING], r[XPPE_HC_SCALES]);
      igTextWrapped("Scaled residual %.3g    Reciprocal condition %.3g",
                    r[XPPE_HC_RESIDUAL], r[XPPE_HC_RCOND]);
      if (isfinite(r[XPPE_HC_COMPANION]))
        igTextWrapped("Closest other growth magnitude %.4g", r[XPPE_HC_COMPANION]);
      for (int j = 0; j < a->nvars; ++j)
        igTextWrapped("%s %.12g", a->vars[j], r[XPPE_HC_POINT+j]);
      TextWrapped("Local linear evidence only. Check nonlinear criticality separately.");
      igTreePop();
    }
  }
}

static void selected_actions(App *a) {
  AutoUI *u = &a->au;
  const char *labels[8], *keys[8];
  int i, n;
  const xppe_auto_point_info *p;
  if (u->selected < 0 || u->selected >= u->count) return;
  p = &u->info[u->selected];
  igSeparatorText("Selected row");
  const AutoDiagnostic *row = &u->diagnostics[u->selected];
  if (row->has_floquet) {
    if (row->floquet_flags)
      TextWrapped(row->can_prepare
                  ? "Phase estimate unresolved. Independent checks support a new integration."
                  : "Floquet stability unresolved. Check the spectrum before using this sign.");
    if (igTreeNode_Str("Floquet evidence")) {
      char report[960];
      app_auto_floquet_report(a, u->selected, report, sizeof report);
      igTextWrapped("%s", report);
      igTreePop();
    }
  }
  if (a->npars > a->eng->api.xppe_auto_parameter_count() && igTreeNode_Str("Fixed parameters")) {
    AutoFixed *fixed;
    int count = app_auto_fixed(a, u->selected, &fixed);
    if (count < 0) TextWrapped("This diagram does not record values outside AUTO's eight slots.");
    for (int j = 0; j < count; ++j) {
      int k = fixed[j].parameter;
      igText("%s = %.17g", a->pars[k], fixed[j].value);
      if (a->par[k].value != fixed[j].value)
        igTextWrapped("Current value %.17g. Restore the saved value before continuing.", a->par[k].value);
    }
    free(fixed);
    igTreePop();
  }
  if (p->two_parameter && !u->diagnostics[u->selected].two_axes)
    TextWrapped("AUTO used an internal second coordinate at this row. Only the model parameter is shown.");
  if (!p->label) {
    igText("Row %d    Branch %d", u->selected + 1, p->branch);
    igText("Stability: %s", u->diagnostics[u->selected].stability);
    TextWrapped("This row has no restart data. Choose a numbered point to continue.");
    return;
  }
  igText("%s #%d", p->type_name[0] ? p->type_name : "point", p->label);
  igSameLine(0, -1);
  igTextDisabled("%s", describe(p));
  DocButton(a, "auto from");
  igText("%s = %.8g", a->eng->api.xppe_auto_parameter_name(p->par1_slot), p->par1);
  igText("Branch %d    Stability: %s", p->branch, row->stability);
  if (row->stop[0]) igText("Stop: %s", row->stop);
  if (!strcmp(p->type_name, "MX")) {
    TextWrapped("The corrector failed. This marker is not a new converged solution. "
                "Select an earlier label and reduce the step size.");
    return;
  }
  if (p->two_parameter) {
    const char *second = a->eng->api.xppe_auto_parameter_name(p->par2_slot);
    if (second) igText("%s = %.8g", second, p->par2);
  }
  if (p->periodic) igText("Period = %.8g", p->period);
  else if ((p->two_parameter == XPPE_AUTO_HOPF_CURVE || !strcmp(p->type_name, "HB")) && p->period > 0)
    igText("Linear period = %.8g", p->period);
  n = app_auto_actions(a, u->selected, labels, keys, 8);
  if (!n && p->two_parameter)
    TextWrapped(a->eng->api.xppe_auto_point_restart
                ? "No supported restart at this label. Choose a regular labelled point or an endpoint."
                : "Curve restart requires engine API 35 or later.");
  if (!strcmp(row->restart, "cycle-fold-curve") && p->period > 0)
    igText("Fold period = %.8g", p->period);
  for (i = 0; i < n; i++) {
    igPushID_Int(i);
    if (ButtonW(labels[i], -1)) {
      int sel = u->selected;
      igPopID();
      app_auto_continue(a, sel, keys[i]);
      return; /* Continuation rebuilds the point and diagnostic arrays. */
    }
    if (p->two_parameter && igIsItemHovered(0))
      igSetTooltip("Keep the recorded axes. Reverse DS if AUTO retraces the curve.");
    else
      DocHover("auto from");
    igPopID();
  }
  if (!p->periodic && p->label && a->nvars == 2 &&
      ((!p->two_parameter && !strcmp(p->type_name, "HB")) || p->two_parameter == XPPE_AUTO_HOPF_CURVE)) {
    if (ButtonW("Inspect Hopf criticality", -DocWidth())) {
      app_auto_hopf_criticality(a, u->selected);
      a->show_console = true;
    }
    DocButton(a, "auto criticality");
    if (p->two_parameter == XPPE_AUTO_HOPF_CURVE && strcmp(p->type_name, "MX")) {
      if (ButtonW("Estimate double-zero limit", -DocWidth())) {
        app_auto_double_zero(a, u->selected);
        a->show_console = true;
      }
      Tooltip("Use the preceding curve where frequency is falling. "
              "Report a separate candidate and residuals in the command window. "
              "This leaves AUTO labels and stopping conditions unchanged.");
      DocButton(a, "auto doublezero");
    }
  }
  if (p->periodic && p->label) {
    if (ButtonW("Show this orbit as the run", -DocWidth())) app_auto_orbit(a, u->selected);
    Tooltip("Make this periodic orbit, one period from AUTO's own solution, "
            "the current run: see it in the phase plane and the time series, "
            "or analyse it (XPPAUT's AUTO > File > Import orbit).");
    DocHover("auto orbit");
    DocButton(a, "auto orbit");
    if (row->can_prepare) {
      if (ButtonW("Prepare for phase analysis", -DocWidth()))
        app_auto_prepare_cycle(a, u->selected, 400);
      Tooltip("Integrate one period on an even grid. The selected branch "
              "parameters and the output step stay active for phase analysis.");
      DocHover("auto prepare");
      DocButton(a, "auto prepare");
    }
  }
}

void ui_auto(App *a) {
  /* Fewer points than on the last frame: the diagram was cleared (Clear
     diagram, auto reset, another model) or replaced by a smaller one.
     Show all of it again; and an empty diagram has nothing to zoom on. */
  static int last_count;
  if (a->au.count < last_count || a->au.count == 0)
    diagram_view[0].zoomed = diagram_view[1].zoomed = false;
  last_count = a->au.count;
  if (!igBegin(WIN_AUTO, &a->show_auto, 0)) {
    igEnd();
    return;
  }
  if (!a->model_ok) {
    igTextDisabled("Open a model to compute its bifurcation diagram.");
    igEnd();
    return;
  }
  float em = igGetFontSize(), w = igGetContentRegionAvail().x;
  if (w < 46 * em || igGetContentRegionAvail().y < 23 * em) {
    if (Button("Settings and points...")) igOpenPopup_Str("AUTO controls", 0);
    igSetNextWindowSizeConstraints(V2(fminf(w, 18*em), 5*em),
                                   V2(fmaxf(w, 22*em), .78f*igGetMainViewport()->WorkSize.y),
                                   NULL, NULL);
    if (igBeginPopup("AUTO controls", 0)) {
      if (Button("Back to plot")) igCloseCurrentPopup();
      crossing_selector(a);
      selected_actions(a);
      controls(a);
      points_table(a);
      igEndPopup();
    }
  } else {
    if (igBeginChild_Str("autoside", V2(18.5f * em, 0), ImGuiChildFlags_ResizeX, 0)) {
      crossing_selector(a);
      selected_actions(a);
      controls(a);
      points_table(a);
    }
    igEndChild();
    igSameLine(0, -1);
  }
  if (igBeginChild_Str("autoplot", V2(0, 0), 0, 0)) {
    if (igBeginTabBar("autotabs", 0)) {
      int focus = a->au.focus_plane;
      a->au.focus_plane = 0;
      if (igBeginTabItem("One parameter", NULL, focus == 1 ? ImGuiTabItemFlags_SetSelected : 0)) {
        diagram_plot(a, false);
        igEndTabItem();
      }
      if (igBeginTabItem("Two parameters", NULL, focus == 2 ? ImGuiTabItemFlags_SetSelected : 0)) {
        diagram_plot(a, true);
        igEndTabItem();
      }
      igEndTabBar();
    }
  }
  igEndChild();
  igEnd();
}
