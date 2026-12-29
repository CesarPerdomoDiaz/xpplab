/* One single-threaded process per legacy model. engine/api owns the dynamic
 * loader, ABI layouts and numerical operations. Only values cross the pipes. */
#include "xpp_instance.h"
#include <limits.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#define dup _dup
#define dup2 _dup2
#define fileno _fileno
#define fdopen _fdopen
#define NULL_DEVICE "NUL"
#else
#include <unistd.h>
#define NULL_DEVICE "/dev/null"
#endif

#define FRAME_LIMIT (64u * 1024u * 1024u)
#define ARG_LIMIT (1u * 1024u * 1024u)
#define BAD_INPUT (-100)
#define MAX_ARGS 3
_Static_assert(sizeof(double) == 8 && sizeof(int) == 4,
               "unsupported wire types");
/* APIs 31 through 37 append controls and numerical queries. Wire payloads are unchanged. */
_Static_assert(XPPE_API_VERSION == 37,
               "review the Rust adapter before changing ABI");

typedef struct {
  unsigned char *data;
  uint32_t len;
} Arg;
typedef struct {
  unsigned char *data;
  uint32_t len, capacity;
  int failed;
} Buffer;
static xpp_instance *engine;
static XppeModelSource *source;
#define API engine->api

static void append(Buffer *b, const void *data, size_t n) {
  if (b->failed || n > FRAME_LIMIT - b->len) {
    b->failed = 1;
    return;
  }
  uint32_t needed = b->len + (uint32_t)n;
  if (needed > b->capacity) {
    uint32_t size = needed > b->capacity * 2 ? needed : b->capacity * 2;
    if (size > FRAME_LIMIT)
      size = FRAME_LIMIT;
    unsigned char *p = realloc(b->data, size);
    if (!p) {
      b->failed = 1;
      return;
    }
    b->data = p;
    b->capacity = size;
  }
  if (n)
    memcpy(b->data + b->len, data, n);
  b->len = needed;
}

static void integer(Buffer *b, int x) { append(b, &x, sizeof x); }
static void bytes(Buffer *b, const void *p, size_t n) {
  if (n > FRAME_LIMIT) {
    b->failed = 1;
    return;
  }
  integer(b, (int)n);
  append(b, p, n);
}
static void string(Buffer *b, const char *s) {
  if (!s) {
    b->failed = 1;
    return;
  }
  bytes(b, s, strlen(s));
}
static int is_text(Arg a) { return !memchr(a.data, 0, a.len); }
static const char *str(Arg a) { return (const char *)a.data; }
static double scalar(Arg a) {
  double x;
  memcpy(&x, a.data, sizeof x);
  return x;
}

static int table(Buffer *out, int analysis) {
  int n = analysis ? API.xppe_result_rows() : API.xppe_rows();
  int cols = analysis ? API.xppe_result_count() : API.xppe_count(XPPE_COLUMNS);
  if (n < 0 || n > (int)(FRAME_LIMIT / sizeof(double)) || cols < 0 ||
      cols > 65536 || (uint64_t)n * cols > FRAME_LIMIT / sizeof(double))
    return BAD_INPUT;
  integer(out, n);
  integer(out, cols);
  double *values = malloc((n ? (size_t)n : 1) * sizeof *values);
  if (!values)
    return BAD_INPUT;
  int rc = 0;
  for (int j = 0; j < cols && !out->failed; ++j) {
    string(out,
           analysis ? API.xppe_result_name(j) : API.xppe_name(XPPE_COLUMNS, j));
    rc = analysis ? API.xppe_result_column(j, values, n)
                  : API.xppe_column(j, values, n);
    if (rc != n) {
      free(values);
      return rc < 0 ? rc : BAD_INPUT;
    }
    append(out, values, (size_t)n * sizeof *values);
  }
  free(values);
  return 0;
}

static int command(int op, unsigned count, Arg a[], Buffer *out,
                   const char **error) {
  if (op == 'O' && !engine && count == 2 && is_text(a[0]) && is_text(a[1])) {
    static char why[1024];
    engine = xpp_instance_open(str(a[0]), why, sizeof why);
    if (!engine) {
      *error = why;
      return BAD_INPUT;
    }
    if (API.xppe_api_version() < 30 || API.xppe_api_version() > 37) {
      *error = "expected C engine API 30 through 37";
      return BAD_INPUT;
    }
    int rc = API.xppe_load(str(a[1]), 0, NULL);
    if (!rc)
      integer(out, API.xppe_api_version());
    return rc;
  }
  if (!engine)
    return BAD_INPUT;
  switch (op) {
  case 'N': {
    if (count != 1 || a[0].len != 1 || a[0].data[0] > XPPE_SETS)
      return BAD_INPUT;
    int list = a[0].data[0], n = API.xppe_count(list);
    if (n < 0 || n > 65536)
      return BAD_INPUT;
    integer(out, n);
    for (int i = 0; i < n; ++i)
      string(out, API.xppe_name(list, i));
    return 0;
  }
  case 'G':
  case 'A': {
    double x = 0;
    if (count != 1 || !is_text(a[0]))
      return BAD_INPUT;
    int rc = op == 'G' ? API.xppe_get(str(a[0]), &x)
                       : API.xppe_auto_get(str(a[0]), &x);
    append(out, &x, sizeof x);
    return rc;
  }
  case 'S':
    if (count != 2 || !is_text(a[0]) || !is_text(a[1]))
      return BAD_INPUT;
    return API.xppe_set(str(a[0]), str(a[1]));
  case 'D': {
    int n = API.xppe_count(XPPE_VARIABLES);
    if (count != 2 || a[0].len != sizeof(double) || n <= 0 ||
        (unsigned)n > ARG_LIMIT / sizeof(double) ||
        a[1].len != (size_t)n * sizeof(double))
      return BAD_INPUT;
    double *dx = malloc((size_t)n * sizeof *dx);
    if (!dx)
      return BAD_INPUT;
    /* XPPE_VARIABLES can include discrete Markov states after the ODEs.
       rhs writes only the dynamical prefix. Mark untouched slots explicitly. */
    for (int i = 0; i < n; ++i)
      dx[i] = NAN;
    int rc =
        API.xppe_rhs(scalar(a[0]), (const double *)(const void *)a[1].data, dx);
    append(out, dx, (size_t)n * sizeof *dx);
    free(dx);
    return rc;
  }
  case 'R': {
    if (count)
      return BAD_INPUT;
    int rc = API.xppe_run();
    if (rc < 0 && rc != XPPE_ERR_BOUND && rc != XPPE_ERR_NUMERIC)
      return rc;
    integer(out, rc);
    string(out, rc < 0 ? API.xppe_error() : "");
    const char *diagnostics = API.xppe_run_diagnostics(NULL);
    string(out, diagnostics ? diagnostics : "");
    return table(out, 0);
  }
  case 'Q': {
    if (count)
      return BAD_INPUT;
    XppeRunInfo info;
    if (!API.xppe_run_diagnostics(&info)) {
      integer(out, 0);
      return 0;
    }
    integer(out, 1);
    append(out, &info.requested_end_time, sizeof(double));
    append(out, &info.solver_time, sizeof(double));
    append(out, &info.last_sample_time, sizeof(double));
    integer(out, info.status);
    integer(out, info.event);
    return 0;
  }
  case 'H': {
    if (count != 3 || !is_text(a[0]) || a[1].len != 4 || a[2].len != 16)
      return BAD_INPUT;
    int bins;
    double ends[2];
    memcpy(&bins, a[1].data, sizeof bins);
    memcpy(ends, a[2].data, sizeof ends);
    if (bins < 1 || bins > 100000 || !isfinite(ends[0]) || !isfinite(ends[1]) ||
        ends[0] >= ends[1])
      return BAD_INPUT;
    int rc = API.xppe_histogram(str(a[0]), bins, ends[0], ends[1], NULL);
    return rc < 0 ? rc : table(out, 1);
  }
  case 'B': {
    if (count != 1 || !is_text(a[0]))
      return BAD_INPUT;
    int rc = API.xppe_auto_parameters(str(a[0]), NULL);
    if (rc < 0)
      return rc;
    rc = API.xppe_auto_run("s");
    if (rc >= 0)
      integer(out, API.xppe_auto_count());
    return rc;
  }
  case 'I': {
    int index;
    xppe_auto_point_info p;
    if (count != 1 || a[0].len != sizeof index)
      return BAD_INPUT;
    memcpy(&index, a[0].data, sizeof index);
    int rc = API.xppe_auto_point(index, &p);
    if (rc < 0)
      return rc;
    integer(out, p.branch);
    integer(out, p.point);
    integer(out, p.label);
    integer(out, p.stable);
    integer(out, p.periodic);
    integer(out, p.two_parameter);
    append(out, &p.par1, 8);
    append(out, &p.par2, 8);
    append(out, &p.norm, 8);
    append(out, &p.period, 8);
    string(out, p.type_name);
    return 0;
  }
  case 'C':
    return count == 0 ? API.xppe_auto_reset() : BAD_INPUT;
  case 'P': {
    if (count != 1)
      return BAD_INPUT;
    XppeModelSource *next = NULL;
    int rc = API.xppe_model_parse(str(a[0]), a[0].len, &next);
    if (rc == 0) {
      API.xppe_model_free(source);
      source = next;
    }
    return rc;
  }
  case 'F':
    if (count)
      return BAD_INPUT;
    API.xppe_model_free(source);
    source = NULL;
    return 0;
  case 'T': {
    if (!source || count)
      return BAD_INPUT;
    size_t n = 0;
    const char *p = API.xppe_model_text(source, &n);
    uint64_t revision = API.xppe_model_revision(source);
    if (!p && n)
      return BAD_INPUT;
    append(out, &revision, sizeof revision);
    bytes(out, p, n);
    return 0;
  }
  case 'E':
  case 'U':
  case 'Y': {
    if (!source || count != (op == 'E' ? 3u : 1u) || a[0].len != 8)
      return BAD_INPUT;
    uint64_t revision;
    memcpy(&revision, a[0].data, sizeof revision);
    int rc;
    if (op == 'E') {
      if (!is_text(a[1]) || !is_text(a[2]))
        return BAD_INPUT;
      rc = API.xppe_model_edit_number(source, revision, XPPE_SOURCE_PARAMETER,
                                      str(a[1]), str(a[2]));
    } else {
      rc = op == 'U' ? API.xppe_model_undo(source, revision)
                     : API.xppe_model_redo(source, revision);
    }
    if (rc >= 0)
      integer(out, rc);
    return rc;
  }
  default:
    return BAD_INPUT;
  }
}

int main(void) {
  const uint32_t one = 1;
  if (*(const unsigned char *)&one != 1)
    return 1;
#ifdef _WIN32
  _setmode(fileno(stdin), _O_BINARY);
  _setmode(fileno(stdout), _O_BINARY);
#endif
  FILE *in = fdopen(dup(fileno(stdin)), "rb");
  FILE *wire = fdopen(dup(fileno(stdout)), "wb");
  /* XPPAUT or its dependencies may use stdio directly. Keep protocol fds
     separate and ensure a legacy interactive prompt sees EOF. */
  if (!in || !wire || !freopen(NULL_DEVICE, "rb", stdin) ||
      dup2(fileno(stderr), fileno(stdout)) < 0)
    return 1;
  int op, failed = 0;
  while ((op = fgetc(in)) != EOF) {
    int count = fgetc(in);
    Arg args[MAX_ARGS] = {{0}};
    Buffer out = {0};
    const char *error = NULL;
    if (count < 0 || count > MAX_ARGS) {
      failed = 1;
      break;
    }
    for (int i = 0; i < count; ++i) {
      Arg *arg = &args[i];
      if (fread(&arg->len, 4, 1, in) != 1 || arg->len > ARG_LIMIT ||
          !(arg->data = malloc((size_t)arg->len + 1)) ||
          fread(arg->data, 1, arg->len, in) != arg->len) {
        failed = 1;
        break;
      }
      arg->data[arg->len] = 0;
    }
    int rc =
        failed ? BAD_INPUT : command(op, (unsigned)count, args, &out, &error);
    if (out.failed) {
      error = "response exceeds capacity";
      rc = BAD_INPUT;
    }
    if (rc < 0) {
      out.len = 0;
      out.failed = 0;
      string(&out, error             ? error
                   : rc == BAD_INPUT ? "invalid request or adapter limit"
                                     : API.xppe_error());
    } else
      rc = 0;
    if (out.failed || fwrite(&rc, 4, 1, wire) != 1 ||
        fwrite(&out.len, 4, 1, wire) != 1 ||
        (out.len && fwrite(out.data, 1, out.len, wire) != out.len) ||
        fflush(wire) != 0)
      failed = 1;
    for (int i = 0; i < count; ++i)
      free(args[i].data);
    free(out.data);
    if (failed || rc == XPPE_ERR_FATAL || (op == 'O' && rc < 0))
      break;
  }
  if (source)
    API.xppe_model_free(source);
  xpp_instance_close(engine);
  fclose(wire);
  fclose(in);
  return failed;
}
