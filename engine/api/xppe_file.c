/*
 * Files by their UTF-8 names, for the engine API's own writers. On Windows
 * fopen() reads a name in the ANSI code page, so a path such as
 * C:\Users\José\run.mat would fail or name another file; this opens it as
 * UTF-16 instead. Elsewhere it is fopen().
 */
#include <errno.h>
#include <stdio.h>
#include <string.h>

#include "xpp_atomic_file.h"
#include "xppe_internal.h"

FILE *xppe_fopen_utf8(const char *path, const char *mode) {
  return xpp_fopen_utf8(path, mode);
}

/* Use a file in the same directory, claimed exclusively. No target is
   opened for writing, even when replacing an older diagram. */
FILE *xppe_open_stage(const char *path, char *stage, size_t capacity) {
  if (!path || !*path || !xpp_regular_target_utf8(path)) return NULL;
  const char *name = strrchr(path, '/');
#ifdef _WIN32
  const char *back = strrchr(path, '\\');
  if (back && (!name || name < back)) name = back;
  if (!name && path[1] == ':') name = path + 1;
#endif
  size_t len = name ? (size_t)(name + 1 - path) : 0;
  if (len >= capacity) return NULL;
  memcpy(stage, path, len);
#ifdef _WIN32
  unsigned long id = GetCurrentProcessId();
#else
  unsigned long id = (unsigned long)getpid();
#endif
  for (int i = 0; i < 32; ++i) {
    int n = snprintf(stage + len, capacity - len, ".xpplab-%lu-%d.tmp", id, i);
    if (n <= 0 || (size_t)n >= capacity - len) return NULL;
#ifdef _WIN32
    if (!_stricmp(stage, path)) continue;
#else
    if (!strcmp(stage, path)) continue;
#endif
    FILE *fp = xpp_stage_utf8(stage, true);
    if (fp) return fp;
    if (errno != EEXIST) break;
  }
  return NULL;
}

int xppe_close_stage(FILE *fp, const char *stage, const char *path, int commit) {
  if (ferror(fp) || !commit) commit = 0;
  if (fclose(fp)) commit = 0;
  if (commit && xpp_replace_utf8(stage, path)) return 1;
  xpp_discard_stage(stage);
  return 0;
}

void xppe_ascii_path(char *path, size_t size) {
#ifdef _WIN32
  wchar_t w[1024], s[1024];
  char a[1024];
  const char *p;
  for (p = path; *p && !(*p & 0x80); p++) {
  }
  if (!*p) return;
  if (MultiByteToWideChar(CP_UTF8, 0, path, -1, w, 1024) > 0 &&
      GetShortPathNameW(w, s, 1024) > 0 &&
      WideCharToMultiByte(CP_UTF8, 0, s, -1, a, sizeof a, NULL, NULL) > 0 &&
      strlen(a) < size)
    strcpy(path, a);
#else
  (void)path;
  (void)size;
#endif
}
