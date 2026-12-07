/* Double-precision QR, directional differences and Dormand-Prince 5(4)
 * extracted from Bard Ermentrout's XPPAUT 8.4.2 lyapunov.c, GPL version 2.
 * Upstream revision 497bf97671fed6fcee85ba1f425bda145dc61f5c.
 * See docs/development/lyapunov-spectrum.md for adapter changes. */
#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "lyapunov.h"

#define LY_MAXSTEPS 2000000L
#define LY_MAXEVAL 10000000L
#define QR_AUGMENTED (QR_MAX_STATES * (QR_MAX_STATES + 1))

/* Bounded automatic storage keeps the kernel reentrant and releases its
 * workspace even if an embedded vector-field callback unwinds the call. */
typedef struct {
  int n, k, N;
  double k1[QR_AUGMENTED], k2[QR_AUGMENTED], k3[QR_AUGMENTED], k4[QR_AUGMENTED];
  double k5[QR_AUGMENTED], k6[QR_AUGMENTED], k7[QR_AUGMENTED], y[QR_AUGMENTED], zn[QR_AUGMENTED];
  double yp[QR_MAX_STATES], ym[QR_MAX_STATES], fa[QR_MAX_STATES], fb[QR_MAX_STATES];
  double tol, eps, bound;
  long nfev;
  QRField field;
} LYW;

static double ly_norm(int n, const double *v)
{
  int i;
  double s = 0.0;
  for (i = 0; i < n; i++) s += v[i] * v[i];
  return sqrt(s);
}

/* Df(y) q by a central difference; f = f(y) is already known in F[0..n-1] */
static void ly_dirderiv(LYW *w, double t, const double *y, const double *q, double *out)
{
  int i, n = w->n;
  double nq = ly_norm(n, q), h;
  if (!(nq > 0.0)) { for (i = 0; i < n; i++) out[i] = 0.0; return; }
  h = w->eps * (1.0 + ly_norm(n, y)) / nq;
  for (i = 0; i < n; i++) { w->yp[i] = y[i] + h * q[i]; w->ym[i] = y[i] - h * q[i]; }
  w->field(t, w->yp, w->fa, n);
  w->field(t, w->ym, w->fb, n);
  for (i = 0; i < n; i++) out[i] = (w->fa[i] - w->fb[i]) / (2.0 * h);
  w->nfev += 2;
}

/* the right-hand side of the combined system Z = (y, q_1, ..., q_k) */
static void ly_F(LYW *w, double t, const double *Z, double *F)
{
  int j, n = w->n;
  w->field(t, (double *)Z, F, n);
  w->nfev++;
  for (j = 0; j < w->k; j++)
    ly_dirderiv(w, t, Z, Z + n * (j + 1), F + n * (j + 1));
}

/* one Dormand-Prince 5(4) step of size h from (t,Z) to Zn; returns the error in units of the tolerance */
static double ly_step(LYW *w, double t, const double *Z, double h, double *Zn)
{
  int i, N = w->N;
  double *y = w->y, err = 0.0, e, sc, a, b;
  double *k1 = w->k1, *k2 = w->k2, *k3 = w->k3, *k4 = w->k4, *k5 = w->k5, *k6 = w->k6, *k7 = w->k7;

  ly_F(w, t, Z, k1);
  for (i = 0; i < N; i++) y[i] = Z[i] + h * (1. / 5 * k1[i]);
  ly_F(w, t + h / 5, y, k2);
  for (i = 0; i < N; i++) y[i] = Z[i] + h * (3. / 40 * k1[i] + 9. / 40 * k2[i]);
  ly_F(w, t + 3 * h / 10, y, k3);
  for (i = 0; i < N; i++) y[i] = Z[i] + h * (44. / 45 * k1[i] - 56. / 15 * k2[i] + 32. / 9 * k3[i]);
  ly_F(w, t + 4 * h / 5, y, k4);
  for (i = 0; i < N; i++)
    y[i] = Z[i] + h * (19372. / 6561 * k1[i] - 25360. / 2187 * k2[i] + 64448. / 6561 * k3[i] - 212. / 729 * k4[i]);
  ly_F(w, t + 8 * h / 9, y, k5);
  for (i = 0; i < N; i++)
    y[i] = Z[i] + h * (9017. / 3168 * k1[i] - 355. / 33 * k2[i] + 46732. / 5247 * k3[i] + 49. / 176 * k4[i]
                       - 5103. / 18656 * k5[i]);
  ly_F(w, t + h, y, k6);
  for (i = 0; i < N; i++)
    Zn[i] = Z[i] + h * (35. / 384 * k1[i] + 500. / 1113 * k3[i] + 125. / 192 * k4[i] - 2187. / 6784 * k5[i]
                        + 11. / 84 * k6[i]);
  ly_F(w, t + h, Zn, k7);
  for (i = 0; i < N; i++) {
    e = h * (71. / 57600 * k1[i] - 71. / 16695 * k3[i] + 71. / 1920 * k4[i] - 17253. / 339200 * k5[i]
             + 22. / 525 * k6[i] - 1. / 40 * k7[i]);
    a = fabs(Z[i]); b = fabs(Zn[i]);
    sc = w->tol + w->tol * (a > b ? a : b);
    e = fabs(e) / sc;
    if (!(e == e)) return 1.e300;
    if (e > err) err = e;
  }
  return err;
}

static double ly_newh(double h, double err)
{
  double fac = (err <= 1.e-12) ? 5.0 : 0.9 * pow(err, -0.2);
  if (fac > 5.0) fac = 5.0;
  if (fac < 0.2) fac = 0.2;
  return h * fac;
}

/* integrate Z from t to t+tau.  *hg carries the step size from one call to the next.  0 = ok,
   -1 = overflow, -2 = too many steps, -3 = the step size collapsed */
static int ly_advance(LYW *w, double t, double *Z, double tau, double *hg)
{
  double tt = 0.0, h = *hg, hh, err;
  int i, last;
  long steps = 0;
  if (!(h > 0.0) || h > tau) h = tau / 4.0;
  while (tt < tau) {
    last = 0; hh = h;
    if (tt + hh >= tau * (1.0 - 1.e-13)) { hh = tau - tt; last = 1; }
    err = ly_step(w, t + tt, Z, hh, w->zn);
    if (err > 1.e299) return -1;
    if (++steps > LY_MAXSTEPS || w->nfev > LY_MAXEVAL) return -2;
    if (err <= 1.0) {
      for (i = 0; i < w->N; i++) Z[i] = w->zn[i];
      for (i = 0; i < w->n; i++) if (!(fabs(Z[i]) <= w->bound)) return -4;
      tt = last ? tau : tt + hh;
      {
        double hn = ly_newh(hh, err);
        if (!last) h = hn;
        else if (hh > 0.5 * h && hn < h) h = hn;     /* a step cut short to hit the end says nothing about h */
      }
    } else {
      h = ly_newh(hh, err);
      if (h < 1.e-13 * tau) return -3;
    }
  }
  *hg = h;
  return 0;
}

/* one iteration of a map and of its tangent map: y -> F(y), q -> DF(y) q (rhs returns the new state) */
static void ly_mapstep(LYW *w, double t, double *Z)
{
  int i, j, n = w->n, k = w->k;
  double *fnew = w->k2, *tang = w->k3;     /* scratch of length N >= n*(k+1) */
  w->field(t, Z, fnew, n);
  w->nfev++;
  for (j = 0; j < k; j++) ly_dirderiv(w, t, Z, Z + n * (j + 1), tang + n * j);
  for (i = 0; i < n; i++) Z[i] = fnew[i];
  for (i = 0; i < n * k; i++) Z[n + i] = tang[i];
}

/* ---------------------------------------------------------------------- */
/*   QR                                                                    */
/* ---------------------------------------------------------------------- */

/* orthonormalise the k columns of Q (each of length n) in place by Gram-Schmidt with
   re-orthogonalisation; logr[j] = log of the length of column j after removing the earlier ones.
   0 = ok, -1 = a column vanished or the numbers overflowed */
static int ly_qr(int n, int k, double *Q, double *logr)
{
  int i, j, p, pass;
  double c, r;
  for (j = 0; j < k; j++) {
    double *v = Q + n * j;
    for (pass = 0; pass < 2; pass++)
      for (p = 0; p < j; p++) {
        const double *q = Q + n * p;
        c = 0.0;
        for (i = 0; i < n; i++) c += q[i] * v[i];
        for (i = 0; i < n; i++) v[i] -= c * q[i];
      }
    r = ly_norm(n, v);
    if (!(r > 0.0) || !(r < 1.e300)) return -1;
    for (i = 0; i < n; i++) v[i] /= r;
    logr[j] = log(r);
  }
  return 0;
}

/* a fixed, generic, orthonormal set of starting vectors (a symmetric problem can have an invariant
   coordinate axis, so the axes are not a safe choice) */
static void ly_startvecs(int n, int k, double *Q)
{
  int i, j;
  unsigned long s = 12345UL;
  for (j = 0; j < k; j++)
    for (i = 0; i < n; i++) {
      s = s * 1103515245UL + 12345UL;
      Q[n * j + i] = (double)((s >> 8) & 0xFFFF) / 65536.0 - 0.5;
    }
  {
    double lr[QR_MAX_STATES];
    ly_qr(n, k, Q, lr);
  }
}

/* the divergence  tr Df(y)  by n central differences */
static double ly_trace(LYW *w, double t, const double *y)
{
  int i, n = w->n;
  double h = w->eps * (1.0 + ly_norm(n, y)), tr = 0.0;
  double *x = w->zn;                       /* scratch of length >= n */
  for (i = 0; i < n; i++) x[i] = y[i];
  for (i = 0; i < n; i++) {
    x[i] = y[i] + h; w->field(t, x, w->fa, n);
    x[i] = y[i] - h; w->field(t, x, w->fb, n);
    x[i] = y[i];
    tr += (w->fa[i] - w->fb[i]) / (2.0 * h);
  }
  w->nfev += 2 * n;
  return tr;
}


int xpplab_qr_intervals(double span, double interval)
{
  if (span == 0) return 0;
  double ratio = span / interval;
  double nearest = round(ratio);
  /* A decimal grid such as 2.1 / .3 can round just above an integer. */
  if (nearest >= 1 && fabs(ratio - nearest) <= 4 * DBL_EPSILON * ratio) return (int)nearest;
  return (int)fmax(1, ceil(ratio));
}

static int descending(const void *left, const void *right)
{
  double a = *(const double *)left, b = *(const double *)right;
  return (a < b) - (a > b);
}

/* The embedding supplies explicit starting values and receives bounded,
 * double-precision running estimates. A shortened final QR block makes
 * the transient and the measurement exactly the requested durations. */
const char *xpplab_qr_measure(QRField field, int n, int map, double start,
                              const double *initial, double bound, double transient,
                              double duration, double interval, double tolerance,
                              int intervals, int stride, QRRecord record)
{
  LYW w;
  double z[QR_AUGMENTED], logs[QR_MAX_STATES], sums[QR_MAX_STATES] = {0};
  double ranked[QR_MAX_STATES], trace = 0, integral = 0, hg = 0;
  int row = 0;
  w.n = w.k = n;
  w.N = n * (n + 1);
  w.field = field;
  w.bound = bound;
  w.tol = tolerance;
  w.eps = 1e-6;
  w.nfev = 0;
  memcpy(z, initial, (size_t)n * sizeof(double));
  for (int j = 0; j < n; j++)
    if (!(fabs(z[j]) <= bound)) return "initial state is nonfinite or exceeds BOUND";
  ly_startvecs(n, n, z + n);
  for (int phase = 0; phase < 2; phase++) {
    double span = phase ? duration : transient;
    int count = phase ? intervals : xpplab_qr_intervals(transient, interval);
    double origin = phase ? start + transient : start;
    if (phase && !map) trace = ly_trace(&w, origin, z);
    double previous = 0;
    for (int block = 1; block <= count; block++) {
      double elapsed = block == count ? span : fmin(span, block * interval);
      double tau = elapsed - previous;
      double t = origin + previous;
      if (!(tau > 0) || !(t + tau > t)) return "QR interval is below time resolution";
      if (map) {
        for (int j = 0; j < (int)tau; j++) {
          ly_mapstep(&w, t + j, z);
          for (int i = 0; i < n; i++)
            if (!(fabs(z[i]) <= bound)) return "map state is nonfinite or exceeds BOUND";
          if (w.nfev > LY_MAXEVAL) return "vector-field evaluation limit exceeded";
        }
      } else {
        int rc = ly_advance(&w, t, z, tau, &hg);
        if (rc == -4) return "orbit exceeded BOUND";
        if (rc == -3) return "adaptive tangent step collapsed";
        if (rc == -2) return "tangent integration work limit exceeded";
        if (rc < 0) return "nonfinite state or tangent derivative";
      }
      if (ly_qr(n, n, z + n, logs) < 0) return "tangent direction collapsed or overflowed";
      if (phase) {
        for (int j = 0; j < n; j++) sums[j] += logs[j];
        if (!map) {
          double next = ly_trace(&w, origin + elapsed, z);
          integral += .5 * (trace + next) * tau;
          trace = next;
          if (!isfinite(integral)) return "nonfinite integrated divergence";
        }
        if (block % stride == 0 || block == count) {
          for (int j = 0; j < n; j++) ranked[j] = sums[j] / elapsed;
          qsort(ranked, (size_t)n, sizeof(double), descending);
          record(row++, elapsed, ranked, integral / elapsed, map);
        }
      }
      previous = elapsed;
    }
  }
  return NULL;
}
