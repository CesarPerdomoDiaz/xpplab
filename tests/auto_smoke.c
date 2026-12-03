/*
 * Headless AUTO through the engine API: continue the equilibria of a model
 * in one parameter, then continue periodic orbits from the first Hopf point.
 * Usage: auto_smoke model.ode parameter [set|-] [diagram [spectra [--doubling cycle]]]
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "xppe.h"

static void print_special(int from) {
  int i, n = xppe_auto_count();
  xppe_auto_point_info p;
  for (i = from; i < n; i++) {
    xppe_auto_point(i, &p);
    if (p.label != 0)
      printf("  lab=%-3d %-2s br=%-3d pt=%-4d %s=%-10.6g norm=%-10.6g %s%s\n",
             p.label, p.type_name, p.branch, p.point,
             xppe_auto_parameter_name(p.par1_slot), p.par1, p.norm,
             p.stable ? "stable" : "unstable",
             p.periodic ? " periodic" : "");
  }
}

static int first_label_of_type(const char *type) {
  int i, n = xppe_auto_count();
  xppe_auto_point_info p;
  for (i = 0; i < n; i++) {
    xppe_auto_point(i, &p);
    if (p.label && strcmp(p.type_name, type) == 0) return p.label;
  }
  return 0;
}

/* Import the last labelled orbit on the doubled branch through XPPAUT, so
   the probe can distinguish a new cycle from two trips round its parent. */
static int save_doubled_cycle(const char *path, int variables) {
  int pd = first_label_of_type("PD");
  int before = xppe_auto_count();
  xppe_auto_point_info last;
  if (!pd || xppe_auto_grab(pd) != XPPE_OK || xppe_auto_run("d") != XPPE_OK ||
      xppe_auto_count() <= before ||
      xppe_auto_point(xppe_auto_count() - 1, &last) != XPPE_OK ||
      !last.periodic || strcmp(last.type_name, "EP") != 0 ||
      xppe_auto_orbit(last.label) != XPPE_OK) {
    fprintf(stderr, "Could not continue and import the doubled cycle: %s\n", xppe_error());
    return 0;
  }
  int rows = xppe_rows(), columns = variables + 1;
  if (rows < 3) return 0;
  double *data = calloc((size_t)rows, columns * sizeof(*data));
  if (!data) return 0;
  for (int col = 0; col < columns; ++col) {
    if (xppe_column(col, data + (size_t)col * rows, rows) != rows) {
      free(data);
      return 0;
    }
  }
  FILE *fp = fopen(path, "w");
  if (!fp) { free(data); return 0; }
  fprintf(fp, "# source %d branch %d label %d parameter %.17g period %.17g\n",
          pd, last.branch, last.label, last.par1, last.period);
  for (int row = 0; row < rows; ++row) {
    for (int col = 0; col < columns; ++col)
      fprintf(fp, col ? " %.17g" : "%.17g", data[(size_t)col * rows + row]);
    fputc('\n', fp);
  }
  free(data);
  return fclose(fp) == 0;
}

int main(int argc, char **argv) {
  double x[64], re[64], im[64];
  int i, n, rc, hb, before;

  if (argc < 3 || (argc > 6 && (argc != 8 || strcmp(argv[6], "--doubling") != 0))) {
    fprintf(stderr, "usage: auto_smoke model.ode parameter [set] [diagram [spectra [--doubling cycle]]]\n");
    return 2;
  }
  if ((rc = xppe_load(argv[1], 0, NULL)) != XPPE_OK) {
    printf("load failed: %s\n%s", xppe_error(), xppe_log());
    return 1;
  }
  xppe_auto_set_workdir(".");
  if (argc > 3 && strcmp(argv[3], "-") != 0 &&
      xppe_apply_set(argv[3]) != XPPE_OK) {
    printf("set %s: %s\n", argv[3], xppe_error());
    return 1;
  }

  /* Start AUTO from an equilibrium, as one would in XPPAUT. */
  n = xppe_count(XPPE_VARIABLES);
  if (n < 1 || n > (int)(sizeof(x) / sizeof(*x))) {
    fprintf(stderr, "The AUTO smoke probe supports 1 to 64 model variables.\n");
    return 1;
  }
  for (i = 0; i < n; i++) xppe_get(xppe_name(XPPE_VARIABLES, i), &x[i]);
  if (xppe_equilibrium(x, re, im) == XPPE_OK)
    for (i = 0; i < n; i++) xppe_set_number(xppe_name(XPPE_VARIABLES, i), x[i]);

  if ((rc = xppe_auto_parameters(argv[2], NULL)) != XPPE_OK) {
    printf("parameter: %s\n", xppe_error());
    return 1;
  }
  rc = xppe_auto_run("s");
  printf("steady states: rc=%d points=%d %s\n", rc, xppe_auto_count(),
         xppe_error());
  if (rc != XPPE_OK) {
    printf("%s", xppe_log());
    return 1;
  }
  print_special(0);

  hb = first_label_of_type("HB");
  if (hb) {
    before = xppe_auto_count();
    xppe_auto_grab(hb);
    rc = xppe_auto_run("p");
    printf("periodic orbits from HB (label %d): rc=%d new points=%d %s\n", hb,
           rc, xppe_auto_count() - before, xppe_error());
    print_special(before);
  } else {
    printf("no Hopf point found\n");
  }

  if (argc == 8 && !save_doubled_cycle(argv[7], n)) return 1;
  if (argc > 4) {
    FILE *f = fopen(argv[4], "w");
    /* The optional probe file records spectra without changing the golden diagram. */
    FILE *spectra = argc > 5 ? fopen(argv[5], "w") : NULL;
    if (!f || (argc > 5 && !spectra)) return 1;
    xppe_auto_point_info p;
    n = xppe_auto_count();
    for (i = 0; i < n; i++) {
      double umax[64], umin[64];
      xppe_auto_point(i, &p);
      xppe_auto_point_data(i, XPPE_AUTO_UMAX, umax, 64);
      xppe_auto_point_data(i, XPPE_AUTO_UMIN, umin, 64);
      if (spectra) {
        int ne = xppe_auto_point_data(i, XPPE_AUTO_EIG_RE, re, 64);
        if (ne < 1 || xppe_auto_point_data(i, XPPE_AUTO_EIG_IM, im, 64) != ne) return 1;
        fprintf(spectra, "%d %d", p.branch, p.point);
        for (int j = 0; j < ne; ++j) fprintf(spectra, " %.17g %.17g", re[j], im[j]);
        fputc('\n', spectra);
      }
      fprintf(f, "%d %d %d %d %.10g %.10g %.10g %.10g %.10g\n", p.branch,
              p.point, p.type, p.label, p.par1, p.norm, umax[0], umin[0],
              p.period);
    }
    fclose(f);
    if (spectra) fclose(spectra);
  }
  return 0;
}
