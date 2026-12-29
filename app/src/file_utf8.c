/* See file_utf8.h. */
#include "file_utf8.h"

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

FILE *app_fopen_utf8(const char *path, const char *mode) {
#ifdef _WIN32
  wchar_t wp[2048], wm[16];
  if (MultiByteToWideChar(CP_UTF8, 0, path, -1, wp, 2048) <= 0) return NULL;
  if (MultiByteToWideChar(CP_UTF8, 0, mode, -1, wm, 16) <= 0) return NULL;
  return _wfopen(wp, wm);
#else
  return fopen(path, mode);
#endif
}

bool app_regular_target_utf8(const char *path) {
#ifdef _WIN32
  wchar_t file[2048];
  if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, file, 2048)) return false;
  DWORD attrs = GetFileAttributesW(file);
  if (attrs == INVALID_FILE_ATTRIBUTES) return GetLastError() == ERROR_FILE_NOT_FOUND;
  return !(attrs & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DEVICE));
#else
  struct stat st;
  return lstat(path, &st) == 0 ? S_ISREG(st.st_mode) : errno == ENOENT;
#endif
}

/* A buffered short write may be reported only at close. */
bool app_finish_write(FILE *out, const char *text, size_t length) {
  bool ok = fwrite(text, 1, length, out) == length && !ferror(out);
  return fclose(out) == 0 && ok;
}

/* The text goes into an exclusive sibling before compilation. Keep the
   original intact on a short write, failed validation or replacement error. */
FILE *app_stage_utf8(const char *path) {
#ifdef _WIN32
  return app_fopen_utf8(path, "wbx");
#else
  int fd = open(path, O_WRONLY | O_CREAT | O_EXCL, 0600);
  if (fd < 0) return NULL;
  FILE *out = fdopen(fd, "wb");
  if (!out) {
    close(fd);
    unlink(path);
  }
  return out;
#endif
}

bool app_replace_utf8(const char *stage, const char *path) {
#ifdef _WIN32
  wchar_t src[2048], dst[2048];
  if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, stage, -1, src, 2048) ||
      !MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, dst, 2048)) return false;
  DWORD attrs = GetFileAttributesW(dst);
  if (attrs == INVALID_FILE_ATTRIBUTES)
    return GetLastError() == ERROR_FILE_NOT_FOUND &&
           MoveFileExW(src, dst, MOVEFILE_WRITE_THROUGH);
  if (attrs & (FILE_ATTRIBUTE_READONLY | FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT))
    return false;
  /* Retain the target file's access controls. */
  return ReplaceFileW(dst, src, NULL, 0, NULL, NULL) != 0;
#else
  struct stat st;
  if (lstat(path, &st) == 0) {
    if (!S_ISREG(st.st_mode) || !(st.st_mode & 0222) || access(path, W_OK) != 0 ||
        chmod(stage, st.st_mode & 0777) != 0) return false;
  } else if (errno != ENOENT) {
    return false;
  }
  return rename(stage, path) == 0;
#endif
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
