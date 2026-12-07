// The only C++ in the application: thin wrappers that let the C code call
// Dear ImGui's SDL3 backends and the ImPlot tick locator.
#include "gui_backend.h"

#include "imgui.h"
#include "imgui_internal.h"
#include "imgui_impl_sdl3.h"
#include "imgui_impl_sdlrenderer3.h"
#include "implot.h"
#include "implot_internal.h"

// Keep ImPlot's linear grid, formatting and major ticks. Its default locator
// removes alternate labels once; rows can still overlap in a short plot when
// the font is enlarged. Measure the ink of the numeric labels so that even a
// short axis can show two scale values when they fit.
static void spaced_ticks(ImPlotTicker &ticker, const ImPlotRange &range, float pixels,
                         bool vertical, ImPlotFormatter formatter, void *formatter_data) {
  int first = ticker.TickCount();
  ImPlot::Locator_Default(ticker, range, pixels, vertical, formatter, formatter_data);
  ImFontBaked *font = ImGui::GetFontBaked();
  float top = FLT_MAX, bottom = -FLT_MAX;
  for (const char c : "0123456789-+.eE") {
    if (!c) break;
    const ImFontGlyph *glyph = font->FindGlyph(c);
    top = ImMin(top, glyph->Y0);
    bottom = ImMax(bottom, glyph->Y1);
  }
  float needed = (bottom - top) * ImGui::GetFontSize() / font->Size + 2;
  int previous = -1;
  for (int i = first; i < ticker.TickCount(); ++i) {
    ImPlotTick &tick = ticker.Ticks[i];
    if (!tick.ShowLabel) continue;
    if (previous >= 0) {
      ImPlotTick &prev = ticker.Ticks[previous];
      double distance = (tick.PlotPos - prev.PlotPos) / range.Size() * pixels;
      if (distance < needed) {
        if (tick.Major && !prev.Major) prev.ShowLabel = false;
        else { tick.ShowLabel = false; continue; }
      }
    }
    previous = i;
  }
}

extern "C" void gui_space_y_ticks(void) {
  ImPlotAxis &axis = ImPlot::GetCurrentPlot()->Axes[ImAxis_Y1];
  if (!axis.Locator || axis.Locator == ImPlot::Locator_Default)
    axis.Locator = spaced_ticks;
}

extern "C" bool gui_backend_init(SDL_Window *window, SDL_Renderer *renderer) {
  return ImGui_ImplSDL3_InitForSDLRenderer(window, renderer) &&
         ImGui_ImplSDLRenderer3_Init(renderer);
}

extern "C" void gui_backend_process_event(const SDL_Event *event) {
  ImGui_ImplSDL3_ProcessEvent(event);
}

extern "C" void gui_backend_new_frame(void) {
  ImGui_ImplSDLRenderer3_NewFrame();
  ImGui_ImplSDL3_NewFrame();
}

extern "C" void gui_backend_shortcut_letters(void *user, void (*visit)(void *, char)) {
  // ImGui's key state loses the order when two keys arrive between frames.
  // Its processed events retain SDL's layout-translated keys and the frame
  // where ImGui actually delivered each event to widgets.
  for (const ImGuiInputEvent &event : ImGui::GetCurrentContext()->InputEventsTrail) {
    if ((event.Type == ImGuiInputEventType_Focus && !event.AppFocused.Focused) ||
        (event.Type == ImGuiInputEventType_MouseButton && event.MouseButton.Down)) {
      visit(user, 0);
      return;
    }
    if (event.Type != ImGuiInputEventType_Key || !event.Key.Down) continue;
    const ImGuiKey key = event.Key.Key;
    if (key >= ImGuiKey_A && key <= ImGuiKey_Z)
      visit(user, static_cast<char>('a' + key - ImGuiKey_A));
    else if (key == ImGuiKey_Escape || key == ImGuiKey_Tab)
      visit(user, 0);
  }
}

// ImGui draws in points. The backend scales its clip rectangles to pixels
// but passes the vertices on unscaled, expecting SDL's render scale to do
// that (as in Dear ImGui's SDL3 example). Without it a Retina window, 2
// pixels per point, got the interface in its top-left quarter, clipped in
// the wrong places. The scale is reset so that pixel reads (screenshots,
// figure export) stay in pixels.
extern "C" void gui_backend_render(SDL_Renderer *renderer) {
  ImGuiIO &io = ImGui::GetIO();
  SDL_SetRenderScale(renderer, io.DisplayFramebufferScale.x, io.DisplayFramebufferScale.y);
  ImGui_ImplSDLRenderer3_RenderDrawData(ImGui::GetDrawData(), renderer);
  SDL_SetRenderScale(renderer, 1.0f, 1.0f);
}

extern "C" void gui_backend_shutdown(void) {
  ImGui_ImplSDLRenderer3_Shutdown();
  ImGui_ImplSDL3_Shutdown();
}
