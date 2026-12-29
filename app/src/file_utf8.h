/* Files by their UTF-8 names, also on Windows, where fopen() reads the
   ANSI code page. Use this for every name that comes from the user. */
#ifndef FILE_UTF8_H
#define FILE_UTF8_H

#include <stdio.h>
#include <stdbool.h>

FILE *app_fopen_utf8(const char *path, const char *mode);

/* Validate existing destinations before any staging. Repeat the check
   on replacement because another process can change the entry. */
bool app_regular_target_utf8(const char *path);
bool app_finish_write(FILE *out, const char *text, size_t length);
FILE *app_stage_utf8(const char *path);
bool app_replace_utf8(const char *stage, const char *path);
bool app_destination_utf8(const char *path, char *out, size_t capacity);

#endif
