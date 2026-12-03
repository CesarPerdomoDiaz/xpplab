/* Keyboard routing shared by the desktop and its SDL input regression. */
#include "ui.h"
#include "gui_backend.h"

bool ui_shortcut(ImGuiKeyChord keys) {
  /* ImGui translates physical Command to logical Ctrl on macOS. */
  return igShortcut_Nil(keys, ImGuiInputFlags_RouteGlobal);
}

bool ui_run_shortcut(void) {
  /* Submit both routes each frame, including on a frame where F5 fires. */
  bool function_key = ui_shortcut(ImGuiKey_F5);
  bool letter = ui_shortcut(ImGuiMod_Ctrl | ImGuiKey_R);
  return function_key || letter;
}

static void classic_letter(void *user, char letter) {
  App *a = user;
  static const struct {
    char k1, k2;
    const char *command;
  } map[] = {
      {'i', 'g', "run"},      {'i', 'l', "ic last"},  {'i', 's', "ic shift"},
      {'n', 'n', "nullclines"}, {'n', 'f', "nullclines freeze"},
      {'n', 'e', "nullclines off"}, {'d', 'd', "dirfield"},
      {'s', 'g', "eq"},       {'e', 0, "erase"},      {'w', 'f', "fit"},
      {'f', 'q', "quit"},     {'c', 'c', "continue"},
      {'k', 'c', "kinescope capture"}, {'k', 'r', "kinescope clear"},
      {'k', 'a', "kinescope play"},
  };
  char prefix = a->classic_prefix;
  a->classic_prefix = 0;
  if (!letter) return;
  for (size_t i = 0; i < sizeof map / sizeof map[0]; i++) {
    if (map[i].k1 != (prefix ? prefix : letter)) continue;
    if (prefix && map[i].k2 != letter) continue;
    if (!prefix && map[i].k2) {
      a->classic_prefix = letter;
      app_status(a, "XPP keys: %c ...", letter - 32);
      return;
    }
    app_command(a, map[i].command);
    return;
  }
  if (prefix) app_status(a, "XPP keys: %c %c is not a command here", prefix - 32, letter - 32);
}

void ui_classic_keys(App *a) {
  ImGuiIO *io = igGetIO_Nil();
  if (!a->classic_keys || io->WantTextInput || io->KeyCtrl || io->KeyAlt || io->KeySuper ||
      io->AppFocusLost || igIsPopupOpen_Str(NULL, ImGuiPopupFlags_AnyPopup)) {
    a->classic_prefix = 0;
    return;
  }
  gui_backend_shortcut_letters(a, classic_letter);
}
