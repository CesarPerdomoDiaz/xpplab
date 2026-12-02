#ifndef XPPLAB_UPDATE_CHECK_H
#define XPPLAB_UPDATE_CHECK_H

#include "app.h"

void update_check_startup(App *app);
bool update_check_available(void);
void update_check_panel(App *app);
void update_check_poll(void);
void update_check_cancel(void);

#endif
