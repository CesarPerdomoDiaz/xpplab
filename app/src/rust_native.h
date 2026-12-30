#ifndef XPPS_RUST_NATIVE_H
#define XPPS_RUST_NATIVE_H
#include "app.h"
bool rust_native_busy(void);
bool rust_native_start(const char *path, const char *sha, const char *resource_dir, bool registers, unsigned operation, const char **arguments,
                       char *message, size_t capacity);
bool rust_native_poll(bool wait, Trajectory *out, char *message, size_t capacity, int *code, char **analysis_json);
bool rust_native_edit(const char *path, const char *source, const char **arguments, char **updated,
                      char *message, size_t capacity);
void rust_native_close_editor(void);
bool rust_native_compile_text(const char *source, char *message, size_t capacity);
void rust_native_cancel(void);
void rust_native_stop(void);
#endif
