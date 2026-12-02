/* Standard-user package fixture. This adapter exercises the same launcher
 * as the desktop button without embedding the fixture keys in either app. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include "update_handoff.h"

int wmain(int argc, wchar_t **argv) {
  char *args[6] = {0};
  int result = 2;
  if (argc != 7) return result;
  for (int i = 0; i < 6; ++i) {
    int bytes = WideCharToMultiByte(CP_UTF8, 0, argv[i+1], -1, NULL, 0, NULL, NULL);
    if (!bytes || !(args[i] = malloc(bytes)) ||
        !WideCharToMultiByte(CP_UTF8, 0, argv[i+1], -1, args[i], bytes, NULL, NULL)) goto done;
  }
  if (update_install(true, args[0], args[1], args[2], args[3], args[4], args[5])) {
    fputs("an unsaved editor draft was allowed to close\n", stderr);
    goto done;
  }
  if (!update_install(false, args[0], args[1], args[2], args[3], args[4], args[5])) {
    result = 1;
    goto done;
  }
  puts("waiting for application shutdown");
  fflush(stdout);
  result = getchar() == 'Q' ? 0 : 2;
done:
  for (int i = 0; i < 6; ++i) free(args[i]);
  return result;
}
