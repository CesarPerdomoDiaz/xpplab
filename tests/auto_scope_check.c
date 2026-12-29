#include <stdio.h>
#include <stdlib.h>
#include "xppe.h"
#include "auto_scope.h"
#include "xppe_auto_floquet.h"

static int check_signs(void) {
    double re[] = {1., .2, -.8}, im[] = {0., 0., 0.};
    double f[XPPE_FL_COUNT];
    if (xppe_screen_floquet(3, 0, 1, re, im, f) != 0 ||
        f[XPPE_FL_NEAREST] != 2 || f[XPPE_FL_RADIUS] != .8 ||
        f[XPPE_FL_OUTSIDE] != 0) return 1;
    if (xppe_screen_floquet(3, 0, 0, re, im, f) != XPPE_FL_CONFLICT) return 2;
    re[0] = 1.02;
    if (xppe_screen_floquet(3, 0, 1, re, im, f) != XPPE_FL_PHASE) return 3;
    /* Deflation fixed the phase slot. Never relabel a transverse +1. */
    re[1] = 1.;
    if (xppe_screen_floquet(3, 0, 1, re, im, f) != (XPPE_FL_PHASE | XPPE_FL_NEAR)
        || f[XPPE_FL_PHASE_ERROR] < .019 || f[XPPE_FL_GAP] != 0.) return 4;
    re[0] = 1.;
    re[1] = 1. + 8. * sqrt(DBL_EPSILON);
    if (xppe_screen_floquet(3, 0, 0, re, im, f) != XPPE_FL_NEAR) return 5;
    re[1] = im[1] = 1e30;
    if (xppe_screen_floquet(3, 0, 0, re, im, f) != XPPE_FL_MISSING
        || !isnan(f[XPPE_FL_GAP])) return 6;
    re[1] = NAN;
    if (xppe_screen_floquet(3, 0, 0, re, im, f) != XPPE_FL_MISSING) return 7;
    return 0;
}

int main(int argc, char **argv)
{
    int failure = check_signs();
    if (failure) {
        fprintf(stderr, "Floquet evidence test %d failed\\n", failure);
        return 1;
    }
    if (argc != 3 || xppe_load(argv[1], 0, NULL) != XPPE_OK) {
        fprintf(stderr, "Model load failed: %s\n", xppe_error());
        return 2;
    }
    int observed = xpps_planar_flow_supported();
    if (observed != atoi(argv[2])) {
        fprintf(stderr, "%s: expected eligibility %s, observed %d\n", argv[1], argv[2], observed);
        return 1;
    }
    return 0;
}
