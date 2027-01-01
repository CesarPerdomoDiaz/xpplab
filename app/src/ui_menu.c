/* Main menu, toolbar and status bar. */
#include "rust_experiment.h"
#include <stdio.h>
#include <string.h>

#include <SDL3/SDL.h>

#include "actions.h"
#include "ui.h"
#include "update_check.h"

/* A menu item of the action table (actions.c). */
static void draw_item(App *a, const Action *x) {
  const char *why;
  bool ok = action_available(a, x, &why);
  if (igMenuItem_Bool(x->name, x->shortcut, action_checked(a, x), ok)) action_run(a, x);
  if (igIsItemHovered(ImGuiHoveredFlags_AllowWhenDisabled)) {
    if (!ok && why[0])
      igSetTooltip("%s", why);
    else if (x->tip)
      igSetTooltip("%s", x->tip);
  }
}

static void menu_open_recent(App *a) {
  int i;
  if (igBeginMenu("Open recent", a->nrecent > 0)) {
    for (i = 0; i < a->nrecent; i++)
      if (igMenuItem_Bool(a->recent[i], NULL, false, true)) {
        char p[1024];
        snprintf(p, sizeof p, "%s", a->recent[i]);
        app_open(a, p);
        break;
      }
    igEndMenu();
  }
}

/* The items of one menu, in the table's order. Items with the same submenu
   follow one another and make a submenu. */
static void draw_menu(App *a, const char *menu) {
  int i = 0;
  while (i < app_nactions) {
    const Action *x = &app_actions[i];
    if (strcmp(x->menu, menu) != 0) {
      i++;
      continue;
    }
    if (x->sep_before) igSeparator();
    if (x->submenu) {
      const char *why;
      if (igBeginMenu(x->submenu, action_available(a, x, &why))) {
        for (; i < app_nactions && app_actions[i].submenu &&
               !strcmp(app_actions[i].submenu, x->submenu);
             i++)
          draw_item(a, &app_actions[i]);
        igEndMenu();
      } else {
        for (; i < app_nactions && app_actions[i].submenu &&
               !strcmp(app_actions[i].submenu, x->submenu);
             i++) {}
      }
      continue;
    }
    draw_item(a, x);
    if (!strcmp(x->id, "file.new") && igBeginMenu("New from template", true)) {
      for (const AppModelTemplate *tmpl = app_model_templates; tmpl->name; ++tmpl)
        if (igMenuItem_Bool(tmpl->label, NULL, false, true)) app_new_template(a, tmpl->name);
      igEndMenu();
    }
    if (!strcmp(x->id, "file.open")) {
      if (igMenuItem_Bool("Projects and checks…", NULL, false, true)) app_command(a, "study projects");
      if (igMenuItem_Bool("Import SBML…", NULL, false, true)) ui_dialog_import_model(a, false);
      if (igMenuItem_Bool("Import NeuroML point cell (experimental)…", NULL, false, true))
        ui_dialog_import_model(a, true);
      menu_open_recent(a);
    }
    i++;
  }
}

void ui_menu_bar(App *a) {
  if (!igBeginMainMenuBar()) return;
  if (igBeginMenu("File", true)) {
    draw_menu(a, "File");
    igEndMenu();
  }
  if (igBeginMenu("Run", true)) {
    if (igBeginMenu("Run button backend", true)) {
      if (igMenuItem_Bool("C reference", NULL, !a->rust_workspace_runs, true))
        app_command(a, "run backend c");
      if (igMenuItem_Bool("Rust workspace curve", NULL, a->rust_workspace_runs, true))
        app_command(a, "run backend rust");
      igEndMenu();
    }
    draw_menu(a, "Run");
    if (igBeginMenu("Scientific analysis with Rust", a->model_ok)) {
      static const char *const names[]={"Lyapunov spectrum","Periodic adjoint","Multiple shooting","Periodic collocation","Poincaré section","Hopf criticality","MIMO frequency response","Two-point boundary shooting"};
      static const char *const operations[]={"spectrum","phase-response","periodic-multiple","periodic-collocation","section","hopf","mimo","bvp"};
      for (size_t i=0;i<SDL_arraysize(names);i++) if (igMenuItem_Bool(names[i],NULL,false,true)) {
        char command[96];snprintf(command,sizeof command,"rust science-current %s",operations[i]);app_command(a,command);
      }
      igEndMenu();
    }
    if (igMenuItem_Bool("Rust experiment…", NULL, false, a->model_ok))
      app_command(a, "rust open");
    if (igMenuItem_Bool("Add Rust run to workspace plots", NULL, false, a->model_ok))
      app_command(a, "rust workspace");
    igEndMenu();
  }
  if (igBeginMenu("View", true)) {
    draw_menu(a, "View");
    igEndMenu();
  }
  if (igBeginMenu("Help", true)) {
    draw_menu(a, "Help");
    igEndMenu();
  }
  if (update_check_available() && igMenuItem_Bool("Update available", NULL, false, true))
    ui_show_help(a, "whats-new");
  igEndMainMenuBar();
}

typedef struct {
  float width, used;
  int rows;
  bool draw;
} Toolbar;

static float label_width(const char *label) {
  return igCalcTextSize(label, NULL, true, -1.0f).x;
}

/* Measure and draw with the same row breaks. Widths include each control's
   frame, text and any inline label. */
static bool toolbar_item(Toolbar *bar, float width, float gap) {
  if (bar->used > 0 && bar->used + gap + width <= bar->width) {
    bar->used += gap + width;
    if (bar->draw) igSameLine(0, gap);
  } else {
    bar->used = width;
    bar->rows++;
  }
  return bar->draw;
}

/* Doc names the reference page, which F1 over the button opens. */
static bool tool(Toolbar *bar, const char *label, const char *tip, bool enabled,
                 const char *doc) {
  ImGuiStyle *style = igGetStyle();
  bool clicked;
  if (!toolbar_item(bar, label_width(label) + 2 * style->FramePadding.x,
                    style->ItemSpacing.x))
    return false;
  igBeginDisabled(!enabled);
  clicked = igButton(label, V2(0, 0));
  igEndDisabled();
  if (doc) DocHover(doc);
  if (igIsItemHovered(ImGuiHoveredFlags_AllowWhenDisabled |
                      ImGuiHoveredFlags_DelayShort) &&
      igBeginTooltip()) {
    igPushTextWrapPos(igGetFontSize() * 28.0f);
    igTextUnformatted(tip, NULL);
    if (doc) igTextDisabled("F1: its reference page (doc %s).", doc);
    igPopTextWrapPos();
    igEndTooltip();
  }
  return clicked;
}

static void run_button(App *a, Toolbar *bar) {
  if (bar->draw) {
    igPushStyleColor_Vec4(ImGuiCol_Button, HEX(0x2e7d32));
    igPushStyleColor_Vec4(ImGuiCol_ButtonHovered, HEX(0x388e3c));
    igPushStyleColor_Vec4(ImGuiCol_Text, HEX(0xffffff));
  }
  if (tool(bar, "  Run  ", "Integrate from the current initial values (" MOD "R, F5, or I G).",
           a->model_ok, "run"))
    app_run_selected(a);
  if (bar->draw) igPopStyleColor(3);
}

static void run_settings(App *a, Toolbar *bar) {
  const ImGuiStyle *style = igGetStyle();
  const float gap = style->ItemSpacing.x;
  const float inner = style->ItemInnerSpacing.x;
  const float frame = igGetFrameHeight();
  const float total_input = 5.0f * igGetFontSize();
  const float method_input = 7.0f * igGetFontSize();
  const float total_width = label_width("Total time") + inner + total_input;
  const float method_width = label_width("Method") + inner + method_input;
  const float live_width = frame + inner + label_width("Live");
  const float keep_width = frame + inner + label_width("Keep curves");
  const float settings_width = total_width + method_width + live_width + keep_width + 3 * gap;
  const float section_gap = bar->rows == 1 ? 2 * gap : gap;

  /* Keep the numerical settings together when a whole row can hold them. */
  if (settings_width <= bar->width && bar->used + section_gap + settings_width > bar->width)
    bar->used = 0;

  if (toolbar_item(bar, total_width, section_gap)) {
    double total = a->total;
    igAlignTextToFramePadding();
    igTextUnformatted("Total time", NULL);
    igSameLine(0, inner);
    igSetNextItemWidth(total_input);
    if (InputDouble("##total", &total, "%g")) {
      char v[64];
      snprintf(v, sizeof v, "%.17g", total);
      app_set_option(a, "TOTAL", v);
    }
    Tooltip("How long to integrate (the TOTAL option).");
  }
  if (toolbar_item(bar, method_width, gap)) {
    igAlignTextToFramePadding();
    igTextUnformatted("Method", NULL);
    igSameLine(0, inner);
    igSetNextItemWidth(method_input);
    if (igBeginCombo("##meth", app_method_name(a->meth), 0)) {
      int i;
      for (i = 0; i < 15; i++)
        if (igSelectable_Bool(app_method_name(i), i == a->meth, 0, V2(0, 0)))
          app_set_option(a, "METH", app_method_name(i));
      igEndCombo();
    }
    Tooltip("The integrator. See Help > Numerical methods for advice.");
  }
  if (toolbar_item(bar, live_width, gap)) {
    igCheckbox("Live", &a->live);
    Tooltip("Rerun automatically whenever you change a parameter or an "
            "initial value.");
  }
  if (toolbar_item(bar, keep_width, gap)) {
    igCheckbox("Keep curves", &a->keep_curves);
    Tooltip("Keep earlier trajectories on the plots so you can compare "
            "them. Use E (erase) to clear.");
  }
}

/* Leave room for the graph on small screens. All commands are still in
   the menu bar and palette. Panels brings an existing tab forward without
   toggling it off as the View menu would do. */
static void compact_toolbar(App *a, Toolbar *bar) {
  if (tool(bar, "Panels", "Open a panel or bring its tab to the front.", true, NULL))
    igOpenPopup_Str("panels", 0);
  if (bar->draw && igBeginPopup("panels", 0)) {
    ui_panels(a, true);
    igEndPopup();
  }
  if (bar->width >= 24 * igGetFontSize() &&
      tool(bar, "Open", "Open an XPPAUT .ode file (" MOD "O).", true, "open"))
    ui_dialog_open(a);
  run_button(a, bar);
  if (tool(bar, "Settings", "Integration time, method, Live and Keep curves.",
           a->model_ok, NULL))
    igOpenPopup_Str("run-settings", 0);
  if (bar->draw && igBeginPopup("run-settings", 0)) {
    Toolbar settings = {.width = 14 * igGetFontSize(), .draw = true};
    run_settings(a, &settings);
    igEndPopup();
  }
  if (bar->width >= 24 * igGetFontSize() &&
      tool(bar, "Tools", "Find equilibria, nullclines, bifurcations and analyses.",
           a->model_ok, NULL))
    igOpenPopup_Str("tools", 0);
  if (bar->draw && igBeginPopup("tools", 0)) {
    draw_menu(a, "Run");
    igEndPopup();
  }
}

float ui_toolbar(App *a, float width, bool draw) {
  Toolbar bar = {.width = width, .draw = draw};
  ImGuiStyle *style = igGetStyle();
  const float frame = igGetFrameHeight();
  const bool ok = a->model_ok;
  const bool has_bvp = ok && a->nbcs > 0;
  const bool has_animation = ok && a->ani.loaded;

  if (width < 60 * igGetFontSize()) {
    compact_toolbar(a, &bar);
    return bar.rows * frame + (bar.rows - 1) * style->ItemSpacing.y;
  }
  if (tool(&bar, "New", "Start a new model from a template (" MOD "N).", true, "new"))
    app_new_model(a);
  if (tool(&bar, "Open", "Open an XPPAUT .ode file (" MOD "O).", true, "open")) ui_dialog_open(a);
  if (tool(&bar, "Save", "Save the model and reload it (" MOD "S).", a->editor[0] != 0, "save"))
    app_apply_editor(a);
  run_button(a, &bar);
  if (tool(&bar, "Equilibrium",
           "Find a steady state near the current initial values with "
           "Newton's method, and show its stability (S G).",
           ok, "eq"))
    app_command(a, "eq");
  if (tool(&bar, "Nullclines",
           "Draw the curves where dx/dt = 0 and dy/dt = 0 in the phase plane "
           "(N N). Equilibria sit where they cross.",
           ok && a->nvars > 1, "nullclines"))
    app_command(a, a->pp.nullclines ? "nullclines off" : "nullclines");
  if (tool(&bar, "Flow", "Show the direction field in the phase plane (D D).",
           ok && a->nvars > 1, "dirfield"))
    app_command(a, "dirfield");
  if (tool(&bar, "Bifurcation",
           "Open the AUTO window: follow equilibria and periodic orbits as a "
           "parameter changes.",
           ok, "auto steady")) {
    a->show_auto = true;
    igSetWindowFocus_Str(WIN_AUTO);
  }
  if (tool(&bar, "Analysis",
           "Spectra, histograms, correlations, Liapunov exponents, phase "
           "response curves and curve fitting on the last run; the "
           "linearisation at an equilibrium.",
           ok, NULL)) {
    a->show_analysis = true;
    igSetWindowFocus_Str(WIN_ANALYSIS);
  }
  if (has_bvp &&
      tool(&bar, "Solve BVP",
           "Solve the boundary-value problem: shoot from the initial values "
           "until the model's bndry conditions hold (XPPAUT's Bndryval).",
           true, "bvp"))
    app_command(a, "bvp");
  if (has_animation &&
      tool(&bar, "Animate", "Play the model's animation (.ani file) over the run.",
           true, "ani")) {
    a->show_ani = true;
    igSetWindowFocus_Str(WIN_ANI);
  }
  if (ok) run_settings(a, &bar);
  return bar.rows * frame + (bar.rows - 1) * style->ItemSpacing.y;
}

/* Fit at the actual font size and leave the full message on hover.
   Never cut a multi-byte UTF-8 character in half. */
static void status_text(const char *text, float width, ImVec4_c color) {
  if (igCalcTextSize(text, NULL, false, -1).x <= width) {
    igTextColored(color, "%s", text);
    return;
  }
  char shown[540];
  float limit = width - igCalcTextSize("...", NULL, false, -1).x;
  size_t lo = 0, hi = strlen(text);
  if (hi > sizeof shown - 4) hi = sizeof shown - 4;
  while (lo < hi) {
    size_t mid = lo + (hi - lo + 1) / 2;
    size_t end = mid;
    while (end && ((unsigned char)text[end] & 0xc0) == 0x80) --end;
    if (igCalcTextSize(text, text + end, false, -1).x <= limit)
      lo = mid;
    else
      hi = mid - 1;
  }
  while (lo && ((unsigned char)text[lo] & 0xc0) == 0x80) --lo;
  snprintf(shown, sizeof shown, "%.*s...", (int)lo, text);
  igTextColored(color, "%s", shown);
  Tooltip(text);
}

void ui_status_bar(App *a, float height) {
  (void)height;
  char name[320];
  const char *suffix = a->editor_dirty ? " *" : !a->model_ok && a->load_error[0] ? " (errors)" : "";
  snprintf(name, sizeof name, "%s%s", a->model_name[0] ? a->model_name : "no model", suffix);
  float reserve = a->classic_prefix ? igCalcTextSize("XPP: M ...", NULL, false, -1).x + 20 : 0;
  float width = igGetContentRegionAvail().x - reserve;
  ImVec4_c color = a->model_ok ? (a->dark ? HEX(0x87d49b) : HEX(0x226026)) :
                  a->load_error[0] ? (a->dark ? HEX(0xffaaaa) : HEX(0xa41f1f)) :
                  *igGetStyleColorVec4(ImGuiCol_TextDisabled);
  status_text(name, width * .30f, color);
  igSameLine(0, 16);
  status_text(a->status, igGetContentRegionAvail().x - reserve - 3,
              *igGetStyleColorVec4(ImGuiCol_Text));
  if (a->classic_prefix) {
    igSameLine(0, 16);
    igTextColored(a->dark ? HEX(0x9cc9fa) : HEX(0x1565c0), "XPP: %c ...", a->classic_prefix - 32);
  }
}
