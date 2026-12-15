/* The first saved row is at the top. Cell indices are deliberate. Archives
   can contain decreasing, repeated or nonuniform parameter coordinates. */
#include "study.h"
#include "ui.h"

#include <math.h>
#include <stdio.h>

static ImU32 shade(const StudyView *v, int i) {
  switch (v->cell[i].state) {
  case UNRESOLVED: return igGetColorU32_Vec4(HEX(0x9ca5b0));
  case FAILED_TRIAL: return igGetColorU32_Vec4(HEX(0xb23040));
  case UNRUN: return igGetColorU32_Col(ImGuiCol_FrameBg, 1);
  default: break;
  }
  double span = v->high - v->low;
  double value = v->cell[i].value, t = 0.5;
  if (!isfinite(span)) {
    t = (.5 * value - .5 * v->low) / (.5 * v->high - .5 * v->low);
  } else if (span > 0) {
    t = (value - v->low) / span;
  }
  return ImPlot_SampleColormapU32((float)t, ImPlotColormap_Viridis);
}

static void map(App *a, StudyView *v) {
  float em = igGetFontSize();
  float w = fmaxf(1, igGetContentRegionAvail().x);
  float h = fminf(15 * em, fmaxf(5 * em, w * v->height / v->width));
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
      if (v->cell[i].state == MEASURED)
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
    TextWrapped("Checking the grid archive...");
    if (Button("Cancel reading")) study_close(a);
    return;
  }
  if (Button("Open grid JSON...")) ui_dialog_study(a, false);
  DocButton(a, "study");
  StudyView *v = a->study;
  if (a->study_message[0]) TextWrapped(a->study_message);
  if (!v) {
    TextWrapped("Inspect a two-axis study saved by run_grid in Python or sweep_grid in MCP. "
                "Opening the file does not run its model or change your current controls.");
    return;
  }
  TextWrapped(v->path);
  igText("Record %.12s   %s", v->fingerprint, v->stop);
  igText("%s (%s)", v->measure, v->variable);
  igText("Transient: %.9g elapsed", v->transient);
  igText("%d measured    %d unresolved (/)", v->counts[MEASURED], v->counts[UNRESOLVED]);
  igText("%d failed (X)   %d unrun (blank)", v->counts[FAILED_TRIAL], v->counts[UNRUN]);
  if (v->reason[0]) TextWrapped(v->reason);
  igSeparator();
  igText("Columns: %s     Rows: %s", v->x, v->y);
  TextWrapped("Trial order, starting at top left. Select a cell or use the controls below.");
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
  bool changed = igSliderInt("Row", &r, 1, v->height, "%d", ImGuiSliderFlags_AlwaysClamp);
  changed |= igSliderInt("Column", &c, 1, v->width, "%d", ImGuiSliderFlags_AlwaysClamp);
  if (changed) study_select(a, r, c);
  int i = v->selected;
  igText("%s = %.17g", v->x, v->cell[i].x);
  igText("%s = %.17g", v->y, v->cell[i].y);
  if (v->cell[i].state == MEASURED)
    igText("Measured: %.17g", v->cell[i].value);
  else
    igText("Status: %s", study_state(v->cell[i].state));
  igSeparator();
  if (Button("Export all cells...")) ui_dialog_study(a, true);
  if (igGetContentRegionAvail().x > 14 * igGetFontSize()) igSameLine(0, -1);
  if (Button("Close grid")) study_close(a);
}
