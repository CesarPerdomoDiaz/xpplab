#include "xppe.h"
#include "xppe_internal.h"
#include "ode_source.h"

#include <stdlib.h>

typedef struct Edit Edit;
struct Edit {
  XppOdePatch *patch;
  Edit *next;
};

struct XppeModelSource {
  XppOdeSource *view;
  uint64_t revision;
  Edit *undo, *redo;
  char *diagnostic;
};

static int refused(int code, const char *message) {
  xppe_set_error(message, NULL);
  return code;
}

static int edit_status(XppOdeEditResult result) {
  switch (result) {
    case XPP_ODE_EDIT_OK: return 1;
    case XPP_ODE_EDIT_UNCHANGED: return 0;
    case XPP_ODE_EDIT_INVALID: return refused(XPPE_ERR_RANGE, "expected an editable scalar and a finite decimal literal");
    case XPP_ODE_EDIT_NOT_FOUND: return refused(XPPE_ERR_NAME, "no matching scalar declaration");
    case XPP_ODE_EDIT_AMBIGUOUS: return refused(XPPE_ERR_STATE, "a duplicate or opaque declaration may define that scalar");
    case XPP_ODE_EDIT_STALE: return refused(XPPE_ERR_STATE, "the source revision has changed");
    default: return refused(XPPE_ERR_STATE, "could not allocate a source edit");
  }
}

static void clear_history(Edit *edit) {
  while (edit) {
    Edit *next = edit->next;
    xpp_ode_patch_free(edit->patch);
    free(edit);
    edit = next;
  }
}

int xppe_model_parse(const char *bytes, size_t length, XppeModelSource **out) {
  if (!out) return refused(XPPE_ERR_RANGE, "source output is required");
  *out = NULL;
  if (!bytes && length) return refused(XPPE_ERR_RANGE, "source bytes are required");
  XppeModelSource *source = calloc(1, sizeof *source);
  if (!source) return edit_status(XPP_ODE_EDIT_NO_MEMORY);
  source->view = xpp_ode_source_read(bytes, length);
  if (!source->view) {
    free(source);
    return edit_status(XPP_ODE_EDIT_NO_MEMORY);
  }
  *out = source;
  return XPPE_OK;
}

static void clear_diagnostic(XppeModelSource *source) {
  if (source->diagnostic == xppe_error()) xppe_set_error("", NULL);
  free(source->diagnostic);
  source->diagnostic = NULL;
}

void xppe_model_free(XppeModelSource *source) {
  if (!source) return;
  clear_diagnostic(source);
  clear_history(source->undo);
  clear_history(source->redo);
  xpp_ode_source_free(source->view);
  free(source);
}

const char *xppe_model_text(const XppeModelSource *source, size_t *length) {
  if (length) *length = source ? source->view->length : 0;
  return source ? source->view->bytes : NULL;
}

size_t xppe_model_items(const XppeModelSource *source) {
  return source ? source->view->item_count : 0;
}

static XppeSourceSpan span(XppOdeSpan input) {
  return (XppeSourceSpan){input.start, input.end};
}

int xppe_model_item(const XppeModelSource *source, size_t index, XppeSourceItem *out) {
  static const int kinds[] = {
    [XPP_ODE_OPAQUE] = XPPE_SOURCE_OPAQUE,
    [XPP_ODE_BLANK] = XPPE_SOURCE_BLANK,
    [XPP_ODE_COMMENT] = XPPE_SOURCE_COMMENT,
    [XPP_ODE_DONE] = XPPE_SOURCE_DONE,
    [XPP_ODE_TRAILER] = XPPE_SOURCE_TRAILER,
    [XPP_ODE_DIFFERENTIAL] = XPPE_SOURCE_DIFFERENTIAL,
    [XPP_ODE_MAP] = XPPE_SOURCE_MAP,
    [XPP_ODE_FIXED] = XPPE_SOURCE_FIXED,
    [XPP_ODE_AUXILIARY] = XPPE_SOURCE_AUXILIARY,
    [XPP_ODE_PARAMETER] = XPPE_SOURCE_PARAMETER,
    [XPP_ODE_INITIAL] = XPPE_SOURCE_INITIAL,
    [XPP_ODE_OPTION] = XPPE_SOURCE_OPTION,
    [XPP_ODE_RESIDUAL] = XPPE_SOURCE_RESIDUAL,
    [XPP_ODE_SOLVE] = XPPE_SOURCE_SOLVE,
    [XPP_ODE_CONSTANT] = XPPE_SOURCE_CONSTANT,
    [XPP_ODE_FUNCTION] = XPPE_SOURCE_FUNCTION
  };
  if (!out || index >= xppe_model_items(source))
    return refused(XPPE_ERR_RANGE, "no source item with that index");
  XppOdeItem item = source->view->items[index];
  int kind = (size_t)item.kind < sizeof kinds / sizeof *kinds ? kinds[item.kind] : XPPE_SOURCE_OPAQUE;
  *out = (XppeSourceItem){kind, span(item.source), item.first_line, item.line_count, item.field_count};
  return XPPE_OK;
}

int xppe_model_field(const XppeModelSource *source, size_t item, size_t index, XppeSourceField *out) {
  if (!out || item >= xppe_model_items(source) || index >= source->view->items[item].field_count)
    return refused(XPPE_ERR_RANGE, "no source field with that index");
  XppOdeField field = source->view->fields[source->view->items[item].first_field + index];
  *out = (XppeSourceField){span(field.name), span(field.value)};
  return XPPE_OK;
}

uint64_t xppe_model_revision(const XppeModelSource *source) {
  return source ? source->revision : 0;
}

static int apply(XppeModelSource *source, Edit *edit) {
  XppOdeSource *updated;
  XppOdePatch *inverse;
  XppOdeEditResult rc = xpp_ode_patch_apply(source->view, source->revision, edit->patch, &updated, &inverse);
  if (rc != XPP_ODE_EDIT_OK) return edit_status(rc);
  xpp_ode_patch_free(edit->patch);
  edit->patch = inverse;
  xpp_ode_source_free(source->view);
  source->view = updated;
  source->revision++;
  return 1;
}

static int record_edit(XppeModelSource *source, XppOdePatch *patch) {
  Edit *edit = malloc(sizeof *edit);
  if (!edit) {
    xpp_ode_patch_free(patch);
    return edit_status(XPP_ODE_EDIT_NO_MEMORY);
  }
  *edit = (Edit){patch, source->undo};
  int rc = apply(source, edit);
  if (rc < 0) {
    xpp_ode_patch_free(patch);
    free(edit);
    return rc;
  }
  source->undo = edit;
  clear_history(source->redo);
  source->redo = NULL;
  return rc;
}

int xppe_model_edit_number(XppeModelSource *source, uint64_t revision,
                           int kind, const char *name, const char *value) {
  if (!source || revision != source->revision) return edit_status(XPP_ODE_EDIT_STALE);
  XppOdeKind declaration;
  switch (kind) {
    case XPPE_SOURCE_PARAMETER: declaration = XPP_ODE_PARAMETER; break;
    case XPPE_SOURCE_INITIAL: declaration = XPP_ODE_INITIAL; break;
    case XPPE_SOURCE_CONSTANT: declaration = XPP_ODE_CONSTANT; break;
    case XPPE_SOURCE_OPTION: declaration = XPP_ODE_OPTION; break;
    default: return edit_status(XPP_ODE_EDIT_INVALID);
  }
  XppOdePatch *patch;
  XppOdeEditResult planned = xpp_ode_scalar_patch(source->view, revision, declaration, name, value, &patch);
  if (kind == XPPE_SOURCE_OPTION && planned == XPP_ODE_EDIT_INVALID)
    return refused(XPPE_ERR_RANGE, "expected a supported numerical setting and a valid finite value for it");
  return planned == XPP_ODE_EDIT_OK ? record_edit(source, patch) : edit_status(planned);
}

int xppe_model_edit_expression(XppeModelSource *source, uint64_t revision,
                               size_t line, const char *expression) {
  if (!source || revision != source->revision) return edit_status(XPP_ODE_EDIT_STALE);
  XppOdePatch *patch;
  XppOdeEditResult planned = xpp_ode_expression_patch(source->view, revision, line, expression, &patch);
  if (planned == XPP_ODE_EDIT_INVALID)
    return refused(XPPE_ERR_RANGE, "expected a single, bounded expression without source directives");
  if (planned == XPP_ODE_EDIT_NOT_FOUND)
    return refused(XPPE_ERR_NAME, "the source line has no editable expression");
  return planned == XPP_ODE_EDIT_OK ? record_edit(source, patch) : edit_status(planned);
}

static int move_edit(XppeModelSource *source, uint64_t revision, Edit **from, Edit **to) {
  if (revision != source->revision) return edit_status(XPP_ODE_EDIT_STALE);
  Edit *edit = *from;
  if (!edit) return 0;
  xpp_ode_patch_set_revision(edit->patch, revision);
  int rc = apply(source, edit);
  if (rc < 0) return rc;
  *from = edit->next;
  edit->next = *to;
  *to = edit;
  return rc;
}

int xppe_model_insert(XppeModelSource *source, uint64_t revision, const char *declaration) {
  if (!source || revision != source->revision) return edit_status(XPP_ODE_EDIT_STALE);
  XppOdePatch *patch;
  XppOdeEditResult planned = xpp_ode_insert_patch(source->view, revision, declaration, &patch);
  if (planned == XPP_ODE_EDIT_INVALID)
    return refused(XPPE_ERR_RANGE, "expected one supported declaration with one field");
  if (planned == XPP_ODE_EDIT_AMBIGUOUS)
    return refused(XPPE_ERR_STATE, "a duplicate name or an opaque statement prevents insertion");
  return planned == XPP_ODE_EDIT_OK ? record_edit(source, patch) : edit_status(planned);
}

static const XppOdeKind types[] = {
  [XPPE_SOURCE_DIFFERENTIAL] = XPP_ODE_DIFFERENTIAL, [XPPE_SOURCE_MAP] = XPP_ODE_MAP,
  [XPPE_SOURCE_FIXED] = XPP_ODE_FIXED, [XPPE_SOURCE_AUXILIARY] = XPP_ODE_AUXILIARY,
  [XPPE_SOURCE_PARAMETER] = XPP_ODE_PARAMETER, [XPPE_SOURCE_INITIAL] = XPP_ODE_INITIAL,
  [XPPE_SOURCE_OPTION] = XPP_ODE_OPTION, [XPPE_SOURCE_SOLVE] = XPP_ODE_SOLVE,
  [XPPE_SOURCE_CONSTANT] = XPP_ODE_CONSTANT,
  [XPPE_SOURCE_FUNCTION] = XPP_ODE_FUNCTION,
};

static int remove_declaration(XppeModelSource *source, uint64_t revision, int kind,
                              const char *name, bool inline_value) {
  if (!source || revision != source->revision) return edit_status(XPP_ODE_EDIT_STALE);
  if ((size_t)kind >= sizeof types / sizeof *types || types[kind] == XPP_ODE_OPAQUE)
    return refused(XPPE_ERR_RANGE, "expected a removable declaration kind");
  XppOdePatch *patch;
  clear_diagnostic(source);
  XppOdeEditResult planned = xpp_ode_remove_patch(source->view, revision, types[kind], name,
                                                 inline_value, &patch, &source->diagnostic);
  if (source->diagnostic) {
    xppe_set_source_error(source->diagnostic);
    return XPPE_ERR_STATE;
  }
  if (planned == XPP_ODE_EDIT_INVALID && inline_value)
    return refused(XPPE_ERR_RANGE, "expected a non-reserved parameter with a finite numeric literal");
  if (planned == XPP_ODE_EDIT_AMBIGUOUS)
    return refused(XPPE_ERR_STATE, "a duplicate name or an opaque statement prevents removal");

  if (planned == XPP_ODE_EDIT_NOT_FOUND)
    return refused(XPPE_ERR_NAME, "no declaration of that kind and name");
  return planned == XPP_ODE_EDIT_OK ? record_edit(source, patch) : edit_status(planned);
}

int xppe_model_remove(XppeModelSource *source, uint64_t revision, int kind, const char *name) {
  return remove_declaration(source, revision, kind, name, false);
}

int xppe_model_inline_parameter(XppeModelSource *source, uint64_t revision, const char *name) {
  return remove_declaration(source, revision, XPPE_SOURCE_PARAMETER, name, true);
}

int xppe_model_rename(XppeModelSource *source, uint64_t revision, int kind,
                      const char *name, const char *replacement) {
  if (!source || revision != source->revision) return edit_status(XPP_ODE_EDIT_STALE);
  XppOdePatch *patch;
  int rc = (size_t)kind < sizeof types / sizeof *types
    ? xpp_ode_rename_patch(source->view, revision, types[kind], name, replacement, &patch)
    : XPP_ODE_EDIT_INVALID;
  if (rc == XPP_ODE_EDIT_INVALID)
    return refused(XPPE_ERR_RANGE, "expected a named definition and a valid new name within the line limit");
  if (rc == XPP_ODE_EDIT_AMBIGUOUS)
    return refused(XPPE_ERR_STATE, "a collision, ambiguous reference or opaque statement prevents rename");
  if (rc == XPP_ODE_EDIT_NOT_FOUND)
    return refused(XPPE_ERR_NAME, "no definition of that kind and name");
  return rc == XPP_ODE_EDIT_OK ? record_edit(source, patch) : edit_status(rc);
}

int xppe_model_undo(XppeModelSource *source, uint64_t revision) {
  if (!source) return edit_status(XPP_ODE_EDIT_STALE);
  return move_edit(source, revision, &source->undo, &source->redo);
}

int xppe_model_redo(XppeModelSource *source, uint64_t revision) {
  if (!source) return edit_status(XPP_ODE_EDIT_STALE);
  return move_edit(source, revision, &source->redo, &source->undo);
}
