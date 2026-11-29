#ifndef XPP_ODE_SOURCE_H
#define XPP_ODE_SOURCE_H

#include <stddef.h>

/* Private source view for the model builder. Offsets refer to the original
 * bytes and use half-open ranges. This view does not load or validate a model. */
typedef struct {
  size_t start, end;
} XppOdeSpan;

typedef enum {
  XPP_ODE_OPAQUE,
  XPP_ODE_BLANK,
  XPP_ODE_COMMENT,
  XPP_ODE_DONE,
  XPP_ODE_TRAILER,
  XPP_ODE_DIFFERENTIAL,
  XPP_ODE_MAP,
  XPP_ODE_FIXED,
  XPP_ODE_AUXILIARY,
  XPP_ODE_PARAMETER,
  XPP_ODE_INITIAL,
  XPP_ODE_OPTION,
  XPP_ODE_RESIDUAL,
  XPP_ODE_SOLVE
} XppOdeKind;

typedef struct {
  XppOdeSpan name;
  XppOdeSpan value;
} XppOdeField;

typedef struct {
  XppOdeKind kind;
  XppOdeSpan source;
  size_t first_line, line_count; /* one-based physical line numbers */
  size_t first_field, field_count;
} XppOdeItem;

typedef struct {
  const char *bytes;
  size_t length;
  const XppOdeItem *items;
  size_t item_count;
  const XppOdeField *fields;
  size_t field_count;
} XppOdeSource;

/* Owns an exact copy of the supplied bytes. Empty spans denote an unnamed
 * residual or an omitted solver guess. Release the view with
 * xpp_ode_source_free(). */
XppOdeSource *xpp_ode_source_read(const char *bytes, size_t length);
void xpp_ode_source_free(XppOdeSource *source);

#endif
