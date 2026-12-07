#include "ode_source.h"
#include "ode_setting.h"

#include <stdbool.h>
#include <math.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { SOURCE_NAME_MAX = 10 }; /* MXLEN in the XPPAUT expression parser. */
/* Allow space for the compiler's command wrapper in MAXEXPLEN and
 * its terminating zero in take_apart's 40-byte numeric token buffer. */
enum { SOURCE_DECLARATION_MAX = 1016, SOURCE_NUMBER_MAX = 39 };

typedef struct {
  const char *bytes;
  size_t pos, end;
} Cursor;

typedef struct {
  XppOdeItem *items;
  XppOdeField *fields;
  size_t item_count, item_capacity, field_count, field_capacity;
  bool allocation_failed;
} Reader;

static bool ascii_letter(char c) {
  return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
}

static bool digit(char c) { return c >= '0' && c <= '9'; }

static bool space(char c) { return c == ' ' || c == '\t'; }

static char ascii_lower(char c) {
  return c >= 'A' && c <= 'Z' ? (char)(c + ('a' - 'A')) : c;
}

static char peek(Cursor c) { return c.pos < c.end ? c.bytes[c.pos] : '\0'; }

static void skip_space(Cursor *c) {
  while (space(peek(*c))) c->pos++;
}

static bool take(Cursor *c, const char *literal) {
  size_t start = c->pos;
  while (*literal && ascii_lower(peek(*c)) == *literal) {
    literal++;
    c->pos++;
  }
  if (!*literal) return true;
  c->pos = start;
  return false;
}

static XppOdeSpan read_name(Cursor *c) {
  XppOdeSpan name = {c->pos, c->pos};
  if (ascii_letter(peek(*c))) {
    do {
      c->pos++;
    } while (ascii_letter(peek(*c)) || digit(peek(*c)) || peek(*c) == '_');
    name.end = c->pos;
  }
  return name;
}

static bool word_is(const char *text, XppOdeSpan word, const char *literal) {
  Cursor c = {text, word.start, word.end};
  return take(&c, literal) && c.pos == c.end;
}

static bool symbol_name(XppOdeSpan name) {
  return name.start < name.end && name.end - name.start <= SOURCE_NAME_MAX;
}

static bool reserved_symbol(const char *text, XppOdeSpan word) {
  static const char *const names[] = {
    /* Time and the named constants installed by init_rpn(). */
    "t", "pi", "mouse_x", "mouse_y", "mouse_vx", "mouse_vy",
#include "parser_symbols.inc"
  };
  for (size_t i = 0; i < sizeof names / sizeof *names; ++i)
    if (word_is(text, word, names[i])) return true;
  return false;
}

static size_t physical_end(const char *bytes, size_t length, size_t start) {
  const char *newline = memchr(bytes + start, '\n', length - start);
  return newline ? (size_t)(newline - bytes) + 1 : length;
}

static Cursor physical_line(const char *bytes, size_t start, size_t end) {
  Cursor c = {bytes, start, end};
  if (c.end > start && bytes[c.end - 1] == '\n') {
    c.end--;
    if (c.end > start && bytes[c.end - 1] == '\r') c.end--;
  }
  skip_space(&c);
  while (c.end > c.pos && space(bytes[c.end - 1])) c.end--;
  return c;
}

static bool has_byte(Cursor c, char byte) {
  return memchr(c.bytes + c.pos, byte, c.end - c.pos) != NULL;
}

static bool valid_text(const char *bytes, size_t length) {
  const unsigned char *text = (const unsigned char *)bytes;
  for (size_t i = 0; i < length;) {
    unsigned char lead = text[i++];
    size_t following;
    unsigned int code;
    if (lead == 0) return false;
    if (lead < 0x80) continue;
    if (lead >= 0xc2 && lead <= 0xdf) {
      following = 1;
      code = lead & 0x1f;
    } else if (lead >= 0xe0 && lead <= 0xef) {
      following = 2;
      code = lead & 0x0f;
    } else if (lead >= 0xf0 && lead <= 0xf4) {
      following = 3;
      code = lead & 0x07;
    } else return false;
    if (following > length - i) return false;
    for (size_t j = 0; j < following; j++) {
      unsigned char byte = text[i++];
      if ((byte & 0xc0) != 0x80) return false;
      code = (code << 6) | (byte & 0x3f);
    }
    if ((following == 2 && code < 0x800) || (following == 3 && code < 0x10000) ||
        (code >= 0xd800 && code <= 0xdfff) || code > 0x10ffff) return false;
  }
  return true;
}

static void *grow(void *array, size_t *capacity, size_t item_size) {
  size_t next = *capacity ? *capacity * 2 : 16;
  void *result;
  if (next <= *capacity || next > SIZE_MAX / item_size) return NULL;
  result = realloc(array, next * item_size);
  if (result) *capacity = next;
  return result;
}

static bool field(Reader *r, XppOdeSpan name, XppOdeSpan value) {
  if (r->field_count == r->field_capacity) {
    XppOdeField *fields = grow(r->fields, &r->field_capacity, sizeof *fields);
    if (!fields) {
      r->allocation_failed = true;
      return false;
    }
    r->fields = fields;
  }
  r->fields[r->field_count++] = (XppOdeField){name, value};
  return true;
}

/* Locate literal decimal values without converting them or consulting the
 * current locale. The engine remains responsible for interpreting numbers. */
static bool decimal(Cursor c) {
  size_t start;
  bool digits;
  if (peek(c) == '+' || peek(c) == '-') c.pos++;
  start = c.pos;
  while (digit(peek(c))) c.pos++;
  digits = c.pos > start;
  if (take(&c, ".")) {
    start = c.pos;
    while (digit(peek(c))) c.pos++;
    digits = digits || c.pos > start;
  }
  if (!digits) return false;
  if (take(&c, "e")) {
    if (peek(c) == '+' || peek(c) == '-') c.pos++;
    start = c.pos;
    while (digit(peek(c))) c.pos++;
    if (c.pos == start) return false;
  }
  return c.pos == c.end;
}

static bool list_fields(Reader *r, Cursor c, bool options) {
  do {
    XppOdeSpan name, value;
    Cursor token;
    skip_space(&c);
    name = read_name(&c);
    if (name.end == name.start || (!options && !symbol_name(name))) return false;
    skip_space(&c);
    if (!take(&c, "=")) return false;
    skip_space(&c);
    value.start = c.pos;
    while (peek(c) && peek(c) != ',' && !space(peek(c))) c.pos++;
    value.end = c.pos;
    token = (Cursor){c.bytes, value.start, value.end};
    if (!decimal(token)) {
      if (!options) return false;
      read_name(&token);
      if (token.pos != token.end || value.end == value.start) return false;
    }
    if (!field(r, name, value)) return false;
    skip_space(&c);
    if (c.pos == c.end) return true;
    take(&c, ",");
  } while (c.pos < c.end);
  return false; /* dangling separator */
}

static bool function_arguments(Cursor *c) {
  XppOdeSpan arguments[9];
  size_t count = 0;
  skip_space(c);
  if (take(c, ")")) return false;
  do {
    skip_space(c);
    XppOdeSpan name = read_name(c);
    if (!symbol_name(name) || count == sizeof arguments / sizeof *arguments) return false;
    for (size_t i = 0; i < count; ++i) {
      XppOdeSpan previous = arguments[i];
      size_t size = name.end - name.start;
      if (previous.end - previous.start != size) continue;
      size_t j = 0;
      while (j < size && ascii_lower(c->bytes[previous.start + j]) ==
                         ascii_lower(c->bytes[name.start + j])) ++j;
      if (j == size) return false;
    }
    arguments[count++] = name;
    skip_space(c);
    if (take(c, ")")) return true;
  } while (take(c, ","));
  return false;
}

static XppOdeKind statement(Reader *r, Cursor c) {
  XppOdeKind kind = XPP_ODE_FIXED;
  XppOdeSpan name = {c.pos, c.pos};
  size_t after_name;
  if (take(&c, "0=")) {
    kind = XPP_ODE_RESIDUAL;
  } else if (take(&c, "@")) {
    return list_fields(r, c, true) ? XPP_ODE_OPTION : XPP_ODE_OPAQUE;
  } else {
    name = read_name(&c);
    after_name = c.pos;
    skip_space(&c);
    if (word_is(c.bytes, name, "done") && c.pos == c.end) return XPP_ODE_DONE;
    if (c.pos != after_name) {
      if (word_is(c.bytes, name, "par") || word_is(c.bytes, name, "param") ||
          word_is(c.bytes, name, "params") || word_is(c.bytes, name, "parameter"))
        return list_fields(r, c, false) ? XPP_ODE_PARAMETER : XPP_ODE_OPAQUE;
      if (word_is(c.bytes, name, "number"))
        return list_fields(r, c, false) ? XPP_ODE_CONSTANT : XPP_ODE_OPAQUE;
      if (word_is(c.bytes, name, "init") || word_is(c.bytes, name, "initial"))
        return list_fields(r, c, false) ? XPP_ODE_INITIAL : XPP_ODE_OPAQUE;
      if (word_is(c.bytes, name, "aux")) {
        kind = XPP_ODE_AUXILIARY;
        name = read_name(&c);
      } else if (word_is(c.bytes, name, "solv") || word_is(c.bytes, name, "solve")) {
        kind = XPP_ODE_SOLVE;
        name = read_name(&c);
      }
    } else if (take(&c, "'")) {
      kind = XPP_ODE_DIFFERENTIAL;
    } else if (name.end > name.start + 1 && ascii_lower(c.bytes[name.start]) == 'd' &&
               take(&c, "/dt")) {
      name.start++;
      kind = XPP_ODE_DIFFERENTIAL;
    } else if (take(&c, "(t+1)")) {
      kind = XPP_ODE_MAP;
    } else if (take(&c, "(0)")) {
      kind = XPP_ODE_INITIAL;
    } else if (take(&c, "(")) {
      if (!function_arguments(&c)) return XPP_ODE_OPAQUE;
      kind = XPP_ODE_FUNCTION;
    }
    if (!symbol_name(name)) return XPP_ODE_OPAQUE;
    skip_space(&c);
    if (kind == XPP_ODE_SOLVE && c.pos == c.end)
      return field(r, name, (XppOdeSpan){c.pos, c.pos}) ? kind : XPP_ODE_OPAQUE;
    if (!take(&c, "=")) return XPP_ODE_OPAQUE;
  }
  skip_space(&c);
  if (c.pos == c.end || !field(r, name, (XppOdeSpan){c.pos, c.end}))
    return XPP_ODE_OPAQUE;
  return kind;
}

/* A backslash in a physical line can join the next line in XPPAUT. */
static size_t logical_end(const char *bytes, size_t length, size_t start) {
  size_t end;
  do {
    end = physical_end(bytes, length, start);
    if (!memchr(bytes + start, '\\', end - start)) break;
    start = end;
  } while (start < length);
  return end;
}

static bool positive_count(Cursor *c, size_t *count) {
  *count = 0;
  while (digit(peek(*c))) {
    unsigned int n = (unsigned int)(peek(*c) - '0');
    if (*count > (SIZE_MAX - n) / 10) return false;
    *count = *count * 10 + n;
    c->pos++;
  }
  return *count > 0;
}

static bool command_prefix(Cursor c, const char *prefix) {
  XppOdeSpan word = read_name(&c);
  Cursor name = {c.bytes, word.start, word.end};
  if (!take(&name, prefix) || !space(peek(c))) return false;
  skip_space(&c);
  return peek(c) != '=';
}

static size_t table_end(Cursor c, size_t end, size_t length, size_t minimum) {
  size_t count;
  read_name(&c);
  skip_space(&c);
  if (!symbol_name(read_name(&c)) || !space(peek(c))) return length;
  skip_space(&c);
  if (!positive_count(&c, &count) || count < minimum || c.pos != c.end) return length;
  while (count && end < length) {
    end = logical_end(c.bytes, length, end);
    count--;
  }
  return end;
}

static size_t array_end(const char *bytes, size_t length, size_t end) {
  while (end < length) {
    size_t start = end;
    end = logical_end(bytes, length, start);
    if (bytes[start] == '%') break;
  }
  return end;
}

static size_t tutorial_end(const char *bytes, size_t length, size_t end) {
  /* Quoted tutorial lines and any ambiguous unprefixed text belong to the
   * opaque tail. A standalone done has a safe terminal source boundary. */
  while (end < length) {
    size_t next = logical_end(bytes, length, end);
    Cursor c = physical_line(bytes, end, next);
    if (take(&c, "done") && c.pos == c.end) break;
    end = next;
  }
  return end;
}

static size_t count_lines(const char *bytes, size_t start, size_t end) {
  size_t count = bytes[end - 1] != '\n';
  for (size_t i = start; i < end; i++)
    if (bytes[i] == '\n') count++;
  return count;
}

static bool append_item(Reader *r, XppOdeItem item) {
  if (r->item_count == r->item_capacity) {
    XppOdeItem *items = grow(r->items, &r->item_capacity, sizeof *items);
    if (!items) return false;
    r->items = items;
  }
  r->items[r->item_count++] = item;
  return true;
}

static bool read_items(Reader *r, const char *bytes, size_t length) {
  bool opaque_file = !valid_text(bytes, length);
  bool after_done = false;
  size_t start = 0, line_number = 1;
  if (length) {
    Cursor first = physical_line(bytes, 0, physical_end(bytes, length, 0));
    take(&first, "+");
    /* Old-style files start with a positive equation count and use a
     * different grammar for all following statements. */
    while (take(&first, "0")) {}
    if (digit(peek(first))) opaque_file = true;
  }
  while (start < length) {
    size_t end = physical_end(bytes, length, start);
    Cursor line = physical_line(bytes, start, end);
    char leading = peek(line);
    XppOdeKind kind = XPP_ODE_OPAQUE;
    size_t first_field = r->field_count;
    if (opaque_file) end = length;
    else if (after_done) {
      kind = XPP_ODE_TRAILER;
      end = length;
    } else if (leading == '%') {
      end = array_end(bytes, length, logical_end(bytes, length, start));
    } else if (leading == '"') {
      end = tutorial_end(bytes, length, logical_end(bytes, length, start));
    } else if (command_prefix(line, "ma")) end = table_end(line, end, length, 2);
    else if (command_prefix(line, "gr")) end = table_end(line, end, length, 1);
    else if (command_prefix(line, "d")) end = length;
    else if (has_byte(line, '\\')) end = logical_end(bytes, length, start);
    else if (leading == '#') {
      if (!take(&line, "#include")) kind = XPP_ODE_COMMENT;
    } else if (line.pos == line.end) kind = XPP_ODE_BLANK;
    else if (!has_byte(line, '[') && !has_byte(line, ']') &&
             !has_byte(line, '\r') && !has_byte(line, ';') && !has_byte(line, '#'))
      kind = statement(r, line);
    if (r->allocation_failed) return false;
    if (kind == XPP_ODE_OPAQUE) r->field_count = first_field;
    if (kind == XPP_ODE_DONE) after_done = true;
    size_t lines = count_lines(bytes, start, end);
    XppOdeItem item = {kind, {start, end}, line_number, lines,
                       first_field, r->field_count - first_field};
    if (!append_item(r, item)) return false;
    line_number += lines;
    start = end;
  }
  return true;
}

XppOdeSource *xpp_ode_source_read(const char *bytes, size_t length) {
  Reader reader = {0};
  XppOdeSource *source;
  char *copy;
  if (!bytes && length) return NULL;
  source = calloc(1, sizeof *source);
  if (!source) return NULL;
  copy = malloc(length ? length : 1);
  if (!copy) {
    free(source);
    return NULL;
  }
  if (length) memcpy(copy, bytes, length);
  bool ok = read_items(&reader, copy, length);
  *source = (XppOdeSource){copy, length, reader.items, reader.item_count,
                          reader.fields, reader.field_count};
  if (ok) return source;
  xpp_ode_source_free(source);
  return NULL;
}

void xpp_ode_source_free(XppOdeSource *source) {
  if (!source) return;
  free((void *)source->bytes);
  free((void *)source->items);
  free((void *)source->fields);
  free(source);
}

struct XppOdePatch {
  uint64_t revision;
  size_t length, start, old_size, new_size;
  char data[];
};

static bool name_matches(const char *bytes, XppOdeSpan span, const char *name) {
  for (size_t i = span.start; i < span.end; i++, name++)
    if (ascii_lower(bytes[i]) != ascii_lower(*name)) return false;
  return *name == '\0';
}

static bool opaque_scalar_declaration(const XppOdeSource *source, XppOdeSpan span,
                                      XppOdeKind kind, const char *name) {
  Cursor line = physical_line(source->bytes, span.start,
                              physical_end(source->bytes, span.end, span.start));
  if (take(&line, "#include")) return true;
  if (kind == XPP_ODE_OPTION) return take(&line, "@") || command_prefix(line, "o");
  /* XPPAUT classifies command declarations by their first letter. A
   * declaration the reader could not split may override a visible field. */
  if (kind == XPP_ODE_CONSTANT) return command_prefix(line, "n");
  if (command_prefix(line, kind == XPP_ODE_PARAMETER ? "p" : "i")) return true;
  if (kind == XPP_ODE_PARAMETER) return false;
  XppOdeSpan target = read_name(&line);
  skip_space(&line);
  return name_matches(line.bytes, target, name) && take(&line, "(0)");
}

static XppOdePatch *make_patch(uint64_t revision, size_t length, size_t start,
                              const char *old, size_t old_size,
                              const char *replacement, size_t new_size) {
  if (old_size > SIZE_MAX - sizeof(XppOdePatch) ||
      new_size > SIZE_MAX - sizeof(XppOdePatch) - old_size) return NULL;
  XppOdePatch *patch = malloc(sizeof *patch + old_size + new_size);
  if (patch) {
    patch->revision = revision;
    patch->length = length;
    patch->start = start;
    patch->old_size = old_size;
    patch->new_size = new_size;
    memcpy(patch->data, old, old_size);
    memcpy(patch->data + old_size, replacement, new_size);
  }
  return patch;
}

static XppOdeEditResult replace_span(const XppOdeSource *source, uint64_t revision,
                                    XppOdeSpan value, size_t line_size,
                                    const char *replacement, size_t new_size,
                                    XppOdePatch **patch) {
  size_t old_size = value.end - value.start;
  if (line_size > SOURCE_DECLARATION_MAX ||
      line_size - old_size + new_size > SOURCE_DECLARATION_MAX)
    return XPP_ODE_EDIT_INVALID;
  if (old_size == new_size && memcmp(source->bytes + value.start, replacement, old_size) == 0)
    return XPP_ODE_EDIT_UNCHANGED;
  *patch = make_patch(revision, source->length, value.start, source->bytes + value.start,
                      old_size, replacement, new_size);
  return *patch ? XPP_ODE_EDIT_OK : XPP_ODE_EDIT_NO_MEMORY;
}

XppOdeEditResult xpp_ode_scalar_patch(const XppOdeSource *source, uint64_t revision,
                                    XppOdeKind kind, const char *name,
                                    const char *replacement, XppOdePatch **patch) {
  XppOdeSpan value = {0, 0};
  size_t line_size = 0;
  if (!patch) return XPP_ODE_EDIT_INVALID;
  *patch = NULL;
  if (!source || !name || !replacement ||
      (kind != XPP_ODE_PARAMETER && kind != XPP_ODE_INITIAL && kind != XPP_ODE_CONSTANT &&
       kind != XPP_ODE_OPTION))
    return XPP_ODE_EDIT_INVALID;
  Cursor symbol = {name, 0, strlen(name)};
  if (!symbol_name(read_name(&symbol)) || symbol.pos != symbol.end)
    return XPP_ODE_EDIT_INVALID;
  size_t new_size = strlen(replacement);
  char *end;
  if (new_size > SOURCE_NUMBER_MAX || !decimal((Cursor){replacement, 0, new_size}) ||
      !isfinite(strtod(replacement, &end)) || *end)
    return XPP_ODE_EDIT_INVALID;
  XppOdeSetting setting = XPP_SETTING_NONE;
  if (kind == XPP_ODE_OPTION) {
    setting = xpp_ode_setting(name, strlen(name), false);
    double v = strtod(replacement, NULL);
    switch (setting) {
      case XPP_SETTING_NONE: return XPP_ODE_EDIT_INVALID;
      case XPP_START: break;
      case XPP_STEP: if (v == 0) return XPP_ODE_EDIT_INVALID; break;
      case XPP_DURATION: case XPP_TRANSIENT: if (v < 0) return XPP_ODE_EDIT_INVALID; break;
      case XPP_OUTPUT:
        /* XPPAUT reads NOUT with atoi. Scientific notation would silently truncate. */
        for (const char *p = replacement; *p; ++p) if (!digit(*p)) return XPP_ODE_EDIT_INVALID;
        if (v < 1 || v > INT_MAX) return XPP_ODE_EDIT_INVALID;
        break;
      default: if (v <= 0) return XPP_ODE_EDIT_INVALID;
    }
  }
  for (size_t i = 0; i < source->item_count; i++) {
    XppOdeItem item = source->items[i];
    if (item.kind == XPP_ODE_OPAQUE &&
        opaque_scalar_declaration(source, item.source, kind, name))
      return XPP_ODE_EDIT_AMBIGUOUS;
    if (item.kind != kind) continue;
    for (size_t j = 0; j < item.field_count; j++) {
      XppOdeField field = source->fields[item.first_field + j];
      if (kind == XPP_ODE_OPTION) {
        const char *key = source->bytes + field.name.start;
        size_t length = field.name.end - field.name.start;
        if (xpp_ode_setting(key, length, true) != setting) continue;
        if (xpp_ode_setting(key, length, false) != setting) return XPP_ODE_EDIT_AMBIGUOUS;
      } else if (!name_matches(source->bytes, field.name, name)) continue;
      if (value.end) return XPP_ODE_EDIT_AMBIGUOUS;
      value = field.value;
      line_size = item.source.end - item.source.start;
    }
  }
  if (!value.end) return XPP_ODE_EDIT_NOT_FOUND;
  if (value.end - value.start > SOURCE_NUMBER_MAX ||
      (kind != XPP_ODE_OPTION && !decimal((Cursor){source->bytes, value.start, value.end})))
    return XPP_ODE_EDIT_INVALID;
  return replace_span(source, revision, value, line_size, replacement, new_size, patch);
}

XppOdeEditResult xpp_ode_expression_patch(const XppOdeSource *source, uint64_t revision,
                                        size_t first_line, const char *replacement,
                                        XppOdePatch **patch) {
  if (!patch) return XPP_ODE_EDIT_INVALID;
  *patch = NULL;
  if (!source || !first_line || !replacement) return XPP_ODE_EDIT_INVALID;
  size_t size = strlen(replacement);
  if (!size || size > SOURCE_DECLARATION_MAX ||
      space(replacement[0]) || space(replacement[size - 1]))
    return XPP_ODE_EDIT_INVALID;
  /* Keep the replacement on one physical line and within the source
   * reader's editable grammar. XPPAUT checks the expression on load. */
  for (size_t i = 0; i < size; ++i) {
    unsigned char c = (unsigned char)replacement[i];
    if (c != '\t' && (c < ' ' || c > '~' || strchr("#;[]\\", c)))
      return XPP_ODE_EDIT_INVALID;
  }
  for (size_t i = 0; i < source->item_count; ++i) {
    XppOdeItem item = source->items[i];
    if (item.first_line > first_line) break;
    if (item.first_line != first_line) continue;
    if (item.kind == XPP_ODE_DIFFERENTIAL || item.kind == XPP_ODE_MAP ||
        item.kind == XPP_ODE_FIXED || item.kind == XPP_ODE_AUXILIARY ||
        item.kind == XPP_ODE_FUNCTION || item.kind == XPP_ODE_RESIDUAL)
      return replace_span(source, revision, source->fields[item.first_field].value,
                          item.source.end - item.source.start, replacement, size, patch);
    break;
  }
  return XPP_ODE_EDIT_NOT_FOUND;
}

static XppOdeKind declaration_scope(XppOdeKind kind) {
  return kind == XPP_ODE_INITIAL || kind == XPP_ODE_OPTION ? kind : XPP_ODE_FIXED;
}

XppOdeEditResult xpp_ode_insert_patch(const XppOdeSource *source, uint64_t revision,
                                    const char *declaration, XppOdePatch **patch) {
  char name[SOURCE_DECLARATION_MAX + 1] = {0};
  if (!patch) return XPP_ODE_EDIT_INVALID;
  *patch = NULL;
  if (!source || !declaration) return XPP_ODE_EDIT_INVALID;
  size_t length = strlen(declaration);
  if (!length || length > SOURCE_DECLARATION_MAX) return XPP_ODE_EDIT_INVALID;
  for (size_t i = 0; i < length; i++) {
    unsigned char c = (unsigned char)declaration[i];
    if (c != '\t' && (c < ' ' || c > '~' || strchr("#;[]\\", c)))
      return XPP_ODE_EDIT_INVALID;
  }
  Reader r = {0};
  bool parsed = read_items(&r, declaration, length);
  XppOdeKind kind = r.item_count == 1 ? r.items[0].kind : XPP_ODE_OPAQUE;
  bool shape_ok = parsed && kind >= XPP_ODE_DIFFERENTIAL && r.field_count == 1;
  if (shape_ok && (kind == XPP_ODE_PARAMETER || kind == XPP_ODE_INITIAL ||
                   kind == XPP_ODE_CONSTANT)) {
    XppOdeSpan value = r.fields[0].value;
    char *end;
    shape_ok = value.end - value.start <= SOURCE_NUMBER_MAX &&
      decimal((Cursor){declaration, value.start, value.end}) &&
      isfinite(strtod(declaration + value.start, &end)) && end == declaration + value.end;
  }
  if (shape_ok) {
    XppOdeSpan symbol = r.fields[0].name;
    if (kind != XPP_ODE_OPTION && symbol.start < symbol.end &&
        reserved_symbol(declaration, symbol)) shape_ok = false;
    memcpy(name, declaration + symbol.start, symbol.end - symbol.start);
  }
  free(r.items);
  free(r.fields);
  if (!parsed) return XPP_ODE_EDIT_NO_MEMORY;
  if (!shape_ok) return XPP_ODE_EDIT_INVALID;

  size_t at = source->length;
  for (size_t i = 0; i < source->item_count; i++) {
    XppOdeItem item = source->items[i];
    if (item.kind == XPP_ODE_DONE) {
      at = item.source.start;
      break;
    }
    if (item.kind == XPP_ODE_OPAQUE) return XPP_ODE_EDIT_AMBIGUOUS;
    if (!name[0] || declaration_scope(item.kind) != declaration_scope(kind)) continue;
    for (size_t j = 0; j < item.field_count; j++)
      if (name_matches(source->bytes, source->fields[item.first_field + j].name, name))
        return XPP_ODE_EDIT_AMBIGUOUS;
  }

  size_t following = physical_end(source->bytes, source->length, at);
  const char *ending = "\n";
  size_t ending_size = 1;
  bool previous_terminated = at && source->bytes[at - 1] == '\n';
  size_t line_end = previous_terminated ? at : following;
  if (line_end >= 2 && memcmp(source->bytes + line_end - 2, "\r\n", 2) == 0) {
    ending = "\r\n";
    ending_size = 2;
  }
  char inserted[SOURCE_DECLARATION_MAX + 4];
  size_t prefix = at && !previous_terminated ? ending_size : 0;
  memcpy(inserted, ending, prefix);
  memcpy(inserted + prefix, declaration, length);
  memcpy(inserted + prefix + length, ending, ending_size);
  *patch = make_patch(revision, source->length, at, source->bytes + at, 0,
                      inserted, prefix + length + ending_size);
  return *patch ? XPP_ODE_EDIT_OK : XPP_ODE_EDIT_NO_MEMORY;
}

/* XPPAUT removes whitespace before compiling a formula. Walk its logical
 * characters while keeping physical byte offsets for lossless edit patches. */
static void advance_formula(Cursor *c) {
  c->pos++;
  while (c->pos < c->end && strchr(" \t\r\n\v\f", peek(*c))) c->pos++;
}

static void skip_number(Cursor *c) {
  while (digit(peek(*c)) || peek(*c) == '.') advance_formula(c);
  Cursor exponent = *c;
  if (ascii_lower(peek(exponent)) != 'e') return;
  advance_formula(&exponent);
  if (peek(exponent) == '+' || peek(exponent) == '-') advance_formula(&exponent);
  if (!digit(peek(exponent))) return;
  while (digit(peek(exponent))) advance_formula(&exponent);
  *c = exponent;
}

static bool next_reference(Cursor *c, const char *name, XppOdeSpan *reference) {
  while (c->pos < c->end) {
    char first = peek(*c);
    if (digit(first) || first == '.') skip_number(c);
    else if (ascii_letter(first)) {
      XppOdeSpan word = {c->pos, c->pos};
      const char *wanted = name;
      bool matches = true;
      do {
        if (!*wanted || ascii_lower(peek(*c)) != ascii_lower(*wanted)) matches = false;
        if (*wanted) wanted++;
        word.end = c->pos + 1;
        advance_formula(c);
      } while (ascii_letter(peek(*c)) || digit(peek(*c)) || peek(*c) == '_');
      if (matches && !*wanted) {
        *reference = word;
        return true;
      }
    } else advance_formula(c);
  }
  return false;
}

static bool expression_uses(const char *text, XppOdeSpan expression, const char *name) {
  Cursor c = {text, expression.start, expression.end};
  XppOdeSpan reference;
  return next_reference(&c, name, &reference);
}

static XppOdeSpan removal_span(const XppOdeSource *source, XppOdeItem item, size_t index) {
  if (item.field_count == 1) return item.source;
  const XppOdeField *fields = source->fields + item.first_field;
  if (index + 1 == item.field_count)
    return (XppOdeSpan){fields[index - 1].value.end, fields[index].value.end};
  return (XppOdeSpan){fields[index].name.start, fields[index + 1].name.start};
}

/* Collect byte edits in source order. The middle between the first and last
 * edit is copied verbatim; history needs just one reversible patch. */
typedef struct {
  char *data;
  size_t size, capacity;
} EditText;

static bool append_text(EditText *text, const char *bytes, size_t count) {
  if (count > SIZE_MAX - text->size - 1) return false;
  size_t required = text->size + count + 1;
  if (required > text->capacity) {
    size_t capacity = required;
    if (text->capacity <= SIZE_MAX / 2 && 2 * text->capacity > required)
      capacity = 2 * text->capacity;
    char *data = realloc(text->data, capacity);
    if (!data) return false;
    text->data = data;
    text->capacity = capacity;
  }
  memcpy(text->data + text->size, bytes, count);
  text->size += count;
  text->data[text->size] = '\0';
  return true;
}

static bool removal_location(EditText *details, size_t line, const char *reason) {
  char location[128];
  int length = snprintf(location, sizeof location, "%sline %zu (%s)",
                        details->size ? ", " : "", line, reason);
  return length > 0 && (size_t)length < sizeof location &&
    append_text(details, location, (size_t)length);
}

typedef struct {
  size_t first, end;
  EditText middle;
} RemovalEdit;

static bool add_removal_edit(RemovalEdit *edit, const char *bytes, XppOdeSpan span,
                             const char *replacement, size_t size) {
  if (!edit->middle.data) edit->first = edit->end = span.start;
  if (!append_text(&edit->middle, bytes + edit->end, span.start - edit->end) ||
      !append_text(&edit->middle, replacement, size)) return false;
  edit->end = span.end;
  return true;
}

/* Index-based access can change meaning when a declaration disappears, even
 * when the index expression never names that declaration. SET can mutate a
 * parameter after initialization. */
static bool indirect_formula(const char *text, XppOdeSpan value) {
  const char *const operations[] = {"shift", "ishift", "del_shft", "set"};
  for (size_t k = 0; k < sizeof operations / sizeof *operations; ++k)
    if (expression_uses(text, value, operations[k])) return true;
  return false;
}

XppOdeEditResult xpp_ode_remove_patch(const XppOdeSource *source, uint64_t revision,
                                     XppOdeKind kind, const char *name, bool inline_value,
                                     XppOdePatch **patch, char **diagnostic) {
  if (!patch || !diagnostic) return XPP_ODE_EDIT_INVALID;
  *patch = NULL;
  *diagnostic = NULL;
  if (!source || !name || kind < XPP_ODE_DIFFERENTIAL || kind > XPP_ODE_FUNCTION ||
      kind == XPP_ODE_RESIDUAL || (inline_value && kind != XPP_ODE_PARAMETER))
    return XPP_ODE_EDIT_INVALID;
  Cursor symbol = {name, 0, strlen(name)};
  XppOdeSpan word = read_name(&symbol);
  if (symbol.pos != symbol.end || word.end == word.start ||
      (kind != XPP_ODE_OPTION && !symbol_name(word)) ||
      (inline_value && reserved_symbol(name, word))) return XPP_ODE_EDIT_INVALID;

  bool state = kind == XPP_ODE_DIFFERENTIAL || kind == XPP_ODE_MAP;
  bool declaration = declaration_scope(kind) == XPP_ODE_FIXED;
  XppOdeSpan target = {0, 0}, initial = {0, 0}, literal = {0, 0};
  size_t owner = SIZE_MAX;
  for (size_t i = 0; i < source->item_count; ++i) {
    XppOdeItem item = source->items[i];
    if (item.kind == XPP_ODE_DONE) break;
    for (size_t j = 0; j < item.field_count; ++j) {
      XppOdeField field = source->fields[item.first_field + j];
      if (!name_matches(source->bytes, field.name, name)) continue;
      if (item.kind == kind) {
        if (target.end) return XPP_ODE_EDIT_AMBIGUOUS;
        target = removal_span(source, item, j);
        literal = field.value;
        owner = i;
      } else if (state && item.kind == XPP_ODE_INITIAL) {
        if (initial.end) return XPP_ODE_EDIT_AMBIGUOUS;
        initial = removal_span(source, item, j);
      } else if (declaration && declaration_scope(item.kind) == XPP_ODE_FIXED) {
        return XPP_ODE_EDIT_AMBIGUOUS;
      } else if (inline_value && item.kind == XPP_ODE_INITIAL) {
        return XPP_ODE_EDIT_AMBIGUOUS;
      }
    }
  }

  char replacement[SOURCE_NUMBER_MAX + 3] = {0};
  size_t size = 0;
  if (inline_value && target.end) {
    size_t n = literal.end - literal.start;
    const char *value = source->bytes + literal.start;
    if (!n || n > SOURCE_NUMBER_MAX) return XPP_ODE_EDIT_INVALID;
    if (*value == '+') { ++value; --n; }
    replacement[0] = '(';
    memcpy(replacement + 1, value, n);
    char *end;
    if (!isfinite(strtod(replacement + 1, &end)) || *end) return XPP_ODE_EDIT_INVALID;
    replacement[n + 1] = ')';
    size = n + 2;
  }

  RemovalEdit edit = {0};
  EditText details = {0};
  XppOdeEditResult result = XPP_ODE_EDIT_OK;
  bool blocked = false;
  for (size_t i = 0; i < source->item_count; ++i) {
    XppOdeItem item = source->items[i];
    if (item.kind == XPP_ODE_DONE) break;
    const char *reason = NULL;
    bool used = false;
    if (item.kind == XPP_ODE_OPAQUE) reason = "opaque statement";
    if (i == owner) {
      if (!add_removal_edit(&edit, source->bytes, target, "", 0)) goto no_memory;
    } else {
      size_t length = item.source.end - item.source.start;
      for (size_t j = 0; j < item.field_count; ++j) {
        XppOdeField f = source->fields[item.first_field + j];
        if (state && item.kind == XPP_ODE_INITIAL && name_matches(source->bytes, f.name, name)) {
          if (!add_removal_edit(&edit, source->bytes, initial, "", 0)) goto no_memory;
          continue;
        }
        if (!declaration || item.kind == XPP_ODE_PARAMETER) continue;
        if (indirect_formula(source->bytes, f.value))
          reason = "addressed or mutable symbol";
        /* XPPAUT installs a function's formal names in its argument slots
         * while it compiles the body. The argument wins an equal-length match. */
        if (item.kind == XPP_ODE_FUNCTION && expression_uses(source->bytes,
            (XppOdeSpan){f.name.end, f.value.start}, name)) continue;
        Cursor value = {source->bytes, f.value.start, f.value.end};
        XppOdeSpan ref;
        while (next_reference(&value, name, &ref)) {
          used = true;
          if (!inline_value) {
            reason = "another formula or setting refers to this declaration";
            break;
          }
          if (item.kind == XPP_ODE_OPTION || item.kind == XPP_ODE_SOLVE ||
              peek(value) == '(' || peek(value) == '\'' ||
              expression_uses(source->bytes, f.value, "delay")) {
            reason = "use requires a name or has uncertain semantics";
            break;
          }
          size_t kept = length - (ref.end - ref.start);
          if (size > SIZE_MAX - kept || kept + size > SOURCE_DECLARATION_MAX) {
            reason = "substitution exceeds the expression line limit";
            break;
          }
          length = kept + size;
          if (!add_removal_edit(&edit, source->bytes, ref, replacement, size)) goto no_memory;
        }
      }
    }
    if (reason) blocked = true;
    if ((reason || used) && !removal_location(&details, item.first_line,
                                              reason ? reason : "value reference")) goto no_memory;
  }

  if (blocked) {
    *diagnostic = details.data;
    details.data = NULL;
    result = XPP_ODE_EDIT_REFERENCED;
  } else if (!target.end) {
    result = XPP_ODE_EDIT_NOT_FOUND;
  } else {
    *patch = make_patch(revision, source->length, edit.first, source->bytes + edit.first,
                        edit.end - edit.first, edit.middle.data, edit.middle.size);
    if (!*patch) result = XPP_ODE_EDIT_NO_MEMORY;
  }
  free(details.data);
  free(edit.middle.data);
  return result;

no_memory:
  free(details.data);
  free(edit.middle.data);
  return XPP_ODE_EDIT_NO_MEMORY;
}

typedef struct {
  XppOdeSpan *spans;
  size_t count, capacity;
} References;

static bool remember_reference(References *refs, XppOdeSpan span) {
  if (refs->count == refs->capacity) {
    XppOdeSpan *spans = grow(refs->spans, &refs->capacity, sizeof *spans);
    if (!spans) return false;
    refs->spans = spans;
  }
  refs->spans[refs->count++] = span;
  return true;
}

static XppOdeEditResult rename_references(const XppOdeSource *source, XppOdeKind kind,
                                         const char *name, const char *replacement,
                                         References *refs) {
  bool state = kind == XPP_ODE_DIFFERENTIAL || kind == XPP_ODE_MAP;
  bool found = false, named_initial = false;
  size_t old_size = strlen(name), new_size = strlen(replacement);
  bool same_symbol = name_matches(replacement, (XppOdeSpan){0, new_size}, name);
  for (size_t i = 0; i < source->item_count; ++i) {
    XppOdeItem item = source->items[i];
    if (item.kind == XPP_ODE_DONE) break;
    if (item.kind == XPP_ODE_OPAQUE) return XPP_ODE_EDIT_AMBIGUOUS;
    bool definition = declaration_scope(item.kind) == XPP_ODE_FIXED;
    size_t before = refs->count;
    for (size_t j = 0; j < item.field_count; ++j) {
      XppOdeField f = source->fields[item.first_field + j];
      bool matches = name_matches(source->bytes, f.name, name);
      bool initial = item.kind == XPP_ODE_INITIAL;
      if (!matches && (definition || initial) && name_matches(source->bytes, f.name, replacement))
        return XPP_ODE_EDIT_AMBIGUOUS;
      if (matches && definition) {
        if (found || item.kind != kind) return XPP_ODE_EDIT_AMBIGUOUS;
        found = true;
        if (!remember_reference(refs, f.name)) return XPP_ODE_EDIT_NO_MEMORY;
      }
      if (matches && initial) {
        if (named_initial || !state) return XPP_ODE_EDIT_AMBIGUOUS;
        named_initial = true;
        if (!remember_reference(refs, f.name)) return XPP_ODE_EDIT_NO_MEMORY;
      }
      if (item.kind == XPP_ODE_FUNCTION) {
        XppOdeSpan arguments = {f.name.end, f.value.start};
        if (expression_uses(source->bytes, arguments, name) ||
            expression_uses(source->bytes, arguments, replacement)) return XPP_ODE_EDIT_AMBIGUOUS;
      }
      Cursor value = {source->bytes, f.value.start, f.value.end};
      XppOdeSpan reference;
      if (!same_symbol && expression_uses(source->bytes, f.value, replacement))
        return XPP_ODE_EDIT_AMBIGUOUS;
      while (next_reference(&value, name, &reference)) {
        Cursor following = value;
        skip_space(&following);
        if ((peek(following) == '(') != (kind == XPP_ODE_FUNCTION) || peek(following) == '\'')
          return XPP_ODE_EDIT_AMBIGUOUS;
        if (item.kind == XPP_ODE_OPTION && !(state &&
            (word_is(source->bytes, f.name, "xp") || word_is(source->bytes, f.name, "yp") ||
             word_is(source->bytes, f.name, "zp") || word_is(source->bytes, f.name, "poivar"))))
          return XPP_ODE_EDIT_AMBIGUOUS;
        if (!remember_reference(refs, reference)) return XPP_ODE_EDIT_NO_MEMORY;
      }
    }
    if (refs->count != before && new_size > old_size) {
      size_t line = item.source.end - item.source.start;
      for (size_t j = before; j < refs->count; ++j)
        line -= refs->spans[j].end - refs->spans[j].start;
      if (line > SOURCE_DECLARATION_MAX || refs->count - before >
          (SOURCE_DECLARATION_MAX - line) / new_size) return XPP_ODE_EDIT_INVALID;
    }
  }
  return found ? XPP_ODE_EDIT_OK : XPP_ODE_EDIT_NOT_FOUND;
}

XppOdeEditResult xpp_ode_rename_patch(const XppOdeSource *source, uint64_t revision,
                                    XppOdeKind kind, const char *name, const char *replacement,
                                    XppOdePatch **patch) {
  if (!patch) return XPP_ODE_EDIT_INVALID;
  *patch = NULL;
  if (!source || !name || !replacement || kind < XPP_ODE_DIFFERENTIAL || kind > XPP_ODE_FUNCTION ||
      declaration_scope(kind) != XPP_ODE_FIXED || kind == XPP_ODE_RESIDUAL)
    return XPP_ODE_EDIT_INVALID;
  Cursor old = {name, 0, strlen(name)}, next = {replacement, 0, strlen(replacement)};
  if (!symbol_name(read_name(&old)) || old.pos != old.end ||
      !symbol_name(read_name(&next)) || next.pos != next.end ||
      reserved_symbol(replacement, (XppOdeSpan){0, next.end})) return XPP_ODE_EDIT_INVALID;

  References refs = {0};
  XppOdeEditResult result = rename_references(source, kind, name, replacement, &refs);
  if (result != XPP_ODE_EDIT_OK) {
    free(refs.spans);
    return result;
  }
  size_t start = refs.spans[0].start, end = refs.spans[refs.count - 1].end;
  size_t preserved = end - start;
  for (size_t i = 0; i < refs.count; ++i)
    preserved -= refs.spans[i].end - refs.spans[i].start;
  if (refs.count > (SIZE_MAX - preserved) / next.end) {
    free(refs.spans);
    return XPP_ODE_EDIT_NO_MEMORY;
  }
  size_t length = preserved + next.end * refs.count;
  char *changed = malloc(length);
  if (!changed) {
    free(refs.spans);
    return XPP_ODE_EDIT_NO_MEMORY;
  }
  size_t pos = start, written = 0;
  for (size_t i = 0; i < refs.count; ++i) {
    XppOdeSpan span = refs.spans[i];
    size_t unchanged = span.start - pos;
    memcpy(changed + written, source->bytes + pos, unchanged);
    written += unchanged;
    memcpy(changed + written, replacement, next.end);
    written += next.end;
    pos = span.end;
  }
  if (length == end - start && memcmp(changed, source->bytes + start, length) == 0) {
    result = XPP_ODE_EDIT_UNCHANGED;
  } else {
    *patch = make_patch(revision, source->length, start, source->bytes + start, end - start,
                        changed, length);
    if (!*patch) result = XPP_ODE_EDIT_NO_MEMORY;
  }
  free(changed);
  free(refs.spans);
  return result;
}

XppOdeEditResult xpp_ode_patch_apply(const XppOdeSource *source, uint64_t revision,
                                   const XppOdePatch *patch, XppOdeSource **edited,
                                   XppOdePatch **inverse) {
  if (!edited || !inverse) return XPP_ODE_EDIT_INVALID;
  *edited = NULL;
  *inverse = NULL;
  if (!source || !patch || revision == UINT64_MAX) return XPP_ODE_EDIT_INVALID;
  if (patch->revision != revision || source->length != patch->length ||
      memcmp(source->bytes + patch->start, patch->data, patch->old_size) != 0)
    return XPP_ODE_EDIT_STALE;
  size_t tail = patch->start + patch->old_size;
  size_t kept = source->length - patch->old_size;
  if (patch->new_size > SIZE_MAX - kept) return XPP_ODE_EDIT_NO_MEMORY;
  size_t length = kept + patch->new_size;
  char *bytes = malloc(length);
  if (!bytes) return XPP_ODE_EDIT_NO_MEMORY;
  memcpy(bytes, source->bytes, patch->start);
  memcpy(bytes + patch->start, patch->data + patch->old_size, patch->new_size);
  memcpy(bytes + patch->start + patch->new_size, source->bytes + tail,
         source->length - tail);
  XppOdeSource *view = xpp_ode_source_read(bytes, length);
  free(bytes);
  if (!view) return XPP_ODE_EDIT_NO_MEMORY;
  *inverse = make_patch(revision + 1, length, patch->start, patch->data + patch->old_size,
                        patch->new_size, patch->data, patch->old_size);
  if (!*inverse) {
    xpp_ode_source_free(view);
    return XPP_ODE_EDIT_NO_MEMORY;
  }
  *edited = view;
  return XPP_ODE_EDIT_OK;
}

void xpp_ode_patch_free(XppOdePatch *patch) { free(patch); }

void xpp_ode_patch_set_revision(XppOdePatch *patch, uint64_t revision) {
  patch->revision = revision;
}
