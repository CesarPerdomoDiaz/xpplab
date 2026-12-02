#include <float.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifdef _WIN32
#include <windows.h>
#include <psapi.h>
#else
#include <dlfcn.h>
#endif

#include "parserslow.h"
#include "xpplim.h"
#include "xppe.h"

extern int NODE, FIX_VAR, NMarkov;
extern int *my_ode[];
extern double variables[], constants[];

typedef void (*Kernel)(const double *, const double *, double *);
static Kernel compiled;
static int use_compiled;
static unsigned long compiled_calls;

int __real_my_rhs(double time, double *state, double *out, int count);

int __wrap_my_rhs(double time, double *state, double *out, int count) {
  if (!use_compiled || count != NODE) return __real_my_rhs(time, state, out, count);
  /* The generated RK4 fixture has only independent scalar ODE declarations.
   * Fixed quantities, events, algebraic equations and other hooks are absent. */
  variables[0] = time;
  memcpy(variables + 1, state, (size_t)count * sizeof *state);
  compiled(variables, constants, out);
  compiled_calls++;
  return 1;
}

static int emit_equation(const int *code, int equation) {
  enum { LIMIT = 1024 };
  int stack[LIMIT], depth = 0, next = 0;
  static const char operations[] = "+-*";
  puts("  {");
  for (int pc = 0; pc < LIMIT; ++pc) {
    int word = code[pc], type = word / MAXTYPE, index = word % MAXTYPE;
    if (word == ENDEXP) {
      if (depth != 1) return 0;
      printf("    out[%d] = v%d;\n  }\n", equation, stack[0]);
      return 1;
    }
    if (word == NUMSYM && pc + 2 < LIMIT) {
      union { struct { int low, high; } parts; double value; } literal;
      literal.parts.high = code[++pc];
      literal.parts.low = code[++pc];
      if (!isfinite(literal.value)) return 0;
      printf("    double v%d = %a;\n", next, literal.value);
    } else if (type == VARTYPE && index >= 0 && index <= NODE) {
      printf("    double v%d = vars[%d];\n", next, index);
    } else if (type == CONTYPE && index >= 0 && index < MAXPAR) {
      printf("    double v%d = params[%d];\n", next, index);
    } else if (type == FUN2TYPE && index >= 0 && index <= 3 && depth >= 2) {
      int right = stack[--depth], left = stack[--depth];
      if (index == 1) printf("    double v%d = v%d - v%d;\n", next, left, right);
      /* Match eval_rpn's division-by-zero convention in parserslow2.c. */
      else if (index == 3) printf("    double v%d = v%d / (v%d == 0.0 ? 2.23E-15 : v%d);\n",
                                  next, left, right, right);
      else printf("    double v%d = v%d %c v%d;\n", next, right, operations[index], left);
    } else {
      return 0;
    }
    stack[depth++] = next++;
  }
  return 0;
}

static int emit_kernel(void) {
  puts("#pragma STDC FP_CONTRACT OFF\n#ifdef _WIN32\n__declspec(dllexport)\n#endif\n"
       "void xpp_kernel(const double *vars, const double *params, double *out) {");
  for (int i = 0; i < NODE; ++i) {
    if (!emit_equation(my_ode[i], i)) {
      fprintf(stderr, "Equation %d is outside the arithmetic subset.\n", i + 1);
      return 1;
    }
  }
  puts("}");
  return 0;
}

static Kernel load_kernel(const char *library) {
#ifdef _WIN32
  HMODULE module = LoadLibraryA(library);
  return module ? (Kernel)GetProcAddress(module, "xpp_kernel") : NULL;
#else
  void *module = dlopen(library, RTLD_LOCAL | RTLD_NOW);
  return module ? (Kernel)dlsym(module, "xpp_kernel") : NULL;
#endif
}

static unsigned long peak_kib(void) {
#ifdef _WIN32
  PROCESS_MEMORY_COUNTERS counters;
  return GetProcessMemoryInfo(GetCurrentProcess(), &counters, sizeof counters)
    ? (unsigned long)(counters.PeakWorkingSetSize / 1024) : 0;
#else
  /* ru_maxrss can include the memory of the process that forked this probe. */
  FILE *status = fopen("/proc/self/status", "r");
  if (!status) return 0;
  char line[256];
  unsigned long peak = 0;
  while (fgets(line, sizeof line, status))
    if (sscanf(line, "VmHWM: %lu kB", &peak) == 1) break;
  fclose(status);
  return peak;
#endif
}

static double now_seconds(void) {
#ifdef _WIN32
  LARGE_INTEGER value, frequency;
  QueryPerformanceCounter(&value);
  QueryPerformanceFrequency(&frequency);
  return (double)value.QuadPart / (double)frequency.QuadPart;
#else
  struct timespec value;
  clock_gettime(CLOCK_MONOTONIC, &value);
  return (double)value.tv_sec + 1e-9 * (double)value.tv_nsec;
#endif
}

static int same_rhs(double time, const double *x, double *baseline, double *candidate) {
  use_compiled = 0;
  if (xppe_rhs(time, x, baseline) != XPPE_OK) return 0;
  use_compiled = 1;
  return xppe_rhs(time, x, candidate) == XPPE_OK &&
    memcmp(baseline, candidate, (size_t)NODE * sizeof *baseline) == 0;
}

static int compare_rhs(double *x, double *baseline, double *candidate) {
  uint32_t seed = 931021;
  for (int sample = 0; sample <= 100; ++sample) {
    double t = (double)sample / 16;
    for (int i = 0; i < NODE; ++i) {
      seed = 1664525 * seed + 1013904223;
      x[i] = (double)(seed >> 8) / 16777216 - 0.5;
    }
    if (!same_rhs(t, x, baseline, candidate)) return 0;
  }
  return 1;
}

static int benchmark(const char *library) {
  double *vectors = calloc(3 * (size_t)NODE, sizeof *vectors);
  if (!vectors) return 1;
  double *x = vectors, *ref = x + NODE, *alt = ref + NODE;
  double begin = now_seconds();
  compiled = load_kernel(library);
  double load_seconds = now_seconds() - begin;
  if (!compiled || !compare_rhs(x, ref, alt) ||
      xppe_set_number("gain", 4) != XPPE_OK || !compare_rhs(x, ref, alt) || !compiled_calls) {
    fputs("The kernel failed bitwise RHS comparison or was never called.\n", stderr);
    free(vectors);
    return 1;
  }

  double rhs_seconds[2], run_seconds[2];
  for (int mode = 0; mode < 2; ++mode) {
    use_compiled = mode;
    begin = now_seconds();
    for (int i = 0; i < 20000; ++i) xppe_rhs(0, x, alt);
    rhs_seconds[mode] = now_seconds() - begin;
  }
  use_compiled = 0;
  begin = now_seconds();
  if (xppe_run() != XPPE_OK) return 1;
  run_seconds[0] = now_seconds() - begin;
  int rows = xppe_rows(), columns = xppe_count(XPPE_COLUMNS);
  if (rows < 2 || columns < 2) return 1;
  double *trace = malloc((size_t)(columns + 1) * (size_t)rows * sizeof *trace);
  if (!trace) return 1;
  double *column = trace + (size_t)columns * (size_t)rows;
  for (int j = 0; j < columns; ++j) xppe_column(j, trace + (size_t)j * rows, rows);
  int ok = 1;
  for (int i = 0; ok && i < rows; ++i) {
    for (int j = 0; j < NODE; ++j) x[j] = trace[(size_t)(j + 1) * rows + i];
    ok = same_rhs(trace[i], x, ref, alt);
  }
  free(vectors);
  if (!ok) {
    fputs("Compiled RHS differs at a saved state.\n", stderr);
    free(trace);
    return 1;
  }
  use_compiled = 1;
  compiled_calls = 0;
  begin = now_seconds();
  ok = xppe_run() == XPPE_OK;
  run_seconds[1] = now_seconds() - begin;
  ok = ok && compiled_calls && xppe_rows() == rows && xppe_count(XPPE_COLUMNS) == columns;
  for (int j = 0; ok && j < columns; ++j) {
    ok = xppe_column(j, column, rows) == rows &&
      memcmp(trace + (size_t)j * rows, column, (size_t)rows * sizeof *trace) == 0;
  }
  free(trace);
  if (!ok) {
    fputs("The stored compiled trajectory differs from the interpreter.\n", stderr);
    return 1;
  }
  printf("{\"states\":%d,\"rows\":%d,\"interpreter_rhs_s\":%.6f,\"compiled_rhs_s\":%.6f,"
         "\"interpreter_run_s\":%.6f,\"compiled_run_s\":%.6f,\"kernel_load_s\":%.6f,"
         "\"peak_process_kib\":%lu}\n",
         NODE, rows, rhs_seconds[0], rhs_seconds[1], run_seconds[0], run_seconds[1],
         load_seconds, peak_kib());
  return 0;
}

/* Each mode gets a fresh process and stores only its active trajectory. */
static int measure_memory(const char *library) {
  if (library) {
    compiled = load_kernel(library);
    if (!compiled) return 1;
    use_compiled = 1;
  }
  if (xppe_set_number("gain", 4) != XPPE_OK || xppe_run() != XPPE_OK ||
      (library && !compiled_calls) || xppe_rows() < 2) return 1;
  unsigned long peak = peak_kib();
  if (!peak) return 1;
  printf("{\"rows\":%d,\"peak_kib\":%lu}\n", xppe_rows(), peak);
  return 0;
}

int main(int argc, char **argv) {
  if (argc < 3 || argc > 4 || sizeof(int) != 4 || sizeof(double) != 8 ||
      FLT_EVAL_METHOD != 0) return 2;
  if (strcmp(argv[1], "emit") && strcmp(argv[1], "measure") &&
      strcmp(argv[1], "memory")) return 2;
  if (xppe_load(argv[2], 0, NULL) != XPPE_OK || NODE <= 0 || FIX_VAR || NMarkov ||
      xppe_count(XPPE_COLUMNS) != NODE + 1) {
    fprintf(stderr, "Expected the pure RK4 diffusion fixture. %s\n", xppe_error());
    return 1;
  }
  if (argc == 3 && !strcmp(argv[1], "emit")) return emit_kernel();
  if (argc == 4 && !strcmp(argv[1], "measure")) return benchmark(argv[3]);
  if (!strcmp(argv[1], "memory")) return measure_memory(argc == 4 ? argv[3] : NULL);
  return 2;
}
