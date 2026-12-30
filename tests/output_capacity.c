/* Exercise MAXSTOR through the API and a saved model preset. With
   sanitizers, read the complete previous run after a shrink and a grow. */
#include <stdio.h>
#include "xppe.h"

static int check_run(int expected) {
  double time[129], state[129];
  if (xppe_rows() != expected || xppe_column(-1, time, expected) != expected ||
      xppe_column(0, state, expected) != expected) return 0;
  for (int i = 0; i < expected; ++i)
    if (time[i] != i / 32. || state[i] != time[i]) return 0;
  return 1;
}

#define REQUIRE(test) do { if (!(test)) { \
    fprintf(stderr, "line %d, %s failed (%s)\n", __LINE__, #test, xppe_error()); \
    return 1; \
  } } while (0)

int main(int argc, char **argv) {
  double size;
  if (argc != 2) return 2;
  REQUIRE(xppe_load(argv[1], 0, NULL) == XPPE_OK);
  REQUIRE(xppe_get("MAXSTOR", &size) == XPPE_OK && size == 1);
  REQUIRE(xppe_run() == XPPE_OK && check_run(33));
  REQUIRE(xppe_set_number("MAXSTOR", 4) == XPPE_OK);
  REQUIRE(xppe_set_number("MAXSTOR", 16) == XPPE_OK);
  REQUIRE(check_run(33));
  REQUIRE(xppe_set_number("MAXSTOR", 0) == XPPE_ERR_RANGE);
  REQUIRE(xppe_set_number("MAXSTOR", 6.25) == XPPE_ERR_RANGE);
  REQUIRE(xppe_apply_set("invalid") == XPPE_ERR_RANGE);
  REQUIRE(xppe_get("MAXSTOR", &size) == XPPE_OK && size == 16);
  REQUIRE(check_run(33));
  REQUIRE(xppe_apply_set("longer") == XPPE_OK);
  REQUIRE(xppe_get("MAXSTOR", &size) == XPPE_OK && size == 256);
  REQUIRE(check_run(33));
  REQUIRE(xppe_run() == XPPE_OK && check_run(129));
  return 0;
}
