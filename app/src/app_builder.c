#include "app.h"
#include "file_utf8.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void app_builder_close(App *a) {
  if (!a->builder_engine) return;
  a->builder_engine->api.xppe_model_free(a->builder);
  xpp_instance_close(a->builder_engine);
  a->builder_engine = NULL;
  a->builder = NULL;
}

bool app_builder_sync(App *a) {
  if (a->editor_has_nul) {
    app_log(a, "error: the source has embedded NUL bytes and cannot be edited in the builder");
    return false;
  }
  if (!a->builder_engine) {
    char error[256];
    a->builder_engine = xpp_instance_open(a->engine_path, error, sizeof error);
    if (!a->builder_engine) {
      app_log(a, "error: cannot open the model builder: %s", error);
      return false;
    }
  }
  xpp_engine_api *x = &a->builder_engine->api;
  size_t length = strlen(a->editor), last;
  const char *source = x->xppe_model_text(a->builder, &last);
  if (source && last == length && strcmp(a->builder_path, a->model_path) == 0 &&
      memcmp(source, a->editor, length) == 0) return true;
  XppeModelSource *draft;
  if (x->xppe_model_parse(a->editor, length, &draft) != XPPE_OK) {
    app_log(a, "error: %s", x->xppe_error());
    return false;
  }
  x->xppe_model_free(a->builder);
  a->builder = draft;
  snprintf(a->builder_path, sizeof a->builder_path, "%s", a->model_path);
  a->builder_echo = false;
  a->builder_refused = false;
  return true;
}

static void echo_source(App *a) {
  if (a->builder_echo) return;
  static const char digits[] = "0123456789abcdef";
  const unsigned char *source = (const unsigned char *)a->editor;
  bool console = a->echo.console;
  a->echo.console = false;
  echo_line(a, "b = xs.ModelBuilder(bytes.fromhex(");
  while (*source) {
    char line[2049];
    size_t offset = 0;
    while (*source && offset + 2 < sizeof line) {
      unsigned char c = *source++;
      line[offset++] = digits[c >> 4];
      line[offset++] = digits[c & 15];
    }
    line[offset] = '\0';
    echo_line(a, "    \"%s\"", line);
  }
  if (!*a->editor) echo_line(a, "    \"\"");
  echo_line(a, "))");
  a->echo.console = console;
  a->builder_echo = true;
}

static bool changed(App *a, int rc, bool outer, int kind, const char *name,
                    const char *value, size_t line, bool inserting, bool redo) {
  xpp_engine_api *x = &a->builder_engine->api;
  if (rc < 0) app_log(a, "error: %s", x->xppe_error());
  if (rc <= 0) {
    echo_end(a);
    return false;
  }
  a->builder_refused = false;
  if (outer) {
    echo_source(a);
    if (inserting) {
      char quoted[4096];
      echo_line(a, "b.insert(%s)", echo_str(value, quoted, sizeof quoted));
    } else if (line) {
      char quoted[4096];
      echo_line(a, "b.expression(%zu, %s)", line, echo_str(value, quoted, sizeof quoted));
    } else if (name) {
      char key[80], number[180];
      const char *method = kind == XPPE_SOURCE_CONSTANT ? "number" :
                           kind == XPPE_SOURCE_OPTION ? "option" :
                           kind == XPPE_SOURCE_PARAMETER ? "par" : "init";
      echo_line(a, "b.%s(**{%s: %s})", method,
                echo_str(name, key, sizeof key), echo_str(value, number, sizeof number));
    } else {
      echo_line(a, "b.%s()", redo ? "redo" : "undo");
    }
  }
  size_t length;
  const char *text = x->xppe_model_text(a->builder, &length);
  memcpy(a->editor, text, length);
  a->editor[length] = '\0';
  a->editor_dirty = true;
  app_status(a, "Model source changed. Apply to reload and simulate.");
  echo_end(a);
  return true;
}

static bool reserve_editor(App *a, size_t extra) {
  size_t length = strlen(a->editor);
  if (extra >= SIZE_MAX - length) return false;
  size_t cap = length + extra + 1;
  if (cap > a->editor_cap) {
    char *buffer = realloc(a->editor, cap);
    if (!buffer) {
      app_log(a, "error: cannot enlarge the editor buffer");
      return false;
    }
    a->editor = buffer;
    a->editor_cap = cap;
  }
  return true;
}

static bool edit_source(App *a, int kind, const char *name, size_t line, const char *value,
                        bool inserting) {
  if (!app_builder_sync(a) || !reserve_editor(a, strlen(value) + (inserting ? 4 : 0))) return false;
  xpp_engine_api *x = &a->builder_engine->api;
  bool outer = echo_begin(a);
  uint64_t revision = x->xppe_model_revision(a->builder);
  int rc;
  if (inserting) rc = x->xppe_model_insert(a->builder, revision, value);
  else if (line) rc = x->xppe_model_edit_expression(a->builder, revision, line, value);
  else rc = x->xppe_model_edit_number(a->builder, revision, kind, name, value);
  return changed(a, rc, outer, kind, name, value, line, inserting, false);
}

bool app_builder_edit(App *a, int kind, const char *name, const char *value) {
  return edit_source(a, kind, name, 0, value, false);
}

bool app_builder_insert(App *a, const char *declaration) {
  return edit_source(a, XPPE_SOURCE_OPAQUE, NULL, 0, declaration, true);
}

bool app_builder_manage(App *a, const char *kind, const char *name, const char *replacement,
                        bool inline_value) {
  static const char *const kinds[] = {
    [XPPE_SOURCE_DIFFERENTIAL] = "ode", [XPPE_SOURCE_MAP] = "map", [XPPE_SOURCE_FIXED] = "fixed",
    [XPPE_SOURCE_AUXILIARY] = "aux", [XPPE_SOURCE_PARAMETER] = "par", [XPPE_SOURCE_INITIAL] = "init",
    [XPPE_SOURCE_OPTION] = "option", [XPPE_SOURCE_SOLVE] = "solve",
    [XPPE_SOURCE_CONSTANT] = "number",
    [XPPE_SOURCE_FUNCTION] = "function",
  };
  int index;
  for (index = 0; index < (int)(sizeof kinds / sizeof *kinds); ++index)
    if (kinds[index] && !strcmp(kinds[index], kind)) break;
  if (index == (int)(sizeof kinds / sizeof *kinds)) {
    app_log(a, "error: choose ode, map, fixed, aux, par, init, option, solve, number or function");
    return false;
  }
  if (!app_builder_sync(a)) return false;
  if ((replacement || inline_value) && *name) {
    /* XPPAUT accepts up to 39 bytes of numeric literal, surrounded by parentheses. */
    size_t old = strlen(name), next = inline_value ? 41 : strlen(replacement);
    if (old >= APP_NAME_LEN || (!inline_value && next >= APP_NAME_LEN)) {
      app_status(a, "The declaration name is too long.");
      return false;
    }
    size_t occurrences = strlen(a->editor) / old;
    if (next > old && (occurrences > SIZE_MAX / (next - old) ||
        !reserve_editor(a, occurrences * (next - old)))) return false;
  }
  xpp_engine_api *x = &a->builder_engine->api;
  bool outer = echo_begin(a);
  uint64_t revision = x->xppe_model_revision(a->builder);
  int rc;
  if (inline_value) rc = x->xppe_model_inline_parameter(a->builder, revision, name);
  else if (replacement) rc = x->xppe_model_rename(a->builder, revision, index, name, replacement);
  else rc = x->xppe_model_remove(a->builder, revision, index, name);
  a->builder_refused = rc < 0;
  if (rc > 0 && outer) {
    char old[2500], next[2500];
    echo_source(a);
    if (inline_value)
      echo_line(a, "b.inline_parameter(%s)", echo_str(name, old, sizeof old));
    else if (replacement)
      echo_line(a, "b.rename(\"%s\", %s, %s)", kinds[index], echo_str(name, old, sizeof old),
                echo_str(replacement, next, sizeof next));
    else
      echo_line(a, "b.remove(\"%s\", %s)", kinds[index], echo_str(name, old, sizeof old));
  }
  if (rc < 0) app_status(a, "%s", x->xppe_error());
  return changed(a, rc, false, 0, NULL, NULL, 0, false, false);
}

bool app_builder_expression(App *a, size_t line, const char *expression) {
  return edit_source(a, XPPE_SOURCE_OPAQUE, NULL, line, expression, false);
}

bool app_builder_history(App *a, bool redo) {
  if (!app_builder_sync(a)) return false;
  xpp_engine_api *x = &a->builder_engine->api;
  uint64_t revision = x->xppe_model_revision(a->builder);
  bool outer = echo_begin(a);
  int rc = redo ? x->xppe_model_redo(a->builder, revision)
                : x->xppe_model_undo(a->builder, revision);
  if (rc == 0) app_status(a, redo ? "No source edit to redo." : "No source edit to undo.");
  return changed(a, rc, outer, 0, NULL, NULL, 0, false, redo);
}

bool app_builder_write(App *a, const char *path) {
  if (!app_builder_sync(a)) return false;
  FILE *out = app_fopen_utf8(path, "wb");
  if (!out) {
    app_log(a, "error: cannot write %s", path);
    return false;
  }
  bool ok = fputs(a->editor, out) != EOF;
  ok = fclose(out) == 0 && ok;
  if (!ok) {
    app_log(a, "error: could not finish writing %s", path);
    return false;
  }
  char absolute[2100], quoted[4300];
  bool outer = echo_begin(a);
  if (outer) {
    echo_source(a);
    echo_abs_path(path, absolute, sizeof absolute);
    echo_line(a, "from pathlib import Path");
    echo_line(a, "_ = Path(%s).write_bytes(b.source_bytes)",
              echo_str(absolute, quoted, sizeof quoted));
  }
  echo_end(a);
  app_log(a, "Wrote model draft to %s", path);
  return true;
}
