/* The first saved row is at the top. Cell indices are deliberate. Archives
   can contain decreasing, repeated or nonuniform parameter coordinates. */
#include "study.h"
#include "ui.h"

#include <math.h>
#include <stdio.h>

/* Discrete identities have no numerical order. Use ink as well as color.
   Repeated colors for more than eight targets never replace the actual ID. */
static ImU32 sink_color(int label) {
  static const unsigned colors[] = {
    0x145884, 0x9b4611, 0x006654, 0x713587, 0x8c2949, 0x4c560b, 0x4e3b24, 0x293d66
  };
  return igGetColorU32_Vec4(HEX(colors[(label - 1) % 8]));
}

static void basin_summary(const StudyView *v) {
  igText("Equilibrium basins   %d/3 stages", v->stages);
  igText("%d consistent    %d unresolved (/)", v->counts[CONSISTENT], v->counts[UNRESOLVED]);
  igText("%d failed (X)   %d incomplete (!)", v->counts[FAILED_TRIAL], v->counts[INCOMPLETE_OUTPUT]);
  igText("%d unsampled    %d pending", v->counts[UNSAMPLED], v->counts[STUDY_PENDING]);
  if (!v->targets) {
    TextWrapped("No sink passed the search. No initial state was assigned.");
    return;
  }
  igText("Changed after halving step: %d", v->changed_step);
  igText("Changed with more time: %d", v->changed_horizon);
  igText("Dwell time: %.9g", v->dwell);
  TextWrapped("A number means the same sink matched in three finite runs. "
              "This cannot prove eventual attraction.");
  if (igTreeNode_Str("Candidate sinks")) {
    if (v->targets > 8) TextWrapped("Colors repeat. Use the sink number.");
    for (int j = 0; j < v->targets; ++j) {
      float size = igGetFontSize();
      ImVec2_c at = igGetCursorScreenPos();
      ImDrawList_AddRectFilled(igGetWindowDrawList(), at, V2(at.x + size, at.y + size),
                               sink_color(j + 1), 0, 0);
      igDummy(V2(size, size));
      igSameLine(0, -1);
      igText("%d    %d cells", j + 1, v->target[j].count);
      igText("(%g, %g)", v->target[j].x, v->target[j].y);
      igText("Max real part: %.6g", v->target[j].abscissa);
    }
    igTreePop();
  }
}

static const char *change(int flag) {
  return flag < 0 ? "unchecked" : flag ? "changed" : "same";
}

static void basin_detail(const StudyView *v, const StudyCell *cell) {
  if (cell->label) {
    int j = cell->label - 1;
    igText("Sink %d   (%g, %g)", cell->label, v->target[j].x, v->target[j].y);
  } else {
    igText("Status: %s", study_state(cell->state));
  }
  igText("Step: %s    Horizon: %s", change(cell->step), change(cell->horizon));
  static const char *names[] = {"Baseline", "Half step", "Longer"};
  for (int j = 0; j < v->stages; ++j) {
    char text[190];
    snprintf(text, sizeof text, "%s: %s", names[j], cell->stage[j]);
    TextWrapped(text);
  }
}

static void comparison_summary(const StudyView *v) {
  igText("A %.12s   %s", v->original->fingerprint, v->original->stop);
  igText("B %.12s   %s", v->fingerprint, v->stop);
  igText("Compared: %s", v->variable);
  igText("%d same (=)   %d status changes (S)", v->counts[PAIR_SAME], v->counts[STATUS_CHANGED]);
  if (v->original->basin) {
    igText("%d label changes (L)", v->counts[LABEL_CHANGED]);
    igText("%d incomparable targets (?)", v->counts[OTHER_TARGETS]);
  } else {
    igText("%d value changes (V)", v->counts[VALUE_CHANGED]);
  }
  igText("%d without a pair (blank)", v->counts[NO_PAIR]);
}

static const char *mark(CellState state) {
  switch (state) {
  case PAIR_SAME: return "=";
  case VALUE_CHANGED: return "V";
  case LABEL_CHANGED: return "L";
  case STATUS_CHANGED: return "S";
  case OTHER_TARGETS: return "?";
  case INCOMPLETE_OUTPUT: return "!";
  default: return "";
  }
}

static float fraction(const StudyView *v, int i) {
  double span = v->high - v->low, value = v->cell[i].value;
  /* Avoid overflow when both finite endpoints are large with opposite signs. */
  if (!isfinite(span)) return (float)((.5 * value - .5 * v->low) / (.5 * v->high - .5 * v->low));
  return span > 0 ? (float)((value - v->low) / span) : .5f;
}

static ImU32 shade(const StudyView *v, int i) {
  switch (v->cell[i].state) {
  case PAIR_SAME: return igGetColorU32_Vec4(HEX(0x235c64));
  case STATUS_CHANGED: return igGetColorU32_Vec4(HEX(0x75398a));
  case VALUE_CHANGED:
  case LABEL_CHANGED: return igGetColorU32_Vec4(HEX(0x9b4611));
  case OTHER_TARGETS: return igGetColorU32_Vec4(HEX(0x51596b));
  case NO_PAIR: return igGetColorU32_Col(ImGuiCol_FrameBg, 1);
  case CONSISTENT: return sink_color(v->cell[i].label);
  case INCOMPLETE_OUTPUT: return igGetColorU32_Vec4(HEX(0x754153));
  case NO_TARGETS: return igGetColorU32_Vec4(HEX(0x51596b));
  case UNSAMPLED: return igGetColorU32_Col(ImGuiCol_FrameBg, 1);
  case STUDY_PENDING: return igGetColorU32_Col(ImGuiCol_FrameBgHovered, 1);
  case UNRESOLVED: return igGetColorU32_Vec4(HEX(0x9ca5b0));
  case FAILED_TRIAL: return igGetColorU32_Vec4(HEX(0xb23040));
  case UNRUN: return igGetColorU32_Col(ImGuiCol_FrameBg, 1);
  default: break;
  }
  return ImPlot_SampleColormapU32(fraction(v, i), ImPlotColormap_Viridis);
}

/* Ctrl+arrows work inside this window even when the map has subpixel
   cells. Do not steal keys from text entry or an active slider. */
static void navigate(App *a, StudyView *v) {
  if (igGetIO_Nil()->WantTextInput || igIsAnyItemActive()) return;
  int row = v->selected / v->width, col = v->selected % v->width;
  if (igShortcut_Nil(ImGuiMod_Ctrl | ImGuiKey_LeftArrow, ImGuiInputFlags_Repeat)) col--;
  if (igShortcut_Nil(ImGuiMod_Ctrl | ImGuiKey_RightArrow, ImGuiInputFlags_Repeat)) col++;
  if (igShortcut_Nil(ImGuiMod_Ctrl | ImGuiKey_UpArrow, ImGuiInputFlags_Repeat)) row--;
  if (igShortcut_Nil(ImGuiMod_Ctrl | ImGuiKey_DownArrow, ImGuiInputFlags_Repeat)) row++;
  if (row >= 0 && col >= 0 && row < v->height && col < v->width &&
      row * v->width + col != v->selected)
    study_select(a, row + 1, col + 1);
}

static void map(App *a, StudyView *v) {
  float em = igGetFontSize();
  float w = fmaxf(1, igGetContentRegionAvail().x);
  float detail = (v->basin ? 9 : v->original ? 8 : 6) * igGetTextLineHeightWithSpacing();
  float room = igGetContentRegionAvail().y - detail - igGetFrameHeightWithSpacing();
  float h = fmaxf(5 * em, fminf(fmaxf(10 * em, w * v->height / v->width), room));
  navigate(a, v);
  float dx = w / v->width, dy = h / v->height;
  ImVec2_c origin = igGetCursorScreenPos();
  bool click = igInvisibleButton("##study-cells", V2(w, h), 0);
  ImDrawList *draw = igGetWindowDrawList();
  ImU32 black = igGetColorU32_Vec4(HEX(0x141820)), white = igGetColorU32_Vec4(HEX(0xffffff));
  for (int i = 0; i < v->width * v->height; ++i) {
    float x = origin.x + (i % v->width) * dx;
    float y = origin.y + (i / v->width) * dy;
    float gap = fminf(dx, dy) > 5 ? 1 : 0;
    ImVec2_c lo = V2(x, y), hi = V2(x + dx - gap, y + dy - gap);
    ImDrawList_AddRectFilled(draw, lo, hi, shade(v, i), 0, 0);
    if (v->cell[i].label || *mark(v->cell[i].state) || v->cell[i].state == MEASURED) {
      char symbol[32];
      ImU32 ink = white;
      if (v->cell[i].state == MEASURED) {
        snprintf(symbol, sizeof symbol, "%.5g", v->cell[i].value);
        if (fraction(v, i) > .53f) ink = black;
      } else if (v->cell[i].label)
        snprintf(symbol, sizeof symbol, "%d", v->cell[i].label);
      else
        snprintf(symbol, sizeof symbol, "%s", mark(v->cell[i].state));
      ImVec2_c size = igCalcTextSize(symbol, NULL, false, -1);
      if (size.x + 3 < dx && size.y + 2 < dy)
        ImDrawList_AddText_Vec2(draw, V2(x + (dx-size.x)/2, y + (dy-size.y)/2), ink, symbol, NULL);
    }
    if (v->cell[i].state == UNRESOLVED || v->cell[i].state == FAILED_TRIAL) {
      ImU32 line = v->cell[i].state == FAILED_TRIAL ? white : black;
      ImDrawList_AddLine(draw, V2(lo.x, hi.y), V2(hi.x, lo.y), line, 1.5f, 0);
      if (v->cell[i].state == FAILED_TRIAL)
        ImDrawList_AddLine(draw, lo, hi, line, 1.5f, 0);
    }
  }
  int current = v->selected;
  float x = origin.x + (current % v->width) * dx;
  float y = origin.y + (current / v->width) * dy;
  ImDrawList_AddRect(draw, V2(x, y), V2(x + dx, y + dy), black, 0, 4, 0);
  ImDrawList_AddRect(draw, V2(x, y), V2(x + dx, y + dy), white, 0, 2, 0);
  if (igIsItemHovered(0)) {
    ImVec2_c mouse = igGetMousePos();
    int c = (int)((mouse.x - origin.x) / dx), r = (int)((mouse.y - origin.y) / dy);
    if (r >= 0 && c >= 0 && r < v->height && c < v->width) {
      int i = r * v->width + c;
      char result[96];
      if (v->original)
        snprintf(result, sizeof result, "%s\nA: %.30s\nB: %.30s", study_state(v->cell[i].state),
                 v->cell[i].stage[0], v->cell[i].stage[1]);
      else if (v->cell[i].label)
        snprintf(result, sizeof result, "Consistent with sink %d", v->cell[i].label);
      else if (v->cell[i].state == MEASURED)
        snprintf(result, sizeof result, "%s = %.17g", v->measure, v->cell[i].value);
      else
        snprintf(result, sizeof result, "%s", study_state(v->cell[i].state));
      igSetTooltip("Row %d, column %d\n%s = %.17g\n%s = %.17g\n%s", r + 1, c + 1,
                   v->x, v->cell[i].x, v->y, v->cell[i].y, result);
      if (click) study_select(a, r + 1, c + 1);
    }
  }
}

void study_controls(App *a) {
  if (a->study_reader) {
    TextWrapped("Checking the study archive...");
    if (Button("Cancel reading")) study_cancel(a);
    return;
  }
  if (Button("Open study JSON...")) ui_dialog_study(a, false, false);
  DocButton(a, "study");
  StudyView *v = a->study;
  if (a->study_message[0]) TextWrapped(a->study_message);
  if (!v) {
    TextWrapped("Inspect a parameter grid or equilibrium basin study from Python or MCP. "
                "Opening the file does not run its model or change your current controls.");
    return;
  }
  if (Button("Show study map")) app_command(a, "show study");
  if (v->original) {
    if (Button("Back to study A")) {
      study_back(a);
      return;
    }
  } else {
    if (Button("Compare with another study...")) ui_dialog_study(a, false, true);
    Tooltip("Use an archive with the same axes and quantity. No models are executed.");
  }
  if (Button("Export all cells...")) ui_dialog_study(a, true, false);
  if (igGetContentRegionAvail().x > 14 * igGetFontSize()) igSameLine(0, -1);
  if (Button("Close study")) {
    study_close(a);
    return;
  }
  igSeparator();
  if (igTreeNode_Str("Archive paths")) {
    if (v->original) TextWrapped(v->original->path);
    TextWrapped(v->path);
    igTreePop();
  }
  if (v->original)
    comparison_summary(v);
  else {
    igText("Record %.12s   %s", v->fingerprint, v->stop);
    if (v->basin)
      basin_summary(v);
    else {
      igText("%s (%s)", v->measure, v->variable);
      igText("Transient: %.9g elapsed", v->transient);
      igText("%d measured    %d unresolved (/)", v->counts[MEASURED], v->counts[UNRESOLVED]);
      igText("%d failed (X)   %d unrun (blank)", v->counts[FAILED_TRIAL], v->counts[UNRUN]);
    }
  }
  if (v->reason[0]) TextWrapped(v->reason);
}

static void study_map(App *a, StudyView *v) {
  if (v->original) {
    igTextWrapped("A %.12s    B %.12s    %s", v->original->fingerprint, v->fingerprint, v->variable);
    TextWrapped(v->original->basin ?
                "= same    L changed sink    S changed status    ? different targets    blank no pair" :
                "= same    V changed value    S changed status    blank no pair");
  } else if (v->basin) {
    igText("Equilibrium basins    %.12s    %s", v->fingerprint, v->stop);
    TextWrapped("Number = same sink in three trials    / unresolved    X failed    ! incomplete");
  } else {
    igTextWrapped("%s (%s)    %.12s    %s", v->measure, v->variable, v->fingerprint, v->stop);
    TextWrapped("/ unresolved    X failed    blank unrun");
  }
  igTextWrapped("%s: %d columns    %s: %d rows    Trial order from top left. Click or use Ctrl+arrows.",
                v->x, v->width, v->y, v->height);
  map(a, v);
  if (v->counts[MEASURED]) {
    igText("Low %.7g    High %.7g", v->low, v->high);
    if (v->low < v->high) {
      float width = fmaxf(1, igGetContentRegionAvail().x);
      ImVec2_c at = igGetCursorScreenPos();
      for (int i = 0; i < 64; ++i)
        ImDrawList_AddRectFilled(igGetWindowDrawList(), V2(at.x + width * i / 64, at.y),
            V2(at.x + width * (i + 1) / 64, at.y + igGetFontSize() * .45f),
            ImPlot_SampleColormapU32(i / 63.f, ImPlotColormap_Viridis), 0, 0);
      igDummy(V2(width, igGetFontSize() * .55f));
    }
  }
  int r = v->selected / v->width + 1, c = v->selected % v->width + 1;
  float width = igGetContentRegionAvail().x, em = igGetFontSize();
  bool across = width > 25 * em;
  float size = fmaxf(em * 3, (across ? width / 2 : width) - 5 * em);
  igSetNextItemWidth(size);
  bool changed = igSliderInt("Row", &r, 1, v->height, "%d", ImGuiSliderFlags_AlwaysClamp);
  if (across) igSameLine(width / 2, -1);
  igSetNextItemWidth(size);
  changed |= igSliderInt("Column", &c, 1, v->width, "%d", ImGuiSliderFlags_AlwaysClamp);
  if (changed) study_select(a, r, c);
  int i = v->selected;
  igTextWrapped("%s = %.17g    %s = %.17g", v->x, v->cell[i].x, v->y, v->cell[i].y);
  if (v->original) {
    igTextWrapped("A: %s", v->cell[i].stage[0]);
    igTextWrapped("B: %s", v->cell[i].stage[1]);
    igText("Relation: %s", study_state(v->cell[i].state));
    if (isfinite(v->cell[i].value)) igText("B minus A: %.17g", v->cell[i].value);
  } else if (v->basin)
    basin_detail(v, &v->cell[i]);
  else if (v->cell[i].state == MEASURED)
    igText("Measured: %.17g", v->cell[i].value);
  else
    igText("Status: %s", study_state(v->cell[i].state));
}

void ui_study(App *a) {
  igSetNextWindowSize(V2(38 * igGetFontSize(), 28 * igGetFontSize()), ImGuiCond_FirstUseEver);
  if (igBegin(WIN_STUDY, &a->show_study, 0)) {
    if (a->study_reader) TextWrapped("Checking a new archive. The current view is unchanged.");
    if (a->study)
      study_map(a, a->study);
    else if (!a->study_reader) {
      TextWrapped("Inspect a saved grid or basin without running its model.");
      if (Button("Open study JSON...")) ui_dialog_study(a, false, false);
      DocButton(a, "study");
    }
  }
  igEnd();
}
