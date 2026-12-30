/*
 * Local double-zero test for a planar XPPAUT Hopf curve.
 *
 * The diagram supplies a direction and a local scale, not a BT label.
 * Extrapolate in omega^2 on two nested intervals. Then call XPPAUT's
 * rooter on (f1,f2,tr J,det J) at three differentiation scales.
 * Keep the original solution, labels, parameters and stop records intact.
 */
#include <float.h>
#include <math.h>
#include <string.h>

#include "xppe.h"
#include "xppe_internal.h"
#include "auto_scope.h"
#include "auto_nox.h"
#include "xpplim.h"
#include "gear.h"
#include "my_rhs.h"

extern int NAutoPar, NUPAR, Auto_index_to_array[8], FIX_VAR;
extern double constants[], variables[];
extern int (*rhs)();

typedef struct {
  double seed[4], scale[4], h, rate, distance;
  int p, q, invalid;
} equation;

typedef struct {
  double value[4], residual[4], norm, regularity, q[2], a, b;
} solution;

/* rooter calls rhs through a per-engine global. Restore both on all exits. */
static equation *active;

static int finite_vector(const double *x, int n) {
  for (int i = 0; i < n; ++i) if (!isfinite(x[i])) return 0;
  return 1;
}

static double distance4(const double *x, const double *y, const double *scale) {
  double v = 0;
  for (int i = 0; i < 4; ++i) v = fmax(v, fabs(x[i]-y[i])/scale[i]);
  return v;
}

static int coordinates(const DIAGRAM *d, double *z, double *omega2) {
  if (d->ibr <= 0 || d->flag2 != XPPE_AUTO_HOPF_CURVE ||
      d->itp % 10 == -9 || !isfinite(d->per) || !(d->per > 0) ||
      d->icp1 < 0 || d->icp2 < 0 || d->icp1 >= NAutoPar ||
      d->icp2 >= NAutoPar || d->icp1 == d->icp2 ||
      !finite_vector(d->par, NAutoPar) || !finite_vector(d->u0, 2)) return 0;
  double omega = 6.2831853071795864769 / d->per;
  *omega2 = omega * omega;
  z[0] = d->u0[0]; z[1] = d->u0[1];
  z[2] = d->par[d->icp1]; z[3] = d->par[d->icp2];
  return isfinite(*omega2) && *omega2 > 0;
}

/* J is row major. Centered fourth-order differences limit bias in det J
   as the Hopf frequency falls. Sample only the qualified pure planar RHS. */
static int evaluate(const equation *e, const double *z, double *g, double *j) {
  double x[2] = {z[0], z[1]};
  if (!finite_vector(z, 4)) return 0;
  constants[e->p] = z[2];
  constants[e->q] = z[3];
  my_rhs(0., x, g, 2);
  for (int k = 0; k < 2; ++k) {
    double h = e->h * e->scale[k], a[2], b[2], c[2], d[2];
    x[k] = z[k] - 2*h; my_rhs(0., x, a, 2);
    x[k] = z[k] - h;   my_rhs(0., x, b, 2);
    x[k] = z[k] + h;   my_rhs(0., x, c, 2);
    x[k] = z[k] + 2*h; my_rhs(0., x, d, 2);
    x[k] = z[k];
    for (int i = 0; i < 2; ++i)
      j[2*i+k] = (8*(c[i]-b[i]) - (d[i]-a[i])) / (12*h);
  }
  g[2] = j[0]+j[3]; g[3] = j[0]*j[3]-j[1]*j[2];
  return finite_vector(g, 4) && finite_vector(j, 4);
}

static double norm_j(const double *j) {
  return fmax(fabs(j[0])+fabs(j[1]), fabs(j[2])+fabs(j[3]));
}

/* Exclude parameter-slot changes, restarted or reversed runs, failed rows
   and flat or increasing frequencies. Require a factor four in omega^2,
   at least six intervals and two consistent local predictions. */
static int predict(const DIAGRAM *d, equation *e, double *data) {
  double anchor[4], w, wide[4], current, g[4], j[4];
  int intervals = 0, narrow = 0;
  if (!coordinates(d, anchor, &w)) return 0;
  for (int i = 0; i < 4; ++i) e->scale[i] = fmax(1., fabs(anchor[i]));
  e->h = 0.00025;
  if (!evaluate(e, anchor, g, j)) return 0;
  e->rate = norm_j(j);
  if (!(e->rate > 0) || !isfinite(e->rate) || !isfinite(e->rate*e->rate)) return 0;
  current = w;
  const DIAGRAM *row = d;
  for (;;) {
    double z[4], s;
    if (!coordinates(row, z, &s) || row->ibr != d->ibr ||
        row->icp1 != d->icp1 || row->icp2 != d->icp2) return 0;
    for (int k = 0; k < NAutoPar; ++k)
      if (k != d->icp1 && k != d->icp2 && row->par[k] != d->par[k]) return 0;
    if (intervals && !(s > current)) return 0;
    current = s;
    if (!intervals || (!narrow && s >= 2*w) || s >= 4*w) {
      /* Check the equation, trace and frequency at all three anchors.
         A fit to a large period alone cannot identify a Hopf curve. */
      if (!evaluate(e, z, g, j) || fmax(fabs(g[0]),fabs(g[1])) > 2e-6*e->rate ||
          fabs(g[2]) > 2e-5*e->rate || !(g[3] > 0) ||
          fabs(g[3]-s) > 0.01*s || s < 1e-9*e->rate*e->rate) return 0;
      if (intervals) {
        if ((!narrow && s >= 4*w) || s > 6*w) return 0;
        double *p = narrow ? wide : e->seed;
        for (int i = 0; i < 4; ++i) p[i] = anchor[i]+(anchor[i]-z[i])*(w/(s-w));
        if (!finite_vector(p, 4)) return 0;
        if (narrow) break;
        narrow = intervals;
      }
    }
    const DIAGRAM *prev = row->prev;
    if (!prev || prev->termination || fabs((double)row->ntot) != fabs((double)prev->ntot)+1.) return 0;
    row = prev;
    ++intervals;
  }
  e->distance = distance4(anchor, e->seed, e->scale);
  double spread = distance4(e->seed, wide, e->scale);
  if (intervals < 6 || narrow < 2 || !(e->distance > 1e-10) ||
      e->distance > .15 || spread > .4*e->distance) return 0;
  memcpy(data + XPPE_DZ_SEED_X, e->seed, sizeof e->seed);
  data[XPPE_DZ_OMEGA] = sqrt(w);
  data[XPPE_DZ_ROWS] = intervals+1;
  data[XPPE_DZ_PREDICTION_SPREAD] = spread;
  return 1;
}

/* XPPAUT's finite-difference Newton step is relative to each coordinate.
   Shift the predictor to (1,1,1,1) so that a zero state or parameter also
   gets a useful perturbation. Limit the corrector to the local tail. */
static int augmented(double t, double *z, double *g, int n) {
  equation *e = active;
  double value[4], j[4];
  (void)t;
  if (n != 4) return 0;
  for (int i = 0; i < 4; ++i) value[i] = e->seed[i]+(z[i]-1.)*e->scale[i];
  if (e->invalid || distance4(value, e->seed, e->scale) > e->distance + 1e-4 ||
      !evaluate(e, value, g, j)) {
    e->invalid = 1;
    memset(g, 0, 4*sizeof(double));
    return 0;
  }
  g[0] /= e->rate * e->scale[0]; g[1] /= e->rate * e->scale[1];
  g[2] /= e->rate; g[3] /= e->rate * e->rate;
  if (!finite_vector(g, 4)) {
    e->invalid = 1;
    memset(g, 0, 4*sizeof(double));
    return 0;
  }
  return 1;
}

/* Reciprocal infinity condition number of the scaled augmented Jacobian.
   Use the same XPPAUT LU routines as rooter to solve for each column. */
static double regularity(double *m) {
  double norm = 0, inverse = 0, sums[4] = {0};
  int pivot[4], info;
  if (!finite_vector(m, 16)) return 0;
  for (int i = 0; i < 4; ++i) {
    double sum = 0;
    for (int j = 0; j < 4; ++j) sum += fabs(m[4*i+j]);
    norm = fmax(norm, sum);
  }
  sgefa(m, 4, 4, pivot, &info);
  if (info != -1) return 0;
  for (int k = 0; k < 4; ++k) {
    double b[4] = {0};
    b[k] = 1.;
    sgesl(m, 4, 4, pivot, b, 0);
    if (!finite_vector(b, 4)) return 0;
    for (int i = 0; i < 4; ++i) sums[i] += fabs(b[i]);
  }
  for (int i = 0; i < 4; ++i) inverse = fmax(inverse, sums[i]);
  return norm > 0 && inverse > 0 ? 1./(norm*inverse) : 0.;
}

static int solve(equation *e, double h, solution *r) {
  double work[4*4+5*4], point[4] = {1.,1.,1.,1.}, j[4], residual[4];
  int ierr;
  int (*saved_rhs)() = rhs;
  e->h = h;
  active = e;
  rhs = augmented;
  rooter(point, 2e-10, 1e-5, .25, work, &ierr, 20, 4);
  rhs = saved_rhs;
  active = NULL;
  if (ierr || e->invalid || !finite_vector(point, 4)) return 0;
  for (int i = 0; i < 4; ++i) r->value[i] = e->seed[i]+(point[i]-1.)*e->scale[i];
  if (distance4(r->value, e->seed, e->scale) > .4*e->distance+1e-9 ||
      !evaluate(e, r->value, r->residual, j)) return 0;
  r->norm = norm_j(j);
  if (!isfinite(r->norm) || r->norm < .01*e->rate ||
      fabs(r->residual[0]) > 1e-8*e->rate*e->scale[0] ||
      fabs(r->residual[1]) > 1e-8*e->rate*e->scale[1] ||
      fabs(r->residual[2]) > 1e-8*e->rate ||
      fabs(r->residual[3]) > 1e-8*e->rate*e->rate) return 0;

  /* A nonzero nilpotent 2x2 J has rank one. Take the unit null vector
     perpendicular to the larger row, oriented by its largest component. */
  int k = hypot(j[0],j[1]) >= hypot(j[2],j[3]) ? 0 : 2;
  double mag = hypot(j[k],j[k+1]);
  r->q[0] = -j[k+1]/mag;
  r->q[1] = j[k]/mag;
  if (r->q[fabs(r->q[0]) >= fabs(r->q[1]) ? 0 : 1] < 0) {
    r->q[0] *= -1.; r->q[1] *= -1.;
  }
  if (!finite_vector(r->q, 2) ||
      fabs(j[0]*r->q[0]+j[1]*r->q[1]) > 1e-7*r->norm ||
      fabs(j[2]*r->q[0]+j[3]*r->q[1]) > 1e-7*r->norm) return 0;

  /* The Jordan form [[0,1],[0,0]] gives a=-D_q(det J)/2 and
     b=D_q(tr J) for the quadratic coefficients, with J q1=q.
     Use central differences of the augmented equations for regularity
     too: the forward derivative from a Newton step can give a spurious
     nonzero pivot in a singular unfolding. */
  double matrix[16], plus[4], minus[4], left[4], right[4];
  for (int col = 0; col <= 4; ++col) {
    for (int i = 0; i < 4; ++i) {
      double delta = col == 4 ? (i < 2 ? h*r->q[i] : 0.) : (i == col ? h*e->scale[i] : 0.);
      left[i] = r->value[i]-delta;
      right[i] = r->value[i]+delta;
    }
    if (!evaluate(e, left, minus, j) || !evaluate(e, right, plus, j)) return 0;
    for (int i = 0; i < 4; ++i) residual[i] = (plus[i]-minus[i])/(2*h);
    if (col == 4) {
      r->a = -.5*residual[3]; r->b = residual[2];
    } else {
      for (int i = 0; i < 4; ++i) {
        double scale = i == 3 ? e->rate : (i < 2 ? e->scale[i] : 1.);
        matrix[4*i+col] = residual[i]/(scale*e->rate);
      }
    }
  }
  r->regularity = regularity(matrix);
  return isfinite(r->a) && isfinite(r->b) && isfinite(r->regularity);
}

static double variation(double a, double b, double c) {
  return fmax(fabs(a-b), fmax(fabs(b-c), fabs(a-c)));
}

static int refine(equation *e, double *data) {
  solution r[3], *f = &r[2];
  for (int k = 0; k < 3; ++k)
    if (!solve(e,.001/(1<<k),&r[k])) return 0;
  for (int k = 0; k < 2; ++k) {
    if (r[k].q[0]*f->q[0]+r[k].q[1]*f->q[1] < 0) {
      r[k].a *= -1.; r[k].b *= -1.;
    }
  }
  double spread = fmax(distance4(r[0].value, f->value, e->scale),
                       distance4(r[1].value, f->value, e->scale));
  double noise = 128*DBL_EPSILON/(e->h*e->h);
  double ares = fmax(noise*e->rate*e->rate, 2*variation(r[0].a,r[1].a,f->a));
  double bres = fmax(noise*e->rate, 2*variation(r[0].b,r[1].b,f->b));
  double cres = fmax(1e-8, 2*variation(r[0].regularity,r[1].regularity,f->regularity));
  if (spread > 1e-6 || spread > .05*e->distance) return 0;
  memcpy(data, f->value, sizeof f->value);
  data[XPPE_DZ_CORRECTION] = distance4(e->seed, f->value, e->scale);
  data[XPPE_DZ_STEP_SPREAD] = spread;
  data[XPPE_DZ_RESIDUAL] = fmax(fabs(f->residual[0]),fabs(f->residual[1]));
  data[XPPE_DZ_TRACE] = f->residual[2];
  data[XPPE_DZ_DETERMINANT] = f->residual[3];
  data[XPPE_DZ_J_NORM] = f->norm;
  data[XPPE_DZ_REGULARITY] = f->regularity;
  data[XPPE_DZ_REGULARITY_RESOLUTION] = cres;
  data[XPPE_DZ_QX] = f->q[0]; data[XPPE_DZ_QY] = f->q[1];
  data[XPPE_DZ_A] = f->a; data[XPPE_DZ_B] = f->b;
  data[XPPE_DZ_A_RESOLUTION] = ares; data[XPPE_DZ_B_RESOLUTION] = bres;
  data[XPPE_DZ_CANDIDATE] = f->regularity > cres && fabs(f->a) > ares && fabs(f->b) > bres;
  return finite_vector(data,XPPE_DZ_COUNT);
}

static void restore(const double *params, const double *vars, int n, int (*saved_rhs)()) {
  rhs = saved_rhs;
  active = NULL;
  for (int k = 0; k < NAutoPar; ++k) constants[Auto_index_to_array[k]] = params[k];
  memcpy(variables, vars, n*sizeof(double));
}

int xpps_refine_double_zero(const DIAGRAM *d, double *out, int n) {
  double params[8], vars[MAXODE1], data[XPPE_DZ_COUNT] = {0};
  int nv = 3+FIX_VAR;
  int (*saved_rhs)() = rhs;
  if (!out || n < 0) {
    xppe_set_error("invalid double-zero result buffer", NULL);
    return XPPE_ERR_RANGE;
  }
  if (!d->lab || d->flag2 != XPPE_AUTO_HOPF_CURVE || d->itp % 10 == -9 ||
      d->ibr <= 0 || !xpps_planar_flow_supported() || nv > MAXODE1 ||
      NAutoPar != NUPAR || NAutoPar > 8 || NAutoPar < 2 ||
      d->icp1 < 0 || d->icp2 < 0 || d->icp1 >= NAutoPar ||
      d->icp2 >= NAutoPar || d->icp1 == d->icp2) {
    xppe_set_error("select a labelled, converged point on a smooth planar two-parameter Hopf curve with all parameters saved", NULL);
    return XPPE_ERR_STATE;
  }
  equation e = {0};
  e.p = Auto_index_to_array[d->icp1];
  e.q = Auto_index_to_array[d->icp2];
  memcpy(vars, variables, nv*sizeof(double));
  for (int k = 0; k < NAutoPar; ++k) params[k] = constants[Auto_index_to_array[k]];
  int seeded, ok;
  xppe_begin_call();
  XPPE_GUARD_BEGIN(restore(params, vars, nv, saved_rhs));
  for (int k = 0; k < NAutoPar; ++k) constants[Auto_index_to_array[k]] = d->par[k];
  seeded = predict(d, &e, data);
  ok = seeded && refine(&e, data);
  XPPE_GUARD_END;
  restore(params, vars, nv, saved_rhs);
  xppe_end_call();
  if (!ok) {
    xppe_set_error(seeded ?
        "local double-zero correction unresolved: check model scaling, residuals and parameter independence" :
        "need a longer converged Hopf curve with decreasing frequency and consistent local extrapolations", NULL);
    return XPPE_ERR_NUMERIC;
  }
  if (n > XPPE_DZ_COUNT) n = XPPE_DZ_COUNT;
  memcpy(out, data, n*sizeof(double));
  return n;
}
