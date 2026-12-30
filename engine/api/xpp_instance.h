/*
 * xpp_instance.h - open several independent XPPAUT engines in one program.
 *
 * The engine keeps its model in global variables, so each model needs its
 * own copy of the engine library. xpp_instance_open() copies the library
 * to a private temporary file, loads it and resolves every function of
 * xppe.h into a table:
 *
 *     xpp_instance *e = xpp_instance_open(NULL, err, sizeof err);
 *     e->api.xppe_load("lecar.ode", 0, NULL);
 *     e->api.xppe_run();
 *     xpp_instance_close(e);
 *
 * Closing an instance unloads its copy and frees everything the model used.
 */
#ifndef XPP_INSTANCE_H
#define XPP_INSTANCE_H

#include <stddef.h>

#include "xppe.h"

#ifdef __cplusplus
extern "C" {
#endif

/* X(return type, name, parameter list) for every engine API function. */
#define XPP_ENGINE_FUNCTIONS_28(X)                                            \
  X(int, xppe_api_version, (void))                                            \
  X(const char *, xppe_version, (void))                                       \
  X(int, xppe_load, (const char *, int, const char *const *))                 \
  X(const char *, xppe_log, (void))                                           \
  X(const char *, xppe_error, (void))                                         \
  X(int, xppe_model_parse, (const char *, size_t, XppeModelSource **))         \
  X(void, xppe_model_free, (XppeModelSource *))                                \
  X(const char *, xppe_model_text, (const XppeModelSource *, size_t *))        \
  X(size_t, xppe_model_items, (const XppeModelSource *))                       \
  X(int, xppe_model_item, (const XppeModelSource *, size_t, XppeSourceItem *)) \
  X(int, xppe_model_field, (const XppeModelSource *, size_t, size_t, XppeSourceField *)) \
  X(uint64_t, xppe_model_revision, (const XppeModelSource *))                  \
  X(int, xppe_model_edit_number, (XppeModelSource *, uint64_t, int, const char *, const char *)) \
  X(int, xppe_model_edit_expression, (XppeModelSource *, uint64_t, size_t, const char *)) \
  X(int, xppe_model_insert, (XppeModelSource *, uint64_t, const char *)) \
  X(int, xppe_model_remove, (XppeModelSource *, uint64_t, int, const char *)) \
  X(int, xppe_model_inline_parameter, (XppeModelSource *, uint64_t, const char *)) \
  X(int, xppe_model_rename, (XppeModelSource *, uint64_t, int, const char *, const char *)) \
  X(int, xppe_model_undo, (XppeModelSource *, uint64_t))                        \
  X(int, xppe_model_redo, (XppeModelSource *, uint64_t))                        \
  X(int, xppe_count, (int))                                                   \
  X(const char *, xppe_name, (int, int))                                      \
  X(int, xppe_get, (const char *, double *))                                  \
  X(int, xppe_set, (const char *, const char *))                              \
  X(int, xppe_set_number, (const char *, double))                             \
  X(int, xppe_apply_set, (const char *))                                      \
  X(int, xppe_run, (void))                                                    \
  X(const char *, xppe_run_diagnostics, (XppeRunInfo *))                      \
  X(int, xppe_rows, (void))                                                   \
  X(int, xppe_column, (int, double *, int))                                   \
  X(int, xppe_ic_last, (void))                                                \
  X(int, xppe_ic_shift, (void))                                               \
  X(int, xppe_ic_file, (const char *))                                        \
  X(int, xppe_ic_formula, (const char *, const char *))                       \
  X(int, xppe_ensemble, (int))                                                \
  X(int, xppe_ensemble_column, (int, int, double *, int))                     \
  X(int, xppe_equilibrium, (double *, double *, double *))                    \
  X(int, xppe_rhs, (double, const double *, double *))                        \
  X(int, xppe_columns_at, (double, const double *, double *, int))            \
  X(int, xppe_flag_count, (void))                                             \
  X(const char *, xppe_flag_condition, (int, int *))                          \
  X(int, xppe_halt_flag, (void))                                              \
  X(int, xppe_nullcline,                                                      \
    (int, int, int, double, double, double, double, int, float *, int))       \
  X(int, xppe_manifold_count, (void))                                         \
  X(int, xppe_manifold, (int, int *))                                         \
  X(int, xppe_equilibrium_sweep,                                              \
    (const char *, const double *, int, const double *))                      \
  X(int, xppe_find_equilibria, (int, double, const double *, const double *)) \
  X(int, xppe_found_equilibrium, (int, double *, double *, double *))         \
  X(int, xppe_linearize, (const double *, int, const char *const *, double,  \
                          double *, double *, double *, double *))            \
  X(int, xppe_eigenvalues, (int, const double *, double *, double *))         \
  X(int, xppe_eigenvector, (int, const double *, double, double *))           \
  X(int, xppe_controllability,                                                \
    (int, int, const double *, const double *, double, double *, double *))   \
  X(int, xppe_place_poles, (int, int, const double *, const double *,         \
                            const double *, const double *, double *))        \
  X(int, xppe_closed_loop,                                                    \
    (const char *, int, const char *const *, const double *, int,             \
     const char *const *, const double *, const double *, char *, int))       \
  X(int, xppe_gain_locus,                                                     \
    (int, int, const double *, const double *, const double *, double,        \
     double, int, double *, double *, double *))                              \
  X(int, xppe_parameter_locus,                                                \
    (const char *, double, double, int, const double *))                      \
  X(int, xppe_lqr,                                                            \
    (int, int, const double *, const double *, const double *, const double *,\
     int, double *, double *))                                                \
  X(int, xppe_fourier, (const char *))                                        \
  X(int, xppe_power, (const char *))                                          \
  X(int, xppe_spectrum, (int, const char *, const char *, int, int))          \
  X(int, xppe_histogram, (const char *, int, double, double, const char *))   \
  X(int, xppe_histogram2d,                                                    \
    (const char *, int, double, double, const char *, int, double, double))   \
  X(int, xppe_autocorrelation, (const char *, int, double, double))           \
  X(int, xppe_correlation, (const char *, const char *, int, int))            \
  X(int, xppe_mean, (const char *, double *, double *))                       \
  X(int, xppe_lyapunov, (double *))                                           \
  X(int, xppe_lyapunov_integrate, (double, double *))                         \
  X(int, xppe_adjoint, (int, double))                                         \
  X(int, xppe_hfunction, (int, const char *const *))                          \
  X(int, xppe_asymptotic_phase, (const double *, double, double, double *,    \
                                 double *))                                   \
  X(int, xppe_isochrons, (int, double, int, int, double, double, double *))   \
  X(int, xppe_phase_model, (int, const char *const *))                        \
  X(int, xppe_phase_comparison, (int, const double *, double, double, double, int, const double *, const double *, const double *, const double *)) \
  X(int, xppe_phase_locks, (int, const double *, double, double, double))     \
  X(int, xppe_fit, (const char *, int, int, const char *, const char *,       \
                    const char *, double, double, int))                       \
  X(int, xppe_result_rows, (void))                                            \
  X(int, xppe_result_count, (void))                                           \
  X(const char *, xppe_result_name, (int))                                    \
  X(int, xppe_result_column, (int, double *, int))                            \
  X(int, xppe_bvp_count, (void))                                              \
  X(int, xppe_bvp, (int, double, double))                                     \
  X(int, xppe_ani_load, (const char *))                                       \
  X(int, xppe_ani_window, (double *, double *, double *, double *))           \
  X(int, xppe_ani_frame, (int))                                               \
  X(int, xppe_ani_get, (int, xppe_ani_item *))                                \
  X(int, xppe_ani_segments, (int, double *, int))                             \
  X(int, xppe_ani_frame_current, (void))                                      \
  X(int, xppe_ani_frame_initial, (void))                                      \
  X(int, xppe_ani_nullclines, (int, int, int, const char *, int, double,      \
                               double))                                       \
  X(int, xppe_ani_grab_count, (void))                                         \
  X(int, xppe_ani_grab_point, (int, double *, double *, double *))            \
  X(int, xppe_ani_grab_begin, (double, double, int *))                        \
  X(int, xppe_ani_grab_move, (double, double, double))                        \
  X(int, xppe_ani_grab_end, (int *, int *))                                   \
  X(int, xppe_auto_get, (const char *, double *))                             \
  X(int, xppe_auto_set, (const char *, double))                               \
  X(int, xppe_auto_parameters, (const char *, const char *))                  \
  X(int, xppe_auto_set_workdir, (const char *))                               \
  X(int, xppe_auto_reset, (void))                                             \
  X(int, xppe_auto_run, (const char *))                                       \
  X(int, xppe_auto_run_form, (const char *, const char *))                    \
  X(int, xppe_auto_grab, (int))                                               \
  X(int, xppe_auto_ungrab, (void))                                            \
  X(int, xppe_auto_save, (const char *))                                      \
  X(int, xppe_auto_load, (const char *))                                      \
  X(int, xppe_auto_orbit, (int))                                              \
  X(int, xppe_auto_prepare_cycle, (int, int))                                 \
  X(int, xppe_auto_parameter_count, (void))                                   \
  X(const char *, xppe_auto_parameter_name, (int))                            \
  X(int, xppe_auto_main_slot, (int))                                          \
  X(int, xppe_auto_count, (void))                                             \
  X(int, xppe_auto_point, (int, xppe_auto_point_info *))                      \
  X(int, xppe_auto_point_data, (int, int, double *, int))                     \
  X(int, xppe_write_mat,                                                      \
    (const char *, int, const char *const *, const double *const *, int, int, \
     const char *const *, const double *))
#define XPP_ENGINE_FUNCTIONS_29(X)                                            \
  X(int, xppe_lyapunov_spectrum, (double, double, double, double))
#define XPP_ENGINE_FUNCTIONS_30(X)                                            \
  X(int, xppe_delay_roots, (int, int, const double *, const double *, int,     \
                            int, double *, int *, int *, int *))
#define XPP_ENGINE_FUNCTIONS_31(X)                                            \
  X(const char *, xppe_auto_termination, (void))
#define XPP_ENGINE_FUNCTIONS_32(X)                                            \
  X(const char *, xppe_auto_point_termination, (int))                          \
  X(const char *, xppe_auto_point_stability, (int))
#define XPP_ENGINE_FUNCTIONS_33(X)                                            \
  X(int, xppe_equilibrium_check, (const double *, const double *,              \
      const double *, double *, double *, double *, int))
#define XPP_ENGINE_FUNCTIONS_34(X)                                            \
  X(int, xppe_checked_equilibrium_sweep,                                      \
    (const char *, const double *, int, const double *))
#define XPP_ENGINE_FUNCTIONS_35(X)                                            \
  X(const char *, xppe_auto_point_restart, (int))
#define XPP_ENGINE_FUNCTIONS_36(X)                                            \
  X(int, xppe_get_option, (const char *, double *))                           \
  X(int, xppe_set_option, (const char *, const char *))
#define XPP_ENGINE_FUNCTIONS_37(X)                                            \
  X(int, xppe_auto_seed, (double *, int))
#define XPP_ENGINE_FUNCTIONS_38(X)                                            \
  X(int, xppe_shoot_starts, (double, int, double *, int))
#define XPP_ENGINE_FUNCTIONS(X)                                               \
  XPP_ENGINE_FUNCTIONS_28(X) XPP_ENGINE_FUNCTIONS_29(X)                        \
  XPP_ENGINE_FUNCTIONS_30(X) XPP_ENGINE_FUNCTIONS_31(X)                        \
  XPP_ENGINE_FUNCTIONS_32(X) XPP_ENGINE_FUNCTIONS_33(X)                        \
  XPP_ENGINE_FUNCTIONS_34(X) XPP_ENGINE_FUNCTIONS_35(X)                        \
  XPP_ENGINE_FUNCTIONS_36(X) XPP_ENGINE_FUNCTIONS_37(X)                        \
  XPP_ENGINE_FUNCTIONS_38(X)

typedef struct {
#define XPP_FIELD(ret, name, params) ret(*name) params;
  XPP_ENGINE_FUNCTIONS(XPP_FIELD)
#undef XPP_FIELD
} xpp_engine_api;

typedef struct xpp_instance {
  xpp_engine_api api;
  char workdir[1024]; /* a private scratch directory (AUTO files go here) */
  void *handle_;
  char libcopy_[1024];
} xpp_instance;

/* The file name of the engine library on this platform. */
const char *xpp_instance_library_name(void);

/* Open a new engine from the library at `library_path`. Returns NULL and
   writes a message to err on failure. */
xpp_instance *xpp_instance_open(const char *library_path, char *err,
                                size_t errlen);
void xpp_instance_close(xpp_instance *e);

#ifdef __cplusplus
}
#endif

#endif
