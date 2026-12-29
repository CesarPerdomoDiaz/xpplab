/* Coordinates for viewing AUTO records. No selection writes to the model
   or changes the parameters that the next AUTO command will vary. */
#include "app.h"
#include "export.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Multiple runs may share the same slots while holding different
   model parameters fixed. Read on demand without grabbing the point. */
int app_auto_fixed(const App *a, int i, AutoFixed **out) {
  const xpp_engine_api *x = &a->eng->api;
  int slots = x->xppe_auto_parameter_count();
  *out = NULL;
  if (slots >= a->npars) return 0;
  if (!x->xppe_auto_point_restart || slots < 0 || i < 0 || i >= a->au.count) return -1;
  double *all = malloc((size_t)a->npars * sizeof *all);
  if (!all) return -1;
  if (x->xppe_auto_point_data(i, XPPE_AUTO_MODEL_PARAMS, all, a->npars) != a->npars) {
    free(all);
    return -1;
  }
  AutoFixed *values = malloc((size_t)a->npars * sizeof *values);
  if (!values) {
    free(all);
    return -1;
  }
  int n = 0;
  for (int j = 0; j < a->npars; ++j) {
    int k = 0;
    for (; k < slots; ++k) {
      const char *name = x->xppe_auto_parameter_name(k);
      if (name && !strcmp(name, a->pars[j])) break;
    }
    if (k == slots) values[n++] = (AutoFixed){j, all[j]};
  }
  free(all);
  *out = values;
  return n;
}

bool app_auto_follows(const AutoUI *u, int i) {
  if (i <= 0 || i >= u->count) return false;
  const xppe_auto_point_info *p = &u->info[i], *q = p - 1;
  return p->branch == q->branch && p->periodic == q->periodic &&
         p->two_parameter == q->two_parameter && p->par1_slot == q->par1_slot &&
         (!p->two_parameter || p->par2_slot == q->par2_slot) &&
         !u->diagnostics[i - 1].stop[0] &&
         llabs(p->point) == llabs(q->point) + 1;
}

void app_auto_index_views(AutoUI *u) {
  u->view_row[0] = u->view_row[1] = 0;
  u->only[0] = u->only[1] = 0;
  u->traversals = u->estimate_row = u->focus_plane = 0;
  u->crossings = u->crossing_attempt = u->crossing_row = 0;
  u->crossing_error[0] = 0;
  for (int i = 0; i < u->count; ++i) {
    if (!app_auto_follows(u, i)) ++u->traversals;
    u->diagnostics[i].traversal = u->traversals;
    if (u->diagnostics[i].crossing_first) ++u->crossings;
    u->view_row[u->diagnostics[i].two_axes] = i + 1;
  }
}

bool app_auto_visible(const AutoUI *u, int i, bool two) {
  int representative = u->view_row[two] - 1;
  if (i < 0 || i >= u->count || representative < 0 || representative >= u->count) return false;
  const xppe_auto_point_info *p = &u->info[i], *v = &u->info[representative];
  return u->diagnostics[i].two_axes == two && p->par1_slot == v->par1_slot &&
         (!two || p->par2_slot == v->par2_slot) &&
         (!u->only[two] || u->diagnostics[i].traversal == u->only[two]);
}

/* The form may already describe a future computation. Prefer the
   parameter slots of the rows actually being drawn. */
const char *app_auto_axis(const App *a, bool two, bool vertical) {
  const AutoUI *u = &a->au;
  int i = u->view_row[two] - 1;
  if (i >= 0 && i < u->count) {
    const xppe_auto_point_info *p = &u->info[i];
    const char *name = a->eng->api.xppe_auto_parameter_name(vertical ? p->par2_slot : p->par1_slot);
    if (name) return name;
  }
  int j = vertical ? u->second_par : u->main_par;
  if (j >= 0 && j < a->npars) return a->pars[j];
  return vertical ? "parameter 2" : "parameter";
}

/* Used for both matplotlib exports and copies into a publication figure. */
void app_auto_view_source(const App *a, bool two, char *out, size_t len) {
  const AutoUI *u = &a->au;
  char x[160], y[160];
  if (!u->view_row[two] || u->count == 0) {
    snprintf(out, len, "m.auto.diagram");
  } else if (u->only[two]) {
    snprintf(out, len, "m.auto.diagram.traversals()[%d]", u->only[two] - 1);
  } else {
    snprintf(out, len, "m.auto.diagram.planes()[%s, %s]",
             echo_str(app_auto_axis(a, two, false), x, sizeof x),
             two ? echo_str(app_auto_axis(a, true, true), y, sizeof y) : "None");
  }
}

void app_auto_list_views(App *a) {
  AutoUI *u = &a->au;
  if (!u->count) {
    app_log(a, "error: no AUTO diagram. Use auto steady or auto load first.");
    return;
  }
  app_log(a, "AUTO: %d rows in %d traversals. Use auto view ROW [only].", u->count, u->traversals);
  for (int i = 0; i < u->count;) {
    int first = i;
    const xppe_auto_point_info *p = &u->info[i];
    int unknown = 0;
    do {
      if (app_auto_stability(u, i) < 0) ++unknown;
      ++i;
    } while (i < u->count && u->diagnostics[i].traversal == u->diagnostics[first].traversal);
    const char *name = a->eng->api.xppe_auto_parameter_name(p->par1_slot);
    const char *second = p->two_parameter ? a->eng->api.xppe_auto_parameter_name(p->par2_slot) : NULL;
    const char *stop = u->diagnostics[i - 1].stop;
    app_log(a, "  Traversal %d, rows %d-%d, branch %d, %s%s%s: %.10g to %.10g. "
               "%d unclassified. Stop: %s.",
            u->diagnostics[first].traversal, first + 1, i, p->branch,
            name ? name : "?", second ? " and " : "", second ? second : "",
            p->par1, u->info[i - 1].par1, unknown, *stop ? stop : "unknown");
  }
  if (echo_begin(a)) echo_line(a, "traversals = m.auto.diagram.traversals()");
  echo_end(a);
}

/* Ask for full numerical fields only on the inspected row. The compact
   status on each row is enough to draw the diagram. */
void app_auto_floquet_report(const App *a, int i, char *out, size_t capacity) {
  const xpp_engine_api *x = &a->eng->api;
  const AutoDiagnostic *d = &a->au.diagnostics[i];
  const xppe_auto_point_info *p = &a->au.info[i];
  static const char *reasons[] = {
    "requires a smooth autonomous cycle", "missing spectrum", "phase error",
    "near unit circle", "sign disagreement", "critical point", "no resolved excursion",
    "no independent variational check", "variational check unresolved"
  };
  if (!capacity) return;
  out[0] = '\0';
  if (!d->has_floquet) return;
  double f[XPPE_FL_COUNT], v[XPPE_VAR_COUNT];
  if (x->xppe_auto_point_data(i, XPPE_AUTO_FLOQUET, f, XPPE_FL_COUNT) != XPPE_FL_COUNT) return;
  size_t used = (size_t)snprintf(out, capacity, "Raw AUTO flag %s. Floquet mask %d.",
                               p->stable ? "stable" : "unstable", d->floquet_flags);
  for (int j = 0; j < (int)(sizeof reasons / sizeof *reasons) && used < capacity; ++j)
    if (d->floquet_flags & (1 << j))
      used += (size_t)snprintf(out+used, capacity-used, " %s.", reasons[j]);
  if (used < capacity && isfinite(f[XPPE_FL_GAP]))
    used += (size_t)snprintf(out+used, capacity-used,
        "\nPhase error %.6g. Gap %.6g, band %.6g. Transverse radius %.8g, outside %d.",
        f[XPPE_FL_PHASE_ERROR], f[XPPE_FL_GAP], f[XPPE_FL_BAND],
        f[XPPE_FL_RADIUS], (int)f[XPPE_FL_OUTSIDE]);
  if (used < capacity &&
      x->xppe_auto_point_data(i, XPPE_AUTO_VARIATIONAL, v, XPPE_VAR_COUNT) == XPPE_VAR_COUNT)
    used += (size_t)snprintf(out+used, capacity-used,
        "\nIndependent returns. Mode error %.6g, repeat %.6g, knot error %.6g."
        "\nNormalized gap %.6g, band %.6g. Radius %.8g, outside %d.",
        v[XPPE_VAR_DIFFERENCE], v[XPPE_VAR_REPEAT], v[XPPE_VAR_CLOSURE],
        v[XPPE_VAR_CLEARANCE], v[XPPE_VAR_BAND], v[XPPE_VAR_RADIUS], (int)v[XPPE_VAR_OUTSIDE]);
  if (used < capacity && d->floquet_flags)
    snprintf(out+used, capacity-used, "\n%s", d->can_prepare
       ? "Independent checks support a new integration for phase analysis."
       : "Refine the mesh and compare individual multipliers before using this sign.");
}

void app_auto_view(App *a, int i, bool isolate) {
  AutoUI *u = &a->au;
  if (i < 0 || i >= u->count) {
    app_log(a, "error: choose a diagram row from 1 to %d.", u->count);
    return;
  }
  const xppe_auto_point_info *p = &u->info[i];
  const AutoDiagnostic *d = &u->diagnostics[i];
  bool two = d->two_axes;
  if (!app_auto_visible(u, i, two) || isolate != (u->only[two] != 0)) {
    ++a->fit_serial;
    g_figures[two ? FIG_AUTO2 : FIG_AUTO].valid = false;
  }
  u->view_row[two] = i + 1;
  u->only[two] = isolate ? d->traversal : 0;
  u->selected = i;
  app_log(a, "AUTO row %d, traversal %d%s, branch %d, point %d: %s=%.17g, stability %s.",
          i + 1, d->traversal, isolate ? " only" : "", p->branch, p->point,
          app_auto_axis(a, two, false), p->par1, d->stability);
  if (two) app_log(a, "  %s=%.17g", app_auto_axis(a, true, true), p->par2);
  else if (p->two_parameter) app_log(a, "  Second coordinate is internal to AUTO.");
  AutoFixed *fixed;
  int count = app_auto_fixed(a, i, &fixed);
  if (count < 0) app_log(a, "  Fixed parameters are unknown for this diagram.");
  for (int j = 0; j < count; ++j) {
    int k = fixed[j].parameter;
    app_log(a, "  Fixed %s=%.17g%s", a->pars[k], fixed[j].value,
            fixed[j].value == a->par[k].value ? "" : " (restore before continuing)");
  }
  free(fixed);
  if (p->label) app_log(a, "  %s #%d", p->type_name[0] ? p->type_name : "Point", p->label);
  if (p->periodic) app_log(a, "  Period=%.17g", p->period);
  if (d->crossing_first)
    app_log(a, "  Oscillatory pair changes sign over rows %d-%d. Use auto crossing %d to check.",
            d->crossing_first, i + 1, i + 1);
  if (d->has_floquet) {
    char report[960];
    app_auto_floquet_report(a, i, report, sizeof report);
    app_log(a, "  %s", report);
  }
  if (*d->stop) app_log(a, "  Stop: %s", d->stop);
  if (echo_begin(a)) {
    char source[512];
    app_auto_view_source(a, two, source, sizeof source);
    echo_line(a, "auto_point = m.auto.diagram[%d]", i);
    if (d->has_floquet) echo_line(a, "floquet = auto_point.floquet");
    if (d->crossing_first) echo_line(a, "bracket = auto_point.hopf_bracket");
    echo_line(a, "auto_view = %s", source);
  }
  echo_end(a);
}

/* A row identifies the second end even without an AUTO restart label. */
void app_auto_list_crossings(App *a) {
  const AutoUI *u = &a->au;
  if (!a->model_ok) return;
  if (a->eng->api.xppe_api_version() < 37) {
    app_log(a, "error: oscillatory crossing checks need engine API 37.");
    return;
  }
  app_log(a, "Oscillatory crossing intervals: %d. Use auto crossing ROW at an ending row.", u->crossings);
  for (int i = 0; i < u->count; ++i) {
    const AutoDiagnostic *d = &u->diagnostics[i];
    if (!d->crossing_first) continue;
    const xppe_auto_point_info *p = &u->info[i];
    char label[48] = "no HB label";
    if (d->crossing_label) snprintf(label, sizeof label, "HB #%d", d->crossing_label);
    app_log(a, "  Rows %d-%d: %s %.12g to %.12g, changing pairs %d, %s.",
            d->crossing_first, i+1, a->eng->api.xppe_auto_parameter_name(p->par1_slot),
            u->info[d->crossing_first-1].par1, p->par1, d->crossing_pairs, label);
  }
  app_log(a, "  Measured intervals only. Further crossings can lie between samples.");
  if (echo_begin(a)) echo_line(a, "brackets = m.auto.diagram.hopf_brackets()");
  echo_end(a);
}

bool app_auto_crossing(App *a, int i) {
  AutoUI *u = &a->au;
  if (!a->model_ok || i < 0 || i >= u->count) return false;
  xpp_engine_api *x = &a->eng->api;
  if (x->xppe_api_version() < 37) {
    app_log(a, "error: oscillatory crossing checks need engine API 37.");
    return false;
  }
  if (!u->diagnostics[i].crossing_first || a->nvars > XPPE_HC_MAX_STATES) {
    app_log(a, "error: no oscillatory crossing interval ends at row %d. Use auto crossing to list them.", i+1);
    return false;
  }
  app_auto_view(a, i, u->only[0] != 0);
  u->focus_plane = 1;
  u->crossing_attempt = i+1;
  u->crossing_row = 0;
  u->crossing_error[0] = 0;
  ++a->fit_serial;
  g_figures[FIG_AUTO].valid = false;
  a->show_auto = true;
  snprintf(a->focus, sizeof a->focus, "auto");
  double *r = u->crossing;
  int n = XPPE_HC_POINT + a->nvars;
  int count = x->xppe_auto_point_data(i, XPPE_AUTO_HB_CHECK, r, n);
  if (count != n) {
    snprintf(u->crossing_error, sizeof u->crossing_error, "%s",
             count < 0 ? x->xppe_error() : "Incomplete crossing evidence");
    app_log(a, "error: %s", u->crossing_error);
    app_status(a, "Crossing unresolved. Inspect the selected rows and try smaller continuation steps.");
    return false;
  }
  u->crossing_row = i+1;
  const char *name = app_auto_axis(a, false, false);
  app_log(a, "Linear crossing at %s=%.17g, angular frequency=%.12g, rate=%.3g, spectral band=%.3g.",
          name, r[XPPE_HC_PARAMETER], r[XPPE_HC_FREQUENCY], r[XPPE_HC_RATE], r[XPPE_HC_BAND]);
  app_log(a, "  Rate slope=%.12g at spacing %.5g, coarser slope=%.12g, local tangent=%.12g.",
          r[XPPE_HC_SLOPE], r[XPPE_HC_SPACING], r[XPPE_HC_COARSE], r[XPPE_HC_LOCAL]);
  app_log(a, "  Parameter scale=%.5g, scaled residual=%.3g, reciprocal condition=%.3g, %.0f solves, %.0f spacings.",
          r[XPPE_HC_SCALE], r[XPPE_HC_RESIDUAL], r[XPPE_HC_RCOND], r[XPPE_HC_EVALUATIONS], r[XPPE_HC_SCALES]);
  if (isfinite(r[XPPE_HC_COMPANION]))
    app_log(a, "  Other modes: %.0f unstable, closest real part in magnitude %.12g.",
            r[XPPE_HC_UNSTABLE_OTHERS], r[XPPE_HC_COMPANION]);
  for (int j = 0; j < a->nvars; ++j)
    app_log(a, "  %s=%.17g", a->vars[j], r[XPPE_HC_POINT+j]);
  app_log(a, "  Local linear check only. Verify nonlinear criticality separately. AUTO labels are unchanged.");
  app_status(a, "Linear crossing near %s=%.9g. See the command window for the checks.", name, r[XPPE_HC_PARAMETER]);
  if (echo_begin(a)) echo_line(a, "crossing = m.auto.refine_hopf(m.auto.diagram[%d])", i);
  echo_end(a);
  return true;
}

/* The diamond is a diagnostic overlay. Never add it to the branch CSV. */
bool app_crossing_marker(const App *a, double *x, double *y, char *source, size_t capacity) {
  const AutoUI *u = &a->au;
  if (!app_auto_visible(u, u->crossing_row-1, false)) return false;
  *x = u->crossing[XPPE_HC_PARAMETER];
  const double *state = u->crossing + XPPE_HC_POINT;
  if (u->yvar >= 0 && u->yvar < a->nvars) {
    *y = state[u->yvar];
    if (source) {
      char name[160];
      snprintf(source, capacity, "crossing.state[%s]", echo_str(a->vars[u->yvar], name, sizeof name));
    }
  } else {
    *y = 0.;
    for (int j = 0; j < a->nvars; ++j) *y = hypot(*y, state[j]);
    if (source) snprintf(source, capacity, "sum(v*v for v in crossing.state.values())**.5");
  }
  return isfinite(*x) && isfinite(*y);
}
