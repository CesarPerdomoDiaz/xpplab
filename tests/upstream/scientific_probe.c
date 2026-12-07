/* A test translation unit includes the tagged source to call its file-local
 * QR routine with explicit settings. The stock executable is built separately.
 * The only supplied numeric callback is the vector field under test. */
#include "lyapunov.c"
#include "phase_red.h"
#include "del_stab.h"
#include "dde_po.h"

int hopf_l1(int n, const double *x, double *l1, double *omega);
static const double pi = 3.14159265358979323846;
static double cubic;
static double fhn_eps = .08, fhn_a = .7, fhn_b = .8, fhn_i = .5;
static int equation;
enum { LINEAR, LORENZ, COUPLED, HOPF, CLOCK, VDP, FHN };

static int field(double t, double *x, double *f, int n) {
    const double rates[] = {.25, 0, -.5, -1, -2};
    double r2, growth, sync;
    switch (equation) {
    case LINEAR:
        for (int i = 0; i < n; ++i) f[i] = rates[i] * x[i];
        break;
    case LORENZ:
        f[0] = 10 * (x[1] - x[0]);
        f[1] = x[0] * (28 - x[2]) - x[1];
        f[2] = x[0] * x[1] - (8.0 / 3) * x[2];
        break;
    case COUPLED:
        sync = .4 * sin(x[1] - x[0]);
        f[0] = 1 + sync; f[1] = 1 - sync;
        break;
    case VDP:
        f[0] = x[1];
        f[1] = (1 - x[0]*x[0])*x[1] - x[0];
        break;
    case FHN:
        f[0] = x[0] - x[0]*x[0]*x[0]/3 - x[1] + fhn_i;
        f[1] = fhn_eps*(x[0] + fhn_a - fhn_b*x[1]);
        break;
    case HOPF:
    case CLOCK:
        r2 = x[0] * x[0] + x[1] * x[1];
        growth = equation == HOPF ? cubic * r2 - r2 * r2 : .25 * (1 - r2);
        f[0] = growth * x[0] - 2 * x[1];
        f[1] = 2 * x[0] + growth * x[1];
        break;
    }
    return 0;
}

static int spectrum(const char *label, int model, int n, double T, double tau) {
    float data[6] = {0}, *columns[6];
    LYSET settings = {0, n, 0, T, 20, tau, 1e-9};
    LYRES result = {0};
    for (int i = 0; i <= n; ++i) columns[i] = &data[i];
    if (model == LORENZ) data[1] = data[2] = data[3] = 1;
    if (model == COUPLED) data[2] = .2f;
    storage = columns; storind = 1; NODE = NEQ = n; METHOD = 3; DELTA_T = .01;
    equation = model;
    if (!ly_compute(&settings, &result, 0)) { fprintf(stderr, "%s\n", ly_msg); return 0; }
    printf("qr %s %.17g %.17g %.17g", label, T, tau, result.avgdiv);
    for (int i = 0; i < n; ++i) printf(" %.17g", result.lam[i]);
    printf("\n");
    free(result.lam); free(result.err);
    storage = NULL;
    return result.have_div;
}

static void diffusion(const double *own, const double *other, double *f, void *both) {
    f[0] = other[0] - own[0];
    f[1] = *(const int *)both ? other[1] - own[1] : 0;
}

/* Paired quadratures of the stock cycle, including the unresolved-isostable
 * return. Section seeds are at v=0, rising; the independent calculation
 * redetects them without the period or section seed supplied here. */
static int fhn_cycles(void) {
    const struct { const char *name; double eps, a, b, i, T, w; } cases[] = {
        {"weak", 25, 0, 0, 0, 1.2597753427703111, -10.035393264172681},
        {"moderate", .2, .7, .8, .5, 21.18721970235157, -.08090434345296436},
        {"classic", .08, .7, .8, .5, 39.47441498023511, -.15663698685827554},
        {"strong", .04, .7, .8, .5, 67.95077491645213, -.1731313962832871},
    };
    equation = FHN;
    for (size_t j = 0; j < sizeof cases / sizeof cases[0]; ++j) {
        fhn_eps = cases[j].eps; fhn_a = cases[j].a; fhn_b = cases[j].b; fhn_i = cases[j].i;
        for (int mesh = 800; mesh <= 1600; mesh *= 2) {
            double x0[] = {0, cases[j].w}, log_mu = 0;
            PHASE ph = {0};
            if (!phase_adjoint(2, x0, cases[j].T, mesh, &ph)) return 0;
            for (int k = 0; k < ph.P - 1; ++k) {
                double v = ph.U[2*k];
                log_mu += (1 - v*v - fhn_eps*fhn_b) * ph.T / (ph.P-1);
            }
            printf("fhncycle %s %d %.17g %.17g %.17g %d %d %.17g %d\n",
                   cases[j].name, mesh, ph.T, ph.U[1], log_mu, ph.iso, ph.isoSkip, ph.nu, ph.hasB);
            if (mesh == 1600 && ph.iso && ph.hasB) {
                PHASEH h = {0}; int idx[] = {0}, both = 0;
                if (!phase_hfun(&ph, idx, 1, diffusion, &both, &h)) return 0;
                for (int k = 0; k <= h.Mp; ++k)
                    printf("fhninteraction %s %d %.17g %.17g\n", cases[j].name, k, h.g1[k], h.g23[k]);
                phase_h_free(&h);
            }
            phase_free(&ph);
        }
    }
    return 1;
}

/* z'=(a+2.2i-|z|²)z + .2 z(t-pi/4) has the exact rotating wave
 * z=sqrt(a) exp(2it). The delayed feedback is nonzero along the cycle. */
static void delayed_clock(void *ctx, double t, const double *x, double *f) {
    double growth = *(double *)ctx - x[0]*x[0] - x[1]*x[1];
    f[0] = growth*x[0] - 2.2*x[1] + .2*ddepo_delay(pi/4, 1);
    f[1] = growth*x[1] + 2.2*x[0] + .2*ddepo_delay(pi/4, 2);
}
static void set_growth(void *ctx, int ip, double a) { *(double *)ctx = a; }
static double get_growth(void *ctx, int ip) { return *(double *)ctx; }
static void circular_guess(void *ctx, double s, double *x) {
    double r = .98*sqrt(*(double *)ctx);
    x[0] = r*cos(2*pi*s); x[1] = r*sin(2*pi*s);
}
static int report_cycle(void *ctx, int step, double a, double T, const double *X, int status) {
    DDEPO *p = ctx;
    double radius_err = 0;
    for (int j = 0; j < p->ntst*p->ncol; ++j)
        radius_err = fmax(radius_err, fabs(hypot(X[2*j], X[2*j+1])-sqrt(a)));
    printf("delaycycle %d %d %.17g %.17g %.17g\n", p->ntst, step, a, T, radius_err);
    return 0;
}
static int delayed_branch(int ntst) {
    DDEPO p = {0};
    double growth = .6, mur[4], mui[4], trivial_error;
    if (!ddepo_alloc(&p, 2, ntst, 3)) return 0;
    p.ctx = &growth; p.rhs = delayed_clock; p.setpar = set_growth; p.getpar = get_growth;
    p.tol = 1e-10; p.dtol = -1;
    ddepo_set_guess(&p, 1.01*pi, circular_guess, &growth);
    int points = ddepo_continue(&p, .5, .8, 1, .06, 1e-5, .1, 16, report_cycle, &p);
    int n = points > 1 ? ddepo_floquet(&p, mur, mui, 4, &trivial_error) : -1;
    if (n > 0) printf("delayfloquet %d %.17g %.17g %.17g %.17g %d\n",
                      ntst, growth, mur[0], mui[0], trivial_error, p.stop);
    ddepo_free(&p);
    return n > 0;
}

int main(void) {
    const double origin[] = {0, 0}, cycle[] = {1, 0};
    double l1, omega;
    rhs = field;
    for (int i = 0; i < 2; ++i)
        for (int j = 0; j < 2; ++j)
            if (!spectrum("linear5", LINEAR, 5, i ? 160 : 40, j ? .25 : 1)) return 1;
    if (!spectrum("coupled", COUPLED, 2, 80, .25) ||
        !spectrum("lorenz", LORENZ, 3, 300, .25)) return 1;
    equation = HOPF;
    for (int sign = -1; sign <= 1; ++sign) {
        cubic = sign;
        if (!hopf_l1(2, origin, &l1, &omega)) return 1;
        printf("hopf %d %.17g %.17g\n", sign, l1, omega);
    }
    equation = CLOCK;
    PHASE ph = {0};
    if (!phase_adjoint(2, cycle, pi, 800, &ph) || !ph.iso || !ph.hasB) return 1;
    double zerr = 0, radial_error = 0;
    for (int i = 0; i < ph.P; ++i) {
        const double *x = ph.U + 2*i, *z = ph.Z + 2*i, *r = ph.R + 2*i;
        zerr = fmax(zerr, hypot(z[0] + x[1]/2, z[1] - x[0]/2));
        radial_error = fmax(radial_error, fabs(x[0]*r[1] - x[1]*r[0]));
    }
    printf("cycle %.17g %.17g %.17g %.17g %.17g %.17g\n",
           ph.T, ph.nu, ph.kappa, zerr, radial_error, ph.errDot);
    int idx[] = {0, 1};
    for (int both = 0; both <= 1; ++both) {
        PHASEH h = {0};
        if (!phase_hfun(&ph, idx, both ? 2 : 1, diffusion, &both, &h)) return 1;
        for (int j = 0; j <= h.Mp; ++j)
            printf("interaction %d %d %.17g %.17g %.17g\n", both, j, h.H[j], h.g1[j], h.g23[j]);
        phase_h_free(&h);
    }
    phase_free(&ph);
    /* Upward zero sections independently located with DOP853. Check the
     * section and period again in the external verification. */
    for (int model = VDP; model <= FHN; ++model) {
        double x0[] = {0, model == VDP ? 2.1727136926223554 : -.15663698685815752};
        double T = model == VDP ? 6.6632868593231365 : 39.474414980235906;
        const char *name = model == VDP ? "vdp" : "fhn";
        equation = model;
        if (!phase_adjoint(2, x0, T, 1600, &ph)) return 1;
        printf("oscillator %s %.17g %.17g %d %d %d %.17g %.17g\n", name,
               ph.T, ph.U[1], ph.iso, ph.isoSkip, ph.hasB, ph.errNorm, ph.errPer);
        for (int k = 0; k < ph.P - 1; ++k)
            printf("orbit %s %.17g %.17g %.17g %.17g %.17g\n", name, ph.th[k],
                   ph.U[2*k], ph.U[2*k+1], ph.Z[2*k], ph.Z[2*k+1]);
        phase_free(&ph);
    }
    for (int i = 9; i <= 11; ++i) {
        double delay[] = {1}, k = (pi/2)*i/10, coef[] = {0, -k}, ev[8];
        int unstable, refined;
        int nr = delay_spectrum(coef, delay, 1, 1, 4, ev, &unstable, &refined, 41);
        if (nr != 4) return 1;
        for (int j = 0; j < nr; ++j)
            printf("delay %d %d %d %d %.17g %.17g\n", i, unstable, refined, j, ev[2*j], ev[2*j+1]);
    }
    return delayed_branch(12) && delayed_branch(24) && fhn_cycles() ? 0 : 1;
}
