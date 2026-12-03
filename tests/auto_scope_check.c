#include <stdio.h>
#include <stdlib.h>
#include "xppe.h"
#include "auto_scope.h"

int main(int argc, char **argv)
{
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
