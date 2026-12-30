/* File operations shared by the standalone engine and desktop. Keep the
   target intact on a short write, failed validation or replacement error. */
#ifndef XPP_ATOMIC_FILE_H
#define XPP_ATOMIC_FILE_H
#include <stdbool.h>
#include <stdio.h>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#else
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

static inline FILE *xpp_fopen_utf8(const char *path, const char *mode) {
#ifdef _WIN32
  wchar_t wp[2048], wm[16];
  if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, wp, 2048) <= 0) return NULL;
  if (MultiByteToWideChar(CP_UTF8, 0, mode, -1, wm, 16) <= 0) return NULL;
  return _wfopen(wp, wm);
#else
  return fopen(path, mode);
#endif
}

static inline bool xpp_regular_target_utf8(const char *path) {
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

static inline void xpp_discard_stage(const char *path) {
#ifdef _WIN32
  wchar_t file[2048];
  if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, file, 2048)) _wremove(file);
#else
  unlink(path);
#endif
}

/* For editor bytes use a binary stream. For the AUTO text format also
   allow reading back the written records before committing the file. */
static inline FILE *xpp_stage_utf8(const char *path, bool update) {
#ifdef _WIN32
  return xpp_fopen_utf8(path, update ? "w+x" : "wbx");
#else
  int fd = open(path, (update ? O_RDWR : O_WRONLY) | O_CREAT | O_EXCL, 0600);
  if (fd < 0) return NULL;
  FILE *out = fdopen(fd, update ? "w+" : "wb");
  if (!out) {
    close(fd);
    unlink(path);
  }
  return out;
#endif
}

static inline bool xpp_replace_utf8(const char *stage, const char *path) {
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

#endif
