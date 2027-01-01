/* Run snapshots belong to the stored samples, never to the live controls. */
#ifndef XPPLAB_PROJECT_H
#define XPPLAB_PROJECT_H

#include "app.h"

size_t project_input_bytes(const App *a);
double *project_capture(App *a);
bool project_command(App *a, const char *action, const char *arg);
void project_cancel(App *a);
void project_poll(App *a);

#endif
