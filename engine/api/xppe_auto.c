/*
 * Headless AUTO continuation for the engine API (see xppe.h).
 *
 * XPPAUT drives AUTO from its AUTO window: you pick the parameters and the
 * numerics in dialogs, press Run, answer a menu ("Periodic", "Two Param",
 * ...), and grab labelled points with the mouse. This file does the same
 * through function calls. It sets the same state the dialogs set and calls
 * the same upstream routines (auto_run and friends in auto_nox.c), passing
 * the menu answer through the embedding layer's answer queue. The
 * continuation therefore runs exactly as it would in XPPAUT.
 */
#include <ctype.h>
#include <float.h>
#include <math.h>
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "xppe.h"
#include "xppe_internal.h"
#include "xppe_auto_rules.h"
#include "xppe_auto_floquet.h"
#include "xppe_auto_archive.h"
#include "xpps_embed_internal.h"
#include "auto_scope.h"
#include "hopf_projection.h"

#include "auto_nox.h"
#include "xpplim.h"

#define PARAM_BOX 1 /* as in auto_nox.c */

extern BIFUR Auto;
extern ADVAUTO aauto;
extern GRABPT grabpt;
extern DIAGRAM *bifd;
extern int AutoPar[8], NAutoPar, Auto_index_to_array[8];
extern int SuppressBP, DiagFlag, NBifs, NODE, NUPAR;
extern double constants[];
extern char upar_names[MAXPAR][11];
extern char uvar_names[MAXODE][12];

void auto_run(void);
int yes_reset_auto(void);
int get_param_index(char *name);
int find_user_name(int type, char *name);
void set_ivar(int i, double value);
void get_ic(int it, double *x);
void evaluate_derived(void);
void redo_all_fun_tables(void);
void redo_stuff(void);
int get_val(char *name, double *value);
int set_val(char *name, double value);
int plintf(char *fmt, ...);

static char auto_workdir[1024];
static int legacy_diagram, missing_slots, empty_restart;
static xppe_fixed_history fixed;

void xppe_auto_clear_fixed(void) { xppe_free_fixed(&fixed); }

static int auto_paths(void) {
  if (xpplab_auto_paths(auto_workdir)) return XPPE_OK;
  xppe_set_error("AUTO needs a shorter work directory or model filename", NULL);
  return XPPE_ERR_RANGE;
}

/* Old XPPAUT diagrams can be inspected without model identification.
   Do not assign parameters through slots that have no corresponding
   parameter in this model or ask AUTO for missing restart vectors. */
static int restart_present(void) {
  if (!missing_slots && !empty_restart) return XPPE_OK;
  xppe_set_error("this diagram is for inspection only. Open the matching model "
                 "and complete restart file, or reset the diagram", NULL);
  return XPPE_ERR_STATE;
}

static int restart_available(int row) {
  char why[256];
  int rc = restart_present();
  if (rc != XPPE_OK) return rc;
  if (xppe_same_fixed(xppe_fixed_at(&fixed, row), why, sizeof why)) return XPPE_OK;
  xppe_set_error("%s", why);
  return XPPE_ERR_STATE;
}

/* ---- Numerical settings (the AutoNum dialog) ----------------------------- */

typedef struct {
  const char *name;
  double *d;
  int *i;
} auto_option;

static const auto_option auto_options[] = {
    {"NTST", NULL, &Auto.ntst},   {"NMAX", NULL, &Auto.nmx},
    {"NPR", NULL, &Auto.npr},     {"DS", &Auto.ds, NULL},
    {"DSMIN", &Auto.dsmin, NULL}, {"DSMAX", &Auto.dsmax, NULL},
    {"PARMIN", &Auto.rl0, NULL},  {"PARMAX", &Auto.rl1, NULL},
    {"NORMMIN", &Auto.a0, NULL},  {"NORMMAX", &Auto.a1, NULL},
    {"NCOL", NULL, &Auto.ncol},   {"EPSL", &Auto.epsl, NULL},
    {"EPSU", &Auto.epsu, NULL},   {"EPSS", &Auto.epss, NULL},
    {"IAD", NULL, &aauto.iad},    {"MXBF", NULL, &aauto.mxbf},
    {"IID", NULL, &aauto.iid},    {"ITMX", NULL, &aauto.itmx},
    {"ITNW", NULL, &aauto.itnw},  {"NWTN", NULL, &aauto.nwtn},
    {"IADS", NULL, &aauto.iads},  {"SUPPBP", NULL, &SuppressBP},
};
#define N_AUTO_OPTIONS ((int)(sizeof auto_options / sizeof auto_options[0]))

static const auto_option *find_auto_option(const char *name) {
  int i;
  for (i = 0; i < N_AUTO_OPTIONS; i++)
    if (xppe_same_name(name, auto_options[i].name)) return &auto_options[i];
  return NULL;
}

int xppe_auto_get(const char *name, double *value) {
  const auto_option *o;
  int rc;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if (!(o = find_auto_option(name))) {
    xppe_set_error("unknown AUTO setting %s", name);
    return XPPE_ERR_NAME;
  }
  *value = o->d ? *o->d : (double)*o->i;
  return XPPE_OK;
}

static int check_auto_value(const auto_option *o, double value) {
  const char *why = xppe_auto_setting_issue(o->name, value, o->i != NULL);
  if (!why) return XPPE_OK;
  char problem[128];
  snprintf(problem, sizeof problem, "AUTO %s %s", o->name, why);
  xppe_set_error("%s", problem);
  return XPPE_ERR_RANGE;
}

int xppe_auto_set(const char *name, double value) {
  const auto_option *o;
  int rc;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if (!(o = find_auto_option(name))) {
    xppe_set_error("unknown AUTO setting %s", name);
    return XPPE_ERR_NAME;
  }
  if ((rc = check_auto_value(o, value)) != XPPE_OK) return rc;
  if (o->d)
    *o->d = value;
  else
    *o->i = (int)value;
  return XPPE_OK;
}

/* ---- Continuation parameters (the Parameter and Axes dialogs) ----------- */

/* A saved AUTO row has one value per slot, not a private copy of the
   slot names. Correcting a different parameter must never reinterpret
   a value that was already recorded. Resolve both names and plan all
   replacements before writing the shared arrays. */
static int parameter_index(const char *name) {
  char buf[64];
  if (!name || !*name || strlen(name) >= sizeof buf) return -1;
  snprintf(buf, sizeof buf, "%s", name);
  return find_user_name(PARAM_BOX, buf);
}

static int plan_parameter(int slots[8], int index, int keep) {
  for (int i = 0; i < NAutoPar; ++i)
    if (slots[i] == index) return i;
  for (int i = NAutoPar - 1; i >= 0; --i) {
    if (i == keep) continue;
    slots[i] = index;
    return i;
  }
  return -1;
}

int xppe_auto_parameters(const char *main_par, const char *second_par) {
  int rc = xppe_require_model();
  if (rc != XPPE_OK) return rc;
  if ((rc = restart_present()) != XPPE_OK) return rc;
  if (NAutoPar <= 0 || NAutoPar > 8) {
    xppe_set_error("AUTO requires between one and eight parameter slots", NULL);
    return XPPE_ERR_STATE;
  }
  int two = second_par && *second_par;
  int first = parameter_index(main_par);
  int second = two ? parameter_index(second_par) : -1;
  if (first < 0 || (two && second < 0)) {
    const char *bad = first < 0 ? main_par : second_par;
    xppe_set_error("no parameter named %s", bad ? bad : "(missing)");
    return XPPE_ERR_NAME;
  }
  int slots[8], array[8], keep = -1;
  for (int i = 0; i < NAutoPar; ++i) {
    slots[i] = AutoPar[i];
    array[i] = Auto_index_to_array[i];
    if (two && slots[i] == second) keep = i;
  }
  int s1 = plan_parameter(slots, first, keep);
  int s2 = two ? plan_parameter(slots, second, s1) : Auto.icp2;
  if (s1 < 0 || (two && s2 < 0)) {
    xppe_set_error("AUTO cannot assign both parameters in the current slots", NULL);
    return XPPE_ERR_STATE;
  }
  for (int i = 0; i < NAutoPar; ++i) {
    if (slots[i] == AutoPar[i]) continue;
    if (DiagFlag && bifd) {
      xppe_set_error("AUTO has saved values for all its parameter slots. Save and reset "
                     "the diagram before adding %s to the slots.", upar_names[slots[i]]);
      return XPPE_ERR_STATE;
    }
    array[i] = get_param_index(upar_names[slots[i]]);
    if (array[i] < 0) {
      xppe_set_error("cannot assign AUTO parameter %s", upar_names[slots[i]]);
      return XPPE_ERR_STATE;
    }
  }
  for (int i = 0; i < NAutoPar; ++i) {
    AutoPar[i] = slots[i];
    Auto_index_to_array[i] = array[i];
  }
  Auto.icp1 = s1;
  if (two) Auto.icp2 = s2;
  return XPPE_OK;
}

const char *xppe_workdir(void) { return auto_workdir; }

int xppe_auto_set_workdir(const char *dir) {
  if (strlen(dir) >= sizeof auto_workdir) {
    xppe_set_error("directory name too long", NULL);
    return XPPE_ERR_RANGE;
  }
  strcpy(auto_workdir, dir);
  /* AUTO's files are opened by XPPAUT's own code, by the ANSI code page. */
  xppe_ascii_path(auto_workdir, sizeof auto_workdir);
  return XPPE_OK;
}

/* XPPAUT keeps AUTO's scratch and result files (fort.*, model.b/.d/.s) in
   $HOME. Point HOME at the work directory for the duration of a run. */
static char saved_home[1024];
static int had_home;

static void set_home(const char *dir) {
#ifdef _WIN32
  _putenv_s("HOME", dir);
#else
  setenv("HOME", dir, 1);
#endif
}

static void push_workdir(void) {
  const char *h;
  if (!auto_workdir[0]) return;
  h = getenv("HOME");
  had_home = h != NULL;
  if (h) snprintf(saved_home, sizeof saved_home, "%s", h);
  set_home(auto_workdir);
}

static void pop_workdir(void) {
  if (!auto_workdir[0]) return;
  if (had_home) {
    set_home(saved_home);
  } else {
#ifdef _WIN32
    _putenv_s("HOME", "");
#else
    unsetenv("HOME");
#endif
  }
}

/* ---- Running ------------------------------------------------------------ */

extern const char *xpplab_auto_stop;
extern const char *xpplab_auto_row_stop;
extern int xpplab_auto_partial;

const char *xppe_auto_termination(void) {
  return xpplab_auto_stop ? xpplab_auto_stop : "not_run";
}

static void clear_termination(void) {
  xpplab_auto_stop = NULL;
  xpplab_auto_row_stop = NULL;
  xpplab_auto_partial = 0;
}

int xppe_auto_reset(void) {
  int rc;
  clear_termination();
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  xppe_begin_call();
  push_workdir();
  XPPE_GUARD_BEGIN(pop_workdir());
  yes_reset_auto();
  if (missing_slots) {
    NAutoPar = NUPAR < 8 ? NUPAR : 8;
    for (int i = 0; i < NAutoPar; ++i) {
      AutoPar[i] = i;
      Auto_index_to_array[i] = get_param_index(upar_names[i]);
    }
    Auto.icp1 = 0;
    Auto.icp2 = 1;
  }
  legacy_diagram = missing_slots = empty_restart = 0;
  xppe_auto_clear_fixed();
  XPPE_GUARD_END;
  pop_workdir();
  xppe_end_call();
  return XPPE_OK;
}

/* AUTO evaluates the model at its trial parameter values, and XPPAUT keeps
   the last of them as the model's parameters. That value is whatever AUTO
   tried last: NaN when its Newton steps diverged (coaster2D.ode, MX), or a
   stray value far outside the window when a step jumped (6x6.ode left
   a = -1.27e6). Either way the next run of the model, with Live on the next
   frame, computes garbage. So the parameters go back to the values they had
   before the run. The diagram and AUTO's restart data keep every point;
   grabbing a point is how the model moves onto it, as in XPPAUT. */
static void restore_parameters(const double *before) {
  int i, changed = 0;
  for (i = 0; i < NUPAR && i < MAXPAR; i++) {
    double v = 0.0;
    if (get_val(upar_names[i], &v) != 1 || v == before[i]) continue;
    if (!isfinite(v))
      plintf("AUTO left %s at %g; it is back at %g\n", upar_names[i], v, before[i]);
    set_val(upar_names[i], before[i]);
    changed = 1;
  }
  if (changed) redo_stuff();
}

static const DIAGRAM *labelled_point(int label) {
  for (const DIAGRAM *d = DiagFlag && label ? bifd : NULL; d; d = d->next)
    if (d->lab == label) return d;
  return NULL;
}

/* XPPAUT records the family of a two-parameter curve in flag2 and
   the tens digit of itp. The units digit alone (4 for a regular label,
   9 for an endpoint) cannot select the continuation problem. Restrict
   shortcuts to the combinations checked against analytical curves.
   The numbers are LPE2, LPP2, HB2 and FP2 from auto_nox.c. */
typedef struct {
  int flag, tens;
  const char *name, *key;
} restart_action;

static const restart_action *curve_action(const DIAGRAM *d) {
  static const restart_action actions[] = {
    {1, 2, "fold-curve", ""},
    {2, 5, "cycle-fold-curve", ""},
    {XPPE_AUTO_HOPF_CURVE, 3, "hopf-curve", "t"},
    {7, 0, "fixed-period", "f"}
  };
  if (!d || d->lab <= 0 || !d->flag2 || !d->ibr ||
      (d->itp % 10 != 4 && d->itp % 10 != 9) ||
      d->icp1 < 0 || d->icp1 >= NAutoPar || d->icp2 < 0 || d->icp2 >= NAutoPar ||
      d->icp1 == d->icp2 || NAutoPar > 8 ||
      !isfinite(d->par[d->icp1]) || !isfinite(d->par[d->icp2])) return NULL;
  if (d->flag2 != 1 && (!isfinite(d->per) || d->per <= 0.0)) return NULL;
  if ((d->flag2 == 7) != (d->ibr < 0)) return NULL;
  for (size_t j = 0; j < sizeof actions / sizeof *actions; ++j)
    if (actions[j].flag == d->flag2 && actions[j].tens == d->itp / 10)
      return &actions[j];
  return NULL;
}

/* AUTO uses the final time as the period, and interpolates a normalized
   time t at index (storind-1)*t. A plausible orbit on a different time
   grid can therefore be a very different starting function. */
static int seed_table(int minimum, int *imported) {
  extern float **storage;
  extern int storind;
  int source = xppe_seed_source();
  if (source < 0) return source;
  if (!storage || storind < minimum || xppe_rows() != storind || !storage[0]) {
    xppe_set_error("AUTO needs a longer trajectory, including both endpoints", NULL);
    return XPPE_ERR_STATE;
  }
  if (!(storage[0][storind - 1] > 0.) || !isfinite(storage[0][storind - 1])) {
    xppe_set_error("AUTO needs a finite positive final time", NULL);
    return XPPE_ERR_RANGE;
  }
  /* get_start_orbit and get_shifted_orbit both consume NODE rows. */
  for (int j = 0; j <= NODE; ++j) {
    if (!storage[j]) {
      xppe_set_error("AUTO trajectory is missing a state column", NULL);
      return XPPE_ERR_STATE;
    }
    for (int i = 0; i < storind; ++i) {
      if (!isfinite(storage[j][i])) {
        xppe_set_error("AUTO trajectory contains a nonfinite sample", NULL);
        return XPPE_ERR_NUMERIC;
      }
    }
  }
  if (imported) *imported = source == 2;
  return XPPE_OK;
}

int xppe_auto_seed(double *out, int length) {
  extern float **storage;
  extern int storind;
  int rc, imported, worst = 0, moving = 0;
  double grid_error = 0., closure = 0.;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if (!out || length < XPPE_SEED_COUNT) {
    xppe_set_error("AUTO cycle seed report buffer is too small", NULL);
    return XPPE_ERR_RANGE;
  }
  if ((rc = seed_table(3, &imported)) != XPPE_OK) return rc;
  const int last = storind - 1;
  const double period = storage[0][last];
  if (storage[0][0] != 0.) {
    xppe_set_error("a periodic start needs time zero as its first sample; use T0=0 and TRANS=0", NULL);
    return XPPE_ERR_RANGE;
  }
  for (int i = 1; i <= last; ++i) {
    double ti = storage[0][i];
    grid_error = fmax(grid_error, fabs(ti / period - (double)i / last));
    if (ti <= storage[0][i - 1] || grid_error > 8. * FLT_EPSILON) {
      xppe_set_error("a periodic start needs uniform increasing times; integrate one period on a regular grid", NULL);
      return XPPE_ERR_RANGE;
    }
  }
  /* Check each moving coordinate in its own units. Ignore excursions
     too small to separate from roundoff in XPPAUT's binary32 table. */
  for (int j = 1; j <= NODE; ++j) {
    const float *x = storage[j];
    double lo = x[0], hi = x[0];
    for (int i = 1; i <= last; ++i) {
      lo = fmin(lo, x[i]);
      hi = fmax(hi, x[i]);
    }
    if (hi - lo <= 16. * FLT_EPSILON * fmax(fabs(lo), fabs(hi))) continue;
    double gap = fabs((double)x[last] - x[0]) / (hi - lo);
    if (!moving || gap > closure) {
      worst = j;
      closure = gap;
    }
    ++moving;
  }
  if (!moving) {
    xppe_set_error("a periodic start needs a resolved excursion; the trajectory is stationary", NULL);
    return XPPE_ERR_STATE;
  }
  /* This loose input check is not AUTO's convergence tolerance. */
  if (closure > 0.1) {
    char msg[256];
    snprintf(msg, sizeof msg, "periodic start: endpoints of %s differ by %.6g%% of its range "
             "(limit 10%%); supply one nearly closed period", uvar_names[worst - 1], 100. * closure);
    xppe_set_error("%s", msg);
    return XPPE_ERR_RANGE;
  }
  out[XPPE_SEED_SAMPLES] = storind;
  out[XPPE_SEED_PERIOD] = period;
  out[XPPE_SEED_TIME_ERROR] = grid_error;
  out[XPPE_SEED_CLOSURE] = closure;
  out[XPPE_SEED_COLUMN] = worst;
  out[XPPE_SEED_MOVING] = moving;
  out[XPPE_SEED_IMPORTED] = imported;
  return XPPE_OK;
}

int xppe_auto_run_form(const char *choice, const char *form) {
  int rc, before, i;
  double saved[MAXPAR];
  xppe_fixed_run *initial = NULL;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if ((rc = auto_paths()) != XPPE_OK) return rc;
  if (!grabpt.flag && choice && choice[0]) {
    int key = tolower((unsigned char)choice[0]);
    if (key == 'p') {
      double seed[XPPE_SEED_COUNT];
      if ((rc = xppe_auto_seed(seed, XPPE_SEED_COUNT)) != XPPE_OK) return rc;
    } else if (key == 'h' || key == 'e' || key == 'b') {
      if ((rc = seed_table(2, NULL)) != XPPE_OK) return rc;
    }
  }
  if ((rc = restart_present()) != XPPE_OK) return rc;
  if (grabpt.flag && (rc = restart_available(grabpt.index)) != XPPE_OK) return rc;
  if (choice && !strcmp(choice, "resume")) {
    const DIAGRAM *d = grabpt.flag ? labelled_point(grabpt.lab) : NULL;
    const restart_action *action = curve_action(d);
    if (!action || d->ibr != grabpt.ibr || d->itp != grabpt.itp ||
        d->ntot != grabpt.ntot || (form && *form)) {
      xppe_set_error("select a labelled, supported two-parameter curve point to resume", NULL);
      return XPPE_ERR_STATE;
    }
    if (Auto.icp1 != d->icp1 || Auto.icp2 != d->icp2) {
      xppe_set_error("resume requires the two recorded axes in their original order", NULL);
      return XPPE_ERR_STATE;
    }
    if (Auto.ips == 9 || (Auto.ips == 4 && d->flag2 == 2)) {
      xppe_set_error("resume the curve outside a homoclinic or boundary value run", NULL);
      return XPPE_ERR_STATE;
    }
    choice = action->key;
  }
  clear_termination();
  /* A model option or saved diagram may have bypassed xppe_auto_set. */
  for (i = 0; i < N_AUTO_OPTIONS; i++) {
    const auto_option *o = &auto_options[i];
    rc = check_auto_value(o, o->d ? *o->d : (double)*o->i);
    if (rc != XPPE_OK) return rc;
  }
  before = xppe_auto_count();
  if (!legacy_diagram && NUPAR > NAutoPar &&
      !(initial = xppe_capture_fixed(before, AutoPar, NAutoPar))) {
    xppe_set_error("cannot record finite fixed model parameters for this AUTO run", NULL);
    return XPPE_ERR_STATE;
  }
  xppe_begin_call();
  xpps_answers_clear();
  if (choice && choice[0]) xpps_answers_push(choice);
  if (form && form[0]) xpps_answers_push(form);
  /* A run adds to the diagram: AUTO keeps the earlier runs' restart data,
     and new labels and branches go on from the diagram's (auto_nox.c
     do_auto(), autlib1.c newlab()). */
  {
    extern int xpplab_keep_runs, xpplab_label_floor, xpplab_branch_floor;
    DIAGRAM *d;
    xpplab_keep_runs = xpplab_label_floor = xpplab_branch_floor = 0;
    if (DiagFlag)
      for (d = bifd; d; d = d->next) {
        xpplab_keep_runs = 1;
        if (d->lab > xpplab_label_floor) xpplab_label_floor = d->lab;
        if (abs(d->ibr) > xpplab_branch_floor) xpplab_branch_floor = abs(d->ibr);
      }
  }
  for (i = 0; i < NUPAR && i < MAXPAR; i++) {
    saved[i] = 0.;
    get_val(upar_names[i], &saved[i]);
  }
  push_workdir();
  XPPE_GUARD_BEGIN((pop_workdir(), free(initial), xpplab_auto_stop = "numerical_failure"));
  auto_run();
  XPPE_GUARD_END;
  {
    extern int xpplab_keep_runs, xpplab_label_floor, xpplab_branch_floor;
    xpplab_keep_runs = xpplab_label_floor = xpplab_branch_floor = 0;
  }
  pop_workdir();
  restore_parameters(saved);
  xpps_answers_clear();
  xppe_end_call();
  if (xppe_auto_count() == before) {
    free(initial);
    if (!xpplab_auto_stop) xpplab_auto_stop = "no_points";
    xppe_set_error("AUTO computed no points; see the log", NULL);
    return XPPE_ERR_NUMERIC;
  }
  xppe_append_fixed(&fixed, initial);
  if (!xpplab_auto_stop) xpplab_auto_stop = "unknown";
  return XPPE_OK;
}

int xppe_auto_run(const char *choice) { return xppe_auto_run_form(choice, NULL); }

/* ---- The diagram -------------------------------------------------------- */

static DIAGRAM *nth_point(int i) {
  DIAGRAM *d = bifd;
  if (!DiagFlag || i < 0) return NULL;
  while (d && i > 0) {
    d = d->next;
    i--;
  }
  return d;
}

const char *xppe_auto_point_termination(int i) {
  const DIAGRAM *d = nth_point(i);
  if (!d) return NULL;
  return d->termination ? d->termination : "";
}

static const char *point_stability(const DIAGRAM *d) {
  if (!d) return NULL;
  if (d->itp % 10 == -9 || d->flag2 || NODE <= 0) return "unknown";
  for (int j = 0; j < NODE; ++j)
    if (!isfinite(d->evr[j]) || !isfinite(d->evi[j])) return "unknown";
  return d->ntot < 0 ? "stable" : "unstable";
}

const char *xppe_auto_point_stability(int i) {
  return point_stability(nth_point(i));
}

const char *xppe_auto_point_restart(int i) {
  const DIAGRAM *d = nth_point(i);
  if (!d) return NULL;
  const restart_action *action = missing_slots || empty_restart ? NULL : curve_action(d);
  return action ? action->name : "";
}

int xppe_auto_count(void) {
  DIAGRAM *d;
  int n = 0;
  if (!xppe_loaded() || !DiagFlag) return 0;
  for (d = bifd; d; d = d->next) n++;
  return n;
}

static const char *type_name(int itp) {
  switch (itp % 10) {
  case 1:
  case 6:
    return "BP";
  case 2:
  case 5:
    return "LP";
  case 3:
    return "HB";
  case -4:
    return "UZ";
  case 7:
    return "PD";
  case 8:
    return "TR";
  case 9:
    return "EP";
  case -9:
    return "MX";
  }
  return "";
}

/* Near a homoclinic orbit the period of a periodic branch grows without
   bound while the parameter stops moving (to 1e-6 or so for the kite model),
   and AUTO's test functions then flag a limit point or branch point at nearly
   every step. Those labels are noise, not bifurcations: report such points
   as ordinary ones. A point counts as noise when it is a one-parameter
   LP/BP/PD/TR whose period is at least 10 times that of the branch's first
   point and whose parameter equals the previous point's to 1e-5 (relative). */
static int is_period_tail_noise(const DIAGRAM *d) {
  const DIAGRAM *q, *first = NULL, *prev = NULL;
  double a, b;
  switch (d->itp % 10) {
  case 1: case 6: case 2: case 5: case 7: case 8: break;
  default: return 0;
  }
  if (d->ibr >= 0 || d->flag2) return 0;
  for (q = bifd; q && q != d; q = q->next)
    if (q->ibr == d->ibr) {
      if (!first) first = q;
      prev = q;
    }
  if (!first || !prev || !(first->per > 0) || d->per < 10.0 * first->per)
    return 0;
  a = d->par[d->icp1];
  b = prev->par[d->icp1];
  return fabs(a - b) <= 1e-5 * (1.0 + fabs(a));
}

int xppe_auto_point(int i, xppe_auto_point_info *info) {
  DIAGRAM *d = nth_point(i);
  if (!d) {
    xppe_set_error("no such diagram point", NULL);
    return XPPE_ERR_RANGE;
  }
  memset(info, 0, sizeof *info);
  info->branch = d->ibr;
  info->point = d->ntot;
  info->type = d->itp;
  info->label = d->lab;
  info->stable = d->ntot < 0;   /* AUTO's sign convention */
  info->periodic = d->ibr < 0;  /* XPPAUT's convention */
  info->two_parameter = d->flag2;
  info->par1_slot = d->icp1;
  info->par2_slot = d->icp2;
  info->par1 = d->par[d->icp1];
  info->par2 = d->icp2 >= 0 && d->icp2 < NAutoPar ? d->par[d->icp2] : 0.0;
  info->norm = d->norm;
  info->period = d->per;
  snprintf(info->type_name, sizeof info->type_name, "%s",
           is_period_tail_noise(d) ? "" : type_name(d->itp));
  return XPPE_OK;
}

static int planar_hopf_data(const DIAGRAM *d, double *out, int n) {
  extern double variables[];
  extern int FIX_VAR;
  int on_curve = d->flag2 == XPPE_AUTO_HOPF_CURVE;
  int at_crossing = !d->flag2 && !strcmp(type_name(d->itp), "HB");
  if (d->ibr <= 0 || !d->lab || !(at_crossing || on_curve)) {
    xppe_set_error("select a labelled Hopf point or a labelled point on a two-parameter Hopf curve", NULL);
    return XPPE_ERR_STATE;
  }
  if (!xpps_planar_flow_supported() || NAutoPar != NUPAR || NAutoPar > 8) {
    xppe_set_error("Hopf criticality requires a supported smooth autonomous planar ODE with all parameters saved by AUTO", NULL);
    return XPPE_ERR_STATE;
  }
  if (!out || n < 0 || !isfinite(d->u0[0]) || !isfinite(d->u0[1])) {
    xppe_set_error("invalid Hopf point or result buffer", NULL);
    return XPPE_ERR_RANGE;
  }
  for (int j = 0; j < NAutoPar; ++j) {
    if (!isfinite(d->par[j])) {
      xppe_set_error("AUTO point has a nonfinite parameter", NULL);
      return XPPE_ERR_STATE;
    }
  }
  /* The scope excludes derived parameters, tables, events and side effects.
     my_rhs updates parser time, states and fixed variables while sampling. */
  double saved_par[8], saved_var[MAXODE1];
  int nvars = 1 + NODE + FIX_VAR;
  if (nvars > MAXODE1) return XPPE_ERR_RANGE;
  memcpy(saved_var, variables, nvars * sizeof(double));
  for (int j = 0; j < NAutoPar; ++j) {
    saved_par[j] = constants[Auto_index_to_array[j]];
    constants[Auto_index_to_array[j]] = d->par[j];
  }
  double h = .0005 * (1.0 + fmax(fabs(d->u0[0]), fabs(d->u0[1])));
  xpps_hopf_projection coarse, medium, fine;
  int ok = xpps_planar_hopf_step(d->u0, 4*h, &coarse) &&
           xpps_planar_hopf_step(d->u0, 2*h, &medium) &&
           xpps_planar_hopf_step(d->u0, h, &fine);
  for (int j = 0; j < NAutoPar; ++j) constants[Auto_index_to_array[j]] = saved_par[j];
  memcpy(variables, saved_var, nvars * sizeof(double));
  if (!ok) {
    xppe_set_error("Hopf equilibrium, nonzero imaginary pair or coefficient could not be resolved", NULL);
    return XPPE_ERR_NUMERIC;
  }
  double spread = fmax(fabs(coarse.l1-medium.l1), fabs(medium.l1-fine.l1));
  double resolution = fmax(fine.roundoff, 2*spread);
  if (!isfinite(resolution)) {
    xppe_set_error("Hopf coefficient resolution exceeded numerical range", NULL);
    return XPPE_ERR_NUMERIC;
  }
  double data[XPPE_HOPF_COUNT] = {fine.omega, fine.l1, resolution, coarse.l1,
      medium.l1, h, fine.equilibrium_residual, fine.real_part};
  memcpy(data + XPPE_HOPF_Q_RE, fine.qr, sizeof(fine.qr));
  memcpy(data + XPPE_HOPF_Q_IM, fine.qi, sizeof(fine.qi));
  memcpy(data + XPPE_HOPF_P_RE, fine.pr, sizeof(fine.pr));
  memcpy(data + XPPE_HOPF_P_IM, fine.pi, sizeof(fine.pi));
  data[XPPE_HOPF_SIGN] = (fine.l1 > resolution) - (fine.l1 < -resolution);
  if (n > XPPE_HOPF_COUNT) n = XPPE_HOPF_COUNT;
  memcpy(out, data, n * sizeof(double));
  return n;
}

static int floquet_evidence(const DIAGRAM *d, double evidence[XPPE_FL_COUNT]) {
  int flags = 0;
  if (d->ibr >= 0 || d->itp % 10 == -9 || d->flag2 || !isfinite(d->per) ||
      d->per <= 0. || !xpps_floquet_flow_supported())
    flags |= XPPE_FL_UNSUPPORTED;
  switch (d->itp % 10) {
    case 1: case 2: case 5: case 6: case 7: case 8:
      flags |= XPPE_FL_CRITICAL;
  }
  int moving = 0;
  for (int j = 0; j < NODE; ++j) {
    double hi = d->uhi[j], lo = d->ulo[j];
    if (!isfinite(hi) || !isfinite(lo)) flags |= XPPE_FL_MISSING;
    if (hi - lo > 8. * sqrt(DBL_EPSILON) * fmax(fabs(hi), fabs(lo))) moving = 1;
  }
  if (!moving) flags |= XPPE_FL_CONSTANT;
  flags = xppe_screen_floquet(NODE, flags, d->ntot < 0, d->evr, d->evi, evidence);
  if (NODE > 2 && !(flags & (XPPE_FL_UNSUPPORTED | XPPE_FL_MISSING))) {
    const double *v = d->variational;
    if (!d->has_variational)
      flags |= XPPE_FL_UNCHECKED;
    else if (v[XPPE_VAR_CLEARANCE] <= v[XPPE_VAR_BAND] ||
             v[XPPE_VAR_PHASE] >= 1e-4 ||
             v[XPPE_VAR_OUTSIDE] != evidence[XPPE_FL_OUTSIDE])
      flags |= XPPE_FL_DISPUTED;
  }
  evidence[XPPE_FL_FLAGS] = flags;
  return flags;
}

/* An independent phase estimate may support a new integration of an
   attracting planar orbit, even if the original pencil's phase error
   keeps the diagram row unclassified. Never grant this exception near a
   transverse crossing or without an independently resolved sign. */
static int phase_ready(const DIAGRAM *d) {
  if (d->ibr >= 0 || !d->lab || strcmp(point_stability(d), "stable")) return 0;
  double evidence[XPPE_FL_COUNT];
  int flags = floquet_evidence(d, evidence);
  if (!flags) return 1;
  if (flags != XPPE_FL_PHASE || NODE != 2 || !d->has_variational ||
      evidence[XPPE_FL_PHASE_ERROR] >= .01) return 0;
  const double *v = d->variational;
  return v[XPPE_VAR_PHASE] < 1e-4 && v[XPPE_VAR_CLOSURE] < 1e-4 &&
         v[XPPE_VAR_REPEAT] < 1e-4 && v[XPPE_VAR_OUTSIDE] == 0. &&
         v[XPPE_VAR_RADIUS] < 1. && v[XPPE_VAR_CLEARANCE] > v[XPPE_VAR_BAND];
}

int xppe_auto_point_data(int i, int what, double *out, int n) {
  DIAGRAM *d = nth_point(i);
  const double *src = NULL;
  int k, len = NODE;
  if (!d) {
    xppe_set_error("no such diagram point", NULL);
    return XPPE_ERR_RANGE;
  }
  if ((what == XPPE_AUTO_HOPF || what == XPPE_AUTO_DOUBLE_ZERO || what == XPPE_AUTO_HB_CHECK) &&
      restart_available(i) != XPPE_OK) return XPPE_ERR_STATE;
  switch (what) {
  case XPPE_AUTO_HOPF: return planar_hopf_data(d, out, n);
  case XPPE_AUTO_HB_WINDOW:
    return xppe_hopf_crossing(d, 0, out, n);
  case XPPE_AUTO_HB_CHECK:
    if (legacy_diagram) {
      xppe_set_error("a crossing check needs the original model and parameter record", NULL);
      return XPPE_ERR_STATE;
    }
    return xppe_hopf_crossing(d, 1, out, n);
  case XPPE_AUTO_DOUBLE_ZERO: return xpps_refine_double_zero(d, out, n);
  case XPPE_AUTO_U0: src = d->u0; break;
  case XPPE_AUTO_UMAX: src = d->uhi; break;
  case XPPE_AUTO_UMIN: src = d->ulo; break;
  case XPPE_AUTO_UMEAN: src = d->ubar; break;
  case XPPE_AUTO_EIG_RE: src = d->evr; break;
  case XPPE_AUTO_EIG_IM: src = d->evi; break;
  case XPPE_AUTO_PARAMS: src = d->par; len = NAutoPar; break;
  case XPPE_AUTO_FLOQUET: {
    if (d->ibr >= 0) return 0;
    double evidence[XPPE_FL_COUNT];
    floquet_evidence(d, evidence);
    if (!out || n < 0) return XPPE_ERR_RANGE;
    if (n > XPPE_FL_COUNT) n = XPPE_FL_COUNT;
    memcpy(out, evidence, n * sizeof *out);
    return n;
  }
  case XPPE_AUTO_PHASE_READY:
    if (!out || n < 1) return XPPE_ERR_RANGE;
    out[0] = phase_ready(d);
    return 1;
  case XPPE_AUTO_VARIATIONAL:
    if (!d->has_variational) return 0;
    if (!out || n < 0) return XPPE_ERR_RANGE;
    if (n > XPPE_VAR_COUNT) n = XPPE_VAR_COUNT;
    memcpy(out, d->variational, n * sizeof *out);
    return n;
  case XPPE_AUTO_MODEL_PARAMS: {
    const xppe_fixed_run *run = xppe_fixed_at(&fixed, i);
    if (missing_slots || (NUPAR > NAutoPar && !run)) return 0;
    if (n > NUPAR) n = NUPAR;
    for (k = 0; k < NAutoPar; ++k)
      if (AutoPar[k] >= 0 && AutoPar[k] < n) out[AutoPar[k]] = d->par[k];
    if (run)
      for (k = 0; k < run->count; ++k)
        if (run->entries[k].index < n) out[run->entries[k].index] = run->entries[k].value;
    return n;
  }
  default:
    xppe_set_error("unknown point data kind", NULL);
    return XPPE_ERR_RANGE;
  }
  if (n > len) n = len;
  for (k = 0; k < n; k++) out[k] = src[k];
  return n;
}

const char *xppe_auto_parameter_name(int slot) {
  if (!xppe_loaded() || slot < 0 || slot >= NAutoPar) return NULL;
  return AutoPar[slot] < NUPAR ? upar_names[AutoPar[slot]] : "?";
}

int xppe_auto_parameter_count(void) { return xppe_loaded() ? NAutoPar : 0; }

int xppe_auto_main_slot(int which) {
  if (!xppe_loaded()) return -1;
  return which == 0 ? Auto.icp1 : Auto.icp2;
}

/* Select a labelled point for the next run, like XPPAUT's Grab. The body
   mirrors the end of traverse_diagram() in auto_x11.c. */
int xppe_auto_grab(int label) {
  DIAGRAM *d;
  int i, rc;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if ((rc = restart_present()) != XPPE_OK) return rc;
  if (!DiagFlag) {
    xppe_set_error("the diagram is empty", NULL);
    return XPPE_ERR_STATE;
  }
  for (d = bifd; d; d = d->next)
    if (d->lab == label && label != 0) break;
  if (!d) {
    xppe_set_error("no point with that label", NULL);
    return XPPE_ERR_NAME;
  }
  if ((rc = restart_available(d->index)) != XPPE_OK) return rc;
  xppe_begin_call();
  XPPE_GUARD_BEGIN((void)0);
  grabpt.ibr = d->ibr;
  grabpt.lab = d->lab;
  for (i = 0; i < 8; i++) grabpt.par[i] = d->par[i];
  grabpt.icp1 = d->icp1;
  grabpt.icp2 = d->icp2;
  grabpt.per = d->per;
  grabpt.torper = d->torper;
  for (i = 0; i < NODE; i++) {
    grabpt.uhi[i] = d->uhi[i];
    grabpt.ulo[i] = d->ulo[i];
    grabpt.u0[i] = d->u0[i];
    grabpt.ubar[i] = d->ubar[i];
    set_ivar(i + 1, grabpt.u0[i]);
  }
  get_ic(0, grabpt.u0);
  grabpt.flag = 1;
  grabpt.itp = d->itp;
  grabpt.ntot = d->ntot;
  grabpt.nfpar = d->nfpar;
  grabpt.index = d->index;
  for (i = 0; i < NAutoPar; i++)
    constants[Auto_index_to_array[i]] = grabpt.par[i];
  evaluate_derived();
  redo_all_fun_tables();
  XPPE_GUARD_END;
  xppe_end_call();
  return XPPE_OK;
}

int xppe_auto_ungrab(void) {
  int rc;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  grabpt.flag = 0;
  return XPPE_OK;
}

/* ---- Files: AUTO > File > Save diagram, Load diagram, Import orbit -------- */

#include "diagram.h"

/* save_auto() (auto_nox.c) to the path given, without its file dialog: the
   settings, the plot, the diagram and AUTO's restart data (its .s file). */
/* The line XPP Lab writes at the end of a .auto file: the model's
   variables, so that loading can refuse a diagram of another model. XPPAUT
   copies the end of the file into its .s file with the restart data, where
   its readers (findlb(), newlab()) stop at the first line that is not a
   record, so it still reads the file. */
#define MODEL_RECORD "# XPP Lab model:"
#define STOP_RECORD "# XPP Lab stop:"
extern char uvar_names[MAXODE][12];
extern char this_auto_file[];

static void write_model_record(FILE *fp) {
  int i;
  /* The restart reader stops at a comment. Keep the existing model
     record last so earlier versions still check the model identity. */
  fputc('\n', fp);
  for (const DIAGRAM *d = bifd; d; d = d->next)
    if (d->termination)
      fprintf(fp, STOP_RECORD " %d %d %d %d %d %s\n", d->index, d->ibr,
              d->ntot, d->itp, d->lab, d->termination);
  fprintf(fp, "%s variables", MODEL_RECORD);
  for (i = 0; i < NODE; i++) fprintf(fp, " %s", uvar_names[i]);
  fprintf(fp, "; parameters");
  for (i = 0; i < NAutoPar; i++)
    fprintf(fp, " %s", AutoPar[i] >= 0 && AutoPar[i] < NUPAR ? upar_names[AutoPar[i]] : "?");
  fputc('\n', fp);
}

/* 1 when the file's record names the open model's variables, and its
   parameters at the places the file's AUTO settings point to (their first
   line), or the file has no record (XPPAUT's files, and XPP Lab's before
   0.1.4); else 0, with the reason in why. */
static int model_record_matches(FILE *fp, char *why, size_t len) {
  char line[4096], last[4096] = "", *vars, *pars, *tok;
  int npar = 0, slot[8], i, n = 0, ok = 1;
  size_t k;
  if (fscanf(fp, "%d", &npar) != 1 || npar < 0 || npar > 8) npar = 0;
  for (i = 0; i < npar; i++)
    if (fscanf(fp, "%d", &slot[i]) != 1) npar = i;
  rewind(fp);
  while (fgets(line, sizeof line, fp))
    if (strncmp(line, MODEL_RECORD, strlen(MODEL_RECORD)) == 0)
      snprintf(last, sizeof last, "%s", line + strlen(MODEL_RECORD));
  rewind(fp);
  if (!last[0]) return 1;
  for (k = 0; last[k]; k++)
    if (last[k] == '\r' || last[k] == '\n') last[k] = '\0';
  vars = strstr(last, "variables");
  pars = strstr(last, "; parameters");
  if (!vars || !pars) return 1; /* a record this version cannot read */
  *pars = '\0';
  vars += strlen("variables");
  pars += strlen("; parameters");
  {
    char copy[4096];
    snprintf(copy, sizeof copy, "%s", vars);
    for (tok = strtok(copy, " "); tok; tok = strtok(NULL, " "), n++)
      if (n >= NODE || !xppe_same_name(tok, uvar_names[n])) ok = 0;
    if (n != NODE) ok = 0;
    snprintf(copy, sizeof copy, "%s", pars);
    for (i = 0, tok = strtok(copy, " "); tok; tok = strtok(NULL, " "), i++)
      if (i >= npar || slot[i] < 0 || slot[i] >= NUPAR ||
          !xppe_same_name(tok, upar_names[slot[i]]))
        ok = 0;
  }
  if (ok) return 1;
  k = (size_t)snprintf(why, len, "it is a diagram of a model with the variables%s and "
                                 "the parameters%s; this model has the variables", vars, pars);
  for (i = 0; i < NODE && k < len; i++)
    k += (size_t)snprintf(why + k, len - k, " %s", uvar_names[i]);
  if (k < len) k += (size_t)snprintf(why + k, len - k, " and the parameters");
  for (i = 0; i < NUPAR && i < 8 && k < len; i++)
    k += (size_t)snprintf(why + k, len - k, " %s", upar_names[i]);
  return 0;
}

/* Match an ordered, optional annotation by complete row identity. Never put
   a file-supplied string or an inferred reason in the API. */
static void restore_stop(DIAGRAM **next, const char *line) {
  static const char *const codes[] = {
    "parameter_min", "parameter_max", "norm_min", "norm_max",
    "step_limit", "user_target", "cancelled", "corrector_failure"
  };
  char code[32], extra;
  int index, branch, point, type, label;
  if (sscanf(line, STOP_RECORD " %9d %9d %9d %9d %9d %31s %c",
             &index, &branch, &point, &type, &label, code, &extra) != 6)
    return;
  DIAGRAM *d = *next;
  while (d && d->index < index) d = d->next;
  if (!d || d->index != index || d->ibr != branch || d->ntot != point ||
      d->itp != type || d->lab != label || !label ||
      type % 10 != (strcmp(code, "corrector_failure") == 0 ? -9 : 9))
    return;
  for (size_t j = 0; j < sizeof codes / sizeof codes[0]; ++j)
    if (strcmp(code, codes[j]) == 0) {
      d->termination = codes[j];
      *next = d->next;
      return;
    }
}

/* Install only the numeric restart stream in XPPAUT's private file.
   The current diagram and its restart file stay usable if writing fails. */
static int install_restart(FILE *fp, long start, size_t lines) {
  char path[1100], tmp[1200], line[4096];
  if (fseek(fp, start, SEEK_SET)) return 0;
  snprintf(path, sizeof path, "%s.s", this_auto_file);
  FILE *out = xppe_open_stage(path, tmp, sizeof tmp);
  if (!out) return 0;
  int ok = 1;
  while (lines && fgets(line, sizeof line, fp)) {
    if (line[0] == '#' || !line[strspn(line, " \t\r\n")]) continue;
    /* The source is binary. Write one native line ending per record, even
       when the archive came from a system with different line endings. */
    size_t n = strlen(line);
    while (n && (line[n - 1] == '\r' || line[n - 1] == '\n')) --n;
    line[n] = '\0';
    if (fputs(line, out) == EOF || fputc('\n', out) == EOF) {
      ok = 0;
      break;
    }
    --lines;
  }
  ok = ok && !lines && !ferror(fp) && !fseek(fp, 0, SEEK_SET);
  return xppe_close_stage(out, tmp, path, ok);
}

int xppe_auto_save(const char *path) {
  char stage[4096];
  int rc, status = 0;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  /* Save the fixed values in force when the diagram was computed, even
     if the model has since been edited. */
  if ((rc = restart_present()) != XPPE_OK || (rc = auto_paths()) != XPPE_OK) return rc;
  if (NBifs <= 1) {
    xppe_set_error("the diagram is empty", NULL);
    return XPPE_ERR_STATE;
  }
  FILE *fp = xppe_open_stage(path, stage, sizeof stage);
  if (!fp) {
    xppe_set_error("cannot write %s", path);
    return XPPE_ERR_RANGE;
  }
  xppe_begin_call();
  push_workdir();
  XPPE_GUARD_BEGIN((pop_workdir(), xppe_close_stage(fp, stage, path, 0)));
  save_auto_numerics(fp);
  save_auto_graph(fp);
  if (save_diagram(fp, NODE) == 1) {
    save_q_file(fp);
    xppe_restart_settings data = {
      .present = !legacy_diagram, .fixed = fixed, .ncol = Auto.ncol, .suppbp = SuppressBP,
      .first = Auto.icp1, .second = Auto.icp2, .ips = Auto.ips,
      .epsl = Auto.epsl, .epsu = Auto.epsu, .epss = Auto.epss
    };
    if (!ferror(fp) && xppe_write_restart_record(fp, &data)) {
      write_model_record(fp);
      status = 1;
    }
  }
  XPPE_GUARD_END;
  pop_workdir();
  xppe_end_call();
  if (!xppe_close_stage(fp, stage, path, status)) {
    xppe_set_error("could not finish writing the AUTO diagram and restart data to %s", path);
    return XPPE_ERR_STATE;
  }
  return XPPE_OK;
}

/* load_auto() from the path given, without its dialogs: the diagram so far
   is forgotten (yes_reset_auto(), as xppe_auto_reset() does), then the
   file's settings, diagram and restart data replace it, so its labelled
   points can be grabbed and continued. */
int xppe_auto_load(const char *path) {
  FILE *fp;
  int rc, status = 0;
  char why[1024];
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if ((rc = auto_paths()) != XPPE_OK) return rc;
  /* Archive validation records the restart offset with ftell. On Windows,
     text mode can seek to the wrong byte for a file with Unix newlines. */
  if ((fp = xppe_fopen_utf8(path, "rb")) == NULL) {
    xppe_set_error("cannot read %s", path);
    return XPPE_ERR_LOAD;
  }
  /* A diagram of another model loads without complaint, and continuing
     from its labels fails (#131): refuse it, and keep the diagram shown. */
  xppe_restart_settings data;
  if (!model_record_matches(fp, why, sizeof why) ||
      !xppe_check_archive(fp, &data, why, sizeof why)) {
    char msg[2048];
    fclose(fp);
    snprintf(msg, sizeof msg, "%s was not loaded: %s", path, why);
    xppe_set_error("%s", msg);
    return XPPE_ERR_LOAD;
  }
  if (!install_restart(fp, data.start, data.restart_lines)) {
    xppe_free_fixed(&data.fixed);
    fclose(fp);
    xppe_set_error("cannot install the restart data from %s in the AUTO work directory", path);
    return XPPE_ERR_LOAD;
  }
  xppe_begin_call();
  push_workdir();
  clear_termination();
  XPPE_GUARD_BEGIN((pop_workdir(), fclose(fp), xppe_free_fixed(&data.fixed)));
  if (NBifs > 1) xpplab_reset_auto(1);
  load_auto_numerics(fp);
  load_auto_graph(fp);
  if ((status = load_diagram(fp, NODE)) == 1) {
    DIAGRAM *next = bifd, *variation = bifd;
    char line[4096];
    while (fgets(line, sizeof line, fp)) {
      if (!strncmp(line, STOP_RECORD, strlen(STOP_RECORD))) restore_stop(&next, line);
      if (data.present && !strncmp(line, XPPE_VARIATIONAL_RECORD, sizeof XPPE_VARIATIONAL_RECORD - 1)) {
        double v[XPPE_VAR_COUNT];
        int row = xppe_read_variational(line, v);
        while (variation && variation->index < row) variation = variation->next;
        if (variation && variation->index == row && variation->ibr < 0) {
          memcpy(variation->variational, v, sizeof v);
          variation->has_variational = 1;
          variation = variation->next;
        }
      }
    }
    legacy_diagram = !data.present;
    xppe_auto_clear_fixed();
    fixed = data.fixed;
    if (fixed.count)
      plintf("Fixed parameters recorded separately for %d AUTO runs. "
             "Match the values at the selected point before continuing.\n", fixed.count);
    missing_slots = data.missing_slots;
    empty_restart = data.empty;
    if (data.present) {
      Auto.ncol = data.ncol;
      Auto.epsl = data.epsl;
      Auto.epsu = data.epsu;
      Auto.epss = data.epss;
      SuppressBP = data.suppbp;
      Auto.icp1 = data.first;
      Auto.icp2 = data.second;
      Auto.ips = data.ips;
    } else {
      plintf("Legacy AUTO file: source and restart fingerprints unavailable. "
             "Check the model and numerical settings.\n");
    }
    if (missing_slots || empty_restart)
      plintf("Inspection only: missing parameter slots or AUTO restart vectors.\n");
  }
  fclose(fp);
  XPPE_GUARD_END;
  pop_workdir();
  xppe_end_call();
  if (status != 1) {
    xppe_free_fixed(&data.fixed);
    xppe_set_error("%s holds no diagram", path);
    return XPPE_ERR_LOAD;
  }
  return XPPE_OK;
}

/* load_auto_orbitx() (Import orbit): the periodic orbit at a labelled point,
   one period from AUTO's restart data, becomes the current run. */
int xppe_auto_orbit(int label) {
  int rc, imported;
  if ((rc = xppe_require_model()) != XPPE_OK) return rc;
  if ((rc = auto_paths()) != XPPE_OK) return rc;
  if ((rc = restart_present()) != XPPE_OK) return rc;
  const DIAGRAM *d = labelled_point(label);
  if (!d) {
    xppe_set_error("no point with that label", NULL);
    return XPPE_ERR_NAME;
  }
  if ((rc = restart_available(d->index)) != XPPE_OK) return rc;
  if (d->ibr >= 0) {
    xppe_set_error("a steady state has no orbit; grab it to make it the "
                   "initial values", NULL);
    return XPPE_ERR_STATE;
  }
  xppe_begin_call();
  push_workdir();
  XPPE_GUARD_BEGIN(pop_workdir());
  imported = load_auto_orbitx(d->ibr, 1, d->lab, d->per);
  XPPE_GUARD_END;
  pop_workdir();
  xppe_end_call();
  if (imported < 0) {
    char error[128];
    snprintf(error, sizeof error, "the AUTO orbit needs MAXSTOR of at least %d rows", -imported);
    xppe_set_error("%s", error);
    return XPPE_ERR_RANGE;
  }
  if (!imported || xppe_rows() <= 0) {
    xppe_set_error("AUTO's restart data has no complete orbit with that label", NULL);
    return XPPE_ERR_STATE;
  }
  xppe_mark_auto_orbit();
  return XPPE_OK;
}

int xppe_auto_prepare_cycle(int label, int intervals) {
  static const char *const settings[] = {"TOTAL", "T0", "TRANS", "DT", "NOUT"};
  double old[5], values[5], ics[MAXODE], parameters[8], maxstor, poimap;
  int rc = xppe_require_phase_model("AUTO cycle preparation");
  if (rc != XPPE_OK) return rc;
  if ((rc = restart_present()) != XPPE_OK) return rc;
  const DIAGRAM *d = labelled_point(label);
  if (!d) {
    xppe_set_error("no point with that label", NULL);
    return XPPE_ERR_NAME;
  }
  if ((rc = restart_available(d->index)) != XPPE_OK) return rc;
  if (d->ibr >= 0 || strcmp(point_stability(d), "stable") != 0 ||
      !isfinite(d->per) || d->per <= 0) {
    xppe_set_error("choose a stable labelled orbit on a one-parameter branch", NULL);
    return XPPE_ERR_STATE;
  }
  if (!phase_ready(d)) {
    xppe_set_error("unresolved Floquet stability. Choose a stable labelled orbit away from "
                   "a crossing and verify the multipliers on a finer mesh", NULL);
    return XPPE_ERR_NUMERIC;
  }
  if ((rc = xppe_get_option("MAXSTOR", &maxstor)) != XPPE_OK) return rc;
  if ((rc = xppe_get_option("POIMAP", &poimap)) != XPPE_OK) return rc;
  if (intervals < 8 || intervals > 20000 || (double)intervals + 1 > maxstor || poimap != 0) {
    xppe_set_error("use 8 to 20000 intervals, room in MAXSTOR for both endpoints, and no Poincare section", NULL);
    return XPPE_ERR_RANGE;
  }
  values[0] = d->per;
  values[1] = values[2] = 0;
  values[3] = d->per / intervals;
  values[4] = 1;
  if (!(values[3] > 0)) {
    xppe_set_error("the AUTO period is too small to sample", NULL);
    return XPPE_ERR_RANGE;
  }
  for (int i = 0; i < 5; ++i)
    if ((rc = xppe_get_option(settings[i], &old[i])) != XPPE_OK) return rc;
  for (int i = 0; i < NODE; ++i) {
    if (!isfinite(d->u0[i])) {
      xppe_set_error("the AUTO point has non-finite state values", NULL);
      return XPPE_ERR_NUMERIC;
    }
    if ((rc = xppe_get(uvar_names[i], &ics[i])) != XPPE_OK) return rc;
  }
  for (int i = 0; i < NAutoPar; ++i) {
    if (!isfinite(d->par[i])) {
      xppe_set_error("the AUTO point has non-finite parameter values", NULL);
      return XPPE_ERR_NUMERIC;
    }
    if ((rc = xppe_get(upar_names[AutoPar[i]], &parameters[i])) != XPPE_OK) return rc;
  }

  for (int i = 0; i < NAutoPar; ++i)
    if ((rc = xppe_set_number(upar_names[AutoPar[i]], d->par[i])) != XPPE_OK) goto restore;
  for (int i = 0; i < NODE; ++i)
    if ((rc = xppe_set_number(uvar_names[i], d->u0[i])) != XPPE_OK) goto restore;
  for (int i = 0; i < 5; ++i)
    if ((rc = xppe_set_cycle_option(settings[i], values[i])) != XPPE_OK) goto restore;
  if ((rc = xppe_run()) != XPPE_OK) goto restore;
  if (xppe_rows() != intervals + 1 || xppe_halt_flag() || xppe_ic_last() != XPPE_OK) {
    xppe_set_error("the run did not store both endpoints of a full AUTO period", NULL);
    rc = XPPE_ERR_NUMERIC;
    goto restore;
  }
  for (int i = 0; i < NODE; ++i) {
    double end, scale = fmax(1.0, fabs(d->uhi[i] - d->ulo[i]));
    if ((rc = xppe_get(uvar_names[i], &end)) != XPPE_OK) goto restore;
    if (!isfinite(end) || fabs(end - d->u0[i]) > 0.002 * scale) {
      xppe_set_error("the orbit does not close at the AUTO period; check model parameters and integration accuracy", NULL);
      rc = XPPE_ERR_NUMERIC;
      goto restore;
    }
  }

restore: {
    char error[512];
    if (rc != XPPE_OK) snprintf(error, sizeof error, "%s", xppe_error());
    for (int i = 0; i < NODE; ++i) xppe_set_number(uvar_names[i], ics[i]);
    for (int i = 0; i < (rc == XPPE_OK ? 3 : 5); ++i) xppe_set_cycle_option(settings[i], old[i]);
    if (rc != XPPE_OK) {
      for (int i = 0; i < NAutoPar; ++i) xppe_set_number(upar_names[AutoPar[i]], parameters[i]);
      xppe_set_error("%s", error);
    }
    return rc;
  }
}
