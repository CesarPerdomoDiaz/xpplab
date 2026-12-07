#include <stdio.h>
#include <string.h>

#include "pyconsole.h"
#include "sbml_import.h"

static SDL_Process *importer;
static char output[4096], destination[1200];
static size_t used;
static const char *active_format;

bool model_import_start(App *app, const char *source, const char *target, bool point_cell) {
  char python[1100];
  bool launcher;
  if (importer || app->editor_dirty) {
    app_status(app, importer ? "A model import is already running."
                             : "Save or revert the current draft before importing.");
    return false;
  }
  if (strlen(target) >= sizeof destination) {
    app_status(app, "The ODE output path is too long.");
    return false;
  }
  if (!pyconsole_find_python(app, python, sizeof python, &launcher)) {
    app_status(app, "Choose a Python with %s installed.", point_cell ? "xpplab" : "xpplab[sbml]");
    app_log(app, "Use 'python use PATH' to choose the Python interpreter for conversion.");
    return false;
  }
  SDL_Environment *env = pyconsole_model_environment(app, python);
  SDL_PropertiesID props = SDL_CreateProperties();
  if (env && props) {
    const char *args[11];
    int n = 0;
    args[n++] = python;
    if (launcher) args[n++] = "-3";
    args[n++] = "-c";
    args[n++] = "from xpplab.sbml import main; raise SystemExit(main())";
    if (point_cell) {
      args[n++] = "--format";
      args[n++] = "neuroml-point-cell";
    }
    args[n++] = "--out";
    args[n++] = target;
    args[n++] = "--";
    args[n++] = source;
    args[n] = NULL;
    SDL_SetPointerProperty(props, SDL_PROP_PROCESS_CREATE_ARGS_POINTER, (void *)args);
    SDL_SetPointerProperty(props, SDL_PROP_PROCESS_CREATE_ENVIRONMENT_POINTER, env);
    SDL_SetNumberProperty(props, SDL_PROP_PROCESS_CREATE_STDOUT_NUMBER, SDL_PROCESS_STDIO_APP);
    SDL_SetBooleanProperty(props, SDL_PROP_PROCESS_CREATE_STDERR_TO_STDOUT_BOOLEAN, true);
    importer = SDL_CreateProcessWithProperties(props);
  }
  SDL_DestroyProperties(props);
  if (env) SDL_DestroyEnvironment(env);
  if (!importer) {
    app_log(app, "error: could not start the model converter: %s", SDL_GetError());
    return false;
  }
  snprintf(destination, sizeof destination, "%s", target);
  used = 0;
  output[0] = '\0';
  active_format = point_cell ? "NeuroML point cell" : "SBML";
  app_status(app, "Validating and converting %s…", active_format);
  return true;
}

static void read_import_output(void) {
  SDL_IOStream *stream = SDL_GetProcessOutput(importer);
  char bytes[1024];
  size_t count;
  while (stream && (count = SDL_ReadIO(stream, bytes, sizeof bytes))) {
    size_t capacity = sizeof output - 1;
    if (used + count > capacity) {
      memmove(output, output + used + count - capacity, capacity - count);
      used = capacity - count;
    }
    memcpy(output + used, bytes, count);
    used += count;
  }
  output[used] = '\0';
}

void model_import_poll(App *app) {
  if (!importer) return;
  read_import_output();
  int code;
  if (!SDL_WaitProcess(importer, false, &code)) return;
  read_import_output();
  SDL_DestroyProcess(importer);
  importer = NULL;
  if (code != 0) {
    app_log(app, "error: %s import failed. %s", active_format, output[0] ? output : "The Python process returned no diagnostics.");
    app_status(app, "%s import failed. See the log for diagnostics.", active_format);
    app->show_console = true;
  } else if (app->editor_dirty) {
    app_log(app, "Imported %s to %s. Open it after saving the current draft.", active_format, destination);
    app_status(app, "%s converted. The current draft still has unsaved changes.", active_format);
  } else if (app_open_quiet(app, destination, NULL)) {
    app->show_editor = true;
    snprintf(app->focus, sizeof app->focus, "editor");
    app_status(app, "%s converted. Inspect the ODE source, then run the model.", active_format);
  }
}

void model_import_stop(void) {
  if (!importer) return;
  /* The converter owns its exclusive output. Let it finish so that it can
   * discard partial output if validation or writing fails. */
  SDL_DestroyProcess(importer);
  importer = NULL;
}
