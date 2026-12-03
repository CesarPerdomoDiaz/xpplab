/* Installed trajectory analyses. Discovery reads distribution metadata in the
   selected Python. Each explicit run gets an immutable copy of the plotted
   run and a separate worker process. Packages have the user's permissions. */
#include "toolboxes.h"
#include "file_utf8.h"
#include "pyconsole.h"
#include "ui.h"

#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { TOOLBOX_MAX_INPUTS = 16, TOOLBOX_MAX_ENTRIES = 128 };
typedef struct {
  char *id, *package, *version, *url, *reason;
  char *name[TOOLBOX_MAX_INPUTS], *type[TOOLBOX_MAX_INPUTS];
  int inputs;
} Tool;

static Tool tools[TOOLBOX_MAX_ENTRIES];
static int count, selected = -1;
static char *catalog;
static char value[TOOLBOX_MAX_INPUTS][APP_NAME_LEN], argument[TOOLBOX_MAX_INPUTS][2 * APP_NAME_LEN + 2];
static char output[65536], status[512], input_path[1200], result_path[1200], model[1024];
static size_t used;
static unsigned run_serial;
static bool listing, cancelled, truncated;
static SDL_Process *worker;

static void cleanup_files(void) {
  if (*input_path) SDL_RemovePath(input_path);
  if (*result_path) SDL_RemovePath(result_path);
  input_path[0] = result_path[0] = 0;
}

void toolbox_stop(void) {
  if (worker) {
    SDL_KillProcess(worker, true);
    SDL_WaitProcess(worker, true, NULL);
    SDL_DestroyProcess(worker);
    worker = NULL;
  }
  cleanup_files();
  free(catalog);
  catalog = NULL;
}

static void report(App *a, const char *text, bool error) {
  snprintf(status, sizeof status, "%s", text);
  app_log(a, "%s%s", error ? "error: toolbox: " : "Toolbox: ", status);
}

static bool start(App *a, bool list) {
  const char *args[2 * TOOLBOX_MAX_INPUTS + 20];
  char python[1100];
  bool launcher;
  int n = 0;
  if (!pyconsole_find_python(a, python, sizeof python, &launcher)) {
    report(a, "Choose a Python interpreter in the Workspace.", true);
    return false;
  }
  args[n++] = python;
  if (launcher) args[n++] = "-3";
  args[n++] = "-m";
  args[n++] = "xpplab.toolbox";
  if (list) {
    args[n++] = "list";
    args[n++] = "--native";
  } else {
    Tool *t = &tools[selected];
    args[n++] = "run";
    args[n++] = t->id;
    args[n++] = "--expect";
    args[n++] = t->package;
    args[n++] = t->version;
    args[n++] = "--trajectory";
    args[n++] = input_path;
    args[n++] = "--native-table";
    args[n++] = result_path;
    for (int i = 0; i < t->inputs; i++) {
      snprintf(argument[i], sizeof argument[i], "%s=%s", t->name[i], value[i]);
      args[n++] = "--arg";
      args[n++] = argument[i];
    }
  }
  args[n] = NULL;
  SDL_Environment *env = pyconsole_model_environment(a, python);
  SDL_PropertiesID props = SDL_CreateProperties();
  if (env && props) {
    SDL_SetPointerProperty(props, SDL_PROP_PROCESS_CREATE_ARGS_POINTER, (void *)args);
    SDL_SetPointerProperty(props, SDL_PROP_PROCESS_CREATE_ENVIRONMENT_POINTER, env);
    SDL_SetNumberProperty(props, SDL_PROP_PROCESS_CREATE_STDOUT_NUMBER, SDL_PROCESS_STDIO_APP);
    SDL_SetBooleanProperty(props, SDL_PROP_PROCESS_CREATE_STDERR_TO_STDOUT_BOOLEAN, true);
    worker = SDL_CreateProcessWithProperties(props);
  }
  SDL_DestroyProperties(props);
  if (env) SDL_DestroyEnvironment(env);
  if (!worker) {
    report(a, SDL_GetError(), true);
    return false;
  }
  used = 0;
  output[0] = 0;
  listing = list;
  cancelled = truncated = false;
  snprintf(status, sizeof status, "%s", list ? "Reading installed manifests..." : "Running analysis...");
  return true;
}

static void select_tool(App *a, int index) {
  selected = index;
  memset(value, 0, sizeof value);
  if (index < 0) return;
  Tool *t = &tools[index];
  for (int i = 0; i < t->inputs; i++) {
    const char *v = "0";
    if (!strcmp(t->type[i], "boolean")) v = "true";
    if (!strcmp(t->type[i], "column")) v = a->have_traj && a->traj.ncols > 1 ? a->traj.names[1] : "";
    snprintf(value[i], sizeof value[i], "%s", v);
  }
}

/* Delimited metadata only, never Python source. Keep empty fields. */
static char *part(char **text, char delim) {
  char *field = *text;
  if (field) {
    char *end = strchr(field, delim);
    *text = end ? end + 1 : NULL;
    if (end) *end = 0;
  }
  return field;
}

static void read_catalog(App *a) {
  free(catalog);
  catalog = malloc(used + 1);
  count = 0;
  select_tool(a, -1);
  if (!catalog) { report(a, "Cannot allocate the toolbox list.", true); return; }
  memcpy(catalog, output, used + 1);
  char *rest = catalog, *line;
  while ((line = part(&rest, '\n')) && *line) {
    char *cr = strchr(line, '\r');
    if (cr) *cr = 0;
    if (count == TOOLBOX_MAX_ENTRIES) { report(a, "Too many installed toolbox entries.", true); return; }
    Tool *t = &tools[count];
    memset(t, 0, sizeof *t);
    t->id = part(&line, '\t');
    t->package = part(&line, '\t');
    t->version = part(&line, '\t');
    t->url = part(&line, '\t');
    t->reason = part(&line, '\t');
    if (!line || !t->reason) { report(a, "Invalid discovery response.", true); return; }
    while (line && *line) {
      char *input = part(&line, ' ');
      char *name = part(&input, '=');
      if (!input || strlen(name) >= APP_NAME_LEN || t->inputs == TOOLBOX_MAX_INPUTS) {
        t->reason = "Use the CLI for these inputs.";
        break;
      }
      t->name[t->inputs] = name;
      t->type[t->inputs++] = input;
    }
    count++;
  }
  select_tool(a, count ? 0 : -1);
  snprintf(status, sizeof status, "%d installed toolbox entries.", count);
  app_log(a, "%s", status);
  for (int i = 0; i < count; i++)
    app_log(a, "  %s (%s %s) %s", tools[i].id, tools[i].package, tools[i].version, tools[i].reason);
}

static bool temp_file(char *out, size_t size, const char *suffix) {
  char *pref = app_pref_dir();
  if (!pref) return false;
  int n = snprintf(out, size, "%stoolbox-%08x-%08x.%s", pref, SDL_rand_bits(), SDL_rand_bits(), suffix);
  SDL_free(pref);
  FILE *f = n >= 0 && (size_t)n < size ? app_fopen_utf8(out, "wbx") : NULL;
  if (!f) { out[0] = 0; return false; }
  return fclose(f) == 0;
}

static void run_tool(App *a) {
  if (selected < 0) {
    report(a, "Select an installed trajectory toolbox.", true);
    return;
  }
  if (*tools[selected].reason) {
    report(a, tools[selected].reason, true);
    return;
  }
  if (!a->have_traj) {
    report(a, "Open a model and run it to supply a stored trajectory.", true);
    return;
  }
  if (!temp_file(input_path, sizeof input_path, "csv") ||
      !temp_file(result_path, sizeof result_path, "bin") ||
      !app_write_table(a, input_path, &a->traj)) {
    cleanup_files();
    report(a, "Could not save an input trajectory for the worker.", true);
    return;
  }
  run_serial = a->run_serial;
  snprintf(model, sizeof model, "%s", a->model_path);
  if (!start(a, false)) cleanup_files();
}

static bool read_result(Trajectory *r) {
  SDL_PathInfo file;
  FILE *f = app_fopen_utf8(result_path, "rb");
  uint32_t shape[2];
  bool ok = f && fread(shape, sizeof shape, 1, f) == 1 && shape[0] > 0 &&
            shape[0] <= INT_MAX && shape[1] >= 2 && shape[1] <= 256 &&
            SDL_GetPathInfo(result_path, &file) &&
            file.size == sizeof shape + (uint64_t)shape[1] *
                         (APP_NAME_LEN + (uint64_t)shape[0] * sizeof(double));
  if (ok) {
    r->nrows = (int)shape[0];
    r->ncols = (int)shape[1];
    r->names = calloc(shape[1], sizeof *r->names);
    r->cols = calloc(shape[1], sizeof *r->cols);
    ok = r->cols && r->names && fread(r->names, APP_NAME_LEN, shape[1], f) == shape[1];
  }
  for (int j = 0; ok && j < r->ncols; j++) {
    r->cols[j] = calloc((size_t)r->nrows, sizeof(double));
    ok = memchr(r->names[j], 0, APP_NAME_LEN) && r->cols[j] &&
         fread(r->cols[j], sizeof(double), (size_t)r->nrows, f) == (size_t)r->nrows;
  }
  if (ok) ok = fgetc(f) == EOF && !ferror(f);
  if (f) fclose(f);
  if (!ok) app_free_trajectory(r);
  return ok;
}

static void publish_table(App *a) {
  if (strcmp(model, a->model_path) || run_serial != a->run_serial || a->an.tool != AN_TOOLBOX) {
    report(a, "The model, analysis or stored run changed. Run the toolbox again.", true);
    return;
  }
  Trajectory r = {0};
  if (!read_result(&r)) { report(a, "The worker returned an invalid table.", true); return; }
  app_free_trajectory(&a->an.res);
  a->an.res = r;
  a->an.have = a->an.refit = true;
  a->an.res_tool = AN_TOOLBOX;
  a->an.show_col = 1;
  Tool *t = &tools[selected];
  snprintf(a->an.summary, sizeof a->an.summary, "%s %s, %d rows", t->package, t->version, r.nrows);
  report(a, a->an.summary, false);
  if (echo_begin(a)) {
    char id[256], pkg[512], version[256], args[8192] = "", escaped[400];
    for (int i = 0; i < t->inputs; i++)
      snprintf(args + strlen(args), sizeof args - strlen(args), "%s%s", i ? ", " : "",
               echo_str(argument[i], escaped, sizeof escaped));
    echo_line(a, "from xpplab.toolbox import apply as apply_toolbox");
    echo_line(a, "result = apply_toolbox(m, identifier=%s, distribution=%s, version=%s, xpplab_version='%s', arguments=[%s])",
              echo_str(t->id, id, sizeof id), echo_str(t->package, pkg, sizeof pkg),
              echo_str(t->version, version, sizeof version), XPPS_VERSION, args);
    snprintf(a->echo.table, sizeof a->echo.table, "result");
  }
  echo_end(a);
}

static void drain(void) {
  SDL_IOStream *stream = SDL_GetProcessOutput(worker);
  char bytes[2048];
  size_t n;
  while (stream && (n = SDL_ReadIO(stream, bytes, sizeof bytes))) {
    size_t take = n < sizeof output - used ? n : sizeof output - used - 1;
    memcpy(output + used, bytes, take);
    used += take;
    output[used] = 0;
    if (take != n) truncated = true;
  }
}

void toolbox_poll(App *a) {
  int rc;
  if (!worker) return;
  drain();
  if (!SDL_WaitProcess(worker, false, &rc)) return;
  drain();
  SDL_DestroyProcess(worker);
  worker = NULL;
  if (cancelled) report(a, "Cancelled.", false);
  else if (rc) report(a, *output ? output : "Worker exited without a result.", true);
  else if (listing && truncated) report(a, "Installed toolbox list is too large.", true);
  else if (listing) read_catalog(a);
  else publish_table(a);
  cleanup_files();
}

static void cancel(void) {
  if (worker && SDL_KillProcess(worker, true)) cancelled = true;
}

void toolbox_controls(App *a) {
  if (worker) {
    igTextUnformatted(status, NULL);
    if (Button("Cancel")) cancel();
    return;
  }
  if (Button("Find installed toolboxes")) start(a, true);
  if (Button("Reference packages")) app_command(a, "doc toolbox");
  if (*status) TextWrapped(status);
  if (!count) return;
  igSetNextItemWidth(-1);
  if (igBeginCombo("##toolbox", selected >= 0 ? tools[selected].id : "Choose toolbox", 0)) {
    for (int k = 0; k < count; k++) {
      igPushID_Int(k);
      if (igSelectable_Bool(tools[k].id, k == selected, 0, V2(0, 0))) select_tool(a, k);
      igPopID();
    }
    igEndCombo();
  }
  if (selected < 0) return;
  Tool *t = &tools[selected];
  igTextWrapped("%s %s", t->package, t->version);
  if (*t->url) TextWrapped(t->url);
  if (*t->reason) { TextWrapped(t->reason); return; }
  for (int i = 0; i < t->inputs; i++) {
    igPushID_Int(i);
    if (!strcmp(t->type[i], "column")) {
      if (igBeginCombo(t->name[i], value[i], 0)) {
        for (int k = 0; k < a->traj.ncols; k++)
          if (igSelectable_Bool(a->traj.names[k], !strcmp(value[i], a->traj.names[k]), 0, V2(0, 0)))
            snprintf(value[i], sizeof value[i], "%s", a->traj.names[k]);
        igEndCombo();
      }
    } else if (!strcmp(t->type[i], "boolean")) {
      bool checked = !strcmp(value[i], "true");
      if (igCheckbox(t->name[i], &checked)) strcpy(value[i], checked ? "true" : "false");
    } else {
      igInputText(t->name[i], value[i], sizeof value[i], ImGuiInputTextFlags_CharsScientific, NULL, NULL);
    }
    igPopID();
  }
  TextWrapped("Run activates this Python package with your user permissions.");
  if (!a->have_traj) igTextDisabled("Run a model to provide trajectory data.");
  igBeginDisabled(!a->have_traj);
  if (Button("Activate and run")) run_tool(a);
  igEndDisabled();
  if (a->an.have && a->an.res_tool == AN_TOOLBOX && Button("Export result..."))
    ui_dialog_analysis_table(a);
}

void toolbox_command(App *a, char *rest) {
  char *word = strtok(rest, " \t");
  if (word && !strcmp(word, "cancel")) { cancel(); return; }
  if (word && !strcmp(word, "status")) { app_log(a, "%s", status); return; }
  a->an.tool = AN_TOOLBOX;
  a->show_analysis = true;
  snprintf(a->focus, sizeof a->focus, "analysis");
  if (!word) return;
  if (worker) { report(a, "A worker is already running.", true); return; }
  if (!strcmp(word, "list")) { start(a, true); return; }
  if (strcmp(word, "run")) { report(a, "Use toolbox list, run ID NAME=VALUE ..., status or cancel.", true); return; }
  char *id = strtok(NULL, " \t");
  int index = -1;
  for (int k = 0; id && k < count; k++) if (!strcmp(tools[k].id, id)) index = k;
  if (index < 0) { report(a, "Discover installed toolboxes before selecting an identifier.", true); return; }
  select_tool(a, index);
  Tool *t = &tools[index];
  bool supplied[TOOLBOX_MAX_INPUTS] = {false};
  while ((word = strtok(NULL, " \t"))) {
    char *raw = strchr(word, '=');
    int i;
    if (raw) *raw++ = 0;
    for (i = 0; i < t->inputs && strcmp(word, t->name[i]); i++) {}
    if (!raw || i == t->inputs || supplied[i] || strlen(raw) >= sizeof value[i]) {
      report(a, "Invalid or repeated toolbox argument.", true);
      return;
    }
    supplied[i] = true;
    snprintf(value[i], sizeof value[i], "%s", raw);
  }
  for (int i = 0; i < t->inputs; i++) if (!supplied[i]) {
    report(a, "Supply every declared input as NAME=VALUE.", true);
    return;
  }
  run_tool(a);
}
