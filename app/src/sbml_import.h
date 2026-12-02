#ifndef XPPLAB_SBML_IMPORT_H
#define XPPLAB_SBML_IMPORT_H

#include "app.h"

bool sbml_import_start(App *app, const char *source, const char *target);
void sbml_import_poll(App *app);
void sbml_import_stop(void);

#endif
