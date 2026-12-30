/* Run with the latest or a previous ABI's actual shared engine library. */
#include "xpp_instance.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv) {
  char error[512] = {0};
  if (argc != 3) return 1;
  int version = atoi(argv[2]);
  xpp_instance *instance = xpp_instance_open(argv[1], error, sizeof error);
  if (!instance) {
    fprintf(stderr, "%s\n", error);
    return 1;
  }
  xpp_engine_api *api = &instance->api;
  const double matrix[] = {2, 1, 0, 3};
  double re[2], im[2];
  int ok = api->xppe_api_version() == version &&
           (api->xppe_lyapunov_spectrum != NULL) == (version >= 29) &&
           (api->xppe_delay_roots != NULL) == (version >= 30) &&
           (api->xppe_auto_termination != NULL) == (version >= 31) &&
           (api->xppe_auto_point_termination != NULL) == (version >= 32) &&
           (api->xppe_auto_point_stability != NULL) == (version >= 32) &&
           (api->xppe_equilibrium_check != NULL) == (version >= 33) &&
           (api->xppe_checked_equilibrium_sweep != NULL) == (version >= 34) &&
           (api->xppe_auto_point_restart != NULL) == (version >= 35) &&
           (api->xppe_get_option != NULL) == (version >= 36) &&
           (api->xppe_set_option != NULL) == (version >= 36) &&
           (api->xppe_auto_seed != NULL) == (version >= 37) &&
           (api->xppe_shoot_starts != NULL) == (version >= 38) &&
           api->xppe_eigenvalues(2, matrix, re, im) == XPPE_OK &&
           fabs(re[0]+re[1]-5) < 1e-10 && fabs(im[0])+fabs(im[1]) < 1e-10;
  xpp_instance_close(instance);
  if (ok) printf("Loaded native engine ABI %d\n", version);
  return ok ? 0 : 1;
}
