/* Numeric contract shared by the engine API and the pending desktop form.
   Callers pass a canonical uppercase option name. Keep AUTO's conventions
   for signed steps, DS=0, DSMIN=0 and disabling regular labels with NPR=0. */
#ifndef XPPE_AUTO_RULES_H
#define XPPE_AUTO_RULES_H

#include <limits.h>
#include <math.h>
#include <string.h>

static inline const char *xppe_auto_setting_issue(const char *key, double v, int count) {
  if (!isfinite(v)) return "must be finite";
  if (count && (v < INT_MIN || v > INT_MAX || trunc(v) != v))
    return "must be an integer in the C int range";
  /* autlib1.c supplies collocation weights only for these orders. */
  if (!strcmp(key, "NCOL") && (v < 2 || v > 7)) return "must be between 2 and 7";
  /* AUTO applies abs() to MXBF. Negative values select one direction. */
  if (!strcmp(key, "MXBF") && v == INT_MIN) return "must have a representable magnitude";
  if (!strcmp(key, "NPR") && v < 0) return "must be zero or positive";
  if ((!strcmp(key, "NTST") || !strcmp(key, "NMAX") || !strcmp(key, "ITMX") ||
       !strcmp(key, "ITNW") || !strcmp(key, "EPSL") || !strcmp(key, "EPSU") ||
       !strcmp(key, "EPSS")) && v <= 0)
    return "must be positive";
  if (!strcmp(key, "DSMAX") && v == 0) return "must be nonzero";
  return NULL;
}
#endif
