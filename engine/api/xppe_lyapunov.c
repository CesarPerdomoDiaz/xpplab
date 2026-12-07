/* Public full-spectrum adapter. Upstream numerics and provenance live in
 * upstream842/lyapunov.c; the existing largest-exponent tools use XPPAUT 8.0. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "xppe.h"
#include "xppe_internal.h"
#include "parserslow.h"
#include "../upstream842/lyapunov.h"

extern int NODE, FIX_VAR, METHOD, NFlags, NMarkov, NWiener, DelayFlag, NKernel, POIMAP;
extern int TORUS, n_network, nsvar, dll_flag, nderived, NFUN;
extern int *my_ode[], *ufun[];
extern double variables[], last_ic[], T0, BOUND;
extern int (*rhs)(double, double *, double *, int);

/* Inspect XPPAUT's compiled equations, including fixed quantities and user
 * functions. Repeated RHS evaluations must be smooth and side-effect free.
 * Literal payload and function argument counts are operands, not opcodes. */
static int smooth_expression(const int *code, int function, int last_variable)
{
  for (const int *pc = code; ; pc++) {
    int word = *pc, type = word / MAXTYPE, index = word % MAXTYPE;
    if (word == ENDEXP || word == ENDFUN) return 1;
    if (word == NUMSYM) { pc += 2; continue; }
    if (type == VARTYPE && index <= last_variable) continue;
    if (type == CONTYPE || (type == USTACKTYPE && function)) continue;
    if (type == UFUNTYPE && !function) { pc++; continue; }
    /* sin through cosh; exp through reciprocal; erf and erfc. */
    if (type == FUN1TYPE && (index <= 8 || (index >= 10 && index <= 15)
                            || index == 21 || index == 22)) continue;
    /* +, -, *, /, atan2, power. Domain regularity is a model assumption. */
    if (type == FUN2TYPE && index <= 5) continue;
    return 0;
  }
}

static void record_spectrum(int row, double elapsed, const double *rates, double div, int map)
{
  xppe_result_put(0, row, elapsed);
  for (int i = 0; i < NODE; i++) xppe_result_put(i + 1, row, rates[i]);
  if (!map) xppe_result_put(NODE + 1, row, div);
}

int xppe_lyapunov_spectrum(double duration, double transient, double interval, double tolerance)
{
  int rc = xppe_require_model();
  xppe_result_start(0, 0, NULL);
  if (rc != XPPE_OK) return rc;
  int map = METHOD == 0;
  if (NODE < 1 || NODE > QR_MAX_STATES || NFlags || NMarkov || NWiener || DelayFlag
      || NKernel || METHOD == 6 || POIMAP || TORUS || n_network || nsvar || dll_flag || nderived) {
    xppe_set_error("full spectrum requires 1 to 32 smooth deterministic states without "
                   "events, delay, filtering, networks, algebraic solves or derived parameters", NULL);
    return XPPE_ERR_STATE;
  }
  for (int i = 0; i < NODE + FIX_VAR + NFUN; i++) {
    int function = i >= NODE + FIX_VAR;
    /* A fixed expression may only read previously computed fixed values.
     * User functions can receive fixed values through explicit arguments. */
    int last_variable = function ? NODE : i < NODE ? NODE + FIX_VAR : i;
    if (!smooth_expression(function ? ufun[i - NODE - FIX_VAR] : my_ode[i], function, last_variable)) {
      xppe_set_error("full spectrum requires smooth deterministic equations and functions", NULL);
      return XPPE_ERR_STATE;
    }
  }
  if (!isfinite(duration) || !(duration > 0) || !isfinite(transient) || transient < 0
      || !isfinite(interval) || !(interval > 0) || !isfinite(tolerance) || !(tolerance > 0 && tolerance < 1)
      || !(BOUND > 0) || !isfinite(T0 + transient + duration)
      || ceil(duration / interval) + ceil(transient / interval) > QR_MAX_INTERVALS
      || (map && (floor(duration) != duration || floor(transient) != transient ||
                  floor(interval) != interval || duration + transient > 1000000))) {
    xppe_set_error("invalid full spectrum settings or work limit exceeded; maps need whole iterations", NULL);
    return XPPE_ERR_RANGE;
  }

  int blocks = xpplab_qr_intervals(duration, interval);
  int stride = (blocks + QR_MAX_ROWS - 1) / QR_MAX_ROWS;
  int rows = (blocks + stride - 1) / stride;
  const char *names[QR_MAX_STATES + 2];
  char labels[QR_MAX_STATES][24];
  names[0] = map ? "iterations" : "elapsed";
  for (int i = 0; i < NODE; i++) {
    snprintf(labels[i], sizeof labels[i], "lambda%d", i + 1);
    names[i + 1] = labels[i];
  }
  names[NODE + 1] = "mean_divergence";
  rc = xppe_result_start(rows, NODE + (map ? 1 : 2), names);
  if (rc != XPPE_OK) return rc;

  /* Interpreting an RHS updates XPPAUT's expression environment. Restore it
   * so continuation of a previously stored trajectory sees its own state. */
  size_t bytes = (size_t)(1 + NODE + FIX_VAR) * sizeof(double);
  double *saved = malloc(bytes);
  if (!saved) {
    xppe_result_start(0, 0, NULL);
    xppe_set_error("out of memory", NULL);
    return XPPE_ERR_RANGE;
  }
  memcpy(saved, variables, bytes);
  const char *failure = NULL;
  xppe_begin_call();
  XPPE_GUARD_BEGIN((free(saved), xppe_result_start(0, 0, NULL)));
  failure = xpplab_qr_measure(rhs, NODE, map, T0, last_ic, BOUND, transient,
                              duration, interval, tolerance, blocks, stride, record_spectrum);
  XPPE_GUARD_END;
  xppe_end_call();
  memcpy(variables, saved, bytes);
  free(saved);
  if (failure) {
    xppe_result_start(0, 0, NULL);
    xppe_set_error("full Lyapunov spectrum: %s", failure);
    return XPPE_ERR_NUMERIC;
  }
  return XPPE_OK;
}
