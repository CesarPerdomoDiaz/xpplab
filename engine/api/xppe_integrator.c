/* Applicability checks for XPPAUT methods with structural assumptions. */
#include "xppe.h"
#include "xppe_internal.h"

#include "extra.h"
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

/* Restrict extra probes to explicit autonomous deterministic equations.
   XPPAUT evaluates fixed expressions even if no state reads their values.
   Inspect those as well to avoid changing random streams during a check. */
int xppe_static_dynamics(void) {
  /* @ delay can reserve history even for a memoryless system. Look for
     an actual history dependency in the expressions: supported() rejects
     DELSYM, shifts, indirect lookups and unknown instructions. No history
     initialization or integration takes place in these extra probes. */
  if (NODE < 1 || rhs != my_rhs || NFlags || TORUS || NKernel ||
      NMarkov || NWiener || nsvar || naeqn || n_network || xpp_has_external_rhs())
    return 0;
  int budget = 65536;
  for (int j = 0; j < NODE + FIX_VAR; ++j) {
    int last = j < NODE ? NODE + FIX_VAR : j;
    if (!supported(my_ode[j], last, -1, 0, &budget, LOCAL_LINEARIZATION)) return 0;
  }
  return 1;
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
