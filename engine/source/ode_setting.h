#ifndef XPP_ODE_SETTING_H
#define XPP_ODE_SETTING_H

#include <stdbool.h>
#include <stddef.h>

/* Numeric @ declarations edited by the source builder. XPPAUT accepts a
   matching prefix, so DTMIN and DTMAX must come before DT when checking
   whether another spelling could override an edit. */
typedef enum {
  XPP_SETTING_NONE, XPP_STEP_MIN, XPP_STEP_MAX, XPP_STEP, XPP_START,
  XPP_DURATION, XPP_TRANSIENT, XPP_BOUND, XPP_REL_TOL, XPP_ABS_TOL, XPP_OUTPUT
} XppOdeSetting;

static inline XppOdeSetting xpp_ode_setting(const char *text, size_t length, bool allow_suffix) {
  static const struct { const char *name; XppOdeSetting setting; } names[] = {
    {"dtmin", XPP_STEP_MIN}, {"dtmax", XPP_STEP_MAX}, {"dt", XPP_STEP},
    {"t0", XPP_START}, {"total", XPP_DURATION}, {"trans", XPP_TRANSIENT},
    {"bound", XPP_BOUND}, {"toler", XPP_REL_TOL}, {"tol", XPP_REL_TOL},
    {"atoler", XPP_ABS_TOL}, {"atol", XPP_ABS_TOL},
    {"nout", XPP_OUTPUT}, {"njmp", XPP_OUTPUT}
  };
  for (size_t i = 0; i < sizeof names / sizeof *names; ++i) {
    size_t j = 0;
    while (j < length && names[i].name[j]) {
      char c = text[j];
      if (c >= 'A' && c <= 'Z') c += 'a' - 'A';
      if (c != names[i].name[j]) break;
      ++j;
    }
    if (!names[i].name[j] && (allow_suffix || j == length)) return names[i].setting;
  }
  return XPP_SETTING_NONE;
}

#endif
