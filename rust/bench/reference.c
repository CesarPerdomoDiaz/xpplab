/* Timing driver for the qualified C engine. One process calls its instances serially. */
#include "xpp_instance.h"
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
static double now(void) {
    LARGE_INTEGER ticks, hz;
    QueryPerformanceCounter(&ticks);
    QueryPerformanceFrequency(&hz);
    return (double)ticks.QuadPart / (double)hz.QuadPart;
}
#else
#include <time.h>
static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + 1e-9 * t.tv_nsec;
}
#endif

enum { STEPS = 4096, ROWS = STEPS + 1 };
static void fail(const char *msg) {
    fprintf(stderr, "benchmark: %s\n", msg);
    exit(EXIT_FAILURE);
}
static xpp_instance *load(const char *path) {
    char err[512] = {0};
    xpp_instance *m = xpp_instance_open(getenv("XPPLAB_ENGINE"), err, sizeof err);
    if (!m) fail(err);
    if (m->api.xppe_api_version() < 30 || m->api.xppe_api_version() > 32)
        fail("expected API 30 through 32");
    if (m->api.xppe_load(path, 0, NULL)) fail(m->api.xppe_error());
    return m;
}
static uint32_t bits32(double x) {
    float f = (float)x;
    uint32_t bits;
    memcpy(&bits, &f, sizeof bits);
    return bits;
}
static uint64_t hash(uint64_t digest, double x) {
    uint32_t bits = bits32(x);
    for (unsigned shift = 0; shift < 32; shift += 8)
        digest = (digest ^ ((bits >> shift) & 255u)) * UINT64_C(1099511628211);
    return digest;
}
static void sweep(xpp_instance *m, int n, int first, int count, int verify, uint64_t *results) {
    double *cols = malloc((n + 1) * ROWS * sizeof(double));
    if (!cols) fail("allocation failed");
    for (int j = 0; j < count; ++j) {
        int i = first + j;
        const char *key = n == 1 ? "rate" : n == 3 ? "r" : "gain";
        double value = n == 1 ? (i + 1) / 128.0 : (n == 3 ? 20.0 : 2.0) + (i + 1) / 8.0;
        if (m->api.xppe_set_number(key, value) || m->api.xppe_run()) fail(m->api.xppe_error());
        if (m->api.xppe_rows() != ROWS) fail("unexpected trajectory length");
        if (verify) {
            uint64_t digest = UINT64_C(14695981039346656037);
            for (int col = 0; col <= n; ++col)
                if (m->api.xppe_column(col, cols + col*ROWS, ROWS) != ROWS) fail("column read failed");
            for (int row = 0; row < ROWS; ++row)
                for (int col = 0; col <= n; ++col) digest = hash(digest, cols[col*ROWS + row]);
            results[j] = digest;
        } else {
            if (m->api.xppe_column(1, cols, ROWS) != ROWS) fail("column read failed");
            results[j] = bits32(cols[STEPS]);
        }
    }
    free(cols);
}
static int integer(const char *arg) {
    char *end;
    long n = strtol(arg, &end, 10);
    if (!*arg || *end || n < 0 || n > 1000000) fail("invalid integer argument");
    return (int)n;
}
int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "startup")) return 0;
    if (argc != 6 || !getenv("XPPLAB_ENGINE")) fail("expected mode, path, count, first, workers and XPPLAB_ENGINE");
    const char *mode = argv[1], *path = argv[2];
    int count = integer(argv[3]), first = integer(argv[4]), n = 0;
    if (!count || integer(argv[5]) != 1) fail("expected positive count and one C worker");
    xpp_instance *m = NULL, *held[16] = {0};
    int is_sweep = !strcmp(mode, "check") || !strcmp(mode, "sweep");
    if (is_sweep || !strcmp(mode, "rhs")) {
        m = load(path);
        n = m->api.xppe_count(XPPE_VARIABLES);
        if (n < 1 || n > 64) fail("expected at most 64 states");
        if (m->api.xppe_set_number("dt", 1.0 / STEPS) || m->api.xppe_set_number("total", 1))
            fail(m->api.xppe_error());
    }
    int nresults = is_sweep ? count : 1;
    uint64_t *results = calloc(nresults, sizeof *results);
    if (!results) fail("allocation failed");
    puts("READY");
    fflush(stdout);
    if (getchar() == EOF) fail("driver disconnected");
    double start = now();
    if (!strcmp(mode, "load")) {
        if (count > 16) fail("too many live instances");
        for (int i = 0; i < count; ++i) held[i] = load(path);
        results[0] = (uint64_t)count;
    } else if (!strcmp(mode, "churn")) {
        for (int i = 0; i < count; ++i) xpp_instance_close(load(path));
        results[0] = (uint64_t)count;
    } else if (!strcmp(mode, "rhs")) {
        double arg[64] = {0}, out[64], sum = 0;
        for (int i = 0; i < n; ++i)
            if (m->api.xppe_get(m->api.xppe_name(XPPE_VARIABLES, i), &arg[i]))
                fail(m->api.xppe_error());
        for (int i = 0; i < count; ++i) {
            arg[0] = 1.0 + (i % 64) / 16.0;
            if (m->api.xppe_rhs(0., arg, out)) fail(m->api.xppe_error());
            sum += out[0];
        }
        memcpy(results, &sum, sizeof sum);
    } else if (is_sweep) {
        sweep(m, n, first, count, !strcmp(mode, "check"), results);
    } else fail("unknown mode");
    double elapsed = now() - start;
    printf("DONE %.9f", elapsed);
    for (int i = 0; i < nresults; ++i) printf(" %016" PRIx64, results[i]);
    puts("");
    fflush(stdout);
    if (getchar() == EOF) fail("driver disconnected");
    for (int i = 0; i < 16; ++i) xpp_instance_close(held[i]);
    xpp_instance_close(m);
    free(results);
    return 0;
}
