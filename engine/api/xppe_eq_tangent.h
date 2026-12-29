/* Check only. All three finite-difference probes can straddle the same
   narrow feature and agree on the wrong side of a stability boundary.
   Follow a tangent through the already compiled, smooth, autonomous XPPAUT
   expressions at the supplied point. This can only widen the uncertainty
   band or veto a verdict. It never supplies the Newton step, the reported
   spectrum or a value to the model. Include only from xppe_eq_check.c. */
#ifndef XPPE_EQ_TANGENT_H
#define XPPE_EQ_TANGENT_H

#include "parserslow.h"

extern int FIX_VAR, NCON, NFUN;
extern int *my_ode[], *ufun[], narg_fun[];
extern double constants[MAXPAR];
extern double (*fun1[50])(double), (*fun2[50])(double, double);

/* Carry first-order roundoff estimates in units of DBL_EPSILON
   through the chain rule. Cancellation can happen in a coefficient
   before differentiation or between two large derivative terms.
   Neither estimate is a rigorous bound. The dependency flag tracks
   all states, even when this particular direction has zero slope. */
typedef struct {
  double value, slope, value_weight, weight;
  int depends;
} EqDual;

/* Along an equilibrium branch, p differentiates a value in direction
   (x'(parameter), 1) and xp differentiates a state partial in the same
   direction. Maintain a second stack only for the explicit crossing
   audit. The original state derivatives and solver never read it. */
typedef struct {
  double p, xp, p_weight, xp_weight;
} EqPath;

static void path_unary(EqDual a, double k, double dk, EqPath *b) {
  EqPath q = *b;
  b->p = k*q.p;
  b->xp = k*q.xp + dk*a.slope*q.p;
  b->p_weight = fabs(b->p) + fabs(k)*q.p_weight;
  b->xp_weight = fabs(b->xp) + fabs(k)*q.xp_weight +
                 fabs(dk)*(fabs(a.slope)*q.p_weight + fabs(q.p)*a.weight);
}

/* smooth_flow has already excluded all other binary operators. */
static int path_binary(int op, EqDual a, EqDual b, EqDual z,
                       EqPath u, EqPath v, EqPath *r) {
  if (op == 0 || op == 1) {
    r->p = op ? u.p-v.p : u.p+v.p;
    r->xp = op ? u.xp-v.xp : u.xp+v.xp;
    r->p_weight = u.p_weight + v.p_weight;
    r->xp_weight = u.xp_weight + v.xp_weight;
  } else if (op == 2) {
    r->p = u.p*b.value + a.value*v.p;
    r->xp = u.xp*b.value + a.slope*v.p + u.p*b.slope + a.value*v.xp;
    r->p_weight = u.p_weight*fabs(b.value) + v.p_weight*fabs(a.value) +
                  fabs(u.p)*b.value_weight + fabs(v.p)*a.value_weight;
    r->xp_weight = u.xp_weight*fabs(b.value) + v.xp_weight*fabs(a.value) +
                   fabs(a.slope)*v.p_weight + fabs(b.slope)*u.p_weight +
                   fabs(u.p)*b.weight + fabs(v.p)*a.weight +
                   fabs(u.xp)*b.value_weight + fabs(v.xp)*a.value_weight;
  } else if (op == 3 && !b.slope && !v.xp) {
    /* Only state-independent denominators. Differentiate z*b = a. */
    r->p = (u.p - z.value*v.p)/b.value;
    r->xp = (u.xp - z.slope*v.p)/b.value;
    r->p_weight = (u.p_weight + fabs(z.value)*v.p_weight + z.value_weight*fabs(v.p)
                   + fabs(r->p)*b.value_weight)/fabs(b.value);
    r->xp_weight = (u.xp_weight + fabs(z.slope)*v.p_weight + z.weight*fabs(v.p)
                    + fabs(r->xp)*b.value_weight)/fabs(b.value);
  } else if (op == 5 && !b.depends && b.value >= 0. && b.value == trunc(b.value)) {
    double n = b.value;
    *r = u;
    path_unary(a, n == 0. ? 0. : n*fun2[5](a.value, n-1.),
               n < 2. ? 0. : n*(n-1.)*fun2[5](a.value, n-2.), r);
    return 0;
  } else return XPPE_EQ_UNSUPPORTED;
  r->p_weight += fabs(r->p);
  r->xp_weight += fabs(r->xp);
  return 0;
}

static int tangent_unary(int op, EqDual a, EqDual *z, EqPath *path) {
  if (op < 0 || !((op <= 14 && op != 9) || op == 21 || op == 22 || op == 25)
      || !fun1[op]) return XPPE_EQ_UNSUPPORTED;
  double x = a.value, y = fun1[op](x), k, dk;
  if (!isfinite(y)) return XPPE_EQ_NUMERIC;
  *z = (EqDual){y, 0, fabs(y), 0, a.depends};
  if (!a.depends && !a.value_weight) return 0;
  /* k is the local derivative. Its sensitivity dk enters only the
     estimate of roundoff carried from the argument into the slope. */
  switch (op) {
    case 0: k = cos(x); dk = -y; break;             /* sin */
    case 1: k = -sin(x); dk = -y; break;            /* cos */
    case 2: k = 1. + y*y; dk = 2.*y*k; break;       /* tan */
    case 3: case 4:                                 /* asin, acos */
      if (fabs(x) >= 1.) return XPPE_EQ_NUMERIC;
      k = (op == 3 ? 1. : -1.) / sqrt(1. - x*x);
      dk = k*x / (1. - x*x);
      break;
    case 5: {                                       /* atan */
      double h = hypot(1., x);
      k = (1. / h) / h;
      dk = -2.*k*x*k;
      break;
    }
    case 6: k = cosh(x); dk = y; break;             /* sinh */
    case 7: {                                       /* tanh */
      double t = exp(-2.*fabs(x));
      k = 4.*t / ((1. + t)*(1. + t));
      dk = -2.*y*k;
      break;
    }
    case 8: k = sinh(x); dk = y; break;             /* cosh */
    case 10: k = y; dk = y; break;                  /* exp */
    case 11: case 12:                               /* log, log10 */
      k = (op == 11 ? 1. : 1. / log(10.)) / x;
      dk = -k / x;
      break;
    case 13:                                        /* sqrt */
      if (y == 0.) return XPPE_EQ_NUMERIC;
      k = .5 / y;
      dk = -.5*k / x;
      break;
    case 14: k = -1.; dk = 0.; break;              /* negation */
    case 21: case 22:                               /* erf, erfc */
      k = (op == 21 ? 2. : -2.) / sqrt(acos(-1.)) * exp(-x*x);
      dk = -2.*k*x;
      break;
    default: return XPPE_EQ_UNSUPPORTED;            /* lgamma */
  }
  if (path) path_unary(a, k, dk, path);
  z->slope = k * a.slope;
  z->value_weight += fabs(k) * a.value_weight;
  z->weight = fabs(k) * a.weight + DBL_MIN * fabs(a.slope);
  if (a.value_weight && a.slope) z->weight += fabs(dk * a.slope) * a.value_weight;
  return 0;
}

static int tangent_binary(int op, EqDual a, EqDual b, EqDual *z) {
  double x = a.value, y = b.value, dx, dy, ex, ey;
  z->depends = a.depends || b.depends;
  switch (op) {
    case 0: case 1:
      z->value = op == 0 ? x + y : x - y;
      z->slope = op == 0 ? a.slope + b.slope : a.slope - b.slope;
      z->value_weight = a.value_weight + b.value_weight + fabs(x) + fabs(y);
      z->weight = a.weight + b.weight + fabs(z->slope);
      return 0;
    case 2:
      z->value = x * y;
      dx = y;
      dy = x;
      ex = b.value_weight;
      ey = a.value_weight;
      break;
    case 3: {
      /* XPPAUT substitutes DOUB_EPS at zero. There is no local derivative
         to certify there. Avoid squaring a small denominator elsewhere. */
      if (y == 0.) return XPPE_EQ_NUMERIC;
      z->value = x / y;
      z->slope = (a.slope - z->value * b.slope) / y;
      z->value_weight = fabs(z->value) +
          (a.value_weight + fabs(z->value)*b.value_weight) / fabs(y);
      z->weight = fabs(z->slope) + (DBL_MIN + a.weight + fabs(z->value)*b.weight +
          fabs(b.slope)*z->value_weight + fabs(z->slope)*b.value_weight) / fabs(y);
      return 0;
    }
    case 4: {                                       /* atan2 */
      double r = hypot(x, y);
      if (r == 0. || !isfinite(r) || (x == 0. && y < 0. && a.depends))
        return XPPE_EQ_NUMERIC;
      z->value = fun2[op](x, y);
      dx = (y / r) / r;
      dy = -(x / r) / r;
      double dr = fabs(x / r)*a.value_weight + fabs(y / r)*b.value_weight;
      ex = (b.value_weight / r + 2.*fabs(dx)*dr) / r;
      ey = (a.value_weight / r + 2.*fabs(dy)*dr) / r;
      break;
    }
    case 5: {                                       /* pow */
      if (x <= 0. && (b.depends || (a.depends && y != trunc(y))))
        return XPPE_EQ_NUMERIC;
      z->value = fun2[op](x, y);
      dx = y == 0. ? 0. : y * fun2[op](x, y - 1.);
      dy = x > 0. ? z->value * log(x) : 0.;
      ex = (x == 0. ? (y == 2. ? 2. : 0.) : fabs((y - 1.)*dx / x)) * a.value_weight;
      ey = 0.;
      if (x > 0.) {
        double mixed = fabs(fun2[op](x, y - 1.) + dx * log(x));
        ex += mixed * b.value_weight;
        ey = mixed * a.value_weight + fabs(dy * log(x)) * b.value_weight;
      }
      break;
    }
    default: return XPPE_EQ_UNSUPPORTED;
  }
  /* ex and ey estimate variation in the partial derivatives dx and dy. */
  z->slope = dx * a.slope + dy * b.slope;
  z->value_weight = fabs(z->value) + fabs(dx)*a.value_weight + fabs(dy)*b.value_weight;
  z->weight = fabs(z->slope) + fabs(dx)*a.weight + fabs(dy)*b.weight +
              (ex + DBL_MIN)*fabs(a.slope) + (ey + DBL_MIN)*fabs(b.slope);
  return 0;
}

/* As in parserslow2.c, with a private stack. Keep arguments in their
   original order below the callee's operands. The same depth and work
   limits as xppe_static_dynamics apply across the expression tree. */
enum { EQ_STACK = 200 };
typedef struct {
  int budget, parameter;
  EqPath *path;
  EqDual stack[EQ_STACK];
  EqDual vars[];
} EqDirection;

static int tangent_expr(EqDirection *d, const int *pc, int last, int depth,
                        int base, int nargs, EqDual *out, EqPath *along) {
  int sp = base;
  EqPath *path = d->path;
  if (!pc || depth > 16 || base < 0 || base >= EQ_STACK || nargs > base)
    return XPPE_EQ_UNSUPPORTED;
  while (--d->budget > 0) {
    int word = *pc++, type = word / MAXTYPE, index = word % MAXTYPE;
    EqDual z;
    EqPath w = {0};
    int rc = 0;
    if (word < 0) return XPPE_EQ_UNSUPPORTED;
    if (word == ENDEXP || word == ENDFUN) {
      if (sp != base + 1 || (word == ENDEXP ? nargs >= 0 :
          nargs < 0 || *pc != nargs || pc[1] != ENDEXP)) return XPPE_EQ_UNSUPPORTED;
      *out = d->stack[base];
      if (path) *along = path[base];
      return 0;
    }
    if (word == NUMSYM) {
      int words[2] = {pc[1], pc[0]};
      _Static_assert(sizeof(words) == sizeof(double), "XPPAUT numeric token size");
      z = (EqDual){0};
      memcpy(&z.value, words, sizeof z.value);
      pc += 2;
    } else if (type == CONTYPE && index < NCON && index < MAXPAR) {
      z = (EqDual){constants[index], 0, 0, 0, 0};
      if (path && index == d->parameter) {
        z.depends = 1;
        w.p = w.p_weight = 1.;
      }
    } else if (type == VARTYPE && index >= 1 && index <= last) {
      z = d->vars[index];
      if (path) w = path[EQ_STACK+index];
    } else if (type == USTACKTYPE && index < nargs) {
      z = d->stack[base - nargs + index];
      if (path) w = path[base - nargs + index];
    } else if (type == UFUNTYPE && index < NFUN && index < MAXUFUN) {
      int count = *pc++;
      if (count < 0 || count > MAXARG || count > sp - base || count != narg_fun[index])
        return XPPE_EQ_UNSUPPORTED;
      rc = tangent_expr(d, ufun[index], last, depth+1, sp, count, &z, &w);
      sp -= count;
    } else if (type == FUN1TYPE && sp > base) {
      --sp;
      if (path) w = path[sp];
      rc = tangent_unary(index, d->stack[sp], &z, path ? &w : NULL);
    } else if (type == FUN2TYPE && sp >= base + 2) {
      sp -= 2;
      rc = tangent_binary(index, d->stack[sp], d->stack[sp+1], &z);
      if (!rc && path)
        rc = path_binary(index, d->stack[sp], d->stack[sp+1], z, path[sp], path[sp+1], &w);
    } else return XPPE_EQ_UNSUPPORTED;
    if (rc) return rc;
    /* Even an apparent zero can come from underflow. One subnormal
       spacing (EPSILON * MIN) can be amplified by a later operation.
       Reject cancellation that loses the entire scaled value before
       applying another, possibly nonlinear, transformation. */
    if (type == FUN1TYPE || type == FUN2TYPE) {
      z.value_weight += DBL_MIN;
      z.weight += DBL_MIN;
    }
    if (!isfinite(z.value) || !isfinite(z.slope) || !isfinite(z.weight) ||
        !isfinite(z.value_weight) || DBL_EPSILON * z.value_weight >= scale(z.value))
      return XPPE_EQ_NUMERIC;
    if (sp >= EQ_STACK) return XPPE_EQ_UNSUPPORTED;
    if (path) {
      if (!isfinite(w.p) || !isfinite(w.xp) || !isfinite(w.p_weight) || !isfinite(w.xp_weight)
          || sqrt(DBL_EPSILON)*w.p_weight > scale(w.p)
          || sqrt(DBL_EPSILON)*w.xp_weight > scale(w.xp)) return XPPE_EQ_NUMERIC;
      path[sp] = w;
    }
    d->stack[sp++] = z;
  }
  return XPPE_EQ_UNSUPPORTED;
}

size_t xppe_tangent_bytes(int n) {
  if (n < 1 || n >= MAXODE1 || FIX_VAR < 0 || FIX_VAR >= MAXODE1 - n) return 0;
  return sizeof(EqDirection) + sizeof(EqDual) * (size_t)(n + FIX_VAR + 1);
}

int xppe_tangent_at(void *workspace, int n, const double *x, const double *f,
                    double *a, double *noise) {
  if (!workspace || !xppe_tangent_bytes(n) || !fun2[4] || !fun2[5])
    return XPPE_EQ_UNSUPPORTED;
  int last = n + FIX_VAR, rc = 0;
  EqDirection *d = workspace;
  d->path = NULL;
  for (int j = 0; j < n; ++j) {
    d->budget = 65536;
    for (int i = 0; i < n; ++i)
      d->vars[i+1] = (EqDual){x[i], i == j, 0, i == j, 1};
    /* As in my_rhs, evaluate fixed expressions first in declaration order. */
    for (int i = n; i < last; ++i) {
      rc = tangent_expr(d, my_ode[i], i, 0, 0, -1, &d->vars[i+1], NULL);
      if (rc) goto done;
    }
    for (int i = 0; i < n; ++i) {
      EqDual z;
      rc = tangent_expr(d, my_ode[i], last, 0, 0, -1, &z, NULL);
      if (rc) goto done;
      if (z.value != f[i]) {
        rc = XPPE_EQ_NUMERIC;
        goto done;
      }
      a[i*n+j] = z.slope;
      noise[i] += DBL_EPSILON * z.weight * (scale(x[j]) / scale(x[i]));
    }
  }
done:
  return rc;
}

/* On a regular equilibrium, J*x' = -f_p. Propagate this tangent through
   the same expressions a second time to obtain J' = f_xp + f_xx x'.
   No parameter offsets enter these derivatives. */
int xppe_branch_tangent(void *workspace, int n, int parameter, const double *x,
                        const double *f, const double *a, double *da) {
  if (!workspace || !xppe_tangent_bytes(n) || n > XPPE_EQ_CHECK_MAX ||
      parameter < 0 || parameter >= NCON || parameter >= MAXPAR)
    return XPPE_EQ_UNSUPPORTED;
  int last = n + FIX_VAR, rc = 0;
  EqDirection *d = workspace;
  EqPath *path = calloc((size_t)(EQ_STACK + last + 1), sizeof(EqPath));
  if (!path) return XPPE_EQ_NUMERIC;
  d->path = path;
  d->parameter = parameter;
  double velocity[XPPE_EQ_CHECK_MAX] = {0};
  for (int j = -1; j < n; ++j) {
    d->budget = 65536;
    for (int i = 0; i < n; ++i) {
      d->vars[i+1] = (EqDual){x[i], i == j, 0, i == j, 1};
      path[EQ_STACK+i+1] = (EqPath){velocity[i], 0, fabs(velocity[i]), 0};
    }
    for (int i = n; i < last; ++i) {
      rc = tangent_expr(d, my_ode[i], i, 0, 0, -1, &d->vars[i+1], &path[EQ_STACK+i+1]);
      if (rc) goto done;
    }
    for (int i = 0; i < n; ++i) {
      EqDual z;
      EqPath w;
      rc = tangent_expr(d, my_ode[i], last, 0, 0, -1, &z, &w);
      if (rc) goto done;
      if (z.value != f[i] || (j >= 0 && z.slope != a[i*n+j])) {
        rc = XPPE_EQ_NUMERIC;
        goto done;
      }
      if (j < 0) velocity[i] = -w.p;
      else da[i*n+j] = w.xp;
    }
    if (j < 0) {
      double lu[XPPE_EQ_CHECK_MAX * XPPE_EQ_CHECK_MAX], b[XPPE_EQ_CHECK_MAX];
      int pivots[XPPE_EQ_CHECK_MAX], info;
      for (int i = 0; i < n; ++i) {
        b[i] = velocity[i] / scale(x[i]);
        for (int k = 0; k < n; ++k)
          lu[i*n+k] = a[i*n+k] * (scale(x[k])/scale(x[i]));
      }
      sgefa(lu, n, n, pivots, &info);
      if (info != -1) { rc = XPPE_EQ_CONDITION; goto done; }
      sgesl(lu, n, n, pivots, b, 0);
      for (int i = 0; i < n; ++i) {
        velocity[i] = b[i] * scale(x[i]);
        if (!isfinite(velocity[i])) { rc = XPPE_EQ_NUMERIC; goto done; }
      }
    }
  }
done:
  d->path = NULL;
  free(path);
  return rc;
}

static int eq_tangent(int n, const double *x, const double *f, double *a, double *noise) {
  size_t size = xppe_tangent_bytes(n);
  if (!size) return XPPE_EQ_UNSUPPORTED;
  void *d = malloc(size);
  if (!d) {
    xppe_set_error("out of memory for the local derivative check", NULL);
    return XPPE_ERR_RANGE;
  }
  int rc = xppe_tangent_at(d, n, x, f, a, noise);
  free(d);
  return rc;
}

#endif
