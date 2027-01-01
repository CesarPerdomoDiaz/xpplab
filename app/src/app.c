/* The application's actions; see app.h. */
#include "file_utf8.h"
#include "app.h"
#include "study.h"
#include "project.h"
#include "rust_experiment.h"
#include "export.h"

#include <ctype.h>
#include <errno.h>
#include <stddef.h>
#include "xppe_auto_rules.h"
#include <float.h>
#include <limits.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <SDL3/SDL.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <direct.h>
#else
#include <unistd.h>
#endif

/* chdir() by a UTF-8 name; true on success. */
static bool change_dir_utf8(const char *dir) {
#ifdef _WIN32
  wchar_t w[2048];
  if (MultiByteToWideChar(CP_UTF8, 0, dir, -1, w, 2048) <= 0) return false;
  return _wchdir(w) == 0;
#else
  return chdir(dir) == 0;
#endif
}

App *g_app;

static const char *method_names[] = {
    "discrete", "euler", "modeuler", "rungekutta", "adams",
    "gear",     "volterra", "backeul", "qualrk", "stiff",
    "cvode",    "5dp",   "83dp",     "2rb",    "ymp"};

/* ---- Logging ----------------------------------------------------------- */

void app_log(App *a, const char *fmt, ...) {
  char buf[4096];
  va_list ap;
  size_t n;
  va_start(ap, fmt);
  vsnprintf(buf, sizeof buf, fmt, ap);
  va_end(ap);
  n = strlen(buf);
  if (a->log_len + n + 2 > a->log_cap) {
    /* Keep the newest half when the log grows too large. */
    if (a->log_len > a->log_cap / 2) {
      size_t drop = a->log_len - a->log_cap / 2;
      memmove(a->log, a->log + drop, a->log_len - drop + 1);
      a->log_len -= drop;
    }
    if (a->log_len + n + 2 > a->log_cap) return;
  }
  memcpy(a->log + a->log_len, buf, n);
  a->log_len += n;
  if (n == 0 || buf[n - 1] != '\n') {
    a->log[a->log_len++] = '\n';
    n++;
  }
  a->log_written += n;
  a->log[a->log_len] = '\0';
  a->log_scroll = true;
}

void app_status(App *a, const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(a->status, sizeof a->status, fmt, ap);
  va_end(ap);
}

/* ---- Small helpers ------------------------------------------------------ */

static char *read_file(const char *path, size_t *len) {
  FILE *f = app_fopen_utf8(path, "rb");
  long n;
  char *buf;
  if (!f) return NULL;
  fseek(f, 0, SEEK_END);
  n = ftell(f);
  fseek(f, 0, SEEK_SET);
  if (n < 0) n = 0;
  buf = malloc((size_t)n + 1);
  if (buf) {
    n = (long)fread(buf, 1, (size_t)n, f);
    buf[n] = '\0';
    if (len) *len = (size_t)n;
  }
  fclose(f);
  return buf;
}

static void set_editor_text(App *a, const char *text) {
  size_t n = strlen(text);
  size_t cap = n + 65536;
  if (cap < 1 << 20) cap = 1 << 20;
  if (cap > a->editor_cap) {
    free(a->editor);
    a->editor = malloc(cap);
    a->editor_cap = cap;
  }
  memcpy(a->editor, text, n + 1);
  a->editor_dirty = false;
  a->editor_has_nul = false;
}

static void dir_of(const char *path, char *out, size_t len) {
  const char *slash = NULL, *p;
  for (p = path; *p; p++)
    if (*p == '/' || *p == '\\') slash = p;
  if (!slash) {
    snprintf(out, len, ".");
    return;
  }
  int n = (int)(slash - path);
  if (!n || (n == 2 && path[1] == ':')) ++n; /* volume root */
  snprintf(out, len, "%.*s", n, path);
}

static const char *base_of(const char *path) {
  const char *b = path, *p;
  for (p = path; *p; p++)
    if (*p == '/' || *p == '\\') b = p + 1;
  return b;
}

static void free_traj(Trajectory *t) {
  int j;
  if (t->cols)
    for (j = 0; j < t->ncols; j++) free(t->cols[j]);
  free(t->cols);
  free(t->names);
  free(t->par);
  free(t->inputs);
  SDL_free(t->diagnostics);
  memset(t, 0, sizeof *t);
}

static void free_found(App *a) {
  FoundEquilibria *f = &a->found;
  free(f->x);
  free(f->re);
  free(f->im);
  free(f->unstable);
  memset(f, 0, sizeof *f);
}

/* The engine's result table as a Trajectory (its columns, by name). */
static bool fetch_table(App *a, Trajectory *t) {
  xpp_engine_api *x = &a->eng->api;
  int rows = x->xppe_result_rows(), ncols = x->xppe_result_count(), j;
  t->nrows = rows;
  t->ncols = ncols;
  t->names = calloc((size_t)ncols + 1, APP_NAME_LEN);
  t->cols = calloc((size_t)ncols + 1, sizeof(double *));
  if (!t->names || !t->cols) return false;
  for (j = 0; j < ncols; j++) {
    snprintf(t->names[j], APP_NAME_LEN, "%s", x->xppe_result_name(j));
    t->cols[j] = malloc(sizeof(double) * (size_t)(rows > 0 ? rows : 1));
    if (!t->cols[j] || x->xppe_result_column(j, t->cols[j], rows) != rows) return false;
  }
  return true;
}

static void free_frozen_nullclines(PhasePlane *p);

static void free_model_cache(App *a) {
  int i;
  project_cancel(a);
  a->project_message[0] = a->project_label[0] = 0;
  free(a->vars);
  free(a->pars);
  free(a->cols);
  free(a->sets);
  free(a->par);
  free(a->ic);
  free(a->plot_col);
  a->vars = a->pars = a->cols = a->sets = NULL;
  a->par = NULL;
  a->ic = NULL;
  a->plot_col = NULL;
  a->nvars = a->npars = a->ncols = a->nsets = 0;
  free_traj(&a->traj);
  app_clear_curves(a);
  app_clear_equilibria(a);
  a->have_traj = false;
  free(a->pp.ncx);
  free(a->pp.ncy);
  a->pp.ncx = a->pp.ncy = NULL;
  a->pp.ncx_n = a->pp.ncy_n = 0;
  free_frozen_nullclines(&a->pp);
  if (a->ks.film.on) { /* a film of the model being closed stops */
    free(a->ks.film.ics);
    a->ks.film.ics = NULL;
    a->ks.film.on = false;
    echo_end(a);
  }
  free(a->au.info);
  free(a->au.diagnostics);
  free(a->au.umax);
  free(a->au.umin);
  a->au.info = NULL;
  a->au.diagnostics = NULL;
  a->au.umax = a->au.umin = NULL;
  a->au.count = 0;
  a->au.selected = -1;
  app_auto_index_views(&a->au);
}

/* ---- Lifecycle ---------------------------------------------------------- */

void app_init(App *a, const char *base_dir, bool ephemeral) {
  memset(a, 0, sizeof *a);
  g_app = a;
  snprintf(a->base_dir, sizeof a->base_dir, "%s", base_dir);
  snprintf(a->engine_path, sizeof a->engine_path, "%s%s", base_dir,
           xpp_instance_library_name());
  snprintf(a->examples_dir, sizeof a->examples_dir, "%sexamples", base_dir);
  a->log_cap = 512 * 1024;
  a->log = malloc(a->log_cap);
  a->log[0] = '\0';
  a->show_browser = a->show_workspace = a->show_editor = a->show_time =
      a->show_phase = a->show_auto = a->show_console = a->show_help = true;
  a->show_data = false;
  a->live = true;
  a->ui_scale = 1.0f;
  a->classic_keys = true;
  a->pp.grid = 100;
  a->pp.click_to_start = true;
  a->ks.ms = 250;
  a->ks.loop = true;
  a->ks.source = FIG_PHASE;
  a->pp.show_equilibria = true;
  a->au.selected = -1;
  a->au.yvar = 0;
  a->echo.console = true;
  a->echo.sweep_mode = -1;
  snprintf(a->help_page, sizeof a->help_page, "welcome");
  app_fig_reset(a);
  app_note_init(a);
  set_editor_text(a, "");
  a->ephemeral = ephemeral;
  /* Until the user picks a theme, follow the system's light or dark mode. */
  if (!ephemeral) a->dark = SDL_GetSystemTheme() == SDL_SYSTEM_THEME_DARK;
  if (!ephemeral) app_load_settings(a);
  app_log(a, "XPP Lab %s - XPPAUT 8.0 engine. Type 'help' for commands.",
          XPPS_VERSION);
  app_status(a, "Open a model (File > Open) or pick an example on the left.");
}

void app_shutdown(App *a) {
  study_close(a);
  if (!a->ephemeral) app_save_settings(a);
  while (a->slider_ranges) {
    SliderRange *next = a->slider_ranges->next;
    free(a->slider_ranges);
    a->slider_ranges = next;
  }
  free_model_cache(a);
  app_kine_clear(a);
  free(a->sw.x);
  free(a->sw.ymax);
  free(a->sw.ymin);
  free(a->sw.x2);
  free_traj(&a->sw.eqt);
  free_found(a);
  app_analysis_free(a);
  app_many_free(a);
  fig_free(&a->fg.fig);
  if (a->eng) xpp_instance_close(a->eng);
  a->eng = NULL;
  app_builder_close(a);
  free(a->editor);
  free(a->editor_disk);
  free(a->log);
  echo_free_inputs(a);
  free(a->echo.text);
  free(a->echo.par);
  free(a->echo.ic);
}

/* ---- Loading ----------------------------------------------------------- */

/* XPPAUT can report only the first offending character in xppe_error.
   Keep the expression and caret from the parser, and look for the actual
   declaration rather than the first occurrence of X in a comment or IC. */
static int compiled_line(const char *text, const char *log) {
  const char *name = strstr(log, "ERROR compiling ");
  if (!name) return 0;
  name += strlen("ERROR compiling ");
  size_t n = strcspn(name, " \t\r\n=");
  if (!n || n >= APP_NAME_LEN) return 0;
  int row = 1, match = 0;
  for (const char *line = text; *line; ++row) {
    const char *end = strchr(line, '\n');
    if (!end) end = line + strlen(line);
    const char *p = line;
    size_t i = 0;
    while (p < end && i < n) {
      if (*p == ' ' || *p == '\t') { p++; continue; }
      if (toupper((unsigned char)*p) != toupper((unsigned char)name[i])) break;
      p++;
      i++;
    }
    while (p < end && (*p == ' ' || *p == '\t')) ++p;
    if (i == n && p < end && *p == '=') {
      if (match) return 0; /* ambiguous */
      match = row;
    }
    line = *end ? end + 1 : end;
  }
  return match;
}

void app_editor_changed(App *a) {
  a->editor_dirty = true;
  a->error_line = 0;
  a->jump_error = false;
  a->load_error[0] = '\0';
}

/* Find the line of the editor that an engine error refers to. */
static int guess_error_line(App *a, const char *log) {
  int declaration = compiled_line(a->editor, log);
  if (declaration) return declaration;
  const char *p = strstr(log, "line ");
  const char *err;
  if (p && isdigit((unsigned char)p[5])) return atoi(p + 5);
  /* "Error in <statement>" or "Illegal syntax" after an echoed statement:
     look for the statement in the editor. */
  err = strstr(log, "Error in ");
  if (err) {
    char stmt[128];
    int k = 0, line = 1;
    const char *q, *e = a->editor;
    err += 9;
    while (*err && *err != '\n' && *err != '=' && *err != ' ' && k < 120)
      stmt[k++] = *err++;
    stmt[k] = '\0';
    if (k > 0)
      for (q = e; *q; q++) {
        if (strncmp(q, stmt, (size_t)k) == 0) return line;
        if (*q == '\n') line++;
      }
  }
  return 0;
}

static void model_diagnostic(App *a, const char *reason, const char *log, bool draft) {
  const char *detail = draft ? strstr(reason, ": ") : NULL;
  const char *formula = NULL, *end = NULL;
  if (!log) log = "";
  for (const char *line = log; *line;) {
    const char *next = strchr(line, '\n');
    if (!next) break;
    const char *caret = next + 1;
    caret += strspn(caret, " \t");
    if (*caret == '^') {
      formula = line;
      end = caret + 1;
    }
    line = next + 1;
  }
  if (detail) reason = detail + 2;
  size_t n = formula ? (size_t)(end - formula) : 0;
  snprintf(a->load_error, sizeof a->load_error, "%.400s%s%.*s",
           reason, n ? "\n" : "", (int)(n < 600 ? n : 600), formula ? formula : "");
  a->error_line = guess_error_line(a, log);
  a->jump_error = a->error_line > 0;
  if (a->error_line)
    app_log(a, "error: %s near line %d: %s", draft ? "draft rejected" : "model error",
            a->error_line, a->load_error);
  else
    app_log(a, "error: %s%s", draft ? "draft rejected: " : "", a->load_error);
}

static void copy_names(xpp_instance *e, int kind, int n,
                       char (*out)[APP_NAME_LEN]) {
  int i;
  for (i = 0; i < n; i++) {
    const char *s = e->api.xppe_name(kind, i);
    snprintf(out[i], APP_NAME_LEN, "%s", s ? s : "?");
  }
}

/* Keep solver and plot settings distinct from names in the model. */
static bool hides_option(App *a, const char *name) {
  return app_find_par(a, name) >= 0 || app_find_var(a, name) >= 0;
}

int app_read_option(App *a, const char *name, double *v) {
  if (!a->eng) return XPPE_ERR_NAME;
  xpp_engine_api *x = &a->eng->api;
  if (x->xppe_get_option) return x->xppe_get_option(name, v);
  if (hides_option(a, name)) return XPPE_ERR_NAME;
  return x->xppe_get(name, v);
}

static double option_value(App *a, const char *name) {
  double v = 0;
  app_read_option(a, name, &v);
  return v;
}

int app_put_option_number(App *a, const char *name, double value) {
  xpp_engine_api *x = &a->eng->api;
  if (!x->xppe_set_option) {
    if (hides_option(a, name)) return XPPE_ERR_NAME;
    return x->xppe_set_number(name, value);
  }
  char buf[64];
  snprintf(buf, sizeof buf, "%.17g", value);
  return x->xppe_set_option(name, buf);
}

static double get_value(App *a, const char *name) {
  double v = 0;
  if (a->eng) a->eng->api.xppe_get(name, &v);
  return v;
}

void app_refresh_values(App *a) {
  int i;
  if (!a->model_ok) return;
  a->pp.nc_dirty = a->pp.field_dirty = true;
  for (i = 0; i < a->npars; i++) a->par[i].value = get_value(a, a->pars[i]);
  for (i = 0; i < a->nvars; i++) a->ic[i] = get_value(a, a->vars[i]);
  a->total = option_value(a, "TOTAL");
  a->dt = option_value(a, "DT");
  a->t0 = option_value(a, "T0");
  a->trans = option_value(a, "TRANS");
  a->bound = option_value(a, "BOUND");
  a->tol = option_value(a, "TOL");
  a->atol = option_value(a, "ATOL");
  a->nout = (int)option_value(a, "NOUT");
  a->meth = (int)option_value(a, "METH");
  a->poimap = (int)option_value(a, "POIMAP");
  a->poivar = (int)option_value(a, "POIVAR");
  a->poisgn = (int)option_value(a, "POISGN");
  a->poistop = (int)option_value(a, "POISTOP");
  a->poipln = option_value(a, "POIPLN");
}

bool app_slider_bounds_valid(double lo, double hi) {
  /* The ImGui double slider requires both endpoints in this interval. */
  return lo >= -DBL_MAX / 2 && hi <= DBL_MAX / 2 && lo < hi;
}

static SliderRange **find_range(App *a, const char *path, const char *name) {
  SliderRange **r = &a->slider_ranges;
  while (*r && (strcmp((*r)->model, path) || SDL_strcasecmp((*r)->name, name)))
    r = &(*r)->next;
  return r;
}

static void apply_slider_range(ParamUI *p, const SliderRange *range) {
  double v = p->value;
  p->custom = range != NULL;
  if (range) {
    p->lo = range->lo;
    p->hi = range->hi;
  } else if (v > 0) {
    p->lo = 0;
    p->hi = 2 * fmin(v, DBL_MAX / 4);
  } else if (v < 0) {
    p->lo = 2 * fmax(v, -DBL_MAX / 4);
    p->hi = 0;
  } else {
    p->lo = -1;
    p->hi = 1;
  }
}

static bool remember_range(App *a, const char *path, const char *name, double lo, double hi) {
  SliderRange **r = find_range(a, path, name);
  if (!*r) {
    *r = calloc(1, sizeof **r);
    if (!*r) return false;
    snprintf((*r)->model, sizeof (*r)->model, "%s", path);
    snprintf((*r)->name, sizeof (*r)->name, "%s", name);
  }
  (*r)->lo = lo;
  (*r)->hi = hi;
  return true;
}

bool app_set_slider_range(App *a, int i, double lo, double hi, bool automatic) {
  SliderRange **r;
  if (!a->model_ok || i < 0 || i >= a->npars) return false;
  r = find_range(a, a->model_path, a->pars[i]);
  if (automatic && *r) {
    SliderRange *old = *r;
    *r = old->next;
    free(old);
  }
  if (!automatic && (!app_slider_bounds_valid(lo, hi) ||
                     !remember_range(a, a->model_path, a->pars[i], lo, hi))) return false;
  apply_slider_range(&a->par[i], automatic ? NULL : *r);
  return true;
}

static void reset_slider_ranges(App *a) {
  int i;
  for (i = 0; i < a->npars; i++)
    apply_slider_range(&a->par[i], *find_range(a, a->model_path, a->pars[i]));
}

/* The command window, engine, form and script must agree on every field. */
typedef struct {
  const char *key;
  size_t offset;
  bool count;
} AutoField;

#define REAL_FIELD(key, field) {#key, offsetof(AutoNumerics, field), false}
#define INT_FIELD(key, field) {#key, offsetof(AutoNumerics, field), true}
static const AutoField auto_fields[] = {
    REAL_FIELD(DS, ds), REAL_FIELD(DSMIN, dsmin), REAL_FIELD(DSMAX, dsmax),
    REAL_FIELD(PARMIN, parmin), REAL_FIELD(PARMAX, parmax),
    REAL_FIELD(NORMMIN, normmin), REAL_FIELD(NORMMAX, normmax),
    INT_FIELD(NMAX, nmax), INT_FIELD(NPR, npr), INT_FIELD(NTST, ntst),
    REAL_FIELD(EPSL, epsl), REAL_FIELD(EPSU, epsu), REAL_FIELD(EPSS, epss),
    INT_FIELD(ITMX, itmx), INT_FIELD(ITNW, itnw), INT_FIELD(NCOL, ncol),
    INT_FIELD(IAD, iad), INT_FIELD(IADS, iads), INT_FIELD(MXBF, mxbf)};
#undef REAL_FIELD
#undef INT_FIELD
#define N_AUTO_FIELDS ((int)(sizeof auto_fields / sizeof auto_fields[0]))

static double auto_field_value(const AutoNumerics *s, const AutoField *f) {
  const void *at = (const unsigned char *)s + f->offset;
  return f->count ? *(const int *)at : *(const double *)at;
}

static void auto_assign(AutoNumerics *s, const AutoField *f, double value) {
  void *at = (unsigned char *)s + f->offset;
  if (f->count)
    *(int *)at = (int)value;
  else
    *(double *)at = value;
}

bool app_auto_configure(App *a, char *settings) {
  AutoNumerics pending = a->au.num;
  char *tok = strtok(settings, " ,;\t");
  if (!tok) {
    app_log(a, "error: expected auto set NAME=VALUE");
    return false;
  }
  for (; tok; tok = strtok(NULL, " ,;\t")) {
    char *end, *eq = strchr(tok, '=');
    int i;
    if (!eq || eq == tok || !eq[1]) {
      app_log(a, "error: expected NAME=VALUE, got %s", tok);
      return false;
    }
    *eq = '\0';
    for (i = 0; i < N_AUTO_FIELDS; i++)
      if (!SDL_strcasecmp(tok, auto_fields[i].key)) break;
    if (i == N_AUTO_FIELDS) {
      app_log(a, "error: unknown AUTO setting %s", tok);
      return false;
    }
    const AutoField *f = &auto_fields[i];
    errno = 0;
    double v = strtod(eq + 1, &end);
    const char *issue = (*end || errno == ERANGE) ? "needs a number in range" :
                        xppe_auto_setting_issue(f->key, v, f->count);
    if (issue) {
      app_log(a, "error: AUTO %s %s", f->key, issue);
      return false;
    }
    auto_assign(&pending, f, v);
  }
  a->au.num = pending;
  return true;
}

static void read_auto_settings(App *a) {
  xpp_engine_api *x = &a->eng->api;
  double v;
  const char *name;
  int i;
  for (i = 0; i < N_AUTO_FIELDS; i++) {
    const AutoField *f = &auto_fields[i];
    if (x->xppe_auto_get(f->key, &v) == XPPE_OK) auto_assign(&a->au.num, f, v);
  }
  a->au.main_par = a->au.second_par = -1;
  name = x->xppe_auto_parameter_name(x->xppe_auto_main_slot(0));
  if (name) a->au.main_par = app_find_par(a, name);
  name = x->xppe_auto_parameter_name(x->xppe_auto_main_slot(1));
  if (name) a->au.second_par = app_find_par(a, name);
  if (a->au.main_par < 0 && a->npars > 0) a->au.main_par = 0;
  if (a->au.second_par < 0 || a->au.second_par == a->au.main_par)
    for (i = 0; i < a->npars; i++)
      if (i != a->au.main_par) {
        a->au.second_par = i;
        break;
      }
}

static void close_model(App *a) {
  free_model_cache(a);
  /* Rendered bounds and labels belong to the model being closed. */
  memset(g_figures, 0, sizeof g_figures);
  if (a->eng) xpp_instance_close(a->eng);
  a->eng = NULL;
  a->model_ok = false;
  a->echo.loaded = false;
  a->load_error[0] = '\0';
  a->error_line = 0;
  a->jump_error = false;
}

static bool populate_model(App *a);

static bool load_engine(App *a) {
  char err[512], dir[1024];
  int rc;
  close_model(a);
  a->eng = xpp_instance_open(a->engine_path, err, sizeof err);
  if (!a->eng) {
    snprintf(a->load_error, sizeof a->load_error, "%s", err);
    app_log(a, "error: %s", err);
    return false;
  }
  /* XPPAUT opens tables and other files relative to the model. */
  dir_of(a->model_path, dir, sizeof dir);
  if (!change_dir_utf8(dir)) app_log(a, "warning: cannot change to %s", dir);
  rc = a->eng->api.xppe_load(base_of(a->model_path), 0, NULL);
  if (rc != XPPE_OK) {
    model_diagnostic(a, a->eng->api.xppe_error(), a->eng->api.xppe_log(), false);
    xpp_instance_close(a->eng);
    a->eng = NULL;
    return false;
  }
  return populate_model(a);
}

/* Both a fresh open and a validated draft adopt a loaded private engine. */
static bool populate_model(App *a) {
  a->model_ok = true;
  a->nvars = a->eng->api.xppe_count(XPPE_VARIABLES);
  a->npars = a->eng->api.xppe_count(XPPE_PARAMETERS);
  a->ncols = a->eng->api.xppe_count(XPPE_COLUMNS);
  a->nsets = a->eng->api.xppe_count(XPPE_SETS);
  a->vars = calloc((size_t)a->nvars + 1, APP_NAME_LEN);
  a->pars = calloc((size_t)a->npars + 1, APP_NAME_LEN);
  a->cols = calloc((size_t)a->ncols + 1, APP_NAME_LEN);
  a->sets = calloc((size_t)a->nsets + 1, APP_NAME_LEN);
  a->par = calloc((size_t)a->npars + 1, sizeof *a->par);
  a->ic = calloc((size_t)a->nvars + 1, sizeof *a->ic);
  a->plot_col = calloc((size_t)a->ncols + 1, sizeof *a->plot_col);
  copy_names(a->eng, XPPE_VARIABLES, a->nvars, a->vars);
  copy_names(a->eng, XPPE_PARAMETERS, a->npars, a->pars);
  copy_names(a->eng, XPPE_COLUMNS, a->ncols, a->cols);
  /* An "only" statement can leave time out of the output: put it back as
     column 0 (the engine serves it as column -1). */
  a->time_missing = a->ncols == 0 || SDL_strcasecmp(a->cols[0], "T") != 0;
  if (a->time_missing) {
    char(*c)[APP_NAME_LEN] = calloc((size_t)a->ncols + 2, APP_NAME_LEN);
    bool *pc = calloc((size_t)a->ncols + 2, sizeof *pc);
    memcpy(c + 1, a->cols, (size_t)a->ncols * APP_NAME_LEN);
    snprintf(c[0], APP_NAME_LEN, "T");
    free(a->cols);
    free(a->plot_col);
    a->cols = c;
    a->plot_col = pc;
    a->ncols++;
  }
  copy_names(a->eng, XPPE_SETS, a->nsets, a->sets);
  /* By default plot the state variables, not the auxiliaries. */
  {
    int j;
    for (j = 1; j < a->ncols; j++) a->plot_col[j] = j <= a->nvars && j <= 6;
  }
  app_refresh_values(a);
  reset_slider_ranges(a);
  a->pp.xvar = 0;
  a->pp.yvar = a->nvars > 1 ? 1 : 0;
  a->pp.nc_dirty = true;
  a->pp.pick_phase = false;
  a->pp.fr_steps = 0; /* the Freeze form starts afresh for this model */
  /* Start the phase plane where the model file says (@ xp, yp, xlo, ...),
     as XPPAUT does. XP and YP count columns from 1; 0 means time. */
  {
    int xp = (int)option_value(a, "XP"), yp = (int)option_value(a, "YP");
    double xlo = option_value(a, "XLO"), xhi = option_value(a, "XHI");
    double ylo = option_value(a, "YLO"), yhi = option_value(a, "YHI");
    if (xp >= 1 && xp <= a->nvars && yp >= 1 && yp <= a->nvars && xp != yp) {
      a->pp.xvar = xp - 1;
      a->pp.yvar = yp - 1;
      if (xlo < xhi && ylo < yhi) {
        a->pp.win_xlo = xlo;
        a->pp.win_xhi = xhi;
        a->pp.win_ylo = ylo;
        a->pp.win_yhi = yhi;
        a->pp.set_window = true;
      }
    }
  }
  a->au.yvar = 0;
  read_auto_settings(a);
  /* Sweep defaults: the first parameter over its slider range. */
  free(a->sw.x);
  free(a->sw.ymax);
  free(a->sw.ymin);
  free(a->sw.x2);
  free_traj(&a->sw.eqt);
  memset(&a->sw, 0, sizeof a->sw);
  a->show_range = false;
  free_found(a);
  if (a->npars > 0) {
    a->sw.from = a->par[0].lo;
    a->sw.to = a->par[0].hi;
  }
  a->sw.steps = 40;
  a->sw.mode = SWEEP_MAXMIN;
  a->sw.transient = 0.5;
  app_analysis_reset(a);
  app_many_reset(a);
  app_notes_reset(a);
  echo_model_loaded(a);
  return true;
}

static bool open_model(App *a, const char *path, bool run, const char *load_line);

bool app_open(App *a, const char *path) { return open_model(a, path, true, NULL); }

bool app_open_quiet(App *a, const char *path, const char *load_line) {
  return open_model(a, path, false, load_line);
}

static bool open_source(App *a, const char *path) {
  size_t len;
  char *text = read_file(path, &len);
  if (!text) {
    app_log(a, "error: cannot read %s", path);
    app_status(a, "Cannot read %s", path);
    return false;
  }
  /* Keep the absolute path: the working directory follows the model. */
  {
#ifdef _WIN32
    if (!app_destination_utf8(path, a->model_path, sizeof a->model_path)) {
      app_log(a, "error: cannot resolve the full model path for %s", path);
      free(text);
      return false;
    }
#else
    char *full = realpath(path, NULL);
    snprintf(a->model_path, sizeof a->model_path, "%s", full ? full : path);
    free(full);
#endif
  }
  snprintf(a->model_name, sizeof a->model_name, "%s", base_of(path));
  set_editor_text(a, text);
  a->editor_has_nul = memchr(text, '\0', len) != NULL;
  free(a->editor_disk);
  a->editor_disk = text;
  app_add_recent(a, a->model_path);
  return true;
}

static bool open_model(App *a, const char *path, bool run, const char *load_line) {
  if (!open_source(a, path)) return false;
  bool outer = echo_begin(a);
  a->echo.load_line = load_line;
  if (!load_engine(a)) {
    a->echo.load_line = NULL;
    app_status(a, "%s has errors - see the editor", a->model_name);
    a->show_editor = true;
    echo_end(a);
    return false;
  }
  a->echo.load_line = NULL;
  app_log(a, "Loaded %s: %d variables, %d parameters.", a->model_name,
          a->nvars, a->npars);
  app_status(a, "Loaded %s", a->model_name);
  snprintf(a->focus, sizeof a->focus, "time");
  if (run && app_run(a) && outer) echo_line(a, "sol = m.run()");
  echo_end(a);
  return true;
}

bool app_open_text(App *a, const char *text, const char *name) {
  char path[1024];
  char *pref = app_pref_dir();
  FILE *f;
  snprintf(path, sizeof path, "%s%s", pref ? pref : "", name);
  SDL_free(pref);
  f = app_fopen_utf8(path, "wb");
  if (!f) {
    app_log(a, "error: cannot write %s", path);
    return false;
  }
  if (!app_finish_write(f, text, strlen(text))) {
    app_log(a, "error: could not finish writing %s", path);
    return false;
  }
  return app_open(a, path);
}

/* ---- Copies of the examples ----------------------------------------------- */

/* The examples come with the app: inside the bundle on macOS, next to the
   program elsewhere. Saving one in place would change the app itself (on
   macOS it breaks the app's signature, and run from the disk image the save
   fails), so an edited example is saved as a copy in Documents/XPP Lab. */

#ifdef _WIN32
#define SEP "\\"
#else
#define SEP "/"
#endif

bool app_is_example(const App *a, const char *path) {
  size_t n;
  bool in;
#ifdef _WIN32
  char dir[2048];
  if (!app_destination_utf8(a->examples_dir, dir, sizeof dir)) return false;
#else
  char *dir = realpath(a->examples_dir, NULL);
  if (!dir) return false;
#endif
  n = strlen(dir);
#if defined(_WIN32) || defined(__APPLE__) /* case-insensitive file systems */
  in = SDL_strncasecmp(path, dir, n) == 0;
#else
  in = strncmp(path, dir, n) == 0;
#endif
  in = in && (path[n] == '/' || path[n] == '\\');
#ifndef _WIN32
  free(dir);
#endif
  return in;
}

/* The folder for the copies, made if need be. XPPLAB_DOCUMENTS, if set,
   stands for Documents (tests/parity.py points it at its own folder). */
static bool copies_dir(char *out, size_t len) {
  const char *docs = SDL_getenv("XPPLAB_DOCUMENTS");
  size_t n;
  if (!docs || !*docs) docs = SDL_GetUserFolder(SDL_FOLDER_DOCUMENTS);
  if (!docs) docs = SDL_GetUserFolder(SDL_FOLDER_HOME);
  if (!docs) return false;
  n = strlen(docs);
  snprintf(out, len, "%s%sXPP Lab", docs,
           n && (docs[n - 1] == '/' || docs[n - 1] == '\\') ? "" : SEP);
  return SDL_CreateDirectory(out);
}

bool app_derived_path(const App *a, const char *suffix, char *out, size_t len) {
  char dir[1024];
  const char *name = base_of(a->model_path), *dot = strrchr(name, '.');
  int stem = dot ? (int)(dot - name) : (int)strlen(name);
  int k = (int)(name - a->model_path);
  if (app_is_example(a, a->model_path)) {
    if (!copies_dir(dir, sizeof dir)) return false;
  } else if (k > 0) {
    snprintf(dir, sizeof dir, "%.*s", k - 1, a->model_path);
  } else {
    snprintf(dir, sizeof dir, ".");
  }
  snprintf(out, len, "%s" SEP "%.*s_%s.ode", dir, stem, name, suffix);
  return true;
}

bool app_example_copy_path(const App *a, char *out, size_t len) {
  char dir[1024];
  const char *name = base_of(a->model_path), *dot = strrchr(name, '.');
  int stem = dot ? (int)(dot - name) : (int)strlen(name), k;
  if (!copies_dir(dir, sizeof dir)) return false;
  /* A name not yet taken: lecar.ode, then lecar 2.ode, lecar 3.ode, ... */
  for (k = 1; k < 1000; k++) {
    if (k == 1)
      snprintf(out, len, "%s" SEP "%s", dir, name);
    else
      snprintf(out, len, "%s" SEP "%.*s %d%s", dir, stem, name, k, dot ? dot : "");
    if (!SDL_GetPathInfo(out, NULL)) return true;
  }
  return false;
}

typedef struct {
  const App *a;
  const char *dest, *name;
  size_t stem;
} Companions;

/* Bring along the files an example reads next to it, unless the folder has
   them already: those named like the model (lorenz.ani, lecar.ode.set) and
   those its text names (pendx.ani in pendx.ode, a compiled library). */
static SDL_EnumerationResult SDLCALL copy_companion(void *ud, const char *dir,
                                                    const char *file) {
  const Companions *c = ud;
  char from[1100], to[1100];
  size_t n = strlen(file);
  if (strcmp(file, c->name) == 0 || (n && file[n - 1] == '~')) /* backups */
    return SDL_ENUM_CONTINUE;
  if (!(strncmp(file, c->name, c->stem) == 0 && file[c->stem] == '.') &&
      !strstr(c->a->editor, file))
    return SDL_ENUM_CONTINUE;
  snprintf(from, sizeof from, "%s%s", dir, file);
  snprintf(to, sizeof to, "%s" SEP "%s", c->dest, file);
  if (!SDL_GetPathInfo(to, NULL)) SDL_CopyFile(from, to);
  return SDL_ENUM_CONTINUE;
}

static void copy_companions(const App *a, const char *copy) {
  char src[1024], dest[1024];
  const char *dot;
  Companions c;
  dir_of(a->model_path, src, sizeof src);
  dir_of(copy, dest, sizeof dest);
  c.a = a;
  c.dest = dest;
  c.name = base_of(a->model_path);
  dot = strrchr(c.name, '.');
  c.stem = dot ? (size_t)(dot - c.name) : strlen(c.name);
  SDL_EnumerateDirectory(src, copy_companion, &c);
}

static bool current_source_path(const App *a, const char *path) {
#if defined(_WIN32) || defined(__APPLE__)
  return SDL_strcasecmp(path, a->model_path) == 0;
#else
  return strcmp(path, a->model_path) == 0;
#endif
}

static bool current_source_changed(const App *a, const char *path) {
  if (!a->editor_disk || !current_source_path(a, path)) return false;
  size_t n = 0;
  char *disk = read_file(path, &n);
  bool changed = !disk || n != strlen(a->editor_disk) || memcmp(disk, a->editor_disk, n);
  free(disk);
  return changed;
}

static bool draft_error(App *a, const char *reason) {
  app_log(a, "error: %s", reason);
  app_status(a, "%s", reason);
  return false;
}

/* On Check, the input lives in a private engine directory, even when the
   open file sits inside the application bundle. On Save it is a sibling of
   the target so it can be renamed in one operation after compilation.
   XPPAUT reads includes and tables relative to the intended model folder. */
typedef enum { CHECK_DRAFT, SAVE_MODEL, COPY_DRAFT } EditorAction;

static bool edit_model(App *a, const char *path, EditorAction action, bool report) {
  bool save = action != CHECK_DRAFT;
  char file[1024], dir[1024], stage[1200], message[1200], err[512];
  if (a->editor_has_nul)
    return draft_error(a, "the source has embedded NUL bytes and cannot be saved from the editor");
  if (!a->editor[0]) return draft_error(a, "the editor is empty. Enter a model first.");
  if (!app_destination_utf8(path, file, sizeof file) || !*base_of(file)) {
    snprintf(message, sizeof message, "cannot write %s. Check the directory and file name.", path);
    return draft_error(a, message);
  }
  if (action == COPY_DRAFT && current_source_path(a, file))
    return draft_error(a, "builder write needs a separate file. Use Save to check and apply this draft.");
  if (save && app_is_example(a, file))
    return draft_error(a, "the installed examples are read-only. Save to your own folder.");
  if (save && !app_regular_target_utf8(file)) {
    snprintf(message, sizeof message, "could not finish writing %s. Select a regular file. "
             "The editor cannot write to a device, directory or symbolic link.", file);
    return draft_error(a, message);
  }
  dir_of(file, dir, sizeof dir);
  char *cwd = SDL_GetCurrentDirectory();
  if (!cwd) return draft_error(a, "cannot determine the current directory");
  xpp_instance *probe = action == COPY_DRAFT ? NULL :
                        xpp_instance_open(a->engine_path, err, sizeof err);
  if (action != COPY_DRAFT && !probe) {
    SDL_free(cwd);
    return draft_error(a, err);
  }
  FILE *fp = NULL;
  /* disc() tests the part after the first dot, including case. */
  const char *ext = strchr(base_of(file), '.');
  if (!ext || (strcmp(ext, ".dif") && strcmp(ext, ".dis"))) ext = ".ode";
  for (int k = 0; k < 32; ++k) {
    int n = snprintf(stage, sizeof stage, "%s" SEP "xpplab_draft_%llx_%d%s",
                     save ? dir : probe->workdir, (unsigned long long)SDL_GetTicksNS(), k, ext);
    if (n <= 0 || (size_t)n >= sizeof stage || (!save && n >= 255)) break;
    if (!SDL_strcasecmp(stage, file)) continue;
    fp = app_stage_utf8(stage);
    if (fp || errno != EEXIST) break;
  }
  if (!fp) {
    snprintf(message, sizeof message, "cannot write %s. Choose a writable model folder.", file);
    xpp_instance_close(probe);
    SDL_free(cwd);
    return draft_error(a, message);
  }
  size_t len = strlen(a->editor);
  bool written = app_finish_write(fp, a->editor, len);
  bool changed_dir = false, ok = false;
  if (!written) {
    draft_error(a, "could not finish writing the draft. The previous file is unchanged.");
    goto done;
  }
  /* A copy may contain unfinished equations. Never load it, mark it as
     the active file or discard the live trajectory. */
  if (action == COPY_DRAFT) {
    if (!app_replace_utf8(stage, file)) {
      snprintf(message, sizeof message, "cannot write %s. Check permissions or choose another name.", file);
      draft_error(a, message);
      goto done;
    }
    SDL_free(cwd);
    return true;
  }
  if (!change_dir_utf8(dir)) {
    draft_error(a, "cannot open the folder for the model's includes and tables");
    goto done;
  }
  changed_dir = true;
  int rc = probe->api.xppe_load(save ? base_of(stage) : stage, 0, NULL);
  const char *log = probe->api.xppe_log();
  const char *missing = log ? strstr(log, "Cant open include file <") : NULL;
  if (rc != XPPE_OK || missing) {
    if (missing)
      snprintf(err, sizeof err, "%.*s", (int)strcspn(missing, "\r\n"), missing);
    model_diagnostic(a, missing ? err : probe->api.xppe_error(), log, true);
    a->show_editor = true;
    snprintf(a->focus, sizeof a->focus, "editor");
    const char *kept = a->model_ok ? "The previous model and results are still active." :
                                     "Correct the draft and check again.";
    app_status(a, "Draft rejected. %s", kept);
    app_log(a, "No model was saved. %s", kept);
    goto done;
  }
  if (!save) {
    a->load_error[0] = '\0';
    a->error_line = 0;
    a->jump_error = false;
    if (report) {
      int nv = probe->api.xppe_count(XPPE_VARIABLES), np = probe->api.xppe_count(XPPE_PARAMETERS);
      app_log(a, "XPPAUT loaded the draft: %d variable%s, %d parameter%s. No simulation or save.",
              nv, nv == 1 ? "" : "s", np, np == 1 ? "" : "s");
      app_status(a, "Draft check passed. Apply to save and run.");
      app_echo_draft_check(a);
    }
    ok = true;
    goto done;
  }
  if (current_source_changed(a, file)) {
    draft_error(a, "the source changed on disk. Save as a new file or reopen the disk version.");
    goto done;
  }
  char *saved = malloc(len + 1);
  if (!saved) {
    draft_error(a, "out of memory saving the model");
    goto done;
  }
  memcpy(saved, a->editor, len + 1);
  if (!app_replace_utf8(stage, file)) {
    free(saved);
    snprintf(message, sizeof message, "cannot write %s. Check permissions or use Save as.", file);
    draft_error(a, message);
    goto done;
  }
  /* Commit the loaded instance, source and caches together. Never discard
     a valid trajectory merely to find out whether the new model parses. */
  bool outer = echo_begin(a);
  close_model(a);
  a->eng = probe;
  free(a->editor_disk);
  a->editor_disk = saved;
  a->editor_dirty = false;
  snprintf(a->model_path, sizeof a->model_path, "%s", file);
  snprintf(a->model_name, sizeof a->model_name, "%s", base_of(file));
  app_add_recent(a, file);
  app_log(a, "Saved %s", file);
  populate_model(a);
  echo_saved_model(a);
  app_log(a, "Reloaded %s.", a->model_name);
  app_status(a, "Reloaded %s", a->model_name);
  if (app_run(a) && outer) echo_line(a, "sol = m.run()");
  echo_end(a);
  SDL_free(cwd);
  return true;

done:
  if (changed_dir && !change_dir_utf8(cwd))
    ok = draft_error(a, "the previous model directory is no longer available");
  if (!SDL_RemovePath(stage) && save)
    app_log(a, "warning: cannot remove temporary draft %s", stage);
  xpp_instance_close(probe);
  SDL_free(cwd);
  return ok;
}

bool app_check_editor(App *a) {
  return edit_model(a, a->model_path[0] ? a->model_path : "untitled.ode", CHECK_DRAFT, true);
}

bool app_save_editor(App *a, const char *path) {
  return edit_model(a, path, SAVE_MODEL, true);
}

bool app_copy_draft(App *a, const char *path) {
  return edit_model(a, path, COPY_DRAFT, false);
}

bool app_apply_editor(App *a) {
  if (!a->model_path[0]) {
    char path[1024];
    char *pref = app_pref_dir();
    snprintf(path, sizeof path, "%suntitled.ode", pref ? pref : "");
    SDL_free(pref);
    return app_save_editor(a, path);
  }
  if (app_is_example(a, a->model_path)) {
    char copy[1024];
    if (!edit_model(a, a->model_path, CHECK_DRAFT, false)) return false;
    if (!app_example_copy_path(a, copy, sizeof copy)) {
      app_log(a, "error: cannot make a folder for your copy in Documents: %s",
              SDL_GetError());
      return false;
    }
    copy_companions(a, copy);
    app_log(a, "note: the examples come with the app and stay as they are; "
               "your version of %s is a copy in %s.", a->model_name, copy);
    return app_save_editor(a, copy);
  }
  return app_save_editor(a, a->model_path);
}

void app_new_model(App *a) {
  static const char *tmpl =
      "# A new model. Edit it, then press Apply (Ctrl+Enter).\n"
      "#\n"
      "# The FitzHugh-Nagumo neuron:\n"
      "#   v is the membrane potential, w a recovery variable.\n"
      "\n"
      "v' = v - v^3/3 - w + I\n"
      "w' = eps*(v + a - b*w)\n"
      "\n"
      "par I=0.5, a=0.7, b=0.8, eps=0.08\n"
      "init v=-1, w=1\n"
      "\n"
      "@ total=200, dt=0.05, xp=v, yp=w\n"
      "@ xlo=-2.5, xhi=2.5, ylo=-1, yhi=2.5\n"
      "done\n";
  app_open_text(a, tmpl, "untitled.ode");
}

const AppModelTemplate app_model_templates[] = {
  {"blank", "Blank model", NULL},
  {"oscillator", "Harmonic oscillator", "classics/oscillator.ode"},
  {"pendulum", "Nonlinear pendulum", "classics/pendulum.ode"},
  {"vanderpol", "Van der Pol oscillator", "classics/vanderpol.ode"},
  {"brusselator", "Brusselator (Hopf bifurcation)", "classics/brusselator.ode"},
  {"logistic-map", "Logistic map (discrete time)", "classics/logistic_map.ode"},
  {"fhn", "FitzHugh-Nagumo model", "fhn.ode"},
  {"lorenz", "Lorenz system", "classics/lorenz.ode"},
  {NULL, NULL, NULL}
};

static bool write_template(const char *dir, const char *name, const char *text, size_t len,
                           char *out, size_t capacity) {
  for (unsigned int n = 1; n != 0; ++n) {
    int wrote = snprintf(out, capacity, "%s" SEP "%s-untitled-%u.ode", dir, name, n);
    if (wrote < 0 || (size_t)wrote >= capacity) return false;
    FILE *file = app_fopen_utf8(out, "wbx");
    if (!file) {
      if (errno == EEXIST) continue;
      return false;
    }
    bool ok = fwrite(text, 1, len, file) == len;
    if (fclose(file) != 0) ok = false;
    if (!ok) SDL_RemovePath(out);
    return ok;
  }
  return false;
}

bool app_new_template(App *a, const char *name) {
  const AppModelTemplate *tmpl = app_model_templates;
  while (tmpl->name && SDL_strcasecmp(tmpl->name, name) != 0) ++tmpl;
  if (!tmpl->name) {
    app_log(a, "error: unknown model template '%s'; type 'doc new' for the template names", name);
    return false;
  }
  if (a->editor_dirty) {
    app_status(a, "Save or revert the current draft before opening a template.");
    app_log(a, "error: the editor has unsaved changes");
    return false;
  }
  char source[1200], dir[1024], path[1024];
  int n = tmpl->example ? snprintf(source, sizeof source, "%s/%s", a->examples_dir, tmpl->example) : 0;
  size_t len;
  char *example = tmpl->example && n >= 0 && (size_t)n < sizeof source ? read_file(source, &len) : NULL;
  if (tmpl->example && !example) {
    app_log(a, "error: cannot read the shipped %s template", tmpl->label);
    return false;
  }
  const char blank[] = "done\n";
  bool saved = copies_dir(dir, sizeof dir) &&
    write_template(dir, tmpl->name, example ? example : blank,
                   example ? len : sizeof blank - 1, path, sizeof path);
  free(example);
  if (!saved) {
    app_log(a, "error: cannot create a new %s draft in Documents/XPP Lab", tmpl->label);
    return false;
  }
  if (tmpl->example) {
    char absolute[2100], quoted[4300], load_line[4400];
    echo_abs_path(source, absolute, sizeof absolute);
    snprintf(load_line, sizeof load_line, "m = xs.load(%s)", echo_str(absolute, quoted, sizeof quoted));
    if (!open_model(a, path, true, load_line)) return false;
  } else {
    if (!open_source(a, path)) return false;
    close_model(a);
    app_analysis_reset(a);
    app_many_reset(a);
    app_notes_reset(a);
    a->needs_run = false;
  }
  a->show_editor = true;
  snprintf(a->focus, sizeof a->focus, "editor");
  app_status(a, "Created %s. Edit the draft and press Apply.", a->model_name);
  return true;
}

/* ---- Values -------------------------------------------------------------- */

int app_find_var(App *a, const char *name) {
  int i;
  for (i = 0; i < a->nvars; i++)
    if (SDL_strcasecmp(a->vars[i], name) == 0) return i;
  return -1;
}

int app_find_par(App *a, const char *name) {
  int i;
  for (i = 0; i < a->npars; i++)
    if (SDL_strcasecmp(a->pars[i], name) == 0) return i;
  return -1;
}

static void after_change(App *a) {
  a->pp.nc_dirty = a->pp.field_dirty = true;
  a->ani.null_dirty = true;
  a->echo.dirty = true;
  if (a->live) a->needs_run = true;
}

bool app_set_param(App *a, int i, double v) {
  if (!a->model_ok || i < 0 || i >= a->npars) return false;
  if (a->eng->api.xppe_set_number(a->pars[i], v) != XPPE_OK) return false;
  a->par[i].value = get_value(a, a->pars[i]);
  if (!a->par[i].custom) {
    a->par[i].lo = fmin(a->par[i].lo, fmax(-DBL_MAX / 2, v));
    a->par[i].hi = fmax(a->par[i].hi, fmin(DBL_MAX / 2, v));
  }
  after_change(a);
  return true;
}

bool app_set_ic(App *a, int i, double v) {
  if (!a->model_ok || i < 0 || i >= a->nvars) return false;
  if (a->eng->api.xppe_set_number(a->vars[i], v) != XPPE_OK) return false;
  a->ic[i] = get_value(a, a->vars[i]);
  after_change(a);
  return true;
}

bool app_set_option(App *a, const char *name, const char *value) {
  if (!a->model_ok) return false;
  return app_set_solver_option(a, name, value, hides_option(a, name));
}

bool app_set_solver_option(App *a, const char *name, const char *value, bool qualified) {
  if (!a->model_ok) return false;
  xpp_engine_api *x = &a->eng->api;
  if (qualified && !x->xppe_set_option) {
    app_log(a, "error: set option requires engine API 36 or newer");
    return false;
  }
  if ((qualified ? x->xppe_set_option(name, value) : x->xppe_set(name, value)) != XPPE_OK) {
    app_log(a, "error: %s", a->eng->api.xppe_error());
    return false;
  }
  /* The options the echo follows are written when they differ; any other
     is written as it was given. */
  if (a->echo.depth == 0 && a->echo.loaded && !echo_tracks_option(name)) {
    char low[64], v[600];
    int k;
    for (k = 0; name[k] && k < 63; k++) low[k] = (char)tolower((unsigned char)name[k]);
    low[k] = '\0';
    echo_line(a, "m.%s(%s=%s)", qualified ? "set_options" : "set", low, echo_str(value, v, sizeof v));
  }
  app_refresh_values(a);
  after_change(a);
  return true;
}

bool app_apply_set(App *a, const char *name) {
  bool outer;
  char s[160];
  if (!a->model_ok) return false;
  outer = echo_begin(a);
  if (a->eng->api.xppe_apply_set(name) != XPPE_OK) {
    app_log(a, "error: %s", a->eng->api.xppe_error());
    echo_end(a);
    return false;
  }
  if (outer) echo_line(a, "m.apply_set(%s)", echo_str(name, s, sizeof s));
  echo_end(a);
  app_refresh_values(a);
  reset_slider_ranges(a);
  after_change(a);
  if (outer) a->echo.dirty = false; /* the set's values are the script's too */
  app_log(a, "Applied set %s.", name);
  return true;
}

/* ---- Integration ------------------------------------------------------- */

void app_clear_curves(App *a) {
  int i;
  for (i = 0; i < a->nfrozen; i++) free_traj(&a->frozen[i]);
  a->nfrozen = 0;
  a->plot_cursor.frozen = 0;
}

void app_freeze(App *a) {
  Trajectory *t;
  if (!a->have_traj || a->traj.nrows == 0) return;
  if (a->nfrozen == APP_MAX_FROZEN) {
    if (a->plot_cursor.frozen > 0) a->plot_cursor.frozen--;
    free_traj(&a->frozen[0]);
    memmove(&a->frozen[0], &a->frozen[1],
            sizeof a->frozen[0] * (APP_MAX_FROZEN - 1));
    a->nfrozen--;
  }
  t = &a->frozen[a->nfrozen++];
  *t = a->traj; /* take ownership of the arrays */
  memset(&a->traj, 0, sizeof a->traj);
  a->have_traj = false;
}

/* The freeze command (XPPAUT's Graphic stuff > Freeze): a copy of the run
   joins the kept curves and the run stays the run, so that ic last,
   continue, export and the analyses still have it. app_freeze() moves it,
   for a run that is about to be replaced. */
bool app_freeze_copy(App *a) {
  return app_keep_curve(a,a->have_traj ? &a->traj : NULL);
}

bool app_keep_curve(App *a, const Trajectory *source) {
  Trajectory c;
  int j, ok = 1;
  if (!source || source->nrows == 0) {
    app_log(a, "There is no run yet.");
    return false;
  }
  c = *source;
  if (source->inputs) {
    size_t bytes = project_input_bytes(a);
    c.inputs = malloc(bytes);
    if (c.inputs) memcpy(c.inputs, source->inputs, bytes);
    else ok = 0;
  }
  c.diagnostics = source->diagnostics ? SDL_strdup(source->diagnostics) : NULL;
  if (source->diagnostics && !c.diagnostics) ok = 0;
  c.names = malloc((size_t)c.ncols * APP_NAME_LEN);
  c.cols = calloc((size_t)c.ncols, sizeof(double *));
  c.par = c.npar > 0 ? malloc(sizeof(double) * (size_t)c.npar) : NULL;
  if (!c.names || !c.cols || (c.npar > 0 && !c.par)) ok = 0;
  for (j = 0; ok && j < c.ncols; j++)
    if ((c.cols[j] = malloc(sizeof(double) * (size_t)c.nrows)) == NULL)
      ok = 0;
    else
      memcpy(c.cols[j], source->cols[j], sizeof(double) * (size_t)c.nrows);
  if (!ok) {
    if (!c.cols) c.ncols = 0;
    free_traj(&c);
    app_log(a, "error: out of memory");
    return false;
  }
  memcpy(c.names, source->names, (size_t)c.ncols * APP_NAME_LEN);
  if (c.npar > 0) memcpy(c.par, source->par, sizeof(double) * (size_t)c.npar);
  if (a->nfrozen == APP_MAX_FROZEN) {
    if (a->plot_cursor.frozen > 0) a->plot_cursor.frozen--;
    free_traj(&a->frozen[0]);
    memmove(&a->frozen[0], &a->frozen[1],
            sizeof a->frozen[0] * (APP_MAX_FROZEN - 1));
    a->nfrozen--;
  }
  a->frozen[a->nfrozen++] = c;
  app_status(a, "Kept the curve: %d on the plots.", a->nfrozen);
  return true;
}

/* Copy the engine's current run into t. */
static void fetch_run(App *a, Trajectory *t) {
  xpp_engine_api *x = &a->eng->api;
  int rows = x->xppe_rows(), j;
  const char *info = x->xppe_run_diagnostics(NULL);
  t->diagnostics = info ? SDL_strdup(info) : NULL;
  double mode = 0, method = 0;
  app_read_option(a, "POIMAP", &mode);
  app_read_option(a, "METH", &method);
  t->discrete = method == 0;
  t->volterra = method == 6;
  t->poincare_mode = (int)mode;
  app_read_option(a, "POIVAR", &t->section_variable);
  app_read_option(a, "POISGN", &t->section_sign);
  app_read_option(a, "POIPLN", &t->section_plane);
  if (info) {
    char field[32];
    app_snapshot_value(info, "poincare_mode", field, sizeof field);
    if (field[0] >= '0' && field[0] <= '3') t->poincare_mode = atoi(field);
    app_snapshot_value(info, "history_required", field, sizeof field);
    t->history_required = !strcmp(field, "true");
  }
  t->nrows = rows;
  t->ncols = a->ncols;
  t->names = calloc((size_t)a->ncols, APP_NAME_LEN);
  t->cols = calloc((size_t)a->ncols, sizeof(double *));
  for (j = 0; j < a->ncols; j++) {
    snprintf(t->names[j], APP_NAME_LEN, "%s", a->cols[j]);
    t->cols[j] = malloc(sizeof(double) * (size_t)(rows > 0 ? rows : 1));
    x->xppe_column(a->time_missing ? j - 1 : j, t->cols[j], rows);
  }
  t->par = calloc((size_t)(a->npars > 0 ? a->npars : 1), sizeof(double));
  t->npar = a->npars;
  for (j = 0; t->par && j < a->npars; j++) x->xppe_get(a->pars[j], &t->par[j]);
}

void app_fetch_current(App *a) {
  free_traj(&a->traj);
  fetch_run(a, &a->traj);
  snprintf(a->traj.label, sizeof a->traj.label, "run %d", a->nfrozen + 1);
  a->have_traj = a->traj.nrows > 0;
}

void app_free_trajectory(Trajectory *t) { free_traj(t); }

void app_fetch_run(App *a, Trajectory *t) {
  free_traj(t);
  fetch_run(a, t);
}

/* After a call that returned XPPE_ERR_FATAL: XPPAUT's code ended the
   program (exit()), and the engine refuses all further work. Rather than
   leave every button failing, open the model again in a fresh engine with
   the parameters, initial values and AUTO settings it had. The bifurcation
   diagram starts afresh. */
static void recover_engine(App *a, const char *what) {
  int np = a->npars, nv = a->nvars, i;
  double *par = malloc(sizeof(double) * (size_t)(np + 1));
  double *ic = malloc(sizeof(double) * (size_t)(nv + 1));
  AutoUI keep = a->au; /* its settings; its point arrays are rebuilt */
  if (!par || !ic) {
    free(par);
    free(ic);
    return;
  }
  memcpy(par, a->par, sizeof(double) * (size_t)np);
  memcpy(ic, a->ic, sizeof(double) * (size_t)nv);
  app_log(a, "%s: XPPAUT's code stopped the engine. Reopening %s with your "
             "values ...", what, a->model_name);
  if (load_engine(a) && a->npars == np && a->nvars == nv) {
    for (i = 0; i < np; i++) a->eng->api.xppe_set_number(a->pars[i], par[i]);
    for (i = 0; i < nv; i++) a->eng->api.xppe_set_number(a->vars[i], ic[i]);
    a->au.yvar = keep.yvar;
    a->au.main_par = keep.main_par;
    a->au.second_par = keep.second_par;
    a->au.num = keep.num;
    app_auto_refresh(a);
    app_refresh_values(a);
    echo_values(a); /* the session reopens the model too, then sets them */
    app_log(a, "Reopened %s with your parameters, initial values and AUTO "
               "settings; the bifurcation diagram starts afresh.", a->model_name);
  }
  free(par);
  free(ic);
}

static bool run(App *a) {
  int rows, rc;
  char failure[256] = "";
  xpp_engine_api *x;
  a->needs_run = false;
  if (!a->model_ok) return false;
  x = &a->eng->api;
  double *inputs = project_capture(a);
  rc = x->xppe_run();
  if (rc == XPPE_ERR_BOUND || rc == XPPE_ERR_NUMERIC) {
    snprintf(failure, sizeof failure, "%s", x->xppe_error());
  } else if (rc != XPPE_OK) {
    free(inputs);
    app_log(a, "error: %s", x->xppe_error());
    app_status(a, "Integration failed: %s", x->xppe_error());
    if (rc == XPPE_ERR_FATAL) recover_engine(a, "Run");
    return false;
  }
  if (a->keep_curves && a->have_traj)
    app_freeze(a);
  else
    free_traj(&a->traj);
  fetch_run(a, &a->traj);
  if (rc == XPPE_OK) a->traj.inputs = inputs;
  else free(inputs);
  rows = a->traj.nrows;
  snprintf(a->traj.label, sizeof a->traj.label, "%srun %d",
           failure[0] ? "partial " : "", a->nfrozen + 1);
  a->have_traj = true;
  a->run_serial++;
  XppeRunInfo times = {0};
  char coverage[128] = "";
  if (x->xppe_run_diagnostics(&times)) {
    if (rows)
      snprintf(coverage, sizeof coverage, " (requested t=%g, last sample t=%g)",
               times.requested_end_time, times.last_sample_time);
    else
      snprintf(coverage, sizeof coverage, " (requested t=%g, no saved samples)", times.requested_end_time);
  }
  if (failure[0]) {
    app_log(a, "error: %s (%d retained points)", failure, rows);
    app_status(a, "%s%s", failure, coverage);
    return false;
  }
  if (x->xppe_halt_flag()) {
    app_status(a, "Global event %d stopped %s%s", x->xppe_halt_flag(), a->model_name, coverage);
  } else if (times.status == XPPE_RUN_SECTION) {
    app_status(a, "Stopped at the requested section%s", coverage);
  } else {
    app_status(a, "Integrated %s: %d points%s", a->model_name, rows, coverage);
  }
  return true;
}

/* A user-triggered comparison run reads the ordinary workspace controls.
   Engine-dependent scientific actions continue to own their C run state. */
void app_run_selected(App *a) {
  if (a->rust_workspace_runs) {
    char command[] = "workspace-current";
    rust_experiment_command(a, command);
  } else
    app_run(a);
}

bool app_run(App *a) {
  bool outer = echo_begin(a), ok = run(a);
  if (outer && ok) echo_line(a, "sol = m.run()");
  echo_end(a);
  return ok;
}

/* Initial conds > Mouse: a run from a point of the phase plane. With Keep
   each (mIce) the earlier runs stay on the plots. */
bool app_click_start(App *a, double x, double y) {
  bool live = a->live, keep = a->keep_curves, ok;
  if (!a->model_ok) return false;
  a->live = false;
  app_set_ic(a, a->pp.xvar, x);
  app_set_ic(a, a->pp.yvar, y);
  a->live = live;
  if (a->pp.click_keep) a->keep_curves = true;
  ok = app_run(a);
  a->keep_curves = keep;
  return ok;
}

bool app_run_live(App *a) {
  bool ok;
  if (a->echo.depth > 0) return app_run(a);
  a->echo.live = true;
  ok = app_run(a);
  a->echo.live = false;
  if (ok) a->echo.pending_run = true;
  return ok;
}

bool app_ic_last(App *a, bool shift) {
  int i, j;
  bool live = a->live, outer;
  if (!a->have_traj || a->traj.nrows == 0) {
    app_log(a, "There is no run yet.");
    return false;
  }
  outer = echo_begin(a);
  a->live = false;
  for (i = 0; i < a->nvars; i++)
    for (j = 1; j < a->traj.ncols; j++)
      if (SDL_strcasecmp(a->traj.names[j], a->vars[i]) == 0)
        app_set_ic(a, i, a->traj.cols[j][a->traj.nrows - 1]);
  /* Shift: the time goes on from where the run ended. */
  if (shift) app_put_option_number(a, "T0", a->traj.cols[0][a->traj.nrows - 1]);
  a->live = live;
  /* The values as the run holds them, which Model.ic_last() would take
     from the engine in another precision: written as values. */
  if (outer) echo_values(a);
  echo_end(a);
  app_refresh_values(a);
  a->reveal_ics = true;
  if (shift)
    app_log(a, "Initial values set to the end of the last run, and the start "
               "time T0 to %g.", a->t0);
  else
    app_log(a, "Initial values set to the end of the last run.");
  return true;
}

/* After the engine changed initial values itself: the app's copy, the
   echo's line, and a live rerun. */
static void ics_changed(App *a, bool outer, const char *line) {
  if (outer) echo_line(a, "%s", line);
  a->reveal_ics = true;
  app_refresh_values(a);
  echo_end(a);
  if (a->live) a->needs_run = true;
}

bool app_ic_read(App *a, const char *path) {
  char p[2100], line[2200];
  bool outer;
  if (!a->model_ok) return false;
  outer = echo_begin(a);
  if (a->eng->api.xppe_ic_file(path) < 0) {
    app_log(a, "error: %s", a->eng->api.xppe_error());
    echo_end(a);
    return false;
  }
  snprintf(line, sizeof line, "m.read_ics(%s)", echo_str(path, p, sizeof p));
  ics_changed(a, outer, line);
  app_log(a, "Initial values read from %s.", path);
  return true;
}

bool app_ic_write(App *a, const char *path) {
  char p[2100], num[64];
  bool outer;
  int i;
  FILE *f;
  if (!a->model_ok) return false;
  if ((f = app_fopen_utf8(path, "w")) == NULL) {
    app_log(a, "error: cannot write %s", path);
    return false;
  }
  /* Exactly, one per line: Model.read_ics() and xppe_ic_file() read it. */
  for (i = 0; i < a->nvars; i++) {
    app_format_double(num, sizeof num, a->ic[i]);
    fprintf(f, "%s\n", num);
  }
  fclose(f);
  outer = echo_begin(a);
  if (outer) echo_line(a, "m.write_ics(%s)", echo_str(path, p, sizeof p));
  echo_end(a);
  app_log(a, "Initial values written to %s.", path);
  return true;
}

bool app_ic_formula(App *a, const char *target, const char *formula) {
  char t[300], f[2100], line[2600];
  bool outer;
  int n;
  if (!a->model_ok) return false;
  outer = echo_begin(a);
  if ((n = a->eng->api.xppe_ic_formula(target, formula)) < 0) {
    app_log(a, "error: %s", a->eng->api.xppe_error());
    echo_end(a);
    return false;
  }
  snprintf(line, sizeof line, "m.ic_formula(%s, %s)", echo_str(target, t, sizeof t),
           echo_str(formula, f, sizeof f));
  ics_changed(a, outer, line);
  app_log(a, "%d initial value%s set from %s.", n, n == 1 ? "" : "s", formula);
  return true;
}

/* XPPAUT's Continue: integrate further from where the last run ended and
   append the result, leaving the initial values and T0 as they were. */
static bool continue_run(App *a, double more) {
  Trajectory old;
  double t_end, *ic_saved;
  double t0 = a->t0, total = a->total;
  bool keep = a->keep_curves;
  int i, j;
  double delay = 0, history, mode = 0, method = 0, variable = 0, sign = 0, plane = 0;
  app_read_option(a, "POIMAP", &mode);
  app_read_option(a, "POIVAR", &variable);
  app_read_option(a, "POISGN", &sign);
  app_read_option(a, "POIPLN", &plane);
  app_read_option(a, "METH", &method);
  const char *reason = NULL;
  if (a->traj.poincare_mode == 3 || mode == 3)
    reason = "A return interval cannot restart the physical clock. Use one longer period-map run.";
  else if (a->traj.poincare_mode != (int)mode)
    reason = "The continuation must use the same Poincaré output mode as the stored trajectory.";
  else if (a->traj.discrete != (method == 0))
    reason = "Time and map iteration are different coordinates. Start a fresh run.";
  else if (mode && (a->traj.section_variable != variable || a->traj.section_sign != sign ||
                    (mode == 1 && a->traj.section_plane != plane)))
    reason = "The stored trajectory has a different Poincaré section. Start a fresh run.";
  else if (a->traj.volterra || method == 6)
    reason = "Volterra continuation needs the complete history interval. Use one longer run.";
  else if (a->traj.history_required ||
           (app_read_option(a, "DELAY", &delay) == XPPE_OK && delay > 0)) {
    int rc = app_read_option(a, "DDEHIST", &history);
    if (rc == XPPE_ERR_NAME)
      app_log(a, "warning: This older engine restarts the prescribed prehistory. Use one longer run to preserve delay history.");
    else
      reason = "Continuation of this model needs the complete history interval. Use one run with the full requested duration.";
  }
  for (i = 0; !reason && i < a->nvars; ++i) {
    for (j = 1; j < a->traj.ncols; ++j)
      if (!SDL_strcasecmp(a->traj.names[j], a->vars[i])) break;
    if (j == a->traj.ncols) reason = "Continuation requires all state columns in the stored trajectory.";
  }
  if (reason) {
    app_log(a, "error: %s", reason);
    app_status(a, "%s", reason);
    return false;
  }
  ic_saved = malloc(sizeof(double) * (size_t)a->nvars);
  if (!ic_saved) {
    app_status(a, "Insufficient memory to continue the stored trajectory.");
    return false;
  }
  old = a->traj;
  memset(&a->traj, 0, sizeof a->traj);
  a->have_traj = false;
  t_end = old.cols[0][old.nrows - 1];
  memcpy(ic_saved, a->ic, sizeof(double) * (size_t)a->nvars);
  app_put_option_number(a, "T0", t_end);
  app_put_option_number(a, "TOTAL", more);
  for (i = 0; i < a->nvars; i++)
    for (j = 1; j < old.ncols; j++)
      if (SDL_strcasecmp(old.names[j], a->vars[i]) == 0)
        a->eng->api.xppe_set_number(a->vars[i], old.cols[j][old.nrows - 1]);
  a->keep_curves = false;
  bool completed = run(a);
  if (!completed) {
    free_traj(&a->traj);
    a->traj = old;
    a->have_traj = true;
  } else {
    /* Section and extrema tables can start at the next physical crossing. */
    int skip = a->traj.nrows > 0 && a->traj.cols[0][0] == t_end;
    int added = a->traj.nrows - skip;
    int n = old.nrows + added;
    for (j = 0; added && j < old.ncols; j++) {
      double *c = realloc(old.cols[j], sizeof(double) * (size_t)n);
      if (!c) {
        completed = false;
        app_status(a, "Insufficient memory to append the continuation.");
        break;
      }
      memcpy(c + old.nrows, a->traj.cols[j] + skip, sizeof(double) * (size_t)added);
      old.cols[j] = c;
    }
    if (completed) {
      old.nrows = n;
      SDL_free(old.diagnostics);
      old.diagnostics = NULL; /* a joined trajectory spans two engine snapshots */
      free(old.inputs);
      old.inputs = NULL;
      free(old.par);
      old.par = a->traj.par;
      old.npar = a->traj.npar;
      a->traj.par = NULL;
      if (added)
        app_status(a, "Continued to t = %g", old.cols[0][n - 1]);
      else
        app_status(a, "No new samples; last stored point at t = %g", t_end);
    }
    free_traj(&a->traj);
    a->traj = old;
    a->have_traj = true;
  }
  a->keep_curves = keep;
  app_put_option_number(a, "T0", t0);
  app_put_option_number(a, "TOTAL", total);
  for (i = 0; i < a->nvars; i++) a->eng->api.xppe_set_number(a->vars[i], ic_saved[i]);
  free(ic_saved);
  app_refresh_values(a);
  return completed;
}

bool app_continue(App *a, double more) {
  bool outer, ok, fresh;
  char num[64];
  if (!a->model_ok) return false;
  if (more <= 0) more = a->total;
  fresh = !a->have_traj || a->traj.nrows == 0;
  outer = echo_begin(a);
  ok = fresh ? run(a) : continue_run(a, more);
  if (outer && ok) {
    if (fresh)
      echo_line(a, "sol = m.run()");
    else
      echo_line(a, "sol = m.continue_run(sol, %s)", echo_num(more, num, sizeof num));
  }
  echo_end(a);
  return ok;
}

/* ---- Parameter sweeps ------------------------------------------------------ */

static bool sweep_equilibria(App *a);

static void set_swept(App *a, bool over_ic, int i, double v) {
  if (over_ic)
    app_set_ic(a, i, v);
  else
    app_set_param(a, i, v);
}

/* The Range's values as its loop makes them, then Model.sweep() (both
   values together: a tuple of names) or Model.sweep_grid(), whose measure
   takes the max and min over the same rows. overlay: the runs kept. */
static void echo_sweep(App *a, bool overlay, bool two, bool grid, int n1, int n2,
                       const char *what, const char *what2, bool incomplete) {
  SweepUI *s = &a->sw;
  char nm[160], nm2[160], var[160], f[64], t[64], tr[64], call[512], meas[400];
  const char *cont = s->continue_runs ? ", continue_runs=True" : "";
  echo_str(what, nm, sizeof nm);
  echo_line(a, "sweep_values = [%s + (%s - %s) * k / %d for k in range(%d)]",
            echo_num(s->from, f, sizeof f), echo_num(s->to, t, sizeof t), f,
            n1 - 1, n1);
  if (two) {
    echo_str(what2, nm2, sizeof nm2);
    echo_line(a, "sweep_values2 = [%s + (%s - %s) * k / %d for k in range(%d)]",
              echo_num(s->from2, f, sizeof f), echo_num(s->to2, t, sizeof t), f,
              (grid ? n2 : n1) - 1, grid ? n2 : n1);
  }
  meas[0] = '\0';
  if (overlay) {
    /* the runs themselves */
  } else if (s->mode == SWEEP_LYAPUNOV) {
    snprintf(meas, sizeof meas, ", measure=lambda s: m.lyapunov()");
  } else {
    echo_str(a->vars[s->var], var, sizeof var);
    echo_num(s->transient, tr, sizeof tr);
    snprintf(meas, sizeof meas, ", measure=lambda s: (s[%s][int(len(s) * %s):].max(), "
                                "s[%s][int(len(s) * %s):].min())", var, tr, var, tr);
  }
  if (!two)
    snprintf(call, sizeof call, "m.sweep(%s, sweep_values%s%s)", nm, meas, cont);
  else if (grid)
    snprintf(call, sizeof call, "m.sweep_grid(%s, sweep_values, %s, sweep_values2%s%s)",
             nm, nm2, meas, cont);
  else
    snprintf(call, sizeof call, "m.sweep((%s, %s), list(zip(sweep_values, sweep_values2))%s%s)",
             nm, nm2, meas, cont);
  if (overlay) {
    echo_line(a, "runs = %s", call);
    echo_line(a, grid ? "sol = runs[-1][-1]" : "sol = runs[-1]");
  } else if (incomplete) {
    echo_line(a, "import numpy as np");
    echo_line(a, "try:");
    echo_line(a, "    sweep = %s", call);
    echo_line(a, "except xs.SweepError as stopped:");
    echo_line(a, "    if len(stopped.measurements) != %d:", s->n);
    echo_line(a, "        raise RuntimeError('The sweep stopped at a different trial.')");
    echo_line(a, "    sweep_stop = dict(stopped.coordinates)");
    echo_line(a, "    sweep = np.asarray(stopped.measurements)");
    echo_line(a, "    sweep_values = [point[0] for point in stopped.completed_coordinates]");
    if (two) echo_line(a, "    sweep_values2 = [point[1] for point in stopped.completed_coordinates]");
    echo_line(a, "    sol = stopped.trajectory");
    echo_line(a, "else:");
    echo_line(a, "    raise RuntimeError('The replay completed a sweep that originally stopped early.')");
  } else {
    echo_line(a, "sweep = %s", call);
    echo_line(a, "sol = m.run()");
  }
  a->echo.sweep_mode = overlay ? -1 : s->mode;
  a->echo.sweep_kind = grid ? 2 : two ? 1 : 0;
  snprintf(a->echo.sweep_name, sizeof a->echo.sweep_name, "%s", what);
  snprintf(a->echo.sweep_name2, sizeof a->echo.sweep_name2, "%s", two ? what2 : "");
  snprintf(a->echo.sweep_var, sizeof a->echo.sweep_var, "%s",
           s->mode == SWEEP_MAXMIN ? a->vars[s->var] : "");
}

/* Store the axes separately from the next request, including the planned
   values after an interrupted trial. The order follows XPPAUT do_range. */
static void range_axes(SweepUI *s, int n1, int n2, int kind) {
  s->result_mode = s->mode;
  s->result_kind = kind;
  s->n1 = n1;
  s->n2 = n2;
  s->axis[0] = s->par;
  s->axis[1] = s->par2;
  s->initial_axis[0] = s->over_ic;
  s->initial_axis[1] = s->over_ic2;
  s->start[0] = s->from;
  s->end[0] = s->to;
  s->start[1] = s->from2;
  s->end[1] = s->to2;
  s->result_var = s->var;
  s->row = 1;
}

int app_range_count(const SweepUI *s) {
  return s->result_mode == SWEEP_OVERLAY ? 0 : s->n1 * s->n2;
}

const char *app_range_axis(const App *a, int axis) {
  const SweepUI *s = &a->sw;
  if (!app_range_count(s) || axis < 0 || axis > 1 || (axis && !s->result_kind)) return "";
  return s->initial_axis[axis] ? a->vars[s->axis[axis]] : a->pars[s->axis[axis]];
}

double app_range_coordinate(const SweepUI *s, int i, int axis) {
  if (i < 0 || i >= app_range_count(s) || axis < 0 || axis > 1 ||
      (axis && !s->result_kind)) return NAN;
  if (i < s->n) return (axis ? s->x2 : s->x)[i];
  bool vertical = axis && s->result_kind == 2;
  int k = vertical ? i / s->n1 : i % s->n1;
  int count = vertical ? s->n2 : s->n1;
  return s->start[axis] + (s->end[axis] - s->start[axis]) * k / (count - 1);
}

static void reveal_range(App *a) {
  a->sw.reveal = true;
  a->show_workspace = true;
  a->show_range = true;
  snprintf(a->focus, sizeof a->focus, "range");
}

/* The runs go through the first value's steps for each of the second's
   (a grid, row by row), or through both together (a line), setting the
   first value then the second, as XPPAUT's do_range() does. */
bool app_sweep(App *a) {
  SweepUI *s = &a->sw;
  double old, old2 = 0, *ics;
  bool live = a->live, keep = a->keep_curves, outer, two, grid;
  int k, n, n1, n2, col = -1, j;
  const char *what, *what2 = NULL;
  if (!a->model_ok) return false;
  if (!isfinite(s->from) || !isfinite(s->to) ||
      !isfinite((s->to - s->from) * (s->steps - 1.)) ||
      (s->two && (!isfinite(s->from2) || !isfinite(s->to2) ||
                  !isfinite((s->to2 - s->from2) *
                            ((s->grid ? s->steps2 : s->steps) - 1.))))) {
    app_log(a, "error: range endpoints and spacing must remain finite. Reduce the interval.");
    return false;
  }
  if (s->mode == SWEEP_EQUILIBRIA) return sweep_equilibria(a);
  if (s->over_ic ? (s->par < 0 || s->par >= a->nvars)
                 : (s->par < 0 || s->par >= a->npars))
    return false;
  two = s->two && (s->over_ic2 ? s->par2 >= 0 && s->par2 < a->nvars
                               : s->par2 >= 0 && s->par2 < a->npars) &&
        !(s->over_ic2 == s->over_ic && s->par2 == s->par);
  if (s->two && !two) {
    app_log(a, "error: choose two different range axes.");
    return false;
  }
  grid = two && s->grid;
  what = s->over_ic ? a->vars[s->par] : a->pars[s->par];
  if (two) what2 = s->over_ic2 ? a->vars[s->par2] : a->pars[s->par2];
  bool overlay = s->mode == SWEEP_OVERLAY;
  n1 = s->steps < 2 ? 2 : s->steps;
  n2 = grid ? (s->steps2 < 2 ? 2 : s->steps2) : 1;
  if (n1 > INT_MAX / n2) {
    app_log(a, "error: too many trials for a range. Reduce the grid size.");
    return false;
  }
  if (overlay && n1 * n2 > APP_MAX_FROZEN) {
    if (grid) {
      app_log(a, "error: a grid that keeps each run holds at most %d runs: use "
                 "fewer steps, or measure a variable or the Liapunov exponent",
              APP_MAX_FROZEN);
      return false;
    }
    n1 = APP_MAX_FROZEN;
  }
  n = n1 * n2;
  ics = malloc(sizeof(double) * (size_t)(a->nvars + 1));
  double *measurements[4] = {0};
  if (!overlay)
    for (int i = 0; i < 4; ++i) measurements[i] = calloc((size_t)n, sizeof(double));
  if (!ics || (!overlay && (!measurements[0] || !measurements[1] ||
                             !measurements[2] || !measurements[3]))) {
    free(ics);
    for (int i = 0; i < 4; ++i) free(measurements[i]);
    app_log(a, "error: could not allocate the range. Reduce the number of trials.");
    return false;
  }
  s->overlay = overlay;
  outer = echo_begin(a);
  old = s->over_ic ? a->ic[s->par] : a->par[s->par].value;
  if (two) old2 = s->over_ic2 ? a->ic[s->par2] : a->par[s->par2].value;
  memcpy(ics, a->ic, sizeof(double) * (size_t)a->nvars);
  a->live = false;
  if (s->overlay) {
    s->result_mode = SWEEP_OVERLAY;
    s->n = 0;
    a->show_range = false;
    app_clear_curves(a);
    free_traj(&a->traj);
    a->have_traj = false;
    a->keep_curves = true;
  } else {
    free(s->x);
    free(s->x2);
    free(s->ymax);
    free(s->ymin);
    s->x = measurements[0];
    s->x2 = measurements[1];
    s->ymax = measurements[2];
    s->ymin = measurements[3];
    s->n = 0;
    range_axes(s, n1, n2, grid ? 2 : two ? 1 : 0);
  }
  for (k = 0; k < n; k++) {
    int i1 = k % n1, j2 = k / n1;
    double v = s->from + (s->to - s->from) * i1 / (n1 - 1), v2 = 0;
    if (two)
      v2 = grid ? s->from2 + (s->to2 - s->from2) * j2 / (n2 - 1)
                : s->from2 + (s->to2 - s->from2) * i1 / (n1 - 1);
    /* "Use old ICs" = No: start where the last run ended (Initial conds >
       Last, in full precision). */
    if (s->continue_runs && k > 0) {
      a->eng->api.xppe_ic_last();
      app_refresh_values(a);
    }
    set_swept(a, s->over_ic, s->par, v);
    if (two) set_swept(a, s->over_ic2, s->par2, v2);
    if (!app_run(a)) break;
    if (s->mode == SWEEP_LYAPUNOV) {
      double z = 0;
      if (a->eng->api.xppe_lyapunov_integrate(0, &z) != XPPE_OK) {
        app_log(a, "error: Liapunov measurement failed: %s", a->eng->api.xppe_error());
        break;
      }
      s->x[s->n] = v;
      s->x2[s->n] = v2;
      s->ymax[s->n] = s->ymin[s->n] = z;
      s->n++;
    } else if (!s->overlay) {
      const Trajectory *t = &a->traj;
      int start = (int)(t->nrows * s->transient);
      double hi = -1e300, lo = 1e300;
      if (col < 0)
        for (j = 1; j < t->ncols; j++)
          if (SDL_strcasecmp(t->names[j], a->vars[s->var]) == 0) col = j;
      if (col < 0 || start >= t->nrows) {
        app_log(a, "error: Range measurement has no stored values for %s", a->vars[s->var]);
        break;
      }
      for (j = start; j < t->nrows; j++) {
        double y = t->cols[col][j];
        if (y > hi) hi = y;
        if (y < lo) lo = y;
      }
      s->x[s->n] = v;
      s->x2[s->n] = v2;
      s->ymax[s->n] = hi;
      s->ymin[s->n] = lo;
      s->n++;
    }
  }
  for (j = 0; j < a->nvars; j++) app_set_ic(a, j, ics[j]);
  free(ics);
  set_swept(a, s->over_ic, s->par, old);
  if (two) set_swept(a, s->over_ic2, s->par2, old2);
  a->live = live;
  a->keep_curves = keep;
  if (!s->overlay) {
    if (k == n) app_run(a);
    else s->row = k + 1;
    reveal_range(a);
  }
  if (outer && (k == n || !s->overlay))
    echo_sweep(a, s->overlay, two, grid, n1, n2, what, what2, k < n);
  echo_end(a);
  if (k < n) {
    app_log(a, "error: Range over %s completed %d of %d trials.", what, k, n);
    app_status(a, "Range over %s: %d of %d completed", what, k, n);
    return false;
  }
  if (grid)
    app_log(a, "Range over %s from %g to %g and %s from %g to %g: a grid of %d "
               "runs%s%s.", what, s->from, s->to, what2, s->from2, s->to2, n,
            s->continue_runs ? ", each starting where the last ended" : "",
            s->overlay ? " (trajectories kept on the plots)"
                       : s->mode == SWEEP_LYAPUNOV ? " (Liapunov exponents)" : "");
  else
    app_log(a, "Range over %s from %g to %g%s%s%s%s in %d runs%s%s.", what, s->from,
            s->to, two ? ", with " : "", two ? what2 : "", two ? " moving with it" : "",
            "", n, s->continue_runs ? ", each starting where the last ended" : "",
            s->overlay ? " (trajectories kept on the plots)"
                       : s->mode == SWEEP_LYAPUNOV ? " (Liapunov exponents)" : "");
  app_status(a, "Range over %s done", what);
  return true;
}

/* ---- Filming the Range (XPPAUT's Range with Movie = Yes) ------------------------
   The same runs as app_sweep() keeping each trajectory, one per frame: each
   is drawn alone and the Kinescope captures the figure before the next. */

static bool film_two(App *a) {
  SweepUI *s = &a->sw;
  return s->two &&
         (s->over_ic2 ? s->par2 >= 0 && s->par2 < a->nvars : s->par2 >= 0 && s->par2 < a->npars) &&
         !(s->over_ic2 == s->over_ic && s->par2 == s->par);
}

bool app_film_range(App *a, int figure) {
  SweepUI *s = &a->sw;
  Kinescope *k = &a->ks;
  if (!a->model_ok || k->film.on) return false;
  if (s->over_ic ? (s->par < 0 || s->par >= a->nvars) : (s->par < 0 || s->par >= a->npars))
    return false;
  k->film.two = film_two(a);
  k->film.grid = k->film.two && s->grid;
  k->film.n1 = s->steps < 2 ? 2 : s->steps;
  k->film.n2 = k->film.grid ? (s->steps2 < 2 ? 2 : s->steps2) : 1;
  k->film.n = k->film.n1 * k->film.n2;
  if (k->film.n > APP_MAX_FRAMES) {
    app_log(a, "error: a film holds at most %d frames: use fewer steps.", APP_MAX_FRAMES);
    return false;
  }
  k->film.ics = malloc(sizeof(double) * (size_t)(a->nvars + 1));
  if (!k->film.ics) return false;
  memcpy(k->film.ics, a->ic, sizeof(double) * (size_t)a->nvars);
  k->film.old = s->over_ic ? a->ic[s->par] : a->par[s->par].value;
  k->film.old2 = !k->film.two ? 0 : s->over_ic2 ? a->ic[s->par2] : a->par[s->par2].value;
  k->film.live = a->live;
  k->film.keep = a->keep_curves;
  /* The runs write no lines of their own: the sweep is written at the end. */
  k->film.outer = echo_begin(a);
  a->live = false;
  a->keep_curves = false;
  app_clear_curves(a);
  app_kine_clear(a); /* XPPAUT starts the film afresh */
  k->source = figure;
  k->failed = false;
  k->film.k = 0;
  k->film.waiting = false;
  k->film.on = true;
  s->overlay = true;
  a->show_kine = true;
  return true;
}

static void film_end(App *a, bool done) {
  SweepUI *s = &a->sw;
  Kinescope *k = &a->ks;
  const char *what = s->over_ic ? a->vars[s->par] : a->pars[s->par];
  const char *what2 = !k->film.two ? NULL : s->over_ic2 ? a->vars[s->par2] : a->pars[s->par2];
  int j;
  for (j = 0; j < a->nvars; j++) app_set_ic(a, j, k->film.ics[j]);
  free(k->film.ics);
  k->film.ics = NULL;
  set_swept(a, s->over_ic, s->par, k->film.old);
  if (k->film.two) set_swept(a, s->over_ic2, s->par2, k->film.old2);
  a->live = k->film.live;
  a->keep_curves = k->film.keep;
  k->film.on = false;
  if (done && k->film.outer)
    echo_sweep(a, true, k->film.two, k->film.grid, k->film.n1, k->film.n2, what, what2, false);
  echo_end(a);
  if (done) {
    app_log(a, "Filmed %d runs over %s%s%s: %d frames in the Kinescope.", k->film.n, what,
            what2 ? " and " : "", what2 ? what2 : "", k->n);
    app_status(a, "Filmed %d runs over %s", k->film.n, what);
    k->cur = 0;
  } else {
    app_log(a, "The film stopped after %d of %d runs.", k->n, k->film.n);
    app_status(a, "The film stopped");
    k->save_after[0] = k->frames_after[0] = '\0';
  }
}

/* Once a frame: after the last run's picture is taken, the next run. */
void app_film_step(App *a) {
  SweepUI *s = &a->sw;
  Kinescope *k = &a->ks;
  int i1, j2;
  double v, v2 = 0;
  if (!k->film.on) return;
  if (k->film.waiting) {
    if (export_capture_waiting()) return;
    k->film.waiting = false;
    if (k->failed) {
      film_end(a, false);
      return;
    }
    k->film.k++;
  }
  if (k->film.k >= k->film.n) {
    film_end(a, true);
    return;
  }
  i1 = k->film.k % k->film.n1;
  j2 = k->film.k / k->film.n1;
  v = s->from + (s->to - s->from) * i1 / (k->film.n1 - 1);
  if (k->film.two)
    v2 = k->film.grid ? s->from2 + (s->to2 - s->from2) * j2 / (k->film.n2 - 1)
                      : s->from2 + (s->to2 - s->from2) * i1 / (k->film.n1 - 1);
  if (s->continue_runs && k->film.k > 0) {
    a->eng->api.xppe_ic_last();
    app_refresh_values(a);
  }
  set_swept(a, s->over_ic, s->par, v);
  if (k->film.two) set_swept(a, s->over_ic2, s->par2, v2);
  if (!app_run(a)) {
    film_end(a, false);
    return;
  }
  app_status(a, "Filming: run %d of %d", k->film.k + 1, k->film.n);
  app_kine_capture(a, k->source);
  k->film.waiting = true;
}

/* Keep the original result table and status of each search separate.
   With an older engine the sign of a raw eigenvalue is not a check. */
int app_range_stability(const App *a, int i) {
  const Trajectory *t = &a->sw.eqt;
  int offset = a->nvars + 3;
  if (i < 0 || i >= t->nrows || t->ncols < offset ||
      !isfinite(t->cols[a->nvars + 1][i])) return EQ_RANGE_FAILED;
  if (t->ncols < offset + XPPE_EQ_POINT) return EQ_RANGE_UNRESOLVED;
  double count = t->cols[offset + XPPE_EQ_UNSTABLE][i];
  if (!isfinite(count)) return EQ_RANGE_UNRESOLVED;
  return count > 0 ? EQ_RANGE_UNSTABLE : EQ_RANGE_STABLE;
}

const char *app_range_status(const App *a, int i) {
  if (i < 0 || i >= app_range_count(&a->sw)) return "no result";
  if (a->sw.result_mode != SWEEP_EQUILIBRIA)
    return i < a->sw.n ? "measured" : i == a->sw.n ? "failed" : "not run";
  static const char *const names[] = {"no root", "unresolved", "stable", "unstable"};
  return names[app_range_stability(a, i)];
}

/* XPPAUT's Sing pts > Range over the Range tab's values. */
static bool sweep_equilibria(App *a) {
  SweepUI *s = &a->sw;
  xpp_engine_api *x = &a->eng->api;
  int n = s->steps < 2 ? 2 : s->steps, rc, counts[4] = {0};
  int col = s->var >= 0 && s->var < a->nvars ? s->var + 1 : 1;
  bool checked = x->xppe_checked_equilibrium_sweep != NULL;
  if (s->over_ic || s->par < 0 || s->par >= a->npars) {
    app_log(a, "error: choose a parameter to follow equilibria. Initial values only set the first guess.");
    return false;
  }
  if (s->two) {
    app_log(a, "error: an equilibrium range varies one parameter. Clear the second value or use AUTO.");
    return false;
  }
  double *values = malloc(sizeof(double) * (size_t)n);
  if (!values) {
    app_log(a, "error: cannot allocate this many parameter values.");
    return false;
  }
  for (int k = 0; k < n; k++) values[k] = s->from + (s->to - s->from) * k / (n - 1);
  bool outer = echo_begin(a);
  rc = (checked ? x->xppe_checked_equilibrium_sweep : x->xppe_equilibrium_sweep)(
      a->pars[s->par], values, n, a->ic);
  free(values);
  if (rc != XPPE_OK) {
    app_log(a, "error: %s", x->xppe_error());
    echo_end(a);
    return false;
  }
  /* Commit the display and its exports together only after a full copy. */
  Trajectory table = {0};
  double *params = malloc(sizeof(double) * (size_t)n);
  double *roots = malloc(sizeof(double) * (size_t)n);
  double *unstable = malloc(sizeof(double) * (size_t)n);
  int offset = a->nvars + 3;
  if (!params || !roots || !unstable || !fetch_table(a, &table) || table.nrows != n ||
      table.ncols != offset + (checked ? XPPE_EQ_POINT + a->nvars : 0)) {
    free(params);
    free(roots);
    free(unstable);
    free_traj(&table);
    app_log(a, "error: could not read the full equilibrium range. Try fewer rows.");
    echo_end(a);
    return false;
  }
  free_traj(&s->eqt);
  s->eqt = table;
  free(s->x);
  free(s->ymax);
  free(s->ymin);
  s->x = params;
  s->ymax = roots;
  s->ymin = unstable;
  range_axes(s, n, 1, 0);
  s->result_var = col - 1;
  s->n = n;
  for (int k = 0; k < n; k++) {
    s->x[k] = table.cols[0][k];
    s->ymax[k] = table.cols[col][k];
    s->ymin[k] = checked ? table.cols[offset + XPPE_EQ_UNSTABLE][k] : NAN;
    int status = app_range_stability(a, k);
    if ((status == EQ_RANGE_UNRESOLVED || status == EQ_RANGE_FAILED) &&
        !counts[EQ_RANGE_UNRESOLVED] && !counts[EQ_RANGE_FAILED]) s->row = k + 1;
    ++counts[status];
  }
  s->overlay = false;
  reveal_range(a);
  app_log(a, "Equilibria over %s from %g to %g at %d values: %d stable, %d unstable, "
             "%d unresolved, none found at %d.", a->pars[s->par], s->from, s->to, n,
          counts[EQ_RANGE_STABLE], counts[EQ_RANGE_UNSTABLE],
          counts[EQ_RANGE_UNRESOLVED], counts[EQ_RANGE_FAILED]);
  if (!checked) app_log(a, "  Stability checks require engine API 34 or later.");
  if (counts[EQ_RANGE_UNRESOLVED] || counts[EQ_RANGE_FAILED])
    app_log(a, "  Use range inspect %d to inspect the first affected row.", s->row);
  app_status(a, "Equilibria over %s: %d unresolved, %d failed", a->pars[s->par],
             counts[EQ_RANGE_UNRESOLVED], counts[EQ_RANGE_FAILED]);
  if (outer) {
    char nm[160], f[64], t[64];
    echo_line(a, "sweep_values = [%s + (%s - %s) * k / %d for k in range(%d)]",
              echo_num(s->from, f, sizeof f), echo_num(s->to, t, sizeof t), f,
              n - 1, n);
    echo_line(a, "eq_sweep = m.equilibrium_sweep(%s, sweep_values%s)",
              echo_str(a->pars[s->par], nm, sizeof nm), checked ? ", checked=True" : "");
    a->echo.sweep_mode = SWEEP_EQUILIBRIA;
    snprintf(a->echo.sweep_name, sizeof a->echo.sweep_name, "%s", a->pars[s->par]);
    a->echo.sweep_var[0] = '\0';
  }
  echo_end(a);
  return true;
}

/* ---- Equilibria ---------------------------------------------------------- */

bool app_equilibrium_current(const App *a, const Equilibrium *e) {
  if (e->discrete != (a->meth == 0) || (a->npars && !e->parameters)) return false;
  for (int j = 0; j < a->npars; ++j)
    if (e->parameters[j] != a->par[j].value) return false;
  return true;
}

static void classify(App *a, Equilibrium *e, int n, bool discrete) {
  int unstable = 0, complex_pair = 0, cluster = 0;
  e->discrete = discrete;
  e->unstable = -1;
  strcpy(e->kind, "unresolved");
  e->checked = a->eng->api.xppe_equilibrium_check != NULL;
  if (a->npars) {
    e->parameters = malloc(sizeof(double) * (size_t)a->npars);
    if (e->parameters)
      for (int j = 0; j < a->npars; ++j) e->parameters[j] = a->par[j].value;
  }
  for (int i = 0; i < XPPE_EQ_POINT + 32; ++i) e->evidence[i] = NAN;
  for (int i = 0; i < 32; ++i) e->checked_re[i] = e->checked_im[i] = NAN;
  if (e->checked) {
    if (n > 32) {
      e->evidence[XPPE_EQ_FLAGS] = XPPE_EQ_UNSUPPORTED;
      return;
    }
    int rc = a->eng->api.xppe_equilibrium_check(e->x, e->re, e->im,
        e->checked_re, e->checked_im, e->evidence, XPPE_EQ_POINT + n);
    if (rc != XPPE_OK) {
      app_log(a, "  Stability check failed: %s", a->eng->api.xppe_error());
      e->evidence[XPPE_EQ_FLAGS] = XPPE_EQ_NUMERIC;
      return;
    }
    int flags = (int)e->evidence[XPPE_EQ_FLAGS];
    if (flags & ~XPPE_EQ_CLUSTER) return;
    cluster = flags & XPPE_EQ_CLUSTER;
    unstable = (int)e->evidence[XPPE_EQ_UNSTABLE];
    for (int i = 0; i < n; ++i)
      if (fabs(e->checked_im[i]) > 1e-10) complex_pair = 1;
  } else {
    /* Earlier engines can provide the raw spectrum only. */
    for (int i = 0; i < n; ++i) {
      double z = discrete ? hypot(e->re[i], e->im[i])-1. : e->re[i];
      if (!isfinite(z) || z == 0 || !isfinite(e->im[i])) return;
      if (z > 0) ++unstable;
      if (fabs(e->im[i]) > 1e-10) complex_pair = 1;
    }
  }
  e->unstable = unstable;
  const char *state = unstable ? "unstable" : "stable";
  if (discrete)
    snprintf(e->kind, sizeof e->kind, "%s", state);
  else if (cluster)
    snprintf(e->kind, sizeof e->kind, "%s (type unresolved)",
             unstable > 0 && unstable < n ? "saddle" : state);
  else if (unstable > 0 && unstable < n)
    snprintf(e->kind, sizeof e->kind, complex_pair ? "saddle-focus" : "saddle");
  else
    snprintf(e->kind, sizeof e->kind, "%s %s", state, complex_pair ? "focus" : "node");
}

static void log_equilibrium_metrics(App *a, const double *v) {
  int flags = (int)v[XPPE_EQ_FLAGS];
  if (flags & XPPE_EQ_UNSUPPORTED) {
    app_log(a, "  No local stability check for this model. See eq help for supported equations.");
    return;
  }
  if (flags & XPPE_EQ_NUMERIC)
    app_log(a, "  The local numerical check did not finish. Inspect the model near this point.");
  if (v[XPPE_EQ_DRIFT] > 0)
    app_log(a, "  Checked a nearby root. Original residual %.17g, scaled displacement %.17g",
            v[XPPE_EQ_RAW_RESIDUAL], v[XPPE_EQ_DRIFT]);
  if (isfinite(v[XPPE_EQ_RESIDUAL_INF]))
    app_log(a, "  Residual %.17g, scaled residual %.17g", v[XPPE_EQ_RESIDUAL_INF],
            v[XPPE_EQ_SCALED_RESIDUAL]);
  if (isfinite(v[XPPE_EQ_SCALED_CORRECTION]))
    app_log(a, "  Scaled correction %.17g, reciprocal condition %.17g",
            v[XPPE_EQ_SCALED_CORRECTION], v[XPPE_EQ_RCOND]);
  if (isfinite(v[XPPE_EQ_MARGIN]))
    app_log(a, "  Stability margin %.17g, uncertainty band %.17g, flags %d",
            v[XPPE_EQ_MARGIN], v[XPPE_EQ_BAND], flags);
  if (flags & (XPPE_EQ_RESIDUAL | XPPE_EQ_CORRECTION))
    app_log(a, "  The residual or correction is too large. Tighten NEWT_TOL and solve again.");
  if (flags & XPPE_EQ_CONDITION)
    app_log(a, "  The root equations or the spectrum near the stability boundary are ill-conditioned.");
  if (flags & XPPE_EQ_NEUTRAL)
    app_log(a, "  A checked eigenvalue is too close to the stability boundary.");
  if (flags & XPPE_EQ_DISAGREE)
    app_log(a, "  The raw and checked spectra disagree about stability.");
  if (flags & XPPE_EQ_CLUSTER)
    app_log(a, "  Closely spaced eigenvalues leave the spectral type unresolved.");
}

static void log_equilibrium_evidence(App *a, const Equilibrium *e) {
  if (e->checked) log_equilibrium_metrics(a, e->evidence);
  else app_log(a, "  Raw spectrum only. Numerical checks require engine API 33.");
}

bool app_range_inspect(App *a, int row) {
  const Trajectory *t = &a->sw.eqt;
  SweepUI *s = &a->sw;
  int count = app_range_count(s);
  bool eq = s->result_mode == SWEEP_EQUILIBRIA;
  if (!count) {
    app_log(a, "error: compute a measured range first. Use range NAME FROM TO N VAR, lyap or eq.");
    return false;
  }
  if (row < 1 || row > count) {
    app_log(a, eq ? "error: choose an equilibrium range row from 1 to %d." :
                    "error: choose a range row from 1 to %d.", count);
    return false;
  }
  s->row = row;
  a->show_range = true;
  snprintf(a->focus, sizeof a->focus, "range");
  int i = row - 1, offset = a->nvars + 3;
  if (!eq) {
    char second[APP_NAME_LEN + 40] = "";
    if (s->result_kind)
      snprintf(second, sizeof second, ", %s=%.17g", app_range_axis(a, 1),
               app_range_coordinate(s, i, 1));
    app_log(a, "Range row %d, %s=%.17g%s: %s.", row, app_range_axis(a, 0),
            app_range_coordinate(s, i, 0), second, app_range_status(a, i));
    if (i < s->n) {
      if (s->result_mode == SWEEP_MAXMIN)
        app_log(a, "  %s max=%.17g min=%.17g", a->vars[s->result_var], s->ymax[i], s->ymin[i]);
      else app_log(a, "  Liapunov exponent=%.17g", s->ymax[i]);
    }
    if (echo_begin(a)) {
      if (i == s->n) echo_line(a, "print('failed', sweep_stop)");
      else if (i > s->n) echo_line(a, "print('Range row %d not run')", row);
      else if (s->result_kind == 2 && count == s->n)
        echo_line(a, "print(sweep_values[%d], sweep_values2[%d], sweep[%d, %d])",
                  i % s->n1, i / s->n1, i / s->n1, i % s->n1);
      else if (s->result_kind)
        echo_line(a, "print(sweep_values[%d], sweep_values2[%d], sweep[%d])", i, i, i);
      else echo_line(a, "print(sweep_values[%d], sweep[%d])", i, i);
    }
    echo_end(a);
    return true;
  }
  bool checked = t->ncols > offset;
  app_log(a, "Range row %d, %s=%.17g: %s.", row, t->names[0], t->cols[0][i], app_range_status(a, i));
  if (app_range_stability(a, i) == EQ_RANGE_FAILED)
    app_log(a, "  Newton search failed. Check the preceding guess or use AUTO to follow a fold.");
  else {
    for (int j = 0; j < a->nvars; ++j) {
      app_log(a, "  %s = %.17g", t->names[j+1], t->cols[j+1][i]);
      if (checked && t->cols[offset + XPPE_EQ_DRIFT][i] > 0)
        app_log(a, "    checked at %.17g", t->cols[offset + XPPE_EQ_POINT + j][i]);
    }
    if (checked) {
      double metrics[XPPE_EQ_POINT];
      for (int j = 0; j < XPPE_EQ_POINT; ++j) metrics[j] = t->cols[offset + j][i];
      log_equilibrium_metrics(a, metrics);
    } else app_log(a, "  Stability checks require engine API 34 or later.");
  }
  if (echo_begin(a)) {
    echo_line(a, "print(eq_sweep.to_numpy()[%d])", i);
    if (checked) echo_line(a, "print(eq_sweep.status[%d], eq_sweep.issues[%d])", i, i);
  }
  echo_end(a);
  return true;
}

bool app_equilibrium_details(App *a, int index) {
  if (index < 0 || index >= a->neq) {
    app_log(a, "error: run eq first, then choose a displayed equilibrium starting at 1.");
    return false;
  }
  a->selected_eq = index;
  a->show_eq_details = true;
  const Equilibrium *e = &a->eq[index];
  app_log(a, "Equilibrium %d (%s)%s", index + 1, e->kind,
          app_equilibrium_current(a, e) ? "" : " at earlier parameter values or map setting");
  log_equilibrium_evidence(a, e);
  return true;
}

static void free_equilibrium(Equilibrium *e) {
  int k;
  free(e->x);
  free(e->re);
  free(e->im);
  free(e->parameters);
  for (k = 0; k < e->nmanifolds; k++) free_traj(&e->manifold[k]);
  memset(e, 0, sizeof *e);
}

void app_clear_equilibria(App *a) {
  int i;
  for (i = 0; i < a->neq; i++) free_equilibrium(&a->eq[i]);
  a->neq = 0;
  a->selected_eq = 0;
  a->show_eq_details = false;
}

static bool equilibrium(App *a, const double *guess);

/* eq = m.equilibrium(), or for a saddle, whose manifolds are drawn too,
   eq, manifolds = m.manifolds(); with the guess as a dict. */
static void echo_equilibrium(App *a, const double *guess, bool saddle) {
  char g[2048], name[160], num[64];
  size_t k = 0;
  int i;
  g[0] = '\0';
  if (guess) {
    k += (size_t)snprintf(g, sizeof g, "{");
    for (i = 0; i < a->nvars && k < sizeof g - 240; i++)
      k += (size_t)snprintf(g + k, sizeof g - k, "%s%s: %s", i ? ", " : "",
                            echo_str(a->vars[i], name, sizeof name),
                            echo_num(guess[i], num, sizeof num));
    snprintf(g + k, sizeof g - k, "}");
  }
  if (saddle)
    echo_line(a, "eq, manifolds = m.manifolds(%s)", g);
  else
    echo_line(a, "eq = m.equilibrium(%s)", g);
}

bool app_equilibrium(App *a, const double *guess) {
  bool outer = echo_begin(a), ok = equilibrium(a, guess);
  if (outer && ok) {
    const Equilibrium *e = &a->eq[a->neq - 1];
    echo_equilibrium(a, guess, e->nmanifolds > 0);
    if (e->checked) echo_line(a, "print(eq.kind, eq.evidence)");
  }
  echo_end(a);
  return ok;
}

static bool equilibrium(App *a, const double *guess) {
  Equilibrium *e;
  int i, n = a->nvars;
  if (!a->model_ok) return false;
  if (a->neq == APP_MAX_EQUILIBRIA) {
    free_equilibrium(&a->eq[0]);
    memmove(&a->eq[0], &a->eq[1], sizeof a->eq[0] * (APP_MAX_EQUILIBRIA - 1));
    a->neq--;
  }
  e = &a->eq[a->neq];
  memset(e, 0, sizeof *e);
  e->x = malloc(sizeof(double) * (size_t)n);
  e->re = calloc((size_t)n, sizeof(double));
  e->im = calloc((size_t)n, sizeof(double));
  if (!e->x || !e->re || !e->im) {
    free_equilibrium(e);
    app_log(a, "error: not enough memory to store the equilibrium.");
    return false;
  }
  for (i = 0; i < n; i++) e->x[i] = guess ? guess[i] : a->ic[i];
  if (a->eng->api.xppe_equilibrium(e->x, e->re, e->im) != XPPE_OK) {
    app_log(a, "No equilibrium found near that point (%s).",
            a->eng->api.xppe_error());
    app_status(a, "No equilibrium found near that point");
    free_equilibrium(e);
    return false;
  }
  classify(a, e, n, a->meth == 0);
  a->selected_eq = a->neq++;
  /* Saddles: XPPAUT's invariant sets, one branch on each side of every
     one-dimensional stable or unstable direction. */
  if (e->unstable > 0 && e->unstable < n && n > 1) {
    int k, m = a->eng->api.xppe_manifold_count();
    int expected = 2 * ((e->unstable == 1) + (!e->discrete && n - e->unstable == 1));
    if (a->eng->api.xppe_api_version() < 37)
      app_log(a, "  Earlier engines can return left eigenvectors. Treat the branches as unverified.");
    else if (a->eng->api.xppe_api_version() < 38)
      app_log(a, "  Earlier engines use the original Newton point and one-sided Jacobian. Check directions.");
    if (e->discrete)
      app_log(a, "  Map saddle with %d growing and %d decaying directions.", e->unstable, n - e->unstable);
    if (e->discrete && n - e->unstable == 1)
      app_log(a, "  A stable branch needs an inverse map. Only forward unstable branches are available.");
    if (m < expected) app_log(a, "  A saddle direction or its starting offset could not be verified. Some branches are missing.");
    for (k = 0; k < m && k < expected; k++) {
      int type = 0;
      int rc = a->eng->api.xppe_manifold(k, &type);
      if (rc != XPPE_OK) {
        app_log(a, "  Manifold branch %d: %s", k + 1, a->eng->api.xppe_error());
        if (rc != XPPE_ERR_BOUND) continue;
      }
      Trajectory *path = &e->manifold[e->nmanifolds];
      fetch_run(a, path);
      if (path->diagnostics && k % 2 == 0) {
        char visible[16];
        app_snapshot_value(path->diagnostics, "pair_visible", visible, sizeof visible);
        if (!strcmp(visible, "false"))
          app_log(a, "  Paired %s starts are inaccurate at binary32 output precision. "
                     "Rescale the states or use shoot with a larger offset.",
                  type > 0 ? "unstable" : "stable");
      }
      e->manifold_type[e->nmanifolds++] = type;
    }
  }
  {
    char line[1024];
    int k = 0;
    k += snprintf(line + k, sizeof line - k, "Equilibrium (%s):", e->kind);
    for (i = 0; i < n && k < (int)sizeof line - 40; i++)
      k += snprintf(line + k, sizeof line - k, " %s=%.6g", a->vars[i], e->x[i]);
    app_log(a, "%s", line);
    k = snprintf(line, sizeof line, "  eigenvalues:");
    for (i = 0; i < n && k < (int)sizeof line - 40; i++)
      k += snprintf(line + k, sizeof line - k, " %.5g%+.5gi", e->re[i],
                    e->im[i]);
    app_log(a, "%s", line);
    if (e->nmanifolds)
      app_log(a, "  %d branches of its %smanifolds drawn in the phase plane.", e->nmanifolds,
              e->discrete ? "forward unstable " : "stable and unstable ");
  }
  log_equilibrium_evidence(a, e);
  if (e->unstable < 0)
    app_status(a, "Stability unresolved. Open Equilibrium checks for details.");
  else
    app_status(a, "Found %s %s", strchr("aeiou", e->kind[0]) ? "an" : "a", e->kind);
  return true;
}

/* The phase plane's window as it is shown, or as the model file set it
   when the plot has not been drawn yet. */
static bool shown_window(App *a, double w[4]) {
  const FigureState *g = &g_figures[FIG_PHASE];
  w[0] = a->pp.xlo;
  w[1] = a->pp.xhi;
  w[2] = a->pp.ylo;
  w[3] = a->pp.yhi;
  if (g->valid) {
    w[0] = g->xmin;
    w[1] = g->xmax;
    w[2] = g->ymin;
    w[3] = g->ymax;
  } else if (a->pp.set_window || !(w[1] > w[0] && w[3] > w[2])) {
    w[0] = a->pp.win_xlo;
    w[1] = a->pp.win_xhi;
    w[2] = a->pp.win_ylo;
    w[3] = a->pp.win_yhi;
  }
  return w[1] > w[0] && w[3] > w[2];
}

bool app_phase_window(App *a, double w[4]) {
  if (shown_window(a, w)) return true;
  w[0] = option_value(a, "XLO"); /* XPPAUT's plot window */
  w[1] = option_value(a, "XHI");
  w[2] = option_value(a, "YLO");
  w[3] = option_value(a, "YHI");
  return w[1] > w[0] && w[3] > w[2];
}

bool app_find_equilibria(App *a, int guesses) {
  xpp_engine_api *x;
  FoundEquilibria *f = &a->found;
  const double tol = 0.001;
  double *lo, *hi;
  int n = a->nvars, i, k, count;
  bool outer, discrete;
  if (!a->model_ok || n < 1) return false;
  if (guesses < 1) guesses = 100;
  x = &a->eng->api;
  lo = malloc(sizeof(double) * (size_t)n);
  hi = malloc(sizeof(double) * (size_t)n);
  if (!lo || !hi) {
    free(lo);
    free(hi);
    return false;
  }
  /* The phase plane's window for its two variables. For the others, the
     range the last run covered, widened by a quarter on each side (the
     equilibria that matter are usually near it), else XPPAUT's default
     box. */
  for (i = 0; i < n; i++) {
    int j, k;
    lo[i] = -10;
    hi[i] = 10;
    for (j = 1; a->have_traj && j < a->traj.ncols; j++) {
      double mn, mx;
      if (SDL_strcasecmp(a->traj.names[j], a->vars[i]) != 0 || a->traj.nrows < 1) continue;
      mn = mx = a->traj.cols[j][0];
      for (k = 1; k < a->traj.nrows; k++) {
        mn = fmin(mn, a->traj.cols[j][k]);
        mx = fmax(mx, a->traj.cols[j][k]);
      }
      if (isfinite(mn) && isfinite(mx)) {
        double d = mx > mn ? 0.25 * (mx - mn) : fmax(1.0, 0.25 * fabs(mx));
        lo[i] = mn - d;
        hi[i] = mx + d;
      }
    }
  }
  if (n > 1 && a->pp.xvar != a->pp.yvar) {
    double w[4];
    if (shown_window(a, w)) {
      lo[a->pp.xvar] = w[0];
      hi[a->pp.xvar] = w[1];
      lo[a->pp.yvar] = w[2];
      hi[a->pp.yvar] = w[3];
    }
  }
  outer = echo_begin(a);
  count = x->xppe_find_equilibria(guesses, tol, lo, hi);
  if (count < 0) {
    app_log(a, "error: %s", x->xppe_error());
    echo_end(a);
    free(lo);
    free(hi);
    return false;
  }
  free_found(a);
  f->n = count;
  f->guesses = guesses;
  f->x = malloc(sizeof(double) * (size_t)(count * n + 1));
  f->re = malloc(sizeof(double) * (size_t)(count * n + 1));
  f->im = malloc(sizeof(double) * (size_t)(count * n + 1));
  f->unstable = calloc((size_t)count + 1, sizeof(int));
  if (!f->x || !f->re || !f->im || !f->unstable) {
    app_log(a, "error: not enough memory to store the equilibria.");
    free_found(a);
    free(lo);
    free(hi);
    echo_end(a);
    return false;
  }
  discrete = a->meth == 0;
  app_clear_equilibria(a);
  for (k = 0; k < count; k++) {
    double *xk = f->x + (size_t)k * n, *rk = f->re + (size_t)k * n,
           *ik = f->im + (size_t)k * n;
    x->xppe_found_equilibrium(k, xk, rk, ik);
    /* Counted as xpplab's Equilibrium.unstable_count does. */
    for (i = 0; i < n; i++)
      if (discrete ? hypot(rk[i], ik[i]) > 1 : rk[i] > 0) f->unstable[k]++;
    if (a->neq < APP_MAX_EQUILIBRIA) {
      Equilibrium *e = &a->eq[a->neq];
      memset(e, 0, sizeof *e);
      e->x = malloc(sizeof(double) * (size_t)n);
      e->re = malloc(sizeof(double) * (size_t)n);
      e->im = malloc(sizeof(double) * (size_t)n);
      if (!e->x || !e->re || !e->im) {
        free_equilibrium(e);
        app_log(a, "error: insufficient memory to plot equilibrium %d.", k + 1);
        continue;
      }
      memcpy(e->x, xk, sizeof(double) * (size_t)n);
      memcpy(e->re, rk, sizeof(double) * (size_t)n);
      memcpy(e->im, ik, sizeof(double) * (size_t)n);
      classify(a, e, n, discrete);
      a->neq++;
    }
  }
  app_log(a, "Found %d equilibri%s from %d random guesses in the box:", count,
          count == 1 ? "um" : "a", guesses);
  for (k = 0; k < a->neq; k++) {
    char line[1024];
    int m = snprintf(line, sizeof line, "  %s:", a->eq[k].kind);
    for (i = 0; i < n && m < (int)sizeof line - 40; i++)
      m += snprintf(line + m, sizeof line - m, " %s=%.6g", a->vars[i], a->eq[k].x[i]);
    app_log(a, "%s", line);
  }
  if (count > a->neq)
    app_log(a, "  ... and %d more (export them with export FILE.csv equilibria)",
            count - a->neq);
  app_status(a, "Found %d equilibri%s", count, count == 1 ? "um" : "a");
  a->show_phase = true;
  if (outer) {
    char box[4096], name[160], v[2][64];
    size_t m = 0;
    for (i = 0; i < n && m < sizeof box - 300; i++)
      m += (size_t)snprintf(box + m, sizeof box - m, "%s%s: (%s, %s)", i ? ", " : "",
                            echo_str(a->vars[i], name, sizeof name),
                            echo_num(lo[i], v[0], 64), echo_num(hi[i], v[1], 64));
    echo_line(a, "eqs = m.find_equilibria(guesses=%d, box={%s}, tol=%s)", guesses, box,
              echo_num(tol, v[0], 64));
    if (x->xppe_equilibrium_check)
      echo_line(a, "for candidate in eqs: print(candidate.kind, candidate.evidence)");
  }
  echo_end(a);
  free(lo);
  free(hi);
  return true;
}

/* ---- Nullclines ------------------------------------------------------------ */

bool app_nullclines(App *a, double xlo, double xhi, double ylo, double yhi) {
  return app_compute_nullclines(a, xlo, xhi, ylo, yhi, a->pp.grid);
}

static bool read_contours(App *a, const double w[4], int grid, int max,
                          float *x, float *y, int *nx, int *ny) {
  PhasePlane *p = &a->pp;
  xpp_engine_api *e = &a->eng->api;
  if (a->meth == 0 && e->xppe_api_version() < 38) {
    app_log(a, "error: map displacement contours require engine API 38 or later.");
    return false;
  }
  for (int k = 0; k < 2; ++k) {
    int n = e->xppe_nullcline(k, p->xvar, p->yvar, w[0], w[1], w[2], w[3],
                               grid, k ? y : x, max);
    if (n < 0) {
      app_log(a, "error: %s", e->xppe_error());
      app_status(a, "Nullcline unavailable. Check the command window.");
      return false;
    }
    if (k) *ny = n;
    else *nx = n;
  }
  return true;
}

bool app_compute_nullclines(App *a, double xlo, double xhi, double ylo, double yhi, int grid) {
  PhasePlane *p = &a->pp;
  const int max = 40000;
  if (!a->model_ok || p->xvar == p->yvar || a->nvars < 2) return false;
  if (!p->ncx) p->ncx = malloc(sizeof(float) * 4 * max);
  if (!p->ncy) p->ncy = malloc(sizeof(float) * 4 * max);
  if (!p->ncx || !p->ncy) {
    p->ncx_n = p->ncy_n = 0;
    return false;
  }
  double w[] = {xlo, xhi, ylo, yhi};
  bool valid = read_contours(a, w, grid, max, p->ncx, p->ncy, &p->ncx_n, &p->ncy_n);
  if (!valid) p->ncx_n = p->ncy_n = 0;
  /* Written once when they are switched on, not every time a pan or zoom
     computes them again. */
  if (valid && grid == p->grid && !a->echo.nc_written) {
    char x[160], y[160], n[4][64];
    if (echo_begin(a)) {
      echo_line(a, "nc = m.nullclines(%s, %s, (%s, %s), (%s, %s), grid=%d)",
                echo_str(a->vars[p->xvar], x, sizeof x),
                echo_str(a->vars[p->yvar], y, sizeof y), echo_num(xlo, n[0], 64),
                echo_num(xhi, n[1], 64), echo_num(ylo, n[2], 64),
                echo_num(yhi, n[3], 64), p->grid);
      a->echo.nc_written = true;
    }
    echo_end(a);
  }
  p->xlo = xlo;
  p->xhi = xhi;
  p->ylo = ylo;
  p->yhi = yhi;
  p->nc_dirty = false;
  p->nc_grid = grid;
  return valid;
}

/* ---- Frozen nullclines ------------------------------------------------------- */

static void free_frozen_nullclines(PhasePlane *p) {
  int k;
  for (k = 0; k < p->nfrozen; k++) {
    free(p->frozen[k].x);
    free(p->frozen[k].y);
  }
  free(p->frozen);
  p->frozen = NULL;
  p->nfrozen = 0;
  p->show_frozen = 0;
  p->play = false;
}

/* Both nullclines over window w, as XPPAUT computes them, kept as set k. */
static bool freeze_at(App *a, const double w[4], const char *label) {
  PhasePlane *p = &a->pp;
  FrozenNullclines *f;
  const int max = 40000;
  float *buf;
  int nx, ny;
  if (p->nfrozen >= APP_MAX_FROZEN_NC) {
    app_log(a, "error: %d frozen nullclines are the most kept; delete them first.",
            APP_MAX_FROZEN_NC);
    return false;
  }
  if (!p->frozen) p->frozen = calloc(APP_MAX_FROZEN_NC, sizeof *p->frozen);
  buf = malloc(sizeof(float) * 8 * max);
  if (!p->frozen || !buf) {
    free(buf);
    return false;
  }
  if (!read_contours(a, w, p->grid, max, buf, buf + 4*max, &nx, &ny)) {
    free(buf);
    return false;
  }
  f = &p->frozen[p->nfrozen];
  f->x = malloc(sizeof(float) * 4 * (size_t)(nx + 1));
  f->y = malloc(sizeof(float) * 4 * (size_t)(ny + 1));
  if (!f->x || !f->y) {
    free(f->x);
    free(f->y);
    free(buf);
    return false;
  }
  memcpy(f->x, buf, sizeof(float) * 4 * (size_t)nx);
  memcpy(f->y, buf + 4 * max, sizeof(float) * 4 * (size_t)ny);
  f->nx = nx;
  f->ny = ny;
  snprintf(f->label, sizeof f->label, "%s", label);
  p->nfrozen++;
  free(buf);
  return true;
}

/* The script's list of frozen nullclines, started once. */
static void echo_frozen_list(App *a) {
  if (!a->echo.frozen_list) echo_line(a, "frozen = []");
  a->echo.frozen_list = true;
}

static void echo_plane(App *a, const double w[4], char *buf, size_t len) {
  char x[160], y[160], n[4][64];
  snprintf(buf, len, "%s, %s, (%s, %s), (%s, %s), grid=%d",
           echo_str(a->vars[a->pp.xvar], x, sizeof x),
           echo_str(a->vars[a->pp.yvar], y, sizeof y), echo_num(w[0], n[0], 64),
           echo_num(w[1], n[1], 64), echo_num(w[2], n[2], 64), echo_num(w[3], n[3], 64),
           a->pp.grid);
}

bool app_freeze_nullclines(App *a) {
  char label[64], args[800];
  double w[4];
  bool outer, ok;
  if (!a->model_ok || a->nvars < 2 || a->pp.xvar == a->pp.yvar) return false;
  if (!app_phase_window(a, w)) return false;
  outer = echo_begin(a);
  snprintf(label, sizeof label, "#%d", a->pp.nfrozen + 1);
  ok = freeze_at(a, w, label);
  if (ok && outer) {
    echo_frozen_list(a);
    echo_plane(a, w, args, sizeof args);
    echo_line(a, "frozen.append(m.nullclines(%s))", args);
  }
  echo_end(a);
  if (ok) {
    a->pp.nullclines = true; /* to see them against the live ones */
    a->pp.nc_dirty = true;
    app_status(a, "Froze the nullclines (%d kept).", a->pp.nfrozen);
  }
  return ok;
}

bool app_freeze_nullcline_range(App *a, int par, double from, double to, int n) {
  char label[64], args[800], nm[160], num[2][64];
  double w[4], old;
  bool outer, ok = true;
  int k;
  if (!a->model_ok || a->nvars < 2 || a->pp.xvar == a->pp.yvar) return false;
  if (par < 0 || par >= a->npars || n < 1) return false;
  if (n > APP_MAX_FROZEN_NC - a->pp.nfrozen) {
    app_log(a, "error: at most %d frozen nullclines are kept.", APP_MAX_FROZEN_NC);
    return false;
  }
  if (!app_phase_window(a, w)) return false;
  outer = echo_begin(a);
  old = get_value(a, a->pars[par]);
  int before = a->pp.nfrozen;
  for (k = 0; k < n && ok; k++) {
    /* As Python computes the values the script lists. */
    double v = n > 1 ? from + (to - from) * k / (n - 1) : from;
    if (a->eng->api.xppe_set_number(a->pars[par], v) != XPPE_OK) {
      app_log(a, "error: %s", a->eng->api.xppe_error());
      ok = false;
      break;
    }
    snprintf(label, sizeof label, "%s = %g", a->pars[par], v);
    ok = freeze_at(a, w, label);
  }
  a->eng->api.xppe_set_number(a->pars[par], old);
  while (!ok && a->pp.nfrozen > before) {
    FrozenNullclines *f = &a->pp.frozen[--a->pp.nfrozen];
    free(f->x);
    free(f->y);
    memset(f, 0, sizeof *f);
  }
  if (ok && outer) {
    echo_frozen_list(a);
    echo_line(a, "nc_values = [%s + (%s - %s) * k / %d for k in range(%d)]",
              echo_num(from, num[0], 64), echo_num(to, num[1], 64), num[0],
              n > 1 ? n - 1 : 1, n);
    echo_plane(a, w, args, sizeof args);
    echo_line(a, "frozen += m.nullcline_sweep(%s, nc_values, %s)",
              echo_str(a->pars[par], nm, sizeof nm), args);
  }
  echo_end(a);
  if (ok) {
    a->pp.nullclines = true;
    a->pp.nc_dirty = true;
    app_status(a, "Froze the nullclines for %d values of %s.", n, a->pars[par]);
  }
  return ok;
}

void app_unfreeze_nullclines(App *a) {
  bool outer;
  if (a->pp.nfrozen == 0) return;
  free_frozen_nullclines(&a->pp);
  outer = echo_begin(a);
  if (outer && a->echo.frozen_list) echo_line(a, "frozen = []");
  echo_end(a);
}

/* One row per segment: the set (0 the nullclines shown, 1, 2, ... those
   frozen), which nullcline (1 the x variable's, 2 the y variable's, as
   XPPAUT's Nullcline > Save numbers them), and its two ends. */
bool app_export_nullclines_csv(App *a, const char *path) {
  PhasePlane *p = &a->pp;
  char pa[2100], args[800], num[64];
  double w[4];
  bool outer, now;
  int k, s, i;
  FILE *f;
  if (!a->model_ok || a->nvars < 2 || p->xvar == p->yvar) return false;
  now = p->nullclines && app_phase_window(a, w);
  if (!now && p->nfrozen == 0) {
    app_log(a, "error: no nullclines to save; switch them on or freeze some.");
    return false;
  }
  /* The ones shown, computed afresh over the window as the script will
     (its line is written below). */
  if (now) {
    a->echo.nc_written = true;
    if (!app_nullclines(a, w[0], w[1], w[2], w[3])) {
      a->echo.nc_written = false;
      return false;
    }
  }
  if (app_is_mat(path)) {
    static const char *const nm[6] = {"set", "nullcline", "x1", "y1", "x2", "y2"};
    double *c[6] = {0};
    int rows = 0, r = 0, q;
    bool ok = true;
    for (k = now ? -1 : 0; k < p->nfrozen; k++)
      rows += (k < 0 ? p->ncx_n : p->frozen[k].nx) + (k < 0 ? p->ncy_n : p->frozen[k].ny);
    for (i = 0; i < 6; i++) {
      c[i] = calloc((size_t)(rows > 0 ? rows : 1), sizeof(double));
      ok = ok && c[i];
    }
    for (k = now ? -1 : 0; ok && k < p->nfrozen; k++) {
      const float *seg[2] = {k < 0 ? p->ncx : p->frozen[k].x, k < 0 ? p->ncy : p->frozen[k].y};
      int cnt[2] = {k < 0 ? p->ncx_n : p->frozen[k].nx, k < 0 ? p->ncy_n : p->frozen[k].ny};
      for (s = 0; s < 2; s++)
        for (i = 0; i < cnt[s]; i++, r++) {
          c[0][r] = k + 1;
          c[1][r] = s + 1;
          for (q = 0; q < 4; q++) c[2 + q][r] = (double)seg[s][4 * i + q];
        }
    }
    ok = ok && app_write_mat(a, path, 6, nm, (const double *const *)c, rows, 0, NULL, NULL);
    for (i = 0; i < 6; i++) free(c[i]);
    if (!ok) return false;
  } else {
    if ((f = app_fopen_utf8(path, "w")) == NULL) {
      app_log(a, "error: cannot write %s", path);
      return false;
    }
    fprintf(f, "set,nullcline,x1,y1,x2,y2\n");
    for (k = now ? -1 : 0; k < p->nfrozen; k++) {
      const float *seg[2] = {k < 0 ? p->ncx : p->frozen[k].x, k < 0 ? p->ncy : p->frozen[k].y};
      int cnt[2] = {k < 0 ? p->ncx_n : p->frozen[k].nx, k < 0 ? p->ncy_n : p->frozen[k].ny};
      for (s = 0; s < 2; s++)
        for (i = 0; i < 4 * cnt[s]; i++) {
          if (i % 4 == 0) fprintf(f, "%d.0,%d.0", k + 1, s + 1);
          app_format_double(num, sizeof num, (double)seg[s][i]);
          fprintf(f, ",%s%s", num, i % 4 == 3 ? "\n" : "");
        }
    }
    fclose(f);
  }
  outer = echo_begin(a);
  if (outer) {
    echo_abs_path(path, pa, sizeof pa);
    if (now) {
      echo_plane(a, w, args, sizeof args);
      echo_line(a, "nc = m.nullclines(%s)", args);
    } else {
      echo_frozen_list(a);
    }
    echo_line(a, "xs.Table.from_nullclines(%s%s).%s(%s)",
              now ? "[nc] + frozen" : "frozen", now ? "" : ", first=1", app_table_method(path),
              echo_str(pa, args, sizeof args));
  }
  echo_end(a);
  app_log(a, "Wrote %s.", path);
  return true;
}

/* ---- AUTO -------------------------------------------------------------------- */

int app_auto_stability(const AutoUI *u, int i) {
  if (!strcmp(u->diagnostics[i].stability, "unknown")) return -1;
  return u->info[i].stable != 0;
}

void app_auto_refresh(App *a) {
  a->au.cycle_status[0] = 0;
  xpp_engine_api *x;
  int i, n;
  if (!a->model_ok) return;
  x = &a->eng->api;
  n = x->xppe_auto_count();
  free(a->au.info);
  free(a->au.diagnostics);
  free(a->au.umax);
  free(a->au.umin);
  g_figures[FIG_AUTO].valid = g_figures[FIG_AUTO2].valid = false;
  a->au.count = n;
  a->au.info = calloc((size_t)n + 1, sizeof *a->au.info);
  a->au.diagnostics = calloc((size_t)n + 1, sizeof *a->au.diagnostics);
  a->au.umax = calloc((size_t)(n + 1) * (size_t)a->nvars, sizeof(double));
  a->au.umin = calloc((size_t)(n + 1) * (size_t)a->nvars, sizeof(double));
  if (!a->au.info || !a->au.diagnostics || !a->au.umax || !a->au.umin) {
    a->au.count = 0;
    a->au.selected = -1;
    app_auto_index_views(&a->au);
    app_log(a, "Not enough memory to display the AUTO diagram.");
    return;
  }
  for (i = 0; i < n; i++) {
    AutoDiagnostic *row = &a->au.diagnostics[i];
    x->xppe_auto_point(i, &a->au.info[i]);
    row->stop = x->xppe_auto_point_termination ? x->xppe_auto_point_termination(i) : "";
    const xppe_auto_point_info *point = &a->au.info[i];
    row->two_axes = point->two_parameter && x->xppe_auto_parameter_name(point->par2_slot);
    row->restart = x->xppe_auto_point_restart && point->label && point->two_parameter
                     ? x->xppe_auto_point_restart(i) : "";
    if (x->xppe_auto_point_stability) {
      row->stability = x->xppe_auto_point_stability(i);
    } else {
      /* Older libraries still return the measured spectrum. Use the
         plot buffers as scratch before filling them with the extrema. */
      const xppe_auto_point_info *p = &a->au.info[i];
      double *re = a->au.umax + (size_t)i * a->nvars;
      double *im = a->au.umin + (size_t)i * a->nvars;
      bool known = !p->two_parameter && strcmp(p->type_name, "MX") &&
                   x->xppe_auto_point_data(i, XPPE_AUTO_EIG_RE, re, a->nvars) == a->nvars &&
                   x->xppe_auto_point_data(i, XPPE_AUTO_EIG_IM, im, a->nvars) == a->nvars;
      for (int j = 0; known && j < a->nvars; ++j)
        known = isfinite(re[j]) && isfinite(im[j]);
      row->stability = known ? (p->stable ? "stable" : "unstable") : "unknown";
    }
    if (!point->periodic && !point->two_parameter && x->xppe_api_version() >= 37) {
      double b[XPPE_HW_FIELDS];
      if (x->xppe_auto_point_data(i, XPPE_AUTO_HB_WINDOW, b, XPPE_HW_FIELDS) == XPPE_HW_FIELDS) {
        row->crossing_first = (int)b[XPPE_HW_FIRST] + 1;
        row->crossing_label = (int)b[XPPE_HW_LABEL];
        row->crossing_pairs = (int)b[XPPE_HW_PAIRS];
      }
    }
    if (point->periodic) {
      if (x->xppe_api_version() >= 36) {
        double f[XPPE_FL_COUNT], ready = 0.;
        row->has_floquet = x->xppe_auto_point_data(i, XPPE_AUTO_FLOQUET, f,
                                                    XPPE_FL_COUNT) == XPPE_FL_COUNT;
        row->floquet_flags = row->has_floquet ? (int)f[XPPE_FL_FLAGS] : XPPE_FL_MISSING;
        if (row->floquet_flags) row->stability = "unknown";
        if (point->label && row->has_floquet)
          row->can_prepare = x->xppe_auto_point_data(i, XPPE_AUTO_PHASE_READY, &ready, 1) == 1 && ready > 0;
      } else {
        row->can_prepare = !strcmp(row->stability, "stable");
      }
    }
    x->xppe_auto_point_data(i, XPPE_AUTO_UMAX, a->au.umax + (size_t)i * a->nvars,
                            a->nvars);
    x->xppe_auto_point_data(i, XPPE_AUTO_UMIN, a->au.umin + (size_t)i * a->nvars,
                            a->nvars);
  }
  if (a->au.selected >= n) a->au.selected = -1;
  app_auto_index_views(&a->au);
}

bool app_auto_push_settings(App *a) {
  xpp_engine_api *x = &a->eng->api;
  const char *second =
      a->au.second_par >= 0 ? a->pars[a->au.second_par] : NULL;
  if (a->au.main_par < 0) {
    app_log(a, "error: AUTO needs a parameter to vary.");
    return false;
  }
  /* Check the whole form before changing even the parameter slots. */
  for (int i = 0; i < N_AUTO_FIELDS; i++) {
    const AutoField *f = &auto_fields[i];
    const char *why = xppe_auto_setting_issue(f->key, auto_field_value(&a->au.num, f), f->count);
    if (why) {
      app_log(a, "error: AUTO %s %s", f->key, why);
      return false;
    }
  }
  if (x->xppe_auto_parameters(a->pars[a->au.main_par], second) != XPPE_OK) {
    app_log(a, "error: AUTO: %s", x->xppe_error());
    return false;
  }
  for (int i = 0; i < N_AUTO_FIELDS; i++) {
    const AutoField *f = &auto_fields[i];
    if (x->xppe_auto_set(f->key, auto_field_value(&a->au.num, f)) != XPPE_OK) {
      app_log(a, "error: %s", x->xppe_error());
      return false;
    }
  }
  return true;
}

/* Before an AUTO action: the parameters and numerics that
   app_auto_push_settings() is about to give the engine, where they differ
   from what it holds (the script's model holds the same). */
static void echo_auto_setup(App *a) {
  xpp_engine_api *x = &a->eng->api;
  const char *main, *second, *m1, *m2;
  char line[1200], name[2][160], num[64], low[16];
  size_t k = 0;
  int i, j;
  if (a->au.main_par < 0) return;
  main = a->pars[a->au.main_par];
  second = a->au.second_par >= 0 ? a->pars[a->au.second_par] : NULL;
  m1 = x->xppe_auto_parameter_name(x->xppe_auto_main_slot(0));
  m2 = x->xppe_auto_parameter_name(x->xppe_auto_main_slot(1));
  if (!m1 || SDL_strcasecmp(m1, main) != 0 ||
      (second && (!m2 || SDL_strcasecmp(m2, second) != 0))) {
    echo_str(main, name[0], sizeof name[0]);
    if (second)
      echo_line(a, "m.auto.parameters(%s, %s)", name[0],
                echo_str(second, name[1], sizeof name[1]));
    else
      echo_line(a, "m.auto.parameters(%s)", name[0]);
  }
  for (i = 0; i < N_AUTO_FIELDS; i++) {
    const AutoField *f = &auto_fields[i];
    double now = 0, want = auto_field_value(&a->au.num, f);
    x->xppe_auto_get(f->key, &now);
    if (now == want) continue;
    for (j = 0; f->key[j] && j < 15; j++) low[j] = (char)tolower((unsigned char)f->key[j]);
    low[j] = '\0';
    if (f->count)
      snprintf(num, sizeof num, "%d", (int)want);
    else
      echo_num(want, num, sizeof num);
    k += (size_t)snprintf(line + k, sizeof line - k, "%s%s=%s", k ? ", " : "", low, num);
  }
  if (k) echo_line(a, "m.auto.set(%s)", line);
}

/* The name xpplab's Auto.continue_from() gives the action of a key. */
static const char *auto_action(const char *type, const char *key) {
  static const struct { const char *key, *name; } names[] = {
      {"p", "periodic"}, {"t", "two-parameter"}, {"s", "switch"},
      {"d", "doubling"}, {"f", "fixed-period"},  {"e", "extend"}, {"n", "new"},
      {"resume", "resume"}};
  size_t i;
  /* From a fold, AUTO follows it in two parameters whatever the key. */
  if (strcmp(type, "LP") == 0) return "two-parameter";
  for (i = 0; i < sizeof names / sizeof names[0]; i++)
    if (strcmp(key, names[i].key) == 0) return names[i].name;
  /* "": a fold's two-parameter curve, or an ordinary point's branch */
  return strcmp(type, "LP") == 0 ? "two-parameter" : "extend";
}

static void report_auto(App *a, int before) {
  int i, specials = 0;
  /* AUTO's code ended its run where XPPAUT itself would have closed (see
     go_go_auto_guarded() in the engine): say so. */
  if (strstr(a->eng->api.xppe_log(), "AUTO stopped here"))
    app_log(a, "AUTO stopped early: it met a singular matrix (at a branch "
               "point, or where steady states are not isolated), where "
               "XPPAUT itself would have closed. The points so far are kept.");
  for (i = before; i < a->au.count; i++) {
    xppe_auto_point_info *p = &a->au.info[i];
    const AutoDiagnostic *row = &a->au.diagnostics[i];
    if (row->stop[0])
      app_log(a, "  Branch %d, %s #%d at %s = %.9g: %s", p->branch,
              p->type_name, p->label, a->eng->api.xppe_auto_parameter_name(p->par1_slot),
              p->par1, row->stop);
    if (p->label && p->type_name[0] && strcmp(p->type_name, "EP") != 0) {
      if (specials < 12)
        app_log(a, "  %-2s #%d at %s = %.6g (%s%s)", p->type_name, p->label,
                a->eng->api.xppe_auto_parameter_name(p->par1_slot), p->par1,
                row->stability,
                p->periodic ? " periodic orbit" : " steady state");
      specials++;
    }
  }
  if (specials > 12) app_log(a, "  ... and %d more special points", specials - 12);
  app_log(a, "AUTO computed %d points.", a->au.count - before);
  if (a->au.count > before)
    a->au.focus_plane = a->au.diagnostics[a->au.count - 1].two_axes ? 2 : 1;
  if (a->eng->api.xppe_auto_termination)
    app_log(a, "AUTO termination: %s", a->eng->api.xppe_auto_termination());
}

static bool auto_start(App *a, bool cycle);

bool app_auto_equilibria(App *a) {
  bool outer, ok;
  char name[160];
  if (!a->model_ok) return false;
  outer = echo_begin(a);
  if (outer) echo_auto_setup(a);
  ok = auto_start(a, false);
  if (outer && ok)
    echo_line(a, "m.auto.equilibria(%s)",
              echo_str(a->pars[a->au.main_par], name, sizeof name));
  echo_end(a);
  return ok;
}

bool app_auto_cycle(App *a) {
  double seed[XPPE_SEED_COUNT];
  char name[160];
  if (!a->model_ok) return false;
  xpp_engine_api *x = &a->eng->api;
  if (!x->xppe_auto_seed) {
    app_log(a, "error: starting a cycle from a trajectory needs engine API 37.");
    return false;
  }
  if (a->au.main_par < 0) {
    app_log(a, "error: AUTO needs a parameter to vary.");
    return false;
  }
  /* Recompute from the visible controls. The engine's last table may
     belong to an analysis, or to an older parameter or IC selection. */
  a->au.cycle_status[0] = 0;
  if (!app_run(a)) return false;
  if (x->xppe_auto_seed(seed, XPPE_SEED_COUNT) != XPPE_OK) {
    snprintf(a->au.cycle_status, sizeof a->au.cycle_status, "%s", x->xppe_error());
    app_log(a, "error: AUTO: %s", a->au.cycle_status);
    app_status(a, "%s", a->au.cycle_status);
    return false;
  }
  bool outer = echo_begin(a);
  if (outer) echo_auto_setup(a);
  bool ok = auto_start(a, true);
  if (ok) {
    snprintf(a->au.cycle_status, sizeof a->au.cycle_status,
             "Initial guess: %d samples, T=%.9g. Largest endpoint gap %.5g%% of the %s range.",
             (int)seed[XPPE_SEED_SAMPLES], seed[XPPE_SEED_PERIOD],
             100. * seed[XPPE_SEED_CLOSURE], a->vars[(int)seed[XPPE_SEED_COLUMN] - 1]);
    app_log(a, "%s", a->au.cycle_status);
    if (outer) {
      echo_line(a, "seed = m.auto.cycle_seed()");
      echo_line(a, "m.auto.start(\"periodic\", %s)",
                echo_str(a->pars[a->au.main_par], name, sizeof name));
    }
  }
  echo_end(a);
  return ok;
}

static bool auto_start(App *a, bool cycle) {
  xpp_engine_api *x;
  int before, rc;
  if (!a->model_ok || !app_auto_push_settings(a)) return false;
  x = &a->eng->api;
  /* Only a steady start may replace the state with an equilibrium. */
  if (!cycle) {
    double *g = malloc(sizeof(double) * (size_t)a->nvars);
    double *re = malloc(sizeof(double) * (size_t)a->nvars);
    double *im = malloc(sizeof(double) * (size_t)a->nvars);
    int i;
    if (!g || !re || !im) {
      free(g);
      free(re);
      free(im);
      app_log(a, "error: not enough memory to find an initial equilibrium for AUTO.");
      return false;
    }
    memcpy(g, a->ic, sizeof(double) * (size_t)a->nvars);
    if (x->xppe_equilibrium(g, re, im) == XPPE_OK)
      for (i = 0; i < a->nvars; i++) x->xppe_set_number(a->vars[i], g[i]);
    else
      app_log(a, "AUTO: no steady state was found near the initial values "
                 "(Newton's method did not converge); AUTO starts from them "
                 "anyway.");
    free(g);
    free(re);
    free(im);
  }
  x->xppe_auto_ungrab();
  before = x->xppe_auto_count();
  app_log(a, "AUTO: %s as %s varies ...", cycle ? "periodic orbits" : "steady states",
          a->pars[a->au.main_par]);
  if ((rc = x->xppe_auto_run(cycle ? "p" : "s")) != XPPE_OK) {
    app_log(a, "error: AUTO: %s", x->xppe_error());
    if (rc == XPPE_ERR_FATAL)
      recover_engine(a, "AUTO");
    else
      app_auto_refresh(a);
    return false;
  }
  app_auto_refresh(a);
  app_refresh_values(a);
  report_auto(a, before);
  /* Stopped at once without converging: say why and what to try. */
  if (a->au.count - before <= 3 && a->au.count > before &&
      strcmp(a->au.info[a->au.count - 1].type_name, "MX") == 0) {
    if (cycle)
      app_log(a, "AUTO did not correct the initial orbit. Check the period and initial state, "
                 "then refine the trajectory step and the AUTO mesh.");
    else
      app_log(a, "AUTO stopped at once (MX: no convergence). It follows a "
               "steady state, so it must start from one: run the model until "
               "it settles, take its end as the initial values (ic last, or "
               "I L), and try again. If no steady state can be found at all, "
               "the model's steady states may not be isolated: some variables "
               "(a position, a running total) can rest at any value, and AUTO "
               "cannot follow such steady states.");
  }
  app_status(a, "AUTO: %d points", a->au.count);
  return true;
}

int app_auto_actions(App *a, int point, const char **labels, const char **keys,
                     int max) {
  xppe_auto_point_info *p;
  const char *t;
  int n = 0;
#define ADD(l, k)                                                          \
  if (n < max) {                                                           \
    labels[n] = l;                                                         \
    keys[n] = k;                                                           \
    n++;                                                                   \
  }
  if (point < 0 || point >= a->au.count) return 0;
  p = &a->au.info[point];
  t = p->type_name;
  if (!p->label || !strcmp(t, "MX")) return 0;
  if (p->two_parameter) {
    const char *family = a->au.diagnostics[point].restart;
    if (!strcmp(family, "hopf-curve")) {
      ADD("Resume the Hopf curve", "resume");
    } else if (!strcmp(family, "fold-curve")) {
      ADD("Resume the fold of equilibria", "resume");
    } else if (!strcmp(family, "cycle-fold-curve")) {
      ADD("Resume the fold of cycles", "resume");
    } else if (!strcmp(family, "fixed-period")) {
      ADD("Resume at fixed period", "resume");
    }
  } else if (strcmp(t, "HB") == 0) {
    ADD("Periodic orbits from this Hopf point", "p");
    ADD("Two-parameter curve of Hopf points", "t");
    ADD("Extend the steady-state branch", "e");
  } else if (strcmp(t, "LP") == 0) {
    ADD("Two-parameter curve of folds", "");
  } else if (strcmp(t, "BP") == 0) {
    /* At a branch point of steady states (AUTO's type 1) AUTO has followed
       the other branch already, in the run that found it; switch would
       retrace this one. It is for branch points of orbits and BVPs (6). */
    if (p->type % 10 != 1) ADD("Switch to the other branch", "s");
    ADD("Extend this branch", "e");
    ADD("Two-parameter curve of branch points", "t");
  } else if (strcmp(t, "PD") == 0) {
    ADD("Period-doubled branch", "d");
    ADD("Continue at fixed period", "f");
    ADD("Two-parameter curve of period doublings", "t");
    ADD("Extend this branch", "e");
  } else if (strcmp(t, "TR") == 0) {
    ADD("Two-parameter curve of torus points", "t");
    ADD("Continue at fixed period", "f");
    ADD("Extend this branch", "e");
  } else if (p->periodic) {
    ADD("Extend the branch of periodic orbits", "e");
    ADD("Continue at fixed period", "f");
  } else {
    ADD("Extend the steady-state branch", "");
  }
#undef ADD
  return n;
}

static bool auto_continue(App *a, int point, const char *key);

bool app_auto_continue(App *a, int point, const char *key) {
  bool outer, ok;
  char type[16], name[2][160];
  const char *action;
  int label;
  if (!a->model_ok || point < 0 || point >= a->au.count) return false;
  /* The point's array is rebuilt by the run: keep what the line needs. */
  label = a->au.info[point].label;
  snprintf(type, sizeof type, "%s", a->au.info[point].type_name);
  action = auto_action(type, key);
  if (!label || !strcmp(type, "MX")) {
    app_log(a, "error: choose a converged, labelled AUTO point to continue.");
    return false;
  }
  if ((!strcmp(action, "two-parameter") || !strcmp(action, "fixed-period")) &&
      (a->au.second_par < 0 || a->au.main_par == a->au.second_par)) {
    app_log(a, "error: two-parameter continuation needs two distinct parameters");
    return false;
  }
  const char *labels[8], *keys[8];
  int nkeys = app_auto_actions(a, point, labels, keys, 8);
  /* Give steady BP switches their specific explanation in auto_continue. */
  bool allowed = !a->au.info[point].two_parameter && !strcmp(type, "BP") && !strcmp(key, "s");
  for (int i = 0; i < nkeys; ++i)
    if (!strcmp(keys[i], key)) allowed = true;
  if (!allowed) {
    app_log(a, "error: %s is unavailable from %s #%d. See help auto from.",
            action, type[0] ? type : "point", label);
    return false;
  }
  const char *recorded = a->eng->api.xppe_auto_parameter_name(a->au.info[point].par1_slot);
  bool resume = !strcmp(key, "resume");
  int old_main = a->au.main_par, old_second = a->au.second_par;
  if (resume) {
    const char *other = a->eng->api.xppe_auto_parameter_name(a->au.info[point].par2_slot);
    int first = recorded ? app_find_par(a, recorded) : -1;
    int second = other ? app_find_par(a, other) : -1;
    if (first < 0 || second < 0 || first == second) {
      app_log(a, "error: the stored curve has no distinct continuation axes.");
      return false;
    }
    a->au.main_par = first;
    a->au.second_par = second;
  }
  bool changed_axis = recorded && a->au.main_par >= 0 &&
                      SDL_strcasecmp(recorded, a->pars[a->au.main_par]) != 0;
  outer = echo_begin(a);
  if (outer && label) echo_auto_setup(a);
  ok = auto_continue(a, point, key);
  if (resume && !ok && a->model_ok) {
    a->au.main_par = old_main;
    a->au.second_par = old_second;
  }
  if (outer && ok) {
    if ((resume || !strcmp(action, "two-parameter") || !strcmp(action, "fixed-period")) &&
        a->au.second_par >= 0)
      echo_line(a, "m.auto.continue_from(%d, \"%s\", parameter=%s, second=%s)",
                label, action, echo_str(a->pars[a->au.main_par], name[0], sizeof name[0]),
                echo_str(a->pars[a->au.second_par], name[1], sizeof name[1]));
    else if (changed_axis)
      echo_line(a, "m.auto.continue_from(%d, \"%s\", parameter=%s)", label, action,
                echo_str(a->pars[a->au.main_par], name[0], sizeof name[0]));
    else
      echo_line(a, "m.auto.continue_from(%d, \"%s\")", label, action);
  }
  echo_end(a);
  return ok;
}

static bool auto_continue(App *a, int point, const char *key) {
  xpp_engine_api *x;
  xppe_auto_point_info *p;
  int before, rc;
  if (!a->model_ok || point < 0 || point >= a->au.count) return false;
  p = &a->au.info[point];
  if (!p->label) {
    app_log(a, "AUTO: only labelled points can be continued; pick a point "
               "with a number.");
    return false;
  }
  if (strcmp(key, "s") == 0 && p->type % 10 == 1) {
    app_log(a, "error: %s #%d is a branch point of steady states: AUTO follows the "
              "other branch of such a point by itself, in the run that finds it, "
              "and switch would only retrace this one. If the other branch is "
              "missing, the run met more branch points than AUTO follows (MXBF, "
              "5 a run): m.auto.set(mxbf=10) in Python follows more.",
            p->type_name, p->label);
    return false;
  }
  if (!app_auto_push_settings(a)) return false;
  x = &a->eng->api;
  if (x->xppe_auto_grab(p->label) != XPPE_OK) {
    app_log(a, "error: AUTO: %s", x->xppe_error());
    return false;
  }
  before = x->xppe_auto_count();
  app_log(a, "AUTO: continuing from %s #%d ...",
          p->type_name[0] ? p->type_name : "point", p->label);
  if ((rc = x->xppe_auto_run(key)) != XPPE_OK) {
    app_log(a, "error: AUTO: %s", x->xppe_error());
    if (rc == XPPE_ERR_FATAL)
      recover_engine(a, "AUTO");
    else
      app_auto_refresh(a);
    return false;
  }
  app_auto_refresh(a);
  app_refresh_values(a);
  report_auto(a, before);
  app_status(a, "AUTO: %d points in the diagram", a->au.count);
  return true;
}

void app_auto_reset(App *a) {
  bool outer;
  if (!a->model_ok) return;
  outer = echo_begin(a);
  a->eng->api.xppe_auto_reset();
  if (outer) echo_line(a, "m.auto.reset()");
  echo_end(a);
  a->au.selected = -1;
  app_auto_refresh(a);
  app_log(a, "AUTO: diagram cleared.");
}

/* AUTO > File > Save diagram, Load diagram and Import orbit (the engine's
   xppe_auto_save, _load and _orbit). */
bool app_auto_save(App *a, const char *path) {
  char p[2100], q[2200];
  bool outer;
  if (!a->model_ok) return false;
  echo_abs_path(path, p, sizeof p);
  outer = echo_begin(a);
  if (a->eng->api.xppe_auto_save(p) != XPPE_OK) {
    app_log(a, "error: %s", a->eng->api.xppe_error());
    echo_end(a);
    return false;
  }
  if (outer) echo_line(a, "m.auto.save(%s)", echo_str(p, q, sizeof q));
  echo_end(a);
  app_log(a, "Saved the bifurcation diagram (%d points) to %s", a->au.count, p);
  app_status(a, "Saved the diagram to %s", p);
  return true;
}

bool app_auto_load(App *a, const char *path) {
  char p[2100], q[2200];
  bool outer;
  if (!a->model_ok) return false;
  echo_abs_path(path, p, sizeof p);
  outer = echo_begin(a);
  if (a->eng->api.xppe_auto_load(p) != XPPE_OK) {
    app_log(a, "error: %s", a->eng->api.xppe_error());
    echo_end(a);
    return false;
  }
  const char *report = a->eng->api.xppe_log();
  bool legacy = strstr(report, "Legacy AUTO file:") != NULL;
  bool inspection = strstr(report, "Inspection only:") != NULL;
  if (outer) echo_line(a, "m.auto.load(%s)", echo_str(p, q, sizeof q));
  echo_end(a);
  a->au.selected = -1;
  app_auto_refresh(a);
  read_auto_settings(a); /* the file brings AUTO's settings too */
  a->show_auto = true;
  app_log(a, "Loaded a bifurcation diagram of %d points from %s.", a->au.count, p);
  if (legacy)
    app_log(a, "Legacy AUTO file: verify the source and settings before using its results.");
  if (inspection)
    app_log(a, "Inspection only: parameter slots or restart data are missing. "
               "Reset the diagram before a new calculation.");
  app_status(a, "%d diagram points%s", a->au.count,
             inspection ? " (inspection only)" : legacy ? " (check source and settings)" : "");
  return true;
}

bool app_auto_orbit(App *a, int point) {
  int label;
  bool outer;
  if (!a->model_ok || point < 0 || point >= a->au.count) return false;
  label = a->au.info[point].label;
  outer = echo_begin(a);
  if (a->eng->api.xppe_auto_orbit(label) != XPPE_OK) {
    app_log(a, "error: %s", a->eng->api.xppe_error());
    echo_end(a);
    return false;
  }
  if (outer) echo_line(a, "sol = m.auto.orbit(%d)", label);
  echo_end(a);
  if (a->keep_curves && a->have_traj) app_freeze(a);
  app_fetch_current(a);
  app_log(a, "The periodic orbit at point %d is now the run: one period, %d "
             "points.", label, a->traj.nrows);
  app_status(a, "Showing the orbit at point %d", label);
  return true;
}

bool app_auto_double_zero(App *a, int point) {
  double r[XPPE_DZ_COUNT];
  if (!a->model_ok || point < 0 || point >= a->au.count) return false;
  if (a->eng->api.xppe_auto_point_data(point, XPPE_AUTO_DOUBLE_ZERO, r, XPPE_DZ_COUNT) != XPPE_DZ_COUNT) {
    app_log(a, "error: %s", a->eng->api.xppe_error());
    return false;
  }
  const xppe_auto_point_info *p = &a->au.info[point];
  a->au.estimate_row = point + 1;
  memcpy(a->au.estimate, r, sizeof r);
  a->au.selected = point;
  a->au.view_row[1] = point + 1;
  a->au.only[1] = 0;
  a->au.focus_plane = 2;
  a->show_auto = true;
  snprintf(a->focus, sizeof a->focus, "auto");
  ++a->fit_serial;
  g_figures[FIG_AUTO2].valid = false;
  const char *classification = r[XPPE_DZ_CANDIDATE] ? "BT candidate" : "unresolved";
  const char *first = a->eng->api.xppe_auto_parameter_name(p->par1_slot);
  const char *second = a->eng->api.xppe_auto_parameter_name(p->par2_slot);
  app_log(a, "Double zero from #%d: %s, %s=%.12g, %s=%.12g", p->label, classification,
          first, r[XPPE_DZ_PAR1], second, r[XPPE_DZ_PAR2]);
  app_log(a, "  %s=%.12g, %s=%.12g, residual=%.3g, trace=%.3g, det=%.3g",
          a->vars[0], r[XPPE_DZ_X], a->vars[1], r[XPPE_DZ_Y], r[XPPE_DZ_RESIDUAL],
          r[XPPE_DZ_TRACE], r[XPPE_DZ_DETERMINANT]);
  app_log(a, "  a=%.9g (resolution %.3g), b=%.9g (resolution %.3g), reciprocal condition=%.3g (resolution %.3g)",
          r[XPPE_DZ_A], r[XPPE_DZ_A_RESOLUTION], r[XPPE_DZ_B], r[XPPE_DZ_B_RESOLUTION],
          r[XPPE_DZ_REGULARITY], r[XPPE_DZ_REGULARITY_RESOLUTION]);
  app_log(a, "  %.0f Hopf points to omega=%.6g, predictor spread=%.3g, correction=%.3g, step spread=%.3g",
          r[XPPE_DZ_ROWS], r[XPPE_DZ_OMEGA], r[XPPE_DZ_PREDICTION_SPREAD],
          r[XPPE_DZ_CORRECTION], r[XPPE_DZ_STEP_SPREAD]);
  app_log(a, "  Local estimate only. Verify independently. AUTO labels and stopping conditions are unchanged.");
  app_status(a, "Double zero: %s. See the command window.", classification);
  bool outer = echo_begin(a);
  if (outer) echo_line(a, "estimate = m.auto.double_zero(%d)", p->label);
  echo_end(a);
  return true;
}

bool app_auto_hopf_criticality(App *a, int point) {
  double r[XPPE_HOPF_COUNT];
  if (!a->model_ok || point < 0 || point >= a->au.count) return false;
  if (a->eng->api.xppe_auto_point_data(point, XPPE_AUTO_HOPF, r, XPPE_HOPF_COUNT) != XPPE_HOPF_COUNT) {
    app_log(a, "error: %s", a->eng->api.xppe_error());
    return false;
  }
  int label = a->au.info[point].label;
  const char *classification = r[XPPE_HOPF_SIGN] < 0 ? "supercritical" :
                               r[XPPE_HOPF_SIGN] > 0 ? "subcritical" : "unresolved";
  app_log(a, "HB %d %s, omega=%.10g, l1=%.10g, sign resolution=%.4g",
          label, classification, r[XPPE_HOPF_OMEGA], r[XPPE_HOPF_L1], r[XPPE_HOPF_RESOLUTION]);
  for (int j = 0; j < 2; ++j)
    app_log(a, "%s  q=%.8g%+.8gi  p=%.8g%+.8gi", a->vars[j],
            r[XPPE_HOPF_Q_RE+j], r[XPPE_HOPF_Q_IM+j], r[XPPE_HOPF_P_RE+j], r[XPPE_HOPF_P_IM+j]);
  app_status(a, "HB %d %s, l1=%.6g", label, classification, r[XPPE_HOPF_L1]);
  bool outer = echo_begin(a);
  if (outer) echo_line(a, "criticality = m.auto.hopf_criticality(%d)", label);
  echo_end(a);
  return true;
}

bool app_auto_prepare_cycle(App *a, int point, int intervals) {
  if (!a->model_ok || point < 0 || point >= a->au.count) return false;
  int label = a->au.info[point].label;
  bool outer = echo_begin(a);
  if (a->eng->api.xppe_auto_prepare_cycle(label, intervals) != XPPE_OK) {
    app_log(a, "error: %s", a->eng->api.xppe_error());
    echo_end(a);
    return false;
  }
  if (outer) echo_line(a, "sol = m.auto.prepare_cycle(%d, intervals=%d)", label, intervals);
  echo_end(a);
  if (a->keep_curves && a->have_traj) app_freeze(a);
  app_refresh_values(a);
  app_fetch_current(a);
  app_log(a, "Prepared AUTO point %d as a uniformly sampled cycle (%d rows). "
             "The branch parameters and output step are active. Use `prc stored` "
             "to compute its phase response.", label, a->traj.nrows);
  app_status(a, "Prepared phase cycle at AUTO label %d", label);
  return true;
}

/* ---- Files and settings -------------------------------------------------- */

bool app_is_mat(const char *path) {
  size_t n = strlen(path);
  return n > 4 && SDL_strcasecmp(path + n - 4, ".mat") == 0;
}

const char *app_table_method(const char *path) { return app_is_mat(path) ? "to_mat" : "to_csv"; }

bool app_write_mat(App *a, const char *path, int ncols, const char *const *names,
                   const double *const *cols, int nrows, int nparams,
                   const char *const *pnames, const double *pvalues) {
  int rc = a->eng ? a->eng->api.xppe_write_mat(path, ncols, names, cols, nrows, nparams,
                                               pnames, pvalues)
                  : XPPE_ERR_STATE;
  if (rc != XPPE_OK) {
    app_log(a, "error: cannot write %s", path);
    return false;
  }
  return true;
}

/* A table as a .mat file: a run (it has parameter values) with its time
   called t and a params struct, any other table just its columns. */
static bool write_mat_table(App *a, const char *path, const Trajectory *t) {
  const char **names = calloc((size_t)(t->ncols + 1), sizeof *names);
  const char **pnames = calloc((size_t)(t->npar + 1), sizeof *pnames);
  int j;
  bool ok;
  if (!names || !pnames) {
    free(names);
    free(pnames);
    return false;
  }
  for (j = 0; j < t->ncols; j++) names[j] = t->names[j];
  if (t->par && t->ncols > 0 && strcmp(names[0], "T") == 0) names[0] = "t";
  for (j = 0; j < t->npar; j++) pnames[j] = a->pars[j];
  ok = app_write_mat(a, path, t->ncols, names, (const double *const *)t->cols, t->nrows,
                     t->par ? t->npar : 0, pnames, t->par);
  free(names);
  free(pnames);
  if (ok) app_log(a, "Exported %d rows to %s", t->nrows, path);
  return ok;
}

/* A table as CSV: a header of names, then rows of exact numbers. */
bool app_write_table(App *a, const char *path, const Trajectory *t) {
  if (app_is_mat(path)) return write_mat_table(a, path, t);
  return app_write_csv_table(a, path, t, false);
}

bool app_write_csv_table(App *a, const char *path, const Trajectory *t, bool python_floats) {
  FILE *f;
  char num[40];
  int i, j;
  bool lf = python_floats || (t == &a->an.res && a->an.res_tool == AN_TOOLBOX);
  f = app_fopen_utf8(path, lf ? "wb" : "w");
  if (!f) {
    app_log(a, "error: cannot write %s", path);
    return false;
  }
  for (j = 0; j < t->ncols; j++) fprintf(f, "%s%s", j ? "," : "", t->names[j]);
  fputc('\n', f);
  for (i = 0; i < t->nrows; i++) {
    for (j = 0; j < t->ncols; j++) {
      if (python_floats) echo_num(t->cols[j][i], num, sizeof num);
      else app_format_double(num, sizeof num, t->cols[j][i]);
      fprintf(f, "%s%s", j ? "," : "", num);
    }
    fputc('\n', f);
  }
  bool failed = ferror(f) != 0;
  if (fclose(f) || failed) {
    app_log(a, "error: could not finish writing %s", path);
    return false;
  }
  app_log(a, "Exported %d rows to %s", t->nrows, path);
  return true;
}

/* The line that writes the same file from the script. */
static void echo_export(App *a, const char *what, const char *path) {
  char p[2100], q[2200];
  if (!echo_begin(a)) {
    echo_end(a);
    return;
  }
  echo_abs_path(path, p, sizeof p);
  echo_line(a, "%s.%s(%s)", what, app_table_method(path), echo_str(p, q, sizeof q));
  echo_end(a);
}

/* XPPAUT's output.dat: every column, 8 significant digits, no header, as
   xppaut -silent and Trajectory.save() write it. */
static bool write_dat(App *a, const char *path, const Trajectory *t) {
  FILE *f = app_fopen_utf8(path, "w");
  int i, j;
  if (!f) {
    app_log(a, "error: cannot write %s", path);
    return false;
  }
  for (i = 0; i < t->nrows; i++)
    for (j = 0; j < t->ncols; j++)
      fprintf(f, j + 1 < t->ncols ? "%.8g " : "%.8g\n", t->cols[j][i]);
  fclose(f);
  app_log(a, "Exported %d rows to %s (XPPAUT's format)", t->nrows, path);
  return true;
}

bool app_export_csv(App *a, const char *path) {
  size_t n = strlen(path);
  bool dat = n > 4 && SDL_strcasecmp(path + n - 4, ".dat") == 0;
  if (!a->have_traj) {
    app_log(a, "error: there is no run to export");
    return false;
  }
  if (!(dat ? write_dat(a, path, &a->traj) : app_write_table(a, path, &a->traj))) return false;
  if (dat) {
    char p[2100], q[2200];
    if (echo_begin(a)) {
      echo_abs_path(path, p, sizeof p);
      echo_line(a, "sol.save(%s)", echo_str(p, q, sizeof q));
    }
    echo_end(a);
  } else {
    echo_export(a, "sol", path);
  }
  return true;
}

bool app_export_locus_csv(App *a, const char *path) {
  if (!app_write_locus_csv(a, path)) return false;
  echo_export(a, "rl", path);
  return true;
}

bool app_export_analysis_csv(App *a, const char *path) {
  if (a->an.have && a->an.res_tool == AN_LINEARIZE) {
    if (!app_export_linear_csv(a, path)) return false;
    echo_export(a, "lin", path);
    return true;
  }
  if (!a->an.have || !a->echo.table[0]) {
    app_log(a, "error: there is no Analysis result to export (statistics and "
               "fits are shown in the command window)");
    return false;
  }
  if (!app_write_table(a, path, &a->an.res)) return false;
  echo_export(a, a->echo.table, path);
  return true;
}

bool app_export_range_evidence(App *a, const char *path) {
  const SweepUI *s = &a->sw;
  if (s->result_mode != SWEEP_EQUILIBRIA || s->eqt.ncols <= a->nvars + 3 ||
      !s->eqt.nrows || a->echo.sweep_mode != SWEEP_EQUILIBRIA) {
    app_log(a, "error: compute a range of equilibria with engine API 34 or later first.");
    return false;
  }
  if (!app_write_table(a, path, &s->eqt)) return false;
  echo_export(a, "eq_sweep", path);
  return true;
}

bool app_export_range_csv(App *a, const char *path) {
  SweepUI *s = &a->sw;
  Trajectory t;
  char names[4][APP_NAME_LEN], p[2100], q[2200], nm[160];
  double *c[4], *pv;
  bool ok;
  int kind, i;
  if (s->overlay || s->n <= 0 || a->echo.sweep_mode < 0) {
    app_log(a, "error: export a Range that measures a variable or the "
               "Liapunov exponent (a Range that keeps the runs has no table)");
    return false;
  }
  if (s->result_mode == SWEEP_EQUILIBRIA) {
    t = s->eqt;
    t.ncols = a->nvars + 3; /* Keep the established CSV and MAT columns. */
    if (!app_write_table(a, path, &t)) return false;
    echo_export(a, s->eqt.ncols > t.ncols ? "eq_sweep.raw" : "eq_sweep", path);
    return true;
  }
  /* One row per run, in the order run: the swept value or values, then
     the measure. A grid's rows go through the first value for each of the
     second's. */
  memset(&t, 0, sizeof t);
  /* A stopped grid is a list of the evaluated coordinates. */
  kind = s->result_kind == 2 && s->n < s->n1 * s->n2 ? 1 : s->result_kind;
  snprintf(names[0], APP_NAME_LEN, "%s", a->echo.sweep_name);
  c[0] = s->x;
  t.ncols = 1;
  if (kind) {
    snprintf(names[1], APP_NAME_LEN, "%s", a->echo.sweep_name2);
    c[1] = s->x2;
    t.ncols = 2;
  }
  if (a->echo.sweep_mode == SWEEP_LYAPUNOV) {
    snprintf(names[t.ncols], APP_NAME_LEN, "lyapunov");
    c[t.ncols++] = s->ymax;
  } else {
    snprintf(names[t.ncols], APP_NAME_LEN, "%.56s_max", a->echo.sweep_var);
    c[t.ncols++] = s->ymax;
    snprintf(names[t.ncols], APP_NAME_LEN, "%.56s_min", a->echo.sweep_var);
    c[t.ncols++] = s->ymin;
  }
  t.nrows = s->n;
  t.names = names;
  t.cols = c;
  /* A .mat file also holds the parameter values now (the swept one is back
     at its own), as the script's xs.Table(..., params=...) does. */
  pv = calloc((size_t)(a->npars > 0 ? a->npars : 1), sizeof *pv);
  if (!pv) return false;
  for (i = 0; i < a->npars; i++) a->eng->api.xppe_get(a->pars[i], &pv[i]);
  t.par = pv;
  t.npar = a->npars;
  ok = app_write_table(a, path, &t);
  free(pv);
  if (!ok) return false;
  if (echo_begin(a)) {
    const bool lyap = a->echo.sweep_mode == SWEEP_LYAPUNOV;
    char cols[600], n2[160];
    const bool mat = app_is_mat(path);
    echo_abs_path(path, p, sizeof p);
    echo_str(names[0], nm, sizeof nm);
    echo_str(a->echo.sweep_name2, n2, sizeof n2);
    if (lyap)
      snprintf(cols, sizeof cols, "\"lyapunov\": sweep");
    else
      snprintf(cols, sizeof cols, "%s: sweep[..., 0], %s: sweep[..., 1]",
               echo_str(names[kind ? 2 : 1], q, sizeof q),
               echo_str(names[kind ? 3 : 2], q + 1100, sizeof q - 1100));
    if (kind == 2)
      echo_line(a, "xs.Table.from_grid(%s, sweep_values, %s, sweep_values2, {%s}%s).%s(%s)",
                nm, n2, cols, mat ? ", params=dict(m.parameters)" : "", app_table_method(path),
                echo_str(p, q, sizeof q));
    else if (kind == 1)
      echo_line(a, "xs.Table({%s: sweep_values, %s: sweep_values2, %s}%s).%s(%s)", nm, n2,
                cols, mat ? ", params=dict(m.parameters)" : "", app_table_method(path),
                echo_str(p, q, sizeof q));
    else
      echo_line(a, "xs.Table({%s: sweep_values, %s}%s).%s(%s)", nm, cols,
                mat ? ", params=dict(m.parameters)" : "", app_table_method(path),
                echo_str(p, q, sizeof q));
  }
  echo_end(a);
  return true;
}

/* The columns xpplab's EquilibriumList.to_csv() writes. */
bool app_export_equilibria_csv(App *a, const char *path) {
  FoundEquilibria *f = &a->found;
  FILE *fp;
  char num[40];
  int n = a->nvars, i, k;
  if (!a->model_ok || f->n <= 0) {
    app_log(a, "error: no equilibria found yet (eq all)");
    return false;
  }
  if (app_is_mat(path)) {
    /* the variables, unstable, then re1, im1, re2, ... (one column each) */
    int nc = 2 * n + n + 1;
    const char **nm = calloc((size_t)nc, sizeof *nm);
    const double **col = calloc((size_t)nc, sizeof *col);
    char (*lab)[16] = calloc((size_t)(2 * n + 1), sizeof *lab);
    double *buf = calloc((size_t)nc * (size_t)f->n, sizeof *buf);
    bool ok = nm && col && lab && buf;
    for (i = 0; ok && i < nc; i++) col[i] = buf + (size_t)i * f->n;
    for (i = 0; ok && i < n; i++) nm[i] = a->vars[i];
    if (ok) nm[n] = "unstable";
    for (i = 0; ok && i < n; i++) {
      snprintf(lab[2 * i], sizeof lab[0], "re%d", i + 1);
      snprintf(lab[2 * i + 1], sizeof lab[0], "im%d", i + 1);
      nm[n + 1 + 2 * i] = lab[2 * i];
      nm[n + 2 + 2 * i] = lab[2 * i + 1];
    }
    for (k = 0; ok && k < f->n; k++) {
      for (i = 0; i < n; i++) {
        buf[(size_t)i * f->n + k] = f->x[(size_t)k * n + i];
        buf[(size_t)(n + 1 + 2 * i) * f->n + k] = f->re[(size_t)k * n + i];
        buf[(size_t)(n + 2 + 2 * i) * f->n + k] = f->im[(size_t)k * n + i];
      }
      buf[(size_t)n * f->n + k] = f->unstable[k];
    }
    ok = ok && app_write_mat(a, path, nc, nm, (const double *const *)col, f->n, 0, NULL, NULL);
    free(nm);
    free(col);
    free(lab);
    free(buf);
    if (!ok) return false;
    app_log(a, "Exported %d equilibria to %s", f->n, path);
    echo_export(a, "eqs", path);
    return true;
  }
  fp = app_fopen_utf8(path, "w");
  if (!fp) {
    app_log(a, "error: cannot write %s", path);
    return false;
  }
  for (i = 0; i < n; i++) fprintf(fp, "%s,", a->vars[i]);
  fputs("unstable", fp);
  for (i = 1; i <= n; i++) fprintf(fp, ",re%d,im%d", i, i);
  fputc('\n', fp);
  for (k = 0; k < f->n; k++) {
    for (i = 0; i < n; i++) {
      app_format_double(num, sizeof num, f->x[(size_t)k * n + i]);
      fprintf(fp, "%s,", num);
    }
    fprintf(fp, "%d", f->unstable[k]);
    for (i = 0; i < n; i++) {
      app_format_double(num, sizeof num, f->re[(size_t)k * n + i]);
      fprintf(fp, ",%s", num);
      app_format_double(num, sizeof num, f->im[(size_t)k * n + i]);
      fprintf(fp, ",%s", num);
    }
    fputc('\n', fp);
  }
  fclose(fp);
  app_log(a, "Exported %d equilibria to %s", f->n, path);
  echo_export(a, "eqs", path);
  return true;
}

/* The points of the bifurcation diagram, with the columns xpplab's
   Diagram.to_csv() writes. */
bool app_export_auto_csv(App *a, const char *path, bool evidence) {
  xpp_engine_api *x;
  FILE *f;
  char num[40];
  int i, j;
  if (!a->model_ok || a->au.count == 0) {
    app_log(a, "error: the bifurcation diagram has no points yet");
    return false;
  }
  x = &a->eng->api;
  if (evidence && (strlen(path) < 5 || SDL_strcasecmp(path + strlen(path) - 4, ".csv"))) {
    app_log(a, "error: use export FILE.csv auto-evidence for the diagram with text diagnostics.");
    return false;
  }
  if (app_is_mat(path)) {
    /* the numeric columns of the CSV (not type, parameter, parameter2) */
    static const char *const fixed[] = {"branch", "point", "label", "stable", "periodic",
                                        "two_parameter", "value", "value2", "norm", "period"};
    int nf = 10, nv = a->nvars, nc = nf + 2 * nv, cnt = a->au.count;
    const char **nm = calloc((size_t)nc, sizeof *nm);
    const double **col = calloc((size_t)nc, sizeof *col);
    char (*lab)[APP_NAME_LEN + 8] = calloc((size_t)(2 * nv + 1), sizeof *lab);
    double *buf = calloc((size_t)nc * (size_t)cnt, sizeof *buf);
    bool ok = nm && col && lab && buf;
    for (j = 0; ok && j < nc; j++) col[j] = buf + (size_t)j * cnt;
    for (j = 0; ok && j < nf; j++) nm[j] = fixed[j];
    for (j = 0; ok && j < nv; j++) {
      snprintf(lab[j], sizeof lab[0], "%s_max", a->vars[j]);
      snprintf(lab[nv + j], sizeof lab[0], "%s_min", a->vars[j]);
      nm[nf + j] = lab[j];
      nm[nf + nv + j] = lab[nv + j];
    }
    for (i = 0; ok && i < cnt; i++) {
      const xppe_auto_point_info *p = &a->au.info[i];
      double v[10];
      v[0] = p->branch;
      v[1] = p->point;
      v[2] = p->label;
      v[3] = p->stable ? 1 : 0;
      v[4] = p->periodic ? 1 : 0;
      v[5] = p->two_parameter ? 1 : 0;
      v[6] = p->par1;
      v[7] = p->two_parameter && x->xppe_auto_parameter_name(p->par2_slot) ? p->par2 : NAN;
      v[8] = p->norm;
      v[9] = p->period;
      for (j = 0; j < nf; j++) buf[(size_t)j * cnt + i] = v[j];
      for (j = 0; j < nv; j++) {
        buf[(size_t)(nf + j) * cnt + i] = a->au.umax[(size_t)i * nv + j];
        buf[(size_t)(nf + nv + j) * cnt + i] = a->au.umin[(size_t)i * nv + j];
      }
    }
    ok = ok && app_write_mat(a, path, nc, nm, (const double *const *)col, cnt, 0, NULL, NULL);
    free(nm);
    free(col);
    free(lab);
    free(buf);
    if (!ok) return false;
    app_log(a, "Exported %d points of the bifurcation diagram to %s", cnt, path);
    echo_export(a, "m.auto.diagram", path);
    return true;
  }
  f = app_fopen_utf8(path, "w");
  if (!f) {
    app_log(a, "error: cannot write %s", path);
    return false;
  }
  fputs("branch,point,type,label,stable,periodic,two_parameter,parameter,value,"
        "parameter2,value2,norm,period", f);
  for (j = 0; j < a->nvars; j++) fprintf(f, ",%s_max", a->vars[j]);
  for (j = 0; j < a->nvars; j++) fprintf(f, ",%s_min", a->vars[j]);
  if (evidence) fputs(",auto_row,auto_traversal,auto_stability,auto_termination", f);
  fputc('\n', f);
  for (i = 0; i < a->au.count; i++) {
    const xppe_auto_point_info *p = &a->au.info[i];
    const char *n1 = x->xppe_auto_parameter_name(p->par1_slot);
    const char *n2 = p->two_parameter ? x->xppe_auto_parameter_name(p->par2_slot) : NULL;
    fprintf(f, "%d,%d,%s,%d,%d,%d,%d,%s,", p->branch, p->point, p->type_name, p->label,
            p->stable ? 1 : 0, p->periodic ? 1 : 0, p->two_parameter ? 1 : 0,
            n1 ? n1 : "");
    app_format_double(num, sizeof num, p->par1);
    fprintf(f, "%s,%s,", num, n2 ? n2 : "");
    if (n2) {
      app_format_double(num, sizeof num, p->par2);
      fputs(num, f);
    }
    app_format_double(num, sizeof num, p->norm);
    fprintf(f, ",%s,", num);
    app_format_double(num, sizeof num, p->period);
    fputs(num, f);
    for (j = 0; j < a->nvars; j++) {
      app_format_double(num, sizeof num, a->au.umax[(size_t)i * a->nvars + j]);
      fprintf(f, ",%s", num);
    }
    for (j = 0; j < a->nvars; j++) {
      app_format_double(num, sizeof num, a->au.umin[(size_t)i * a->nvars + j]);
      fprintf(f, ",%s", num);
    }
    if (evidence) {
      const AutoDiagnostic *d = &a->au.diagnostics[i];
      fprintf(f, ",%d,%d,%s,%s", i + 1, d->traversal, d->stability, d->stop);
    }
    fputc('\n', f);
  }
  bool failed = ferror(f) != 0;
  if (fclose(f) != 0 || failed) {
    app_log(a, "error: could not finish writing the diagram to %s", path);
    return false;
  }
  app_log(a, "Exported %d points of the bifurcation diagram to %s", a->au.count, path);
  if (evidence) {
    char p[2100], q[2200];
    if (echo_begin(a)) {
      echo_abs_path(path, p, sizeof p);
      echo_line(a, "m.auto.diagram.to_csv(%s, evidence=True)", echo_str(p, q, sizeof q));
    }
    echo_end(a);
  } else {
    echo_export(a, "m.auto.diagram", path);
  }
  return true;
}

void app_add_recent(App *a, const char *path) {
  int i, k = -1;
  for (i = 0; i < a->nrecent; i++)
    if (strcmp(a->recent[i], path) == 0) k = i;
  if (k < 0) {
    if (a->nrecent < APP_MAX_RECENT) a->nrecent++;
    k = a->nrecent - 1;
  }
  for (i = k; i > 0; i--) memcpy(a->recent[i], a->recent[i - 1], sizeof a->recent[0]);
  snprintf(a->recent[0], sizeof a->recent[0], "%s", path);
}

char *app_pref_dir(void) {
  static const char *carry[] = {"settings.ini", "layout.ini"};
  static bool checked = false;
  char *pref = SDL_GetPrefPath("XPPLab", "XPPLab");
  if (pref && !checked) {
    /* Until 0.1.1 the app was XPP Studio: the old folder is the same path
       with XPPStudio for XPPLab. Its settings and layout come along once. */
    char old[1024], from[1100], to[1100], *o = old, *end = old + sizeof old - 1;
    const char *s = pref;
    size_t i;
    checked = true;
    while (*s && o < end) {
      if (strncmp(s, "XPPLab", 6) == 0 && end - o >= 9) {
        memcpy(o, "XPPStudio", 9);
        o += 9;
        s += 6;
      } else {
        *o++ = *s++;
      }
    }
    *o = '\0';
    for (i = 0; i < SDL_arraysize(carry); i++) {
      snprintf(from, sizeof from, "%s%s", old, carry[i]);
      snprintf(to, sizeof to, "%s%s", pref, carry[i]);
      if (SDL_GetPathInfo(from, NULL) && !SDL_GetPathInfo(to, NULL))
        SDL_CopyFile(from, to);
    }
  }
  return pref;
}

static void settings_path(char *out, size_t len) {
  char *pref = app_pref_dir();
  snprintf(out, len, "%ssettings.ini", pref ? pref : "");
  SDL_free(pref);
}

void app_save_settings(App *a) {
  char path[1100];
  FILE *f;
  int i;
  settings_path(path, sizeof path);
  f = app_fopen_utf8(path, "w");
  if (!f) return;
  fprintf(f, "dark=%d\nscale=%g\nclassic_keys=%d\nlive=%d\necho=%d\n", a->dark,
          (double)a->ui_scale, a->classic_keys, a->live, a->echo.console);
  fprintf(f, "check_updates_at_startup=%d\n", a->check_updates_at_startup);
  for (i = a->nrecent - 1; i >= 0; i--) fprintf(f, "recent=%s\n", a->recent[i]);
  if (a->python[0]) fprintf(f, "python=%s\n", a->python);
  for (const SliderRange *r = a->slider_ranges; r; r = r->next)
    if (!strpbrk(r->model, "\r\n"))
      fprintf(f, "slider=%s\t%.17g\t%.17g\t%s\n", r->name, r->lo, r->hi, r->model);
  fclose(f);
}

void app_load_settings(App *a) {
  char path[1100], line[1300];
  FILE *f;
  settings_path(path, sizeof path);
  f = app_fopen_utf8(path, "r");
  if (!f) return;
  while (fgets(line, sizeof line, f)) {
    char *eq = strchr(line, '='), *nl = strchr(line, '\n');
    if (nl) *nl = '\0';
    if (!eq) continue;
    *eq = '\0';
    if (strcmp(line, "dark") == 0) a->dark = atoi(eq + 1) != 0;
    if (strcmp(line, "check_updates_at_startup") == 0) a->check_updates_at_startup = strcmp(eq + 1, "1") == 0;
    if (strcmp(line, "scale") == 0) a->ui_scale = (float)atof(eq + 1);
    if (strcmp(line, "classic_keys") == 0) a->classic_keys = atoi(eq + 1) != 0;
    if (strcmp(line, "live") == 0) a->live = atoi(eq + 1) != 0;
    if (strcmp(line, "echo") == 0) a->echo.console = atoi(eq + 1) != 0;
    if (strcmp(line, "recent") == 0) app_add_recent(a, eq + 1);
    if (strcmp(line, "python") == 0) snprintf(a->python, sizeof a->python, "%s", eq + 1);
    if (strcmp(line, "slider") == 0) {
      char name[APP_NAME_LEN], model[1024];
      double lo, hi;
      if (sscanf(eq + 1, "%63[^\t]\t%lf\t%lf\t%1023[^\r\n]", name, &lo, &hi, model) == 4 &&
          app_slider_bounds_valid(lo, hi)) remember_range(a, model, name, lo, hi);
    }
  }
  fclose(f);
  if (!isfinite(a->ui_scale) || a->ui_scale < 0.5f || a->ui_scale > 3.0f) a->ui_scale = 1.0f;
}

const char *app_method_name(int i) {
  return i >= 0 && i < (int)(sizeof method_names / sizeof method_names[0])
             ? method_names[i]
             : "?";
}
