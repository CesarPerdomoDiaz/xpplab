#ifndef XPPLAB_UPDATE_HANDOFF_H
#define XPPLAB_UPDATE_HANDOFF_H

#include <stdbool.h>
#include <stddef.h>

/* The authenticated selection passed here comes from the running helper. */
bool update_install(bool editor_dirty, const char *base_dir, const char *installed, const char *selected,
                    const char *path, const char *notes, const char *fingerprint);
/* Read an outstanding handoff for this registered installation. */
bool update_receipt(const char *base_dir, const char *running, char *expected, size_t capacity);
#endif
