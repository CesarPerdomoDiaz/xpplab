/* A separate Rust experiment in the existing desktop. The loaded C model
   provides the starting controls. All plotted numerical values come from the
   selected Rust process. SDL starts an argv vector without a shell. */
#include "rust_experiment.h"
#include "rust_native.h"
#include "file_utf8.h"
#include "sha256.h"
#include "ui.h"
#include <SDL3/SDL.h>
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { MAX_VALUES = 192, MAX_CELLS = 1000000 };
static struct {
  bool registers;
  int science;
  bool open, completed, cli, use_workspace, allow_resources, zoom, historical;
  char path[1024], status[16384], output[1200], errors[1200], cancel[1200], csv[1024], hash[65], resource_dir[1024];
  double view[4];
  Uint64 started;
  int npar, nic, method, xcol, ycol;
  char names[MAX_VALUES][APP_NAME_LEN], methods[7][APP_NAME_LEN];
  double values[MAX_VALUES], dt, total, t0, trans, bound, atol, rtol, qualrk_tol, dtmin;
  int nout, grid, points, vary;
  unsigned operation;
  double period, ds;
  char *analysis_json;
  SDL_Process *worker;
  Trajectory trajectory;
} r;

static const char *const science_methods[] = {
  "spectrum", "phase-response", "periodic-multiple", "periodic-collocation", "section", "hopf", "mimo", "bvp"
};
static bool busy(void) { return r.worker != NULL || rust_native_busy(); }

static void report(App *a, const char *message) {
  snprintf(r.status, sizeof r.status, "%s", message);
  app_log(a, "Rust experiment: %s", r.status);
}

static void clear_result(void) {
  SDL_free(r.analysis_json); r.analysis_json=NULL;
  app_free_trajectory(&r.trajectory); r.completed=false;
}

static void cleanup(void) {
  if (*r.output) SDL_RemovePath(r.output);
  if (*r.errors) SDL_RemovePath(r.errors);
  if (*r.cancel) SDL_RemovePath(r.cancel);
  r.output[0] = r.errors[0] = r.cancel[0] = 0;
}

void rust_experiment_stop(void) {
  rust_native_stop();
  if (r.worker) {
    SDL_KillProcess(r.worker, true);
    SDL_WaitProcess(r.worker, true, NULL);
    SDL_DestroyProcess(r.worker);
    r.worker = NULL;
  }
  cleanup();
  clear_result();
}

static bool open_model(App *a) {
  if (busy()) { r.open = true; report(a, "Finish or cancel the active experiment first."); return false; }
  if (!a->model_ok || a->editor_dirty || a->npars + a->nvars > MAX_VALUES) {
    report(a, "Open a saved model with at most 192 states and parameters."); return false;
  }
  clear_result();
  r.historical=false;
  r.operation=2; r.period=6.28; r.grid=256; r.points=12; r.ds=.05; r.vary=0;
  r.use_workspace = false;
  r.allow_resources = false;
  r.zoom = false;
  r.open = true;
  snprintf(r.path, sizeof r.path, "%s", a->model_path);
  snprintf(r.resource_dir,sizeof r.resource_dir,"%s",r.path);
  char *slash=strrchr(r.resource_dir,'/'), *backslash=strrchr(r.resource_dir,'\\');
  if (backslash && (!slash || backslash>slash)) slash=backslash;
  if (slash) slash[1]=0; else strcpy(r.resource_dir,".");
  r.npar = a->npars;
  r.nic = a->nvars;
  for (int i = 0; i < r.npar + r.nic; i++) {
    const bool par = i < r.npar;
    snprintf(r.names[i], APP_NAME_LEN, "%s", par ? a->pars[i] : a->vars[i - r.npar]);
    r.values[i] = par ? a->par[i].value : a->ic[i - r.npar];
  }
  strcpy(r.methods[0], "discrete"); strcpy(r.methods[1], "euler");
  strcpy(r.methods[2], "modeuler"); strcpy(r.methods[3], "rk4");
  strcpy(r.methods[4], "bs32");
  strcpy(r.methods[5], "dopri5");
  strcpy(r.methods[6], "qualrk");
  r.method = a->meth >= 0 && a->meth <= 3 ? a->meth :
      !strcmp(app_method_name(a->meth), "qualrk") ? 6 : -1;
  r.qualrk_tol = a->tol;
  r.dtmin = 1e-12;
  if (a->eng) a->eng->api.xppe_get("DTMIN", &r.dtmin);
  r.dt = a->dt; r.total = a->total; r.bound = a->bound; r.t0 = a->t0;
  r.trans = a->trans; r.nout = a->nout;
  r.atol = 1e-9; r.rtol = 1e-6;
  snprintf(r.csv, sizeof r.csv, "rust-trajectory.csv");
  report(a, "Ready. Edit the parameters or initial conditions, then run.");
  return true;
}

static bool temp_file(char *path, size_t cap) {
  char *dir = app_pref_dir();
  if (!dir) return false;
  int n = snprintf(path, cap, "%srust-%08x-%08x.tmp", dir, SDL_rand_bits(), SDL_rand_bits());
  SDL_free(dir);
  FILE *f = n >= 0 && (size_t)n < cap ? app_fopen_utf8(path, "wbx") : NULL;
  if (!f) { *path = 0; return false; }
  return fclose(f) == 0;
}

static bool source_hash(void) {
  SDL_PathInfo info;
  if (!SDL_GetPathInfo(r.path, &info) || info.size > 65536) return false;
  size_t size;
  void *data = SDL_LoadFile(r.path, &size);
  if (!data) return false;
  Sha256 sha;
  sha256_init(&sha); sha256_update(&sha, data, size); sha256_hex(&sha, r.hash);
  SDL_free(data);
  return true;
}

static void start_operation(App *a, unsigned operation) {
  if (busy() || (!r.open && !open_model(a))) return;
  r.started=SDL_GetTicksNS();
  if (operation != 2 && (r.cli || (operation==8 && !r.npar))) {
    report(a,"Periodic analysis requires native transport and continuation requires a model parameter."); return;
  }
  if (operation == 2 && (r.method < 0 || r.method > 6)) { report(a, "Select a supported numerical method."); return; }
  if (operation==2 && r.method==6) r.nout=1;
  if (!source_hash()) { report(a, "Could not read the model or it exceeds 64 KiB."); return; }
  if (operation == 2 && (r.nout < 1 || r.dt == 0 || !isfinite(r.dt) || !isfinite(r.total) ||
      ceil(fabs(r.total / (r.method == 0 ? 1 : r.dt))) / r.nout > 100000)) {
    report(a, "Use a finite step size and an output grid of at most 100001 rows."); return;
  }
  clear_result();
  r.operation=operation;
  if (operation!=2 && !strcmp(r.csv,"rust-trajectory.csv")) strcpy(r.csv,"rust-periodic.json");
  if (operation==2 && !strcmp(r.csv,"rust-periodic.json")) strcpy(r.csv,"rust-trajectory.csv");
  if (r.cli && (!temp_file(r.output, sizeof r.output) || !temp_file(r.errors, sizeof r.errors) ||
      !temp_file(r.cancel, sizeof r.cancel) || !SDL_RemovePath(r.cancel))) {
    report(a, "Could not reserve temporary experiment files."); cleanup(); return;
  }
  const char *exe = SDL_getenv("XPPLAB_RUST_CLI");
  char fallback[1400];
  if (!exe || !*exe) {
    snprintf(fallback, sizeof fallback, "%sxpplab-rs%s", SDL_GetBasePath(),
#ifdef _WIN32
             ".exe"
#else
             ""
#endif
    );
    exe = fallback;
  }
  char number[8][64], values[MAX_VALUES][APP_NAME_LEN + 40];
  const double settings[] = {r.dt, r.total, r.t0, r.trans, r.bound, r.nout,
      r.method==6 ? r.qualrk_tol : r.atol, r.method==6 ? r.dtmin : r.rtol};
  const char *flags[] = {"--dt","--total","--t0","--trans","--bound","--nout",
      r.method==6 ? "--tol" : "--atol", r.method==6 ? "--dtmin" : "--rtol"};
  const char *argv[2 * MAX_VALUES + 32];
  int n = 0;
  argv[n++] = exe; argv[n++] = "run"; argv[n++] = r.path;
  argv[n++] = "--cancel-file"; argv[n++] = r.cancel;
  if (operation == 2) {
    if (r.cli && r.registers) { argv[n++]="--evaluator"; argv[n++]="register"; }
    argv[n++] = "--method"; argv[n++] = r.methods[r.method];
    if (r.historical) { argv[n++]="--event-mode"; argv[n++]="xppaut8"; }
  }
  if (operation == 9) {
    argv[n++]="--analysis"; argv[n++]=science_methods[r.science];
    if (r.science==7) {
      snprintf(number[0],sizeof number[0],"%.17g",r.t0);snprintf(number[1],sizeof number[1],"%.17g",r.t0+copysign(r.total,r.dt));
      snprintf(number[2],sizeof number[2],"%d",r.grid);
      argv[n++]="--t0";argv[n++]=number[0];argv[n++]="--end";argv[n++]=number[1];argv[n++]="--grid";argv[n++]=number[2];
    } else if (r.science==0 || r.science==4) {
      snprintf(number[0],sizeof number[0],"%.17g",r.total);
      snprintf(number[1],sizeof number[1],"%.17g",r.dt);
      argv[n++]=r.science==0?"--duration":"--total"; argv[n++]=number[0];
      argv[n++]="--dt"; argv[n++]=number[1];
      argv[n++]=r.science==0?"--interval":"--axis"; argv[n++]=r.science==0?"1":r.names[r.npar];
    } else if (r.science==5 || r.science==6) {
      if (!r.npar) { report(a,"Select a model with a parameter."); return; }
      argv[n++]=r.science==5?"--vary":"--inputs"; argv[n++]=r.names[r.vary];
      if(r.science==6){argv[n++]="--outputs";argv[n++]=r.names[r.npar];argv[n++]="--omega";argv[n++]="0.1,1,10";}
    }
  }
  if (operation==7 || operation==8 || (operation==9 && r.science>=1 && r.science<=3)) {
    snprintf(number[0],sizeof number[0],"%.17g",r.period);
    snprintf(number[1],sizeof number[1],"%d",r.grid);
    argv[n++]="--period"; argv[n++]=number[0]; argv[n++]="--grid"; argv[n++]=number[1];
    if (operation==8) {
      snprintf(number[2],sizeof number[2],"%.17g",r.ds); snprintf(number[3],sizeof number[3],"%d",r.points);
      argv[n++]="--vary"; argv[n++]=r.names[r.vary]; argv[n++]="--ds"; argv[n++]=number[2];
      argv[n++]="--steps"; argv[n++]=number[3];
    }
  }
  for (int i = 0; operation==2 && i < (r.method >= 4 ? 8 : 6); i++) {
    snprintf(number[i], sizeof number[i], "%.17g", settings[i]);
    argv[n++] = flags[i]; argv[n++] = number[i];
  }
  for (int i = 0; i < r.npar + r.nic; i++) {
    snprintf(values[i], sizeof values[i], "%s=%.17g", r.names[i], r.values[i]);
    argv[n++] = i < r.npar ? "--param" : "--initial"; argv[n++] = values[i];
  }
  argv[n] = NULL;
  if (!r.cli) {
    char msg[16384];
    rust_native_start(r.path,r.hash,r.allow_resources ? r.resource_dir : "",r.registers,operation,argv+5,msg,sizeof msg);
    report(a,msg);
    return;
  }
  SDL_IOStream *out = SDL_IOFromFile(r.output, "wb"), *err = SDL_IOFromFile(r.errors, "wb");
  SDL_PropertiesID p = SDL_CreateProperties();
  if (p && out && err &&
      SDL_SetPointerProperty(p, SDL_PROP_PROCESS_CREATE_ARGS_POINTER, (void *)argv) &&
      SDL_SetNumberProperty(p, SDL_PROP_PROCESS_CREATE_STDOUT_NUMBER, SDL_PROCESS_STDIO_REDIRECT) &&
      SDL_SetPointerProperty(p, SDL_PROP_PROCESS_CREATE_STDOUT_POINTER, out) &&
      SDL_SetNumberProperty(p, SDL_PROP_PROCESS_CREATE_STDERR_NUMBER, SDL_PROCESS_STDIO_REDIRECT) &&
      SDL_SetPointerProperty(p, SDL_PROP_PROCESS_CREATE_STDERR_POINTER, err)) {
    r.worker = SDL_CreateProcessWithProperties(p);
  }
  SDL_DestroyProperties(p);
  if (out) SDL_CloseIO(out);
  if (err) SDL_CloseIO(err);
  if (!r.worker) {
    report(a, "Could not start xpplab-rs. Place the executable beside XPP Lab or set XPPLAB_RUST_CLI.");
    cleanup(); return;
  }
  report(a, "Running Rust integration…");
}

static void start(App *a) { start_operation(a,2); }

/* Numeric CSV produced by the versioned CLI uses ASCII identifiers, commas
   and round-trip f64 values. Validate dimensions before allocating the plot. */
static bool read_csv(Trajectory *t) {
  SDL_PathInfo info;
  if (!SDL_GetPathInfo(r.output, &info) || !info.size || info.size > 64 * 1024 * 1024) return false;
  size_t size;
  char *data = SDL_LoadFile(r.output, &size);
  if (!data) return false;
  bool ok = false;
  char *eol = strchr(data, '\n');
  if (!eol || !size || data[size - 1] != '\n') goto done;
  *eol = 0;
  int cols = 1, rows = 0;
  for (char *p = data; *p; p++) if (*p == ',') cols++;
  for (char *p = eol + 1; *p; p++) if (*p == '\n') rows++;
  if (cols < 2 || cols > MAX_VALUES + 1 || rows > 100001 || rows > MAX_CELLS / cols) goto done;
  t->nrows = rows; t->ncols = cols;
  t->names = calloc(cols, sizeof *t->names);
  t->cols = calloc(cols, sizeof *t->cols);
  if (!t->names || !t->cols) goto done;
  char *field = data;
  for (int i = 0; i < cols; i++) {
    char *end = strchr(field, ',');
    if (end) *end = 0;
    size_t len = strlen(field);
    if (!len || len >= APP_NAME_LEN || (i == 0 && strcmp(field, "time"))) goto done;
    for (size_t j = 0; j < len; j++) t->names[i][j] = (char)toupper((unsigned char)field[j]);
    if (!i) strcpy(t->names[i], "T");
    if (rows && !(t->cols[i] = calloc(rows, sizeof(double)))) goto done;
    if (end) field = end + 1;
  }
  field = eol + 1;
  for (int i = 0; i < rows; i++) for (int j = 0; j < cols; j++) {
    char *end;
    double v = strtod(field, &end);
    if (field == end || !isfinite(v) || *end != (j + 1 == cols ? '\n' : ',')) goto done;
    t->cols[j][i] = v;
    field = end + 1;
  }
  ok = !*field;
done:
  SDL_free(data);
  if (!ok) app_free_trajectory(t);
  return ok;
}

static void replay(App *a) {
  bool outer = echo_begin(a);
  if (outer) {
    char path[4400], name[APP_NAME_LEN * 4 + 8], num[64];
    if (r.allow_resources && !r.cli) {
      char root[4400];
      echo_line(a, "rust_m = xs.load(%s, backend='rust', transport='native', resource_dir=%s%s)",
                echo_str(r.path,path,sizeof path), echo_str(r.resource_dir,root,sizeof root),r.registers?", evaluator='register'":"");
      const char *deps=strstr(r.analysis_json ? r.analysis_json : r.status,"\"dependencies\":{");
      if (deps) {
        deps=strchr(deps,'{');
        const char *end=strchr(deps,'}');
        if (end) echo_line(a,"assert rust_m.dependencies == %.*s",(int)(end-deps+1),deps);
      }
    } else echo_line(a, "rust_m = xs.load(%s, backend='rust', transport='%s'%s)",
                    echo_str(r.path, path, sizeof path), r.cli ? "cli" : "native",r.registers?", evaluator='register'":"");
    echo_line(a, "assert rust_m.source_sha256 == '%s'", r.hash);
    if (r.operation==2 && r.method==6) echo_line(a, "rust_m.set(tol=%.17g, dtmin=%.17g)", r.qualrk_tol, r.dtmin);
    else if (r.operation==2 && r.method>=4) echo_line(a, "rust_m.set(atol=%.17g, rtol=%.17g)", r.atol, r.rtol);
    if (r.npar+r.nic) {
      echo_line(a,"rust_values = {}");
      for (int i = 0; i < r.npar + r.nic; i++)
        echo_line(a, "rust_values[%s] = %s", echo_str(r.names[i],name,sizeof name), echo_num(r.values[i],num,sizeof num));
      echo_line(a,"rust_m.set(**rust_values)");
    }
    if (r.operation==9) {
      switch (r.science) {
      case 0: echo_line(a,"rust_report = rust_m.lyapunov_spectrum(%.17g, 1, dt=%.17g)",r.total,r.dt); break;
      case 1: case 2: case 3: {
        const char *methods[]={"phase_response","periodic_multiple","periodic_collocation"};
        echo_line(a,"rust_report = rust_m.%s(%.17g, grid=%d)",methods[r.science-1],r.period,r.grid); break;
      }
      case 4: echo_line(a,"rust_report = rust_m.poincare_section(%s, total=%.17g, dt=%.17g)",echo_str(r.names[r.npar],name,sizeof name),r.total,r.dt); break;
      case 5: echo_line(a,"rust_report = rust_m.hopf_criticality(%s)",echo_str(r.names[r.vary],name,sizeof name)); break;
      case 7: echo_line(a,"rust_m.set(t0=%.17g)",r.t0); echo_line(a,"rust_report = rust_m.bvp_report(end=%.17g, grid=%d)",r.t0+copysign(r.total,r.dt),r.grid); break;
      case 6: echo_line(a,"rust_report = rust_m.mimo_response([%s], [%s], omega=[0.1,1,10])",echo_str(r.names[r.vary],name,sizeof name),echo_str(r.names[r.npar],path,sizeof path)); break;
      }
    } else if (r.operation==7) echo_line(a, "rust_report = rust_m.periodic_orbit(%.17g, grid=%d)",r.period,r.grid);
    else if (r.operation==8) echo_line(a,"rust_report = rust_m.periodic_branch(%s, %.17g, %.17g, %d, grid=%d)",echo_str(r.names[r.vary],name,sizeof name),r.period,r.ds,r.points,r.grid);
    else echo_line(a, "rust_sol = rust_m.run(%smeth='%s', dt=%.17g, total=%.17g, t0=%.17g, trans=%.17g, bound=%.17g, nout=%d)",
              r.historical ? "event_mode='xppaut8', " : "", r.methods[r.method], r.dt, r.total, r.t0, r.trans, r.bound, r.nout);
  }
  echo_end(a);
}

void rust_experiment_poll(App *a, bool wait) {
  int rc;
  if (rust_native_busy()) {
    char msg[16384];
    if (!rust_native_poll(wait,&r.trajectory,msg,sizeof msg,&rc,&r.analysis_json)) return;
    report(a,msg);
    r.completed = rc==0 || (rc==1 && (r.analysis_json || strstr(msg,"\"status\":\"event\"")));
    if (rc>=0) r.trajectory.diagnostics=SDL_strdup(msg);
    r.xcol = r.operation!=8 && r.operation!=9 && r.trajectory.ncols >= 3 ? 1 : 0;
    r.ycol = r.operation!=8 && r.trajectory.ncols >= 3 ? 2 : 1;
    if (r.completed) {
      app_log(a,"Rust submit_to_collection_ms=%.6f transport=native",(double)(SDL_GetTicksNS()-r.started)/1e6);
      replay(a);
      if (r.operation!=2) return;
      if (r.use_workspace && a->model_ok && !strcmp(r.path,a->model_path) &&
          a->ncols==r.trajectory.ncols) {
        bool same=true;
        for (int i=0;i<a->ncols;i++) if (SDL_strcasecmp(a->cols[i],r.trajectory.names[i])) same=false;
        if (same) {
          snprintf(r.trajectory.label,sizeof r.trajectory.label,"Rust %s",r.methods[r.method]);
          if (app_keep_curve(a,&r.trajectory))
            app_log(a,"Added Rust trajectory to workspace plots (%d rows).",r.trajectory.nrows);
        } else app_log(a,"Workspace plot column names differ from the Rust result.");
      } else if (r.use_workspace) app_log(a,"Workspace model or column count differs from the Rust result.");
    }
    return;
  }
  if (!r.worker || !SDL_WaitProcess(r.worker, wait, &rc)) return;
  SDL_DestroyProcess(r.worker);
  r.worker = NULL;
  SDL_PathInfo info;
  char *diag = SDL_GetPathInfo(r.errors, &info) && info.size < sizeof r.status
               ? SDL_LoadFile(r.errors, NULL) : NULL;
  report(a, diag && *diag ? diag : "Rust executable did not return valid diagnostics.");
  if (diag && strstr(diag, r.hash) && strstr(diag, "\"executed_backend\":\"rust\"") &&
      strstr(diag, "\"protocol_version\":2") && read_csv(&r.trajectory)) {
    r.completed = (rc == 0 && strstr(diag, "\"status\":\"completed\"")) ||
                  (rc != 0 && strstr(diag, "\"status\":\"event\""));
    r.trajectory.diagnostics=SDL_strdup(diag);
    r.xcol = r.trajectory.ncols >= 3 ? 1 : 0;
    r.ycol = r.trajectory.ncols >= 3 ? 2 : 1;
    if (r.completed) {
      app_log(a,"Rust submit_to_collection_ms=%.6f transport=cli",(double)(SDL_GetTicksNS()-r.started)/1e6);
      replay(a);
    }
  } else if (!rc) {
    report(a, "Rust output exceeded the desktop limit, had an incompatible schema, or the source changed.");
  }
  SDL_free(diag);
  cleanup();
}

static void cancel_run(App *a) {
  if (rust_native_busy()) { rust_native_cancel(); report(a,"Requested Rust cancellation."); return; }
  if (!r.worker) return;
  FILE *f = app_fopen_utf8(r.cancel, "wb");
  if (f) { fclose(f); report(a, "Requested Rust cancellation."); }
}

static void export_csv(App *a, const char *path) {
  if (r.analysis_json) {report(a,"Use rust report PATH to export the periodic scientific result."); return;}
  if (!r.completed || !r.trajectory.nrows) { report(a, "Run a complete Rust trajectory before export."); return; }
  if (app_write_csv_table(a, path, &r.trajectory, true)) {
    char absolute[2100], escaped[4400];
    echo_abs_path(path, absolute, sizeof absolute);
    bool outer = echo_begin(a);
    if (outer) echo_line(a, "rust_sol.to_csv(%s)", echo_str(absolute, escaped, sizeof escaped));
    echo_end(a);
    app_log(a, "Rust experiment exported %s", path);
  }
}

void rust_experiment_command(App *a, char *rest) {
  while (*rest == ' ') rest++;
  if (!*rest || !strcmp(rest, "open")) { open_model(a); return; }
  if (!strcmp(rest, "workspace-current")) {
    if (busy() || !open_model(a))
      return;
    r.cli = false;
    r.use_workspace = true;
    start(a);
    r.open = false;
    return;
  }
  if (!strcmp(rest,"workspace")) {
    if (busy()) { report(a,"Finish or cancel the active experiment first."); return; }
    if ((r.open && !strcmp(r.path,a->model_path)) || open_model(a)) {
      r.cli=false; r.use_workspace=true; start(a);
    }
    return;
  }
  if (!strcmp(rest,"resources on") || !strcmp(rest,"resources off")) {
    if (!r.open || busy() || r.cli) { report(a,"Open an idle native model first."); return; }
    r.allow_resources=!strcmp(rest,"resources on"); r.completed=false; app_free_trajectory(&r.trajectory); return;
  }
  if (!strncmp(rest,"zoom ",5) && r.open) {
    double v[4]; char extra;
    if (!strcmp(rest+5,"auto")) { r.zoom=false; return; }
    if (sscanf(rest+5,"%lf %lf %lf %lf %c",v,v+1,v+2,v+3,&extra)==4 &&
        isfinite(v[0]) && isfinite(v[1]) && isfinite(v[2]) && isfinite(v[3]) && v[0]<v[1] && v[2]<v[3]) {
      memcpy(r.view,v,sizeof v); r.zoom=true; return;
    }
    report(a,"Use rust zoom XMIN XMAX YMIN YMAX or rust zoom auto."); return;
  }
  if (!strcmp(rest,"native") || !strcmp(rest,"cli")) {
    if (busy()) { report(a,"Finish or cancel the active experiment first."); return; }
    r.cli=!strcmp(rest,"cli"); r.completed=false; app_free_trajectory(&r.trajectory);
    report(a,r.cli ? "Selected Rust CLI reference transport." : "Selected persistent Rust native ABI."); return;
  }
  if (!strncmp(rest,"science-current ",16)) {
    if (!open_model(a)) return;
    r.cli=false;
    char scientific[80]; snprintf(scientific,sizeof scientific,"science %s",rest+16);
    rust_experiment_command(a,scientific); return;
  }
  if (!strncmp(rest,"science ",8)) {
    if (busy() || (!r.open && !open_model(a))) return;
    for (size_t i=0;i<SDL_arraysize(science_methods);i++)
      if (!strcmp(rest+8,science_methods[i])) {r.science=(int)i;start_operation(a,9);return;}
    report(a,"Choose spectrum, phase-response, periodic-multiple, periodic-collocation, section, hopf, mimo or bvp.");return;
  }
  if (!strcmp(rest,"evaluator register") || !strcmp(rest,"evaluator stack")) {
    if (busy() || (!r.open && !open_model(a))) return;
    r.registers=!strcmp(rest,"evaluator register");clear_result();return;
  }
  if (!strncmp(rest,"periodic ",9) || !strncmp(rest,"periodic-branch ",16)) {
    if (busy() || (!r.open && !open_model(a))) return;
    char extra,par[APP_NAME_LEN]; int grid=0,points=0; double period=0,ds=0;
    bool branch=rest[8]=='-';
    if ((!branch && sscanf(rest+9,"%lf %d %c",&period,&grid,&extra)!=2) ||
        (branch && sscanf(rest+16,"%31s %lf %lf %d %d %c",par,&period,&ds,&points,&grid,&extra)!=5)) {
      report(a,"Use rust periodic PERIOD GRID or rust periodic-branch PARAM PERIOD DS POINTS GRID."); return;
    }
    if (branch) {
      int i=0; while(i<r.npar && SDL_strcasecmp(par,r.names[i])) i++;
      if (i==r.npar) { report(a,"Unknown continuation parameter."); return; }
      r.vary=i; r.ds=ds; r.points=points;
    }
    r.period=period; r.grid=grid; start_operation(a,branch?8:7); return;
  }
  if (!strncmp(rest,"report ",7)) {
    if (!r.completed || !r.analysis_json || !SDL_SaveFile(rest+7,r.analysis_json,strlen(r.analysis_json))) {
      report(a,"No scientific report is available to export."); return;
    }
    char absolute[2100],escaped[4400]; echo_abs_path(rest+7,absolute,sizeof absolute);
    bool outer=echo_begin(a);
    if (outer) { echo_line(a,"import json, pathlib"); echo_line(a,"pathlib.Path(%s).write_text(json.dumps(rust_report), encoding='utf-8')",echo_str(absolute,escaped,sizeof escaped)); }
    echo_end(a); app_log(a,"Exported periodic report %s",rest+7); return;
  }
  if (!strcmp(rest,"events xppaut8") || !strcmp(rest,"events refined")) {
    if (busy() || (!r.open && !open_model(a))) return;
    r.historical=!strcmp(rest,"events xppaut8");clear_result();return;
  }
  if (!strcmp(rest, "run")) { start(a); return; }
  if (!strcmp(rest, "cancel")) { cancel_run(a); return; }
  if (!strcmp(rest, "wait")) { rust_experiment_poll(a, true); return; }
  if (!strncmp(rest, "export ", 7)) { export_csv(a, rest + 7); return; }
  if (!strncmp(rest, "set ", 4) && r.open && !busy()) {
    char *name = rest + 4, *eq = strchr(name, '='), *end;
    if (eq) {
      *eq = 0;
      double v = strtod(eq + 1, &end);
      if (end != eq + 1 && !*end && isfinite(v)) {
        for (int i = 0; i < r.nic + r.npar; i++) if (!SDL_strcasecmp(name, r.names[i])) {
          r.values[i] = v;
          app_free_trajectory(&r.trajectory); r.completed = false;
          return;
        }
      }
    }
  }
  report(a, "Rust commands: open, native, cli, resources on|off, workspace, set NAME=VALUE, run, cancel, wait, zoom, export PATH.");
}

static void plot(const char *id, int x, int y) {
  Trajectory *t = &r.trajectory;
  if (ImPlot_BeginPlot(id, V2(-1, 150), ImPlotFlags_None)) {
    bool zoomed=r.zoom && !strcmp(id,"Time series");
    ImPlot_SetupAxes(t->names[x], t->names[y], zoomed ? 0 : ImPlotAxisFlags_AutoFit, zoomed ? 0 : ImPlotAxisFlags_AutoFit);
    if (zoomed) {
      ImPlot_SetupAxisLimits(ImAxis_X1,r.view[0],r.view[1],ImPlotCond_Always);
      ImPlot_SetupAxisLimits(ImAxis_Y1,r.view[2],r.view[3],ImPlotCond_Always);
    }
    ImPlot_PlotLine_doublePtrdoublePtr(t->names[y], t->cols[x], t->cols[y], t->nrows, Spec(HEX(0x29897a), 1.5f));
    ImPlot_EndPlot();
  }
}

void rust_experiment_draw(App *a) {
  if (!r.open) return;
  ImVec2_c viewport = igGetMainViewport()->WorkSize;
  float font = igGetFontSize();
  igSetNextWindowSize(V2(fminf(36 * font, 0.9f * viewport.x),
                         fminf(47 * font, 0.9f * viewport.y)), ImGuiCond_FirstUseEver);
  if (igBegin("Rust experiment", &r.open, 0)) {
    igText("Rust %s  |  %s", r.cli ? "CLI reference" : "persistent native ABI", r.path);
    igBeginDisabled(busy());
    bool edited = false;
    if (!r.cli) edited |= igCheckbox("Allow declared includes and tables in model directory",&r.allow_resources);
    for (int i = 0; i < r.npar + r.nic; i++) {
      if (!i && r.npar) igTextUnformatted("Parameters", NULL);
      if (i == r.npar) igTextUnformatted("Initial conditions", NULL);
      edited |= InputDouble(r.names[i], &r.values[i], "%.10g");
    }
    edited |= igCheckbox("Checked register RHS evaluator",&r.registers);
    edited |= Combo("Method", &r.method, r.methods, 7);
    edited |= InputDouble("Time step", &r.dt, "%.10g");
    edited |= InputDouble("Duration", &r.total, "%.10g");
    if (r.method == 6) {
      edited |= InputDouble("QUALRK tolerance", &r.qualrk_tol, "%.10g");
      edited |= InputDouble("Minimum substep", &r.dtmin, "%.10g");
    } else if (r.method >= 4) {
      edited |= InputDouble("Absolute tolerance", &r.atol, "%.10g");
      edited |= InputDouble("Relative tolerance", &r.rtol, "%.10g");
    }
    edited |= igCheckbox("Historical directed RK4 events",&r.historical);
    if (edited) { clear_result(); }
    if (Button("Run with Rust")) start(a);
    if (!r.cli && igCollapsingHeader_TreeNodeFlags("Periodic orbit and Floquet multipliers",0)) {
      edited=InputDouble("Period guess",&r.period,"%.10g");
      edited|=igInputInt("Shooting grid",&r.grid,16,128,0);
      if (r.npar) {
        edited|=Combo("Continuation parameter",&r.vary,r.names,r.npar);
        edited|=InputDouble("Arclength step",&r.ds,"%.10g");
        edited|=igInputInt("Branch points",&r.points,1,8,0);
      }
      if (edited) clear_result();
      if (Button("Correct periodic orbit")) start_operation(a,7);
      if (r.npar && Button("Continue periodic orbit")) start_operation(a,8);
    }
    if (!r.cli && igCollapsingHeader_TreeNodeFlags("Scientific analysis",0)) {
      for (size_t i=0;i<SDL_arraysize(science_methods);i++) if (Button(science_methods[i])) {r.science=(int)i; start_operation(a,9);}
    }
    igEndDisabled();
    if (busy() && Button("Cancel Rust run")) cancel_run(a);
    if (r.analysis_json && r.completed) {
      TextWrapped(r.status);
      igInputText("Report path",r.csv,sizeof r.csv,0,NULL,NULL);
      if (Button("Export scientific JSON")) {
        char command[1200]; snprintf(command,sizeof command,"report %s",r.csv); rust_experiment_command(a,command);
      }
    } else if (r.trajectory.nrows && r.completed) {
      igText("Completed: %d observations, final stored time %.10g",
             r.trajectory.nrows, r.trajectory.cols[0][r.trajectory.nrows - 1]);
      if (igCollapsingHeader_TreeNodeFlags("Run diagnostics", 0)) TextWrapped(r.status);
    } else {
      TextWrapped(r.status);
    }
    if (r.trajectory.nrows) {
      Combo("Time-series column", &r.ycol, r.trajectory.names, r.trajectory.ncols);
      plot(r.operation==8 ? "Periodic branch" : "Time series", 0, r.ycol);
      Combo("Horizontal phase axis", &r.xcol, r.trajectory.names, r.trajectory.ncols);
      plot(r.operation==8 ? "Branch projection" : "Phase plane", r.xcol, r.ycol);
      if (r.completed && !r.analysis_json) {
        igInputText("CSV path", r.csv, sizeof r.csv, 0, NULL, NULL);
        if (Button("Export Rust CSV")) export_csv(a, r.csv);
      }
    }
  }
  igEnd();
}
