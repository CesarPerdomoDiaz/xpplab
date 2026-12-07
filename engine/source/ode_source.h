#ifndef XPP_ODE_SOURCE_H
#define XPP_ODE_SOURCE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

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
  XPP_ODE_SOLVE,
  XPP_ODE_CONSTANT,
  XPP_ODE_FUNCTION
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

typedef struct XppOdePatch XppOdePatch;

typedef enum {
  XPP_ODE_EDIT_OK,
  XPP_ODE_EDIT_INVALID,
  XPP_ODE_EDIT_NOT_FOUND,
  XPP_ODE_EDIT_AMBIGUOUS,
  XPP_ODE_EDIT_UNCHANGED,
  XPP_ODE_EDIT_STALE,
  XPP_ODE_EDIT_NO_MEMORY,
  XPP_ODE_EDIT_REFERENCED
} XppOdeEditResult;

/* Plan an edit of an existing unambiguous scalar declaration or numerical
 * integration option. The replacement is a decimal literal. Names are matched
 * case-insensitively, and supported declaration aliases share one scope. */
XppOdeEditResult xpp_ode_scalar_patch(const XppOdeSource *source, uint64_t revision,
                                    XppOdeKind kind, const char *name,
                                    const char *replacement, XppOdePatch **patch);

/* Replace the expression of an identified, supported source line. */
XppOdeEditResult xpp_ode_expression_patch(const XppOdeSource *source, uint64_t revision,
                                        size_t first_line, const char *replacement,
                                        XppOdePatch **patch);

/* Insert one supported declaration before a known terminator or at EOF. */
XppOdeEditResult xpp_ode_insert_patch(const XppOdeSource *source, uint64_t revision,
                                    const char *declaration, XppOdePatch **patch);

/* Remove a named declaration and an associated initial value after checking
 * references in all supported statements. Opaque statements refuse removal. */
/* A refusal may return caller-owned location text through diagnostic. */
XppOdeEditResult xpp_ode_remove_patch(const XppOdeSource *source, uint64_t revision,
                                     XppOdeKind kind, const char *name, bool inline_value,
                                     XppOdePatch **patch, char **diagnostic);
XppOdeEditResult xpp_ode_rename_patch(const XppOdeSource *source, uint64_t revision,
                                    XppOdeKind kind, const char *name, const char *replacement,
                                    XppOdePatch **patch);

/* Apply at the given revision and return an independent source view plus
 * an inverse patch for revision + 1. The caller advances the revision on
 * every text change, including manual edits and undo. Neither input is
 * mutated. Outputs are null on failure. */
XppOdeEditResult xpp_ode_patch_apply(const XppOdeSource *source, uint64_t revision,
                                   const XppOdePatch *patch, XppOdeSource **edited,
                                   XppOdePatch **inverse);
void xpp_ode_patch_free(XppOdePatch *patch);
/* Only for the owner of a linear undo history. Apply still checks the
 * expected source bytes. Ordinary pending patches keep their revision. */
void xpp_ode_patch_set_revision(XppOdePatch *patch, uint64_t revision);

#endif
