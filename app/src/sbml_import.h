#ifndef XPPLAB_SBML_IMPORT_H
#define XPPLAB_SBML_IMPORT_H

#include "app.h"

bool model_import_start(App *app, const char *source, const char *target, bool point_cell);
void model_import_poll(App *app);
void model_import_stop(void);

#endif
