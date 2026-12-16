/* Grid and basin archives are validated by the same Python reader used by MCP. Only
   coordinates, result cells and a short diagnostic cross this boundary.
   The desktop never opens a model embedded in an archive. */
#include "study.h"
#include "file_utf8.h"
#include "pyconsole.h"

#include <SDL3/SDL.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct StudyReader {
  SDL_Process *worker;
  Uint64 started;
  size_t used;
  bool compare;
  /* 400 cells, up to 3 windows and 42 CSV columns per cell. */
  char path[STUDY_PATH], data[1024 * 1024];
} StudyReader;

const char *study_state(CellState state) {
  static const char *names[] = {"measured", "unresolved", "failed", "unrun", "consistent",
                                "incomplete_output", "unsampled", "pending", "no_targets",
                                "same", "value_changed", "label_changed", "status_changed",
                                "no_pair", "different_targets"};
  return state >= 0 && state < STUDY_STATES ? names[state] : "invalid";
}

static void error(App *a, const char *message) {
  snprintf(a->study_message, sizeof a->study_message, "%s", message);
  app_log(a, "error: study: %s", a->study_message);
}

static void finish_reader(App *a, bool cancel) {
  StudyReader *r = a->study_reader;
  if (!r) return;
  if (r->worker) {
    if (cancel) {
      SDL_KillProcess(r->worker, true);
      SDL_WaitProcess(r->worker, true, NULL);
    }
    SDL_DestroyProcess(r->worker);
  }
  free(r);
  a->study_reader = NULL;
}

void study_cancel(App *a) {
  finish_reader(a, true);
  snprintf(a->study_message, sizeof a->study_message, "Reading cancelled.");
}

static void free_view(StudyView *v) {
  while (v) {
    StudyView *next = v->original;
    free(v->csv);
    free(v);
    v = next;
  }
}

void study_back(App *a) {
  StudyView *current = a->study;
  if (a->study_reader || !current || !current->original) {
    error(a, "Open a comparison first and wait for it to finish.");
    return;
  }
  a->study = current->original;
  a->study->selected = current->selected;
  a->show_study = true;
  snprintf(a->focus, sizeof a->focus, "study");
  current->original = NULL;
  free_view(current);
  a->study_message[0] = 0;
  app_log(a, "Returned to the original study.");
}

void study_close(App *a) {
  finish_reader(a, true);
  free_view(a->study);
  a->study = NULL;
  a->show_study = false;
  a->study_message[0] = 0;
}

static bool split(char *line, char sep, char **fields, int count) {
  for (int i = 0; i < count; ++i) {
    fields[i] = line;
    char *end = strchr(line, sep);
    if (!end) return i + 1 == count;
    *end = 0;
    line = end + 1;
  }
  return false;
}

static bool number(const char *s, double *out) {
  char *end;
  *out = strtod(s, &end);
  return end != s && !*end && isfinite(*out);
}

static int index_of(const char *s) {
  char *end;
  long n = strtol(s, &end, 10);
  return end != s && !*end && n > 0 && n <= STUDY_MAX ? (int)n : 0;
}

static bool pop_line(char **next, char **fields, int count) {
  char *line = *next, *end = strchr(line, '\n');
  if (!end) return false;
  *end = 0;
  *next = end + 1;
  return split(line, '\t', fields, count);
}

static bool nonnegative(const char *text, int *out) {
  *out = index_of(text);
  return *out > 0 || !strcmp(text, "0");
}

static bool comparison(const char *text, int *out) {
  if (!strcmp(text, "-")) *out = -1;
  else if (!strcmp(text, "0")) *out = 0;
  else if (!strcmp(text, "1")) *out = 1;
  else return false;
  return true;
}

static bool copy_csv(StudyView *v, const char *csv) {
  const char *line = csv;
  for (int i = 0; i <= v->width * v->height; ++i) {
    const char *end = strchr(line, '\n');
    if (!end || end == line) return false;
    line = end + 1;
  }
  if (*line) return false;
  v->csv = malloc(strlen(csv) + 1);
  if (!v->csv) return false;
  strcpy(v->csv, csv);
  return true;
}

/* This summary precedes the full CSV. Keep field order independent of the
   CSV columns so that extra scientific evidence can be appended there. */
static bool decode_basin(StudyView *v, char **header, char *line) {
  if (!nonnegative(header[7], &v->stages) || v->stages > 3 ||
      !nonnegative(header[8], &v->targets) || !number(header[9], &v->dwell) ||
      !(v->dwell > 0)) return false;
  for (int i = 0; i < v->targets; ++i) {
    char *f[3];
    if (!pop_line(&line, f, 3) || !number(f[0], &v->target[i].x) ||
        !number(f[1], &v->target[i].y) || !number(f[2], &v->target[i].abscissa) ||
        !(v->target[i].abscissa < 0)) return false;
  }
  for (int i = 0; i < v->width * v->height; ++i) {
    char *f[9];
    StudyCell *c = &v->cell[i];
    if (!pop_line(&line, f, 9) || !number(f[0], &c->x) || !number(f[1], &c->y) ||
        !comparison(f[4], &c->step) || !comparison(f[5], &c->horizon)) return false;
    if ((i >= v->width && c->x != v->cell[i % v->width].x) ||
        (i % v->width && c->y != v->cell[i - 1].y)) return false;
    int state = 0;
    while (state < STUDY_STATES && strcmp(study_state((CellState)state), f[2])) state++;
    if (state >= PAIR_SAME || state == UNRUN || state == MEASURED) return false;
    c->state = (CellState)state;
    v->counts[state]++;
    v->changed_step += c->step == 1;
    v->changed_horizon += c->horizon == 1;
    c->value = NAN;
    if (state == CONSISTENT) {
      c->label = index_of(f[3]);
      if (!c->label || c->label > v->targets || v->stages != 3 ||
          c->step != 0 || c->horizon != 0) return false;
      v->target[c->label - 1].count++;
    } else if (f[3][0]) return false;
    for (int j = 0; j < 3; ++j) {
      const char *detail = f[6 + j];
      if ((j < v->stages) != (*detail != 0) || strlen(detail) >= sizeof c->stage[j]) return false;
      strcpy(c->stage[j], detail);
    }
  }
  return !strncmp(line, "start_", 6) && copy_csv(v, line);
}

static bool decode_comparison(StudyView *v, char *line) {
  StudyView *a = v->original;
  if (v->width != a->width || v->height != a->height || strcmp(v->x, a->x) ||
      strcmp(v->y, a->y) || strcmp(v->measure, a->basin ? "basin" : "grid")) return false;
  for (int i = 0; i < v->width * v->height; ++i) {
    char *f[6];
    StudyCell *c = &v->cell[i];
    if (!pop_line(&line, f, 6) || !number(f[0], &c->x) || !number(f[1], &c->y) ||
        c->x != a->cell[i].x || c->y != a->cell[i].y) return false;
    int state = PAIR_SAME;
    while (state < STUDY_STATES && strcmp(study_state((CellState)state), f[2])) state++;
    if (state == STUDY_STATES || (a->basin && state == VALUE_CHANGED) ||
        (!a->basin && (state == LABEL_CHANGED || state == OTHER_TARGETS))) return false;
    c->state = (CellState)state;
    v->counts[state]++;
    for (int j = 0; j < 2; ++j) {
      if (!*f[j+3] || strlen(f[j+3]) >= sizeof c->stage[j]) return false;
      strcpy(c->stage[j], f[j+3]);
    }
    c->value = NAN;
    if (!a->basin && (state == PAIR_SAME || state == VALUE_CHANGED)) {
      if (!number(f[5], &c->value)) return false;
    } else if (*f[5]) return false;
  }
  return !strncmp(line, "row,column,x(", 13) && copy_csv(v, line);
}

static bool decode(StudyView *v, char *data) {
  char *header[10], *reason = strchr(data, '\n');
  if (!reason) return false;
  *reason++ = 0;
  char *csv = strchr(reason, '\n');
  if (!csv) return false;
  *csv++ = 0;
  if (!split(data, '\t', header, 10) || strlen(header[1]) != 64 ||
      strspn(header[1], "0123456789abcdef") != 64) return false;
  v->basin = !strcmp(header[0], "XPPLAB-BASIN/1");
  if (v->original) {
    if (strcmp(header[0], "XPPLAB-COMPARE/1") ||
        strcmp(header[9], v->original->fingerprint)) return false;
  } else if (!v->basin && (strcmp(header[0], "XPPLAB-STUDY/1") ||
             !number(header[9], &v->transient))) return false;
  v->width = index_of(header[3]);
  v->height = index_of(header[4]);
  int count = v->width * v->height;
  if (v->width < 2 || v->height < 2 || count > STUDY_MAX) return false;
#define COPY(field, src) do {                                           \
    if (strlen(src) >= sizeof v->field) return false;                   \
    memcpy(v->field, src, strlen(src) + 1);                             \
  } while (0)
  COPY(fingerprint, header[1]);
  COPY(stop, header[2]);
  COPY(x, header[5]);
  COPY(y, header[6]);
  COPY(reason, reason);
  if (v->basin) return decode_basin(v, header, csv);
  COPY(measure, header[7]);
  COPY(variable, header[8]);
#undef COPY
  if (v->original) return decode_comparison(v, csv);
  const char *line = strchr(csv, '\n');
  if (!line || strncmp(csv, "row,column,x(", 13)) return false;
  line++;
  v->low = INFINITY;
  v->high = -INFINITY;
  for (int i = 0; i < count; ++i) {
    char row[192], *field[7];
    const char *end = strchr(line, '\n');
    if (!end || (size_t)(end - line) >= sizeof row) return false;
    memcpy(row, line, (size_t)(end - line));
    row[end - line] = 0;
    line = end + 1;
    if (!split(row, ',', field, 7) || index_of(field[0]) != i / v->width + 1 ||
        index_of(field[1]) != i % v->width + 1 || strcmp(field[6], header[9]) ||
        !number(field[2], &v->cell[i].x) || !number(field[3], &v->cell[i].y)) return false;
    int state = 0;
    while (state < STUDY_STATES && strcmp(study_state((CellState)state), field[4])) state++;
    if (state > UNRUN) return false;
    v->cell[i].state = (CellState)state;
    v->counts[state]++;
    if (state == MEASURED) {
      if (!number(field[5], &v->cell[i].value)) return false;
      v->low = fmin(v->low, v->cell[i].value);
      v->high = fmax(v->high, v->cell[i].value);
    } else {
      if (field[5][0]) return false;
      v->cell[i].value = NAN;
    }
  }
  return !*line && copy_csv(v, csv);
}

/* The path may now point to a later checkpoint. Refuse to export changed
   data during replay, even when Python runs with assertions disabled. */
static void echo_open(App *a) {
  char quoted[4 * STUDY_PATH + 8];
  StudyView *v = a->study;
  bool basin = v->original ? v->original->basin : v->basin;
  const char *reader = basin ? "read_basins" : "read_grid";
  const char *name = v->original ? "second" : "study";
  echo_line(a, "from xpplab.%s import %s", basin ? "basins" : "studies", reader);
  echo_line(a, "%s = %s(%s)", name, reader, echo_str(v->path, quoted, sizeof quoted));
  echo_line(a, "if %s.fingerprint != \"%s\":", name, v->fingerprint);
  echo_line(a, "    raise ValueError(\"The %s study changed after it was opened\")",
            basin ? "basin" : "grid");
  if (v->original) {
    echo_line(a, "from xpplab.studies import compare_cells");
    echo_line(a, "comparison = compare_cells(study, second)");
    echo_line(a, "print(comparison.summary)");
  }
}

static bool drain(StudyReader *r) {
  SDL_IOStream *output = SDL_GetProcessOutput(r->worker);
  if (!output) return false;
  for (;;) {
    size_t room = sizeof r->data - r->used - 1;
    if (!room) return false;
    size_t got = SDL_ReadIO(output, r->data + r->used, room);
    if (!got) return true;
    if (memchr(r->data + r->used, 0, got)) return false;
    r->used += got;
    r->data[r->used] = 0;
  }
}

void study_poll(App *a) {
  StudyReader *r = a->study_reader;
  if (!r) return;
  if (SDL_GetTicks() - r->started > 60000 || !drain(r)) {
    error(a, "The study reader timed out or exceeded its output limit.");
    finish_reader(a, true);
    return;
  }
  int code;
  if (!SDL_WaitProcess(r->worker, false, &code)) return;
  if (!drain(r)) {
    error(a, "The study reader returned too much data.");
  } else if (code != 0) {
    error(a, r->used ? r->data : "The study reader exited without a result.");
  } else {
    StudyView *v = calloc(1, sizeof *v);
    if (v && r->compare) v->original = a->study;
    if (v && decode(v, r->data)) {
      memcpy(v->path, r->path, sizeof v->path);
      if (v->original) v->selected = v->original->selected;
      else free_view(a->study);
      a->study = v;
      a->show_study = true;
      snprintf(a->focus, sizeof a->focus, "study");
      a->study_message[0] = 0;
      if (v->original) {
        app_log(a, "Comparison: %d equal pairs, %d changed values, %d changed labels, "
                   "%d changed statuses, %d without a pair, %d incomparable labels.",
                v->counts[PAIR_SAME], v->counts[VALUE_CHANGED], v->counts[LABEL_CHANGED],
                v->counts[STATUS_CHANGED], v->counts[NO_PAIR], v->counts[OTHER_TARGETS]);
        app_log(a, "  %s", v->reason);
      } else if (v->basin) {
        app_log(a, "Basins %s: %d consistent, %d unresolved, %d failed, %d incomplete, "
                   "%d unsampled, %d pending, %d without targets.",
                v->stop, v->counts[CONSISTENT], v->counts[UNRESOLVED], v->counts[FAILED_TRIAL],
                v->counts[INCOMPLETE_OUTPUT], v->counts[UNSAMPLED], v->counts[STUDY_PENDING],
                v->counts[NO_TARGETS]);
        app_log(a, "  Changed with step: %d. Changed with horizon: %d. %s",
                v->changed_step, v->changed_horizon, v->reason);
      } else {
        app_log(a, "Study %s: %d measured, %d unresolved, %d failed, %d unrun. %s",
                v->stop, v->counts[MEASURED], v->counts[UNRESOLVED],
                v->counts[FAILED_TRIAL], v->counts[UNRUN], v->reason);
      }
      if (echo_begin(a)) echo_open(a);
      echo_end(a);
    } else {
      free(v);
      error(a, "Could not read the study table. Check the Python package and archive.");
    }
  }
  finish_reader(a, false);
}

static bool start_reader(App *a, const char *path, bool wait, bool compare) {
  char python[1100], absolute[STUDY_PATH * 2 + 2];
  bool launcher;
  /* Keep the previous verified study on display if the next one fails. */
  finish_reader(a, true);
  a->study_message[0] = 0;
  a->show_workspace = a->reveal_study = true;
  if (!path || !*path || strlen(path) >= STUDY_PATH) {
    error(a, "Choose a study JSON file with a valid path.");
    return false;
  }
  echo_abs_path(path, absolute, sizeof absolute);
  if (strlen(absolute) >= STUDY_PATH) {
    error(a, "The absolute path is too long.");
    return false;
  }
  if (!pyconsole_find_python(a, python, sizeof python, &launcher)) {
    error(a, "Choose a Python with NumPy using 'python use PATH'.");
    return false;
  }
  StudyReader *r = calloc(1, sizeof *r);
  if (!r) {
    error(a, "Out of memory while starting the study reader.");
    return false;
  }
  a->study_reader = r;
  r->started = SDL_GetTicks();
  r->compare = compare;
  strcpy(r->path, absolute);
  const char *args[9];
  int n = 0;
  args[n++] = python;
  if (launcher) args[n++] = "-3";
  args[n++] = "-c";
  /* Avoid loading a Python module from the working directory. */
  args[n++] = "import sys; sys.path[:1] = [] if sys.path[:1] == [''] else sys.path[:1]; "
              "from xpplab._study_view import main; raise SystemExit(main())";
  args[n++] = r->path;
  if (compare) {
    args[n++] = a->study->path;
    args[n++] = a->study->fingerprint;
  }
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
    error(a, SDL_GetError());
    finish_reader(a, false);
    return false;
  }
  if (wait) {
    while (a->study_reader) {
      study_poll(a);
      if (a->study_reader) SDL_Delay(5);
    }
    return a->study != NULL && !a->study_message[0];
  }
  return true;
}

bool study_open(App *a, const char *path, bool wait) {
  return start_reader(a, path, wait, false);
}

bool study_compare(App *a, const char *path, bool wait) {
  if (a->study_reader || !a->study || a->study->original) {
    error(a, "Open the first study before comparing. Use study back to return to it.");
    return false;
  }
  return start_reader(a, path, wait, true);
}

void study_select(App *a, int row, int column) {
  StudyView *v = a->study;
  if (a->study_reader) {
    error(a, "Wait for the study reader or cancel it first.");
    return;
  }
  if (!v || row < 1 || column < 1 || row > v->height || column > v->width) {
    error(a, "Choose a valid row and column in an open study, starting at 1.");
    return;
  }
  int i = v->selected = (row - 1) * v->width + column - 1;
  char value[64] = "";
  if (v->cell[i].state == MEASURED)
    snprintf(value, sizeof value, " = %.17g", v->cell[i].value);
  app_log(a, "Study [%d,%d] %s=%.17g %s=%.17g %s%s", row, column,
          v->x, v->cell[i].x, v->y, v->cell[i].y, study_state(v->cell[i].state), value);
  if (v->original) {
    StudyCell *c = &v->cell[i];
    app_log(a, "  A: %s    B: %s", c->stage[0], c->stage[1]);
    if (isfinite(c->value)) app_log(a, "  B minus A: %.17g", c->value);
  } else if (v->basin) {
    StudyCell *c = &v->cell[i];
    if (c->label)
      app_log(a, "  Sink %d at (%.17g, %.17g)", c->label, v->target[c->label-1].x,
              v->target[c->label-1].y);
    for (int j = 0; j < v->stages; ++j)
      app_log(a, "  %s: %s", j == 0 ? "Baseline" : j == 1 ? "Half step" : "Longer", c->stage[j]);
  }
  if (echo_begin(a)) {
    echo_line(a, "cell = (%d, %d)", row - 1, column - 1);
    if (v->original) {
      echo_line(a, "print(comparison.rows[%d])", i);
    } else if (v->basin) {
      echo_line(a, "print(study.status[cell], study.labels[cell])");
      echo_line(a, "for stage in study.record['stages']:");
      echo_line(a, "    print(stage['name'], stage['cells'][%d])", i);
    } else {
      echo_line(a, "print(study.status[cell], study.values[cell])");
    }
  }
  echo_end(a);
  a->study_message[0] = 0;
}

void study_export(App *a, const char *path) {
  StudyView *v = a->study;
  if (a->study_reader) {
    error(a, "Wait for the study reader or cancel it first.");
    return;
  }
  if (!v || !path || !*path || strlen(path) >= STUDY_PATH) {
    error(a, "Open a study and enter a new CSV path.");
    return;
  }
  char absolute[STUDY_PATH * 2 + 2], quoted[4 * STUDY_PATH + 8];
  echo_abs_path(path, absolute, sizeof absolute);
  FILE *fp = strlen(absolute) < STUDY_PATH ? app_fopen_utf8(absolute, "wbx") : NULL;
  if (!fp) {
    error(a, "Choose a new CSV filename in a writable folder.");
    return;
  }
  size_t size = strlen(v->csv);
  bool ok = fwrite(v->csv, 1, size, fp) == size;
  if (fclose(fp) || !ok) {
    SDL_RemovePath(absolute);
    error(a, "The study CSV could not be written completely.");
    return;
  }
  if (echo_begin(a)) {
    echo_line(a, "%s.to_csv(%s)", v->original ? "comparison" : "study",
              echo_str(absolute, quoted, sizeof quoted));
  }
  echo_end(a);
  snprintf(a->study_message, sizeof a->study_message, "Saved %d cells to %.440s",
           v->width * v->height, absolute);
  app_log(a, "%s", a->study_message);
}
