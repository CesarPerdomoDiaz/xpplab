#include "ode_source.h"

#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *fixture;

#define CHECK(condition) do { \
  if (!(condition)) { \
    fprintf(stderr, "%s, line %d: %s\n", fixture, __LINE__, #condition); \
    exit(1); \
  } \
} while (0)

static bool equals(const XppOdeSource *view, XppOdeSpan span, const char *text) {
  return span.end - span.start == strlen(text) &&
    memcmp(view->bytes + span.start, text, span.end - span.start) == 0;
}

static XppOdeSource *round_trip(const char *bytes, size_t length) {
  XppOdeSource *view = xpp_ode_source_read(bytes, length);
  char *output = malloc(length ? length : 1);
  size_t offset = 0, line = 1, field = 0;
  CHECK(view && output);
  CHECK(view->length == length && view->bytes != bytes);
  for (size_t i = 0; i < view->item_count; i++) {
    XppOdeItem item = view->items[i];
    CHECK(item.source.start == offset && item.source.end > offset);
    CHECK(item.source.end <= length);
    CHECK(item.first_line == line && item.line_count > 0);
    CHECK(item.source.end == length || view->bytes[item.source.end - 1] == '\n');
    size_t lines = view->bytes[item.source.end - 1] != '\n';
    for (size_t j = offset; j < item.source.end; j++)
      if (view->bytes[j] == '\n') lines++;
    CHECK(lines == item.line_count);
    CHECK(item.first_field == field && field <= view->field_count);
    CHECK(item.field_count <= view->field_count - field);
    if (item.kind == XPP_ODE_OPAQUE || item.kind == XPP_ODE_TRAILER)
      CHECK(item.field_count == 0);
    for (size_t j = 0; j < item.field_count; j++) {
      XppOdeField entry = view->fields[field++];
      CHECK(entry.name.start >= offset && entry.name.end >= entry.name.start);
      CHECK(entry.name.end <= entry.value.start);
      CHECK(entry.value.end >= entry.value.start && entry.value.end <= item.source.end);
    }
    memcpy(output + offset, view->bytes + item.source.start, item.source.end - offset);
    offset = item.source.end;
    line += lines;
  }
  CHECK(offset == length && field == view->field_count);
  CHECK(!length || memcmp(output, bytes, length) == 0);
  free(output);
  return view;
}

static void expected(const XppOdeSource *view, size_t at, XppOdeKind kind,
                     size_t lines, size_t fields) {
  CHECK(at < view->item_count);
  CHECK(view->items[at].kind == kind);
  CHECK(view->items[at].line_count == lines && view->items[at].field_count == fields);
}

static void expected_field(const XppOdeSource *view, size_t item, size_t field,
                           const char *name, const char *value) {
  CHECK(field < view->items[item].field_count);
  XppOdeField entry = view->fields[view->items[item].first_field + field];
  CHECK(equals(view, entry.name, name));
  CHECK(equals(view, entry.value, value));
}

static void scalar_statements(void) {
  char text[] = "# Caf\xc3\xa9\r\n\n dA234567890/dt = -A234567890\r\n"
                "PARAM A = 1 , B=.5e+2\ninitial A=+1 B=2.\r\n"
                "A(0) = 2*pi\nAUX out = A+B\n@ DT=.05, METH=rungekutta xp=A\r\n"
                "A(t+1)=A\nmass = 2*A\nsolv Y\nSOLVE Z = 3\r\n0= Y+Z-A\n"
                "done\nA'=text after done";
  fixture = "mixed-line-ending scalar model";
  XppOdeSource *view = round_trip(text, sizeof text - 1);
  XppOdeSource *second = round_trip("x'=0", 4);
  memset(text, '!', sizeof text - 1);
  CHECK(view->item_count == 15 && second->item_count == 1);
  expected_field(second, 0, 0, "x", "0");
  expected(view, 0, XPP_ODE_COMMENT, 1, 0);
  expected(view, 1, XPP_ODE_BLANK, 1, 0);
  expected(view, 2, XPP_ODE_DIFFERENTIAL, 1, 1);
  expected_field(view, 2, 0, "A234567890", "-A234567890");
  expected(view, 3, XPP_ODE_PARAMETER, 1, 2);
  expected_field(view, 3, 0, "A", "1");
  expected_field(view, 3, 1, "B", ".5e+2");
  expected(view, 4, XPP_ODE_INITIAL, 1, 2);
  expected_field(view, 4, 1, "B", "2.");
  expected(view, 5, XPP_ODE_INITIAL, 1, 1);
  expected_field(view, 5, 0, "A", "2*pi");
  expected(view, 6, XPP_ODE_AUXILIARY, 1, 1);
  expected_field(view, 6, 0, "out", "A+B");
  expected(view, 7, XPP_ODE_OPTION, 1, 3);
  expected_field(view, 7, 1, "METH", "rungekutta");
  expected(view, 8, XPP_ODE_MAP, 1, 1);
  expected(view, 9, XPP_ODE_FIXED, 1, 1);
  expected_field(view, 9, 0, "mass", "2*A");
  expected(view, 10, XPP_ODE_SOLVE, 1, 1);
  expected_field(view, 10, 0, "Y", "");
  expected(view, 11, XPP_ODE_SOLVE, 1, 1);
  expected_field(view, 11, 0, "Z", "3");
  expected(view, 12, XPP_ODE_RESIDUAL, 1, 1);
  expected_field(view, 12, 0, "", "Y+Z-A");
  expected(view, 13, XPP_ODE_DONE, 1, 0);
  expected(view, 14, XPP_ODE_TRAILER, 1, 0);
  xpp_ode_source_free(second);
  xpp_ode_source_free(view);
}

static void opaque_boundaries(void) {
  const char text[] = "#include ../model.inc\r\n"
                      "markov z 2\nx'=inside state table\ny'=second row\n"
                      "mass = 1\ngroup g 1\nz'=inside group\n"
                      "%[1..2]\nx'=inside array\n%\n"
                      "x'=continued \\\r\ny'=still continued\n"
                      "y'=-y\n\"tutorial\nx'=ambiguous tutorial text\n\"continued\n"
                      "done\r\nx'=-x\n";
  fixture = "opaque blocks";
  XppOdeSource *view = round_trip(text, sizeof text - 1);
  CHECK(view->item_count == 10);
  expected(view, 0, XPP_ODE_OPAQUE, 1, 0);
  expected(view, 1, XPP_ODE_OPAQUE, 3, 0);
  expected(view, 2, XPP_ODE_FIXED, 1, 1);
  expected(view, 3, XPP_ODE_OPAQUE, 2, 0);
  expected(view, 4, XPP_ODE_OPAQUE, 3, 0);
  expected(view, 5, XPP_ODE_OPAQUE, 2, 0);
  expected(view, 6, XPP_ODE_DIFFERENTIAL, 1, 1);
  expected(view, 7, XPP_ODE_OPAQUE, 3, 0);
  expected(view, 8, XPP_ODE_DONE, 1, 0);
  expected(view, 9, XPP_ODE_TRAILER, 1, 0);
  xpp_ode_source_free(view);

  const char malformed[] = "markov z nonsense\nx'=uncertain\n";
  view = round_trip(malformed, sizeof malformed - 1);
  CHECK(view->item_count == 1);
  expected(view, 0, XPP_ODE_OPAQUE, 2, 0);
  xpp_ode_source_free(view);

  const char continued[] = "markov z \\\n2\nx'=uncertain\ny'=uncertain";
  view = round_trip(continued, sizeof continued - 1);
  CHECK(view->item_count == 1);
  expected(view, 0, XPP_ODE_OPAQUE, 4, 0);
  xpp_ode_source_free(view);
}

static void source_limits(void) {
  const char unsupported[] = "A234567890x'=0\npar a=1,b=2*pi\n0 = f\r\n"
                             "A[1..2]'=0\npar d=2\nx'=q\rpar y=2";
  fixture = "unsupported statements and ambiguous delimiters";
  XppOdeSource *view = round_trip(unsupported, sizeof unsupported - 1);
  CHECK(view->item_count == 6 && view->field_count == 1);
  for (size_t i = 0; i < 4; i++) expected(view, i, XPP_ODE_OPAQUE, 1, 0);
  expected(view, 4, XPP_ODE_PARAMETER, 1, 1);
  expected_field(view, 4, 0, "d", "2");
  expected(view, 5, XPP_ODE_OPAQUE, 1, 0);
  xpp_ode_source_free(view);

  fixture = "empty and raw source";
  view = round_trip(NULL, 0);
  CHECK(view->item_count == 0);
  xpp_ode_source_free(view);
  CHECK(xpp_ode_source_read(NULL, 2) == NULL);

  const char raw[] = "x'=1\n# invalid \xed\xa0\x80\n";
  view = round_trip(raw, sizeof raw - 1);
  CHECK(view->item_count == 1);
  expected(view, 0, XPP_ODE_OPAQUE, 2, 0);
  xpp_ode_source_free(view);
  const char binary[] = "x'=1\n\0par a=1\n";
  view = round_trip(binary, sizeof binary - 1);
  CHECK(view->item_count == 1);
  expected(view, 0, XPP_ODE_OPAQUE, 2, 0);
  xpp_ode_source_free(view);

  const char legacy[] = "2\npar a=1\nx'=some old syntax";
  view = round_trip(legacy, sizeof legacy - 1);
  CHECK(view->item_count == 1);
  expected(view, 0, XPP_ODE_OPAQUE, 3, 0);
  xpp_ode_source_free(view);

  char *long_line = malloc(100001);
  CHECK(long_line);
  memset(long_line, '?', 100000);
  long_line[100000] = '\n';
  view = round_trip(long_line, 100001);
  CHECK(view->item_count == 1);
  expected(view, 0, XPP_ODE_OPAQUE, 1, 0);
  xpp_ode_source_free(view);
  free(long_line);
}

static bool source_item(const XppOdeSource *view, const char *prefix,
                        XppOdeKind kind, size_t lines) {
  size_t n = strlen(prefix);
  for (size_t i = 0; i < view->item_count; i++) {
    XppOdeItem item = view->items[i];
    if (item.kind == kind && item.line_count == lines &&
        item.source.end - item.source.start >= n &&
        memcmp(view->bytes + item.source.start, prefix, n) == 0) return true;
  }
  return false;
}

static void scalar_patches(void) {
  const char text[] = "# cafe\r\nparam Rate = .5, k=10\ninitial x=1\r\n"
                      "x'=Rate*x*(1-x/k)\nset slow {rate=.25}\ndone";
  const char changed[] = "# cafe\r\nparam Rate = 2.25e-1, k=10\ninitial x=1\r\n"
                         "x'=Rate*x*(1-x/k)\nset slow {rate=.25}\ndone";
  fixture = "reversible parameter patch";
  XppOdeSource *view = round_trip(text, sizeof text - 1);
  XppOdeSource *edited, *undone, *redone, *rejected;
  XppOdePatch *patch, *undo, *redo, *again, *unused;
  CHECK(xpp_ode_scalar_patch(view, 8, XPP_ODE_PARAMETER, "RATE", "2.25e-1", &patch)
        == XPP_ODE_EDIT_OK);
  CHECK(xpp_ode_patch_apply(view, 9, patch, &rejected, &unused) == XPP_ODE_EDIT_STALE);
  CHECK(!rejected && !unused);
  CHECK(xpp_ode_patch_apply(view, 8, patch, &edited, &undo) == XPP_ODE_EDIT_OK);
  CHECK(edited->length == sizeof changed - 1);
  CHECK(memcmp(edited->bytes, changed, edited->length) == 0);
  CHECK(memcmp(view->bytes, text, view->length) == 0);
  CHECK(xpp_ode_patch_apply(edited, 9, undo, &undone, &redo) == XPP_ODE_EDIT_OK);
  CHECK(undone->length == sizeof text - 1 && memcmp(undone->bytes, text, undone->length) == 0);
  CHECK(xpp_ode_patch_apply(undone, 10, redo, &redone, &again) == XPP_ODE_EDIT_OK);
  CHECK(redone->length == sizeof changed - 1 && memcmp(redone->bytes, changed, redone->length) == 0);
  xpp_ode_patch_free(patch);
  xpp_ode_patch_free(undo);
  xpp_ode_patch_free(redo);
  xpp_ode_patch_free(again);
  xpp_ode_source_free(edited);
  xpp_ode_source_free(undone);
  xpp_ode_source_free(redone);
  CHECK(xpp_ode_scalar_patch(view, 10, XPP_ODE_INITIAL, "X", "1", &patch)
        == XPP_ODE_EDIT_UNCHANGED && !patch);
  CHECK(xpp_ode_scalar_patch(view, 10, XPP_ODE_INITIAL, "x", "-.125", &patch)
        == XPP_ODE_EDIT_OK);
  CHECK(xpp_ode_patch_apply(view, 10, patch, &edited, &undo) == XPP_ODE_EDIT_OK);
  expected_field(edited, 2, 0, "x", "-.125");
  xpp_ode_patch_free(patch);
  xpp_ode_patch_free(undo);
  xpp_ode_source_free(edited);
  CHECK(xpp_ode_scalar_patch(view, 8, XPP_ODE_PARAMETER, "rate", "1e999", &patch)
        == XPP_ODE_EDIT_INVALID && !patch);
  CHECK(xpp_ode_scalar_patch(view, 8, XPP_ODE_PARAMETER, "k",
                            "00000000000000000000000000000000000000001", &patch)
        == XPP_ODE_EDIT_INVALID && !patch);
  xpp_ode_source_free(view);

  static const struct {
    const char *text;
    XppOdeKind kind;
    XppOdeEditResult result;
  } refusals[] = {
    {"par x=1\nPARAMETER X=2\ndone\n", XPP_ODE_PARAMETER, XPP_ODE_EDIT_AMBIGUOUS},
    {"par x=1\npara x=2\ndone\n", XPP_ODE_PARAMETER, XPP_ODE_EDIT_AMBIGUOUS},
    {"par x=1\n#include constants.inc\ndone\n", XPP_ODE_PARAMETER, XPP_ODE_EDIT_AMBIGUOUS},
    {"init x=1\nX(0)=2\ndone\n", XPP_ODE_INITIAL, XPP_ODE_EDIT_AMBIGUOUS},
    {"x(0)=2*pi\ndone\n", XPP_ODE_INITIAL, XPP_ODE_EDIT_INVALID},
    {"par y=1\ndone\n", XPP_ODE_PARAMETER, XPP_ODE_EDIT_NOT_FOUND}
  };
  for (size_t i = 0; i < sizeof refusals / sizeof refusals[0]; i++) {
    fixture = refusals[i].text;
    view = round_trip(fixture, strlen(fixture));
    CHECK(xpp_ode_scalar_patch(view, 10, refusals[i].kind, "x", "3", &patch)
          == refusals[i].result && !patch);
    xpp_ode_source_free(view);
  }
}

static void model_file(const char *path) {
  FILE *file = fopen(path, "rb");
  fixture = path;
  CHECK(file);
  CHECK(fseek(file, 0, SEEK_END) == 0);
  long n = ftell(file);
  CHECK(n >= 0 && fseek(file, 0, SEEK_SET) == 0);
  size_t length = (size_t)n;
  char *bytes = malloc(length ? length : 1);
  CHECK(bytes && fread(bytes, 1, length, file) == length);
  CHECK(fclose(file) == 0);
  XppOdeSource *view = round_trip(bytes, length);
  if (strcmp(path, "engine/xppaut/ode/lecar.ode") == 0) {
    CHECK(source_item(view, "params iapp=", XPP_ODE_PARAMETER, 1));
    CHECK(source_item(view, "ica=", XPP_ODE_FIXED, 1));
    CHECK(source_item(view, "aux ica=", XPP_ODE_AUXILIARY, 1));
    CHECK(source_item(view, "\" ", XPP_ODE_OPAQUE, 11));
  } else if (strcmp(path, "engine/xppaut/ode/kepler.ode") == 0) {
    CHECK(source_item(view, "markov z 2", XPP_ODE_OPAQUE, 3));
    CHECK(source_item(view, "aux dd=", XPP_ODE_AUXILIARY, 1));
  } else if (strcmp(path, "engine/xppaut/canonical/cgl.ode") == 0) {
    CHECK(source_item(view, "%[1..126]", XPP_ODE_OPAQUE, 4));
    CHECK(source_item(view, "u127'=", XPP_ODE_DIFFERENTIAL, 1));
  } else if (strcmp(path, "engine/xppaut/ode/dae_ex2.ode") == 0) {
    CHECK(source_item(view, "0= xp", XPP_ODE_RESIDUAL, 1));
    CHECK(source_item(view, "solv xp=", XPP_ODE_SOLVE, 1));
  }
  xpp_ode_source_free(view);
  free(bytes);
}

int main(int argc, char **argv) {
  scalar_statements();
  opaque_boundaries();
  source_limits();
  scalar_patches();
  for (int i = 1; i < argc; i++) model_file(argv[i]);
  printf("ODE source: scalar and opaque fixtures, %d shipped files preserved\n", argc - 1);
  return 0;
}
