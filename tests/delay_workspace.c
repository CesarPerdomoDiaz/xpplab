/* Exercise every workspace allocation in the selected numerical kernel on
   an ordinary scalar delay equation, including the Newton work arrays. */
#include <stdio.h>
#include <stdlib.h>

static int allocation, fail_at, outstanding;

static void *tracked_malloc(size_t size) {
  if (++allocation == fail_at) return NULL;
  void *p = malloc(size);
  if (p) ++outstanding;
  return p;
}

static void *tracked_calloc(size_t count, size_t size) {
  if (++allocation == fail_at) return NULL;
  void *p = calloc(count, size);
  if (p) ++outstanding;
  return p;
}

static void tracked_free(void *p) {
  if (p) --outstanding;
  free(p);
}

#define xpplab_delay_spectrum fixture_delay_spectrum
#define malloc tracked_malloc
#define calloc tracked_calloc
#define free tracked_free
#include "../engine/xppaut/del_spec.c"
#undef free
#undef calloc
#undef malloc
#undef xpplab_delay_spectrum

int main(void) {
  const double matrices[] = {0, -.7}, lags[] = {1};
  double ev[4];
  int polished[2], positive, total;
  int found = fixture_delay_spectrum(matrices, lags, 1, 1, 2, ev, &positive, polished, 18);
  if (found != 2 || outstanding != 0) return 1;
  total = allocation;
  for (fail_at = 1; fail_at <= total; ++fail_at) {
    allocation = 0;
    ev[0] = 123;
    polished[0] = positive = -7;
    found = fixture_delay_spectrum(matrices, lags, 1, 1, 2, ev, &positive, polished, 18);
    if (found != -1 || outstanding != 0 || ev[0] != 123 || polished[0] != -7 || positive != -7)
      return 1;
  }
  printf("Recovered all %d workspace allocation failures\n", total);
  return 0;
}
