/* Access CVODE's private work counters through the same static engine objects
 * as the reference DLL. study.py verifies every value against that DLL. */
#include "xppe.h"
#include "cvode.h"
#include "cvdense.h"
#include <stdio.h>
#include <stdlib.h>

extern int cv_iopt[OPT_SIZE];

int main(int argc, char **argv) {
    enum { rows = 129, max_columns = 9 };
    double columns[max_columns][rows];
    XppeRunInfo info;
    if (argc != 6)
        return 2;
    double end = strtod(argv[4], NULL);
    if (xppe_load(argv[1], 0, NULL) || xppe_set("meth", "cvode") ||
        xppe_set("cvodeold", argv[5]) || xppe_set("tol", argv[2]) || xppe_set("atol", argv[3]) ||
        xppe_set_number("total", end) || xppe_set_number("dt", end / (rows - 1)) ||
        xppe_run() || !xppe_run_diagnostics(&info) || info.status != XPPE_RUN_COMPLETED ||
        xppe_rows() != rows) {
        fprintf(stderr, "CVODE failed: %s\n", xppe_error());
        return 1;
    }
    int count = 1 + xppe_count(XPPE_VARIABLES);
    if (count < 2 || count > max_columns)
        return 1;
    for (int col = 0; col < count; ++col) {
        if (xppe_column(col, columns[col], rows) != rows)
            return 1;
    }
    for (int row = 0; row < rows; ++row) {
        for (int col = 0; col < count; ++col)
            printf(col ? ",%.17g" : "%.17g", columns[col][row]);
        putchar('\n');
    }
    printf("DONE %d %d %d %d %d %d\n", cv_iopt[NST], cv_iopt[NETF], cv_iopt[NCFN],
           cv_iopt[NSETUPS], cv_iopt[NFE], cv_iopt[DENSE_NJE]);
    fflush(stdout);
    (void)getchar(); /* Keep the native process alive for the controller's measurement. */
    return 0;
}
