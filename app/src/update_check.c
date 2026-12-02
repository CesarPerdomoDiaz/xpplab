#include <stdio.h>
#include <string.h>

#include <SDL3/SDL.h>

#include "ui.h"
#include "update_check.h"

#ifdef _WIN32
/* The helper verifies at most 128 KiB of notes, plus three protocol lines. */
enum { RESPONSE_SIZE = (128 << 10) + 256 };
static SDL_Process *helper;
static char response[RESPONSE_SIZE], message[256];
static const char *notes;
static size_t length;

static bool package_path(const App *app, const char *file, char *path, size_t capacity) {
  int written = snprintf(path, capacity, "%s%s", app->base_dir, file);
  SDL_PathInfo info;
  return written >= 0 && (size_t)written < capacity && SDL_GetPathInfo(path, &info) &&
         info.type == SDL_PATHTYPE_FILE;
}

static bool helper_path(const App *app, char *path, size_t capacity) {
  return package_path(app, "Uninstall.exe", path, capacity) &&
         package_path(app, "xpplab-update.exe", path, capacity);
}

static void start(const char *path) {
  const char *const args[] = {path, "-desktop-check", "-installed", XPPS_VERSION, NULL};
  length = 0;
  notes = NULL;
  helper = SDL_CreateProcess(args, true);
  snprintf(message, sizeof message, "%s", helper ? "Checking the stable update channel…"
                                                  : "The update helper could not start.");
}

static bool read_response(void) {
  SDL_IOStream *out = SDL_GetProcessOutput(helper);
  char buffer[4096];
  size_t count;
  if (!out) return false;
  while ((count = SDL_ReadIO(out, buffer, sizeof buffer)) > 0) {
    if (count >= sizeof response - length || memchr(buffer, '\0', count)) return false;
    memcpy(response + length, buffer, count);
    length += count;
  }
  response[length] = '\0';
  return true;
}

static char *take_line(char **next) {
  char *line = *next;
  char *newline = strchr(line, '\n');
  if (!newline) return NULL;
  *newline = '\0';
  *next = newline + 1;
  return line;
}

static void show_response(void) {
  char *rest = response;
  const char *header = take_line(&rest), *status = take_line(&rest), *version = take_line(&rest);
  if (!header || strcmp(header, "XPPLAB-UPDATE-1") || !status || !version) {
    snprintf(message, sizeof message, "The update helper returned an invalid response.");
  } else if (!strcmp(status, "unconfigured")) {
    snprintf(message, sizeof message, "Authenticated update checks are disabled in this build.");
  } else if (!strcmp(status, "no_update")) {
    snprintf(message, sizeof message, "No newer stable release is available.");
  } else if (!strcmp(status, "available") && version[0] && strlen(version) < 40 &&
             strspn(version, "0123456789.") == strlen(version)) {
    snprintf(message, sizeof message, "XPP Lab %s is available. Authenticated release notes follow.", version);
    notes = rest;
  } else {
    snprintf(message, sizeof message, "The update helper returned an invalid response.");
  }
}

void update_check_cancel(void) {
  if (!helper) return;
  SDL_KillProcess(helper, true);
  SDL_DestroyProcess(helper);
  helper = NULL;
  snprintf(message, sizeof message, "Update check cancelled.");
}

void update_check_poll(void) {
  int code;
  if (!helper) return;
  if (!read_response()) {
    update_check_cancel();
    snprintf(message, sizeof message, "The update helper returned an invalid response.");
    return;
  }
  if (!SDL_WaitProcess(helper, false, &code)) return;
  bool complete = read_response();
  SDL_DestroyProcess(helper);
  helper = NULL;
  if (complete && code == 0) show_response();
  else snprintf(message, sizeof message, "Update check failed. Check your connection and try again.");
}

void update_check_panel(App *app) {
  char path[1200];
  bool installed = helper_path(app, path, sizeof path);
  if (!installed && !helper) return;
  igBeginDisabled(helper || !installed);
  if (igButton("Check stable channel", V2(0, 0))) start(path);
  igEndDisabled();
  if (helper) {
    igSameLine(0, -1);
    if (igButton("Cancel check", V2(0, 0))) update_check_cancel();
  }
  if (message[0]) TextWrapped(message);
  if (notes && *notes) {
    if (igBeginChild_Str("update notes", V2(0, 8 * igGetTextLineHeightWithSpacing()),
                         ImGuiChildFlags_Borders, 0)) TextWrapped(notes);
    igEndChild();
  }
}
#else
void update_check_panel(App *app) { (void)app; }
void update_check_poll(void) {}
void update_check_cancel(void) {}
#endif
