/* Scripted SDL events through the desktop's actual backend, ImGui widgets and
   shortcut handlers. On the Mac runner this uses Cocoa and the native modifier
   profile. Physical keyboard, IME and system-reserved shortcuts require a user. */
#include "gui_backend.h"
#include "ui.h"

#include <stdio.h>
#include <string.h>

static App app;
static SDL_WindowID window_id;
static int classic_runs, shortcut_runs, palettes, failures;
static char editor[64];

void app_command(App *a, const char *command) {
  (void)a;
  if (!strcmp(command, "run")) classic_runs++;
}

void app_status(App *a, const char *fmt, ...) { (void)a; (void)fmt; }

static void check(bool result, const char *description) {
  if (!result) {
    fprintf(stderr, "FAIL: %s\n", description);
    failures++;
  }
}

static void key(SDL_Keycode symbol, SDL_Scancode location, SDL_Keymod mods, bool down) {
  SDL_Event ev = {0};
  ev.type = down ? SDL_EVENT_KEY_DOWN : SDL_EVENT_KEY_UP;
  ev.key.windowID = window_id;
  ev.key.key = symbol;
  ev.key.scancode = location;
  ev.key.mod = mods;
  ev.key.down = down;
  gui_backend_process_event(&ev);
}

static void frame(bool select_editor) {
  gui_backend_new_frame();
  igNewFrame();
  if (ui_run_shortcut()) shortcut_runs++;
  if (ui_shortcut(ImGuiMod_Ctrl | ImGuiMod_Shift | ImGuiKey_P)) palettes++;
  ui_classic_keys(&app);
  igBegin("Workspace", NULL, 0);
  if (select_editor) igSetKeyboardFocusHere(0);
  igInputText("Editor", editor, sizeof editor, 0, NULL, NULL);
  igEnd();
  igRender();
}

static void chord(SDL_Keycode symbol, SDL_Scancode location, SDL_Keymod mods) {
  key(symbol, location, mods, true);
  frame(false);
  key(symbol, location, SDL_KMOD_NONE, false);
  frame(false);
}

static void letters(bool with_text) {
  /* The SDL key symbols are I and G on this simulated layout. The physical
     locations are different. Both presses arrive before the first frame. */
  key(SDLK_I, SDL_SCANCODE_U, SDL_KMOD_NONE, true);
  key(SDLK_G, SDL_SCANCODE_H, SDL_KMOD_NONE, true);
  if (with_text) {
    SDL_Event ev = {0};
    ev.type = SDL_EVENT_TEXT_INPUT;
    ev.text.windowID = window_id;
    ev.text.text = "ig";
    gui_backend_process_event(&ev);
  }
  frame(false);
  key(SDLK_I, SDL_SCANCODE_U, SDL_KMOD_NONE, false);
  key(SDLK_G, SDL_SCANCODE_H, SDL_KMOD_NONE, false);
  frame(false);
}

int main(void) {
  SDL_Window *window;
  SDL_Renderer *renderer;
  if (!SDL_Init(SDL_INIT_VIDEO) ||
      !(window = SDL_CreateWindow("XPP Lab keyboard test", 500, 300, SDL_WINDOW_HIDDEN)) ||
      !(renderer = SDL_CreateRenderer(window, "software"))) {
    fprintf(stderr, "SDL test window: %s\n", SDL_GetError());
    return 1;
  }
  window_id = SDL_GetWindowID(window);
  igCreateContext(NULL);
  ImGuiIO *io = igGetIO_Nil();
  io->IniFilename = NULL;
  if (!gui_backend_init(window, renderer)) return 1;
  app.classic_keys = true;
  frame(false);
  frame(false);
  letters(false);
  check(classic_runs == 1 && !app.classic_prefix, "ordered I G in a single frame");
  chord(SDLK_I, SDL_SCANCODE_I, SDL_KMOD_NONE);
  check(app.classic_prefix == 'i', "classic prefix pending");
  chord(SDLK_ESCAPE, SDL_SCANCODE_ESCAPE, SDL_KMOD_NONE);
  check(!app.classic_prefix, "escape clears pending prefix");
  chord(SDLK_I, SDL_SCANCODE_I, SDL_KMOD_NONE);
  SDL_Event focus = {0};
  focus.type = SDL_EVENT_WINDOW_FOCUS_LOST;
  focus.window.windowID = window_id;
  gui_backend_process_event(&focus);
  frame(false);
  focus.type = SDL_EVENT_WINDOW_FOCUS_GAINED;
  gui_backend_process_event(&focus);
  frame(false);
  check(!app.classic_prefix, "leaving the application clears a pending prefix");
  bool native_mac = io->ConfigMacOSXBehaviors;
#ifdef __APPLE__
  check(native_mac, "macOS default selects Command shortcuts");
#else
  check(!native_mac, "native default selects Control shortcuts");
#endif
  for (int mac = 0; mac <= 1; mac++) {
    int runs = shortcut_runs, opened = palettes;
    io->ConfigMacOSXBehaviors = mac != 0;
    SDL_Keymod main_mod = mac ? SDL_KMOD_LGUI : SDL_KMOD_LCTRL;
    SDL_Keymod other = mac ? SDL_KMOD_LCTRL : SDL_KMOD_LGUI;
    chord(SDLK_R, SDL_SCANCODE_R, main_mod);
    check(shortcut_runs == runs + 1, "primary modifier + R runs");
    chord(SDLK_R, SDL_SCANCODE_R, other);
    check(shortcut_runs == runs + 1, "other physical modifier is distinct");
    chord(SDLK_P, SDL_SCANCODE_P, main_mod | SDL_KMOD_LSHIFT);
    check(palettes == opened + 1, "primary modifier + Shift + P opens palette");
  }
  io->ConfigMacOSXBehaviors = native_mac;
  frame(true);
  frame(false);
  frame(false);
  check(io->WantTextInput, "editor has text focus");
  letters(true);
  check(!strcmp(editor, "ig") && classic_runs == 1, "typing in editor does not run model");
  chord(SDLK_R, SDL_SCANCODE_R, native_mac ? SDL_KMOD_LGUI : SDL_KMOD_LCTRL);
  check(shortcut_runs == 3, "primary modifier + R works while editor has focus");
  chord(SDLK_F5, SDL_SCANCODE_F5, SDL_KMOD_NONE);
  check(shortcut_runs == 4, "F5 works while editor has focus");
  printf("SDL %s, native %s modifier, %d failures\n", SDL_GetCurrentVideoDriver(),
         native_mac ? "Command" : "Control", failures);
  gui_backend_shutdown();
  igDestroyContext(NULL);
  SDL_DestroyRenderer(renderer);
  SDL_DestroyWindow(window);
  SDL_Quit();
  return failures != 0;
}
