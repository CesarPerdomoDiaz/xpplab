/*
 * The XPPAUT engine API (see xppe.h).
 *
 * This file is the only bridge between the outside world and XPPAUT's
 * globals. Wherever possible it calls the same upstream functions that
 * XPPAUT's batch mode calls, in the same order, so results stay identical
 * to xppaut -silent.
 */
#include <ctype.h>
#include <math.h>
#include <locale.h>
#include <limits.h>
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "xppe.h"
#include "xppe_internal.h"

#include "browse.h"
#include "cv2.h"
#include "delay_handle.h"
#include "integrate.h"
#include "load_eqn.h"
#include "numerics.h"
#include "storage.h"
#include "xpplim.h"

/* ---- XPPAUT globals and functions used here ---------------------------- */

typedef struct {
  char *name;
  char *does;
  unsigned int use;
} INTERN_SET; /* as declared in load_eqn.c */

extern int NODE, NMarkov, NEQ, NUPAR, METHOD, NJMP, NMESH, MAXSTOR;
extern int EVEC_ITER, POIMAP, POIVAR, POISGN, SOS, DelayFlag, SuppressOut;
extern int N_plist, *plotlist, Nintern_set;
extern double DELTA_T, TEND, T0, TRANS, BOUND, DELAY, TOLER, ATOLER, HMIN,
    HMAX, NEWT_ERR, EVEC_ERR, POIPLN;
extern double MY_XLO, MY_XHI, MY_YLO, MY_YHI;
extern int IXPLT, IYPLT, IZPLT, AXES;
extern double THETA0, PHI0, x_3d[2], y_3d[2], z_3d[2];
extern char uvar_names[MAXODE][12];
extern char upar_names[MAXPAR][11];
extern double last_ic[MAXODE];
extern BROWSER my_browser;
extern INTERN_SET intern_set[];

void do_main(int argc, char **argv);
void extract_internset(int j);
void redo_stuff(void);
int get_val(char *name, double *value);
int find_user_name(int type, char *name);
int plintf(char *fmt, ...);
extern const char *xpplab_option_error;
void convert(char *source, char *dest);
void do_sing_info(double *x, double eps, double err, double big, int maxit,
                  int n, double *er, double *em, int *ierr);

/* ---- State and error handling ------------------------------------------ */

static int loaded;      /* a model is loaded and usable */
static int broken;      /* the engine aborted; the image must be replaced */
static char *last_log;  /* output of the last call */
static char last_error[512];
static const char *source_error;

void xppe_set_error(const char *fmt, const char *arg) {
  source_error = NULL;
  snprintf(last_error, sizeof last_error, fmt, arg ? arg : "");
}

void xppe_set_source_error(const char *message) {
  source_error = message;
}

void xppe_begin_call(void) {
  source_error = NULL;
  xpps_capture_reset();
  last_error[0] = '\0';
}

void xppe_end_call(void) {
  free(last_log);
  last_log = xpps_capture_take();
}

void xppe_mark_broken(void) {
  xpps_close_inputs();
  source_error = NULL;
  broken = 1;
  loaded = 0;
  snprintf(last_error, sizeof last_error,
           "the engine stopped (exit code %d); see the log",
           xpps_guard_code());
}

int xppe_loaded(void) { return loaded; }

int xppe_require_model(void) {
  if (broken) {
    xppe_set_error("the engine stopped earlier; load the model in a new engine",
                   NULL);
    return XPPE_ERR_STATE;
  }
  if (!loaded) {
    xppe_set_error("no model loaded", NULL);
    return XPPE_ERR_STATE;
  }
  return XPPE_OK;
}

int xppe_same_name(const char *a, const char *b) {
  while (*a && *b) {
    if (toupper((unsigned char)*a) != toupper((unsigned char)*b)) return 0;
    a++;
    b++;
  }
  return *a == *b;
}

/* ---- Version ------------------------------------------------------------ */

int xppe_api_version(void) { return XPPE_API_VERSION; }

const char *xppe_version(void) { return "XPPAUT 8.0 engine (XPP Lab)"; }

const char *xppe_log(void) { return last_log ? last_log : ""; }

const char *xppe_error(void) { return source_error ? source_error : last_error; }

/* ---- Loading ------------------------------------------------------------ */

/* The most informative line of the log after a failed load: the last line
   that looks like an error message, else the last non-empty line. */
static void load_failed(const char *path) {
  static const char *markers[] = {"rror", "llegal", "uplicate", "terminate",
                                  "Can't", "Cant", "nknown", "Problem",
                                  "Must", "missing", "Not ", "not "};
  const char *log = last_log ? last_log : "", *p = log, *best = NULL,
             *last = NULL;
  size_t best_len = 0, last_len = 0;
  while (*p) {
    const char *end = strchr(p, '\n');
    size_t len = end ? (size_t)(end - p) : strlen(p);
    size_t k;
    int blank = 1;
    for (k = 0; k < len; k++)
      if (!isspace((unsigned char)p[k])) blank = 0;
    if (!blank) {
      last = p;
      last_len = len;
      for (k = 0; k < sizeof markers / sizeof markers[0]; k++) {
        size_t m = strlen(markers[k]), j;
        for (j = 0; j + m <= len; j++)
          if (strncmp(p + j, markers[k], m) == 0) break;
        if (j + m <= len) {
          best = p;
          best_len = len;
          break;
        }
      }
    }
    if (!end) break;
    p = end + 1;
  }
  if (!best) {
    best = last;
    best_len = last_len;
  }
  while (best && best_len > 0 && isspace((unsigned char)*best)) {
    best++;
    best_len--;
  }
  while (best && best_len > 0 && isspace((unsigned char)best[best_len - 1]))
    best_len--;
  if (best && best_len > 0)
    snprintf(last_error, sizeof last_error, "could not load %s: %.*s", path,
             (int)(best_len > 300 ? 300 : best_len), best);
  else
    snprintf(last_error, sizeof last_error, "could not load %s", path);
}

int xppe_load(const char *ode_path, int noptions, const char *const *options) {
  char **argv;
  int argc = 0, i;
  FILE *probe;

  xppe_begin_call();
  if (broken || loaded) {
    xppe_set_error("this engine already holds a model; use a new engine", NULL);
    xppe_end_call();
    return XPPE_ERR_STATE;
  }
  if (noptions < 0 || (noptions > 0 && options == NULL)) {
    xppe_set_error("bad option list", NULL);
    xppe_end_call();
    return XPPE_ERR_RANGE;
  }
  /* XPPAUT asks interactively for a new model when the file cannot be
     opened, so check first. */
  probe = xppe_fopen_utf8(ode_path, "r");
  if (!probe) {
    xppe_set_error("cannot open %s", ode_path);
    xppe_end_call();
    return XPPE_ERR_LOAD;
  }
  fclose(probe);

  argv = calloc((size_t)noptions + 4, sizeof *argv);
  if (!argv) {
    xppe_set_error("out of memory", NULL);
    xppe_end_call();
    return XPPE_ERR_RANGE;
  }
  argv[argc++] = "xppaut";
  argv[argc++] = (char *)ode_path;
  argv[argc++] = "-silent";
  for (i = 0; i < noptions; i++) argv[argc++] = (char *)options[i];

  xpps_embedded = 1;
  {
    /* XPPAUT exits when the model file has an error. Report that as a load
       error that quotes the parser's message. */
    jmp_buf jb;
    if (setjmp(jb)) {
      xpps_close_inputs();
      free(argv);
      broken = 1;
      xppe_end_call();
      load_failed(ode_path);
      return XPPE_ERR_LOAD;
    }
    xpps_guard_set(&jb);
    do_main(argc, argv); /* returns early when embedded; see main.c */
    xpps_close_inputs();
    xpps_guard_set(NULL);
  }
  free(argv);

  if (xpplab_option_error || NODE + NMarkov <= 0) {
    broken = 1;
    xppe_end_call();
    load_failed(ode_path);
    return XPPE_ERR_LOAD;
  }
  loaded = 1;
  xppe_end_call();
  return XPPE_OK;
}

/* ---- Names -------------------------------------------------------------- */

int xppe_count(int list) {
  if (!loaded) return 0;
  switch (list) {
  case XPPE_VARIABLES:
    return NODE + NMarkov;
  case XPPE_PARAMETERS:
    return NUPAR;
  case XPPE_COLUMNS:
    return N_plist > 0 ? N_plist : NEQ + 1;
  case XPPE_SETS:
    return Nintern_set;
  }
  return 0;
}

static const char *column_name(int j) {
  return j == 0 ? "T" : uvar_names[j - 1];
}

const char *xppe_name(int list, int index) {
  if (!loaded || index < 0 || index >= xppe_count(list)) return NULL;
  switch (list) {
  case XPPE_VARIABLES:
    return uvar_names[index];
  case XPPE_PARAMETERS:
    return upar_names[index];
  case XPPE_COLUMNS:
    return column_name(N_plist > 0 ? plotlist[index] : index);
  case XPPE_SETS:
    return intern_set[index].name;
  }
  return NULL;
}

/* ---- Values ------------------------------------------------------------- */

typedef struct {
  const char *name;
  double *d;
  int *i;
} option_ref;

/* Numerical options by their ODE-file names (see set_option in load_eqn.c). */
static const option_ref option_table[] = {
    {"TOTAL", &TEND, NULL},     {"DT", &DELTA_T, NULL},
    {"T0", &T0, NULL},          {"TRANS", &TRANS, NULL},
    {"BOUND", &BOUND, NULL},    {"TOL", &TOLER, NULL},
    {"ATOL", &ATOLER, NULL},    {"DTMIN", &HMIN, NULL},
    {"TOLER", &TOLER, NULL},    {"ATOLER", &ATOLER, NULL},
    {"DTMAX", &HMAX, NULL},     {"DELAY", &DELAY, NULL},
    {"DDEHIST", NULL, &StageDelayHistory}, {"CVODEOLD", NULL, &CvodeLegacyTolerances},
    {"NEWT_TOL", &EVEC_ERR, NULL}, {"JAC_EPS", &NEWT_ERR, NULL},
    {"POIPLN", &POIPLN, NULL},  {"NOUT", NULL, &NJMP},
    {"NJMP", NULL, &NJMP},      {"NMESH", NULL, &NMESH},
    {"MAXSTOR", NULL, &MAXSTOR}, {"METH", NULL, &METHOD},
    {"NEWT_ITER", NULL, &EVEC_ITER}, {"POIMAP", NULL, &POIMAP},
    {"POIVAR", NULL, &POIVAR},  {"POISGN", NULL, &POISGN},
    {"POISTOP", NULL, &SOS},
    /* The plot window from the ODE file (@ xp=, yp=, xlo=, ...). XP and YP
       number the columns: 0 is time, 1 the first variable. */
    {"XLO", &MY_XLO, NULL},     {"XHI", &MY_XHI, NULL},
    {"YLO", &MY_YLO, NULL},     {"YHI", &MY_YHI, NULL},
    {"XP", NULL, &IXPLT},       {"YP", NULL, &IYPLT},
    /* The 3D view (@ zp=, axes=3d, phi=, theta=, xmin=, ..., zmax=).
       AXES is 5 for a 3D plot. */
    {"ZP", NULL, &IZPLT},       {"AXES", NULL, &AXES},
    {"THETA", &THETA0, NULL},   {"PHI", &PHI0, NULL},
    /* the same, never shadowed by a parameter called phi or theta */
    {"VIEW_THETA", &THETA0, NULL}, {"VIEW_PHI", &PHI0, NULL},
    {"XMIN", &x_3d[0], NULL},   {"XMAX", &x_3d[1], NULL},
    {"YMIN", &y_3d[0], NULL},   {"YMAX", &y_3d[1], NULL},
    {"ZMIN", &z_3d[0], NULL},   {"ZMAX", &z_3d[1], NULL},
};

int xppe_get(const char *name, double *value) {
  int i, rc;
  char buf[64], upper[64];
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  for (i = 0; i < NODE + NMarkov; i++)
    if (xppe_same_name(name, uvar_names[i])) {
      *value = last_ic[i];
      return XPPE_OK;
    }
  for (i = 0; i < NUPAR; i++)
    if (xppe_same_name(name, upar_names[i])) {
      snprintf(buf, sizeof buf, "%s", upar_names[i]);
      convert(buf, upper);
      if (get_val(upper, value)) return XPPE_OK;
    }
  return xppe_get_option(name, value);
}

/* Internal callers that need a solver control refer to the option itself.
   The public getter must keep resolving user-defined names first. */
int xppe_get_option(const char *name, double *value) {
  int rc = xppe_require_model();
  if (rc != XPPE_OK) return rc;
  if (!name || !value) return XPPE_ERR_RANGE;
  for (int i = 0; i < (int)(sizeof option_table / sizeof option_table[0]); i++)
    if (xppe_same_name(name, option_table[i].name)) {
      *value = option_table[i].d ? *option_table[i].d
                                 : (double)*option_table[i].i;
      return XPPE_OK;
    }
  xppe_set_error("unknown name %s", name);
  return XPPE_ERR_NAME;
}

/* The numerical options whose value is a number: XPPAUT reads them with
   atof(), so a word set them to 0 ("total=abc") without a word. */
static int numeric_option(const char *n) {
  static const char *const names[] = {
      "TOTAL", "DT", "T0", "TRANS", "BOUND", "TOL", "ATOL", "TOLER", "ATOLER", "DTMIN", "DTMAX",
      "NOUT", "NJMP", "MAXSTOR", "DELAY", "NEWT_TOL", "NEWT_ITER", "JAC_EPS",
      "POISGN", "POISTOP", "NMESH"};
  size_t i;
  for (i = 0; i < sizeof names / sizeof names[0]; i++)
    if (xppe_same_name(n, names[i])) return 1;
  return 0;
}

/* Delay lookup uses DELAY / |DT| samples. Keep the current history and its
   options until a replacement grid is available. */
static int resize_delay_history(double old_dt, double old_delay, int old_history) {
  extern int INFLAG;
  if (StageDelayHistory < 0 || (DELAY > 0 && !alloc_delay(DELAY))) {
    if (StageDelayHistory < 0)
      xppe_set_error("DDEHIST must be 0 (legacy) or 1 (stage-aware)", NULL);
    else
      xppe_set_error("could not resize the delayed history for these settings", NULL);
    DELTA_T = old_dt;
    DELAY = old_delay;
    StageDelayHistory = old_history;
    return XPPE_ERR_RANGE;
  }
  if (DELAY <= 0) free_delay();
  INFLAG = 0;
  return XPPE_OK;
}

static int set_value(const char *name, const char *value, int option_only) {
  extern int METHOD;
  enum { PARAM_BOX = 1, IC_BOX = 2 }; /* do_intern_set checks user names first */
  /* do_intern_set converts the name into char[20]. Never give its
     fixed buffers a name that will not fit, even on an unknown option. */
  char n[20], v[256], *end;
  int rc, method = METHOD, is_meth;
  double old_dt = DELTA_T, old_delay = DELAY;
  int old_history = StageDelayHistory, old_cvode_mode = CvodeLegacyTolerances;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if (strlen(name) >= sizeof n || strlen(value) >= sizeof v) {
    xppe_set_error("name or value too long", NULL);
    return XPPE_ERR_RANGE;
  }
  strcpy(n, name);
  strcpy(v, value);
  if (!option_only && xppe_same_name(n, "SEED") && find_user_name(IC_BOX, n) >= NODE + NMarkov) {
    xppe_set_error("An auxiliary column named SEED hides the random seed option", NULL);
    return XPPE_ERR_NAME;
  }
  if (!option_only && xppe_same_name(n, "MAXSTOR") && find_user_name(IC_BOX, n) >= NODE + NMarkov) {
    xppe_set_error("An auxiliary column named MAXSTOR hides the trajectory size option", NULL);
    return XPPE_ERR_NAME;
  }
  int user_value = !option_only && (find_user_name(IC_BOX, n) >= 0 ||
                                    find_user_name(PARAM_BOX, n) >= 0);
  if (!user_value && xppe_same_name(n, "POIVAR")) {
    int col = -1;
    if (strlen(v) < 25) find_variable(v, &col);
    if (col < 0) {
      xppe_set_error("POIVAR needs a variable name or T", NULL);
      return XPPE_ERR_NAME;
    }
  }
  if (option_only && xppe_same_name(n, "POIMAP") && !xppe_same_name(v, "section") &&
      !xppe_same_name(v, "max") && !xppe_same_name(v, "period") &&
      !xppe_same_name(v, "off") && !xppe_same_name(v, "none") && strcmp(v, "0")) {
    xppe_set_error("POIMAP needs off, section, max or period", NULL);
    return XPPE_ERR_RANGE;
  }
  if (user_value || numeric_option(n) || (option_only &&
      (xppe_same_name(n, "POIPLN") || xppe_same_name(n, "DDEHIST") ||
       xppe_same_name(n, "CVODEOLD")))) {
    double x = strtod(v, &end);
    while (*end && isspace((unsigned char)*end)) end++;
    if (end == v || *end || !isfinite(x)) {
      char msg[600];
      snprintf(msg, sizeof msg, "%s=%s: the value must be a number", n, v);
      xppe_set_error("%s", msg);
      return XPPE_ERR_RANGE;
    }
    if (!user_value && (xppe_same_name(n, "NOUT") || xppe_same_name(n, "NJMP"))) {
      if (x < 1 || x > INT_MAX || trunc(x) != x) {
        xppe_set_error("NOUT must be a positive whole number of steps", NULL);
        return XPPE_ERR_RANGE;
      }
      snprintf(v, sizeof v, "%d", (int)x);
    } else if (option_only && (xppe_same_name(n, "POISGN") || xppe_same_name(n, "POISTOP") ||
                               xppe_same_name(n, "NEWT_ITER") || xppe_same_name(n, "NMESH"))) {
      if (x != trunc(x) || x < INT_MIN || x > INT_MAX ||
          (xppe_same_name(n, "POISGN") && fabs(x) > 1.) ||
          (xppe_same_name(n, "POISTOP") && x != 0. && x != 1.) ||
          ((xppe_same_name(n, "NMESH") || xppe_same_name(n, "NEWT_ITER")) && x < 1)) {
        xppe_set_error("invalid integer value for %s", n);
        return XPPE_ERR_RANGE;
      }
      snprintf(v, sizeof v, "%d", (int)x);
    }
  }
  /* XPPAUT takes a method by the first letter of its name and ignores any
     other, leaving the method as it was: say so instead. */
  is_meth = !user_value && (xppe_same_name(n, "METH") || xppe_same_name(n, "METHOD"));
  if (is_meth) METHOD = -1;
  xppe_begin_call();
  XPPE_GUARD_BEGIN(if (METHOD < 0) METHOD = method);
  xpplab_option_error = NULL;
  /* XPPAUT's POIMAP option knows only section/max/period. Also accept
     0, "off" or "none" to switch Poincare maps off again. */
  if (!user_value && xppe_same_name(n, "POIMAP") &&
      (v[0] == '0' || v[0] == 'o' || v[0] == 'O' || v[0] == 'n' || v[0] == 'N'))
    POIMAP = 0;
  else if (option_only) {
    /* The option path in do_intern_set, without looking up a user name. */
    set_option(n, v, 1, NULL);
    alloc_meth();
    do_meth();
  }
  /* do_intern_set resolves a user parameter or state first. MAXSTOR
     itself now reserves the rows here and when applying a model preset. */
  else
    do_intern_set(n, v);
  if (is_meth && METHOD < 0)
    METHOD = method; /* no method has that first letter */
  else
    is_meth = 0;
  if (StageDelayHistory < 0 || DELAY != old_delay || (DELAY > 0 &&
      (fabs(DELTA_T) != fabs(old_dt) || StageDelayHistory != old_history)))
    rc = resize_delay_history(old_dt, old_delay, old_history);
  if (CvodeLegacyTolerances < 0) {
    CvodeLegacyTolerances = old_cvode_mode;
    xppe_set_error("CVODEOLD must be 0 (corrected) or 1 (historical)", NULL);
    rc = XPPE_ERR_RANGE;
  }
  redo_stuff();
  XPPE_GUARD_END;
  xppe_end_call();
  if (rc != XPPE_OK) return rc;
  if (xpplab_option_error) {
    xppe_set_error("%s", xpplab_option_error);
    return XPPE_ERR_RANGE;
  }
  /* A name that is no variable, parameter or option reaches XPPAUT's
     set_option(), which only prints that it does not know it and changes
     nothing: say so instead. */
  if (last_log && strstr(last_log, "!! Option ") &&
      strstr(last_log, " not recognized")) {
    xppe_set_error("unknown name %s", name);
    return XPPE_ERR_NAME;
  }
  if (is_meth) {
    char msg[700];
    snprintf(msg, sizeof msg,
             "no method called %s; the methods are discrete, euler, modeuler, "
             "rungekutta, adams, gear, volterra, backeuler, qualrk, stiff, "
             "cvode, 5dp, 83dp, 2rb and ymp", v);
    xppe_set_error("%s", msg);
    return XPPE_ERR_NAME;
  }
  return XPPE_OK;
}

int xppe_set(const char *name, const char *value) {
  return set_value(name, value, 0);
}

int xppe_set_option(const char *name, const char *value) {
  if (!name || !value) return XPPE_ERR_RANGE;
  if (!numeric_option(name) && !xppe_same_name(name, "METH") &&
      !xppe_same_name(name, "POIMAP") && !xppe_same_name(name, "POIVAR") &&
      !xppe_same_name(name, "POIPLN") && !xppe_same_name(name, "DDEHIST") &&
      !xppe_same_name(name, "CVODEOLD")) {
    xppe_set_error("unknown numerical option %s", name);
    return XPPE_ERR_NAME;
  }
  return set_value(name, value, 1);
}

int xppe_set_cycle_option(const char *name, double value) {
  char v[64];
  snprintf(v, sizeof v, "%.17g", value);
  return set_value(name, v, 1);
}

int xppe_set_number(const char *name, double value) {
  char v[64];
  snprintf(v, sizeof v, "%.17g", value);
  return xppe_set(name, v);
}

int xppe_apply_set(const char *set_name) {
  int i, rc;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  for (i = 0; i < Nintern_set; i++)
    if (xppe_same_name(set_name, intern_set[i].name)) {
      double old_dt = DELTA_T, old_delay = DELAY;
      int old_history = StageDelayHistory, old_cvode_mode = CvodeLegacyTolerances;
      xppe_begin_call();
      XPPE_GUARD_BEGIN((void)0);
      xpplab_option_error = NULL;
      extract_internset(i);
      /* XPPAUT resets the history when a preset is applied to a delay model. */
      if (StageDelayHistory < 0 || DELAY > 0 || DELAY != old_delay)
        rc = resize_delay_history(old_dt, old_delay, old_history);
      if (CvodeLegacyTolerances < 0) {
        CvodeLegacyTolerances = old_cvode_mode;
        xppe_set_error("CVODEOLD must be 0 (corrected) or 1 (historical)", NULL);
        rc = XPPE_ERR_RANGE;
      }
      redo_stuff();
      XPPE_GUARD_END;
      xppe_end_call();
      if (rc == XPPE_OK && xpplab_option_error) {
        xppe_set_error("%s", xpplab_option_error);
        return XPPE_ERR_RANGE;
      }
      return rc;
    }
  xppe_set_error("no set named %s", set_name);
  return XPPE_ERR_NAME;
}

/* ---- Integration ---------------------------------------------------------- */

extern unsigned long xpplab_browser_revision;
extern int xpplab_section_stopped, batch_range, STOCH_FLAG;
extern double MyTime;
extern float **storage;
static char run_diagnostics[6 * sizeof xpplab_batch_error + 1280];
static unsigned long run_revision;
static XppeRunInfo run_info;
static int run_method, run_section, run_branch;
static unsigned long orbit_revision;
static int orbit_imported;
enum RunValue {
  START_TIME, REQUESTED_END, OUTPUT_STEP, REL_TOL, ABS_TOL, MIN_STEP, MAX_STEP, TRANSIENT,
  SOLVER_TIME, LAST_SAMPLE, RUN_VALUES
};

const char *xppe_run_diagnostics(XppeRunInfo *info) {
  if (!loaded || !run_diagnostics[0] || run_revision != xpplab_browser_revision ||
      my_browser.data != storage) return NULL;
  if (info) *info = run_info;
  return run_diagnostics;
}

/* refresh_browser also changes the revision on replacement by other data.
   Retain the actual data source if the user later changes T0 or POIMAP. */
void xppe_mark_auto_orbit(void) {
  orbit_revision = xpplab_browser_revision;
  orbit_imported = 1;
}

int xppe_seed_source(void) {
  if (METHOD == 0) {
    xppe_set_error("AUTO trajectory starts need a flow, not a discrete map", NULL);
    return XPPE_ERR_STATE;
  }
  if (orbit_imported && orbit_revision == xpplab_browser_revision && my_browser.data == storage)
    return 2;
  if (!xppe_run_diagnostics(NULL) || run_branch) {
    xppe_set_error("AUTO needs a completed trajectory or an imported orbit in the current table", NULL);
    return XPPE_ERR_STATE;
  }
  if (run_info.status != XPPE_RUN_COMPLETED || run_info.samples != xppe_rows() ||
      run_method == 0 || run_section) {
    xppe_set_error("AUTO needs an uninterrupted continuous trajectory without Poincare sampling", NULL);
    return XPPE_ERR_STATE;
  }
  return 1;
}

/* Preserve the process locale. JSON uses a period and has no NaN literal. */
static void json_number(char out[48], double value) {
  if (!isfinite(value)) {
    strcpy(out, "null");
    return;
  }
  snprintf(out, 48, "%.17g", value);
  const char *decimal = localeconv()->decimal_point;
  if (*decimal && strcmp(decimal, ".")) {
    char *at = strstr(out, decimal);
    if (at) {
      memmove(at + 1, at + strlen(decimal), strlen(at + strlen(decimal)) + 1);
      *at = '.';
    }
  }
}

void xppe_capture_run(XppeRunContext *ctx, int branch) {
  extern int NKernel;
  _Static_assert(SOLVER_TIME == sizeof ctx->settings / sizeof *ctx->settings,
                 "Keep the solver settings in step with RunValue");
  orbit_imported = 0;
  run_diagnostics[0] = 0;
  *ctx = (XppeRunContext){
    .method = METHOD, .nout = NJMP, .poimap = POIMAP,
    .history = DELAY > 0 || NKernel > 0 || METHOD == 6,
    .cvode_mode = CvodeLegacyTolerances, .branch = branch,
    .section_variable = POIVAR, .section_sign = POISGN, .section_plane = POIPLN,
    .settings = {
      [START_TIME] = T0, [REQUESTED_END] = T0 + (DELTA_T < 0 ? -TEND : TEND),
      [OUTPUT_STEP] = DELTA_T, [REL_TOL] = TOLER, [ABS_TOL] = ATOLER,
      [MIN_STEP] = HMIN, [MAX_STEP] = HMAX, [TRANSIENT] = TRANS
    }
  };
}

void xppe_finish_run(const XppeRunContext *ctx, int status) {
  const int method = ctx->method, poimap = ctx->poimap, cvode_mode = ctx->cvode_mode;
  const double *settings = ctx->settings;
  /* Match the error tolerances passed by integrate.c. Newton iteration
     tolerances for implicit solves are separate from step error control. */
  static const struct { const char *name, *error_control; } methods[] = {
    {"discrete", "none"}, {"euler", "none"}, {"modeuler", "none"}, {"rungekutta", "none"},
    {"adams", "none"}, {"gear", "toler"}, {"volterra", "none"}, {"backeul", "none"},
    {"qualrk", "toler"}, {"stiff", "toler"}, {"cvode", "toler_atoler"},
    {"5dp", "toler_atoler"}, {"83dp", "toler_atoler"}, {"2rb", "toler_atoler"}, {"ymp", "none"}
  };
  char values[RUN_VALUES][48], message[6 * sizeof xpplab_batch_error + 3], *p = message;
  int rows = xppe_rows();
  int event = xppe_halt_flag();
  static const char *const labels[] = {"completed", "event", "section", "bound", "failed"};
  run_info.status = status == BATCH_BOUND ? XPPE_RUN_BOUND : status != BATCH_COMPLETE ? XPPE_RUN_FAILED
                    : event ? XPPE_RUN_EVENT : xpplab_section_stopped ? XPPE_RUN_SECTION : XPPE_RUN_COMPLETED;
  run_info.samples = rows;
  run_info.event = event;
  for (int i = 0; i < SOLVER_TIME; ++i) json_number(values[i], settings[i]);
  run_info.requested_end_time = settings[REQUESTED_END];
  run_info.solver_time = MyTime;
  run_info.last_sample_time = rows ? xpplab_last_sample_time : NAN;
  json_number(values[SOLVER_TIME], run_info.solver_time);
  json_number(values[LAST_SAMPLE], run_info.last_sample_time);
  if (status != BATCH_COMPLETE) {
    *p++ = '"';
    for (const unsigned char *s = (const unsigned char *)xpplab_batch_error; *s; ++s) {
      if (*s < 32 || *s >= 127) p += sprintf(p, "\\u%04x", (unsigned)*s);
      else {
        if (*s == '"' || *s == '\\') *p++ = '\\';
        *p++ = (char)*s;
      }
    }
    *p++ = '"';
    *p = 0;
  } else strcpy(message, "null");
#ifdef __EMSCRIPTEN__
  const char *backend = "webassembly";
#else
  const char *backend = "native";
#endif
  int known_method = method >= 0 && method < (int)(sizeof methods / sizeof *methods);
  const char *coordinate = poimap == 3 ? "return_interval" : method == 0 ? "iteration" : "time";
  char cvode[216] = "", plane[48];
  if (method == 10)
    snprintf(cvode, sizeof cvode, "\"cvode_tolerance_mode\":\"%s\",\"effective_rtol\":%s,\"effective_atol\":%s,",
             cvode_mode ? "historical" : "corrected",
             values[cvode_mode ? ABS_TOL : REL_TOL], values[cvode_mode ? REL_TOL : ABS_TOL]);
  json_number(plane, ctx->section_plane);
  char pair[208] = "";
  if (ctx->branch) {
    char error[48], ratio[48];
    json_number(error, ctx->pair_error);
    json_number(ratio, ctx->root_ratio);
    snprintf(pair, sizeof pair, ",\"pair_visible\":%s,\"pair_error\":%s,\"root_ratio\":%s",
             ctx->pair_error <= .1 ? "true" : "false", error, ratio);
  }
  snprintf(run_diagnostics, sizeof run_diagnostics,
           "{\"status\":\"%s\",\"message\":%s,\"event\":%d,\"samples\":%d,"
           "\"start_time\":%s,\"requested_end_time\":%s,\"solver_time\":%s,\"last_sample_time\":%s,"
           "\"method\":\"%s\",\"dt\":%s,\"nout\":%d,\"toler\":%s,\"atoler\":%s,"
           "%s\"dtmin\":%s,\"dtmax\":%s,\"trans\":%s,\"backend\":\"%s\",\"engine_version\":\"%s\","
           "\"output_coordinate\":\"%s\",\"error_control\":\"%s\",\"poincare_mode\":%d,"
           "\"poincare_variable\":%d,\"poincare_sign\":%d,\"poincare_plane\":%s,\"history_required\":%s%s%s}",
           labels[run_info.status], message, event, rows, values[START_TIME], values[REQUESTED_END],
           values[SOLVER_TIME], values[LAST_SAMPLE],
           known_method ? methods[method].name : "unknown",
           values[OUTPUT_STEP], ctx->nout, values[REL_TOL], values[ABS_TOL],
           cvode, values[MIN_STEP], values[MAX_STEP], values[TRANSIENT], backend, xppe_version(),
           coordinate, known_method ? methods[method].error_control : "unknown", poimap,
           ctx->section_variable, ctx->section_sign, plane, ctx->history ? "true" : "false",
           ctx->branch > 0 ? ",\"manifold\":\"unstable\"" :
           ctx->branch < 0 ? ",\"manifold\":\"stable\"" : "",
           pair);
  run_branch = ctx->branch;
  run_method = method;
  run_section = poimap;
  run_revision = xpplab_browser_revision;
}

int xppe_integration_result(int status) {
  if (status == BATCH_COMPLETE) return XPPE_OK;
  xppe_set_error("%s", xpplab_batch_error);
  return status == BATCH_BOUND ? XPPE_ERR_BOUND : XPPE_ERR_NUMERIC;
}

int xppe_run(void) {
  int rc, old_suppress;
  XppeRunContext ctx;
  orbit_imported = 0;
  run_diagnostics[0] = 0;
  if ((rc = xppe_require_integrator()) != XPPE_OK) return rc;
  const int ordinary = !batch_range && !STOCH_FLAG;
  if (ordinary) xppe_capture_run(&ctx, 0);
  xppe_begin_call();
  old_suppress = SuppressOut;
  SuppressOut = 1; /* keep the data in memory; write no output file */
  XPPE_GUARD_BEGIN((void)0);
  rc = batch_integrate_once();
  XPPE_GUARD_END;
  SuppressOut = old_suppress;
  xppe_end_call();
  if (ordinary) xppe_finish_run(&ctx, rc);
  return xppe_integration_result(rc);
}

int xppe_rows(void) {
  if (!loaded || !my_browser.dataflag) return 0;
  return my_browser.iend - my_browser.istart;
}

int xppe_column(int col, double *out, int n) {
  int j, i, rows;
  if (!loaded || col < -1 || col >= xppe_count(XPPE_COLUMNS)) {
    xppe_set_error("no such column", NULL);
    return XPPE_ERR_RANGE;
  }
  /* -1 is time, even when an "only" statement leaves it out of the output. */
  j = col < 0 ? 0 : N_plist > 0 ? plotlist[col] : col;
  rows = xppe_rows();
  if (n > rows) n = rows;
  for (i = 0; i < n; i++)
    out[i] = (double)my_browser.data[j][my_browser.istart + i];
  return n;
}

/* Initial conds > Last: the end of the last run, in double precision,
   becomes the initial condition. */
int xppe_ic_last(void) {
  extern double MyData[];
  extern int INFLAG;
  void get_ic(int it, double *x);
  int rc;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if (INFLAG == 0) {
    xppe_set_error("No prior solution", NULL);
    return XPPE_ERR_STATE;
  }
  get_ic(0, MyData);
  return XPPE_OK;
}

/* Initial conds > Shift: as Last, and T0 becomes the time the last run
   ended, so that the time goes on. */
int xppe_ic_shift(void) {
  extern double LastTime;
  int rc = xppe_ic_last();
  if (rc == XPPE_OK) T0 = LastTime;
  return rc;
}

/* Initial conds > File: the first numbers in a text file, one per ODE
   variable in order, read as XPPAUT reads them (fscanf "%lg"). Commas and
   semicolons may separate them too. A file with too few numbers changes
   nothing. */
int xppe_ic_file(const char *path) {
  double v[MAXODE];
  char msg[1200];
  FILE *fp;
  int rc, n = 0, c, i;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if ((fp = xppe_fopen_utf8(path, "r")) == NULL) {
    xppe_set_error("cannot open %s", path);
    return XPPE_ERR_LOAD;
  }
  while (n < NODE) {
    if (fscanf(fp, "%lg", &v[n]) == 1)
      n++;
    else if ((c = fgetc(fp)) != ',' && c != ';')
      break;
  }
  fclose(fp);
  if (n < NODE) {
    snprintf(msg, sizeof msg, "%.1000s holds %d number%s; the model has %d variables",
             path, n, n == 1 ? "" : "s", NODE);
    xppe_set_error("%s", msg);
    return XPPE_ERR_RANGE;
  }
  for (i = 0; i < NODE; i++) last_ic[i] = v[i];
  return NODE;
}

static int variable_index(const char *name) {
  int i;
  for (i = 0; i < NODE + NMarkov; i++)
    if (xppe_same_name(name, uvar_names[i])) return i;
  return -1;
}

/* The evaluator's slot of variable i (0 is t): the ODE variables, then,
   after the fixed quantities, the Markov ones, as xppe_analysis.c sets them. */
static int ic_slot(int i) {
  extern int FIX_VAR;
  return i < NODE ? i + 1 : i + 1 + FIX_VAR;
}

/* XPPAUT's subsk() exits on an unclosed bracket: check first. */
static int brackets_close(const char *s) {
  int depth = 0;
  for (; *s; s++) {
    if (*s == '[') depth++;
    if (*s == ']' && --depth < 0) return 0;
  }
  return depth == 0;
}

/* Initial conds > formUla, evaluated as XPPAUT's evaluate_ar_ic() does:
   each variable of target gets the value of formula, with [j] in an array
   target's formula standing for the index. A variable named in the formula
   is its initial value: XPPAUT's evaluator holds whatever the last run or
   equilibrium left there, which the app and a Python script do not share,
   so it is given the initial values for the call and its own back after. */
int xppe_ic_formula(const char *target, const char *formula) {
  void subsk(char *big, char *new, int k, int flag);
  double calculate(char *expr, int *ok);
  double get_ivar(int i);
  void set_ivar(int i, double value);
  char name[256], pat[300], var[300], src[1000], expr[4096];
  double v[MAXODE], held[MAXODE];
  int idx[MAXODE];
  int rc, j, j1 = 0, j2 = 0, n = 0, k = 0, ok, i;
  const char *lb = NULL, *dots = NULL, *rb = NULL;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  for (i = 0; target[i] && k < (int)sizeof name - 1; i++)
    if (!isspace((unsigned char)target[i])) name[k++] = target[i];
  name[k] = '\0';
  if (target[i] || strlen(formula) >= sizeof src) {
    xppe_set_error("name or formula too long", NULL);
    return XPPE_ERR_RANGE;
  }
  if (!brackets_close(name) || !brackets_close(formula)) {
    xppe_set_error("a [ without its ] (or the other way round)", NULL);
    return XPPE_ERR_RANGE;
  }
  if ((lb = strchr(name, '[')) != NULL) {
    dots = strstr(lb, "..");
    rb = strchr(lb, ']');
    if (!dots || !rb || dots > rb) {
      xppe_set_error("write a range of variables as u[1..20], not %s", name);
      return XPPE_ERR_RANGE;
    }
    j1 = atoi(lb + 1);
    j2 = atoi(dots + 2);
    snprintf(pat, sizeof pat, "%.*s[j]%s", (int)(lb - name), name, rb + 1);
  } else {
    snprintf(pat, sizeof pat, "%s", name);
  }
  snprintf(src, sizeof src, "%s", formula);
  /* Every variable first, so that a bad name changes nothing. */
  for (j = j1; j <= j2; j++) {
    if (lb)
      subsk(pat, var, j, 1);
    else
      snprintf(var, sizeof var, "%s", pat);
    if (n >= MAXODE || (idx[n] = variable_index(var)) < 0) {
      xppe_set_error("no variable called %s", var);
      return XPPE_ERR_NAME;
    }
    n++;
  }
  if (n == 0) {
    xppe_set_error("%s names no variable", name);
    return XPPE_ERR_RANGE;
  }
  for (i = 0; i < NODE + NMarkov; i++) held[i] = get_ivar(ic_slot(i));
  for (i = 0; i < NODE + NMarkov; i++) set_ivar(ic_slot(i), last_ic[i]);
  xppe_begin_call();
  XPPE_GUARD_BEGIN((void)0);
  for (k = 0, ok = 1; k < n && ok; k++) {
    if (lb)
      subsk(src, expr, j1 + k, 1);
    else
      snprintf(expr, sizeof expr, "%s", src);
    v[k] = calculate(expr, &ok);
  }
  XPPE_GUARD_END;
  xppe_end_call();
  for (i = 0; i < NODE + NMarkov; i++) set_ivar(ic_slot(i), held[i]);
  if (!ok) {
    xppe_set_error("cannot evaluate %s", expr);
    return XPPE_ERR_NUMERIC;
  }
  for (k = 0; k < n; k++) last_ic[idx[k]] = v[k];
  return n;
}

/* ---- Ensembles of noisy runs ---------------------------------------------- */

static double *ens_data; /* mean, then variance: [which][column][row] */
static int ens_rows, ens_cols;

/* Numerics > stocHastic > Compute, as XPPAUT's batch mode does it with
   @ stoch=1: a Range over the first parameter (or variable) from its value
   to the same value, each run from the initial conditions, and the random
   numbers going on from run to run; append_stoch() adds each run up and
   do_stats() makes the mean and the variance, in single precision. */
int xppe_ensemble(int trials) {
  extern float *my_mean[], *my_variance[];
  extern int stoch_len, STOCH_FLAG, STOCH_HERE, N_TRIALS;
  void free_stoch(void);
  void data_back(void);
  char item[64], v[32];
  double cur = 0, before[MAXPAR];
  int rc, old_suppress, j, i;
  /* A rejected request must never expose an earlier table as its result. */
  free(ens_data);
  ens_data = NULL;
  ens_rows = ens_cols = 0;
  if ((rc = xppe_require_integrator()) != XPPE_OK) return rc;
  if (trials < 2) {
    xppe_set_error("an ensemble needs at least 2 runs", NULL);
    return XPPE_ERR_RANGE;
  }
  snprintf(item, sizeof item, "%s", NUPAR > 0 ? upar_names[0] : uvar_names[0]);
  xppe_get(item, &cur);
  snprintf(v, sizeof v, "%d", trials - 1);
  if ((rc = xppe_set("RANGEOVER", item)) != XPPE_OK || (rc = xppe_set("RANGESTEP", v)) != XPPE_OK ||
      (rc = xppe_set_number("RANGELOW", cur)) != XPPE_OK ||
      (rc = xppe_set_number("RANGEHIGH", cur)) != XPPE_OK ||
      (rc = xppe_set("RANGERESET", "yes")) != XPPE_OK ||
      (rc = xppe_set("RANGEOLDIC", "yes")) != XPPE_OK)
    return rc;
  for (i = 0; i < NUPAR; ++i)
    if ((rc = xppe_get(upar_names[i], before + i)) != XPPE_OK) return rc;
  run_diagnostics[0] = 0;
  xppe_begin_call();
  old_suppress = SuppressOut;
  SuppressOut = 1;
  XPPE_GUARD_BEGIN(STOCH_FLAG = 0; SuppressOut = old_suppress);
  free_stoch();
  N_TRIALS = 0;
  STOCH_FLAG = 1;
  rc = batch_integrate_once();
  STOCH_FLAG = 0;
  XPPE_GUARD_END;
  SuppressOut = old_suppress;
  for (i = 0; i < NUPAR; ++i) {
    double after;
    if (xppe_get(upar_names[i], &after) == XPPE_OK && before[i] != after)
      plintf("Ensemble warning: %s changed from %.17g to %.17g across trials. Check parameter resets.\n",
             upar_names[i], before[i], after);
  }
  if (rc == BATCH_COMPLETE && STOCH_HERE && stoch_len > 0) {
    size_t invalid = 0;
    if (xppe_halt_flag())
      plintf("Ensemble warning: Last trial stopped at event %d. Check the sampling horizon.\n",
             xppe_halt_flag());
    if (POIMAP)
      plintf("Ensemble warning: Poincare samples use crossing times. Check the output grid.\n");
    for (j = 1; j <= NEQ; ++j)
      for (i = 0; i < stoch_len; ++i)
        if (!isfinite(my_mean[j][i]) || !isfinite(my_variance[j][i]) || my_variance[j][i] < 0)
          ++invalid;
    if (invalid)
      plintf("Ensemble warning: %zu nonfinite moments or negative variances. "
             "Raw single-precision results retained.\n", invalid);
  }
  xppe_end_call();
  if (rc != BATCH_COMPLETE || N_TRIALS != trials || !STOCH_HERE || stoch_len <= 0) {
    char message[512];
    snprintf(message, sizeof message, "Ensemble accumulated %d of %d trials. %.390s", N_TRIALS, trials,
             rc == BATCH_COMPLETE ? "No complete shared output table." : xpplab_batch_error);
    xppe_set_error("%s", message);
    if (rc != BATCH_COMPLETE) return rc == BATCH_BOUND ? XPPE_ERR_BOUND : XPPE_ERR_NUMERIC;
    return XPPE_ERR_NUMERIC;
  }
  ens_cols = NEQ + 1;
  ens_rows = stoch_len;
  ens_data = malloc(sizeof(double) * 2 * (size_t)ens_cols * (size_t)ens_rows);
  if (!ens_data) {
    ens_rows = ens_cols = 0;
    return XPPE_ERR_RANGE;
  }
  for (j = 0; j < ens_cols; j++)
    for (i = 0; i < ens_rows; i++) {
      ens_data[(size_t)j * ens_rows + i] = my_mean[j][i];
      ens_data[((size_t)ens_cols + j) * ens_rows + i] = my_variance[j][i];
    }
  /* The browser shows the mean after a batch ensemble: back to the runs,
     whose last one stays as the current run. */
  data_back();
  return ens_rows;
}

int xppe_ensemble_column(int col, int which, double *out, int n) {
  int j, i;
  if (!ens_data || col < -1 || col >= xppe_count(XPPE_COLUMNS) || which < 0 || which > 1) {
    xppe_set_error(ens_data ? "no such column" : "no ensemble yet", NULL);
    return XPPE_ERR_RANGE;
  }
  j = col < 0 ? 0 : N_plist > 0 ? plotlist[col] : col;
  if (j >= ens_cols) return XPPE_ERR_RANGE;
  if (n > ens_rows) n = ens_rows;
  for (i = 0; i < n; i++) out[i] = ens_data[((size_t)which * ens_cols + j) * ens_rows + i];
  return n;
}

/* ---- Equilibria ------------------------------------------------------------ */

int xppe_equilibrium(double *x, double *re, double *im) {
  int rc, ierr = 0;
  xppe_record_saddle(NULL, NULL, NULL);
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if (!x || !re || !im) {
    xppe_set_error("give a guess and two eigenvalue buffers", NULL);
    return XPPE_ERR_RANGE;
  }
  for (int j = 0; j < NODE; ++j)
    if (!isfinite(x[j])) {
      xppe_set_error("equilibrium search needs a finite guess", NULL);
      return XPPE_ERR_RANGE;
    }
  xppe_begin_call();
  XPPE_GUARD_BEGIN((void)0);
  do_sing_info(x, NEWT_ERR, EVEC_ERR, BOUND, EVEC_ITER, NODE, re, im, &ierr);
  XPPE_GUARD_END;
  xppe_end_call();
  if (ierr != 0) {
    xppe_set_error(ierr == 2 ? "the root was found but its eigenvalues did not converge" :
                   ierr == 3 ? "nonfinite equilibrium or Jacobian" :
                   ierr == 4 ? "out of memory for the equilibrium search" :
                               "Newton's method did not converge", NULL);
    return XPPE_ERR_NUMERIC;
  }
  xppe_record_saddle(x, re, im);
  return XPPE_OK;
}
