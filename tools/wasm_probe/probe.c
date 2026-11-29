#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "xppe.h"

static int write_u32(FILE *out, uint32_t value) {
  unsigned char bytes[4];
  for (int shift = 0; shift < 4; ++shift)
    bytes[shift] = (unsigned char)(value >> (8 * shift));
  return fwrite(bytes, 1, sizeof bytes, out) == sizeof bytes;
}

int run_fixture(const char *model, const char *output) {
  if (xppe_load(model, 0, NULL) != XPPE_OK || xppe_run() != XPPE_OK) {
    fprintf(stderr, "%s\n%s\n", xppe_error(), xppe_log());
    return 1;
  }
  int rows = xppe_rows();
  int columns = xppe_count(XPPE_COLUMNS);
  if (rows <= 0 || columns <= 0 || sizeof(float) != 4) return 1;

  double *data = malloc(sizeof(*data) * (size_t)rows);
  if (!data) return 1;
  FILE *out = fopen(output, "wb");
  if (!out) {
    free(data);
    return 1;
  }

  /* XPPAUT stores single-precision values. Write a little-endian
     shape header and the exact stored bytes, column by column. */
  int ok = write_u32(out, (uint32_t)rows) && write_u32(out, (uint32_t)columns);
  for (int col = 0; ok && col < columns; ++col) {
    ok = xppe_column(col, data, rows) == rows;
    for (int row = 0; ok && row < rows; ++row) {
      float value = (float)data[row];
      uint32_t bits;
      memcpy(&bits, &value, sizeof bits);
      ok = write_u32(out, bits);
    }
  }
  free(data);
  if (fclose(out) != 0) ok = 0;
  return ok ? 0 : 1;
}

#ifndef __EMSCRIPTEN__
int main(int argc, char **argv) {
  if (argc != 3) {
    fprintf(stderr, "usage: %s MODEL.ode OUTPUT.bin\n", argv[0]);
    return 2;
  }
  return run_fixture(argv[1], argv[2]);
}
#endif
