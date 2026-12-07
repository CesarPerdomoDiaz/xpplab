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
#ifdef __APPLE__
#include <sys/resource.h>
#endif

#include "my_rhs.h"
#include "parserslow.h"
#include "xpplim.h"
#include "xppe.h"

extern int NODE, FIX_VAR, NMarkov, NCON, NFUN;
extern int *ufun[], narg_fun[];
extern int *my_ode[];
extern double variables[], constants[];

typedef void (*Kernel)(const double *, const double *, double *);
static Kernel compiled;
static int use_compiled;
static unsigned long compiled_calls;

/* XPPAUT's RK4 stages and xppe_rhs call this process-local vector field. */
extern int (*rhs)(double, double *, double *, int);

static int dispatch_rhs(double time, double *state, double *out, int count) {
  if (!use_compiled || count != NODE) return my_rhs(time, state, out, count);
  /* The generated RK4 fixture has only independent scalar ODE declarations.
   * Fixed quantities, events, algebraic equations and other hooks are absent. */
  variables[0] = time;
  memcpy(variables + 1, state, (size_t)count * sizeof *state);
  compiled(variables, constants, out);
  compiled_calls++;
  return 1;
}

/* Emit from the actual postfix words. Model names and formulas are never
 * interpolated into compiler input. User functions have one argument and
 * cannot call another user function in this experimental subset. */
static int emit_expression(const int *code, int index_out, int function) {
  enum { LIMIT = 1024 };
  int stack[LIMIT], depth = 0, next = 0;
  static const char operations[] = "+-*";
  puts("  {");
  for (int pc = 0; pc < LIMIT; ++pc) {
    int word = code[pc], type = word / MAXTYPE, index = word % MAXTYPE;
    if (word == ENDEXP || word == ENDFUN) {
      if (depth != 1) return 0;
      if (function && word == ENDFUN && code[pc+1] == 1 && code[pc+2] == ENDEXP)
        printf("    return v%d;\n  }\n", stack[0]);
      else if (!function && word == ENDEXP)
        printf("    out[%d] = v%d;\n  }\n", index_out, stack[0]);
      else return 0;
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
    } else if (type == CONTYPE && index >= 0 && index < NCON) {
      printf("    double v%d = params[%d];\n", next, index);
    } else if (type == USTACKTYPE && function && index == 0) {
      printf("    double v%d = arg;\n", next);
    } else if (type == UFUNTYPE && !function && depth && index >= 0 && index < NFUN &&
               pc + 1 < LIMIT && code[pc+1] == 1) {
      ++pc;
      printf("    double v%d = fn%d(vars, params, v%d);\n", next, index, stack[--depth]);
    } else if (type == FUN1TYPE && depth) {
      int arg = stack[--depth];
      /* init_rpn installs these functions from the same platform math library. */
      const char *op = index == 0 ? "sin" : index == 1 ? "cos" : index == 10 ? "exp" : NULL;
      if (op) printf("    double v%d = %s(v%d);\n", next, op, arg);
      else if (index == 14) printf("    double v%d = -v%d;\n", next, arg);
      else return 0;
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
  puts("#include <math.h>\n#pragma STDC FP_CONTRACT OFF");
  for (int i = 0; i < NFUN; ++i) {
    printf("static double fn%d(const double *vars, const double *params, double arg) {\n", i);
    if (narg_fun[i] != 1 || !emit_expression(ufun[i], i, 1)) {
      fprintf(stderr, "Function %d is outside the single-argument pure subset.\n", i + 1);
      return 1;
    }
    puts("}");
  }
  puts("#ifdef _WIN32\n__declspec(dllexport)\n#endif\n"
       "void xpp_kernel(const double *vars, const double *params, double *out) {");
  for (int i = 0; i < NODE; ++i) {
    if (!emit_expression(my_ode[i], i, 0)) {
      fprintf(stderr, "Equation %d is outside the compiled operation subset.\n", i + 1);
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
#elif defined(__APPLE__)
  struct rusage usage;
  return getrusage(RUSAGE_SELF, &usage) == 0 ? (unsigned long)usage.ru_maxrss / 1024 : 0;
#else
  /* The Linux high-water mark excludes the memory of the Python parent. */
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

/* This standalone probe accepts the generated, explicit RK4 fixture shape.
 * The model-source view excludes hooks that a generated evaluator would bypass.
 * The operation decision and generated kernel still use XPPAUT's own code. */
static int span_is(const char *text, XppeSourceSpan span, const char *word) {
  size_t n = span.end - span.start;
  return n == strlen(word) && !memcmp(text + span.start, word, n);
}

static int fixture_shape(const char *path) {
  FILE *file = fopen(path, "rb");
  if (!file) return 0;
  int ok = 0, rk4 = 0;
  char *data = NULL;
  XppeModelSource *source = NULL;
  if (fseek(file, 0, SEEK_END)) goto done;
  long length = ftell(file);
  if (length <= 0 || length > 2 * 1024 * 1024 || fseek(file, 0, SEEK_SET)) goto done;
  data = malloc((size_t)length);
  if (!data || fread(data, 1, (size_t)length, file) != (size_t)length ||
      xppe_model_parse(data, (size_t)length, &source) != XPPE_OK) goto done;
  for (size_t i = 0; i < xppe_model_items(source); ++i) {
    XppeSourceItem item;
    if (xppe_model_item(source, i, &item) != XPPE_OK) goto done;
    switch (item.kind) {
    case XPPE_SOURCE_COMMENT: case XPPE_SOURCE_BLANK: case XPPE_SOURCE_DONE:
    case XPPE_SOURCE_PARAMETER: case XPPE_SOURCE_INITIAL: break;
    case XPPE_SOURCE_DIFFERENTIAL: case XPPE_SOURCE_FUNCTION:
      /* Generated functions are deliberately short. XPPAUT's function parser
       * allocates 256 int words before compiling a definition. */
      if (item.span.end - item.span.start > (item.kind == XPPE_SOURCE_FUNCTION ? 64 : 250))
        goto done;
      break;
    case XPPE_SOURCE_OPTION:
      for (size_t j = 0; j < item.field_count; ++j) {
        XppeSourceField f;
        if (xppe_model_field(source, i, j, &f) != XPPE_OK) goto done;
        if (span_is(data, f.name, "meth")) {
          if (rk4 || !span_is(data, f.value, "rungekutta")) goto done;
          rk4 = 1;
        } else if (!span_is(data, f.name, "dt") && !span_is(data, f.name, "total") &&
                   !span_is(data, f.name, "nout") && !span_is(data, f.name, "atol") &&
                   !span_is(data, f.name, "tol")) goto done;
      }
      break;
    default: goto done;
    }
  }
  ok = rk4;
done:
  xppe_model_free(source);
  free(data);
  fclose(file);
  return ok;
}

static int fit_window(double *observed, double *column, int rows, double center, double step,
                      double costs[5], double *best) {
  double minimum = HUGE_VAL;
  for (int j = 0; j < 5; ++j) {
    double gain = center + (j-2)*step;
    if (xppe_set_number("gain", gain) != XPPE_OK || xppe_run() != XPPE_OK ||
        xppe_rows() != rows || xppe_column(1, column, rows) != rows) return 0;
    double sum = 0;
    for (int i = 0; i < rows; ++i) {
      double difference = column[i] - observed[i];
      sum += difference * difference;
    }
    costs[j] = sum / rows;
    if (!isfinite(costs[j])) return 0;
    if (costs[j] < minimum) { minimum = costs[j]; *best = gain; }
  }
  return 1;
}

/* Infer a diffusion gain from one stored state trace. Each five-point
 * parameter sweep selects the center of the next, finer search. */
static int identify_gain(const char *library) {
  compiled = load_kernel(library);
  if (!compiled || xppe_set_number("gain", 3.75) != XPPE_OK || xppe_run() != XPPE_OK) return 1;
  int rows = xppe_rows();
  if (rows < 2) return 1;
  double *data = malloc((size_t)rows * 2 * sizeof *data);
  double costs[2][10], best[2], seconds[2];
  int ok = data && xppe_column(1, data, rows) == rows;
  for (int mode = 0; ok && mode < 2; ++mode) {
    use_compiled = mode;
    double start = now_seconds();
    ok = fit_window(data, data + rows, rows, 4, 1, costs[mode], &best[mode]);
    if (ok) ok = fit_window(data, data + rows, rows, best[mode], .25, costs[mode]+5, &best[mode]);
    seconds[mode] = now_seconds() - start;
  }
  free(data);
  if (!ok || !compiled_calls || best[0] != 3.75 || best[1] != best[0] ||
      memcmp(costs[0], costs[1], sizeof costs[0]) || costs[0][6] != 0) return 1;
  for (int j = 0; j < 10; ++j)
    if (j != 6 && costs[0][j] <= 0) return 1;
  printf("{\"estimated_gain\":%.17g,\"target_gain\":3.75,\"evaluations\":10,"
         "\"interpreter_s\":%.9f,\"compiled_s\":%.9f,\"mean_squared_errors\":[",
         best[0], seconds[0], seconds[1]);
  for (int j=0; j<10; ++j) printf("%s%.17g", j ? "," : "", costs[0][j]);
  puts("]}");
  return 0;
}

/* A fallback qualification stores the reference trajectory, including time.
 * The Python driver compares the bytes from separate interpreter processes. */
static int save_trace(const char *path) {
  double start = now_seconds();
  if (xppe_run() != XPPE_OK || (use_compiled && !compiled_calls)) return 1;
  double seconds = now_seconds() - start;
  int rows = xppe_rows(), columns = xppe_count(XPPE_COLUMNS);
  if (rows < 2 || columns != NODE + 1) return 1;
  double *column = malloc((size_t)rows * sizeof *column);
  FILE *f = fopen(path, "wb");
  int ok = f && column;
  for (int j = 0; ok && j < columns; ++j)
    ok = xppe_column(j, column, rows) == rows &&
      fwrite(column, sizeof *column, (size_t)rows, f) == (size_t)rows;
  if (f && fclose(f)) ok = 0;
  free(column);
  if (ok) {
    printf("{\"states\":%d,\"rows\":%d,\"compiled_calls\":%lu", NODE, rows, compiled_calls);
    /* Historical reference checks compare the complete metadata in two processes. */
    if (use_compiled) printf(",\"solve_s\":%.9f,\"peak_kib\":%lu", seconds, peak_kib());
    puts("}");
  }
  return !ok;
}

int main(int argc, char **argv) {
  if (argc < 3 || (argc > 4 && argc != 7) || sizeof(int) != 4 || sizeof(double) != 8 ||
      FLT_EVAL_METHOD != 0) return 2;
  if (strcmp(argv[1], "emit") && strcmp(argv[1], "measure") &&
      strcmp(argv[1], "memory") && strcmp(argv[1], "identify") && strcmp(argv[1], "reference") &&
      strcmp(argv[1], "trial")) return 2;
  if (!fixture_shape(argv[2]) || xppe_load(argv[2], 0, NULL) != XPPE_OK || NODE <= 0 || FIX_VAR || NMarkov ||
      xppe_count(XPPE_COLUMNS) != NODE + 1) {
    fprintf(stderr, "Expected an eligible generated explicit RK4 fixture. %s\n", xppe_error());
    return 1;
  }
  if (rhs != my_rhs) {
    fputs("Expected the ordinary XPPAUT vector field.\n", stderr);
    return 1;
  }
  if (argc == 3 && !strcmp(argv[1], "emit")) return emit_kernel();
  rhs = dispatch_rhs;
  if (argc == 4 && !strcmp(argv[1], "measure")) return benchmark(argv[3]);
  if (argc == 4 && !strcmp(argv[1], "identify")) return identify_gain(argv[3]);
  if (argc == 4 && !strcmp(argv[1], "reference")) return save_trace(argv[3]);
  if (argc == 7 && !strcmp(argv[1], "trial")) {
    char *end;
    double value = strtod(argv[5], &end);
    if (end == argv[5] || *end || !isfinite(value)) return 1;
    if (strcmp(argv[4], "-") && xppe_set_number(argv[4], value) != XPPE_OK) return 1;
    if (strcmp(argv[6], "-")) {
      compiled = load_kernel(argv[6]);
      if (!compiled) return 1;
      use_compiled = 1;
    }
    return save_trace(argv[3]);
  }
  if (!strcmp(argv[1], "memory")) return measure_memory(argc == 4 ? argv[3] : NULL);
  return 2;
}
