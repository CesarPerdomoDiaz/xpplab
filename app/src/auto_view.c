/* Coordinates for viewing AUTO records. No selection writes to the model
   or changes the parameters that the next AUTO command will vary. */
#include "app.h"
#include "export.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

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
  for (int i = 0; i < u->count; ++i) {
    if (!app_auto_follows(u, i)) ++u->traversals;
    u->diagnostics[i].traversal = u->traversals;
    u->view_row[u->info[i].two_parameter != 0] = i + 1;
  }
}

bool app_auto_visible(const AutoUI *u, int i, bool two) {
  int representative = u->view_row[two] - 1;
  if (i < 0 || i >= u->count || representative < 0 || representative >= u->count) return false;
  const xppe_auto_point_info *p = &u->info[i], *v = &u->info[representative];
  return (p->two_parameter != 0) == two && p->par1_slot == v->par1_slot &&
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

void app_auto_view(App *a, int i, bool isolate) {
  AutoUI *u = &a->au;
  if (i < 0 || i >= u->count) {
    app_log(a, "error: choose a diagram row from 1 to %d.", u->count);
    return;
  }
  const xppe_auto_point_info *p = &u->info[i];
  const AutoDiagnostic *d = &u->diagnostics[i];
  bool two = p->two_parameter != 0;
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
  if (p->label) app_log(a, "  %s #%d", p->type_name[0] ? p->type_name : "Point", p->label);
  if (p->periodic) app_log(a, "  Period=%.17g", p->period);
  if (*d->stop) app_log(a, "  Stop: %s", d->stop);
  if (echo_begin(a)) {
    char source[512];
    app_auto_view_source(a, two, source, sizeof source);
    echo_line(a, "auto_point = m.auto.diagram[%d]", i);
    echo_line(a, "auto_view = %s", source);
  }
  echo_end(a);
}
