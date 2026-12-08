/* Exercise the public C API in a fresh, directly linked process for each model. */
#include "xppe.h"
#include <stdio.h>
#include <string.h>

/* The driver sends generated UTF-8 paths over stdin. Narrow Windows argv
   would translate their bytes using the process code page. */
static int read_path(char *path, int size) {
  char *end;
  if (!fgets(path, size, stdin) || !(end = strchr(path, '\n'))) return 0;
  *end = '\0';
  return path[0] != '\0';
}

static int check_set(const char *model) {
  char setname[256];
  const char *options[] = {"-setfile", setname};
  const char *names[] = {"A", "OMEGA", "BOUND"};
  const double expected[] = {0.1785, 8.3, 1e7};
  int i;
  if (!read_path(setname, sizeof setname) || xppe_load(model, 2, options) != 0)
    return 0;
  for (i = 0; i < 3; i++) {
    double value;
    if (xppe_get(names[i], &value) != 0 || value != expected[i]) {
      fprintf(stderr, "setting %s differs from the saved model\n", names[i]);
      return 0;
    }
  }
  return 1;
}

static int check_table(const char *model) {
  double x[17];
  int i;
  if (xppe_load(model, 0, NULL) != 0 || xppe_run() != 0 ||
      xppe_rows() != 17 || xppe_column(1, x, 17) != 17) return 0;
  for (i = 0; i < 17; i++) {
    double t = i / 8.0;
    if (x[i] != t + t * t) {
      fprintf(stderr, "table-driven trajectory mismatch at t=%.17g\n", t);
      return 0;
    }
  }
  return 1;
}

static int check_diagram(const char *model) {
  char path[4096];
  xppe_auto_point_info saved[16], loaded;
  int i, n;
  if (!read_path(path, sizeof path) || xppe_load(model, 0, NULL) != XPPE_OK ||
      xppe_auto_set_workdir(".") != XPPE_OK || xppe_auto_parameters("a", NULL) != XPPE_OK ||
      xppe_auto_set("nmax", 12) != XPPE_OK || xppe_auto_run("s") != XPPE_OK)
    return 0;
  n = xppe_auto_count();
  if (n < 2 || n > 16) return 0;
  for (i = 0; i < n; ++i)
    if (xppe_auto_point(i, &saved[i]) != XPPE_OK) return 0;
  if (xppe_auto_save(path) != XPPE_OK || xppe_auto_reset() != XPPE_OK ||
      xppe_auto_count() != 0 || xppe_auto_load(path) != XPPE_OK || xppe_auto_count() != n)
    return 0;
  for (i = 0; i < n; ++i)
    if (xppe_auto_point(i, &loaded) != XPPE_OK || saved[i].par1 != loaded.par1 ||
        saved[i].norm != loaded.norm || saved[i].label != loaded.label ||
        saved[i].point != loaded.point || saved[i].branch != loaded.branch)
      return 0;
  return 1;
}

int main(int argc, char **argv) {
  char model[4096];
  int ok;
  if (argc != 2 || !read_path(model, sizeof model)) return 2;
  if (strcmp(argv[1], "set") == 0) ok = check_set(model);
  else if (strcmp(argv[1], "table") == 0) ok = check_table(model);
  else if (strcmp(argv[1], "diagram") == 0) ok = check_diagram(model);
  else return 2;
  if (!ok) fprintf(stderr, "%s check failed: %s\n", argv[1], xppe_error());
  return ok ? 0 : 1;
}
