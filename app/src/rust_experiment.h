#ifndef XPPS_RUST_EXPERIMENT_H
#define XPPS_RUST_EXPERIMENT_H
#include "app.h"
void rust_experiment_command(App *a, char *rest);
void rust_experiment_draw(App *a);
void rust_experiment_poll(App *a, bool wait);
void rust_experiment_stop(void);
#endif
