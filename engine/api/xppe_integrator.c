/* Applicability checks for XPPAUT methods with structural assumptions. */
#include "xppe.h"
#include "xppe_internal.h"

#include <math.h>
#include <string.h>

#include "extra.h"
#include "flags.h"
#include "xpplim.h"
#include "my_rhs.h"
#include "parserslow.h"

extern int NODE, FIX_VAR, METHOD, NFlags, TORUS, DelayFlag, NKernel, NMarkov;
extern int NWiener, nsvar, naeqn, n_network, NFUN;
extern int *my_ode[], *ufun[], narg_fun[];
extern int (*rhs)();
extern char uvar_names[][12];

/* Inspect the dependencies of an XPPAUT expression. Its RPN stores
   time at index zero and the consecutive (position, velocity) pairs at
   (1,2), (3,4), ... . Fixed variables must already have been evaluated.
   Reject indirect operations whose dependencies cannot be established.
   Checking the splitting cannot prove that a force has a potential. */
typedef enum { POSITION_FORCE, LOCAL_LINEARIZATION } ExpressionUse;

static int supported(const int *pc, int last, int nargs, int depth, int *budget,
                     ExpressionUse use) {
  if (!pc || depth > 16) return 0;
  while (--*budget > 0) {
    int word = *pc++, type = word / MAXTYPE, index = word % MAXTYPE;
    if (word == ENDEXP) return nargs < 0;
    if (word == ENDFUN) return nargs >= 0 && *pc == nargs && pc[1] == ENDEXP;
    if (word == NUMSYM) {
      pc += 2;
      continue;
    }
    if (type == VARTYPE) {
      if (index < 1 || index > last) return 0;
      if (index <= NODE) {
        if (use == POSITION_FORCE && index % 2 == 0) return 0;
      } else if (!supported(my_ode[index - 1], index - 1, -1, depth + 1, budget, use)) {
        return 0;
      }
    } else if (type == UFUNTYPE) {
      int count = *pc++;
      if (index >= NFUN || count < 0 || count != narg_fun[index] ||
          !supported(ufun[index], last, count, depth + 1, budget, use)) return 0;
    } else if (type == CONTYPE || (type == USTACKTYPE && index < nargs)) {
      continue;
    } else if (type == FUN1TYPE && (index <= 18 || (index >= 20 && index <= 22) || index == 25)) {
      /* For stability checks also exclude switches, abs, sign and floor.
         A central difference at a kink could otherwise look converged. */
      if (use == LOCAL_LINEARIZATION &&
          (index == 9 || (index >= 15 && index <= 20))) return 0;
      continue;
    } else if (type == FUN2TYPE && (index <= 16 || (index >= 18 && index <= 21))) {
      /* max, min, mod, comparisons and nonconstant Bessel orders need
         more information than a local linearization can supply. */
      if (use == LOCAL_LINEARIZATION && index > 5) return 0;
      continue;
    } else {
      return 0;
    }
  }
  return 0;
}

/* The vector field is unchanged by a stop-only rule. Check its condition
   at the supplied point and two neighbouring scales along each coordinate.
   set_fix_rhs updates the fixed variables used by the condition, without
   advancing a trajectory, triggering an event or changing a parameter.
   This empirical check describes the local flow, never a post-event state. */
static int clear_of_stops(const double *x) {
  double z[XPPE_EQ_CHECK_MAX], reference[MAXFLAG];
  int clear = 1;
  memcpy(z, x, sizeof(double) * (size_t)NODE);
  set_fix_rhs(0., z);
  for (int i = 0; i < NFlags; ++i) {
    double v = evaluate(xpplab_stop_condition(i));
    if (!isfinite(v) || fabs(v) <= 1e-10) return 0;
    reference[i] = v;
  }
  for (int j = 0; j < NODE && clear; ++j) {
    double h = 5e-5 * fmax(1., fabs(x[j]));
    for (int k = -2; k <= 2 && clear; ++k) {
      if (!k) continue;
      z[j] = x[j] + k*h;
      if (!isfinite(z[j])) { clear = 0; break; }
      set_fix_rhs(0., z);
      for (int i = 0; i < NFlags; ++i) {
        double v = evaluate(xpplab_stop_condition(i));
        if (!isfinite(v) || fabs(v) <= 1e-10 || (v < 0.) != (reference[i] < 0.)) {
          clear = 0;
          break;
        }
      }
    }
    z[j] = x[j];
  }
  set_fix_rhs(0., z);
  return clear;
}

/* Restrict extra probes to explicit autonomous deterministic equations.
   XPPAUT evaluates fixed expressions even if no state reads their values.
   Inspect those as well to avoid changing random streams during a check. */
int xppe_static_dynamics(const double *x) {
  /* @ delay can reserve history even for a memoryless system. Look for
     an actual history dependency in the expressions: supported() rejects
     DELSYM, shifts, indirect lookups and unknown instructions. No history
     initialization or integration takes place in these extra probes. */
  if (NODE < 1 || NODE > XPPE_EQ_CHECK_MAX || rhs != my_rhs || TORUS || NKernel ||
      NMarkov || NWiener || nsvar || naeqn || n_network || xpp_has_external_rhs())
    return 0;
  int budget = 65536;
  for (int j = 0; j < NODE + FIX_VAR; ++j) {
    int last = j < NODE ? NODE + FIX_VAR : j;
    if (!supported(my_ode[j], last, -1, 0, &budget, LOCAL_LINEARIZATION)) return 0;
  }
  if (!NFlags) return 1;
  if (NFlags < 0 || NFlags > MAXFLAG) return 0;
  for (int i = 0; i < NFlags; ++i)
    if (!supported(xpplab_stop_condition(i), NODE + FIX_VAR, -1, 0, &budget,
                   LOCAL_LINEARIZATION)) return 0;
  int clear;
  XPPE_GUARD_BEGIN((void)0);
  clear = clear_of_stops(x);
  XPPE_GUARD_END;
  return clear;
}

int xppe_require_integrator(void) {
  int rc = xppe_require_model();
  if (rc != XPPE_OK || METHOD != 14) return rc;  /* SYMPLECT in numerics.c */
  if (NODE < 2 || NODE % 2 || rhs != my_rhs || NFlags || TORUS || DelayFlag ||
      NKernel || NMarkov || NWiener || nsvar || naeqn || n_network || xpp_has_external_rhs()) {
    xppe_set_error("ymp requires an even number of deterministic position/velocity states "
                   "without events, folding, delays or external dynamics. Use rungekutta instead.", NULL);
    return XPPE_ERR_RANGE;
  }
  int budget = 65536;
  for (int j = 0; j < NODE; j += 2) {
    /* one_step_symp updates the position directly, ignoring its supplied RHS. */
    const int *code = my_ode[j];
    if (!code || code[0] != COM(VARTYPE, j + 2) || code[1] != ENDEXP) {
      xppe_set_error("ymp ignores the supplied position derivative. Write %s' as the "
                     "next velocity variable alone, in q'=v, v'=F(q) pairs, or use rungekutta.",
                     uvar_names[j]);
      return XPPE_ERR_RANGE;
    }
    if (!supported(my_ode[j + 1], NODE + FIX_VAR, -1, 0, &budget, POSITION_FORCE)) {
      xppe_set_error("ymp requires a position-only force. Could not verify %s' as a "
                     "function of positions and constants. Use rungekutta instead.",
                     uvar_names[j + 1]);
      return XPPE_ERR_RANGE;
    }
  }
  return XPPE_OK;
}
