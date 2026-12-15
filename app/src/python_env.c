/* Shared interpreter selection for the console, importers and the
   read-only study viewer, including xpplab-batch. */
#include "pyconsole.h"
#include "pyfetch.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- Finding a Python ------------------------------------------------------------ */

bool pyconsole_is_file(const char *p) {
  SDL_PathInfo info;
  return SDL_GetPathInfo(p, &info) && info.type == SDL_PATHTYPE_FILE;
}

/* The user's choice, $XPPLAB_PYTHON, else XPP Lab's own once fetched, else
   the first python on PATH (on Windows pythonw.exe, which opens no console
   window), else the py launcher. */
bool pyconsole_find_python(App *a, char *out, size_t len, bool *launcher) {
  const char *env = getenv("XPPLAB_PYTHON"), *path = getenv("PATH");
#ifdef _WIN32
  static const char *names[] = {"pythonw.exe", "python.exe"};
  const char sep = ';';
#else
  static const char *names[] = {"python3", "python"};
  const char sep = ':';
#endif
  char dir[1024], cand[1100];
  const char *p, *e;
  size_t k;
  *launcher = false;
  if (a->python[0]) {
    snprintf(out, len, "%s", a->python);
    return true;
  }
  if (env && *env) {
    snprintf(out, len, "%s", env);
    return true;
  }
  if (pyfetch_python(out, len)) return true;
  for (p = path; p && *p; p = *e ? e + 1 : e) {
    e = strchr(p, sep);
    if (!e) e = p + strlen(p);
    snprintf(dir, sizeof dir, "%.*s", (int)(e - p), p);
    if (!dir[0] || strstr(dir, "WindowsApps")) continue; /* the Store's stub */
    for (k = 0; k < sizeof names / sizeof names[0]; k++) {
      snprintf(cand, sizeof cand, "%s/%s", dir, names[k]);
      if (pyconsole_is_file(cand)) {
        snprintf(out, len, "%s", cand);
        return true;
      }
    }
  }
#ifdef _WIN32
  {
    const char *win = getenv("SystemRoot");
    snprintf(cand, sizeof cand, "%s/py.exe", win ? win : "C:/Windows");
    if (pyconsole_is_file(cand)) {
      snprintf(out, len, "%s", cand);
      *launcher = true;
      return true;
    }
  }
#endif
  return false;
}

/* The app's environment, for the child. Handed over whole
   (SDL_CreateEnvironment(true)), CreateProcess refused it in the app with
   "cannot find the file specified"; copied variable by variable, leaving
   out names without a value and those starting with '=' (Windows' folder
   of each drive), it is accepted. */
SDL_Environment *pyconsole_environment(void) {
  SDL_Environment *env = SDL_CreateEnvironment(false);
  char **vars = SDL_GetEnvironmentVariables(SDL_GetEnvironment());
  int i;
  for (i = 0; vars && vars[i]; i++) {
    char name[512];
    const char *eq = strchr(vars[i], '=');
    if (!eq || eq == vars[i] || !eq[1] || (size_t)(eq - vars[i]) >= sizeof name) continue;
    snprintf(name, sizeof name, "%.*s", (int)(eq - vars[i]), vars[i]);
    SDL_SetEnvironmentVariable(env, name, eq + 1, true);
  }
  SDL_free(vars);
  return env;
}

/* An interpreter inside the folder of XPP Lab's own Python. */
bool pyconsole_is_ours(const char *exe) {
  char dir[1100];
  pyfetch_folder(dir, sizeof dir);
  return dir[0] && SDL_strncasecmp(exe, dir, strlen(dir)) == 0;
}

SDL_Environment *pyconsole_model_environment(const App *a, const char *python) {
  char pp[4200];
  bool ours = pyconsole_is_ours(python);
  const char *old = ours ? NULL : getenv("PYTHONPATH");
#ifdef _WIN32
  const char *separator = ";";
#else
  const char *separator = ":";
#endif
  snprintf(pp, sizeof pp, "%spython%s%s", a->base_dir, old && *old ? separator : "", old ? old : "");
  SDL_Environment *env = pyconsole_environment();
  if (!env) return NULL;
  SDL_SetEnvironmentVariable(env, "PYTHONPATH", pp, true);
  if (ours) {
    SDL_UnsetEnvironmentVariable(env, "PYTHONHOME");
    SDL_SetEnvironmentVariable(env, "PYTHONNOUSERSITE", "1", true);
  }
  SDL_SetEnvironmentVariable(env, "XPPLAB_ENGINE", a->engine_path, true);
  SDL_SetEnvironmentVariable(env, "PYTHONIOENCODING", "utf-8", true);
  SDL_SetEnvironmentVariable(env, "PYTHONUNBUFFERED", "1", true);
  return env;
}
