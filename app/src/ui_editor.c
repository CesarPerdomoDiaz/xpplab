/* The .ode file editor. */
#include <ctype.h>
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <SDL3/SDL.h>

#include "ui.h"
#include "ode_setting.h"

static int count_lines(const char *s) {
  int n = 1;
  for (; *s; s++)
    if (*s == '\n') n++;
  return n;
}

static int longest_line(const char *s) {
  int best = 0, cur = 0;
  for (; *s; s++) {
    if (*s == '\n') {
      if (cur > best) best = cur;
      cur = 0;
    } else {
      cur += *s == '\t' ? 4 : 1;
    }
  }
  return cur > best ? cur : best;
}

/* ---- Syntax highlighting ----------------------------------------------------
 *
 * The text box draws its text transparent; the coloured text is painted
 * underneath at the same glyph positions (the editor font is monospaced and
 * the box never scrolls by itself, so positions are exact). */

typedef struct {
  ImU32 text, comment, tutorial, keyword, number, function, param, var, option;
} Palette;

static Palette palette_for(App *a) {
  Palette p;
  if (a->dark) {
    p.text = igColorConvertFloat4ToU32(HEX(0xd4d4d4));
    p.comment = igColorConvertFloat4ToU32(HEX(0x6a9955));
    p.tutorial = igColorConvertFloat4ToU32(HEX(0xce9178));
    p.keyword = igColorConvertFloat4ToU32(HEX(0xc586c0));
    p.number = igColorConvertFloat4ToU32(HEX(0xb5cea8));
    p.function = igColorConvertFloat4ToU32(HEX(0xdcdcaa));
    p.param = igColorConvertFloat4ToU32(HEX(0x4fc1ff));
    p.var = igColorConvertFloat4ToU32(HEX(0xf28b82));
    p.option = igColorConvertFloat4ToU32(HEX(0x9cdcfe));
  } else {
    p.text = igColorConvertFloat4ToU32(HEX(0x1f1f1f));
    p.comment = igColorConvertFloat4ToU32(HEX(0x2e7d32));
    p.tutorial = igColorConvertFloat4ToU32(HEX(0xa31515));
    p.keyword = igColorConvertFloat4ToU32(HEX(0x7b1fa2));
    p.number = igColorConvertFloat4ToU32(HEX(0x098658));
    p.function = igColorConvertFloat4ToU32(HEX(0x795e26));
    p.param = igColorConvertFloat4ToU32(HEX(0x0451a5));
    p.var = igColorConvertFloat4ToU32(HEX(0xb71c1c));
    p.option = igColorConvertFloat4ToU32(HEX(0x001080));
  }
  return p;
}

static bool word_in(const char *w, int n, const char *const *list) {
  for (; *list; list++)
    if ((int)strlen(*list) == n && SDL_strncasecmp(w, *list, (size_t)n) == 0)
      return true;
  return false;
}

static bool name_in(const char *w, int n, char (*names)[APP_NAME_LEN], int count) {
  int i;
  for (i = 0; i < count; i++)
    if ((int)strlen(names[i]) == n && SDL_strncasecmp(w, names[i], (size_t)n) == 0)
      return true;
  return false;
}

static const char *const keywords[] = {
    "par", "param", "params", "p", "init", "i", "aux", "a", "number", "n",
    "table", "t", "wiener", "w", "markov", "m", "global", "g", "bdry", "b",
    "set", "done", "d", "volt", "v", "solv", "special", "export", "only",
    "options", "o", "include", "pi", NULL};
static const char *const functions[] = {
    "sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sinh", "cosh",
    "tanh", "exp", "ln", "log", "log10", "sqrt", "abs", "heav", "sign", "mod",
    "max", "min", "flr", "ran", "normal", "besselj", "bessely", "besseli",
    "erf", "erfc", "if", "then", "else", "delay", "int", "sum", "of",
    "hom_bcs", "shift", "del_shft", "lgamma", NULL};

static void draw_highlighted(App *a, ImDrawList *dl, ImVec2_c origin, float adv,
                             float lh, const char *text) {
  Palette c = palette_for(a);
  const char *p = text;
  int row = 0;
  while (1) {
    const char *e = strchr(p, '\n');
    const char *q;
    float x = origin.x, y = origin.y + row * lh;
    bool first_word = true;
    if (!e) e = p + strlen(p);
    /* Skip leading blanks to find what kind of line this is. */
    q = p;
    while (q < e && (*q == ' ' || *q == '\t')) q++;
    if (row + 1 == a->error_line) {
      ImU32 bg = igColorConvertFloat4ToU32(a->dark ? V4(0.6f, 0.1f, 0.1f, 0.35f)
                                                   : V4(1.0f, 0.3f, 0.3f, 0.18f));
      ImDrawList_AddRectFilled(dl, V2(origin.x - 4, y), V2(origin.x + 4000, y + lh),
                               bg, 0, 0);
    }
    if (q < e && (*q == '#' || *q == '"')) {
      ImU32 col = *q == '#' ? c.comment : c.tutorial;
      if (strncmp(q, "#include", 8) == 0) col = c.keyword;
      ImDrawList_AddText_Vec2(dl, V2(x + (float)(q - p) * adv, y), col, q, e);
    } else {
      bool option_line = q < e && *q == '@';
      const char *s = p;
      while (s < e) {
        ImU32 col = c.text;
        const char *t = s;
        if (*s == '\t') {
          x += 4 * adv;
          s++;
          continue;
        }
        if (isalpha((unsigned char)*s) || *s == '_') {
          int n;
          while (t < e && (isalnum((unsigned char)*t) || *t == '_')) t++;
          n = (int)(t - s);
          if (option_line)
            col = c.option;
          else if (first_word && t < e && *t == ' ' && word_in(s, n, keywords))
            col = c.keyword; /* "par a=1", but not the equation "a' = ..." */
          else if (t < e && *t == '(' && word_in(s, n, functions))
            col = c.function;
          else if (a->model_ok && name_in(s, n, a->pars, a->npars))
            col = c.param;
          else if (a->model_ok && name_in(s, n, a->vars, a->nvars))
            col = c.var;
          else if (word_in(s, n, functions))
            col = c.function;
          first_word = false;
        } else if (isdigit((unsigned char)*s) ||
                   (*s == '.' && s + 1 < e && isdigit((unsigned char)s[1]))) {
          while (t < e && (isalnum((unsigned char)*t) || *t == '.' ||
                           ((*t == '-' || *t == '+') && (t[-1] == 'e' || t[-1] == 'E'))))
            t++;
          col = option_line ? c.option : c.number;
        } else if (*s == '@' || *s == '!') {
          t = s + 1;
          col = c.keyword;
          first_word = *s == '@';
        } else {
          t = s + 1;
          if (*s != ' ') first_word = false;
        }
        ImDrawList_AddText_Vec2(dl, V2(x, y), col, s, t);
        x += (float)(t - s) * adv;
        s = t;
      }
    }
    if (!*e) break;
    p = e + 1;
    row++;
  }
}

static int resize_callback(ImGuiInputTextCallbackData *d) {
  App *a = (App *)d->UserData;
  if (d->EventFlag == ImGuiInputTextFlags_CallbackResize) {
    size_t want = (size_t)d->BufTextLen + 65536;
    if (want > a->editor_cap) {
      char *n = realloc(a->editor, want);
      if (n) {
        a->editor = n;
        a->editor_cap = want;
      }
    }
    d->Buf = a->editor;
    d->BufSize = (int)a->editor_cap;
  }
  return 0;
}

/* Append a snippet at the end of the model, before "done" if present. */
static void insert_snippet(App *a, const char *snippet) {
  char *done = strstr(a->editor, "\ndone");
  size_t n = strlen(a->editor), s = strlen(snippet);
  if (n + s + 2 >= a->editor_cap) return;
  if (done) {
    size_t at = (size_t)(done - a->editor) + 1;
    memmove(a->editor + at + s, a->editor + at, n - at + 1);
    memcpy(a->editor + at, snippet, s);
  } else {
    memcpy(a->editor + n, snippet, s + 1);
  }
  app_editor_changed(a);
}

static void snippets_menu(App *a) {
  static const struct {
    const char *label, *text, *tip;
  } items[] = {
      {"Differential equation", "x' = -x\n", "dx/dt = ...  (or dx/dt = ...)"},
      {"Map (difference equation)", "x(t+1) = r*x*(1-x)\n",
       "Use with method 'discrete'."},
      {"Parameters", "par a=1, b=2\n", "Named constants you can change live."},
      {"Initial values", "init x=0.1\n", "Starting values of the variables."},
      {"Auxiliary output", "aux energy = 0.5*x^2\n",
       "An extra quantity to plot and save."},
      {"Function", "f(u) = u^3 - u\n", "A user function to use in equations."},
      {"Fixed quantity", "s = x + y\n", "An intermediate quantity."},
      {"Integration settings", "@ total=100, dt=0.05, meth=rungekutta\n",
       "Options read when the model loads."},
      {"Phase-plane axes", "@ xp=x, yp=y, xlo=-2, xhi=2, ylo=-2, yhi=2\n",
       "Which variables the phase plane shows."},
      {"AUTO settings", "@ ds=0.01, dsmax=0.05, parmin=0, parmax=2, nmax=500\n",
       "Defaults for the bifurcation window."},
      {"Parameter set", "set fast {a=2, total=50}\n",
       "A named group of values (Workspace > Sets)."},
      {"Noise (Wiener process)", "wiener w\n",
       "Use w in an equation for additive noise; use method euler."},
      {"Delay", "x' = -x(t-tau)\npar tau=1\n@ delay=2\n",
       "delay(x,tau) also works. @ delay sets the maximum delay."},
      {"Table from a file", "table g g.tab\n", "Tabulated function."},
      {"Comment", "# a comment\n", "Lines starting with # are ignored."},
  };
  int i;
  for (i = 0; i < (int)(sizeof items / sizeof items[0]); i++) {
    if (igMenuItem_Bool(items[i].label, NULL, false, true))
      insert_snippet(a, items[i].text);
    Tooltip(items[i].tip);
  }
}

static bool expression_kind(int kind) {
  return kind == XPPE_SOURCE_DIFFERENTIAL || kind == XPPE_SOURCE_MAP ||
         kind == XPPE_SOURCE_FIXED || kind == XPPE_SOURCE_AUXILIARY ||
         kind == XPPE_SOURCE_FUNCTION || kind == XPPE_SOURCE_RESIDUAL;
}

static bool editable_kind(int kind) {
  return kind == XPPE_SOURCE_PARAMETER || kind == XPPE_SOURCE_INITIAL ||
         kind == XPPE_SOURCE_CONSTANT || kind == XPPE_SOURCE_OPTION || expression_kind(kind);
}

static bool editable_field(int kind, const char *text, XppeSourceField field) {
  return kind != XPPE_SOURCE_OPTION ||
         xpp_ode_setting(text + field.name.start, field.name.end - field.name.start, false);
}

static void builder_add(App *a) {
  static const struct {
    const char *label, *prefix, *suffix;
  } forms[] = {
    {"Differential equation", "", "'"}, {"Map", "", "(t+1)"},
    {"Parameter", "par ", ""}, {"Initial value", "init ", ""},
    {"Constant", "number ", ""}, {"Function", "", ""},
    {"Auxiliary output", "aux ", ""}, {"Fixed expression", "", ""},
    {"Integration setting", "@ ", ""}, {"Algebraic residual", "0", ""},
    {"Algebraic solver guess", "solv ", ""},
  };
  static int kind;
  static char name[128], value[960];
  if (igButton("Add declaration…", V2(0, 0))) igOpenPopup_Str("Add declaration", 0);
  if (!igBeginPopup("Add declaration", 0)) return;
  if (igBeginCombo("Type", forms[kind].label, 0)) {
    for (int i = 0; i < (int)(sizeof forms / sizeof forms[0]); ++i)
      if (igSelectable_Bool(forms[i].label, i == kind, 0, V2(0, 0))) kind = i;
    igEndCombo();
  }
  bool residual = strcmp(forms[kind].prefix, "0") == 0;
  bool function = strcmp(forms[kind].label, "Function") == 0;
  if (!residual)
    igInputText(function ? "Name and arguments" : "Name", name, sizeof name, 0, NULL, NULL);
  igInputText("Value or formula", value, sizeof value, 0, NULL, NULL);
  igBeginDisabled((!residual && !name[0]) || !value[0]);
  if (igButton("Add", V2(0, 0))) {
    char declaration[sizeof name + sizeof value + 16];
    snprintf(declaration, sizeof declaration, "%s%s%s=%s",
             forms[kind].prefix, residual ? "" : name, forms[kind].suffix, value);
    if (app_builder_insert(a, declaration)) {
      name[0] = value[0] = '\0';
      igCloseCurrentPopup();
    }
  }
  igEndDisabled();
  igEndPopup();
}

static void builder_manage(App *a) {
  static const struct { const char *label, *kind; bool rename; } types[] = {
    {"Differential equation", "ode", true}, {"Map", "map", true}, {"Parameter", "par", true},
    {"Initial value", "init", false}, {"Auxiliary output", "aux", true},
    {"Fixed expression", "fixed", true}, {"Integration setting", "option", false},
    {"Algebraic solver guess", "solve", true},
    {"Constant", "number", true},
    {"Function", "function", true},
  };
  static int selected;
  static char name[APP_NAME_LEN], new_name[APP_NAME_LEN];
  if (igButton("Manage declarations…", V2(0, 0))) igOpenPopup_Str("Manage declarations", 0);
  if (!igBeginPopup("Manage declarations", 0)) return;
  if (igBeginCombo("Type", types[selected].label, 0)) {
    for (int i = 0; i < (int)(sizeof types / sizeof types[0]); ++i)
      if (igSelectable_Bool(types[i].label, i == selected, 0, V2(0, 0))) selected = i;
    igEndCombo();
  }
  igInputText("Name", name, sizeof name, 0, NULL, NULL);
  if (types[selected].rename) igInputText("New name", new_name, sizeof new_name, 0, NULL, NULL);
  igBeginDisabled(!name[0]);
  bool edited = igButton("Remove", V2(0, 0)) && app_builder_manage(a, types[selected].kind, name, NULL, false);
  igEndDisabled();
  if (types[selected].rename) {
    igSameLine(0, -1);
    igBeginDisabled(!name[0] || !new_name[0]);
    if (igButton("Rename", V2(0, 0))) edited = app_builder_manage(a, types[selected].kind, name, new_name, false);
    igEndDisabled();
  }
  if (!strcmp(types[selected].kind, "par")) {
    igBeginDisabled(!name[0]);
    if (igButton("Replace uses with value and remove", V2(0, 0)))
      edited = app_builder_manage(a, "par", name, NULL, true);
    igEndDisabled();
  }
  if (a->builder_refused) TextWrapped(a->builder_engine->api.xppe_error());
  if (edited) {
    name[0] = new_name[0] = '\0';
    igCloseCurrentPopup();
  }
  igEndPopup();
}

static void builder_panel(App *a) {
  if (!igCollapsingHeader_TreeNodeFlags("Model builder", ImGuiTreeNodeFlags_DefaultOpen)) return;
  if (a->editor_has_nul) {
    TextWrapped("This file contains NUL bytes. The editor shows only the text before the first NUL.");
    return;
  }
  bool rust = a->rust_builder;
  if (igCheckbox("Use Rust source editor", &rust))
    app_builder_backend(a, rust);
  if (rust) {
    igSameLine(0, -1);
    if (igButton("Check Rust model", V2(0, 0)))
      app_builder_compile_rust(a);
  }
  if (!app_builder_sync(a)) return;
  if (igButton("Undo source edit", V2(0, 0))) app_builder_history(a, false);
  igSameLine(0, -1);
  if (igButton("Redo source edit", V2(0, 0))) app_builder_history(a, true);
  igSameLine(0, -1);
  DocButton(a, "builder");
  builder_add(a);
  igSameLine(0, -1);
  builder_manage(a);
  xpp_engine_api *x = &a->builder_engine->api;
  if (a->builder_refused && !igIsPopupOpen_Str("Manage declarations", 0))
    TextWrapped(x->xppe_error());
  size_t count = x->xppe_model_items(a->builder);
  size_t rows = 0;
  for (size_t i = 0; i < count && rows < 5; ++i) {
    XppeSourceItem item;
    if (x->xppe_model_item(a->builder, i, &item) != XPPE_OK || !editable_kind(item.kind)) continue;
    for (size_t j = 0; j < item.field_count && rows < 5; ++j) {
      XppeSourceField field;
      if (x->xppe_model_field(a->builder, i, j, &field) == XPPE_OK &&
          editable_field(item.kind, a->editor, field)) ++rows;
    }
  }
  if (!rows) {
    igTextDisabled("Add a differential equation or map to define a state.");
    return;
  }
  float height = (float)(rows < 5 ? rows : 5) * igGetFrameHeightWithSpacing() +
                 2 * igGetStyle()->WindowPadding.y;
  if (!igBeginChild_Str("builder values", V2(0, height),
                        ImGuiChildFlags_Borders, 0)) {
    igEndChild();
    return;
  }
  bool edited = false;
  for (size_t i = 0; i < count && !edited; ++i) {
    XppeSourceItem item;
    if (x->xppe_model_item(a->builder, i, &item) != XPPE_OK || !editable_kind(item.kind)) continue;
    bool expression = expression_kind(item.kind);
    igPushID_Int((int)i);
    for (size_t j = 0; j < item.field_count && !edited; ++j) {
      XppeSourceField field;
      if (x->xppe_model_field(a->builder, i, j, &field) != XPPE_OK) continue;
      char name[APP_NAME_LEN], value[1024], label[96];
      size_t namesize = field.name.end - field.name.start;
      size_t valuesize = field.value.end - field.value.start;
      if (!editable_field(item.kind, a->editor, field)) continue;
      size_t capacity = expression ? sizeof value : 64;
      if (namesize >= sizeof name || valuesize >= capacity) continue;
      snprintf(name, sizeof name, "%.*s", (int)namesize, a->editor + field.name.start);
      snprintf(value, sizeof value, "%.*s", (int)valuesize, a->editor + field.value.start);
      const char *prefix = item.kind == XPPE_SOURCE_AUXILIARY ? "aux " :
                           item.kind == XPPE_SOURCE_OPTION ? "@ " :
                           item.kind == XPPE_SOURCE_CONSTANT ? "number " :
                           item.kind == XPPE_SOURCE_RESIDUAL ? "0" : "";
      const char *suffix = item.kind == XPPE_SOURCE_INITIAL ? "(0)" :
                           item.kind == XPPE_SOURCE_DIFFERENTIAL ? "'" :
                           item.kind == XPPE_SOURCE_MAP ? "(t+1)" :
                           item.kind == XPPE_SOURCE_FUNCTION ? "(…)" : "";
      snprintf(label, sizeof label, "%s%s%s  (line %zu)", prefix, name, suffix, item.first_line);
      igPushID_Int((int)j);
      float available = igGetContentRegionAvail().x - igCalcTextSize(label, NULL, false, -1).x -
                        igGetStyle()->ItemInnerSpacing.x;
      igSetNextItemWidth(expression ? fmaxf(8 * igGetFontSize(), available) : 8 * igGetFontSize());
      if (igInputText(label, value, capacity, ImGuiInputTextFlags_EnterReturnsTrue, NULL, NULL)) {
        edited = expression ? app_builder_expression(a, item.first_line, value)
                            : app_builder_edit(a, item.kind, name, value);
      }
      igPopID();
    }
    igPopID();
  }
  igEndChild();
}

void ui_editor(App *a) {
  int lines, i;
  float lh, gutter;
  char title[300];
  snprintf(title, sizeof title, "%s%s###" WIN_EDITOR,
           a->model_name[0] ? a->model_name : "Editor",
           a->editor_dirty ? " *" : "");
  if (!igBegin(title, &a->show_editor, ImGuiWindowFlags_MenuBar)) {
    igEnd();
    return;
  }
  if (igBeginMenuBar()) {
    if (igMenuItem_Bool("Check", NULL, false, a->editor[0] && !a->editor_has_nul))
      app_check_editor(a);
    Tooltip("Load a private copy in XPPAUT. Keep the current file, parameters and results.");
    if (igMenuItem_Bool("Apply", MOD "Enter", false, a->editor[0] != 0))
      app_apply_editor(a);
    Tooltip("Check the draft, then save and run. A successful reload clears previous results.");
    if (igMenuItem_Bool("Revert", NULL, false,
                        a->editor_dirty && a->model_path[0])) {
      char p[1024];
      snprintf(p, sizeof p, "%s", a->model_path);
      app_open(a, p);
    }
    if (igBeginMenu("Insert", true)) {
      snippets_menu(a);
      igEndMenu();
    }
    if (igMenuItem_Bool("Syntax help", NULL, false, true))
      ui_show_help(a, "odefile");
    igEndMenuBar();
  }

  if (a->load_error[0]) {
    igPushStyleColor_Vec4(ImGuiCol_ChildBg, a->dark ? HEX(0x482328) : HEX(0xfdecea));
    float spacing = igGetTextLineHeightWithSpacing();
    float error_height = fminf(6.6f * spacing, fmaxf(3.0f * spacing, igGetContentRegionAvail().y * .38f));
    if (igBeginChild_Str("err", V2(0, error_height), ImGuiChildFlags_Borders, 0)) {
      ImVec4_c alert = a->dark ? HEX(0xffc7c7) : HEX(0x961e1e);
      if (a->error_line > 0) {
        char label[48];
        snprintf(label, sizeof label, "Show line %d", a->error_line);
        if (igSmallButton(label)) a->jump_error = true;
        if (igGetContentRegionAvail().x > 21 * igGetFontSize()) igSameLine(0, -1);
      }
      igTextColored(alert, "%s", a->model_ok ? "Draft rejected" : "Load failed");
      if (a->model_ok) TextWrapped("The previous model and results are still active.");
      igPushFont(g_fonts.mono, 0.0f);
      TextWrapped(a->load_error);
      igPopFont();
    }
    igEndChild();
    igPopStyleColor(1);
  } else if (a->editor_dirty && a->model_ok) {
    TextWrapped("Unsaved draft. Calculations use the last loaded version.");
  }

  if (a->jump_error || igGetContentRegionAvail().y < 15 * igGetFontSize())
    igSetNextItemOpen(false, a->jump_error ? ImGuiCond_Always : ImGuiCond_Appearing);
  builder_panel(a);

  /* Line numbers and text scroll together inside one child window. */
  lines = count_lines(a->editor);
  igPushFont(g_fonts.mono, 0.0f);
  lh = igGetTextLineHeight();
  gutter = igCalcTextSize("00000", NULL, false, -1).x;
  if (igBeginChild_Str("code", V2(0, 0), ImGuiChildFlags_Borders,
                       ImGuiWindowFlags_HorizontalScrollbar)) {
    const ImGuiStyle *st = igGetStyle();
    float y0 = igGetCursorPosY() + st->FramePadding.y;
    if (a->jump_error && a->error_line > 0 && a->error_line <= lines) {
      igSetScrollFromPosY_Float(y0 + (a->error_line - .5f) * lh - igGetScrollY(), .35f);
      igSetScrollX_Float(0);
    }
    a->jump_error = false;
    float adv = ImFont_CalcTextSizeA(igGetFont(), igGetFontSize(), FLT_MAX, 0, "M",
                                     NULL, NULL).x;
    float width = (float)longest_line(a->editor) * adv + 2 * st->FramePadding.x + 40;
    ImVec2_c origin;
    igBeginGroup();
    for (i = 1; i <= lines + 1; i++) {
      igSetCursorPosY(y0 + (i - 1) * lh);
      if (i == a->error_line) {
        igTextColored(a->dark ? HEX(0xffaaaa) : HEX(0xa41f1f), "%4d>", i);
        ImDrawList *draw = igGetWindowDrawList();
        ImVec2_c lo = ImDrawList_GetClipRectMin(draw), hi = ImDrawList_GetClipRectMax(draw);
        ImVec2_c p = igGetItemRectMin(), q = igGetItemRectMax();
        if (p.x >= lo.x && q.x <= hi.x && p.y >= lo.y && q.y <= hi.y)
          a->visible_error_frame = igGetFrameCount();
      } else
        igTextDisabled("%4d", i);
    }
    igEndGroup();
    igSameLine(gutter + 10, 0);
    igSetCursorPosY(y0 - st->FramePadding.y);
    origin = igGetCursorScreenPos();
    origin.x += st->FramePadding.x;
    origin.y += st->FramePadding.y;
    draw_highlighted(a, igGetWindowDrawList(), origin, adv, lh, a->editor);
    /* The text box keeps its cursor and selection; its own text and
       background are invisible so the colours above show through. */
    igPushStyleColor_Vec4(ImGuiCol_Text, V4(0, 0, 0, 0));
    igPushStyleColor_Vec4(ImGuiCol_FrameBg, V4(0, 0, 0, 0));
    igPushStyleColor_Vec4(ImGuiCol_InputTextCursor, a->dark ? HEX(0xffffff) : HEX(0x000000));
    if (width < igGetContentRegionAvail().x) width = -1;
    if (igInputTextMultiline("##text", a->editor, a->editor_cap,
                             V2(width, (lines + 2) * lh + 8),
                             ImGuiInputTextFlags_AllowTabInput |
                                 ImGuiInputTextFlags_CallbackResize |
                                 (a->editor_has_nul ? ImGuiInputTextFlags_ReadOnly : 0),
                             resize_callback, a))
      app_editor_changed(a);
    igPopStyleColor(3);
  }
  igEndChild();
  igPopFont();
  igEnd();
}
