/* Optional run history and portable studies. The numerical worker lives in
   xpplab.project and uses its own engine. It never writes to the live one. */
#include "project.h"
#include "file_utf8.h"
#include "pyconsole.h"
#include "sha256.h"

#include <SDL3/SDL.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int count(const App *a) { return ECHO_NOPTS + a->npars + a->nvars; }
size_t project_input_bytes(const App *a) { return sizeof(double) * (size_t)count(a); }

static const char *group(const App *a, int i) {
  return i < ECHO_NOPTS ? "options" :
         i < ECHO_NOPTS + a->npars ? "parameters" : "initial_conditions";
}

static const char *name(const App *a, int i) {
  if (i < ECHO_NOPTS) return echo_option_name(i);
  i -= ECHO_NOPTS;
  return i < a->npars ? a->pars[i] : a->vars[i - a->npars];
}

static bool value(App *a, int i, double *out) {
  const char *key = name(a, i);
  int rc = i < ECHO_NOPTS ? app_read_option(a, key, out) : a->eng->api.xppe_get(key, out);
  return rc == XPPE_OK && isfinite(*out);
}

double *project_capture(App *a) {
  if (!a->model_ok) return NULL;
  double *v = malloc(project_input_bytes(a));
  if (v)
    for (int i = 0; i < count(a); i++)
      if (!value(a, i, &v[i])) {
        free(v);
        return NULL;
      }
  return v;
}

static void message(App *a, bool ok, const char *text) {
  snprintf(a->project_message, sizeof a->project_message, "%s", text);
  app_log(a, "%s%s", ok ? "" : "error: ", text);
  if (!ok) app_status(a, "See Workspace > Projects for details.");
  else app_status(a, "%.*s", (int)strcspn(text, "\r\n"), text);
}

static bool ready(App *a) {
  if (a->model_ok && a->have_traj && a->traj.nrows && a->traj.inputs &&
      a->traj.diagnostics) return true;
  message(a, false, "Run a model to completion first. Use a single run, not a joined curve.");
  return false;
}

/* Method selection can reset DT and NOUT. Set it first, reread each
   setting before applying it, then verify the entire snapshot. */
static bool apply(App *a, const double *v) {
  double now;
  for (int pass = 0; pass < 3; pass++) {
    for (int i = 0; i < count(a); i++) {
      const char *key = name(a, i);
      bool method = i < ECHO_NOPTS && !strcmp(key, "METH");
      if (pass < 2 && method != (pass == 0)) continue;
      if (!value(a, i, &now)) return false;
      if (now == v[i]) continue;
      if (pass == 2) return false;
      int rc;
      if (i >= ECHO_NOPTS) {
        rc = a->eng->api.xppe_set_number(key, v[i]);
      } else if (method || !strcmp(key, "POIMAP") || !strcmp(key, "POIVAR")) {
        static const char *maps[] = {"0", "section", "max", "period"};
        int n = (int)v[i];
        const char *s = method ? app_method_name(n) :
            !strcmp(key, "POIVAR") ? (n > 0 && n < a->ncols ? a->cols[n] : "T") :
            (n >= 0 && n < 4 ? maps[n] : NULL);
        if (!s || !a->eng->api.xppe_set_option) return false;
        rc = a->eng->api.xppe_set_option(key, s);
      } else {
        rc = app_put_option_number(a, key, v[i]);
      }
      if (rc != XPPE_OK) return false;
    }
  }
  return true;
}

static void restore(App *a, const double *v) {
  double *before = project_capture(a);
  if (!before) {
    message(a, false, "Cannot read the current settings.");
    return;
  }
  bool ok = apply(a, v);
  bool reverted = ok || apply(a, before);
  free(before);
  app_refresh_values(a);
  a->ani.null_dirty = a->echo.dirty = true;
  if (!ok) {
    message(a, false, reverted ? "Restore failed. Previous settings restored." :
                                 "Restore failed. Check the settings before running.");
    return;
  }
  if (app_run(a)) message(a, true, "Restored the recorded inputs and ran the model.");
  else message(a, false, "Inputs restored, but the new run failed. See Diagnostics.");
}

static void compare(App *a, const Trajectory *t) {
  if (!ready(a)) return;
  char text[sizeof a->project_message];
  size_t used = (size_t)snprintf(text, sizeof text, "%s -> run #%u", t->label, a->run_serial);
  int differences = 0;
  bool outer = echo_begin(a);
  if (outer) echo_line(a, "run_changes = {}  # (frozen, plotted)");
  for (int i = 0; i < count(a); i++) {
    double x = t->inputs[i], y = a->traj.inputs[i];
    if (x == y) continue;
    differences++;
    if (used + 200 < sizeof text)
      used += (size_t)snprintf(text + used, sizeof text - used, "\n%s.%s: %.17g -> %.17g",
                               group(a, i), name(a, i), x, y);
    if (outer) {
      char q[4 * APP_NAME_LEN + 8], l[64], r[64];
      echo_line(a, "run_changes['%s', %s] = (%s, %s)", group(a, i),
                echo_str(name(a, i), q, sizeof q), echo_num(x, l, sizeof l),
                echo_num(y, r, sizeof r));
    }
  }
  if (outer) echo_line(a, "print(run_changes)");
  echo_end(a);
  snprintf(text + used, sizeof text - used, "\n%d changed input(s)%s", differences,
           used + 200 >= sizeof text ? " (list truncated)" : "");
  message(a, true, text);
}

static void pin(App *a, const char *label) {
  if (!ready(a)) return;
  if (!*label || strlen(label) >= sizeof a->traj.label || strpbrk(label, "\r\n")) {
    message(a, false, "Give the run a short, single-line name.");
    return;
  }
  if (a->nfrozen == APP_MAX_FROZEN) {
    message(a, false, "Frozen curves are full. Erase curves before pinning another run.");
    return;
  }
  if (!app_freeze_copy(a)) return;
  strcpy(a->frozen[a->nfrozen - 1].label, label);
  if (echo_begin(a)) {
    char q[400];
    echo_line(a, "pinned_run_%d = (%s, sol)", a->nfrozen, echo_str(label, q, sizeof q));
  }
  echo_end(a);
  a->project_label[0] = 0;
  message(a, true, "Pinned the plotted run. Change an input and run again to compare.");
}

typedef struct ProjectTask {
  SDL_Process *worker;
  Uint64 started;
  unsigned serial;
  size_t used;
  bool inspect, save;
  double *inputs;
  char path[1536], request[1536], digest[65], output[3584];
} ProjectTask;

static void quote(FILE *f, const char *s) {
  fputc('"', f);
  for (const unsigned char *p = (const unsigned char *)s; *p; p++) {
    if (*p < 32) fprintf(f, "\\u%04x", (unsigned)*p);
    else {
      if (*p == '"' || *p == '\\') fputc('\\', f);
      fputc(*p, f);
    }
  }
  fputc('"', f);
}

static bool make_request(App *a, ProjectTask *r) {
  const Trajectory *t = &a->traj;
  if (t->ncols < 1 || t->nrows > 1000000 / t->ncols) return false;
  r->inputs = malloc(project_input_bytes(a));
  if (!r->inputs) return false;
  memcpy(r->inputs, t->inputs, project_input_bytes(a));
  char *dir = app_pref_dir();
  if (!dir) return false;
  int n = snprintf(r->request, sizeof r->request, "%sproject-%08x-%08x.json",
                   dir, (unsigned)SDL_rand_bits(), (unsigned)SDL_rand_bits());
  SDL_free(dir);
  FILE *f = n > 0 && (size_t)n < sizeof r->request ? app_fopen_utf8(r->request, "wbx") : NULL;
  if (!f) {
    r->request[0] = 0;
    return false;
  }
  Sha256 sha;
  sha256_init(&sha);
  sha256_update(&sha, a->editor_disk, strlen(a->editor_disk));
  sha256_hex(&sha, r->digest);
  fputs("{\"model\":", f);
  quote(f, a->model_path);
  fprintf(f, ",\"sha256\":\"%s\",\"settings\":{", r->digest);
  const char *groups[] = {"options", "parameters", "initial_conditions"};
  int i = 0;
  for (int k = 0; k < 3; k++) {
    fprintf(f, "%s\"%s\":{", k ? "," : "", groups[k]);
    int first = i;
    for (; i < count(a) && !strcmp(group(a, i), groups[k]); i++) {
      if (i > first) fputc(',', f);
      quote(f, name(a, i));
      fprintf(f, ":%.17g", r->inputs[i]);
    }
    fputc('}', f);
  }
  fputs("},\"names\":[", f);
  for (int j = 0; j < t->ncols; j++) {
    if (j) fputc(',', f);
    quote(f, t->names[j]);
  }
  fputs("],\"columns\":[", f);
  for (int j = 0; j < t->ncols; j++) {
    fputs(j ? ",[" : "[", f);
    for (int row = 0; row < t->nrows; row++)
      fprintf(f, "%s%.17g", row ? "," : "", t->cols[j][row]);
    fputc(']', f);
  }
  fprintf(f, "],\"diagnostics\":%s}\n", t->diagnostics);
  bool ok = !ferror(f);
  return fclose(f) == 0 && ok;
}

static void finish(App *a, bool kill) {
  ProjectTask *r = a->project_task;
  if (!r) return;
  if (r->worker) {
    if (kill) {
      SDL_KillProcess(r->worker, true);
      SDL_WaitProcess(r->worker, true, NULL);
    }
    SDL_DestroyProcess(r->worker);
  }
  if (*r->request) SDL_RemovePath(r->request);
  free(r->inputs);
  free(r);
  a->project_task = NULL;
}

void project_cancel(App *a) {
  if (!a->project_task) return;
  finish(a, true);
  message(a, true, "Stopped the project worker. Check the destination before saving again.");
}

static void record(App *a, const ProjectTask *r) {
  char q[4 * sizeof r->path + 8], num[64];
  echo_line(a, "from xpplab.project import check_run, save_run, read_project");
  if (r->save || r->inspect)
    echo_line(a, "project_file = %s", echo_str(r->path, q, sizeof q));
  if (r->inspect) {
    echo_line(a, "project = read_project(project_file)");
    /* Bind inspection to this archive, even if its path later changes. */
    const char *prefix = "Project SHA-256 ";
    const char *fingerprint = strstr(r->output, prefix);
    if (fingerprint) {
      fingerprint += strlen(prefix);
      if (strspn(fingerprint, "0123456789abcdef") == 64) {
        echo_line(a, "if project.manifest['fingerprint'] != '%.64s':", fingerprint);
        echo_line(a, "    raise ValueError('The inspected project changed')");
      }
    }
    return;
  }
  echo_line(a, "project_source = %s", echo_str(a->model_path, q, sizeof q));
  echo_line(a, "project_settings = {'options': {}, 'parameters': {}, 'initial_conditions': {}}");
  for (int i = 0; i < count(a); i++)
    echo_line(a, "project_settings['%s'][%s] = %s", group(a, i),
              echo_str(name(a, i), q, sizeof q), echo_num(r->inputs[i], num, sizeof num));
  if (r->save) {
    echo_line(a, "from pathlib import Path");
    echo_line(a, "if not Path(project_file).exists():");
    echo_line(a, "    save_run(project_file, project_source, project_settings, project_run, sha256='%s')",
              r->digest);
    echo_line(a, "project = read_project(project_file)");
    echo_line(a, "project.verify(project_source, project_settings, project_run, sha256='%s')", r->digest);
  } else {
    echo_line(a, "step_check = check_run(project_source, project_settings, project_run, sha256='%s')",
              r->digest);
    echo_line(a, "print(step_check)");
  }
}

static bool drain(ProjectTask *r) {
  SDL_IOStream *stream = SDL_GetProcessOutput(r->worker);
  if (!stream) return false;
  while (r->used < sizeof r->output - 1) {
    size_t n = SDL_ReadIO(stream, r->output + r->used, sizeof r->output - 1 - r->used);
    if (!n) return true;
    if (memchr(r->output + r->used, 0, n)) return false;
    r->used += n;
    r->output[r->used] = 0;
  }
  return false;
}

void project_poll(App *a) {
  ProjectTask *r = a->project_task;
  if (!r) return;
  if (SDL_GetTicks() - r->started > 120000 || !drain(r)) {
    finish(a, true);
    message(a, false, "Project worker exceeded the time or output limit.");
    return;
  }
  int code;
  if (!SDL_WaitProcess(r->worker, false, &code)) return;
  if (!drain(r) || !r->used) message(a, false, "Project worker returned no usable report.");
  else if (code) message(a, false, r->output);
  else {
    if (echo_begin(a)) record(a, r);
    echo_end(a);
    char summary[4096];
    if (r->inspect) snprintf(summary, sizeof summary, "%s", r->output);
    else snprintf(summary, sizeof summary, "Run #%u%s\n%s", r->serial,
                  r->serial == a->run_serial ? "" : " (earlier run)", r->output);
    message(a, true, summary);
  }
  finish(a, false);
}

static void start(App *a, const char *action, const char *arg) {
  bool inspect = !strcmp(action, "inspect"), save = !strcmp(action, "save");
  char python[1100], absolute[3072] = "";
  bool launcher;
  if (a->project_task) {
    message(a, false, "Wait for the project worker or use study cancel.");
    return;
  }
  if (!inspect && !ready(a)) return;
  if (!inspect && (a->editor_dirty || a->editor_has_nul || !a->editor_disk)) {
    message(a, false, "Save and run the model before checking or packaging it.");
    return;
  }
  if (save || inspect) {
    size_t n = strlen(arg);
    if (n <= 7 || n >= 1536 || SDL_strcasecmp(arg + n - 7, ".xpplab")) {
      message(a, false, "Choose a file with the .xpplab extension.");
      return;
    }
    echo_abs_path(arg, absolute, sizeof absolute);
    if (strlen(absolute) >= sizeof ((ProjectTask *)0)->path) {
      message(a, false, "Project path too long.");
      return;
    }
  }
  if (!pyconsole_find_python(a, python, sizeof python, &launcher)) {
    message(a, false, "Choose Python with NumPy using 'python use PATH'.");
    return;
  }
  ProjectTask *r = calloc(1, sizeof *r);
  if (!r) {
    message(a, false, "Not enough memory to start the project worker.");
    return;
  }
  a->project_task = r;
  r->inspect = inspect;
  r->save = save;
  r->serial = a->run_serial;
  strcpy(r->path, absolute);
  if (!inspect && !make_request(a, r)) {
    finish(a, false);
    message(a, false, "Cannot stage the run. Check disk space and the limit of one million values.");
    return;
  }
  const char *args[9];
  int n = 0;
  args[n++] = python;
  if (launcher) args[n++] = "-3";
  args[n++] = "-c";
  args[n++] = "import sys; sys.path[:1] = [] if sys.path[:1] == [''] else sys.path[:1]; "
              "from xpplab.project import main; raise SystemExit(main())";
  args[n++] = inspect ? "inspect" : save ? "desktop-save" : "desktop-check";
  if (!inspect) args[n++] = r->request;
  if (inspect || save) args[n++] = r->path;
  args[n] = NULL;
  SDL_Environment *env = pyconsole_model_environment(a, python);
  SDL_PropertiesID props = SDL_CreateProperties();
  if (env && props) {
    SDL_SetPointerProperty(props, SDL_PROP_PROCESS_CREATE_ARGS_POINTER, (void *)args);
    SDL_SetPointerProperty(props, SDL_PROP_PROCESS_CREATE_ENVIRONMENT_POINTER, env);
    SDL_SetNumberProperty(props, SDL_PROP_PROCESS_CREATE_STDOUT_NUMBER, SDL_PROCESS_STDIO_APP);
    SDL_SetBooleanProperty(props, SDL_PROP_PROCESS_CREATE_STDERR_TO_STDOUT_BOOLEAN, true);
    r->worker = SDL_CreateProcessWithProperties(props);
  }
  SDL_DestroyProperties(props);
  if (env) SDL_DestroyEnvironment(env);
  if (!r->worker) {
    message(a, false, SDL_GetError());
    finish(a, false);
    return;
  }
  if (!inspect) {
    if (echo_begin(a)) echo_line(a, "project_run = sol");
    echo_end(a);
  }
  r->started = SDL_GetTicks();
  snprintf(a->project_message, sizeof a->project_message, "%s",
           inspect ? "Inspecting data without running the model..." : "Checking the recorded run...");
  if (a->batch || a->ephemeral)
    while (a->project_task) {
      project_poll(a);
      if (a->project_task) SDL_Delay(5);
    }
}

bool project_command(App *a, const char *action, const char *arg) {
  if (!strcmp(action, "projects") && !*arg) {
    a->show_workspace = a->reveal_projects = true;
    snprintf(a->focus, sizeof a->focus, "workspace");
    return true;
  }
  if (!strcmp(action, "pin")) pin(a, arg);
  else if (!strcmp(action, "diff") || !strcmp(action, "restore")) {
    char *end;
    long id = strtol(arg, &end, 10);
    if (*end || id < 1 || id > a->nfrozen || !a->frozen[id - 1].inputs ||
        !a->frozen[id - 1].diagnostics)
      message(a, false, "Choose a frozen single run by number, starting at 1.");
    else if (!strcmp(action, "diff")) compare(a, &a->frozen[id - 1]);
    else restore(a, a->frozen[id - 1].inputs);
  } else if (!strcmp(action, "cancel") && !*arg) project_cancel(a);
  else if (!strcmp(action, "save") || !strcmp(action, "inspect") ||
           (!strcmp(action, "check") && !*arg)) start(a, action, arg);
  else return false;
  a->show_workspace = a->reveal_projects = true;
  return true;
}
