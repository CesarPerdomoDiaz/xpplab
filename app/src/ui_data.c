/* The data browser: the last run as a table (XPPAUT's Data Viewer). */
#include <math.h>

#include "ui.h"

void ui_run_diagnostics(App *a) {
  ImVec2_c viewport = igGetMainViewport()->WorkSize;
  float font = igGetFontSize();
  igSetNextWindowSize(V2(fminf(32 * font, 0.9f * viewport.x),
                         fminf(23 * font, 0.85f * viewport.y)), ImGuiCond_FirstUseEver);
  if (igBegin(WIN_DIAGNOSTICS, &a->show_diagnostics, 0)) {
    char report[2048];
    app_run_report(&a->traj, report, sizeof report);
    igTextWrapped("%s", report);
  }
  igEnd();
}

void ui_data(App *a) {
  int j;
  ImGuiTableFlags tf = ImGuiTableFlags_RowBg | ImGuiTableFlags_ScrollY |
                       ImGuiTableFlags_ScrollX | ImGuiTableFlags_BordersInnerV |
                       ImGuiTableFlags_Resizable;
  if (!igBegin(WIN_DATA, &a->show_data, 0)) {
    igEnd();
    return;
  }
  if (!a->have_traj) {
    igTextDisabled("Run the model to see its data here.");
    igEnd();
    return;
  }
  igText("%d rows x %d columns", a->traj.nrows, a->traj.ncols);
  igSameLine(0, -1);
  if (Button("Export CSV or MAT...")) ui_dialog_export_csv(a);
  if (Button("Run diagnostics")) app_command(a, "show diagnostics");
  igPushFont(g_fonts.mono, 0.0f);
  if (a->traj.ncols && igBeginTable("data", a->traj.ncols, tf, V2(0, 0), 0)) {
    ImGuiListClipper *clip = ImGuiListClipper_ImGuiListClipper();
    igTableSetupScrollFreeze(1, 1);
    for (j = 0; j < a->traj.ncols; j++)
      igTableSetupColumn(a->traj.names[j], ImGuiTableColumnFlags_WidthFixed, 96, 0);
    igTableHeadersRow();
    ImGuiListClipper_Begin(clip, a->traj.nrows, -1.0f);
    while (ImGuiListClipper_Step(clip)) {
      int i;
      for (i = clip->DisplayStart; i < clip->DisplayEnd; i++) {
        igTableNextRow(0, 0);
        for (j = 0; j < a->traj.ncols; j++) {
          igTableSetColumnIndex(j);
          igText("%.8g", a->traj.cols[j][i]);
        }
      }
    }
    ImGuiListClipper_destroy(clip);
    igEndTable();
  }
  igPopFont();
  igEnd();
}
