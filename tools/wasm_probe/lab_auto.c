/* Keep the public C struct layout on the engine side of the worker boundary. */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "xppe.h"

const char *lab_auto_point(int index) {
  static char buffer[256];
  xppe_auto_point_info p;
  if (xppe_auto_point(index, &p) != XPPE_OK) return NULL;
  /* For a Hopf point, AUTO stores the period from the critical linear pair. */
  int linear_period = strcmp(p.type_name, "HB") == 0 && isfinite(p.period) && p.period > 0;
  int written = snprintf(buffer, sizeof buffer,
                         "{\"branch\":%d,\"point\":%d,\"type\":\"%s\",\"label\":%d,"
                         "\"stable\":%d,\"periodic\":%d,\"parameter\":%.17g,"
                         "\"period\":%.17g}", p.branch, p.point, p.type_name, p.label,
                         p.stable, p.periodic, p.par1, (p.periodic || linear_period) ? p.period : 0.0);
  return written >= 0 && (size_t)written < sizeof buffer ? buffer : NULL;
}
