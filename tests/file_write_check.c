/* The editor must observe an error even if the buffer fits in stdio. */
#include "file_utf8.h"
#include <stdio.h>
#include <string.h>

int main(void) {
  const char model[] = "x'=-x\ndone\n";
  const char *path = "file_write_regular.tmp";
  FILE *fp = app_stage_utf8(path);
  if (!fp) {
    fprintf(stderr, "cannot create the exclusive test file\n");
    return 1;
  }
  bool ok = app_finish_write(fp, model, strlen(model));
  if (remove(path) != 0 || !ok) {
    fprintf(stderr, "writing a regular scratch file failed\n");
    return 1;
  }
#ifdef __linux__
  if (app_regular_target_utf8("/dev/full")) {
    fprintf(stderr, "device accepted as an editor destination\n");
    return 1;
  }
  fp = fopen("/dev/full", "wb");
  if (!fp || app_finish_write(fp, model, strlen(model))) {
    fprintf(stderr, "expected a write or flush error on /dev/full\n");
    return 1;
  }
#endif
  return 0;
}
