#define _POSIX_C_SOURCE 200809L
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif
#include "xppe.h"
#include "dense.h"
#include "band.h"

static uint64_t now(void) {
#ifdef _WIN32
  LARGE_INTEGER counter;
  QueryPerformanceCounter(&counter);
  return (uint64_t)counter.QuadPart;
#else
  struct timespec time;
  clock_gettime(CLOCK_MONOTONIC, &time);
  return (uint64_t)time.tv_sec * 1000000000u + time.tv_nsec;
#endif
}

static uint64_t rhs_ticks, linear_ticks, rhs_calls, linear_calls;
int __real_my_rhs(double time, double *state, double *out, int equations);
int __wrap_my_rhs(double time, double *state, double *out, int equations) {
  uint64_t start = now();
  int rc = __real_my_rhs(time, state, out, equations);
  rhs_ticks += now() - start;
  ++rhs_calls;
  return rc;
}

#define WRAP_FACTOR(Name, Matrix)                                  \
  integer __real_##Name(Matrix, integer *);                        \
  integer __wrap_##Name(Matrix matrix, integer *pivots) {           \
    uint64_t start = now();                                        \
    integer status = __real_##Name(matrix, pivots);                 \
    linear_ticks += now() - start;                                  \
    ++linear_calls;                                                 \
    return status;                                                  \
  }

#define WRAP_SOLVE(Name, Matrix)                                     \
  void __real_##Name(Matrix, integer *, N_Vector);                   \
  void __wrap_##Name(Matrix matrix, integer *pivots, N_Vector rhs) { \
    uint64_t start = now();                                         \
    __real_##Name(matrix, pivots, rhs);                               \
    linear_ticks += now() - start;                                   \
    ++linear_calls;                                                  \
  }

WRAP_FACTOR(DenseFactor, DenseMat)
WRAP_FACTOR(BandFactor, BandMat)
WRAP_SOLVE(DenseBacksolve, DenseMat)
WRAP_SOLVE(BandBacksolve, BandMat)

int main(int argc, char **argv) {
  char *end;
  long repeats;
  if (argc != 3 ||
      (repeats = strtol(argv[2], &end, 10)) < 1 || repeats >= INT_MAX || *end) {
    fprintf(stderr, "usage: %s MODEL.ode REPEATS\n", argv[0]);
    return 2;
  }
  if (xppe_load(argv[1], 0, NULL) != XPPE_OK || xppe_run() != XPPE_OK) {
    fprintf(stderr, "%s\n%s\n", xppe_error(), xppe_log());
    return 1;
  }
  int rows = xppe_rows();
  if (rows < 1) return 1;
  rhs_ticks = linear_ticks = rhs_calls = linear_calls = 0;
  uint64_t start = now();
  for (int i = 0; i < repeats; ++i)
    if (xppe_run() != XPPE_OK || xppe_rows() != rows) {
      fprintf(stderr, "%s\n%s\n", xppe_error(), xppe_log());
      return 2;
    }
  double total = (double)(now() - start);
  if (total <= 0.0) return 1;
  printf("%ld runs, RHS %llu calls %.2f%%, linear %llu calls %.2f%%, other %.2f%%\n",
    repeats, (unsigned long long)rhs_calls, 100.0 * rhs_ticks / total,
    (unsigned long long)linear_calls, 100.0 * linear_ticks / total,
    100.0 * (total - rhs_ticks - linear_ticks) / total);
  return 0;
}
