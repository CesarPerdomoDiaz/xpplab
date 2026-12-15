/* A read-only archive has no numerical connection to the active model. */
#ifndef XPPS_STUDY_H
#define XPPS_STUDY_H

#include "app.h"

enum { STUDY_MAX = 400, STUDY_PATH = 1024 };
typedef enum { MEASURED, UNRESOLVED, FAILED_TRIAL, UNRUN, STUDY_STATES } CellState;
typedef struct StudyView {
  char path[STUDY_PATH], fingerprint[65], stop[20], reason[1280];
  char x[64], y[64], measure[24], variable[64];
  int width, height, selected, counts[STUDY_STATES];
  double transient, low, high;
  struct {
    double x, y, value;
    CellState state;
  } cell[STUDY_MAX];
  char *csv;
} StudyView;

const char *study_state(CellState state);
bool study_open(App *a, const char *path, bool wait);
void study_poll(App *a);
void study_close(App *a);
void study_export(App *a, const char *path);
void study_select(App *a, int row, int column);
void study_controls(App *a);

#endif
