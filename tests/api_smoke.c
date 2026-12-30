/*
 * Smoke test for the engine API: load a model, inspect it, integrate,
 * change a parameter, find an equilibrium, and recover from a bad file.
 * Usage: api_smoke <model.ode> [bad-model.ode]
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "xppe.h"

static int failures;

#define CHECK(cond, ...)                         \
  do {                                           \
    if (!(cond)) {                               \
      failures++;                                \
      printf("FAIL %s:%d: ", __FILE__, __LINE__); \
      printf(__VA_ARGS__);                       \
      printf("\n");                              \
    }                                            \
  } while (0)

/* Linearised at the equilibrium x (eigenvalues re, im from Sing pts), the
   Jacobian's eigenvalues agree with XPPAUT's, whose Jacobian is coarser;
   the input parameter keeps its value. */
static void check_linearize(int n, const double *x, const double *re,
                            const double *im) {
  static double A[64 * 64], Ae[64 * 64], B[64], Be[64], lre[64], lim[64];
  const char *in[1];
  double before = 0, after = 0;
  int i, j, rc;
  double evidence[XPPE_EQ_EVIDENCE];
  CHECK(xppe_equilibrium_check(x, re, im, lre, lim, evidence, XPPE_EQ_EVIDENCE-1) ==
        XPPE_ERR_RANGE, "rejected short evidence buffer");
  rc = xppe_equilibrium_check(x, re, im, lre, lim, evidence, XPPE_EQ_EVIDENCE);
  CHECK(rc == XPPE_OK && isfinite(evidence[XPPE_EQ_FLAGS]), "equilibrium evidence unavailable");
  if (rc == XPPE_OK && isfinite(evidence[XPPE_EQ_FLAGS])) {
    int flags = (int)evidence[XPPE_EQ_FLAGS];
    if (flags & ~XPPE_EQ_CLUSTER)
      CHECK(isnan(evidence[XPPE_EQ_STABLE]) && isnan(evidence[XPPE_EQ_UNSTABLE]),
            "unresolved stability reported a count");
    else
      CHECK(evidence[XPPE_EQ_STABLE] + evidence[XPPE_EQ_UNSTABLE] == n &&
            evidence[XPPE_EQ_MARGIN] > evidence[XPPE_EQ_BAND],
            "reported stability without a separated spectrum");
  }
  if (xppe_count(XPPE_PARAMETERS) < 1) return;
  in[0] = xppe_name(XPPE_PARAMETERS, 0);
  xppe_get(in[0], &before);
  double values[] = {before, before};
  double flags[2], counts[2];
  rc = xppe_checked_equilibrium_sweep(in[0], values, 2, x);
  int offset = n + 3;
  CHECK(rc == XPPE_OK && xppe_result_count() == offset + XPPE_EQ_POINT + n &&
        xppe_result_rows() == 2, "checked equilibrium range: %d %s", rc, xppe_error());
  CHECK(!strcmp(xppe_result_name(offset + XPPE_EQ_FLAGS), "eq_flags") &&
        !strcmp(xppe_result_name(offset + XPPE_EQ_UNSTABLE), "eq_unstable") &&
        !strncmp(xppe_result_name(offset + XPPE_EQ_POINT), "checked_", 8),
        "checked range column names");
  if (xppe_result_column(offset + XPPE_EQ_FLAGS, flags, 2) == 2 &&
      xppe_result_column(offset + XPPE_EQ_UNSTABLE, counts, 2) == 2)
    for (j = 0; j < 2; ++j)
      CHECK((!isfinite(flags[j]) || ((int)flags[j] & ~XPPE_EQ_CLUSTER)) ?
                isnan(counts[j]) : isfinite(counts[j]),
            "checked range stability flags in row %d", j);
  else
    CHECK(0, "could not read checked range counts");
  xppe_get(in[0], &after);
  CHECK(before == after, "checked range changed %s", in[0]);
  rc = xppe_linearize(x, 1, in, 0.0, A, B, Ae, Be);
  CHECK(rc == XPPE_OK, "linearize: %d %s", rc, xppe_error());
  xppe_get(in[0], &after);
  CHECK(before == after, "linearize changed %s: %.17g -> %.17g", in[0], before, after);
  rc = xppe_eigenvalues(n, A, lre, lim);
  CHECK(rc == XPPE_OK, "eigenvalues: %d %s", rc, xppe_error());
  for (i = 0; i < n; i++) {
    double best = 1e300;
    for (j = 0; j < n; j++) {
      double d = hypot(lre[j] - re[i], lim[j] - im[i]);
      if (d < best) best = d;
    }
    CHECK(best < 1e-3 * (1 + hypot(re[i], im[i])),
          "eigenvalue %g%+gi of the equilibrium is %g from A's", re[i], im[i], best);
  }
  CHECK(xppe_linearize(x, 1, (const char *const[]){"no_such_par"}, 0.0, A, B,
                       NULL, NULL) == XPPE_ERR_NAME, "unknown input refused");
  printf("linearized at the equilibrium with input %s: d/d%s =", in[0], in[0]);
  for (i = 0; i < n; i++) printf(" %.6g", B[i]);
  printf("\n");
}

/* Known answers: x'' + 0.5 x' + 4 x = u, and a pair the input cannot reach. */
static void check_control_known(void) {
  const double A[4] = {0, 1, -4, -0.5}, B[2] = {0, 1};
  const double A2[4] = {-1, 0, 0, -2}, B2[2] = {1, 0};
  double re[2], im[2], C[4], sv[2];
  int rank;
  const double invalid[4] = {0, 1, NAN, -0.5};
  re[0] = 17;
  im[1] = -23;
  CHECK(xppe_eigenvalues(2, invalid, re, im) == XPPE_ERR_NUMERIC &&
        re[0] == 17 && im[1] == -23, "failed spectrum copied to output");
  CHECK(xppe_eigenvalues(2, A, re, im) == XPPE_OK, "eigenvalues");
  CHECK(fabs(re[0] + 0.25) < 1e-9 && fabs(re[1] + 0.25) < 1e-9 &&
            fabs(fabs(im[0]) - sqrt(3.9375)) < 1e-9 && im[0] == -im[1],
        "eigenvalues %g%+gi %g%+gi", re[0], im[0], re[1], im[1]);
  rank = xppe_controllability(2, 1, A, B, 0.0, C, sv);
  CHECK(rank == 2, "controllable rank %d", rank);
  CHECK(C[0] == 0 && C[1] == 1 && C[2] == 1 && C[3] == -0.5,
        "controllability matrix %g %g; %g %g", C[0], C[1], C[2], C[3]);
  CHECK(fabs(sv[0] * sv[1] - 1) < 1e-12 && sv[0] >= sv[1],
        "singular values %g %g (their product is |det C| = 1)", sv[0], sv[1]);
  rank = xppe_controllability(2, 1, A2, B2, 0.0, C, sv);
  CHECK(rank == 1 && sv[1] == 0, "uncontrollable rank %d, sv %g %g", rank,
        sv[0], sv[1]);
  CHECK(xppe_controllability(2, 0, A, NULL, 0.0, NULL, NULL) == 0, "no inputs");
  printf("control known answers checked\n");
}

/* Pole placement with known answers: x'' + 0.5 x' + 4 x = u to the poles
   -2 +- i needs s^2 + 4s + 5, so K = [5 - 4, 4 - 0.5] = [1, 3.5]; with
   B = I any poles can be placed; an uncontrollable pair is refused. */
static void check_place_poles(void) {
  const double A[4] = {0, 1, -4, -0.5}, B[2] = {0, 1}, I2[4] = {1, 0, 0, 1};
  const double A2[4] = {-1, 0, 0, -2}, B2[2] = {1, 0};
  const double re[2] = {-2, -2}, im[2] = {1, -1}, re2[2] = {-3, -3}, im2[2] = {0, 0};
  const double bad_im[2] = {1, 1};
  double K[4], acl[4], er[2], ei[2];
  int i;
  CHECK(xppe_place_poles(2, 1, A, B, re, im, K) == XPPE_OK, "place: %s", xppe_error());
  CHECK(fabs(K[0] - 1) < 1e-12 && fabs(K[1] - 3.5) < 1e-12, "K = %g %g", K[0], K[1]);
  /* a repeated pole with one input (Ackermann) and with two (B = I) */
  CHECK(xppe_place_poles(2, 1, A, B, re2, im2, K) == XPPE_OK, "repeated: %s", xppe_error());
  CHECK(fabs(K[0] - 5) < 1e-12 && fabs(K[1] - 5.5) < 1e-12, "K = %g %g", K[0], K[1]);
  CHECK(xppe_place_poles(2, 2, A, I2, re2, im2, K) == XPPE_OK, "B = I: %s", xppe_error());
  for (i = 0; i < 4; i++) acl[i] = A[i] - K[i];
  CHECK(xppe_eigenvalues(2, acl, er, ei) == XPPE_OK && fabs(er[0] + 3) < 1e-9 &&
            fabs(er[1] + 3) < 1e-9 && fabs(ei[0]) < 1e-9,
        "B = I closed loop %g%+gi %g%+gi", er[0], ei[0], er[1], ei[1]);
  CHECK(xppe_place_poles(2, 1, A2, B2, re, im, K) == XPPE_ERR_NUMERIC &&
            strstr(xppe_error(), "not controllable"),
        "uncontrollable: %s", xppe_error());
  CHECK(xppe_place_poles(2, 1, A, B, re, bad_im, K) == XPPE_ERR_RANGE &&
            strstr(xppe_error(), "conjugate"),
        "unpaired: %s", xppe_error());
  {
    static const char src[] = "par a=1, u=0\nx'=-a*x+u\ndone\n";
    const char *inputs[1] = {"u"}, *states[1] = {"X"};
    const double u0[1] = {0.5}, x[1] = {0.25}, k[1] = {2};
    char out[256];
    int n = xppe_closed_loop(src, 1, inputs, u0, 1, states, x, k, NULL, 0);
    CHECK(n > 0 && xppe_closed_loop(src, 1, inputs, u0, 1, states, x, k, out,
                                    sizeof out) == n &&
              strcmp(out, "# feedback u = u0 - K (x - x*), from place_poles\n"
                          "u=0.5-(2)*(X-(0.25))\npar a=1\nx'=-a*x+u\ndone\n") == 0,
          "closed loop text:\n%s", out);
    CHECK(xppe_closed_loop(src, 1, states, u0, 1, states, x, k, out, sizeof out) ==
              XPPE_ERR_NAME,
          "an input not on a parameter line");
  }
  printf("pole placement checked\n");
}

/* Root locus over a gain: x'' + 2x' + 0.1x = u with u = -g x has the
   poles -1 +- sqrt(0.9 - g), real until g = 0.9, then a pair at re -1. */
static void check_gain_locus(void) {
  const double A[4] = {0, 1, -0.1, -2}, B[2] = {0, 1}, K[2] = {1, 0};
  double g[4], re[8], im[8];
  int s;
  CHECK(xppe_gain_locus(2, 1, A, B, K, 0, 3, 4, g, re, im) == XPPE_OK, "locus: %s",
        xppe_error());
  CHECK(g[0] == 0 && g[1] == 1 && g[2] == 2 && g[3] == 3, "gains %g %g %g %g", g[0],
        g[1], g[2], g[3]);
  CHECK(fabs(re[0] + re[1] + 2) < 1e-12 && fabs(re[0] * re[1] - 0.1) < 1e-12,
        "open loop %g %g", re[0], re[1]);
  for (s = 1; s < 4; s++)
    CHECK(fabs(re[2 * s] + 1) < 1e-9 && fabs(re[2 * s + 1] + 1) < 1e-9 &&
              fabs(fabs(im[2 * s]) - sqrt(s - 0.9)) < 1e-9 && im[2 * s] == -im[2 * s + 1],
          "g = %d: %g%+gi %g%+gi", s, re[2 * s], im[2 * s], re[2 * s + 1], im[2 * s + 1]);
  /* matched: each column keeps the sign of its imaginary part */
  CHECK(im[2] * im[4] > 0 && im[4] * im[6] > 0, "branches swap: %g %g %g", im[2], im[4],
        im[6]);
  printf("gain locus checked\n");
}

/* LQR with known answers: the double integrator with Q = I, R = 1 has
   K = [1, sqrt 3]; the map x+ = 2x + u with Q = R = 1 has P = 2 + sqrt 5 and
   K the golden ratio. */
static void check_lqr(void) {
  const double A[4] = {0, 1, 0, 0}, B[2] = {0, 1}, I2[4] = {1, 0, 0, 1}, one = 1;
  const double a = 2, b = 1, zero = 0;
  double K[2], P[4];
  CHECK(xppe_lqr(2, 1, A, B, I2, &one, 0, K, P) == XPPE_OK, "lqr: %s", xppe_error());
  CHECK(fabs(K[0] - 1) < 1e-10 && fabs(K[1] - sqrt(3.0)) < 1e-10, "K = %g %g", K[0],
        K[1]);
  CHECK(fabs(P[0] - sqrt(3.0)) < 1e-10 && fabs(P[1] - 1) < 1e-10 && P[1] == P[2],
        "P = %g %g; %g %g", P[0], P[1], P[2], P[3]);
  CHECK(xppe_lqr(1, 1, &a, &b, &one, &one, 1, K, P) == XPPE_OK, "dlqr: %s",
        xppe_error());
  CHECK(fabs(P[0] - (2 + sqrt(5.0))) < 1e-12 && fabs(K[0] - (1 + sqrt(5.0)) / 2) < 1e-12,
        "map P = %.17g K = %.17g", P[0], K[0]);
  CHECK(xppe_lqr(1, 1, &a, &b, &one, &zero, 0, K, NULL) == XPPE_ERR_RANGE,
        "R = 0 refused");
  printf("lqr checked\n");
}

static void check_source_removal(void) {
  const char source[] = "par k=-2\nx'=k*x\naux y=k^2\ndone\n";
  const char expected[] = "x'=(-2)*x\naux y=(-2)^2\ndone\n";
  XppeModelSource *first = NULL, *second = NULL;
  size_t size;
  CHECK(xppe_model_parse(source, sizeof source - 1, &first) == XPPE_OK, "parse first draft");
  CHECK(xppe_model_parse(source, sizeof source - 1, &second) == XPPE_OK, "parse second draft");
  if (first && second) {
    CHECK(xppe_model_remove(first, 0, XPPE_SOURCE_PARAMETER, "K") == XPPE_ERR_STATE,
          "refuse referenced parameter");
    CHECK(strstr(xppe_error(), "line 2 ") && strstr(xppe_error(), "line 3 "), "report both uses");
    CHECK(xppe_model_remove(second, 0, XPPE_SOURCE_PARAMETER, "k") == XPPE_ERR_STATE,
          "second handle owns its own diagnostic");
    xppe_model_free(first);
    first = NULL;
    CHECK(strstr(xppe_error(), "line 3 "), "freeing another source preserves the current diagnostic");
    CHECK(xppe_model_inline_parameter(second, 1, "k") == XPPE_ERR_STATE &&
          xppe_model_revision(second) == 0, "stale inline leaves the draft unchanged");
    CHECK(xppe_model_inline_parameter(second, 0, "k") == 1, "inline parameter");
    const char *bytes = xppe_model_text(second, &size);
    CHECK(size == sizeof expected - 1 && !memcmp(bytes, expected, size), "inlined bytes");
    CHECK(xppe_model_undo(second, 1) == 1, "undo inline");
    bytes = xppe_model_text(second, &size);
    CHECK(size == sizeof source - 1 && !memcmp(bytes, source, size),
          "one undo restores the exact source");
  }
  xppe_model_free(first);
  xppe_model_free(second);
}

int main(int argc, char **argv) {
  int i, n, rows, rc;
  double v, *col;
  double x[64], re[64], im[64];

  if (argc < 2) {
    fprintf(stderr, "usage: api_smoke model.ode\n");
    return 2;
  }
  CHECK(xppe_api_version() == XPPE_API_VERSION, "api version");
  CHECK(!strcmp(xppe_auto_termination(), "not_run"), "no AUTO reason before a run");
  CHECK(xppe_run_diagnostics(NULL) == NULL, "no run diagnostics before loading");
  check_source_removal();

  rc = xppe_load(argv[1], 0, NULL);
  CHECK(rc == XPPE_OK, "load: %d %s\n%s", rc, xppe_error(), xppe_log());
  if (rc != XPPE_OK) return 1;

  n = xppe_count(XPPE_VARIABLES);
  CHECK(!xppe_auto_point_restart(-1) && !xppe_auto_point_restart(0),
        "no restart before computing a diagram");
  CHECK(xppe_auto_run("resume") == XPPE_ERR_STATE &&
            !strcmp(xppe_auto_termination(), "not_run"),
        "empty restart refused before running AUTO");
  printf("variables (%d):", n);
  for (i = 0; i < n; i++) printf(" %s", xppe_name(XPPE_VARIABLES, i));
  printf("\nparameters (%d):", xppe_count(XPPE_PARAMETERS));
  for (i = 0; i < xppe_count(XPPE_PARAMETERS); i++) {
    xppe_get(xppe_name(XPPE_PARAMETERS, i), &v);
    printf(" %s=%g", xppe_name(XPPE_PARAMETERS, i), v);
  }
  printf("\ncolumns (%d):", xppe_count(XPPE_COLUMNS));
  for (i = 0; i < xppe_count(XPPE_COLUMNS); i++)
    printf(" %s", xppe_name(XPPE_COLUMNS, i));
  printf("\nsets (%d):", xppe_count(XPPE_SETS));
  for (i = 0; i < xppe_count(XPPE_SETS); i++)
    printf(" %s", xppe_name(XPPE_SETS, i));
  printf("\n");

  CHECK(xppe_get("total", &v) == XPPE_OK, "get total");
  printf("total=%g", v);
  CHECK(xppe_get("dt", &v) == XPPE_OK, "get dt");
  printf(" dt=%g\n", v);
  CHECK(xppe_get("no_such_thing", &v) == XPPE_ERR_NAME, "unknown name");
  CHECK(xppe_get_option("no_such_thing", &v) == XPPE_ERR_NAME, "unknown option");
  CHECK(xppe_get_option("DT", &v) == XPPE_OK && isfinite(v), "get time step");
  CHECK(xppe_shoot_starts(.001, XPPE_SHOOT_BOTH, NULL, 0) < 0, "missing shooting buffer");
  {
    double seed[XPPE_SEED_COUNT];
    CHECK(xppe_auto_seed(NULL, 0) == XPPE_ERR_RANGE, "seed without buffer");
    CHECK(xppe_auto_seed(seed, XPPE_SEED_COUNT - 1) == XPPE_ERR_RANGE, "seed buffer");
    CHECK(xppe_auto_seed(seed, XPPE_SEED_COUNT) == XPPE_ERR_STATE, "missing trajectory");
    CHECK(xppe_auto_run("p") == XPPE_ERR_STATE && !xppe_auto_count(), "no empty periodic start");
  }
  CHECK(xppe_set_option("no_such_thing", "0") == XPPE_ERR_NAME, "reject non-option");

  rc = xppe_run();
  rows = xppe_rows();
  XppeRunInfo info;
  const char *report = xppe_run_diagnostics(&info);
  CHECK(report && strstr(report, "\"backend\":\"native\"") && info.samples == rows &&
        info.status == XPPE_RUN_COMPLETED && isfinite(info.solver_time), "ordinary run diagnostics");
  CHECK(rc == XPPE_OK && rows > 0, "run: rc=%d rows=%d", rc, rows);
  col = malloc(sizeof(double) * (size_t)rows);
  for (i = 0; i < xppe_count(XPPE_COLUMNS) && i < 4; i++) {
    xppe_column(i, col, rows);
    printf("%s[0]=%.8g %s[end]=%.8g\n", xppe_name(XPPE_COLUMNS, i), col[0],
           xppe_name(XPPE_COLUMNS, i), col[rows - 1]);
  }
  /* xppe_columns_at() recomputes the first stored row from its state. */
  {
    int ncol = xppe_count(XPPE_COLUMNS), c;
    double *row = malloc(sizeof(double) * (size_t)ncol), *first = row;
    n = xppe_count(XPPE_VARIABLES);
    for (i = 0; i < n && i < 64; i++)
      for (c = 0; c < ncol; c++)
        if (strcmp(xppe_name(XPPE_COLUMNS, c), xppe_name(XPPE_VARIABLES, i)) == 0) {
          xppe_column(c, col, rows);
          x[i] = col[0];
        }
    xppe_column(-1, col, rows);
    CHECK(xppe_columns_at(col[0], x, row, ncol) == ncol, "columns_at");
    for (c = 0; c < ncol; c++) {
      xppe_column(c, col, rows);
      CHECK(fabs(first[c] - col[0]) <= 1e-6 * (1 + fabs(col[0])),
            "columns_at %s: %g vs %g", xppe_name(XPPE_COLUMNS, c), first[c], col[0]);
    }
    free(row);
    CHECK(xppe_halt_flag() == 0, "no flag stopped the run");
  }
  /* Write the run like XPPAUT's output.dat so the test driver can diff it. */
  {
    FILE *f = fopen("api_run1.dat", "w");
    int ncol = xppe_count(XPPE_COLUMNS), r, c;
    double **cols = malloc(sizeof(double *) * (size_t)ncol);
    for (c = 0; c < ncol; c++) {
      cols[c] = malloc(sizeof(double) * (size_t)rows);
      xppe_column(c, cols[c], rows);
    }
    for (r = 0; r < rows; r++) {
      for (c = 0; c < ncol; c++) fprintf(f, "%.8g ", cols[c][r]);
      fprintf(f, "\n");
    }
    fclose(f);
    for (c = 0; c < ncol; c++) free(cols[c]);
    free(cols);
  }

  /* A second run with the same settings must give the same numbers. */
  {
    double first_end, second_end;
    int c = xppe_count(XPPE_COLUMNS) > 1 ? 1 : 0;
    xppe_column(c, col, rows);
    first_end = col[rows - 1];
    xppe_run();
    CHECK(xppe_rows() == rows, "rerun rows");
    xppe_column(c, col, rows);
    second_end = col[rows - 1];
    CHECK(first_end == second_end, "rerun differs: %.17g vs %.17g", first_end,
          second_end);
  }

  /* The Liapunov exponent integrates on its own: the run stays as it was,
     and a second call gives the same number. */
  {
    double z1 = 0, z2 = 0, end_before, end_after;
    int c = xppe_count(XPPE_COLUMNS) > 1 ? 1 : 0;
    xppe_column(c, col, rows);
    end_before = col[rows - 1];
    rc = xppe_lyapunov_integrate(0, &z1);
    printf("lyapunov rc=%d: %.6g\n", rc, z1);
    if (rc == XPPE_OK) {
      CHECK(xppe_lyapunov_integrate(0, &z2) == XPPE_OK && z1 == z2,
            "lyapunov repeats: %.17g vs %.17g", z1, z2);
      if (strstr(argv[1], "lorenz"))
        CHECK(z1 > 0.6 && z1 < 1.2, "lorenz exponent %g, not about 0.9", z1);
    } else
      CHECK(rc == XPPE_ERR_STATE || rc == XPPE_ERR_NUMERIC ||
                rc == XPPE_ERR_RANGE,
            "lyapunov: %d %s", rc, xppe_error());
    CHECK(xppe_rows() == rows, "lyapunov changed the rows");
    xppe_column(c, col, rows);
    end_after = col[rows - 1];
    CHECK(end_before == end_after, "lyapunov changed the run: %.17g vs %.17g",
          end_before, end_after);
  }

  if (xppe_count(XPPE_PARAMETERS) > 0) {
    const char *p = xppe_name(XPPE_PARAMETERS, 0);
    double before, after;
    xppe_get(p, &before);
    CHECK(xppe_set_number(p, before + 0.01) == XPPE_OK, "set %s", p);
    xppe_get(p, &after);
    CHECK(fabs(after - (before + 0.01)) < 1e-12, "set %s: %g -> %g", p,
          before, after);
    xppe_set_number(p, before);
  }

  n = xppe_count(XPPE_VARIABLES);
  if (n <= 64) {
    for (i = 0; i < n; i++) xppe_get(xppe_name(XPPE_VARIABLES, i), &x[i]);
    CHECK(xppe_equilibrium(NULL, re, im) == XPPE_ERR_RANGE, "rejected missing equilibrium guess");
    if (n > 0) {
      double original = x[0];
      x[0] = NAN;
      CHECK(xppe_equilibrium(x, re, im) == XPPE_ERR_RANGE, "rejected nonfinite guess");
      x[0] = original;
    }
    rc = xppe_equilibrium(x, re, im);
    printf("equilibrium rc=%d:", rc);
    for (i = 0; rc == XPPE_OK && i < n; i++)
      printf(" %s=%.6g (eig %.4g%+.4gi)", xppe_name(XPPE_VARIABLES, i), x[i],
             re[i], im[i]);
    printf("\n");
    if (rc == XPPE_OK) check_linearize(n, x, re, im);
  }
  check_control_known();
  check_place_poles();
  check_gain_locus();
  check_lqr();

  CHECK(xppe_load(argv[1], 0, NULL) == XPPE_ERR_STATE, "second load refused");
  free(col);
  printf(failures ? "%d FAILURES\n" : "api_smoke OK\n", failures);
  return failures ? 1 : 0;
}
