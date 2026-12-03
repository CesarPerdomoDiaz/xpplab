/* Keep the public C struct layout on the engine side of the worker boundary. */
#include <stdio.h>
#include "xppe.h"

const char *lab_auto_point(int index) {
  static char buffer[256];
  xppe_auto_point_info p;
  if (xppe_auto_point(index, &p) != XPPE_OK) return NULL;
  int written = snprintf(buffer, sizeof buffer,
                         "{\"branch\":%d,\"point\":%d,\"type\":\"%s\",\"label\":%d,"
                         "\"stable\":%d,\"periodic\":%d,\"parameter\":%.17g,"
                         "\"period\":%.17g}", p.branch, p.point, p.type_name, p.label,
                         p.stable, p.periodic, p.par1, p.periodic ? p.period : 0.0);
  return written >= 0 && (size_t)written < sizeof buffer ? buffer : NULL;
}
