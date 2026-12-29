/* Independent check of AUTO's higher-dimensional Floquet spectra.

   Integrate a fundamental matrix along the accepted orbit with XPPAUT's
   DOP853. At each mesh knot restart the state from the collocation orbit,
   keeping the fundamental matrix. This limits state drift along unstable
   orbits. Repeat with tighter tolerances and a different starting knot.
   Neither integration supplies AUTO with a value, a step, or a label. */
#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "xppe.h"
#include "xppe_internal.h"
#include "auto_nox.h"
#include "auto_scope.h"
#include "dormpri.h"

extern int NODE, FIX_VAR, NAutoPar, Auto_index_to_array[8];
extern double constants[], variables[];
extern DIAGRAM *bifd;

enum { LIMIT = 8, AUGMENTED = LIMIT + LIMIT * LIMIT + 1 };
_Static_assert(sizeof(((DIAGRAM *)0)->variational) == XPPE_VAR_COUNT * sizeof(double),
               "Check the number of fields in DIAGRAM");

typedef struct {
  int n, evaluations, failed;
  double growth, noise;
  void *scratch;
} Probe;

/* Like the solver's work arrays, this callback context is private to the
   loaded engine instance. No nested integration or user callbacks here. */
static Probe *active;

static void variation(unsigned count, double t, double *y, double *f) {
  Probe *p = active;
  const int n = p->n;
  double jac[LIMIT * LIMIT], noise[LIMIT] = {0};
  memset(f, 0, count * sizeof(*f));
  if (p->failed) return;
  if (++p->evaluations > 60000) {
    p->failed = 1;
    return;
  }
  for (unsigned i = 0; i < count; ++i) {
    if (!isfinite(y[i]) || fabs(y[i]) > 1e100) {
      p->failed = 1;
      return;
    }
  }
  my_rhs(t, y, f, n);
  if (xppe_tangent_at(p->scratch, n, y, f, jac, noise) != XPPE_OK) {
    p->failed = 1;
    return;
  }
  for (int i = 0; i < n; ++i) {
    f[count - 1] += jac[i*n + i];
    p->noise = fmax(p->noise, noise[i]);
    for (int j = 0; j < n; ++j) {
      double z = 0;
      for (int k = 0; k < n; ++k)
        z += jac[i*n + k] * y[n + k*n + j];
      f[n + i*n + j] = z;
      p->growth = fmax(p->growth, fabs(y[n + i*n + j]));
    }
  }
  for (unsigned i = 0; i < count; ++i) {
    if (!isfinite(f[i]) || fabs(f[i]) > 1e100) {
      p->failed = 1;
      memset(f, 0, count * sizeof(*f));
      return;
    }
  }
}

typedef struct {
  double re[LIMIT], im[LIMIT], phase, radius, defect, trace;
  int outside;
} Return;

static int integrate_return(Probe *p, const DIAGRAM *d, int intervals, int stride,
                            const double *ups, const double *dtm, int second, Return *r) {
  const int n = p->n, size = n + n*n + 1, start = second ? intervals/2 : 0;
  double y[AUGMENTED] = {0}, work[11 * AUGMENTED];
  double rtol = second ? 2e-10 : 2e-8, atol = .01 * rtol;
  double length = 0.;
  for (int j = 0; j < n; ++j) y[n + j*n + j] = 1.;
  for (int k = 0; k < intervals; ++k) {
    int i = (start + k) % intervals;
    double span = d->per * dtm[i];
    if (!isfinite(span) || span <= 0.) return 0;
    length += dtm[i];
    for (int j = 0; j < n; ++j) y[j] = ups[i + j*stride];
    /* Use the actual time of flight on each nonuniform interval. Only
       autonomous flows are eligible, so the clock can restart at zero. */
    int result = dop853(size, variation, 0., y, span, &rtol, &atol, 0, NULL, 0, NULL,
                        0., 0., 0., 0., 0., span, second ? .5*span : span,
                        1000, 0, -1, 0, NULL, 0, work);
    if (result != 1 || p->failed) return 0;
    for (int j = 0; j < n; ++j) {
      double next = ups[(i + 1) % intervals + j*stride];
      double scale = fmax(1., fmax(fabs(next), fabs(y[j])));
      double err = fabs(y[j] - next) / scale;
      if (!isfinite(err)) return 0;
      r->defect = fmax(r->defect, err);
    }
  }
  if (fabs(length - 1.) > 1e-8 || !isfinite(y[size-1])) return 0;
  r->trace = y[size-1];
  if (xppe_eigenvalues(n, y+n, r->re, r->im) != XPPE_OK) return 0;
  /* Independent integrations have no deflated slot. Identify the phase
     candidate only in these checks. AUTO's phase stays at index zero. */
  int nearest = 0;
  r->phase = INFINITY;
  for (int i = 0; i < n; ++i) {
    double distance = hypot(r->re[i] - 1., r->im[i]);
    if (distance < r->phase) {
      r->phase = distance;
      nearest = i;
    }
  }
  for (int i = 0; i < n; ++i) {
    if (i == nearest) continue;
    double radius = hypot(r->re[i], r->im[i]);
    r->radius = fmax(r->radius, radius);
    r->outside += radius > 1.;
  }
  return 1;
}

/* Minimize the largest normalized complex distance over *bijections*.
   A nearest-neighbour test could count a repeated eigenvalue twice. */
static double match(int n, const double *re, const double *im, const Return *r) {
  double best[1 << LIMIT];
  best[0] = 0.;
  for (int mask = 1; mask < (1 << n); ++mask) {
    int i = -1;
    for (int bits = mask; bits; bits &= bits-1) ++i;
    double scale = fmax(1., hypot(re[i], im[i]));
    best[mask] = INFINITY;
    for (int k = 0; k < n; ++k) {
      if (!(mask & (1 << k))) continue;
      double d = hypot(re[i] - r->re[k], im[i] - r->im[k]) / scale;
      if (!isfinite(d)) return INFINITY;
      best[mask] = fmin(best[mask], fmax(d, best[mask ^ (1 << k)]));
    }
  }
  return best[(1 << n) - 1];
}

static int compare_returns(Probe *p, DIAGRAM *d, const Return *a, const Return *b) {
  const int n = p->n;
  double *v = d->variational;
  double min_radius = 1., gap = INFINITY, logdet = 0.;
  for (int i = 0; i < n; ++i) {
    double r = hypot(d->evr[i], d->evi[i]);
    if (!isfinite(r)) return 0;
    if (i) gap = fmin(gap, fabs(r - 1.) / fmax(1., r));
    min_radius = fmin(min_radius, r);
    if (r > 0) logdet += log(r);
  }
  v[XPPE_VAR_DIFFERENCE] = fmax(match(n, d->evr, d->evi, a), match(n, d->evr, d->evi, b));
  v[XPPE_VAR_REPEAT] = match(n, b->re, b->im, a);
  v[XPPE_VAR_CLOSURE] = fmax(a->defect, b->defect);
  v[XPPE_VAR_CLEARANCE] = gap;
  v[XPPE_VAR_PHASE] = fmax(a->phase, b->phase);
  v[XPPE_VAR_RADIUS] = b->radius;
  v[XPPE_VAR_OUTSIDE] = b->outside;
  v[XPPE_VAR_EVALUATIONS] = p->evaluations;
  /* Relative error against exp(integral trace), scaled by the larger
     magnitude. Avoid exponentiating the product itself. Scale its influence
     down if a strongly contracting mode is below absolute resolution. */
  v[XPPE_VAR_DETERMINANT] = min_radius > 0. ? -expm1(-fabs(logdet - b->trace)) : 1.;
  double error = fmax(sqrt(DBL_EPSILON), fmax(v[XPPE_VAR_DIFFERENCE], v[XPPE_VAR_REPEAT]));
  error = fmax(error, fmax(v[XPPE_VAR_CLOSURE], v[XPPE_VAR_PHASE]));
  error = fmax(error, min_radius * v[XPPE_VAR_DETERMINANT] / n);
  error = fmax(error, p->noise*d->per + p->growth * DBL_EPSILON * p->evaluations);
  /* A warning rule rather than a bound on the error. A sign disagreement
     between the two independent runs always vetoes a verdict. */
  v[XPPE_VAR_BAND] = a->outside != b->outside ? fmax(1., 8.*error) : 8.*error;
  for (int j = 0; j < XPPE_VAR_COUNT; ++j)
    if (!isfinite(v[j])) return 0;
  return 1;
}

void xpplab_check_variation(int n, int intervals, int stride,
                            const double *ups, const double *dtm) {
  if (n != NODE || n < 2 || n > LIMIT || intervals < 2 || intervals > 1024 ||
      stride <= intervals || !ups || !dtm || !bifd || NAutoPar < 1 ||
      NAutoPar > 8 || !xpps_floquet_flow_supported()) return;
  DIAGRAM *d = bifd;
  while (d->next) d = d->next;
  if (d->ibr >= 0 || d->itp % 10 == -9 || d->flag2 || !isfinite(d->per) ||
      d->per <= 0.) return;
  for (int i = 0; i < n; ++i)
    if (!isfinite(d->evr[i]) || !isfinite(d->evi[i])) return;
  /* Planar AUTO already uses the trace integral. Obtain a second,
     phase-independent check on stable labels with a questionable phase,
     before allowing one to seed a fresh uniform-time integration. */
  if (n == 2 && (!d->lab || d->ntot >= 0 ||
                 hypot(d->evr[0] - 1., d->evi[0]) < 1e-4)) return;
  for (int i = 0; i < NAutoPar; ++i)
    if (Auto_index_to_array[i] < 0 || Auto_index_to_array[i] >= MAXPAR ||
        !isfinite(d->par[i])) return;
  size_t bytes = xppe_tangent_bytes(n);
  if (!bytes) return;
  Probe p = {.n = n, .scratch = malloc(bytes)};
  if (!p.scratch) return;
  double saved[8];
  size_t states = (size_t)(1 + n + FIX_VAR) * sizeof(double);
  double *before = malloc(states);
  if (!before) {
    free(p.scratch);
    return;
  }
  memcpy(before, variables, states);
  for (int i = 0; i < NAutoPar; ++i) {
    int index = Auto_index_to_array[i];
    saved[i] = constants[index];
    constants[index] = d->par[i];
  }
  Return a = {0}, b = {0};
  active = &p;
  d->has_variational =
    integrate_return(&p, d, intervals, stride, ups, dtm, 0, &a) &&
    integrate_return(&p, d, intervals, stride, ups, dtm, 1, &b) &&
    compare_returns(&p, d, &a, &b);
  active = NULL;
  for (int i = 0; i < NAutoPar; ++i) constants[Auto_index_to_array[i]] = saved[i];
  memcpy(variables, before, states);
  free(before);
  free(p.scratch);
}
