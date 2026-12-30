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

/* Root evidence is a snapshot. A parameter edit must not silently change
   the interpretation of a marker on a phase plane. */
void ui_equilibrium_details(App *a) {
  if (!a->neq) {
    a->show_eq_details = false;
    return;
  }
  ImVec2_c viewport = igGetMainViewport()->WorkSize;
  float em = igGetFontSize();
  igSetNextWindowSize(V2(fminf(37 * em, 0.9f * viewport.x),
                         fminf(30 * em, 0.85f * viewport.y)), ImGuiCond_FirstUseEver);
  if (!igBegin("Equilibrium checks", &a->show_eq_details, 0)) {
    igEnd();
    return;
  }
  int number = a->selected_eq + 1;
  if (a->neq > 1) {
    igSetNextItemWidth(fmaxf(2 * em, igGetContentRegionAvail().x - 9 * em));
    if (igSliderInt("Point", &number, 1, a->neq, "%d", ImGuiSliderFlags_AlwaysClamp))
      app_equilibrium_details(a, number - 1);
  }
  const Equilibrium *e = &a->eq[a->selected_eq];
  int flags = e->checked ? (int)e->evidence[XPPE_EQ_FLAGS] : 0;
  const double *v = e->evidence;
  igText("Point %d of %d     %s", number, a->neq, e->kind);
  if (!app_equilibrium_current(a, e))
    TextWrapped("Earlier settings. Solve again to check the current parameters or map.");
  if (!e->checked)
    TextWrapped("Only the original spectrum is available. Engine API 33 adds numerical checks.");
  if (flags & XPPE_EQ_UNSUPPORTED)
    TextWrapped("This check requires a deterministic autonomous model with up to 32 states "
                "and directly evaluable smooth equations. The original spectrum is shown below.");
  if (flags & XPPE_EQ_NUMERIC)
    TextWrapped("A probe failed near this point. Check the domain of every expression.");
  if (flags & XPPE_EQ_CONDITION)
    TextWrapped("The root equations or the spectrum near the stability boundary are ill-conditioned. A small residual can mislead.");
  if (flags & (XPPE_EQ_RESIDUAL | XPPE_EQ_CORRECTION))
    TextWrapped("The residual or correction is too large. Reduce NEWT_TOL and solve again.");
  if (flags & XPPE_EQ_NEUTRAL)
    TextWrapped(e->discrete ? "An eigenvalue is too close to the unit circle."
                            : "An eigenvalue is too close to the imaginary axis.");
  if (flags & XPPE_EQ_DISAGREE)
    TextWrapped("The two spectra disagree about stability. Try a smaller JAC_EPS.");
  if (flags & XPPE_EQ_CLUSTER)
    TextWrapped("Closely spaced eigenvalues leave the spectral type unresolved.");
  if (isfinite(v[XPPE_EQ_MARGIN])) {
    igSeparator();
    igText("Distance to %s     %.7g", e->discrete ? "unit circle" : "imaginary axis", v[XPPE_EQ_MARGIN]);
    igText("Uncertainty band     %.7g", v[XPPE_EQ_BAND]);
    Tooltip("The band uses the observed differences between spectra and a rounding floor. "
            "It is an empirical screen, without a rigorous error bound.");
    if (isfinite(v[XPPE_EQ_STABLE]))
      igText("Stable directions %.0f     Unstable directions %.0f",
             v[XPPE_EQ_STABLE], v[XPPE_EQ_UNSTABLE]);
  }
  if (v[XPPE_EQ_DRIFT] > 0) {
    igSeparator();
    TextWrapped("A nearby root passed a second XPPAUT solve. The original data are unchanged.");
    igText("Original residual %.8g", v[XPPE_EQ_RAW_RESIDUAL]);
    igText("Scaled displacement %.8g", v[XPPE_EQ_DRIFT]);
  }
  if (isfinite(v[XPPE_EQ_RESIDUAL_INF]))
    igText("Checked residual %.8g", v[XPPE_EQ_RESIDUAL_INF]);
  if (isfinite(v[XPPE_EQ_SCALED_CORRECTION]))
    igText("Scaled correction %.8g", v[XPPE_EQ_SCALED_CORRECTION]);
  if (isfinite(v[XPPE_EQ_RCOND]))
    igText("Reciprocal condition %.8g", v[XPPE_EQ_RCOND]);
  igSeparator();
  for (int j = 0; j < a->nvars; ++j) {
    igTextWrapped("%s = %.12g", a->vars[j], e->x[j]);
    if (v[XPPE_EQ_DRIFT] > 0)
      igTextWrapped("  Checked %s = %.12g", a->vars[j], v[XPPE_EQ_POINT+j]);
  }
  igSeparator();
  TextWrapped("Eigenvalues in matched order");
  for (int j = 0; j < a->nvars; ++j) {
    igTextWrapped("XPPAUT %d    %.10g %+.10gi", j+1, e->re[j], e->im[j]);
    if (e->checked && j < 32 && isfinite(e->checked_re[j]))
      igTextWrapped("Checked %d   %.10g %+.10gi", j+1, e->checked_re[j], e->checked_im[j]);
  }
  if (e->parameters && igTreeNode_Str("Parameters at the solve")) {
    for (int j = 0; j < a->npars; ++j)
      igTextWrapped("%s = %.17g", a->pars[j], e->parameters[j]);
    igTreePop();
  }
  igEnd();
}
