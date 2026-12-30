/* A read-only archive has no numerical connection to the active model. */
#ifndef XPPS_STUDY_H
#define XPPS_STUDY_H

#include "app.h"

enum { STUDY_MAX = 400, STUDY_PATH = 1024 };
typedef enum {
  MEASURED, UNRESOLVED, FAILED_TRIAL, UNRUN, CONSISTENT, INCOMPLETE_OUTPUT,
  UNSAMPLED, STUDY_PENDING, NO_TARGETS, PAIR_SAME, VALUE_CHANGED,
  LABEL_CHANGED, STATUS_CHANGED, NO_PAIR, OTHER_TARGETS, STUDY_STATES
} CellState;

typedef struct {
  double x, y, value;
  CellState state;
  int label, step, horizon; /* -1 for an unchecked comparison, 0 same, 1 changed */
  char stage[3][144];
} StudyCell;

typedef struct StudyView {
  char path[STUDY_PATH], fingerprint[65], stop[20], reason[1280];
  char x[64], y[64], measure[24], variable[96];
  int width, height, selected, counts[STUDY_STATES];
  double transient, low, high;
  bool basin;
  int stages, targets, changed_step, changed_horizon;
  double dwell;
  struct {
    double x, y, abscissa;
    int count;
  } target[STUDY_MAX];
  StudyCell cell[STUDY_MAX];
  struct StudyView *original; /* reference A, only when this view compares A to B */
  char *csv;
} StudyView;

const char *study_state(CellState state);
bool study_open(App *a, const char *path, bool wait);
void study_poll(App *a);
bool study_compare(App *a, const char *path, bool wait);
void study_back(App *a);
void study_cancel(App *a);
void study_close(App *a);
void study_select(App *a, int row, int column);
void study_export(App *a, const char *path);
void study_controls(App *a);

#endif
