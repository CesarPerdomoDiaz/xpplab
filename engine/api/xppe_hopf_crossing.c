/* Look for changes in a conjugate pair along a steady AUTO traversal.

   AUTO's fnhbae function selects the complex pair closest to the imaginary
   axis at each step. A different, weakly damped pair can mask the sign
   change. Check the stored rows without modifying the solver or adding
   labels. An explicit second operation follows the equilibrium between
   those rows, with XPPAUT's rooter and independent Jacobian checks. */
#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "xppe.h"
#include "xppe_internal.h"
#include "auto_nox.h"
#include "auto_scope.h"
#include "xpplim.h"
#include "gear.h"

extern int NODE, FIX_VAR, NAutoPar, Auto_index_to_array[8];
extern double constants[], variables[];

#define LIMIT XPPE_HC_MAX_STATES
_Static_assert(LIMIT <= XPPE_EQ_CHECK_MAX, "all crossing states must fit the equilibrium check");
#define WINDOW 4
#define RATE_FLOOR (8. * sqrt(DBL_EPSILON))

typedef struct {
  double rate, phase, companion, spacing;
} Mode;

typedef struct {
  const DIAGRAM *left, *right;
  Mode first, last;
  int pairs, label;
  double native, companion;
} Crossing;

static int equilibrium_row(const DIAGRAM *p) {
  /* EQ1=9 in auto_nox.c. In particular DI1 is a discrete map. */
  if (!p || p->calc != 9 || p->flag2 || p->ibr <= 0 || p->itp % 10 == -9 ||
      p->icp1 < 0 || p->icp1 >= NAutoPar || !isfinite(p->par[p->icp1])) return 0;
  for (int i = 0; i < NODE; ++i) {
    double r = hypot(p->evr[i], p->evi[i]);
    if (!(r > 0) || !isfinite(r) || !isfinite(p->u0[i])) return 0;
  }
  return 1;
}

static int adjacent(const DIAGRAM *p, const DIAGRAM *q) {
  if (!equilibrium_row(p) || p->index + 1 != q->index ||
      p->ibr != q->ibr || p->icp1 != q->icp1 ||
      llabs((long long)p->ntot) + 1 != llabs((long long)q->ntot) ||
      (p->termination && p->termination[0])) return 0;
  for (int k = 0; k < NAutoPar; ++k)
    if (k != p->icp1 && p->par[k] != q->par[k]) return 0;
  return 1;
}

/* send_eigen saves exp(lambda). Log modulus is the growth rate. The
   angle is folded. Do not equate it to the frequency of the ODE here. */
static double angle(const DIAGRAM *p, int i) {
  return atan2(p->evi[i], p->evr[i]);
}

static int mode_at(const DIAGRAM *p, int k, Mode *m) {
  const double re = p->evr[k], im = p->evi[k];
  double modulus = hypot(re, im);
  if (!(im > RATE_FLOOR * modulus)) return 0;
  m->rate = log(modulus);
  m->phase = angle(p, k);
  m->companion = m->spacing = INFINITY;
  int conjugate = 0;
  for (int j = 0; j < NODE; ++j) {
    if (j == k) continue;
    if (!conjugate && hypot(p->evr[j]-re, p->evi[j]+im) <= RATE_FLOOR * modulus) {
      conjugate = 1;
      continue;
    }
    if (p->evi[j] > 0.)
      m->spacing = fmin(m->spacing, fabs(angle(p, j)-m->phase));
    m->companion = fmin(m->companion, fabs(log(hypot(p->evr[j], p->evi[j]))));
  }
  return conjugate;
}

/* Require reciprocal nearest angles, with a separation from other
   candidates. A close collision or a large frequency jump needs a
   smaller continuation step. Never guess which pair crossed there. */
static int nearest(const DIAGRAM *p, double phase) {
  double first = INFINITY, second = INFINITY;
  int k = -1;
  for (int i = 0; i < NODE; ++i) {
    if (p->evi[i] <= 0) continue;
    double distance = fabs(angle(p, i) - phase);
    if (distance < first) {
      second = first;
      first = distance;
      k = i;
    } else second = fmin(second, distance);
  }
  if (k < 0 || first > .5 * phase || first + RATE_FLOOR >= second) return -1;
  return k;
}

static int window(const DIAGRAM *d, Crossing *c) {
  if (NODE < 2 || NODE > LIMIT || !equilibrium_row(d)) return 0;
  const int slot = d->icp1;
  for (int k = 0; k < NODE; ++k) {
    Mode right;
    if (!mode_at(d, k, &right) || fabs(right.rate) <= RATE_FLOOR) continue;
    const DIAGRAM *q = d;
    Mode current = right;
    double gap = right.companion;
    int j = k, direction = 0;
    for (int span = 1; span <= WINDOW; ++span) {
      const DIAGRAM *p = q->prev;
      if (!adjacent(p, q)) break;
      double delta = q->par[slot] - p->par[slot];
      if (!isfinite(delta) || !delta || (direction && delta * direction <= 0.)) break;
      direction = delta > 0 ? 1 : -1;
      int i = nearest(p, current.phase);
      Mode left;
      if (i < 0 || !mode_at(p, i, &left) || nearest(q, left.phase) != j) break;
      gap = fmin(gap, left.companion);
      if (fabs(left.rate) > RATE_FLOOR) {
        if ((left.rate < 0.) != (right.rate < 0.) && ++c->pairs == 1) {
          c->left = p;
          c->right = d;
          c->first = left;
          c->last = right;
          c->native = NAN;
          c->companion = gap;
          for (const DIAGRAM *s = d; s; s = s->prev) {
            if (s->lab > 0 && s->itp % 10 == 3) {
              c->label = s->lab;
              c->native = s->par[slot];
            }
            if (s == p) break;
          }
        }
        break;
      }
      /* Only bridge a few adjacent, measured, near-axis points. */
      q = p;
      current = left;
      j = i;
    }
  }
  return c->pairs;
}

typedef struct {
  double parameter, x[LIMIT], rate, omega, band, residual, rcond, gap;
  int outside;
} Sample;

typedef struct {
  const Crossing *crossing;
  void *scratch;
  int calls, fatal;
  const char *why;
} Check;

static int fail(Check *check, const char *reason) {
  check->why = reason;
  return 0;
}

/* No nested guards. Each API analysis installs and removes its own
   exit trap. A guard for rooter ends before a derivative is requested. */
static int correct(double *x, double limit) {
  int ierr = 1;
  double work[LIMIT * LIMIT + 5 * LIMIT];
  XPPE_GUARD_BEGIN((void)0);
  rooter(x, 1e-12, 1e-5, limit, work, &ierr, 16, NODE);
  XPPE_GUARD_END;
  return ierr ? XPPE_ERR_NUMERIC : XPPE_OK;
}

static int ok(Check *check, int rc) {
  if (rc == XPPE_OK) return 1;
  if (rc == XPPE_ERR_FATAL) check->fatal = 1;
  return 0;
}

static int sample(Check *check, double parameter, Sample *s) {
  const Crossing *c = check->crossing;
  const DIAGRAM *l = c->left, *r = c->right;
  int slot = l->icp1;
  double t = (parameter - l->par[slot]) / (r->par[slot] - l->par[slot]);
  double guess[LIMIT], radius = 0., max_change = 0.;
  if (t < 0 || t > 1 || !isfinite(t)) return fail(check, "outside the measured bracket");
  ++check->calls;
  s->parameter = parameter;
  constants[Auto_index_to_array[slot]] = parameter;
  for (int i = 0; i < NODE; ++i) {
    double delta = r->u0[i] - l->u0[i];
    s->x[i] = guess[i] = (1.-t)*l->u0[i] + t*r->u0[i];
    if (!isfinite(guess[i]) || !isfinite(delta)) return fail(check, "nonfinite state interpolation");
    radius = fmax(radius, fabs(delta) + 1e-5 * fmax(1., fabs(guess[i])));
    max_change = fmax(max_change, fabs(delta) / fmax(1., fabs(guess[i])));
  }
  if (!ok(check, correct(s->x, radius))) return fail(check, "equilibrium correction failed");
  for (int i = 0; i < NODE; ++i) {
    double moved = fabs(s->x[i]-guess[i]) / fmax(1., fabs(guess[i]));
    if (!isfinite(moved) || moved > 1e-5 + t*(1.-t)*max_change)
      return fail(check, "corrected state leaves the local branch");
  }

  /* Compare the compiled equation tangent with a Ridders linearization
     and two repeated difference scales. Keep the latter's independent
     warning band and conditioning checks, allowing the one neutral pair
     we are trying to locate. */
  double f[LIMIT], a[LIMIT*LIMIT], noise[LIMIT] = {0};
  double rr[LIMIT], ri[LIMIT], re[LIMIT], im[LIMIT], evidence[XPPE_EQ_EVIDENCE];
  if (!ok(check, xppe_rhs(0., s->x, f)) ||
      xppe_tangent_at(check->scratch, NODE, s->x, f, a, noise) != XPPE_OK ||
      !ok(check, xppe_eigenvalues(NODE, a, rr, ri)) ||
      !ok(check, xppe_equilibrium_check(s->x, rr, ri, re, im, evidence, XPPE_EQ_EVIDENCE)))
    return fail(check, "independent Jacobians unavailable");
  int flags = (int)evidence[XPPE_EQ_FLAGS];
  if (flags & ~(XPPE_EQ_NEUTRAL | XPPE_EQ_DISAGREE))
    return fail(check, "ill-conditioned, clustered or unsupported equilibrium spectrum");
  s->residual = evidence[XPPE_EQ_SCALED_RESIDUAL];
  s->band = evidence[XPPE_EQ_BAND];
  s->rcond = evidence[XPPE_EQ_RCOND];
  if (!(s->residual <= 1e-10) || !(s->rcond > 0) || !(s->band > 0) || !isfinite(s->band))
    return fail(check, "equilibrium residual or band unresolved");
  double phase = (1.-t)*c->first.phase + t*c->last.phase;
  double first = INFINITY, second = INFINITY;
  int k = -1;
  for (int i = 0; i < NODE; ++i) {
    if (im[i] <= 0) continue;
    double distance = fabs(im[i]-phase);
    if (distance < first) {
      second = first;
      first = distance;
      k = i;
    } else second = fmin(second, distance);
  }
  /* A second frequency can move into the original pair's place
     between the measured endpoints. Stay within half the separation
     from its nearest endpoint competitor and require a unique match. */
  double separation = fmin(c->first.spacing, c->last.spacing);
  if (k < 0 || first > .5 * phase || 2.*(first + s->band) >= separation ||
      2.*(first + s->band) >= second ||
      im[k] <= s->band || im[k] + s->band >= acos(-1.))
    return fail(check, "frequency is folded, nearly real or ambiguous");
  s->rate = re[k];
  s->omega = im[k];
  s->outside = 0;
  s->gap = INFINITY;
  int found = 0;
  for (int i = 0; i < NODE; ++i) {
    if (i == k) continue;
    if (!found && im[i] < 0 && hypot(re[i]-re[k], im[i]+im[k]) <= s->band) {
      found = 1;
      continue;
    }
    s->gap = fmin(s->gap, fabs(re[i]));
    if (re[i] > 0) ++s->outside;
  }
  if (!found) return fail(check, "conjugate mode not resolved");
  if (!(s->gap > s->band)) return fail(check, "another mode is too close to the imaginary axis");
  if (fabs(s->rate) > s->band && (flags & XPPE_EQ_DISAGREE))
    return fail(check, "independent spectral signs disagree");
  return 1;
}

static int endpoint(const Mode *mode, const Sample *s) {
  return fabs(s->rate) > s->band && (s->rate > 0.) == (mode->rate > 0.) &&
         hypot(s->rate - mode->rate, s->omega - mode->phase) <= 8. * s->band;
}

/* Evaluate a simple eigenvalue of the tangent pencil J+t*J'. Unlike
   stepping the continuation parameter, this cannot step over a narrow
   parameter dependence in the model. Check identity at both offsets. */
static int pencil_rate(Check *check, const Sample *s, const double *a, const double *da,
                       double t, double *rate) {
  double test[LIMIT*LIMIT], re[LIMIT], im[LIMIT];
  for (int i = 0; i < NODE*NODE; ++i) {
    test[i] = a[i] + t*da[i];
    if (!isfinite(test[i])) return 0;
  }
  if (!ok(check, xppe_eigenvalues(NODE, test, re, im))) return 0;
  double best = INFINITY, next = INFINITY;
  int k = -1;
  for (int i = 0; i < NODE; ++i) {
    double distance = hypot(re[i]-s->rate, im[i]-s->omega);
    if (distance < best) {
      next = best;
      best = distance;
      k = i;
    } else next = fmin(next, distance);
  }
  if (k < 0 || best > .05*s->omega || best + 2.*s->band >= next || 4.*best >= next)
    return 0;
  *rate = re[k];
  return 1;
}

static int local_slope(Check *check, const Sample *s, double *result) {
  double a[LIMIT*LIMIT], da[LIMIT*LIMIT], f[LIMIT], noise[LIMIT] = {0};
  int parameter = Auto_index_to_array[check->crossing->left->icp1];
  constants[parameter] = s->parameter;
  if (!ok(check, xppe_rhs(0., s->x, f)) ||
      xppe_tangent_at(check->scratch, NODE, s->x, f, a, noise) != XPPE_OK ||
      xppe_branch_tangent(check->scratch, NODE, parameter, s->x, f, a, da) != XPPE_OK)
    return 0;
  if (NODE == 2) {
    /* The only pair is conjugate, so its growth rate is trace(J)/2. */
    *result = .5*da[0] + .5*da[3];
    return isfinite(*result) && fabs(*result) > sqrt(DBL_EPSILON)*fmax(fabs(da[0]), fabs(da[3]));
  }
  double norm = 0., change = 0.;
  for (int i = 0; i < NODE; ++i) {
    double r = 0., dr = 0.;
    for (int j = 0; j < NODE; ++j) {
      double ratio = fmax(1., fabs(s->x[j])) / fmax(1., fabs(s->x[i]));
      r += fabs(a[i*NODE+j])*ratio;
      dr += fabs(da[i*NODE+j])*ratio;
    }
    norm = fmax(norm, r);
    change = fmax(change, dr);
  }
  if (!(norm > 0) || !(change > 0) || !isfinite(norm) || !isfinite(change)) return 0;
  double h = cbrt(DBL_EPSILON) * norm / change, coarse = 0.;
  for (int i = 0; i < 2; ++i, h *= .5) {
    double plus, minus;
    if (!(h > 0.) || !isfinite(h) || !pencil_rate(check, s, a, da, h, &plus) ||
        !pencil_rate(check, s, a, da, -h, &minus) ||
        fabs(plus-minus) <= 256.*DBL_EPSILON*norm) return 0;
    *result = (plus-minus)/(2.*h);
    if (!isfinite(*result) || !*result) return 0;
    if (i && fabs(*result-coarse) > .001*fabs(*result)) return 0;
    coarse = *result;
  }
  return 1;
}

/* Re-solve across the measured interval before trusting a local root.
   A narrow excursion can hide additional crossings or make independent
   Newton corrections land on another equilibrium. Sampling is a veto,
   not a proof of global branch identity between observations. */
static int track_interval(Check *check, const Sample *l, const Sample *r) {
  Sample previous = *l;
  int passed = 0;
  for (int i = 1; i <= 32; ++i) {
    double t = i / 32.;
    Sample current;
    if (i == 32) current = *r;
    else if (!sample(check, (1.-t)*l->parameter + t*r->parameter, &current)) return 0;
    if (current.outside != l->outside)
      return fail(check, "another mode changes stability in the measured interval");
    if (fabs(current.rate) > current.band) {
      if ((current.rate > 0.) == (r->rate > 0.)) passed = 1;
      else if (passed)
        return fail(check, "additional crossings in this interval, reduce the continuation step");
    }
    for (int j = 0; j < NODE; ++j) {
      double magnitude = fmax(1., fmax(fabs(l->x[j]), fabs(r->x[j])));
      double allowance = 1e-5*magnitude + .25*fabs(r->x[j]-l->x[j]);
      if (fabs(current.x[j]-previous.x[j]) > allowance)
        return fail(check, "corrected states do not follow a single local branch");
    }
    previous = current;
  }
  return 1;
}

static int refine(Check *check, double *out) {
  const Crossing *c = check->crossing;
  const int slot = c->left->icp1;
  const double start = c->left->par[slot], end = c->right->par[slot];
  const double floor = 64. * DBL_EPSILON * fmax(1., fmax(fabs(start), fabs(end)));
  Sample l, r, mid;
  if (!sample(check, start, &l) || !sample(check, end, &r)) return 0;
  if (!endpoint(&c->first, &l) || !endpoint(&c->last, &r) || l.outside != r.outside)
    return fail(check, "the fresh endpoint spectra do not isolate this crossing");
  if (!track_interval(check, &l, &r)) return 0;
  double orientation = (r.rate-l.rate)/(end-start);
  int located = 0;
  for (int it = 0; it < 52; ++it) {
    /* Safeguard the secant within two measured, opposite signs. */
    double t = l.rate / (l.rate - r.rate);
    if (t < .1 || t > .9) t = .5;
    double trial = (1.-t)*l.parameter + t*r.parameter;
    if (trial == l.parameter || trial == r.parameter) break;
    if (!sample(check, trial, &mid)) return 0;
    if (mid.outside != l.outside) return fail(check, "a second mode changes stability in the bracket");
    if (fabs(mid.rate) <= fmax(1e-12, 1e-4 * mid.band)) {
      located = 1;
      break;
    }
    if ((mid.rate < 0.) == (l.rate < 0.)) l = mid;
    else r = mid;
  }
  if (!located) return fail(check, "growth rate did not approach zero");
  /* Two broad scales can agree while missing a flat or reversed slope
     near the root. Reconstruct the derivative at the corrected point
     and halve real offsets until the observed signs reach the band. */
  double tangent;
  if (!local_slope(check, &mid, &tangent) || (tangent > 0.) != (orientation > 0.))
    return fail(check, "a transverse crossing is unresolved in the local equation tangent");
  double resolution = fmax(floor, mid.band / fabs(tangent));
  double h = .25 * fmin(fabs(mid.parameter - start), fabs(mid.parameter - end));
  double coarse = 0., slope = 0., spacing = 0.;
  int scales = 0;
  for (int k = 0; k < 52 && h > floor; ++k, h *= .5) {
    Sample a, b;
    if (!sample(check, mid.parameter - h, &a) || !sample(check, mid.parameter + h, &b)) return 0;
    if (a.outside != mid.outside || b.outside != mid.outside)
      return fail(check, "another mode changes stability near the crossing");
    if (fabs(a.rate) <= a.band || fabs(b.rate) <= b.band) break;
    if ((a.rate > 0.) == (b.rate > 0.) || (b.rate > 0.) != (tangent > 0.))
      return fail(check, "a transverse crossing is unresolved as the parameter step shrinks");
    coarse = slope;
    slope = (b.rate-a.rate) / (b.parameter-a.parameter);
    if (!isfinite(slope)) return fail(check, "nonfinite growth rate slope");
    spacing = h;
    ++scales;
  }
  if (scales < 2 || !(spacing <= 4.*resolution) || !isfinite(resolution)
      || fabs(slope-coarse) > .1*fabs(slope) || fabs(slope-tangent) > .01*fabs(tangent))
    return fail(check, "a transverse crossing is unresolved at the local parameter scale");
  out[XPPE_HC_PARAMETER] = mid.parameter;
  out[XPPE_HC_FREQUENCY] = mid.omega;
  out[XPPE_HC_RATE] = mid.rate;
  out[XPPE_HC_BAND] = mid.band;
  out[XPPE_HC_SLOPE] = slope;
  out[XPPE_HC_COARSE] = coarse;
  out[XPPE_HC_SPACING] = spacing;
  out[XPPE_HC_SCALE] = resolution;
  out[XPPE_HC_LOCAL] = tangent;
  out[XPPE_HC_SCALES] = scales;
  out[XPPE_HC_RESIDUAL] = mid.residual;
  out[XPPE_HC_RCOND] = mid.rcond;
  out[XPPE_HC_COMPANION] = isfinite(mid.gap) ? mid.gap : NAN;
  out[XPPE_HC_UNSTABLE_OTHERS] = mid.outside;
  out[XPPE_HC_EVALUATIONS] = check->calls;
  memcpy(out+XPPE_HC_POINT, mid.x, NODE * sizeof(double));
  return 1;
}

int xppe_hopf_crossing(const DIAGRAM *d, int do_refine, double *out, int n) {
  Crossing c = {0};
  if (!out || n < 0) {
    xppe_set_error("invalid crossing result buffer", NULL);
    return XPPE_ERR_RANGE;
  }
  if (NAutoPar < 1 || NAutoPar > 8 || !window(d, &c)) {
    if (!do_refine) return 0;
    xppe_set_error("select the ending row of an oscillatory crossing interval", NULL);
    return XPPE_ERR_STATE;
  }
  if (!do_refine) {
    int slot = d->icp1;
    double data[XPPE_HW_FIELDS] = {
      c.left->index, d->index, c.left->par[slot], d->par[slot],
      c.first.rate, c.last.rate, c.first.phase, c.last.phase,
      c.pairs, c.label, c.native, isfinite(c.companion) ? c.companion : NAN
    };
    if (n > XPPE_HW_FIELDS) n = XPPE_HW_FIELDS;
    memcpy(out, data, n * sizeof(double));
    return n;
  }
  if (c.pairs != 1) {
    xppe_set_error("more than one pair crosses here, try smaller continuation steps", NULL);
    return XPPE_ERR_NUMERIC;
  }
  int nv = NODE + FIX_VAR + 1;
  if (!xpps_floquet_flow_supported() || nv > MAXODE1) {
    xppe_set_error("crossing refinement needs a supported smooth autonomous flow", NULL);
    return XPPE_ERR_STATE;
  }
  for (int k = 0; k < NAutoPar; ++k)
    if (!isfinite(d->par[k])) {
      xppe_set_error("crossing requires finite recorded parameters", NULL);
      return XPPE_ERR_NUMERIC;
    }
  Check check = {.crossing = &c};
  size_t size = xppe_tangent_bytes(NODE);
  if (!size || !(check.scratch = malloc(size))) {
    xppe_set_error("could not allocate crossing derivative workspace", NULL);
    return XPPE_ERR_STATE;
  }
  double saved[8], vars[MAXODE1], data[XPPE_HC_POINT + LIMIT] = {0};
  memcpy(vars, variables, nv * sizeof(double));
  for (int k = 0; k < NAutoPar; ++k) {
    saved[k] = constants[Auto_index_to_array[k]];
    constants[Auto_index_to_array[k]] = d->par[k];
  }
  int valid = refine(&check, data);
  for (int k = 0; k < NAutoPar; ++k)
    constants[Auto_index_to_array[k]] = saved[k];
  memcpy(variables, vars, nv * sizeof(double));
  free(check.scratch);
  if (check.fatal) return XPPE_ERR_FATAL;
  if (!valid) {
    xppe_set_error("oscillatory crossing unresolved: %s", check.why ? check.why : "numerical failure");
    return XPPE_ERR_NUMERIC;
  }
  if (n > XPPE_HC_POINT + NODE) n = XPPE_HC_POINT + NODE;
  memcpy(out, data, n * sizeof(double));
  return n;
}
