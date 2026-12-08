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

int main(int argc, char **argv) {
  char model[4096];
  int ok;
  if (argc != 2 || !read_path(model, sizeof model)) return 2;
  if (strcmp(argv[1], "set") == 0) ok = check_set(model);
  else if (strcmp(argv[1], "table") == 0) ok = check_table(model);
  else return 2;
  if (!ok) fprintf(stderr, "%s check failed: %s\n", argv[1], xppe_error());
  return ok ? 0 : 1;
}
