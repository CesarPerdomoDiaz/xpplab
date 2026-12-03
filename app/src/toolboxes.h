#ifndef XPPS_TOOLBOXES_H
#define XPPS_TOOLBOXES_H
#include "app.h"

void toolbox_controls(App *a);
void toolbox_command(App *a, char *rest);
void toolbox_poll(App *a);
void toolbox_stop(void);
#endif
