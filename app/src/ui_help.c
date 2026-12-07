/* The help browser: renders the embedded Markdown manual.
 *
 * Besides ordinary Markdown it understands two kinds of links that make
 * the manual live: [text](example:lecar.ode) opens an example model and
 * [text](cmd:run) runs a command. */
#include <ctype.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>

#include <SDL3/SDL.h>

#include "docs.h"
#include "fig.h"
#include "help_markup.h"
#include "ui.h"
#include "update_check.h"

static char search[64];

void ui_show_help(App *a, const char *page) {
  const doc_page *p = docs_find(page);
  if (!p) {
    char names[512];
    docs_names(names, sizeof names, false);
    app_log(a, "No help page '%s'. Pages: %s.", page, names);
    return;
  }
  snprintf(a->help_page, sizeof a->help_page, "%s", p->name);
  a->show_help = true;
  igSetWindowFocus_Str(WIN_HELP);
}

static void follow_link(App *a, const char *target) {
  if (strncmp(target, "example:", 8) == 0) {
    char path[1100];
    snprintf(path, sizeof path, "%s/%s", a->examples_dir, target + 8);
    app_open(a, path);
  } else if (strncmp(target, "cmd:", 4) == 0) {
    app_log(a, ">> %s", target + 4);
    app_command(a, target + 4);
  } else if (strncmp(target, "http", 4) == 0) {
    if (!SDL_OpenURL(target))
      app_log(a, "Cannot open %s: %s", target, SDL_GetError());
  } else {
    char name[64];
    const char *slash = strrchr(target, '/'), *dot;
    if (slash) target = slash + 1; /* a page is found by its file name */
    dot = strstr(target, ".md");
    snprintf(name, sizeof name, "%.*s",
             dot ? (int)(dot - target) : (int)strlen(target), target);
    ui_show_help(a, name);
  }
}

/* ---- Mathematics --------------------------------------------------------
   $...$ in a page is typeset by the Figure window's mathtext (fig.h), as a
   label is, and shown as a picture in the line. The pictures are kept by
   formula, size and colour, so a page is typeset once and not every frame. */

typedef struct {
  char tex[256];
  float px;           /* the font's size, pixels */
  unsigned rgb;       /* the text's colour */
  SDL_Texture *img;   /* NULL with ok false: the formula does not parse */
  bool ok;
  int w, h;           /* the picture, pixels */
  float ascent;       /* pixels above the baseline */
  unsigned long used; /* for evicting the oldest */
} MathImg;

static MathImg math_cache[96];
static unsigned long math_clock;

static float framebuffer_scale(void) {
  float s = igGetIO_Nil()->DisplayFramebufferScale.x;
  return s > 0 ? s : 1.0f;
}

/* The picture of formula s..e (without its dollars) at the current font
   size and text colour; NULL when it does not parse. */
static MathImg *math_image(App *a, const char *s, const char *e) {
  const ImVec4_c *c = igGetStyleColorVec4(ImGuiCol_Text);
  /* DejaVu's letters are larger than Roboto's at the same size: 0.9 of the
     text's size makes them look alike */
  float fbs = framebuffer_scale(), px = 0.9f * igGetFontSize() * fbs, asc = 0, desc = 0,
        wpt;
  unsigned rgb = ((unsigned)(c->x * 255) << 16) | ((unsigned)(c->y * 255) << 8) |
                 (unsigned)(c->z * 255);
  char label[300], msg[160];
  int i, n = (int)(e - s), pad = 2, W, H, oldest = 0;
  MathImg *m;
  unsigned char *pix;
  FigDL dl;
  float black[3] = {0, 0, 0};
  if (n <= 0 || n >= (int)sizeof math_cache[0].tex) return NULL;
  for (i = 0; i < (int)(sizeof math_cache / sizeof math_cache[0]); i++) {
    m = &math_cache[i];
    if (m->used && m->px == px && m->rgb == rgb && (int)strlen(m->tex) == n &&
        !memcmp(m->tex, s, (size_t)n)) {
      m->used = ++math_clock;
      return m->ok ? m : NULL;
    }
    if (m->used < math_cache[oldest].used) oldest = i;
  }
  m = &math_cache[oldest];
  if (m->img) SDL_DestroyTexture(m->img);
  memset(m, 0, sizeof *m);
  memcpy(m->tex, s, (size_t)n);
  m->px = px;
  m->rgb = rgb;
  m->used = ++math_clock;
  snprintf(label, sizeof label, "$%.*s$", n, s);
  if (!a->renderer || !fig_text_check(label, msg, sizeof msg)) return NULL;
  wpt = fig_text(NULL, label, FIG_FONT_SANS, px, 0, 0, 0, NULL, &asc, &desc);
  if (wpt <= 0) return NULL;
  W = (int)ceilf(wpt) + 2 * pad;
  H = (int)ceilf(asc + desc) + 2 * pad;
  memset(&dl, 0, sizeof dl);
  dl.width = (float)W;
  dl.height = (float)H;
  fig_text(&dl, label, FIG_FONT_SANS, px, (float)pad, pad + asc, 0, black, NULL, NULL);
  pix = fig_raster(&dl, W, H);
  fig_dl_free(&dl);
  if (!pix) return NULL;
  /* black on white becomes the text's colour, as opaque as it was dark */
  for (i = 0; i < W * H; i++) {
    unsigned char *q = pix + 4 * i;
    q[3] = (unsigned char)(255 - q[0]);
    q[0] = (unsigned char)(rgb >> 16);
    q[1] = (unsigned char)(rgb >> 8);
    q[2] = (unsigned char)rgb;
  }
  m->img = SDL_CreateTexture((SDL_Renderer *)a->renderer, SDL_PIXELFORMAT_RGBA32,
                             SDL_TEXTUREACCESS_STATIC, W, H);
  if (m->img) {
    SDL_UpdateTexture(m->img, NULL, pix, W * 4);
    SDL_SetTextureBlendMode(m->img, SDL_BLENDMODE_BLEND);
  }
  free(pix);
  m->ok = m->img != NULL;
  m->w = W;
  m->h = H;
  m->ascent = pad + asc;
  return m->ok ? m : NULL;
}

static ImTextureRef_c math_ref(const MathImg *m) {
  ImTextureRef_c ref;
  memset(&ref, 0, sizeof ref);
  ref._TexID = (ImTextureID)(intptr_t)m->img;
  return ref;
}

/* Inline layout: words are placed one by one and wrap at the right edge,
   so links and code can sit in the middle of a wrapped paragraph. */
typedef struct {
  float x0, right; /* left margin and right edge, in window coordinates */
  bool line_start;
} Flow;

static void flow_begin(Flow *f) {
  f->x0 = igGetCursorPosX();
  f->right = igGetCursorPosX() + igGetContentRegionAvail().x;
  f->line_start = true;
}

/* Place one word (with its trailing space) and say whether it was clicked. */
static bool flow_word(Flow *f, const char *w, const char *we, ImVec4_c *color,
                      bool mono, const char *tip) {
  ImVec2_c sz;
  bool clicked = false;
  if (mono) igPushFont(g_fonts.mono, 0.0f);
  sz = igCalcTextSize(w, we, false, -1);
  if (!f->line_start) {
    igSameLine(0, 0);
    if (igGetCursorPosX() + sz.x > f->right) {
      igNewLine();
      igSetCursorPosX(f->x0);
    }
  } else {
    igSetCursorPosX(f->x0);
  }
  if (color) igPushStyleColor_Vec4(ImGuiCol_Text, *color);
  igTextUnformatted(w, we);
  if (color) igPopStyleColor(1);
  if (mono) igPopFont();
  if (tip && igIsItemHovered(0)) {
    igSetMouseCursor(ImGuiMouseCursor_Hand);
    igSetTooltip("%s", tip);
  }
  if (tip && igIsItemClicked(ImGuiMouseButton_Left)) clicked = true;
  f->line_start = false;
  return clicked;
}

/* Lay out words from s..end; spaces separate words. */
static bool flow_run(Flow *f, const char *s, const char *end, ImVec4_c *color,
                     bool mono, const char *tip) {
  bool clicked = false;
  while (s < end) {
    const char *w = s;
    while (s < end && *s != ' ') s++;
    while (s < end && *s == ' ') s++; /* keep the trailing space */
    if (s > w && flow_word(f, w, s, color, mono, tip)) clicked = true;
  }
  return clicked;
}

/* Place a formula in the flow, its baseline on the text's. The space it
   takes is reserved below the line's top; a tall formula reaches a little
   into the line above rather than pushing the words of its line down. */
static bool flow_math(Flow *f, App *a, const char *s, const char *e) {
  MathImg *m = math_image(a, s, e);
  float fbs = framebuffer_scale(), w, h, asc, text_asc;
  ImVec2_c pos;
  if (!m) return false;
  w = m->w / fbs;
  h = m->h / fbs;
  asc = m->ascent / fbs;
  text_asc = igGetFontBaked()->Ascent;
  if (!f->line_start) {
    igSameLine(0, 0);
    if (igGetCursorPosX() + w > f->right) {
      igNewLine();
      igSetCursorPosX(f->x0);
    }
  } else {
    igSetCursorPosX(f->x0);
  }
  pos = igGetCursorScreenPos();
  {
    float below = h - asc, line = igGetTextLineHeight();
    igDummy(V2(w, text_asc + below > line ? text_asc + below : line));
  }
  ImDrawList_AddImage(igGetWindowDrawList(), math_ref(m), V2(pos.x, pos.y + text_asc - asc),
                      V2(pos.x + w, pos.y + text_asc - asc + h), V2(0, 0), V2(1, 1),
                      0xFFFFFFFFu);
  f->line_start = false;
  return true;
}

/* A display formula ($$...$$): centred on a line of its own, and made
   smaller to fit a narrow window. */
static void display_math(App *a, const char *s, const char *e) {
  MathImg *m = math_image(a, s, e);
  float fbs = framebuffer_scale(), avail = igGetContentRegionAvail().x, w, h;
  if (!m) {
    igTextDisabled("%.*s", (int)(e - s), s);
    return;
  }
  w = m->w / fbs;
  h = m->h / fbs;
  if (w > avail && avail > 0) {
    h *= avail / w;
    w = avail;
  }
  igSetCursorPosX(igGetCursorPosX() + fmaxf(0.0f, (avail - w) / 2));
  igImage(math_ref(m), V2(w, h), V2(0, 0), V2(1, 1));
}

/* Render Markdown inline text: [links](target), `code`, $mathematics$, *italics* and
   **bold** (shown plain), and ![caption](file) as its caption, dimmed. */
static void inline_text(App *a, const char *s, const char *end) {
  Flow f;
  ImVec4_c link = a->dark ? HEX(0x64b5f6) : HEX(0x1565c0);
  ImVec4_c code = a->dark ? HEX(0xffb74d) : HEX(0x6a1b9a);
  ImVec4_c dim = a->dark ? HEX(0x9e9e9e) : HEX(0x616161);
  const char *begin = s;
  char plain[2048];
  int k = 0;
  HelpTok t;
  flow_begin(&f);
#define FLUSH()                                        \
  if (k > 0) {                                         \
    flow_run(&f, plain, plain + k, NULL, false, NULL); \
    k = 0;                                             \
  }
  for (;;) {
    s = help_markup_next(begin, s, end, &t);
    if (t.kind == HM_END) break;
    if (t.kind == HM_TEXT) {
      size_t n = (size_t)(t.text_end - t.text);
      if (n > sizeof plain - 1 - (size_t)k) n = sizeof plain - 1 - (size_t)k;
      memcpy(plain + k, t.text, n);
      k += (int)n;
    } else if (t.kind == HM_LINK) {
      char target[256], tip[300];
      FLUSH();
      snprintf(target, sizeof target, "%.*s", (int)(t.target_end - t.target), t.target);
      snprintf(tip, sizeof tip, "%s",
               strncmp(target, "example:", 8) == 0 ? "Open this example"
               : strncmp(target, "cmd:", 4) == 0   ? target + 4
                                                   : target);
      if (flow_run(&f, t.text, t.text_end, &link, false, tip)) follow_link(a, target);
    } else if (t.kind == HM_IMAGE) {
      static const char note[] = " (figure on the website)";
      FLUSH();
      flow_run(&f, t.text, t.text_end, &dim, false, NULL);
      flow_run(&f, note, note + sizeof note - 1, &dim, false, NULL);
    } else if (t.kind == HM_CODE) {
      FLUSH();
      flow_run(&f, t.text, t.text_end, &code, true, NULL);
    } else if (t.kind == HM_MATH) {
      FLUSH();
      /* a formula that does not parse is shown as written */
      if (!flow_math(&f, a, t.text, t.text_end))
        flow_run(&f, t.text - 1, t.text_end + 1, &code, true, NULL);
    }
  }
  FLUSH();
#undef FLUSH
  if (f.line_start) igNewLine();
}

/* Join the lines of a paragraph (until a blank or a block line). */
static bool is_block_line(const char *p) {
  return *p == '\n' || *p == '\0' || *p == '#' || *p == '|' || *p == '>' ||
         strncmp(p, "```", 3) == 0 || strncmp(p, "$$", 2) == 0 ||((p[0] == '-' || p[0] == '*') && p[1] == ' ') ||
         strncmp(p, "  ", 2) == 0 || (isdigit((unsigned char)p[0]) && p[1] == '.');
}

static void table_row(App *a, const char *s, const char *e, int ncols, bool header) {
  int c = 0;
  const char *p = s;
  (void)a;
  if (*p == '|') p++;
  igTableNextRow(header ? ImGuiTableRowFlags_Headers : 0, 0);
  while (p < e && c < ncols) {
    const char *bar = memchr(p, '|', (size_t)(e - p));
    const char *cell_end = bar ? bar : e;
    igTableSetColumnIndex(c++);
    while (p < cell_end && *p == ' ') p++;
    while (cell_end > p && cell_end[-1] == ' ') cell_end--;
    if (header) PushHeading();
    inline_text(a, p, cell_end);
    if (header) igPopFont();
    if (!bar) break;
    p = bar + 1;
  }
}

static void render_markdown(App *a, const char *text) {
  const char *p = text;
  bool in_code = false;
  while (*p) {
    const char *e = strchr(p, '\n');
    const char *next;
    if (!e) e = p + strlen(p);
    next = *e ? e + 1 : e;
    if (strncmp(p, "```", 3) == 0) {
      in_code = !in_code;
      if (in_code) {
        /* Collect the block and show it on a tinted background. */
        const char *q = next, *block_end = next;
        int lines = 0;
        while (*q) {
          const char *qe = strchr(q, '\n');
          if (!qe) qe = q + strlen(q);
          if (strncmp(q, "```", 3) == 0) break;
          lines++;
          block_end = *qe ? qe + 1 : qe;
          q = *qe ? qe + 1 : qe;
        }
        char id[32];
        snprintf(id, sizeof id, "code%p", (const void *)next);
        igPushStyleColor_Vec4(ImGuiCol_ChildBg, a->dark ? HEX(0x2b2d30) : HEX(0xeef1f5));
        igPushFont(g_fonts.mono, 0.0f);
        if (igBeginChild_Str(id, V2(0, lines * igGetTextLineHeight() + 12),
                             ImGuiChildFlags_Borders, ImGuiWindowFlags_HorizontalScrollbar))
          igTextUnformatted(next, block_end > next ? block_end - 1 : next);
        igEndChild();
        igPopFont();
        igPopStyleColor(1);
        p = q;
        in_code = true;
        continue;
      }
      p = next;
      continue;
    }
    if (strncmp(p, "$$", 2) == 0) {
      /* A display formula: "$$ ... $$" on one line, or "$$", its lines, "$$". */
      char tex[256];
      int k = 0;
      const char *q = p + 2, *close = strstr(q, "$$");
      if (close && close < e) {
        k = snprintf(tex, sizeof tex, "%.*s", (int)(close - q), q);
      } else {
        q = next;
        while (*q && strncmp(q, "$$", 2) != 0) {
          const char *qe = strchr(q, '\n');
          if (!qe) qe = q + strlen(q);
          k += snprintf(tex + k, sizeof tex - (size_t)k, "%s%.*s", k ? " " : "",
                        (int)(qe - q), q);
          if (k >= (int)sizeof tex) k = (int)sizeof tex - 1;
          q = *qe ? qe + 1 : qe;
        }
        if (*q) { /* past the closing $$ line */
          const char *qe = strchr(q, '\n');
          q = qe ? qe + 1 : q + strlen(q);
        }
        next = q;
      }
      igSpacing();
      display_math(a, tex, tex + k);
      igSpacing();
    } else if (p == e) {
      igSpacing();
    } else if (strncmp(p, "# ", 2) == 0) {
      PushTitle();
      inline_text(a, p + 2, e);
      igPopFont();
      igSeparator();
    } else if (strncmp(p, "## ", 3) == 0) {
      igSpacing();
      PushHeading();
      inline_text(a, p + 3, e);
      igPopFont();
    } else if (strncmp(p, "### ", 4) == 0) {
      PushHeading();
      inline_text(a, p + 4, e);
      igPopFont();
    } else if (((p[0] == '-' || p[0] == '*') && p[1] == ' ') ||
               strncmp(p, "  - ", 4) == 0 ||
               (isdigit((unsigned char)p[0]) && p[1] == '.' && p[2] == ' ')) {
      /* A list item, with any indented continuation lines. */
      bool nested = p[0] == ' ';
      bool numbered = isdigit((unsigned char)p[0]) != 0;
      const char *body = p + (nested ? 4 : numbered ? 3 : 2);
      char num[4] = {p[0], '.', 0, 0};
      char text[2048];
      int k = snprintf(text, sizeof text, "%.*s", (int)(e - body), body);
      while (*next == ' ' && next[1] == ' ' && strncmp(next, "  - ", 4) != 0 &&
             next[2] != '\n') {
        const char *ne = strchr(next, '\n'), *t = next;
        if (!ne) ne = next + strlen(next);
        while (*t == ' ') t++;
        k += snprintf(text + k, sizeof text - (size_t)k, " %.*s", (int)(ne - t), t);
        if (k >= (int)sizeof text) k = (int)sizeof text - 1;
        next = *ne ? ne + 1 : ne;
      }
      if (nested) igIndent(18);
      if (numbered)
        igTextUnformatted(num, NULL);
      else
        igBullet();
      igSameLine(0, -1);
      inline_text(a, text, text + k);
      if (nested) igUnindent(18);
    } else if (p[0] == '>' ) {
      /* A tip: join the quoted lines and show them in a tinted box. */
      char text[2048], id[32];
      int k = 0;
      const char *q = p;
      while (*q == '>') {
        const char *qe = strchr(q, '\n'), *t = q + 1;
        if (!qe) qe = q + strlen(q);
        while (*t == ' ') t++;
        k += snprintf(text + k, sizeof text - (size_t)k, "%s%.*s", k ? " " : "",
                      (int)(qe - t), t);
        if (k >= (int)sizeof text) k = (int)sizeof text - 1;
        q = *qe ? qe + 1 : qe;
      }
      next = q;
      snprintf(id, sizeof id, "tip%p", (const void *)p);
      igPushStyleColor_Vec4(ImGuiCol_ChildBg, a->dark ? HEX(0x3a3020) : HEX(0xfff6e0));
      if (igBeginChild_Str(id, V2(0, 0),
                           ImGuiChildFlags_Borders | ImGuiChildFlags_AutoResizeY, 0))
        inline_text(a, text, text + k);
      igEndChild();
      igPopStyleColor(1);
    } else if (p[0] == '|') {
      /* A table: count columns from the header row, skip the --- row. */
      int ncols = 0;
      const char *q;
      char id[32];
      snprintf(id, sizeof id, "tbl%p", (const void *)p);
      for (q = p + 1; q < e; q++)
        if (*q == '|') ncols++;
      if (ncols > 0 &&
          igBeginTable(id, ncols, ImGuiTableFlags_Borders | ImGuiTableFlags_RowBg,
                       V2(0, 0), 0)) {
        bool header = true;
        while (*p == '|') {
          const char *le = strchr(p, '\n');
          if (!le) le = p + strlen(p);
          if (strstr(p, "---") && strstr(p, "---") < le) {
            p = *le ? le + 1 : le;
            continue;
          }
          table_row(a, p, le, ncols, header);
          header = false;
          p = *le ? le + 1 : le;
        }
        igEndTable();
        continue;
      }
    } else {
      /* A paragraph: join lines until a blank line or a block. */
      char text[4096];
      int k = snprintf(text, sizeof text, "%.*s", (int)(e - p), p);
      while (*next && !is_block_line(next)) {
        const char *ne = strchr(next, '\n');
        if (!ne) ne = next + strlen(next);
        k += snprintf(text + k, sizeof text - (size_t)k, " %.*s", (int)(ne - next), next);
        if (k >= (int)sizeof text) k = (int)sizeof text - 1;
        next = *ne ? ne + 1 : ne;
      }
      inline_text(a, text, text + k);
    }
    p = next;
  }
}

void ui_help(App *a) {
  const doc_page *page;
  float width, row;
  bool stacked;
  int i;
  if (!igBegin(WIN_HELP, &a->show_help, 0)) {
    igEnd();
    return;
  }
  page = docs_find(a->help_page);
  width = igGetContentRegionAvail().x;
  row = igGetFrameHeightWithSpacing();
  stacked = width < 18.0f * igGetFontSize();
  if (igBeginChild_Str("helpnav", V2(0, row * (stacked ? 2.0f : 1.0f)), 0,
                       ImGuiWindowFlags_NoScrollbar)) {
    char title[128];
    igSetNextItemWidth(stacked ? -1 : width * 0.58f);
    if (igBeginCombo("##page", page ? docs_title(page, title, sizeof title) : "Contents",
                     0)) {
      for (i = 0; doc_pages[i].name; i++) {
        char t[128];
        if (search[0] && !SDL_strcasestr(doc_pages[i].text, search)) continue;
        if (igSelectable_Bool(docs_title(&doc_pages[i], t, sizeof t),
                              page == &doc_pages[i], 0, V2(0, 0)))
          snprintf(a->help_page, sizeof a->help_page, "%s", doc_pages[i].name);
      }
      igEndCombo();
    }
    if (!stacked) igSameLine(0, -1);
    igSetNextItemWidth(-1);
    igInputTextWithHint("##search", "Search help", search, sizeof search, 0,
                        NULL, NULL);
  }
  igEndChild();
  if (search[0]) {
    igTextDisabled("Pages mentioning \"%s\":", search);
    for (i = 0; doc_pages[i].name; i++) {
      char t[128];
      if (!SDL_strcasestr(doc_pages[i].text, search)) continue;
      if (igSelectable_Bool(docs_title(&doc_pages[i], t, sizeof t), false, 0, V2(0, 0))) {
        snprintf(a->help_page, sizeof a->help_page, "%s", doc_pages[i].name);
        search[0] = '\0';
      }
    }
    igSeparator();
  }
  if (page && strcmp(page->name, "whats-new") == 0) {
    igText("Installed version %s", XPPS_VERSION);
    update_check_panel(a);
  }
  if (igBeginChild_Str("helpbody", V2(0, 0), 0, 0)) {
    if (page)
      render_markdown(a, page->text);
    else
      igTextDisabled("No manual pages were built into this program.");
  }
  igEndChild();
  igEnd();
}
