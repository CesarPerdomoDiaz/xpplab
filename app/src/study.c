/* Grid archives are validated by the same Python reader used by MCP. Only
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
  char path[STUDY_PATH], data[65536];
} StudyReader;

const char *study_state(CellState state) {
  static const char *names[] = {"measured", "unresolved", "failed", "unrun"};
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

void study_close(App *a) {
  finish_reader(a, true);
  if (a->study) free(a->study->csv);
  free(a->study);
  a->study = NULL;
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

static bool decode(StudyView *v, char *data) {
  char *header[10], *reason = strchr(data, '\n');
  if (!reason) return false;
  *reason++ = 0;
  char *csv = strchr(reason, '\n');
  if (!csv) return false;
  *csv++ = 0;
  if (!split(data, '\t', header, 10) || strcmp(header[0], "XPPLAB-STUDY/1") ||
      strlen(header[1]) != 64 || strspn(header[1], "0123456789abcdef") != 64 ||
      !number(header[9], &v->transient)) return false;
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
  COPY(measure, header[7]);
  COPY(variable, header[8]);
  COPY(reason, reason);
#undef COPY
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
    if (state == STUDY_STATES) return false;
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
  if (*line) return false;
  v->csv = malloc(strlen(csv) + 1);
  if (!v->csv) return false;
  strcpy(v->csv, csv);
  return true;
}

/* The path may now point to a later checkpoint. Refuse to export changed
   data during replay, even when Python runs with assertions disabled. */
static void echo_open(App *a) {
  char quoted[4 * STUDY_PATH + 8];
  echo_line(a, "from xpplab.studies import read_grid");
  echo_line(a, "study = read_grid(%s)", echo_str(a->study->path, quoted, sizeof quoted));
  echo_line(a, "if study.fingerprint != \"%s\":", a->study->fingerprint);
  echo_line(a, "    raise ValueError(\"The grid study changed after it was opened\")");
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
    error(a, "The grid reader timed out or exceeded its output limit.");
    finish_reader(a, true);
    return;
  }
  int code;
  if (!SDL_WaitProcess(r->worker, false, &code)) return;
  if (!drain(r)) {
    error(a, "The grid reader returned too much data.");
  } else if (code != 0) {
    error(a, r->used ? r->data : "The grid reader exited without a result.");
  } else {
    StudyView *v = calloc(1, sizeof *v);
    if (v && decode(v, r->data)) {
      memcpy(v->path, r->path, sizeof v->path);
      a->study = v;
      a->study_message[0] = 0;
      app_log(a, "Study %s: %d measured, %d unresolved, %d failed, %d unrun. %s",
              v->stop, v->counts[MEASURED], v->counts[UNRESOLVED],
              v->counts[FAILED_TRIAL], v->counts[UNRUN], v->reason);
      if (echo_begin(a)) echo_open(a);
      echo_end(a);
    } else {
      free(v);
      error(a, "Could not read the study table. Check the Python package and archive.");
    }
  }
  finish_reader(a, false);
}

bool study_open(App *a, const char *path, bool wait) {
  char python[1100], absolute[STUDY_PATH * 2 + 2];
  bool launcher;
  study_close(a);
  a->show_workspace = a->reveal_study = true;
  if (!path || !*path || strlen(path) >= STUDY_PATH) {
    error(a, "Choose a grid JSON file with a valid path.");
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
  strcpy(r->path, absolute);
  const char *args[7];
  int n = 0;
  args[n++] = python;
  if (launcher) args[n++] = "-3";
  args[n++] = "-c";
  /* Avoid loading a Python module from the working directory. */
  args[n++] = "import sys; sys.path[:1] = [] if sys.path[:1] == [''] else sys.path[:1]; "
              "from xpplab._study_view import main; raise SystemExit(main())";
  args[n++] = r->path;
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
    return a->study != NULL;
  }
  return true;
}

void study_select(App *a, int row, int column) {
  StudyView *v = a->study;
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
  if (echo_begin(a)) {
    echo_line(a, "cell = (%d, %d)", row - 1, column - 1);
    echo_line(a, "print(study.status[cell], study.values[cell])");
  }
  echo_end(a);
  a->study_message[0] = 0;
}

void study_export(App *a, const char *path) {
  StudyView *v = a->study;
  if (!v || !path || !*path || strlen(path) >= STUDY_PATH) {
    error(a, "Open a grid study and enter a new CSV path.");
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
    echo_line(a, "study.to_csv(%s)", echo_str(absolute, quoted, sizeof quoted));
  }
  echo_end(a);
  snprintf(a->study_message, sizeof a->study_message, "Saved %d cells to %.440s",
           v->width * v->height, absolute);
  app_log(a, "%s", a->study_message);
}
