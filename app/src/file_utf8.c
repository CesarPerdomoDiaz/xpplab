/* See file_utf8.h. */
#include "file_utf8.h"

#include "xpp_atomic_file.h"

FILE *app_fopen_utf8(const char *path, const char *mode) {
  return xpp_fopen_utf8(path, mode);
}

bool app_regular_target_utf8(const char *path) {
  return xpp_regular_target_utf8(path);
}

/* A buffered short write may be reported only at close. */
bool app_finish_write(FILE *out, const char *text, size_t length) {
  bool ok = fwrite(text, 1, length, out) == length && !ferror(out);
  return fclose(out) == 0 && ok;
}

FILE *app_stage_utf8(const char *path) {
  return xpp_stage_utf8(path, false);
}

bool app_replace_utf8(const char *stage, const char *path) {
  return xpp_replace_utf8(stage, path);
}

/* Resolve the directory even if the new file does not exist yet. */
bool app_destination_utf8(const char *path, char *out, size_t capacity) {
  if (!path || !*path) return false;
#ifdef _WIN32
  wchar_t src[2048], absolute[2048];
  if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, src, 2048)) return false;
  DWORD n = GetFullPathNameW(src, 2048, absolute, NULL);
  return n > 0 && n < 2048 &&
         WideCharToMultiByte(CP_UTF8, 0, absolute, -1, out, (int)capacity, NULL, NULL) > 0;
#else
  const char *name = strrchr(path, '/');
  char *dir = name ? strndup(path, name == path ? 1 : (size_t)(name - path)) : strdup(".");
  if (!dir) return false;
  char *base = realpath(dir, NULL);
  free(dir);
  if (!base) return false;
  int n = snprintf(out, capacity, "%s%s%s", base, strcmp(base, "/") ? "/" : "",
                   name ? name + 1 : path);
  free(base);
  return n > 0 && (size_t)n < capacity;
#endif
}
