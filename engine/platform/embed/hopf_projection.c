/* Kuznetsov projection kernel from XPPAUT 8.4.2 hopf_l1.c, GPL-2.0.
 * Source 497bf97671fed6fcee85ba1f425bda145dc61f5c (Bard Ermentrout's XPPAUT).
 * XPP Lab restricts it to the qualified planar flow and returns the normalized
 * vectors, frequency and coefficient over three directional difference scales.
 */
#include "hopf_projection.h"
#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

extern int (*rhs)();
void eigen(int n, double *a, double *ev, double *work, int *ierr);

/* solve M x = b for an m x m matrix M (row-major, overwritten); b is overwritten by x. 1 = ok */
static int hl_solve(int m, double *M, double *b)
{
  int i, j, k, p;
  double big, t;
  for (k = 0; k < m; k++) {
    p = k; big = fabs(M[k * m + k]);
    for (i = k + 1; i < m; i++) if (fabs(M[i * m + k]) > big) { big = fabs(M[i * m + k]); p = i; }
    if (!(big > 1.e-300)) return 0;
    if (p != k) {
      for (j = 0; j < m; j++) { t = M[k * m + j]; M[k * m + j] = M[p * m + j]; M[p * m + j] = t; }
      t = b[k]; b[k] = b[p]; b[p] = t;
    }
    for (i = k + 1; i < m; i++) {
      t = M[i * m + k] / M[k * m + k];
      if (t == 0.0) continue;
      for (j = k; j < m; j++) M[i * m + j] -= t * M[k * m + j];
      b[i] -= t * b[k];
    }
  }
  for (i = m - 1; i >= 0; i--) {
    t = b[i];
    for (j = i + 1; j < m; j++) t -= M[i * m + j] * b[j];
    b[i] = t / M[i * m + i];
  }
  return 1;
}

/* solve (Br + i Bi)(wr + i wi) = (br + i bi) for n x n real Br, Bi (row-major). 1 = ok */
static int hl_csolve(int n, const double *Br, const double *Bi, const double *br, const double *bi,
                     double *wr, double *wi)
{
  int i, j, m = 2 * n, ok;
  double *M = (double *)malloc(sizeof(double) * (size_t)m * (size_t)m), *b = (double *)malloc(sizeof(double) * (size_t)m);
  if (!M || !b) { free(M); free(b); return 0; }
  for (i = 0; i < n; i++)
    for (j = 0; j < n; j++) {
      M[i * m + j] = Br[i * n + j];           M[i * m + n + j] = -Bi[i * n + j];
      M[(n + i) * m + j] = Bi[i * n + j];     M[(n + i) * m + n + j] = Br[i * n + j];
    }
  for (i = 0; i < n; i++) { b[i] = br[i]; b[n + i] = bi[i]; }
  ok = hl_solve(m, M, b);
  if (ok) for (i = 0; i < n; i++) { wr[i] = b[i]; wi[i] = b[n + i]; }
  free(M); free(b);
  return ok;
}

/* an eigenvector of B for the eigenvalue near i*sig, by inverse iteration. 1 = ok */
static int hl_nullv(int n, const double *B, double sig, double *vr, double *vi)
{
  int i, j, it;
  double d = 1.e-9 * (1.0 + fabs(sig)), s;
  double *Br = (double *)malloc(sizeof(double) * (size_t)n * (size_t)n), *Bi = (double *)malloc(sizeof(double) * (size_t)n * (size_t)n);
  double *wr = (double *)malloc(sizeof(double) * (size_t)n), *wi = (double *)malloc(sizeof(double) * (size_t)n);
  int ok = 1;
  if (!Br || !Bi || !wr || !wi) { free(Br); free(Bi); free(wr); free(wi); return 0; }
  for (i = 0; i < n; i++)
    for (j = 0; j < n; j++) { Br[i * n + j] = B[i * n + j] - (i == j ? d : 0.0); Bi[i * n + j] = (i == j ? -sig : 0.0); }
  for (i = 0; i < n; i++) { vr[i] = 1.0 / sqrt((double)n); vi[i] = 0.0; }
  for (it = 0; it < 4 && ok; it++) {
    if (!hl_csolve(n, Br, Bi, vr, vi, wr, wi)) { ok = 0; break; }
    s = 0.0;
    for (i = 0; i < n; i++) s += wr[i] * wr[i] + wi[i] * wi[i];
    s = sqrt(s);
    if (!(s > 0.0)) { ok = 0; break; }
    for (i = 0; i < n; i++) { vr[i] = wr[i] / s; vi[i] = wi[i] / s; }
  }
  free(Br); free(Bi); free(wr); free(wi);
  return ok;
}

typedef struct { int n; double h; const double *x; double *xs, *f; } HLW;

static void hl_f(HLW *w, const double *dir1, double c1, const double *dir2, double c2, const double *dir3, double c3,
                 double *out)
{
  int k;
  for (k = 0; k < w->n; k++)
    w->xs[k] = w->x[k] + w->h * (c1 * dir1[k] + (dir2 ? c2 * dir2[k] : 0.0) + (dir3 ? c3 * dir3[k] : 0.0));
  (*rhs)(0.0, w->xs, out, w->n);
}

/* B(u,v) and C(u,v,w) for real vectors, by central differences of f */
static void hl_Bre(HLW *w, const double *u, const double *v, double *out)
{
  static const int c[4][3] = {{1, 1, 1}, {1, -1, -1}, {-1, 1, -1}, {-1, -1, 1}};
  int q, k;
  for (k = 0; k < w->n; k++) out[k] = 0.0;
  for (q = 0; q < 4; q++) {
    hl_f(w, u, c[q][0], v, c[q][1], NULL, 0.0, w->f);
    for (k = 0; k < w->n; k++) out[k] += c[q][2] * w->f[k];
  }
  for (k = 0; k < w->n; k++) out[k] /= 4.0 * w->h * w->h;
}

static void hl_Cre(HLW *w, const double *u, const double *v, const double *z, double *out)
{
  int a, b, c, k;
  for (k = 0; k < w->n; k++) out[k] = 0.0;
  for (a = -1; a <= 1; a += 2) for (b = -1; b <= 1; b += 2) for (c = -1; c <= 1; c += 2) {
    hl_f(w, u, a, v, b, z, c, w->f);
    for (k = 0; k < w->n; k++) out[k] += a * b * c * w->f[k];
  }
  for (k = 0; k < w->n; k++) out[k] /= 8.0 * w->h * w->h * w->h;
}

static int hl_zero(int n, const double *v) { int k; for (k = 0; k < n; k++) if (v[k] != 0.0) return 0; return 1; }

/* complex bilinear form B(U,V), U = Ur + i Ui, ... */
static void hl_Bc(HLW *w, const double *Ur, const double *Ui, const double *Vr, const double *Vi, double *Or, double *Oi)
{
  int k, n = w->n;
  double t[2];
  for (k = 0; k < n; k++) { Or[k] = 0.0; Oi[k] = 0.0; }
  hl_Bre(w, Ur, Vr, t); for (k = 0; k < n; k++) Or[k] += t[k];
  hl_Bre(w, Ui, Vi, t); for (k = 0; k < n; k++) Or[k] -= t[k];
  hl_Bre(w, Ur, Vi, t); for (k = 0; k < n; k++) Oi[k] += t[k];
  hl_Bre(w, Ui, Vr, t); for (k = 0; k < n; k++) Oi[k] += t[k];
}

/* complex trilinear form C(U,V,W) */
static void hl_Cc(HLW *w, const double *Ur, const double *Ui, const double *Vr, const double *Vi,
                  const double *Wr, const double *Wi, double *Or, double *Oi)
{
  static const double ip[4][2] = {{1, 0}, {0, 1}, {-1, 0}, {0, -1}};
  int m, k, n = w->n;
  double t[2];
  for (k = 0; k < n; k++) { Or[k] = 0.0; Oi[k] = 0.0; }
  for (m = 0; m < 8; m++) {
    int a = m & 1, b = (m >> 1) & 1, c = (m >> 2) & 1;
    const double *u = a ? Ui : Ur, *v = b ? Vi : Vr, *z = c ? Wi : Wr;
    if (hl_zero(n, u) || hl_zero(n, v) || hl_zero(n, z)) continue;
    hl_Cre(w, u, v, z, t);
    for (k = 0; k < n; k++) { Or[k] += ip[a + b + c][0] * t[k]; Oi[k] += ip[a + b + c][1] * t[k]; }
  }
}

int xpps_planar_hopf_step(const double *x, double h, xpps_hopf_projection *result)
{
  const int n = 2;
  int i, j, ier = 0, ok = 0, k;
  /* storage: 5 matrices of n*n (A, AT, column-major copy, Br, Bi) and about 30 vectors of n */
  double *A = NULL, *AT = NULL, *cm = NULL, *ev = NULL, *work = NULL, *buf = NULL;
  double *qr, *qi, *p0r, *p0i, *pr, *pi, *qbi, *g11r, *g11i, *g20r, *g20i, *a11, *h20r, *h20i;
  double *c3r, *c3i, *t2r, *t2i, *t3r, *t3i, *zero, *Br, *Bi;
  double om = 0.0, best = 1.e300, big = 0.0, sr, si, s2, re;
  HLW w;

  /* all the work arrays in one block */
  buf = (double *)calloc((size_t)(5 * n * n + 40 * n + 8), sizeof(double));
  if (!buf) return 0;
  A = buf; AT = A + n * n; cm = AT + n * n; Br = cm + n * n; Bi = Br + n * n;
  ev = Bi + n * n; work = ev + 2 * n;
  qr = work + n; qi = qr + n; p0r = qi + n; p0i = p0r + n; pr = p0i + n; pi = pr + n; qbi = pi + n;
  g11r = qbi + n; g11i = g11r + n; g20r = g11i + n; g20i = g20r + n; a11 = g20i + n; h20r = a11 + n; h20i = h20r + n;
  c3r = h20i + n; c3i = c3r + n; t2r = c3i + n; t2i = t2r + n; t3r = t2i + n; t3i = t3r + n; zero = t3i + n;

  for (k = 0; k < n; k++) if (fabs(x[k]) > big) big = fabs(x[k]);
  {
    double *xs = (double *)malloc(sizeof(double) * (size_t)n), *f = (double *)malloc(sizeof(double) * (size_t)n);
    double *f1 = (double *)malloc(sizeof(double) * (size_t)n), *f2 = (double *)malloc(sizeof(double) * (size_t)n);
    if (!xs || !f || !f1 || !f2) { free(xs); free(f); free(f1); free(f2); free(buf); return 0; }
    w.n = n; w.h = h; w.x = x; w.xs = xs; w.f = f;

    /* Jacobian A by central differences */
    for (j = 0; j < n; j++) {
      double d = 1.e-6 * (1.0 + fabs(x[j]));
      for (k = 0; k < n; k++) xs[k] = x[k];
      xs[j] = x[j] + d; (*rhs)(0.0, xs, f1, n);
      xs[j] = x[j] - d; (*rhs)(0.0, xs, f2, n);
      for (i = 0; i < n; i++) A[i * n + j] = (f1[i] - f2[i]) / (2.0 * d);
    }
    for (i = 0; i < n; i++) for (j = 0; j < n; j++) AT[i * n + j] = A[j * n + i];

    /* eigenvalues of A (XPP's own routine wants a column-major copy) */
    for (i = 0; i < n; i++) for (j = 0; j < n; j++) cm[i + j * n] = A[i * n + j];
    eigen(n, cm, ev, work, &ier);
    if (ier != 0) goto done;
    for (i = 0; i < n; i++) {
      double re_ = ev[2 * i], im_ = ev[2 * i + 1];
      if (im_ > 1.e-8 * (1.0 + big) && fabs(re_) < best) { best = fabs(re_); om = im_; }
    }
    if (!isfinite(om) || !(om > 0.0) || best > 1.e-5 * om) goto done;
    result->omega = om;
    result->real_part = (A[0] + A[3]) / 2;
    memcpy(xs, x, n * sizeof(double));
    (*rhs)(0.0, xs, f, n);
    result->equilibrium_residual = hypot(f[0], f[1]);
    if (!(result->equilibrium_residual <= 1.e-7 * om * (1.0 + big))) goto done;

    /* eigenvectors q (A q = i om q) and p (A^T p = -i om p), with <p,q> = conj(p).q = 1 */
    if (!hl_nullv(n, A, om, qr, qi) || !hl_nullv(n, AT, -om, p0r, p0i)) goto done;
    sr = 0.0; si = 0.0;
    for (k = 0; k < n; k++) { sr += p0r[k] * qr[k] + p0i[k] * qi[k]; si += p0r[k] * qi[k] - p0i[k] * qr[k]; }
    s2 = sr * sr + si * si;
    if (!(s2 > 0.0)) goto done;
    for (k = 0; k < n; k++) { pr[k] = (p0r[k] * sr - p0i[k] * si) / s2; pi[k] = (p0r[k] * si + p0i[k] * sr) / s2; }
    for (i = 0; i < n; ++i) {
      double rq = hypot(A[2*i]*qr[0] + A[2*i+1]*qr[1] + om*qi[i],
                        A[2*i]*qi[0] + A[2*i+1]*qi[1] - om*qr[i]);
      double rp = hypot(AT[2*i]*pr[0] + AT[2*i+1]*pr[1] - om*pi[i],
                        AT[2*i]*pi[0] + AT[2*i+1]*pi[1] + om*pr[i]);
      if (!(rq <= 2.e-5 * om && rp <= 2.e-5 * om / sqrt(s2))) goto done;
    }
    for (k = 0; k < n; k++) { qbi[k] = -qi[k]; zero[k] = 0.0; }

    /* g11 = B(q,qbar), a11 = A^-1 g11 */
    hl_Bc(&w, qr, qi, qr, qbi, g11r, g11i);
    for (k = 0; k < n; k++) a11[k] = g11r[k];
    { double *M = (double *)malloc(sizeof(double) * (size_t)n * (size_t)n);
      if (!M) goto done;
      memcpy(M, A, sizeof(double) * (size_t)n * (size_t)n);
      if (!hl_solve(n, M, a11)) { free(M); goto done; }
      free(M); }
    /* g20 = B(q,q), h20 = (2 i om I - A)^-1 g20 */
    hl_Bc(&w, qr, qi, qr, qi, g20r, g20i);
    for (i = 0; i < n; i++) for (j = 0; j < n; j++) { Br[i * n + j] = -A[i * n + j]; Bi[i * n + j] = (i == j ? 2.0 * om : 0.0); }
    if (!hl_csolve(n, Br, Bi, g20r, g20i, h20r, h20i)) goto done;
    /* the three terms */
    hl_Cc(&w, qr, qi, qr, qi, qr, qbi, c3r, c3i);
    hl_Bc(&w, qr, qi, a11, zero, t2r, t2i);
    hl_Bc(&w, qr, qbi, h20r, h20i, t3r, t3i);
    re = 0.0;
    for (k = 0; k < n; k++) {
      double vr = c3r[k] - 2.0 * t2r[k] + t3r[k], vi = c3i[k] - 2.0 * t2i[k] + t3i[k];
      re += pr[k] * vr + pi[k] * vi;
    }
    result->l1 = re / (2.0 * om);
    memcpy(result->qr, qr, sizeof(result->qr));
    memcpy(result->qi, qi, sizeof(result->qi));
    memcpy(result->pr, pr, sizeof(result->pr));
    memcpy(result->pi, pi, sizeof(result->pi));
    /* A resolution floor for the third differences, weighted by the
       left/right eigenvector pairing. This is an empirical sign diagnostic. */
    double jac_scale = fmax(hypot(A[0], A[1]), hypot(A[2], A[3]));
    result->roundoff = 64 * DBL_EPSILON * (1.0 + big) * jac_scale
                       / (sqrt(s2) * om * h*h*h);
    ok = isfinite(result->l1) && isfinite(result->roundoff);
  done:
    free(xs); free(f); free(f1); free(f2);
  }
  free(buf);
  return ok;
}
