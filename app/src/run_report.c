/* The desktop panel and its command show the same engine-owned snapshot. */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "app.h"

/* Read a scalar from the engine's compact flat run snapshot. Values are
   captured with the trajectory and survive later edits to the model. In
   strings the engine escapes quotes, backslashes and individual bytes. */
void app_snapshot_value(const char *json, const char *key, char *out, size_t size) {
  char field[64];
  snprintf(field, sizeof field, "\"%s\":", key);
  const char *p = strstr(json, field);
  if (!p) { snprintf(out, size, "Unavailable"); return; }
  p += strlen(field);
  if (*p != '"') {
    size_t n = strcspn(p, ",}");
    if (n == 4 && !strncmp(p, "null", n)) { snprintf(out, size, "None"); return; }
    char *end;
    double v = strtod(p, &end);
    if (end == p + n) snprintf(out, size, "%.9g", v);
    else snprintf(out, size, "%.*s", (int)n, p);
    return;
  }
  p++;
  size_t used = 0;
  while (*p && *p != '"' && used + 1 < size) {
    if (*p == '\\' && p[1]) {
      p++;
      if (*p == 'u' && strlen(p) >= 5) {
        char hex[5] = {p[1], p[2], p[3], p[4], 0};
        out[used++] = (char)strtoul(hex, NULL, 16);
        p += 5;
        continue;
      }
    }
    out[used++] = *p++;
  }
  out[used] = '\0';
}

static void append(char *report, size_t size, const char *format, ...) {
  size_t used = strlen(report);
  va_list args;
  va_start(args, format);
  vsnprintf(report + used, size - used, format, args);
  va_end(args);
}

static void field(char *report, size_t size, const char *snap, const char *key, const char *label) {
  char value[96];
  app_snapshot_value(snap, key, value, sizeof value);
  append(report, size, "%s: %s\n", label, value);
}

void app_run_report(const Trajectory *t, char *out, size_t size) {
  const char *snap = t->diagnostics;
  if (!size) return;
  if (!snap) {
    snprintf(out, size, "This table has no ordinary-run snapshot.");
    return;
  }
  char status[32], message[768], coord[32], control[32], method[32];
  app_snapshot_value(snap, "status", status, sizeof status);
  app_snapshot_value(snap, "message", message, sizeof message);
  app_snapshot_value(snap, "output_coordinate", coord, sizeof coord);
  app_snapshot_value(snap, "error_control", control, sizeof control);
  app_snapshot_value(snap, "method", method, sizeof method);
  snprintf(out, size, "Termination: %s\n", status);
  if (!strcmp(status, "event")) field(out, size, snap, "event", "Model event");
  if (strcmp(message, "None")) append(out, size, "%s\n", message);
  bool iterates = !strcmp(method, "discrete");
  field(out, size, snap, "start_time", iterates ? "Starting iteration" : "Starting time");
  field(out, size, snap, "requested_end_time", iterates ? "Requested final iteration" : "Requested end");
  field(out, size, snap, "solver_time", iterates ? "Solver stopping iteration" : "Solver stopping time");
  field(out, size, snap, "samples", "Stored samples");
  field(out, size, snap, "last_sample_time",
        iterates ? "Last stored sample (iteration coordinate)" : "Last stored sample time");
  if (!strcmp(coord, "return_interval") && t->nrows && t->ncols && t->cols && t->cols[0])
    append(out, size, "Last stored return interval%s: %.9g\n",
           iterates ? " (iterations)" : "", t->cols[0][t->nrows - 1]);
  append(out, size, "\nMethod: %s\n", method);
  field(out, size, snap, "backend", "Backend");
  field(out, size, snap, "dt", "Configured step (DT)");
  field(out, size, snap, "nout", "Store every N steps (NOUT)");
  field(out, size, snap, "trans", "Transient (TRANS)");
  if (!strcmp(method, "cvode") && strstr(snap, "\"cvode_tolerance_mode\":")) {
    field(out, size, snap, "cvode_tolerance_mode", "CVODE tolerance routing");
    field(out, size, snap, "toler", "Configured TOL");
    field(out, size, snap, "atoler", "Configured ATOL");
    field(out, size, snap, "effective_rtol", "Effective relative tolerance");
    field(out, size, snap, "effective_atol", "Effective absolute tolerance");
  } else if (!strcmp(method, "cvode")) {
    field(out, size, snap, "toler", "Configured TOL");
    field(out, size, snap, "atoler", "Configured ATOL");
    append(out, size, "CVODE tolerance routing: unreported by this engine.\n");
  } else if (!strcmp(control, "toler_atoler")) {
    field(out, size, snap, "toler", "Relative tolerance (TOLER)");
    field(out, size, snap, "atoler", "Absolute tolerance (ATOLER)");
  } else if (!strcmp(control, "toler")) {
    field(out, size, snap, "toler", "Solver tolerance (TOLER)");
  } else if (!strcmp(control, "none")) {
    append(out, size, "Adaptive step error control: unused by this method.\n");
  }
}
