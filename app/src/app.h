/*
 * The application state and the actions the user interface can take.
 *
 * Everything that touches the engine goes through the functions declared
 * here, so the panels (ui_*.c) stay plain views, and every action can also
 * be typed in the command window (commands.c).
 */
#ifndef XPPS_APP_H
#define XPPS_APP_H

#include <stdbool.h>
#include <stddef.h>

#include "fig.h"
#include "xpp_instance.h"

#define APP_MAX_FROZEN 16    /* curves kept on the plots */
#define APP_MAX_EQUILIBRIA 32
#define APP_MAX_RECENT 10
#define APP_NAME_LEN 64

typedef struct {
  int nrows, ncols;
  char (*names)[APP_NAME_LEN];
  double **cols; /* cols[j][i]: column j at output time i */
  double *par;   /* the parameter values the run used (npar of them), or NULL */
  double *inputs; /* options, parameters and initial values before a single run */
  int npar;
  char label[96];
  char *diagnostics;
  int poincare_mode;
  double section_variable, section_sign, section_plane;
  bool history_required;
  bool discrete, volterra;
} Trajectory;

typedef struct {
  double value;
  double lo, hi; /* slider range */
  bool custom;
} ParamUI;

typedef struct SliderRange {
  char model[1024], name[APP_NAME_LEN];
  double lo, hi;
  struct SliderRange *next;
} SliderRange;

typedef struct {
  double *x;     /* one value per state variable */
  double *re, *im, *parameters;
  double evidence[XPPE_EQ_POINT + 32], checked_re[32], checked_im[32];
  int unstable; /* -1 when stability cannot be decided */
  bool discrete, checked;
  char kind[32]; /* "stable node", "saddle", ... */
  /* For saddles: the stable and unstable manifold branches. */
  Trajectory manifold[8];
  int manifold_type[8]; /* +1 unstable, -1 stable */
  int nmanifolds;
} Equilibrium;

/* Nullclines kept on the phase plane (XPPAUT's Nullcline > Freeze). */
typedef struct {
  float *x, *y; /* segments (x1,y1,x2,y2) of the x and y variables' */
  int nx, ny;
  char label[64];
} FrozenNullclines;

#define APP_MAX_FROZEN_NC 400
#define APP_FIELD_GRID 21

typedef struct {
  int xvar, yvar; /* indices of state variables */
  bool nullclines, dirfield, click_to_start, click_keep, show_equilibria;
  bool pick_phase;
  double xlo, xhi, ylo, yhi; /* the window the nullclines were computed for */
  float *ncx, *ncy;          /* segments (x1,y1,x2,y2) */
  int ncx_n, ncy_n;
  bool nc_dirty;
  int nc_grid; /* preview resolution while dragging, full resolution on release */
  bool field_dirty;
  int field_xvar, field_yvar, field_n;
  double field_window[4];
  double field_x[2 * APP_FIELD_GRID * APP_FIELD_GRID];
  double field_y[2 * APP_FIELD_GRID * APP_FIELD_GRID];
  int grid;
  bool set_window; /* apply win_* to the plot on the next frame */
  double win_xlo, win_xhi, win_ylo, win_yhi;
  FrozenNullclines *frozen; /* in this plane; a new plane clears them */
  int nfrozen;
  int show_frozen; /* 0: all of them; k: the k-th alone */
  bool play;       /* step through them one at a time */
  double play_last;
  int fr_par, fr_steps; /* Freeze over a range: the form */
  double fr_from, fr_to;
} PhasePlane;

/* Shared by the two plot windows. Keep indices, never pointers into a run. */
typedef struct {
  bool linked, hold;
  int row;    /* zero-based in the stored trajectory */
  int frozen; /* one-based kept curve, or zero for the current run alone */
  int hover, hover_frame;
} PlotCursor;

/* Static strings owned by the loaded engine. Cache them while the diagram
   is read so rendering does not traverse its linked list at every frame. */
typedef struct {
  const char *stop;
  const char *stability;
  const char *restart; /* a two-parameter problem from API 35, or "" */
  bool two_axes; /* two actual model parameters, not an internal AUTO variable */
  bool can_prepare;
  bool has_floquet;
  int floquet_flags;
  int crossing_first, crossing_label, crossing_pairs; /* first row is one-based, or zero */
  int traversal; /* one-based in the full diagram */
} AutoDiagnostic;

typedef struct {
  double ds, dsmin, dsmax, parmin, parmax, normmin, normmax;
  double epsl, epsu, epss;
  int nmax, npr, ntst, itmx, itnw, ncol, iad, iads, mxbf;
} AutoNumerics;

typedef struct {
  int count;
  xppe_auto_point_info *info;
  AutoDiagnostic *diagnostics;
  double *umax, *umin; /* count x nvars */
  int selected;        /* index into the points, or -1 */
  int yvar;            /* variable on the vertical axis, -1 = norm */
  int main_par, second_par; /* pending computation, independent of the displayed axes */
  int traversals, view_row[2], only[2], focus_plane;
  char cycle_status[272]; /* latest trajectory check, cleared on a new diagram */
  int estimate_row; /* one-based, zero without a current local estimate */
  double estimate[XPPE_DZ_COUNT];
  int crossings, crossing_row, crossing_attempt; /* last successful check or attempted row */
  double crossing[XPPE_HC_POINT + XPPE_HC_MAX_STATES];
  char crossing_error[320];
  AutoNumerics num;
} AutoUI;

/* XPPAUT's Initial conds > Range (the Range tab), and with
   SWEEP_EQUILIBRIA its Sing pts > Range: the equilibrium followed over the
   parameter. */
enum { SWEEP_OVERLAY, SWEEP_MAXMIN, SWEEP_LYAPUNOV, SWEEP_EQUILIBRIA };

typedef struct {
  int par;             /* what is varied: a parameter index, or with   */
  bool over_ic;        /* over_ic, an initial-value (variable) index   */
  double from, to;
  int steps;
  int mode;            /* SWEEP_* */
  bool continue_runs;  /* start each run where the last ended ("Use old
                          ICs" = No) */
  int var;             /* variable measured (max/min mode) */
  double transient;    /* fraction of each run ignored before measuring */
  /* A second value varied with the first (XPPAUT's 2par range): on a grid
     (its Array), or both together along a line (its Crv). */
  bool two, grid;
  int par2;
  bool over_ic2;
  double from2, to2;
  int steps2;          /* grid: values of the second */
  int show;            /* a grid of max/min shows 0 max - min, 1 max, 2 min */
  bool overlay;        /* mode == SWEEP_OVERLAY (kept for the plots) */
  int n;               /* results of the last measuring sweep */
  int n1, n2, result_kind; /* a grid of n2 rows of n1 (kind 2), a line (1),
                              one value (0) */
  double *x, *x2, *ymax, *ymin; /* x2: the second value of each run.
                              Equilibria: the variable, and the number of
                              unstable eigenvalues (NaN: none found) */
  Trajectory eqt;      /* raw equilibrium sweep, followed by any evidence */
  int row;             /* one-based trial selected in Range results */
  /* Settings below belong to the result. The form above can change. */
  int axis[2], result_var;
  bool initial_axis[2];
  double start[2], end[2];
  int visible_frame;
  float plot[4], visible[4];
  int result_mode;     /* the mode the results above come from */
  bool reveal;         /* bring the Range tab forward next frame */
} SweepUI;

#define APP_MAX_FRAMES 200

/* XPPAUT's Kinescope: pictures of a plot as it was shown, played back or
   saved as an animated GIF. */
typedef struct {
  void *frame[APP_MAX_FRAMES]; /* SDL_Surface (RGB24), owned */
  int n, cur;                  /* the frames, and the one shown (from 0) */
  int source;                  /* the figure Capture takes (FigureKind) */
  bool playing, loop;
  int ms;                      /* between frames */
  double acc;
  void *tex;                   /* SDL_Texture of frame tex_frame */
  int tex_frame;
  bool failed;                 /* the last capture could not be made */
  char save_after[1024];       /* a GIF to write, and PNG frames, once */
  char frames_after[1024];     /* the film and the captures are done */
  int save_ms;
  struct {                     /* filming the Range: a run per frame */
    bool on, waiting, outer, two, grid, live, keep;
    int k, n, n1, n2;
    double old, old2, *ics;
  } film;
} Kinescope;

/* Every equilibrium found in a box (XPPAUT's Sing pts > Monte Carlo):
   n of them, nvars values each. */
typedef struct {
  int n, guesses;
  double *x, *re, *im;
  int *unstable;
} FoundEquilibria;

/* The Analysis window: XPPAUT's Numerics > stocHastic and Averaging tools,
   applied to the last run, and the linearisation at a point
   (app_analysis.c). */
enum {
  AN_SPECTRUM,    /* power spectral density, cross spectrum, coherence */
  AN_FOURIER,     /* Fourier series, as cos/sin or amplitude/phase */
  AN_HISTOGRAM,
  AN_HISTOGRAM2D,
  AN_CORRELATION, /* auto- and cross-correlation */
  AN_STATISTICS,  /* mean, standard deviation, Liapunov exponent */
  AN_PRC,         /* one period, adjoint: phase response curves */
  AN_HFUNCTION,   /* weak-coupling interaction function */
  AN_FIT,         /* fit parameters to data */
  AN_ENSEMBLE,    /* mean and variance over many noisy runs */
  AN_LINEARIZE,   /* A, B, eigenvalues, controllability at a point */
  AN_ISOCHRONS,
  AN_PHASE,       /* asymptotic phase of a point on the phase plane */
  AN_PHASE_REDUCTION, /* interaction functions and locked phase differences */
  AN_PHASE_COMPARISON,
  AN_PHASE_LOCKS,
  AN_TOOLBOX,
  AN_LYAPUNOV_SPECTRUM,
  AN_COUNT
};

/* The linear system dx' = A dx + B du at a point (xppe_linearize): what
   Model.linearize() returns in Python. Matrices are row-major. */
typedef struct {
  int n, m;                      /* states, inputs */
  char (*inputs)[APP_NAME_LEN];
  bool at_eq;                    /* at the equilibrium from the initial values */
  bool discrete;                 /* a map: stable inside the unit circle */
  double *x;                     /* the point */
  double *A, *B, *A_err, *B_err; /* n x n and n x m, with error estimates */
  double *re, *im;               /* eigenvalues */
  double *sv;                    /* singular values of [B, AB, ...] */
  int rank;                      /* -1 when it could not be computed */
  double residual;               /* largest |f| (a map: |F(x) - x|) there */
  double worst;                  /* largest error estimate of A and B */
  char rank_error[200];
  double *u0;                    /* the inputs' values at the point */
  /* Pole placement (xppe_place_poles): the poles asked for, in conjugate
     pairs; the gain K (m x n) that gives A - B K those poles; and the
     eigenvalues of A - B K, to show where they landed. */
  double *want_re, *want_im;
  double *K, *cl_re, *cl_im;
  bool have_K;
  bool K_written;                /* the echo has written the line that gives K */
  double *Qw, *Rw;               /* LQR weights: one per state, one per input */
  bool K_lqr;                    /* K came from LQR, not from the poles */
  char K_error[300];
} LinearSystem;

/* A root locus (xppe_gain_locus, xppe_parameter_locus): the eigenvalues of
   A - g B K as the gain g changes, or of the equilibrium as a parameter
   does, one branch per eigenvalue. */
enum { LOCUS_NONE, LOCUS_GAIN, LOCUS_PARAMETER };
typedef struct {
  int kind;
  char name[APP_NAME_LEN]; /* "gain", or the parameter */
  int steps, n, nx;        /* values, branches, variables in x */
  double *values;          /* steps; one block holds all the numbers */
  double *re, *im;         /* branch by branch: re[b * steps + s] */
  double *x;               /* the equilibria, step by step (parameter) */
  char (*pole_names)[APP_NAME_LEN]; /* keep the engine's unambiguous CSV labels */
  bool discrete;
  char crossings[700];     /* where a branch crosses the edge of stability */
  /* the form */
  int mode;                /* 0 the gain K, 1 an input from a state, 2 a parameter */
  int input, state, par;
  double g_lo, g_hi, p_lo, p_hi;
  int g_steps, p_steps;
  bool form_set;
} RootLocusUI;

typedef struct {
  int tool;
  int col, col2;       /* columns analysed (indices into App.cols) */
  int spec_kind;       /* 0 PSD, 1 cross spectrum, 2 coherence */
  int spec_len, spec_window;
  bool polar;          /* Fourier as amplitude and phase */
  int bins, bins2;
  bool auto_range;     /* histogram ranges from the data */
  double lo, hi, lo2, hi2;
  char condition[128]; /* count only where this is nonzero */
  int lags;
  bool use_fft;
  double transient;    /* phase response: time to settle onto the cycle */
  int iso_count;       /* phase levels for isochrons */
  double iso_length;   /* maximum arc length from the cycle */
  double phase_point[2], phase_delta, phase_tmax;
  unsigned phase_run_serial;
  char phase_result[256];
  char (*coupling)[128]; /* one coupling formula per variable */
  char sync_path[1024], sync_lag[APP_NAME_LEN], sync_amp1[APP_NAME_LEN], sync_amp2[APP_NAME_LEN];
  double sync_strength, sync_detuning;
  double lyap_duration, lyap_transient, lyap_interval, lyap_tolerance;
  char fit_file[1024];
  char fit_vars[128], fit_cols[64], fit_pars[256];
  bool log_y;
  int trials;          /* runs of an ensemble */
  int lin_at;          /* linearise at: 0 the equilibrium, 1 the initial values */
  char lin_inputs[512]; /* the inputs: parameters, separated by commas */
  LinearSystem lin;
  RootLocusUI locus;
  int show_col;        /* result column on the vertical axis */
  bool refit;          /* frame the next drawn result */
  /* the last result */
  Trajectory res;
  bool have;
  int res_tool;
  char summary[256];   /* scalar results, shown above the plot */
  double period;
} AnalysisUI;

/* The 3D view: three columns of the run, rotated with the mouse. The
   model's @ zplot=, axes=3d, theta=, phi= and xmin= ... zmax= set it up as
   in XPPAUT. */
typedef struct {
  int x, y, z;          /* columns (indices into App.cols) */
  float theta, phi;     /* view angles in degrees, as XPPAUT's */
  float zoom;
  bool auto_box;        /* the box from the data, else box[] */
  double box[6];        /* xmin xmax ymin ymax zmin zmax */
  int front;            /* bring the view forward this many frames from now */
  float spin;           /* degrees a second about the vertical axis; 0: still */
} View3D;

/* The animator: an XPPAUT .ani file played over the run (XPPAUT's
   Viewer). XPPAUT evaluates the frames; comet trails are kept here. */
#define APP_MAX_COMETS 32
#define APP_COMET_POINTS 512
typedef struct {
  int command, n;
  float x[APP_COMET_POINTS], y[APP_COMET_POINTS];
  unsigned col[APP_COMET_POINTS];
} CometTrail;

typedef struct {
  char path[1024];
  bool loaded;
  int ncommands;
  double xlo, ylo, xhi, yhi;
  int row, last_row;
  bool playing, loop;
  float speed;          /* rows of the run per second */
  double acc;
  CometTrail comet[APP_MAX_COMETS];
  int ncomets;
  /* nullclines (xnull, ynull) of the phase plane's variables; the frozen
     sets the file picks with its "who" are made from a parameter range */
  bool has_null, null_dirty;
  int nc_par, nc_steps;
  double nc_lo, nc_hi;
  /* the Grab mode: on until a drag is done */
  bool grab, dragging;
  double drag_time, drag_x, drag_y; /* the last move sent: when, where */
  /* After a grab that did not run, the window keeps showing the initial
     values until Play, a row change or a run (serial: a->run_serial then). */
  bool show_initial;
  unsigned init_serial;
  int nc_x, nc_y; /* the phase plane's variables the current nullclines are for */
} AniUI;

/* Many runs kept together (app_figure.c): from random initial values in a
   box (Model.run_many), or both ways along an equilibrium's real
   eigenvectors (Model.shoot). The session's Python names them "many". */
typedef struct {
  int n;
  Trajectory *runs;
  int *event;     /* the global flag that stopped each run; 0: none */
  double *lambda; /* shooting: the eigenvalue of each run's direction */
  int *sign;      /* and which way along it */
  bool shoot;
  bool show;      /* on the phase plane and the time series */
  char what[160];
} RunSet;

typedef struct {
  int n, seed;
  bool *use;      /* per variable: drawn in [lo, hi], else its initial value */
  double *lo, *hi;
  int req_col;    /* keep draws where this column (index into cols) lies */
  double req_lo, req_hi; /* in [req_lo, req_hi]; req_col < 0: no condition */
  double eps, shoot_total; /* shooting: the step off the equilibrium, the time */
  int dirs;       /* 0 unstable directions, 1 stable, 2 both */
} ManyUI;

/* What to draw of a bifurcation diagram in a figure (Panel.diagram). */
typedef struct {
  char y[APP_NAME_LEN];  /* a variable, an aux column, period, norm, re1,
                            im1, ..., mu1_re, mu1_im, mu1_abs, ... */
  char x[APP_NAME_LEN];  /* the same; empty: each point's parameter */
  int which;             /* 0 max, 1 min (orbits) */
  int stable, periodic;  /* -1 either, 0 no, 1 yes. stable=2: unknown only */
  int view;              /* 0 manual, 1 or 2 copy the displayed AUTO view */
  bool any_branch;
  int branch;
  int lab1, lab2;        /* between these labels; 0: everywhere */
  char where[APP_NAME_LEN]; /* keep points where this column's ... */
  int where_which;       /* min (1) or max (0) */
  double where_lo, where_hi; /* lies in [where_lo, where_hi]; "": all */
} FigDiagram;

/* The Figure window: one figure for papers (fig.h), and what the session's
   Python knows of it. */
typedef struct {
  Figure fig;
  Figure shadow;   /* the panels' and series' settings the Python has */
  bool echoed;     /* "fig = xs.Figure(...)" is written */
  int panel, series; /* selected */
  bool dirty;      /* the preview is to be drawn again */
  int preview_w, preview_h;
  void *tex;       /* SDL_Texture of the preview */
  char path[1024]; /* the last export */
  char error[256];
} FigUI;

/* Annotations on the plot windows (time, phase, auto, auto2: FigureKind), in
   data coordinates. They belong to the plot, not to a run, so a run leaves
   them alone; a new model clears them. */
#define APP_PLOTS 4
typedef struct {
  FigNote note[APP_PLOTS][FIG_MAX_NOTES];
  int n[APP_PLOTS];
  /* The tool armed from a plot's Annotate menu, used by the next click. */
  int mode;            /* -1 none, else FIG_NOTE_* */
  int plot;            /* the plot (or APP_NOTE_FIGURE) the tool is for */
  bool have_start;     /* an arrow's tail is placed */
  int panel0;          /* the Figure panel it is on */
  double x0, y0;
  char text[FIG_TEXT]; /* what the text tool writes */
  float pt;            /* its size */
  int marker;          /* FIG_MARK_* the marker tool draws */
  float rgb[3];
} NoteUI;
/* Where an annotation goes besides a plot window: the Figure window's
   selected panel. */
#define APP_NOTE_FIGURE APP_PLOTS

/* The session as Python (echo.c): each action that changes the model or
   computes a result, written as the line of Python, with the xpplab
   package, that does the same. */
#define ECHO_NOPTS 21
typedef struct {
  bool console;       /* also show each line in the command window */
  char *text;         /* the lines so far */
  size_t len, cap;
  bool loaded;        /* the lines have loaded the current model */
  int depth;          /* actions in progress; only the outermost is written */
  bool live;          /* a live rerun is in progress */
  bool pending_run;   /* a live rerun not written yet */
  bool dirty;         /* a value changed since the last line */
  bool wrote;         /* the action in progress wrote a line */
  bool nc_written;    /* the nullclines of this view are written */
  bool frozen_list;   /* "frozen = []" is written */
  bool plt;           /* the lines draw figures */
  bool notes;         /* "notes = xs.Annotations()" is written */
  /* What the script's model holds after the lines so far. */
  double *par, *ic, opt[ECHO_NOPTS];
  int npar, nic;
  char table[16];     /* the variable holding the last analysis result */
  int sweep_mode;     /* what the variable 'sweep' holds: SWEEP_*, or -1 */
  int sweep_kind;     /* and how: one value (0), a line (1), a grid (2) */
  char sweep_name[APP_NAME_LEN], sweep_name2[APP_NAME_LEN], sweep_var[APP_NAME_LEN];
  const char *load_line; /* the next model load's line, if not m = xs.load() */
  struct EchoInput *first_input, *last_input;
  bool incomplete; /* a line or an input could not be recorded */
} Echo;

/* The command palette (actions.c, ui_palette.c). */
#define APP_PAL_RECENT 12
typedef struct {
  bool open;
  bool focus;       /* put the cursor in the search box this frame */
  bool enter;       /* act as if Enter were pressed (`palette enter`) */
  char query[128];
  int sel;          /* the highlighted row of the hits */
  char recent[APP_PAL_RECENT][96]; /* keys of the last actions, newest first */
  int nrecent;
} CmdPalette;

typedef struct App {
  /* The archive and its decoder live outside the current model. */
  struct StudyView *study;
  struct StudyReader *study_reader;
  bool reveal_study;
  char study_message[512];
  struct ProjectTask *project_task;
  bool reveal_projects;
  char project_message[4096], project_label[96];

  /* engine */
  char engine_path[1024];
  char base_dir[1024];
  char examples_dir[1024];
  xpp_instance *eng;
  bool model_ok;

  /* the model */
  char model_path[1024];
  char model_name[256];
  char *editor; /* the ODE file text being edited */
  size_t editor_cap;
  xpp_instance *builder_engine;
  XppeModelSource *builder;
  char builder_path[1024];
  bool builder_echo;
  bool rust_builder, rust_workspace_runs;
  bool builder_refused;
  bool editor_has_nul;
  bool editor_dirty;
  char *editor_disk; /* contents at the last successful open/save */
  bool jump_error;
  int visible_error_frame; /* last frame with the entire line marker on screen */
  char load_error[1024];
  int error_line; /* 1-based, or 0 when unknown */

  int nvars, npars, ncols, nsets;
  char (*vars)[APP_NAME_LEN];
  char (*pars)[APP_NAME_LEN];
  char (*cols)[APP_NAME_LEN];
  char (*sets)[APP_NAME_LEN];
  ParamUI *par;
  SliderRange *slider_ranges; /* custom presentation settings, keyed by model and parameter */
  double *ic;
  bool *plot_col;    /* which columns the time plot shows */
  bool time_missing; /* the model's "only" statement leaves out time */

  /* numerics */
  double total, dt, t0, trans, bound, tol, atol;
  int nout, meth;
  int poimap, poivar, poisgn, poistop; /* Poincare section (POIVAR: 0 = t) */
  double poipln;

  /* results */
  Trajectory traj;
  Trajectory frozen[APP_MAX_FROZEN];
  int nfrozen;
  bool have_traj;
  bool live;      /* rerun after every parameter change */
  bool keep_curves;
  bool reveal_ics; /* bring the Initial values tab forward next frame */
  bool needs_run;
  Equilibrium eq[APP_MAX_EQUILIBRIA];
  int neq, selected_eq;
  bool show_eq_details;
  FoundEquilibria found;

  PhasePlane pp;
  PlotCursor plot_cursor;
  AutoUI au;
  SweepUI sw;
  AnalysisUI an;
  View3D v3;
  AniUI ani;
  unsigned run_serial; /* counts the runs, for what depends on the last one */
  unsigned fit_serial; /* the fit command: each plot fits once when it changes */
  int nbcs;          /* the model's boundary conditions (bndry) */
  RunSet many;
  ManyUI mu;
  FigUI fg;
  NoteUI nt;
  Echo echo;
  CmdPalette pal;

  /* console */
  char *log;
  size_t log_len, log_cap, log_written; /* bytes appended, including trimmed or cleared text */
  bool log_scroll;
  char history[32][256];
  int nhistory;

  /* interface */
  bool show_diagnostics;
  bool show_browser, show_workspace, show_editor, show_time, show_phase,
      show_auto, show_console, show_help, show_data, show_demo, show_array,
      show_analysis, show_view3d, show_ani, show_kine, show_figure, show_study, show_range;
  int array_first, array_last; /* columns shown in the array plot */
  bool reset_layout;
  int layout; /* 0: the plots in tabs; 1: the phase plane beside the time series */
  bool dark;
  bool check_updates_at_startup;
  float ui_scale;
  bool classic_keys; /* XPPAUT two-key shortcuts (I G, N N, ...) */
  char classic_prefix;
  char status[256];
  char focus[32]; /* bring this window forward next frame ("time", ...) */
  char help_page[64];
  char help_anchor[64];
  char recent[APP_MAX_RECENT][1024];
  int nrecent;
  bool quit;
  bool ephemeral; /* do not touch saved settings */
  bool batch;     /* xpplab-batch: no window */
  char python[1024]; /* the console's Python, if the user chose one */
  bool py_mode;      /* the command window takes Python */
  bool reveal_python; /* bring the Workspace's Python tab forward */
  void *window;   /* SDL_Window */
  void *renderer; /* SDL_Renderer */
  Kinescope ks;
} App;

extern App *g_app;

/* ephemeral: neither read nor write the saved settings (scripted runs). */
void app_init(App *a, const char *base_dir, bool ephemeral);
void app_shutdown(App *a);

void app_log(App *a, const char *fmt, ...);
void app_status(App *a, const char *fmt, ...);

/* Models */
bool app_open(App *a, const char *path);
/* app_open() without the first run; load_line, if not NULL, is the echo's
   line for the load instead of m = xs.load(...). */
bool app_open_quiet(App *a, const char *path, const char *load_line);
bool app_open_text(App *a, const char *text, const char *name);
/* Where a model derived from the current one is written: next to it as
   STEM_suffix.ode, or in Documents/XPP Lab when it is an example. */
bool app_derived_path(const App *a, const char *suffix, char *out, size_t len);
void app_editor_changed(App *a);
bool app_check_editor(App *a);
void app_echo_draft_check(App *a);
bool app_apply_editor(App *a);  /* save the editor text and reload */
bool app_save_editor(App *a, const char *path);
bool app_copy_draft(App *a, const char *path);
bool app_builder_sync(App *a);
void app_builder_backend(App *a, bool use_rust);
void app_builder_compile_rust(App *a);
bool app_builder_edit(App *a, int kind, const char *name, const char *value);
bool app_builder_insert(App *a, const char *declaration);
bool app_builder_manage(App *a, const char *kind, const char *name, const char *replacement,
                        bool inline_value);
bool app_builder_expression(App *a, size_t line, const char *expression);
bool app_builder_history(App *a, bool redo);
bool app_builder_write(App *a, const char *path);
void app_builder_close(App *a);
/* Whether path is one of the examples that come with the app, which Save
   never overwrites: an edited example goes to a copy in Documents/XPP
   Lab, under the first free name that app_example_copy_path() gives. */
bool app_is_example(const App *a, const char *path);
bool app_example_copy_path(const App *a, char *out, size_t len);
void app_new_model(App *a);
typedef struct {
  const char *name, *label, *example;
} AppModelTemplate;
extern const AppModelTemplate app_model_templates[];
bool app_new_template(App *a, const char *name);
void app_refresh_values(App *a);

/* Values */
bool app_set_param(App *a, int i, double v);
bool app_slider_bounds_valid(double lo, double hi);
bool app_set_slider_range(App *a, int i, double lo, double hi, bool automatic);
bool app_set_ic(App *a, int i, double v);
int app_read_option(App *a, const char *name, double *value);
int app_put_option_number(App *a, const char *name, double value);
bool app_set_solver_option(App *a, const char *name, const char *value, bool qualified);
bool app_set_option(App *a, const char *name, const char *value);
bool app_apply_set(App *a, const char *name);
int app_find_var(App *a, const char *name);
int app_find_par(App *a, const char *name);

/* Computation */
bool app_run(App *a);
void app_run_selected(App *a);
/* A rerun after a change in live mode: written to the session once the
   mouse is let go, not once per frame of a drag. */
bool app_run_live(App *a);
bool app_click_start(App *a, double x, double y); /* phase-plane point */
bool app_continue(App *a, double more_time); /* 0: the current TOTAL */
/* XPPAUT's Initial conds > Last, from the run as shown. */
bool app_ic_last(App *a, bool shift); /* shift: T0 from the run's end too */
bool app_ic_read(App *a, const char *path);  /* Initial conds > File */
bool app_ic_write(App *a, const char *path);
bool app_ic_formula(App *a, const char *target, const char *formula);
void app_freeze(App *a);
bool app_freeze_copy(App *a); /* the freeze command: keep a copy, run stays */
bool app_keep_curve(App *a, const Trajectory *source);
void app_clear_curves(App *a);
bool app_equilibrium(App *a, const double *guess);
void app_clear_equilibria(App *a);
bool app_equilibrium_current(const App *a, const Equilibrium *e);
bool app_equilibrium_details(App *a, int index);
/* Every equilibrium Newton's method finds from `guesses` random points
   (XPPAUT's Sing pts > Monte Carlo), in the phase plane's window and, for
   the other variables, the range of the last run widened by a quarter.
   They replace the equilibria shown. */
bool app_find_equilibria(App *a, int guesses);
bool app_nullclines(App *a, double xlo, double xhi, double ylo, double yhi);
bool app_compute_nullclines(App *a, double xlo, double xhi, double ylo, double yhi, int grid);
void app_phase_overlays(App *a, const double window[4], bool dragging);
/* The phase plane's window as shown, else as the model file sets it. */
bool app_phase_window(App *a, double w[4]);
bool app_freeze_nullclines(App *a); /* Nullcline > Freeze */
bool app_freeze_nullcline_range(App *a, int par, double from, double to, int n);
void app_unfreeze_nullclines(App *a); /* Freeze > Delete all */
bool app_export_nullclines_csv(App *a, const char *path);
/* XPPAUT's Initial conds > Range: run once per value of a parameter, and
   either keep each trajectory or record the max and min of a variable. */
bool app_sweep(App *a);
enum { EQ_RANGE_FAILED, EQ_RANGE_UNRESOLVED, EQ_RANGE_STABLE, EQ_RANGE_UNSTABLE };
int app_range_count(const SweepUI *s);
double app_range_coordinate(const SweepUI *s, int i, int axis);
const char *app_range_axis(const App *a, int axis);
int app_range_stability(const App *a, int i);
const char *app_range_status(const App *a, int i);
bool app_range_inspect(App *a, int row);
/* Kinescope (app_kinescope.c). A capture is taken at the end of the frame,
   once the figure is drawn. */
void app_kine_capture(App *a, int figure);
void app_kine_add(App *a, void *sdl_surface); /* takes the picture over */
void app_kine_clear(App *a);
bool app_kine_save_gif(App *a, const char *path, int ms);
bool app_kine_save_frames(App *a, const char *base); /* base_001.png, ... */
void app_kine_frame(App *a, float dt); /* each frame: the film, playback */
/* Film the Range tab's runs, one per frame, each captured from figure. */
bool app_film_range(App *a, int figure);
void app_film_step(App *a);

/* The engine's current run replaces a->traj (after an analysis changed it). */
void app_fetch_current(App *a);
/* The engine's current run into t (empty first). */
void app_fetch_run(App *a, Trajectory *t);

/* Many runs and shooting (app_figure.c), kept in a->many. */
void app_many_reset(App *a);   /* a model was loaded: the form's defaults */
void app_many_free(App *a);
bool app_many_runs(App *a);    /* from a->mu: sample, then run each */
bool app_shoot(App *a);        /* from the equilibrium near the initial values */
bool app_export_many_csv(App *a, const char *path); /* RunList.to_csv() */
/* The figure (app_figure.c). Each change is written to the session as an
   xpplab.figure call. */
void app_fig_reset(App *a);    /* an empty figure, as at start */
bool app_fig_new(App *a, float width_mm, float height_mm, int rows, int cols);
bool app_fig_grid(App *a, int rows, int cols);
int app_fig_inset(App *a, int parent);
bool app_fig_add_run(App *a, int panel, int xcol, int ycol);
/* event: -1 every run as one series; else the runs that flag stopped */
bool app_fig_add_runs(App *a, int panel, int xcol, int ycol, int event);
bool app_fig_add_diagram(App *a, int panel, const FigDiagram *d);
bool app_fig_add_sweep(App *a, int panel, bool min);
bool app_fig_add_function(App *a, int panel, const char *expr, double lo, double hi, int n);
/* y: "V'" for a right-hand side, or an output column; x: a variable */
bool app_fig_add_curve(App *a, int panel, const char *y, int xvar, double lo, double hi,
                       int n);
bool app_fig_add_equilibria(App *a, int panel, int xvar, int yvar);
void app_fig_remove(App *a, int panel, int k);
/* The plot in a window (FigureKind) as a new panel's series. */
bool app_fig_from_plot(App *a, int figure);
/* Write the settings changed since the last call to the session. */
void app_fig_sync_echo(App *a);
bool app_fig_export(App *a, const char *path);
/* Annotations of the selected panel (the echo is fig[K].text(...), ...). */
bool app_fig_note_add(App *a, int panel, const FigNote *n);
void app_fig_note_clear(App *a, int panel, int k); /* k < 0: all */

/* Annotations (app_notes.c): where is a FigureKind or APP_NOTE_FIGURE.
   Each is written to the session as a call of xpplab.Annotations or of the
   figure's panel. */
void app_note_init(App *a);
/* The Python call ("text(1.0, 2.0, \"hi\")") that makes the annotation. */
void app_note_call(const FigNote *n, char *out, size_t len);
bool app_note_add(App *a, int where, const FigNote *n);
void app_note_clear(App *a, int where, int k); /* k < 0: all */
void app_notes_reset(App *a);                  /* a new model */
/* Fill n with the defaults of kind (the tool's text, size and colour). */
void app_note_defaults(const App *a, int kind, FigNote *n);
/* One click of the armed tool at data (x, y) in plot `where`. */
void app_note_click(App *a, int where, double x, double y);
/* The armed tool is the one for plot `where`: it takes that plot's clicks. */
static inline bool app_note_armed(const App *a, int where) {
  return a->nt.mode >= 0 && a->nt.plot == where;
}
/* A formula in x, at n points (the same grammar as xpplab.figure). */
bool app_eval_expression(const char *expr, const double *x, double *y, int n,
                         char *err, size_t errlen);
/* The diagram's quantity at point i (FigDiagram's names); NaN if none. */
double app_auto_quantity(App *a, int i, const char *name, int which, const double *along);
/* An output column along the diagram: at steady states and min/max over
   orbits at labelled points (Auto.along); lo, hi hold a->au.count values. */
bool app_auto_along(App *a, const char *column, double *lo, double *hi);
void app_free_trajectory(Trajectory *t);
void app_run_report(const Trajectory *t, char *out, size_t size);
void app_snapshot_value(const char *json, const char *key, char *out, size_t size);

/* Analysis (app_analysis.c) */
void app_analysis_reset(App *a); /* a model was loaded: defaults, no result */
void app_analysis_free(App *a);
bool app_analysis_run(App *a);   /* run a->an.tool on the last run */
bool app_phase_comparison(App *a);
bool app_stored_adjoint(App *a);
bool app_asymptotic_phase(App *a, const double point[2], double delta, double tmax);
bool app_isochrons(App *a, int count, double length);
/* The last linearisation as CSV: the columns of Linearization.to_csv(). */
bool app_export_linear_csv(App *a, const char *path);
/* Pole placement on the last linearisation: the gain for the poles in
   a->an.lin.want_re/want_im, and the eigenvalues of A - B K. Quiet (it
   runs while a pole is dragged): a failure goes to lin.K_error. */
bool app_place_poles(App *a);
/* Set the poles asked for from text such as "-2+1i -2-1i -3" and compute
   the gain (the poles command): K = lin.place_poles([...]). */
bool app_place_poles_text(App *a, const char *text);
/* Write the closed loop u = u0 - K (x - x*) as a model (path NULL: next to
   the model, or among the copies for an example), open it with the current
   parameters, initial values and numerical options, and run it:
   m = lin.closed_loop(K, path=...). */
bool app_closed_loop(App *a, const char *path);
/* The LQR gain for the weights lin.Qw (one per state) and lin.Rw (one per
   input): K = lin.lqr(Q=[...], R=[...]).K. The closed loop's poles become
   the poles shown, so the closed loop and the root locus use this K. */
bool app_lqr(App *a);
/* The lqr command: "Q 10 1 R 0.1" sets the weights (one number for all
   alike), then app_lqr(). */
bool app_lqr_text(App *a, const char *text);
/* Root locus over the gain g of u = u0 - g K (x - x*): mode 0 uses the
   gain from pole placement, mode 1 the feedback of one state through one
   input (rl = lin.root_locus(K, gain=(lo, hi), steps=S)). */
bool app_gain_locus(App *a, int mode, int input, int state, double lo, double hi,
                    int steps);
/* Root locus over parameter par, the equilibrium followed from the
   initial values (rl = m.root_locus("P", (lo, hi), steps=S)). */
bool app_parameter_locus(App *a, int par, double lo, double hi, int steps);
/* The last root locus as CSV: the columns of RootLocus.to_csv(); export
   also writes rl.to_csv(...) in the echo. */
bool app_write_locus_csv(App *a, const char *path);
bool app_export_locus_csv(App *a, const char *path);
const char *app_analysis_name(int tool);
/* Boundary-value problem (XPPAUT's Bndryval), the 3D view's setup from the
   model, and the animator. */
/* maxit, tol, eps: XPPAUT's Bndryval settings; 0 keeps each as it is. */
bool app_bvp(App *a, int maxit, double tol, double eps);
void app_view3d_reset(App *a);
bool app_ani_load(App *a, const char *path);
bool app_ani_nullclines(App *a, const char *par, int steps, double lo, double hi);
bool app_ani_grab_press(App *a, double x, double y);
void app_ani_grab_drag(App *a, double x, double y, double dt);
void app_ani_grab_release(App *a);
bool app_ani_grab(App *a, double x, double y, double x2, double y2);

/* AUTO */
bool app_auto_equilibria(App *a);
bool app_auto_cycle(App *a);
bool app_auto_continue(App *a, int point, const char *action);
void app_auto_reset(App *a);
void app_auto_refresh(App *a);
/* Saved values outside AUTO's slots, in model order and owned by the caller. */
typedef struct { int parameter; double value; } AutoFixed;
int app_auto_fixed(const App *a, int i, AutoFixed **out);
void app_auto_floquet_report(const App *a, int i, char *out, size_t capacity);
bool app_auto_follows(const AutoUI *u, int i);
void app_auto_index_views(AutoUI *u);
bool app_auto_visible(const AutoUI *u, int i, bool two);
const char *app_auto_axis(const App *a, bool two, bool vertical);
void app_auto_view_source(const App *a, bool two, char *out, size_t len);
void app_auto_list_views(App *a);
void app_auto_view(App *a, int i, bool isolate);
void app_auto_list_crossings(App *a);
bool app_auto_crossing(App *a, int point);
bool app_crossing_marker(const App *a, double *x, double *y, char *source, size_t capacity);
int app_auto_stability(const AutoUI *u, int i); /* -1 unknown, 0 unstable, 1 stable */
/* The diagram to and from an .auto file (XPPAUT's AUTO > File > Save and
   Load diagram), and the periodic orbit at a point as the run (Import
   orbit). */
bool app_auto_save(App *a, const char *path);
bool app_auto_load(App *a, const char *path);
bool app_auto_orbit(App *a, int point);
bool app_auto_prepare_cycle(App *a, int point, int intervals);
bool app_auto_hopf_criticality(App *a, int point);
bool app_auto_double_zero(App *a, int point);
bool app_auto_configure(App *a, char *settings);
bool app_auto_push_settings(App *a);
/* Actions available from a diagram point, as (label, key) pairs. */
int app_auto_actions(App *a, int point, const char **labels, const char **keys,
                     int max);

/* Files. The CSV files hold every number exactly (the shortest text that
   reads back as the same double). */
/* A .mat name (MATLAB Level 5, written by the engine) in place of CSV: the
   method the echoed script calls, and the writer the exporters share. */
bool app_is_mat(const char *path);
const char *app_table_method(const char *path); /* "to_mat" or "to_csv" */
bool app_write_mat(App *a, const char *path, int ncols, const char *const *names,
                   const double *const *cols, int nrows, int nparams,
                   const char *const *pnames, const double *pvalues);
bool app_export_csv(App *a, const char *path);          /* the last run */
bool app_write_table(App *a, const char *path, const Trajectory *t);
bool app_write_csv_table(App *a, const char *path, const Trajectory *t, bool python_floats);
bool app_export_auto_csv(App *a, const char *path, bool evidence); /* full diagram, optionally with stop and stability */
bool app_export_analysis_csv(App *a, const char *path); /* the Analysis result */
bool app_export_range_evidence(App *a, const char *path);
bool app_export_range_csv(App *a, const char *path);    /* a measuring Range */
bool app_export_equilibria_csv(App *a, const char *path); /* app_find_equilibria */
void app_format_double(char *buf, size_t len, double v);
void app_add_recent(App *a, const char *path);
/* The app's own folder (settings, layout, untitled models), ending in a
   separator, or NULL; free it with SDL_free(). */
char *app_pref_dir(void);
void app_save_settings(App *a);
void app_load_settings(App *a);

/* Commands typed in the command window */
void app_command(App *a, const char *line);
const char *app_method_name(int index);

/* The session as Python (echo.c). An action calls echo_begin() first: it
   writes the values changed since the last line, and says whether this is
   the outermost action, the one whose line to write. echo_end() closes the
   action: the engine's state becomes the script's. */
bool echo_begin(App *a);
void echo_end(App *a);
void echo_line(App *a, const char *fmt, ...);
void echo_model_loaded(App *a); /* m = xs.load(...) */
void echo_saved_model(App *a);
void echo_free_inputs(App *a);
void echo_values(App *a);       /* write the values that changed */
/* Once a frame: write what waits (a changed value, a live rerun) unless a
   control is still held (busy). */
void echo_frame(App *a, bool busy);
void echo_figure(App *a, int figure, const char *path);
bool echo_save(App *a, const char *path);
/* Whether a name is a parameter, a variable or an option the echo follows. */
bool echo_tracks_option(const char *name);
const char *echo_option_name(int index);
/* A number or a string as Python source; buf is returned. */
const char *echo_num(double v, char *buf, size_t len);
const char *echo_str(const char *s, char *buf, size_t len);
/* The absolute form of a path, as the session should name it. */
void echo_abs_path(const char *path, char *out, size_t len);

#endif
