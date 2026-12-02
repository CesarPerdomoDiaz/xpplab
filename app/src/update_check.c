#include <stdio.h>
#include <string.h>

#include <SDL3/SDL.h>

#include "ui.h"
#include "update_check.h"

#ifdef _WIN32
#include "update_handoff.h"
/* The helper verifies at most 128 KiB of notes and emits at most one
 * progress record per 512 KiB of the 128 MiB installer. */
enum { NOTES_SIZE = 128 << 10, RESPONSE_SIZE = NOTES_SIZE + (16 << 10) };
static SDL_Process *helper;
static char response[RESPONSE_SIZE], message[256];
static char version[40], fingerprint[65], notes[NOTES_SIZE + 1], location[1200];
static size_t length, progress_offset;
static bool staging, cancelling, startup_check;
static unsigned long long received, total;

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

static void start(const char *path, bool stage) {
  const char *const args[] = {path, "-desktop", "-installed", XPPS_VERSION,
                              stage ? "-stage" : NULL, version, "-fingerprint", fingerprint, NULL};
  length = progress_offset = 0;
  received = total = 0;
  staging = stage;
  cancelling = startup_check = false;
  location[0] = '\0';
  if (!stage) version[0] = fingerprint[0] = notes[0] = '\0';
  helper = SDL_CreateProcess(args, true);
  if (!helper) snprintf(message, sizeof message, "The update helper could not start.");
  else if (stage) snprintf(message, sizeof message, "Checking the selected release before downloading…");
  else snprintf(message, sizeof message, "Checking the stable update channel…");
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
  while (staging && !strncmp(response + progress_offset, "progress ", 9)) {
    char *line = response + progress_offset;
    char *newline = strchr(line, '\n');
    if (!newline) return length - progress_offset < 80;
    unsigned long long done, size;
    char extra;
    *newline = '\0';
    int fields = sscanf(line, "progress %llu %llu%c", &done, &size, &extra);
    *newline = '\n';
    if (fields != 2 || !size || size > (128ULL << 20) || done > size || done < received ||
        (total && size != total)) return false;
    received = done;
    total = size;
    progress_offset = (size_t)(newline - response) + 1;
    if (!cancelling) snprintf(message, sizeof message, "%s", done == size
      ? "Download finished. Verifying and saving the installer…" : "Downloading the installer…");
  }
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
  char *rest = response + progress_offset;
  const char *header = take_line(&rest);
  const char *status = take_line(&rest);
  const char *selected_version = take_line(&rest);
  const char *selected_fingerprint = take_line(&rest);
  if (!header || strcmp(header, "XPPLAB-UPDATE-2") || !status || !selected_version || !selected_fingerprint) {
    snprintf(message, sizeof message, "The update helper returned an invalid response.");
  } else if (!strcmp(status, "unconfigured")) {
    version[0] = fingerprint[0] = '\0';
    snprintf(message, sizeof message, "Authenticated update checks are disabled in this build.");
  } else if (!strcmp(status, "no_update")) {
    version[0] = fingerprint[0] = '\0';
    snprintf(message, sizeof message, "No newer stable release is available.");
  } else if (!strcmp(status, "cancelled")) {
    snprintf(message, sizeof message, "%s", staging ? "Installer download cancelled." : "Update check cancelled.");
  } else if (staging && !strcmp(status, "staged") && !strcmp(selected_version, version) &&
             !strcmp(selected_fingerprint, fingerprint) && *rest &&
             strlen(rest) < sizeof location && !strpbrk(rest, "\r\n")) {
    snprintf(location, sizeof location, "%s", rest);
    snprintf(message, sizeof message, "The XPP Lab %s installer was verified and staged.", version);
  } else if (!staging && !strcmp(status, "available") && selected_version[0] &&
             strlen(selected_version) < sizeof version &&
             strspn(selected_version, "0123456789.") == strlen(selected_version) &&
             strlen(selected_fingerprint) == 64 && strspn(selected_fingerprint, "0123456789abcdef") == 64 &&
             strlen(rest) <= NOTES_SIZE) {
    snprintf(version, sizeof version, "%s", selected_version);
    snprintf(fingerprint, sizeof fingerprint, "%s", selected_fingerprint);
    snprintf(notes, sizeof notes, "%s", rest);
    snprintf(message, sizeof message, "XPP Lab %s is available. Authenticated release notes follow.", version);
  } else {
    version[0] = fingerprint[0] = '\0';
    snprintf(message, sizeof message, "The update helper returned an invalid response.");
  }
}

static void request_cancel(void) {
  SDL_IOStream *in = SDL_GetProcessInput(helper);
  if (in && SDL_WriteIO(in, "C", 1) == 1) {
    cancelling = true;
    snprintf(message, sizeof message, "Cancelling the update operation…");
  }
}

static void stop_helper(void) {
  if (!helper) return;
  SDL_KillProcess(helper, true);
  SDL_DestroyProcess(helper);
  helper = NULL;
}

void update_check_cancel(void) {
  if (!helper) return;
  if (!cancelling) request_cancel();
  for (int attempt = 0; attempt < 50; ++attempt) {
    if (SDL_WaitProcess(helper, false, NULL)) {
      SDL_DestroyProcess(helper);
      helper = NULL;
      return;
    }
    (void)read_response();
    SDL_Delay(20);
  }
  stop_helper();
}

void update_check_poll(void) {
  int code;
  if (!helper) return;
  if (!read_response()) {
    stop_helper();
    version[0] = fingerprint[0] = '\0';
    snprintf(message, sizeof message, "The update helper returned an invalid response.");
    return;
  }
  if (!SDL_WaitProcess(helper, false, &code)) return;
  bool complete = read_response();
  SDL_DestroyProcess(helper);
  helper = NULL;
  if (complete && code == 0) show_response();
  else {
    version[0] = fingerprint[0] = '\0';
    snprintf(message, sizeof message, "%s", staging
      ? "Installer download or verification failed. Check the stable channel again."
      : "Update check failed. Check your connection and try again.");
  }
}

void update_check_startup(App *app) {
  char path[1200];
  char expected[40];
  if (!app->ephemeral && update_receipt(app->base_dir, XPPS_VERSION, expected, sizeof expected)) {
    if (!strcmp(expected, XPPS_VERSION))
      snprintf(message, sizeof message, "Update confirmed. XPP Lab %s is running.", XPPS_VERSION);
    else
      snprintf(message, sizeof message, "The update to %s did not complete. XPP Lab %s is running. "
               "Recheck the stable channel to retry.", expected, XPPS_VERSION);
    app_status(app, "%s", message);
    app_log(app, "%s", message);
    return;
  }
  if (!app->ephemeral && app->check_updates_at_startup &&
      helper_path(app, path, sizeof path)) {
    start(path, false);
    startup_check = helper != NULL;
  }
}

bool update_check_available(void) {
  return !helper && fingerprint[0];
}

void update_check_panel(App *app) {
  char path[1200];
  bool installed = helper_path(app, path, sizeof path);
  if (!installed && !helper) return;
  igBeginDisabled(!installed);
  if (igCheckbox("Check for updates on startup", &app->check_updates_at_startup) &&
      !app->check_updates_at_startup && helper && startup_check && !cancelling)
    request_cancel();
  igEndDisabled();
  igBeginDisabled(helper || !installed);
  if (igButton("Check stable channel", V2(0, 0))) start(path, false);
  if (fingerprint[0] && !location[0] && igButton("Download verified installer", V2(0, 0)))
    start(path, true);
  if (location[0]) {
    TextWrapped("Restarting closes this session. Save any plots, trajectories or scripts you want to keep.");
    if (app->editor_dirty) TextWrapped("Save or revert the model in the editor before installing.");
    igBeginDisabled(app->editor_dirty);
    if (igButton("Install and restart XPP Lab", V2(0, 0))) {
      if (update_install(app->editor_dirty, app->base_dir, XPPS_VERSION, version, location, notes, fingerprint))
        app->quit = true;
      else
        snprintf(message, sizeof message, "The installer could not be verified and started. "
                 "Check the stable channel again.");
    }
    igEndDisabled();
  }
  igEndDisabled();
  if (helper) {
    igBeginDisabled(cancelling);
    if (igButton("Cancel", V2(0, 0))) request_cancel();
    igEndDisabled();
    if (staging && total) igProgressBar((float)((double)received / (double)total), V2(-1, 0), NULL);
  }
  if (message[0]) TextWrapped(message);
  if (location[0]) TextWrapped(location);
  if (notes[0]) {
    if (igBeginChild_Str("update notes", V2(0, 8 * igGetTextLineHeightWithSpacing()),
                         ImGuiChildFlags_Borders, 0)) TextWrapped(notes);
    igEndChild();
  }
}
#else
void update_check_startup(App *app) { (void)app; }
bool update_check_available(void) { return false; }
void update_check_panel(App *app) { (void)app; }
void update_check_poll(void) {}
void update_check_cancel(void) {}
#endif
