/* The main window: dock layout, keyboard shortcuts, theme, file dialogs. */
#include <math.h>
#include <stdio.h>
#include <string.h>

#include <SDL3/SDL.h>

#include "export.h"
#include "ui.h"
#include "study.h"
#include "project.h"
#include "sbml_import.h"

UiFonts g_fonts;

void PushHeading(void) {
  igPushFont(g_fonts.ui, igGetStyle()->FontSizeBase * 1.2f);
}

void PushTitle(void) {
  igPushFont(g_fonts.ui, igGetStyle()->FontSizeBase * 1.55f);
}

/* ---- Helpers ------------------------------------------------------------ */

bool Button(const char *label) { return igButton(label, V2(0, 0)); }

bool ButtonW(const char *label, float width) {
  return igButton(label, V2(width, 0));
}

void Tooltip(const char *text) {
  if (igIsItemHovered(ImGuiHoveredFlags_DelayShort) && igBeginTooltip()) {
    igPushTextWrapPos(igGetFontSize() * 30.0f);
    igTextUnformatted(text, NULL);
    igPopTextWrapPos();
    igEndTooltip();
  }
}

void HelpMarker(const char *text) {
  igSameLine(0, -1);
  igTextDisabled("(?)");
  Tooltip(text);
}

/* The reference page of the control under the mouse, for F1: set while the
   windows are drawn, read by the next frame's shortcuts. */
static char doc_now[64], doc_last[64];

void DocHover(const char *command) {
  if (igIsItemHovered(ImGuiHoveredFlags_AllowWhenDisabled))
    snprintf(doc_now, sizeof doc_now, "%s", command);
}

float DocWidth(void) { return igGetFrameHeight() + igGetStyle()->ItemSpacing.x; }

void DocButton(App *a, const char *command) {
  char id[96], tip[256];
  float q = igGetFrameHeight(), room;
  igSameLine(0, -1);
  room = igGetContentRegionAvail().x;
  if (room > q) igSetCursorPosX(igGetCursorPosX() + room - q);
  snprintf(id, sizeof id, "?##doc %s", command);
  if (ButtonW(id, q)) {
    char cmd[80];
    snprintf(cmd, sizeof cmd, "doc %s", command);
    app_command(a, cmd);
  }
  DocHover(command);
  snprintf(tip, sizeof tip, "Open the reference page: what this does, worked "
                            "examples, each setting, and what to do when it "
                            "fails (doc %s).", command);
  Tooltip(tip);
}

void TextWrapped(const char *text) {
  igPushTextWrapPos(0.0f);
  igTextUnformatted(text, NULL);
  igPopTextWrapPos();
}

ImPlotSpec_c Spec(ImVec4_c color, float weight) {
  ImPlotSpec_c s;
  memset(&s, 0, sizeof s);
  s.LineColor = color;
  s.LineWeight = weight;
  s.FillColor = V4(0, 0, 0, -1);
  s.FillAlpha = 1.0f;
  s.Marker = ImPlotMarker_None;
  s.MarkerSize = 4;
  s.MarkerLineColor = V4(0, 0, 0, -1);
  s.MarkerFillColor = V4(0, 0, 0, -1);
  s.Size = 4;
  s.Offset = 0;
  s.Stride = IMPLOT_AUTO;
  s.Flags = 0;
  return s;
}

ImPlotSpec_c SpecMarker(ImVec4_c color, int marker, float size) {
  ImPlotSpec_c s = Spec(color, 1.5f);
  s.Marker = marker;
  s.MarkerSize = size;
  s.MarkerLineColor = color;
  s.MarkerFillColor = color;
  return s;
}

bool InputDouble(const char *label, double *v, const char *fmt) {
  return igInputDouble(label, v, 0, 0, fmt ? fmt : "%.6g",
                       ImGuiInputTextFlags_EnterReturnsTrue);
}

bool Combo(const char *label, int *current, char (*items)[APP_NAME_LEN],
           int count) {
  bool changed = false;
  int i;
  const char *preview =
      (*current >= 0 && *current < count) ? items[*current] : "(none)";
  if (igBeginCombo(label, preview, 0)) {
    for (i = 0; i < count; i++) {
      bool sel = i == *current;
      if (igSelectable_Bool(items[i], sel, 0, V2(0, 0))) {
        *current = i;
        changed = true;
      }
    }
    igEndCombo();
  }
  return changed;
}

/* ---- Theme ------------------------------------------------------------------ */

void ui_apply_theme(App *a) {
  ImGuiStyle *s = igGetStyle();
  if (a->dark) {
    igStyleColorsDark(s);
    s->Colors[ImGuiCol_WindowBg] = HEX(0x1e1f22);
    s->Colors[ImGuiCol_ChildBg] = HEX(0x1e1f22);
    s->Colors[ImGuiCol_TitleBgActive] = HEX(0x2b2d30);
    s->Colors[ImGuiCol_Tab] = HEX(0x2b2d30);
  } else {
    igStyleColorsLight(s);
    s->Colors[ImGuiCol_WindowBg] = HEX(0xf7f7f8);
    s->Colors[ImGuiCol_TitleBgActive] = HEX(0xdfe6f0);
    s->Colors[ImGuiCol_TitleBg] = HEX(0xeef1f5);
    s->Colors[ImGuiCol_MenuBarBg] = HEX(0xeef1f5);
  }
  s->WindowRounding = 4;
  s->FrameRounding = 4;
  s->GrabRounding = 4;
  s->TabRounding = 4;
  s->PopupRounding = 4;
  s->ScrollbarRounding = 6;
  s->FramePadding = V2(7, 4);
  s->ItemSpacing = V2(8, 6);
  s->WindowPadding = V2(10, 8);
  s->WindowBorderSize = 1;
  s->FrameBorderSize = a->dark ? 0 : 1;
  if (a->dark)
    ImPlot_StyleColorsDark(NULL);
  else
    ImPlot_StyleColorsLight(NULL);
}

/* ---- File dialogs ------------------------------------------------------------- */

enum { DLG_NONE, DLG_OPEN, DLG_SAVE_AS, DLG_EXPORT, DLG_PNG, DLG_SVG, DLG_ANI,
       DLG_SCRIPT, DLG_DATA, DLG_AUTO_SAVE, DLG_AUTO_OPEN, DLG_IC_READ, DLG_IC_WRITE,
       DLG_NULLCLINES, DLG_KINE_GIF, DLG_KINE_PNG, DLG_PYTHON, DLG_SYNC_MODEL,
       DLG_SBML, DLG_POINT_CELL, DLG_SBML_SAVE, DLG_POINT_CELL_SAVE, DLG_ANALYSIS_TABLE,
       DLG_STUDY, DLG_STUDY_COMPARE, DLG_STUDY_EXPORT, DLG_AUTO_EVIDENCE, DLG_RANGE_EVIDENCE, DLG_RANGE,
       DLG_PROJECT_SAVE, DLG_PROJECT_INSPECT };
static SDL_Mutex *dlg_lock;
static int dlg_kind;
static char dlg_result[1024];
static char dlg_import_source[1024];
static unsigned project_save_serial;
static bool dlg_ready;
static int dlg_figure; /* the figure a PNG/SVG export is for */

static void SDLCALL dialog_done(void *userdata, const char *const *files,
                                int filter) {
  (void)filter;
  SDL_LockMutex(dlg_lock);
  if (files && files[0]) {
    snprintf(dlg_result, sizeof dlg_result, "%s", files[0]);
    dlg_kind = (int)(intptr_t)userdata;
    dlg_ready = true;
  }
  SDL_UnlockMutex(dlg_lock);
}

static const SDL_DialogFileFilter ode_filters[] = {
    {"XPPAUT models (*.ode)", "ode"}, {"All files", "*"}};
static const SDL_DialogFileFilter csv_filters[] = {
    {"CSV files (*.csv)", "csv"}, {"MATLAB files (*.mat)", "mat"}, {"All files", "*"}};
static const SDL_DialogFileFilter sbml_filters[] = {
    {"SBML models (*.sbml, *.xml)", "sbml;xml"}, {"All files", "*"}};

void ui_dialog_open(App *a) {
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  SDL_ShowOpenFileDialog(dialog_done, (void *)(intptr_t)DLG_OPEN,
                         (SDL_Window *)a->window, ode_filters, 2,
                         a->examples_dir, false);
}

void ui_dialog_import_model(App *a, bool point_cell) {
  static const SDL_DialogFileFilter cell_filters[] = {
      {"NeuroML point cells (*.nml, *.xml)", "nml;xml"}, {"All files", "*"}};
  if (a->editor_dirty) {
    app_status(a, "Save or revert the current draft before importing.");
    return;
  }
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  SDL_ShowOpenFileDialog(dialog_done, (void *)(intptr_t)(point_cell ? DLG_POINT_CELL : DLG_SBML),
                         a->window, point_cell ? cell_filters : sbml_filters, 2, NULL, false);
}

void ui_dialog_sync_model(App *a) {
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  SDL_ShowOpenFileDialog(dialog_done, (void *)(intptr_t)DLG_SYNC_MODEL,
                         (SDL_Window *)a->window, ode_filters, 2, NULL, false);
}

static const SDL_DialogFileFilter ani_filters[] = {
    {"XPPAUT animations (*.ani)", "ani"}, {"All files", "*"}};

void ui_dialog_open_ani(App *a) {
  char dir[1024];
  const char *slash;
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  /* Start in the model's folder, where its animations usually are. */
  slash = strrchr(a->model_path, '/');
  if (!slash || strrchr(a->model_path, '\\') > slash)
    slash = strrchr(a->model_path, '\\');
  snprintf(dir, sizeof dir, "%.*s", slash ? (int)(slash - a->model_path) : 0,
           a->model_path);
  SDL_ShowOpenFileDialog(dialog_done, (void *)(intptr_t)DLG_ANI,
                         (SDL_Window *)a->window, ani_filters, 2,
                         dir[0] ? dir : NULL, false);
}

void ui_dialog_save_as(App *a) {
  char copy[1024];
  const char *start = a->model_path[0] ? a->model_path : NULL;
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  /* For an example, start where Save would put its copy, not in the app. */
  if (start && app_is_example(a, start) &&
      app_example_copy_path(a, copy, sizeof copy))
    start = copy;
  SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)DLG_SAVE_AS,
                         (SDL_Window *)a->window, ode_filters, 2, start);
}

void ui_dialog_export_csv(App *a) {
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)DLG_EXPORT,
                         (SDL_Window *)a->window, csv_filters, 3, NULL);
}

void ui_dialog_study(App *a, bool save, bool compare) {
  static const SDL_DialogFileFilter grids[] = {{"Grid or basin study", "json"}, {"All files", "*"}};
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  if (save)
    SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)DLG_STUDY_EXPORT,
                           (SDL_Window *)a->window, csv_filters, 3, NULL);
  else
    SDL_ShowOpenFileDialog(dialog_done, (void *)(intptr_t)(compare ? DLG_STUDY_COMPARE : DLG_STUDY),
                           (SDL_Window *)a->window, grids, 2, NULL, false);
}

void ui_dialog_project(App *a, bool save) {
  static const SDL_DialogFileFilter filter[] = {{"XPP Lab run project", "xpplab"}};
  if (save) project_save_serial = a->run_serial;
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  if (save)
    SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)DLG_PROJECT_SAVE,
                           (SDL_Window *)a->window, filter, 1, NULL);
  else
    SDL_ShowOpenFileDialog(dialog_done, (void *)(intptr_t)DLG_PROJECT_INSPECT,
                           (SDL_Window *)a->window, filter, 1, NULL, false);
}

void ui_dialog_range(App *a, bool checks) {
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)(checks ? DLG_RANGE_EVIDENCE : DLG_RANGE),
                         (SDL_Window *)a->window, csv_filters, 3, NULL);
}

void ui_dialog_analysis_table(App *a) {
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)DLG_ANALYSIS_TABLE,
                         (SDL_Window *)a->window, csv_filters, 3, NULL);
}

static const SDL_DialogFileFilter py_filters[] = {
    {"Python scripts (*.py)", "py"}, {"All files", "*"}};

void ui_dialog_save_script(App *a) {
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)DLG_SCRIPT,
                         (SDL_Window *)a->window, py_filters, 2, NULL);
}

static const SDL_DialogFileFilter auto_filters[] = {
    {"AUTO diagrams (*.auto)", "auto"}, {"All files", "*"}};

void ui_dialog_auto_file(App *a, bool save) {
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  if (save)
    SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)DLG_AUTO_SAVE,
                           (SDL_Window *)a->window, auto_filters, 2, NULL);
  else
    SDL_ShowOpenFileDialog(dialog_done, (void *)(intptr_t)DLG_AUTO_OPEN,
                           (SDL_Window *)a->window, auto_filters, 2, NULL, false);
}

static const SDL_DialogFileFilter gif_filters[] = {
    {"Animated GIF (*.gif)", "gif"}, {"All files", "*"}};
static const SDL_DialogFileFilter png_base_filters[] = {
    {"PNG images (*.png)", "png"}, {"All files", "*"}};

void ui_dialog_kinescope(App *a, bool gif) {
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)(gif ? DLG_KINE_GIF : DLG_KINE_PNG),
                         (SDL_Window *)a->window, gif ? gif_filters : png_base_filters, 2,
                         NULL);
}

static const SDL_DialogFileFilter ic_filters[] = {
    {"Initial values (*.dat, *.txt)", "dat;txt"}, {"All files", "*"}};

void ui_dialog_ics(App *a, bool save) {
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  if (save)
    SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)DLG_IC_WRITE,
                           (SDL_Window *)a->window, ic_filters, 2, NULL);
  else
    SDL_ShowOpenFileDialog(dialog_done, (void *)(intptr_t)DLG_IC_READ,
                           (SDL_Window *)a->window, ic_filters, 2, NULL, false);
}

#ifdef _WIN32
static const SDL_DialogFileFilter python_filters[] = {
    {"Python (python.exe)", "exe"}, {"All files", "*"}};
#else
static const SDL_DialogFileFilter python_filters[] = {{"All files", "*"}};
#endif

void ui_dialog_python(App *a) {
  if (!dlg_lock) dlg_lock = SDL_CreateMutex();
  SDL_ShowOpenFileDialog(dialog_done, (void *)(intptr_t)DLG_PYTHON, (SDL_Window *)a->window,
                         python_filters, SDL_arraysize(python_filters), NULL, false);
}

/* With a dot and an extension, or the one given. */
static void with_extension(const char *path, const char *ext, char *out, size_t len) {
  size_t n = strlen(path), e = strlen(ext);
  snprintf(out, len, "%s%s", path,
           (n < e || SDL_strcasecmp(path + n - e, ext) != 0) ? ext : "");
}

/* A data file keeps .csv or .mat; any other name gets .csv added. */
static void with_data_extension(const char *path, char *out, size_t len) {
  size_t n = strlen(path);
  bool known = n > 4 && (!SDL_strcasecmp(path + n - 4, ".csv") ||
                         !SDL_strcasecmp(path + n - 4, ".mat"));
  snprintf(out, len, "%s%s", path, known ? "" : ".csv");
}

void ui_dialog_poll(App *a) {
  char path[1024];
  int kind;
  if (!dlg_lock) return;
  SDL_LockMutex(dlg_lock);
  kind = dlg_ready ? dlg_kind : DLG_NONE;
  snprintf(path, sizeof path, "%s", dlg_result);
  dlg_ready = false;
  SDL_UnlockMutex(dlg_lock);
  if (kind == DLG_OPEN) app_open(a, path);
  if (kind == DLG_STUDY) study_open(a, path, false);
  if (kind == DLG_STUDY_COMPARE) study_compare(a, path, false);
  if (kind == DLG_STUDY_EXPORT) study_export(a, path);
  if (kind == DLG_PROJECT_INSPECT) project_command(a, "inspect", path);
  if (kind == DLG_PROJECT_SAVE) {
    char project[1536];
    if (project_save_serial != a->run_serial) {
      app_status(a, "The run changed while choosing a name. Save the new run again.");
      return;
    }
    with_extension(path, ".xpplab", project, sizeof project);
    project_command(a, "save", project);
  }
  if (kind == DLG_SBML || kind == DLG_POINT_CELL) {
    snprintf(dlg_import_source, sizeof dlg_import_source, "%s", path);
    int save_kind = kind == DLG_POINT_CELL ? DLG_POINT_CELL_SAVE : DLG_SBML_SAVE;
    SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)save_kind,
                           a->window, ode_filters, 1, NULL);
  }
  if (kind == DLG_SBML_SAVE || kind == DLG_POINT_CELL_SAVE) {
    char target[1100];
    with_extension(path, ".ode", target, sizeof target);
    model_import_start(a, dlg_import_source, target, kind == DLG_POINT_CELL_SAVE);
  }
  if (kind == DLG_SYNC_MODEL)
    snprintf(a->an.sync_path, sizeof a->an.sync_path, "%s", path);
  if (kind == DLG_ANI && app_ani_load(a, path)) a->show_ani = true;
  if (kind == DLG_SAVE_AS) {
    char p[1100];
    size_t n = strlen(path);
    snprintf(p, sizeof p, "%s%s", path,
             (n < 4 || SDL_strcasecmp(path + n - 4, ".ode") != 0) ? ".ode" : "");
    app_save_editor(a, p);
  }
  if (kind == DLG_EXPORT) app_export_csv(a, path);
  if (kind == DLG_SCRIPT) {
    char p[1100];
    with_extension(path, ".py", p, sizeof p);
    echo_save(a, p);
  }
  if (kind == DLG_AUTO_SAVE) {
    char p[1100];
    with_extension(path, ".auto", p, sizeof p);
    app_auto_save(a, p);
  }
  if (kind == DLG_AUTO_OPEN) app_auto_load(a, path);
  if (kind == DLG_PYTHON) {
    char cmd[1100];
    snprintf(cmd, sizeof cmd, "python use %s", path);
    app_command(a, cmd);
  }
  if (kind == DLG_IC_READ) app_ic_read(a, path);
  if (kind == DLG_KINE_GIF) {
    char p[1100];
    with_extension(path, ".gif", p, sizeof p);
    app_kine_save_gif(a, p, a->ks.ms);
  }
  if (kind == DLG_KINE_PNG) { /* the name without .png: NAME_001.png, ... */
    char p[1100];
    size_t n;
    snprintf(p, sizeof p, "%s", path);
    n = strlen(p);
    if (n > 4 && SDL_strcasecmp(p + n - 4, ".png") == 0) p[n - 4] = '\0';
    app_kine_save_frames(a, p);
  }
  if (kind == DLG_IC_WRITE) {
    /* .dat unless the name has an extension of its own */
    const char *base = strrchr(path, '/'), *b2 = strrchr(path, '\\');
    char p[1100];
    if (b2 > base) base = b2;
    snprintf(p, sizeof p, "%s%s", path, strchr(base ? base : path, '.') ? "" : ".dat");
    app_ic_write(a, p);
  }
  if (kind == DLG_NULLCLINES) {
    char p[1100];
    with_data_extension(path, p, sizeof p);
    app_export_nullclines_csv(a, p);
  }
  if (kind == DLG_ANALYSIS_TABLE) {
    char p[1100];
    with_data_extension(path, p, sizeof p);
    app_export_analysis_csv(a, p);
  }
  if (kind == DLG_RANGE_EVIDENCE || kind == DLG_RANGE) {
    char p[1100];
    with_data_extension(path, p, sizeof p);
    if (kind == DLG_RANGE_EVIDENCE) app_export_range_evidence(a, p);
    else app_export_range_csv(a, p);
  }
  if (kind == DLG_AUTO_EVIDENCE) {
    char p[1100];
    with_extension(path, ".csv", p, sizeof p);
    app_export_auto_csv(a, p, true);
  }
  if (kind == DLG_DATA) {
    char p[1100];
    with_data_extension(path, p, sizeof p);
    if (dlg_figure == FIG_AUTO || dlg_figure == FIG_AUTO2)
      app_export_auto_csv(a, p, false);
    else
      app_export_csv(a, p);
  }
  if (kind == DLG_PNG || kind == DLG_SVG) {
    char p[1100];
    bool ok = true;
    with_extension(path, kind == DLG_PNG ? ".png" : ".svg", p, sizeof p);
    if (kind == DLG_PNG)
      export_png((FigureKind)dlg_figure, p);
    else
      ok = export_svg(a, (FigureKind)dlg_figure, p);
    if (ok) echo_figure(a, dlg_figure, p);
  }
}

static const SDL_DialogFileFilter png_filters[] = {{"PNG images (*.png)", "png"}};
static const SDL_DialogFileFilter svg_filters[] = {{"SVG vector figures (*.svg)", "svg"}};

void ui_export_button(App *a, int figure) {
  bool diagram = figure == FIG_AUTO || figure == FIG_AUTO2;
  if (Button("Export...")) igOpenPopup_Str("export", 0);
  Tooltip("Save this figure: a PNG image exactly as shown, or an SVG vector "
          "figure for papers and posters. Or save its numbers as CSV or a MATLAB .mat file.");
  if (igBeginPopup("export", 0)) {
    int kind = DLG_NONE;
    if (igMenuItem_Bool("PNG image (as shown)...", NULL, false, true)) kind = DLG_PNG;
    if (igMenuItem_Bool("SVG vector figure...", NULL, false, true)) kind = DLG_SVG;
    if (igMenuItem_Bool("Add to the Figure window", NULL, false, true)) {
      app_fig_from_plot(a, figure);
      snprintf(a->focus, sizeof a->focus, "figure");
    }
    if (igIsItemHovered(0))
      igSetTooltip("A figure for a paper from this plot: labels with mathtext, "
                   "line styles, several panels, PDF, SVG, EPS or PNG at any size.");
    if (igMenuItem_Bool(diagram ? "Diagram points as CSV or MAT..." : "Run as CSV or MAT...", NULL,
                        false, diagram ? a->au.count > 0 : a->have_traj))
      kind = DLG_DATA;
    if (diagram && igMenuItem_Bool("Diagram with stability and stops (CSV)...", NULL, false,
                                    a->au.count > 0))
      kind = DLG_AUTO_EVIDENCE;
    if (figure == FIG_PHASE &&
        igMenuItem_Bool("Nullclines as CSV or MAT...", NULL, false,
                        a->pp.nullclines || a->pp.nfrozen > 0))
      kind = DLG_NULLCLINES;
    if (kind != DLG_NONE) {
      if (!dlg_lock) dlg_lock = SDL_CreateMutex();
      dlg_figure = figure;
      SDL_ShowSaveFileDialog(dialog_done, (void *)(intptr_t)kind,
                             (SDL_Window *)a->window,
                             kind == DLG_PNG   ? png_filters
                             : kind == DLG_SVG ? svg_filters
                                               : csv_filters,
                             kind == DLG_PNG || kind == DLG_SVG || kind == DLG_AUTO_EVIDENCE ? 1 : 2, NULL);
    }
    igEndPopup();
  }
}

void ui_plot_rect(float *plot) {
  ImVec2_c p = ImPlot_GetPlotPos(), size = ImPlot_GetPlotSize();
  plot[0] = p.x;
  plot[1] = p.y;
  plot[2] = p.x + size.x;
  plot[3] = p.y + size.y;
}

void ui_figure_limits(int figure) {
  ImPlotRect_c lim = ImPlot_GetPlotLimits(ImAxis_X1, ImAxis_Y1);
  ui_plot_rect(g_figures[figure].plot);
  g_figures[figure].xmin = lim.X.Min;
  g_figures[figure].xmax = lim.X.Max;
  g_figures[figure].ymin = lim.Y.Min;
  g_figures[figure].ymax = lim.Y.Max;
}

void ui_visible_rect(const float *plot, float *visible) {
  ImDrawList *draw = igGetWindowDrawList();
  ImVec2_c min = ImDrawList_GetClipRectMin(draw), max = ImDrawList_GetClipRectMax(draw);
  visible[0] = fmaxf(plot[0], min.x);
  visible[1] = fmaxf(plot[1], min.y);
  visible[2] = fminf(plot[2], max.x);
  visible[3] = fminf(plot[3], max.y);
}

void ui_figure_rect(int figure) {
  ImVec2_c lo = igGetItemRectMin(), hi = igGetItemRectMax();
  ui_visible_rect(g_figures[figure].plot, g_figures[figure].visible);
  g_figures[figure].x0 = lo.x;
  g_figures[figure].y0 = lo.y;
  g_figures[figure].x1 = hi.x;
  g_figures[figure].y1 = hi.y;
  g_figures[figure].valid = true;
  g_figures[figure].frame = igGetFrameCount();
}

bool figure_on_screen(FigureKind kind) {
  return kind >= 0 && kind < FIG_COUNT && g_figures[kind].valid &&
         g_figures[kind].frame == igGetFrameCount();
}

/* ---- Plots that follow their data --------------------------------------------- */

/* Changes whenever another model is loaded: a view zoomed on the last
   model's data means nothing for the new one. */
static unsigned model_serial(App *a) {
  static char seen[sizeof a->model_path];
  static unsigned serial;
  if (strcmp(seen, a->model_path) != 0) {
    memcpy(seen, a->model_path, sizeof seen);
    serial++;
  }
  return serial;
}

bool ui_view_follow(App *a, PlotView *v, const char *x, const char *y) {
  ImGuiIO *io = igGetIO_Nil();
  /* ImPlot ignores the mouse while Ctrl alone is held. */
  bool ctrl = io->KeyMods == ImGuiMod_Ctrl;
  const char *label[2] = {x ? x : "", y ? y : ""};
  PlotInput in;
  int b;
  /* What the plot shows: FNV-1a of the labels, and the model. */
  in.shows = 2166136261u;
  for (b = 0; b < 2; b++) {
    const char *c;
    for (c = label[b]; *c; c++) in.shows = (in.shows ^ (unsigned char)*c) * 16777619u;
    in.shows = (in.shows ^ '\n') * 16777619u;
  }
  in.shows = (in.shows ^ model_serial(a)) * 16777619u;
  in.frame = igGetFrameCount();
  in.wheel = !ctrl && io->MouseWheel != 0;
  for (b = 0; b < 2; b++) {
    in.clicked[b] = igIsMouseClicked_Bool(b, false);
    in.down[b] = igIsMouseDown_Nil(b);
    in.dragging[b] = !ctrl && igIsMouseDragging(b, -1.0f);
  }
  in.double_click = igIsMouseDoubleClicked_Nil(ImGuiMouseButton_Left);
  return plot_view_update(v, &in);
}

void ui_view_end(PlotView *v, bool hint) {
  v->over = ImPlot_IsPlotHovered() || ImPlot_IsAxisHovered(ImAxis_X1) ||
            ImPlot_IsAxisHovered(ImAxis_Y1);
  v->over_frame = igGetFrameCount();
  if (hint && v->zoomed) {
    ImVec2_c p = ImPlot_GetPlotPos();
    ImPlot_PushPlotClipRect(0);
    ImDrawList_AddText_Vec2(ImPlot_GetPlotDrawList(), V2(p.x + 6, p.y + 4),
                            igGetColorU32_Col(ImGuiCol_TextDisabled, 1.0f),
                            "Zoomed: double-click to see all.", NULL);
    ImPlot_PopPlotClipRect();
  }
}

void ui_view_hint(const PlotView *v, const char *otherwise) {
  if (!v->zoomed && !otherwise) return;
  const char *hint = v->zoomed ? "Zoomed: double-click or Fit to see all." : otherwise;
  float space = igGetContentRegionAvail().x + igGetCursorScreenPos().x -
                igGetItemRectMax().x - igGetStyle()->ItemSpacing.x;
  if (space >= igCalcTextSize(hint, NULL, false, -1).x) {
    igSameLine(0, -1);
    igTextDisabled("%s", hint);
  } else if (space >= igGetFontSize()) {
    igSameLine(0, -1);
    igTextDisabled("(?)");
    Tooltip(hint);
  }
}

/* ---- Keyboard ------------------------------------------------------------------- */

static void shortcuts(App *a) {
  if (ui_shortcut(ImGuiMod_Ctrl | ImGuiKey_O)) ui_dialog_open(a);
  if (ui_shortcut(ImGuiMod_Ctrl | ImGuiKey_S)) {
    if (a->model_path[0])
      app_apply_editor(a);
    else
      ui_dialog_save_as(a);
  }
  if (ui_shortcut(ImGuiMod_Ctrl | ImGuiKey_N)) app_new_model(a);
  if (ui_shortcut(ImGuiMod_Ctrl | ImGuiKey_Q)) a->quit = true;
  if (ui_run_shortcut()) app_run_selected(a);
  if (ui_shortcut(ImGuiKey_F1)) {
    if (doc_last[0]) {
      /* over a control that has a reference page: open it */
      char cmd[80];
      snprintf(cmd, sizeof cmd, "doc %s", doc_last);
      app_command(a, cmd);
    } else {
      a->show_help = true;
      igSetWindowFocus_Str(WIN_HELP);
    }
  }
  if (ui_shortcut(ImGuiMod_Ctrl | ImGuiKey_Enter)) app_apply_editor(a);
  if (ui_shortcut(ImGuiMod_Ctrl | ImGuiMod_Shift | ImGuiKey_P)) {
    if (a->pal.open)
      a->pal.open = false;
    else
      palette_open(a);
  }
  ui_classic_keys(a);
}

/* ---- Layout ------------------------------------------------------------------------ */

static void default_layout(App *a, ImGuiID dock, ImVec2_c size) {
  ImGuiID left, rest, left_top, left_bottom, right, center, bottom, beside;
  igDockBuilderRemoveNode(dock);
  igDockBuilderAddNode(dock, ImGuiDockNodeFlags_DockSpace);
  igDockBuilderSetNodeSize(dock, size);
  /* Aim for about 19 text heights per sidebar. A collapsed column
     still has every panel, as tabs. Rebuild only on first launch or
     explicit reset so changing the font never loses a custom layout. */
  const float em = igGetFontSize();
  bool beside_plots = a->layout == 1;
  bool wide = size.x >= 86 * em;
  bool tall = size.y >= 30 * em;
  if (wide || (!beside_plots && size.x >= 60 * em)) {
    igDockBuilderSplitNode(dock, ImGuiDir_Left, wide ? .22f : 19 * em / size.x, &left, &rest);
    if (tall)
      igDockBuilderSplitNode(left, ImGuiDir_Up, .38f, &left_top, &left_bottom);
    else
      left_top = left_bottom = left;
  } else {
    rest = dock;
    left_top = left_bottom = 0;
  }
  if (wide && a->show_help)
    igDockBuilderSplitNode(rest, ImGuiDir_Right, .27f, &right, &center);
  else {
    center = rest;
    right = 0;
  }
  if (tall)
    igDockBuilderSplitNode(center, ImGuiDir_Down, .27f, &bottom, &center);
  else
    bottom = 0;
  beside = center;
  if (beside_plots)
    igDockBuilderSplitNode(center, ImGuiDir_Right, 0.5f, &beside, &center);
  if (!bottom) bottom = center;
  if (!right) right = center;
  igDockBuilderDockWindow(WIN_BROWSER, left_top ? left_top : center);
  igDockBuilderDockWindow(WIN_WORKSPACE, left_bottom ? left_bottom : center);
  igDockBuilderDockWindow(WIN_TIME, beside);
  igDockBuilderDockWindow(WIN_STUDY, center);
  igDockBuilderDockWindow(WIN_RANGE, center);
  igDockBuilderDockWindow(WIN_PHASE, center);
  igDockBuilderDockWindow(WIN_AUTO, center);
  igDockBuilderDockWindow(WIN_ARRAY, center);
  igDockBuilderDockWindow(WIN_ANALYSIS, center);
  igDockBuilderDockWindow(WIN_VIEW3D, center);
  igDockBuilderDockWindow(WIN_ANI, center);
  igDockBuilderDockWindow(WIN_FIGURE, center);
  igDockBuilderDockWindow(WIN_EDITOR, center);
  igDockBuilderDockWindow(WIN_CONSOLE, bottom);
  igDockBuilderDockWindow(WIN_DATA, bottom);
  igDockBuilderDockWindow(WIN_KINE, bottom);
  igDockBuilderDockWindow(WIN_HELP, right);
  igDockBuilderFinish(dock);
}

/* Use the same names for the compact panel switcher and "show".
   A newly opened tab needs a frame to join its dock node before focus. */
void ui_panels(App *a, bool menu) {
  const struct {
    const char *key, *win;
    bool *shown;
  } map[] = {
      {"time", WIN_TIME, &a->show_time}, {"phase", WIN_PHASE, &a->show_phase},
      {"auto", WIN_AUTO, &a->show_auto}, {"editor", WIN_EDITOR, &a->show_editor},
      {"data", WIN_DATA, &a->show_data}, {"help", WIN_HELP, &a->show_help},
      {"console", WIN_CONSOLE, &a->show_console}, {"workspace", WIN_WORKSPACE, &a->show_workspace},
      {"models", WIN_BROWSER, &a->show_browser}, {"array", WIN_ARRAY, &a->show_array},
      {"analysis", WIN_ANALYSIS, &a->show_analysis}, {"3d", WIN_VIEW3D, &a->show_view3d},
      {"animator", WIN_ANI, &a->show_ani}, {"kinescope", WIN_KINE, &a->show_kine},
      {"figure", WIN_FIGURE, &a->show_figure}, {"diagnostics", WIN_DIAGNOSTICS, &a->show_diagnostics},
      {"study", WIN_STUDY, &a->show_study}, {"range", WIN_RANGE, &a->show_range}};
  for (int i = 0; i < (int)SDL_arraysize(map); ++i) {
    if (menu) {
      if (igMenuItem_Bool(map[i].win, NULL, false, true))
        snprintf(a->focus, sizeof a->focus, "%s", map[i].key);
    } else if (SDL_strncasecmp(a->focus, map[i].key, strlen(a->focus)) == 0) {
      bool was_open = *map[i].shown;
      *map[i].shown = true;
      if (!was_open || igGetFrameCount() < 3) return;
      igSetWindowFocus_Str(map[i].win);
      break;
    }
  }
  if (!menu) a->focus[0] = '\0';
}

void ui_draw(App *a) {
  const ImGuiViewport *vp = igGetMainViewport();
  const ImVec2_c toolbar_pad = V2(8, 6);
  const float status_h = igGetFrameHeight() + 4.0f;
  float toolbar_h, toolbar_width;
  ImGuiID dock;
  ImGuiWindowFlags host =
      ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoResize |
      ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoCollapse |
      ImGuiWindowFlags_NoBringToFrontOnFocus | ImGuiWindowFlags_NoNavFocus |
      ImGuiWindowFlags_NoDocking | ImGuiWindowFlags_NoSavedSettings;

  ui_dialog_poll(a);
  /* The Kinescope: the film's next run, drawn this frame and captured at
     its end; playback. */
  app_kine_frame(a, igGetIO_Nil()->DeltaTime);
  memcpy(doc_last, doc_now, sizeof doc_last);
  doc_now[0] = '\0';
  shortcuts(a);
  ui_menu_bar(a);

  /* Toolbar, dock area and status bar stacked inside the work area. */
  toolbar_width = vp->WorkSize.x - 2 * (toolbar_pad.x + igGetStyle()->WindowBorderSize);
  toolbar_h = ui_toolbar(a, toolbar_width, false) +
              2 * (toolbar_pad.y + igGetStyle()->WindowBorderSize);
  igSetNextWindowPos(vp->WorkPos, ImGuiCond_Always, V2(0, 0));
  igSetNextWindowSize(V2(vp->WorkSize.x, toolbar_h), ImGuiCond_Always);
  igPushStyleVar_Vec2(ImGuiStyleVar_WindowPadding, toolbar_pad);
  if (igBegin("##toolbar", NULL, host | ImGuiWindowFlags_NoScrollbar))
    ui_toolbar(a, toolbar_width, true);
  igEnd();
  igPopStyleVar(1);

  igSetNextWindowPos(V2(vp->WorkPos.x, vp->WorkPos.y + toolbar_h),
                     ImGuiCond_Always, V2(0, 0));
  igSetNextWindowSize(V2(vp->WorkSize.x, vp->WorkSize.y - toolbar_h - status_h),
                      ImGuiCond_Always);
  igPushStyleVar_Vec2(ImGuiStyleVar_WindowPadding, V2(0, 0));
  igBegin("##dockhost", NULL, host | ImGuiWindowFlags_NoBackground);
  igPopStyleVar(1);
  /* The id has the old name, XPP Studio: saved layouts refer to it. */
  dock = igGetID_Str("XPPStudioDock");
  if (a->reset_layout) {
    default_layout(a, dock, V2(vp->WorkSize.x, vp->WorkSize.y - toolbar_h - status_h));
    a->reset_layout = false;
  }
  igDockSpace(dock, V2(0, 0), 0, NULL);
  igEnd();

  igSetNextWindowPos(V2(vp->WorkPos.x, vp->WorkPos.y + vp->WorkSize.y - status_h),
                     ImGuiCond_Always, V2(0, 0));
  igSetNextWindowSize(V2(vp->WorkSize.x, status_h), ImGuiCond_Always);
  igPushStyleVar_Vec2(ImGuiStyleVar_WindowPadding, V2(8, 2));
  if (igBegin("##status", NULL, host | ImGuiWindowFlags_NoScrollbar))
    ui_status_bar(a, status_h);
  igEnd();
  igPopStyleVar(1);

  if (a->show_browser) ui_browser(a);
  if (a->show_workspace) ui_workspace(a);
  if (a->show_editor) ui_editor(a);
  ui_notes_frame(a);
  if (a->show_time) ui_time_plot(a);
  if (a->show_range) {
    ImGuiDockNode *center = igDockBuilderGetCentralNode(dock);
    if (center) igSetNextWindowDockID(center->ID, ImGuiCond_FirstUseEver);
    ui_range(a);
  }
  if (a->show_study) {
    /* Existing layout files predate the study tab. Respect a saved move. */
    ImGuiDockNode *center = igDockBuilderGetCentralNode(dock);
    if (center) igSetNextWindowDockID(center->ID, ImGuiCond_FirstUseEver);
    ui_study(a);
  }
  if (a->show_phase) ui_phase_plot(a);
  if (a->show_eq_details) ui_equilibrium_details(a);
  if (a->show_auto) ui_auto(a);
  if (a->show_console) ui_console(a);
  if (a->show_help) ui_help(a);
  if (a->show_data) ui_data(a);
  if (a->show_diagnostics) ui_run_diagnostics(a);
  if (a->show_array) ui_array_plot(a);
  if (a->show_analysis) ui_analysis(a);
  if (a->show_view3d) ui_view3d(a);
  if (a->show_ani) ui_animator(a);
  if (a->show_kine) ui_kinescope(a);
  if (a->show_figure) ui_figure(a);
  ui_palette(a);
  if (a->show_demo) {
    igShowDemoWindow(&a->show_demo);
    ImPlot_ShowDemoWindow(&a->show_demo);
  }

  if (a->focus[0]) ui_panels(a, false);

  /* Live mode: rerun after parameter edits, at most once per frame. */
  if (a->needs_run) app_run_live(a);
  /* The session's Python: a slider or field is written once let go. */
  echo_frame(a, igIsAnyItemActive() || igIsMouseDown_Nil(ImGuiMouseButton_Left));
}
