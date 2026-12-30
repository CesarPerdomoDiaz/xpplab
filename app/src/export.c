/* Figure export: PNG from the screen, SVG drawn from the data. */
#include "file_utf8.h"
#include "export.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <SDL3/SDL.h>

#include "stb/stb_image_write.h" /* compiled in fig_stb.c */

FigureState g_figures[FIG_COUNT];

const char *figure_name(FigureKind kind) {
  static const char *names[] = {"time-series", "phase-plane", "bifurcation",
                                "two-parameter"};
  return kind >= 0 && kind < FIG_COUNT ? names[kind] : "figure";
}

/* ---- PNG ------------------------------------------------------------------ */

static char png_path[1024];
static FigureKind png_kind;
static bool png_pending;

void export_png(FigureKind kind, const char *path) {
  snprintf(png_path, sizeof png_path, "%s", path);
  png_kind = kind;
  png_pending = true;
}

static FigureKind capture_kind;
static bool capture_pending;

void export_capture(FigureKind kind) {
  capture_kind = kind;
  capture_pending = true;
}

bool export_capture_waiting(void) { return capture_pending; }

/* The figure's pixels as drawn in this frame, RGB24; NULL if it is not on
   the screen. */
static SDL_Surface *read_figure(App *a, SDL_Renderer *renderer, FigureKind kind,
                                float scale, const char *verb) {
  FigureState *f = &g_figures[kind];
  SDL_Rect r;
  SDL_Surface *s, *rgb;
  if (!figure_on_screen(kind)) {
    app_log(a, "error: show the %s first, then %s it.", figure_name(kind), verb);
    return NULL;
  }
  r.x = (int)(f->x0 * scale);
  r.y = (int)(f->y0 * scale);
  r.w = (int)((f->x1 - f->x0) * scale);
  r.h = (int)((f->y1 - f->y0) * scale);
  s = SDL_RenderReadPixels(renderer, &r);
  if (!s) {
    app_log(a, "error: cannot read the screen: %s", SDL_GetError());
    return NULL;
  }
  rgb = SDL_ConvertSurface(s, SDL_PIXELFORMAT_RGB24);
  SDL_DestroySurface(s);
  return rgb;
}

void export_process_pending(App *a, void *renderer, float scale) {
  SDL_Surface *rgb;
  if (capture_pending) {
    capture_pending = false;
    rgb = read_figure(a, (SDL_Renderer *)renderer, capture_kind, scale, "capture");
    a->ks.failed = rgb == NULL;
    if (rgb) app_kine_add(a, rgb);
  }
  if (!png_pending) return;
  png_pending = false;
  rgb = read_figure(a, (SDL_Renderer *)renderer, png_kind, scale, "export");
  if (!rgb) return;
  if (stbi_write_png(png_path, rgb->w, rgb->h, 3, rgb->pixels, rgb->pitch))
    app_log(a, "Saved %s (%d x %d pixels).", png_path, rgb->w, rgb->h);
  else
    app_log(a, "error: cannot write %s", png_path);
  SDL_DestroySurface(rgb);
}

bool export_surface_png(void *surface, const char *path) {
  SDL_Surface *rgb = SDL_ConvertSurface((SDL_Surface *)surface,
                                        SDL_PIXELFORMAT_RGB24);
  bool ok;
  if (!rgb) return false;
  ok = stbi_write_png(path, rgb->w, rgb->h, 3, rgb->pixels, rgb->pitch) != 0;
  SDL_DestroySurface(rgb);
  return ok;
}

/* ---- SVG ------------------------------------------------------------------ */

enum { W = 800, H = 560, ML = 84, MR = 28, MT = 28, MB = 64 };

typedef struct {
  FILE *f;
  double xmin, xmax, ymin, ymax;
  int legend_n;
  char legend[16][96];
  char legend_color[16][16];
  bool legend_dashed[16];
} Svg;

static const char *palette[] = {"#1f77b4", "#d62728", "#2ca02c", "#9467bd",
                                "#ff7f0e", "#8c564b", "#e377c2", "#7f7f7f",
                                "#bcbd22", "#17becf"}; /* as ui_plots.c */

static double px(const Svg *s, double x) {
  return ML + (x - s->xmin) / (s->xmax - s->xmin) * (W - ML - MR);
}
static double py(const Svg *s, double y) {
  return H - MB - (y - s->ymin) / (s->ymax - s->ymin) * (H - MT - MB);
}

static void esc(FILE *f, const char *t) {
  for (; *t; t++) {
    if (*t == '<') fputs("&lt;", f);
    else if (*t == '>') fputs("&gt;", f);
    else if (*t == '&') fputs("&amp;", f);
    else fputc(*t, f);
  }
}

/* Round numbers for ticks: 1, 2 or 5 times a power of ten. */
static double nice_step(double range) {
  double raw = range / 5, p = pow(10, floor(log10(raw))), m = raw / p;
  return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p;
}

static void axes(Svg *s, const char *xlabel, const char *ylabel) {
  FILE *f = s->f;
  double step, v;
  fprintf(f, "<rect x='%d' y='%d' width='%d' height='%d' fill='white' "
             "stroke='#333' stroke-width='1'/>\n",
          ML, MT, W - ML - MR, H - MT - MB);
  step = nice_step(s->xmax - s->xmin);
  for (v = ceil(s->xmin / step) * step; v <= s->xmax + step * 1e-9; v += step) {
    double x = px(s, v);
    fprintf(f, "<line x1='%.2f' y1='%d' x2='%.2f' y2='%d' stroke='#ddd'/>\n", x,
            MT, x, H - MB);
    fprintf(f, "<line x1='%.2f' y1='%d' x2='%.2f' y2='%d' stroke='#333'/>\n", x,
            H - MB, x, H - MB + 5);
    fprintf(f, "<text x='%.2f' y='%d' text-anchor='middle'>%g</text>\n", x,
            H - MB + 22, fabs(v) < step * 1e-9 ? 0.0 : v);
  }
  step = nice_step(s->ymax - s->ymin);
  for (v = ceil(s->ymin / step) * step; v <= s->ymax + step * 1e-9; v += step) {
    double y = py(s, v);
    fprintf(f, "<line x1='%d' y1='%.2f' x2='%d' y2='%.2f' stroke='#ddd'/>\n", ML,
            y, W - MR, y);
    fprintf(f, "<line x1='%d' y1='%.2f' x2='%d' y2='%.2f' stroke='#333'/>\n",
            ML - 5, y, ML, y);
    fprintf(f, "<text x='%d' y='%.2f' text-anchor='end' dy='0.35em'>%g</text>\n",
            ML - 9, y, fabs(v) < step * 1e-9 ? 0.0 : v);
  }
  fprintf(f, "<text x='%d' y='%d' text-anchor='middle' font-size='17'>", (ML + W - MR) / 2,
          H - 16);
  esc(f, xlabel);
  fprintf(f, "</text>\n<text transform='translate(22,%d) rotate(-90)' "
             "text-anchor='middle' font-size='17'>", (MT + H - MB) / 2);
  esc(f, ylabel);
  fputs("</text>\n", f);
}

static bool svg_begin(Svg *s, const char *path, const FigureState *fig) {
  memset(s, 0, sizeof *s);
  s->f = app_fopen_utf8(path, "w");
  if (!s->f) return false;
  s->xmin = fig->xmin;
  s->xmax = fig->xmax;
  s->ymin = fig->ymin;
  s->ymax = fig->ymax;
  if (!(s->xmax > s->xmin)) s->xmax = s->xmin + 1;
  if (!(s->ymax > s->ymin)) s->ymax = s->ymin + 1;
  fprintf(s->f,
          "<?xml version='1.0' encoding='UTF-8'?>\n"
          "<svg xmlns='http://www.w3.org/2000/svg' width='%d' height='%d' "
          "viewBox='0 0 %d %d' font-family='Helvetica, Arial, sans-serif' "
          "font-size='14' fill='#222'>\n"
          "<!-- Made with XPP Lab -->\n"
          "<rect width='100%%' height='100%%' fill='white'/>\n"
          "<defs><clipPath id='plot'><rect x='%d' y='%d' width='%d' height='%d'/>"
          "</clipPath></defs>\n",
          W, H, W, H, ML, MT, W - ML - MR, H - MT - MB);
  return true;
}

static void legend_add(Svg *s, const char *label, const char *color, bool dashed) {
  int i;
  for (i = 0; i < s->legend_n; i++)
    if (strcmp(s->legend[i], label) == 0) return;
  if (s->legend_n == 16) return;
  snprintf(s->legend[s->legend_n], 96, "%s", label);
  snprintf(s->legend_color[s->legend_n], 16, "%s", color);
  s->legend_dashed[s->legend_n++] = dashed;
}

/* One marker, the shapes of the plot window (ui_notes.c): r is its radius. */
static void svg_marker(Svg *s, int m, double x, double y, double r, const char *col) {
  const char *clip = "clip-path='url(#plot)'";
  switch (m) {
  case FIG_MARK_SQUARE:
    fprintf(s->f, "<rect %s x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s'/>\n", clip,
            x - r, y - r, 2 * r, 2 * r, col);
    break;
  case FIG_MARK_TRIANGLE:
    fprintf(s->f, "<polygon %s points='%.1f,%.1f %.1f,%.1f %.1f,%.1f' fill='%s'/>\n", clip, x,
            y - r, x + r, y + r, x - r, y + r, col);
    break;
  case FIG_MARK_DIAMOND:
    fprintf(s->f, "<polygon %s points='%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f' fill='%s'/>\n",
            clip, x, y - r, x + r, y, x, y + r, x - r, y, col);
    break;
  case FIG_MARK_X:
  case FIG_MARK_PLUS:
  case FIG_MARK_STAR:
    fprintf(s->f, "<path %s fill='none' stroke='%s' stroke-width='2' d='", clip, col);
    if (m != FIG_MARK_X)
      fprintf(s->f, "M%.1f %.1fL%.1f %.1fM%.1f %.1fL%.1f %.1f", x - r, y, x + r, y, x, y - r, x,
              y + r);
    if (m != FIG_MARK_PLUS)
      fprintf(s->f, "M%.1f %.1fL%.1f %.1fM%.1f %.1fL%.1f %.1f", x - r, y - r, x + r, y + r,
              x - r, y + r, x + r, y - r);
    fputs("'/>\n", s->f);
    break;
  default:
    fprintf(s->f, "<circle %s cx='%.1f' cy='%.1f' r='%.1f' fill='%s'/>\n", clip, x, y,
            m == FIG_MARK_POINT ? r * 0.5 : r, col);
  }
}

/* The plot's annotations, in its coordinates and clipped to the axes as
   the plot window clips them. */
static void svg_notes(const App *a, FigureKind kind, Svg *s) {
  int i;
  for (i = 0; kind < APP_PLOTS && i < a->nt.n[kind]; i++) {
    const FigNote *n = &a->nt.note[kind][i];
    char col[16];
    double x = px(s, n->x), y = py(s, n->y);
    if (n->rgb[0] == 0 && n->rgb[1] == 0 && n->rgb[2] == 0)
      snprintf(col, sizeof col, "#222222"); /* the default is the plot's text colour */
    else
      snprintf(col, sizeof col, "#%02x%02x%02x", (int)(n->rgb[0] * 255 + 0.5f),
               (int)(n->rgb[1] * 255 + 0.5f), (int)(n->rgb[2] * 255 + 0.5f));
    if (n->kind == FIG_NOTE_TEXT) {
      fprintf(s->f, "<text clip-path='url(#plot)' x='%.1f' y='%.1f' font-size='%.1f' fill='%s'>",
              x, y, (n->pt > 0 ? n->pt : 12) * 96.0 / 72.0, col);
      esc(s->f, n->text);
      fputs("</text>\n", s->f);
    } else if (n->kind == FIG_NOTE_ARROW) {
      double x2 = px(s, n->x2), y2 = py(s, n->y2), dx = x2 - x, dy = y2 - y;
      double len = sqrt(dx * dx + dy * dy), ux, uy, bx, by;
      if (len < 0.5) continue;
      ux = dx / len;
      uy = dy / len;
      bx = len > 9 ? x2 - ux * 9 : x;
      by = len > 9 ? y2 - uy * 9 : y;
      fprintf(s->f, "<line clip-path='url(#plot)' x1='%.1f' y1='%.1f' x2='%.1f' y2='%.1f' "
                    "stroke='%s' stroke-width='1.5'/>\n", x, y, bx, by, col);
      fprintf(s->f, "<polygon clip-path='url(#plot)' points='%.1f,%.1f %.1f,%.1f %.1f,%.1f' "
                    "fill='%s'/>\n", x2, y2, x2 - ux * 9 - uy * 4.5, y2 - uy * 9 + ux * 4.5,
              x2 - ux * 9 + uy * 4.5, y2 - uy * 9 - ux * 4.5, col);
    } else {
      svg_marker(s, n->marker, x, y, 4.5, col);
    }
  }
}

static void svg_end(Svg *s) {
  int i;
  if (s->legend_n) {
    int w = 0, x, y = MT + 10;
    for (i = 0; i < s->legend_n; i++) {
      int l = (int)strlen(s->legend[i]) * 8 + 40;
      if (l > w) w = l;
    }
    x = W - MR - w - 10;
    fprintf(s->f, "<rect x='%d' y='%d' width='%d' height='%d' fill='white' "
                  "fill-opacity='0.85' stroke='#bbb'/>\n",
            x, y, w, s->legend_n * 20 + 8);
    for (i = 0; i < s->legend_n; i++) {
      int ly = y + 16 + i * 20;
      fprintf(s->f,
              "<line x1='%d' y1='%d' x2='%d' y2='%d' stroke='%s' stroke-width='2.2'%s/>\n",
              x + 8, ly - 4, x + 30, ly - 4, s->legend_color[i],
              s->legend_dashed[i] ? " stroke-dasharray='6 4'" : "");
      fprintf(s->f, "<text x='%d' y='%d'>", x + 36, ly);
      esc(s->f, s->legend[i]);
      fputs("</text>\n", s->f);
    }
  }
  fputs("</svg>\n", s->f);
  fclose(s->f);
}

/* A polyline, broken where values are not finite. */
static void polyline(Svg *s, const double *x, const double *y, int n, int stride,
                     const char *color, double width, bool dashed, double opacity) {
  int i, open = 0;
  for (i = 0; i < n; i++) {
    double a = x[(size_t)i * stride], b = y[(size_t)i * stride];
    if (!isfinite(a) || !isfinite(b)) {
      if (open) fputs("'/>\n", s->f);
      open = 0;
      continue;
    }
    if (!open) {
      fprintf(s->f,
              "<polyline clip-path='url(#plot)' fill='none' stroke='%s' "
              "stroke-width='%.1f' stroke-linejoin='round'%s%s points='",
              color, width, dashed ? " stroke-dasharray='6 4'" : "",
              opacity < 1 ? " stroke-opacity='0.35'" : "");
      open = 1;
    }
    fprintf(s->f, "%.2f,%.2f ", px(s, a), py(s, b));
  }
  if (open) fputs("'/>\n", s->f);
}

static void phase_path(Svg *s, const Trajectory *t, int jx, int jy,
                       const char *color, double width, double opacity) {
  const double *x = t->cols[jx], *y = t->cols[jy];
  if (!t->discrete) {
    polyline(s, x, y, t->nrows, 1, color, width, false, opacity);
    return;
  }
  for (int i = 0; i < t->nrows; ++i) {
    if (!isfinite(x[i]) || !isfinite(y[i]) || x[i] < s->xmin || x[i] > s->xmax ||
        y[i] < s->ymin || y[i] > s->ymax) continue;
    fprintf(s->f, "<circle clip-path='url(#plot)' cx='%.2f' cy='%.2f' r='2.5' "
                  "fill='%s' fill-opacity='%.2f'/>\n", px(s, x[i]), py(s, y[i]), color, opacity);
  }
}

static void segments(Svg *s, const float *seg, int n, const char *color, double width,
                     double opacity) {
  int i;
  if (n <= 0) return;
  fprintf(s->f, "<path clip-path='url(#plot)' fill='none' stroke='%s' "
                "stroke-width='%.1f' stroke-opacity='%.2f' d='", color, width, opacity);
  for (i = 0; i < n; i++)
    fprintf(s->f, "M%.2f %.2fL%.2f %.2f", px(s, seg[4 * i]), py(s, seg[4 * i + 1]),
            px(s, seg[4 * i + 2]), py(s, seg[4 * i + 3]));
  fputs("'/>\n", s->f);
}

static int col_of(const Trajectory *t, const char *name) {
  int j;
  for (j = 0; j < t->ncols; j++)
    if (SDL_strcasecmp(t->names[j], name) == 0) return j;
  return -1;
}

static void svg_time(App *a, Svg *s) {
  int k, j;
  for (k = 0; k < a->nfrozen; k++)
    for (j = 1; j < a->frozen[k].ncols && j < a->ncols; j++)
      if (a->plot_col[j])
        polyline(s, a->frozen[k].cols[0], a->frozen[k].cols[j], a->frozen[k].nrows,
                 1, palette[(j - 1) % 10], 1.2, false, 0.35);
  if (a->have_traj)
    for (j = 1; j < a->traj.ncols; j++)
      if (a->plot_col[j]) {
        polyline(s, a->traj.cols[0], a->traj.cols[j], a->traj.nrows, 1,
                 palette[(j - 1) % 10], 2.0, false, 1);
        legend_add(s, a->traj.names[j], palette[(j - 1) % 10], false);
      }
}

static void svg_phase(App *a, Svg *s) {
  PhasePlane *p = &a->pp;
  const char *xn = a->vars[p->xvar], *yn = a->vars[p->yvar];
  char label[128], xcolor[8], ycolor[8];
  int i, k;
  snprintf(xcolor, sizeof xcolor, "#%06x", PHASE_X_NULL_LIGHT);
  snprintf(ycolor, sizeof ycolor, "#%06x", PHASE_Y_NULL_LIGHT);
  /* Frozen nullclines as the plot draws them: all faded, or one alone. */
  for (k = 0; k < p->nfrozen; k++) {
    bool one = p->show_frozen == k + 1;
    if (p->show_frozen && !one) continue;
    segments(s, p->frozen[k].x, p->frozen[k].nx, xcolor,
             one ? PHASE_X_NULL_WIDTH : 1.6, one ? 1 : 0.35);
    segments(s, p->frozen[k].y, p->frozen[k].ny, ycolor,
             one ? PHASE_Y_NULL_WIDTH : 1.2, one ? 1 : 0.35);
  }
  if (p->nullclines) {
    segments(s, p->ncx, p->ncx_n, xcolor, PHASE_X_NULL_WIDTH, 1);
    segments(s, p->ncy, p->ncy_n, ycolor, PHASE_Y_NULL_WIDTH, 1);
    snprintf(label, sizeof label, "%s nullcline", xn);
    legend_add(s, label, xcolor, false);
    snprintf(label, sizeof label, "%s nullcline", yn);
    legend_add(s, label, ycolor, false);
  }
  for (k = 0; k < a->nfrozen; k++) {
    int jx = col_of(&a->frozen[k], xn), jy = col_of(&a->frozen[k], yn);
    if (jx > 0 && jy > 0)
      phase_path(s, &a->frozen[k], jx, jy, palette[0], 1.2, 0.35);
  }
  if (a->have_traj) {
    int jx = col_of(&a->traj, xn), jy = col_of(&a->traj, yn);
    if (jx > 0 && jy > 0) {
      phase_path(s, &a->traj, jx, jy, palette[0], 2.0, 1);
      legend_add(s, "trajectory", palette[0], false);
    }
  }
  for (i = 0; i < a->neq; i++) {
    Equilibrium *e = &a->eq[i];
    if (!app_equilibrium_current(a, e)) continue;
    for (k = 0; k < e->nmanifolds; k++) {
      Trajectory *t = &e->manifold[k];
      int jx = col_of(t, xn), jy = col_of(t, yn);
      const char *c = e->manifold_type[k] > 0 ? "#ff7f0e" : "#9467bd";
      if (jx > 0 && jy > 0) {
        phase_path(s, t, jx, jy, c, 1.6, 1);
        legend_add(s, e->manifold_type[k] > 0 ? "unstable manifold" : "stable manifold",
                   c, false);
      }
    }
  }
  for (i = 0; i < a->neq; i++) {
    double x = a->eq[i].x[p->xvar], y = a->eq[i].x[p->yvar];
    if (x < s->xmin || x > s->xmax || y < s->ymin || y > s->ymax) continue;
    bool current = app_equilibrium_current(a, &a->eq[i]);
    if (!current || a->eq[i].unstable < 0) {
      fprintf(s->f, "<rect x='-4.5' y='-4.5' width='9' height='9' fill='%s' "
                    "stroke='black' stroke-width='1.5' transform='translate(%.2f %.2f) rotate(%d)'>"
                    "<title>%s</title></rect>\n", current ? "#f0ad41" : "#b7c0cc",
              px(s, x), py(s, y), current ? 45 : 0,
              current ? "Stability unresolved" : "Earlier parameter values or map setting");
      continue;
    }
    fprintf(s->f, "<circle cx='%.2f' cy='%.2f' r='5.5' fill='%s' stroke='black' "
                  "stroke-width='1.5'/>\n",
            px(s, x), py(s, y), a->eq[i].unstable ? "white" : "black");
  }
}

static double auto_y(App *a, int i, int which) {
  if (a->au.yvar < 0) return a->au.info[i].norm;
  return (which ? a->au.umin : a->au.umax)[(size_t)i * a->nvars + a->au.yvar];
}

static void svg_auto(App *a, Svg *s, bool two) {
  AutoUI *u = &a->au;
  int i = 0, n = u->count;
  double *xs = malloc(sizeof(double) * (size_t)(n + 1));
  double *ys = malloc(sizeof(double) * (size_t)(n + 1));
  double *ys2 = malloc(sizeof(double) * (size_t)(n + 1));
  if (!xs || !ys || !ys2) goto done;
  while (i < n) {
    const xppe_auto_point_info *p0 = &u->info[i];
    int j = i, m = 0;
    int status = app_auto_stability(u, i);
    bool per = p0->periodic, st = status == 1;
    const char *c;
    if (!app_auto_visible(u, i, two)) {
      i++;
      continue;
    }
    if (app_auto_follows(u, i)) {
      xs[m] = u->info[i - 1].par1;
      ys[m] = two ? u->info[i - 1].par2 : auto_y(a, i - 1, 0);
      ys2[m] = two ? 0 : auto_y(a, i - 1, 1);
      m++;
    }
    while (j < n && app_auto_stability(u, j) == status &&
           (j == i || app_auto_follows(u, j))) {
      xs[m] = u->info[j].par1;
      ys[m] = two ? u->info[j].par2 : auto_y(a, j, 0);
      ys2[m] = two ? 0 : auto_y(a, j, 1);
      m++;
      j++;
    }
    c = two ? "#9467bd" : status < 0 ? "#808080"
      : per ? (st ? "#2ca02c" : "#1f77b4") : (st ? "#d62728" : "#333333");
    polyline(s, xs, ys, m, 1, c, st || two ? 2.2 : 1.4, status == 0 && !two, 1);
    if (per && !two && u->yvar >= 0) polyline(s, xs, ys2, m, 1, c, st ? 2.2 : 1.4, status == 0, 1);
    if (m == 1 && xs[0] >= s->xmin && xs[0] <= s->xmax) {
      for (int k = 0; k < (per && !two && u->yvar >= 0 ? 2 : 1); ++k) {
        double y = k ? ys2[0] : ys[0];
        if (y >= s->ymin && y <= s->ymax)
          fprintf(s->f, "<circle cx='%.2f' cy='%.2f' r='3.2' fill='%s'/>\n", px(s, xs[0]), py(s, y), c);
      }
    }
    if (!two && m > 0)
      legend_add(s, status < 0 ? "stability unknown" :
                 per ? (st ? "stable periodic orbits" : "unstable periodic orbits")
                     : (st ? "stable steady states" : "unstable steady states"),
                 c, status == 0);
    i = j > i ? j : i + 1;
  }
  for (i = 0; i < n; i++) {
    const xppe_auto_point_info *p = &u->info[i];
    double x, y;
    if (!p->label || !p->type_name[0] || !strcmp(p->type_name, "EP") ||
        !app_auto_visible(u, i, two))
      continue;
    x = p->par1;
    y = two ? p->par2 : auto_y(a, i, 0);
    if (x < s->xmin || x > s->xmax || y < s->ymin || y > s->ymax) continue;
    fprintf(s->f, "<circle cx='%.2f' cy='%.2f' r='3.5' fill='#ff7f0e'/>\n"
                  "<text x='%.2f' y='%.2f' fill='#c45f00' font-size='12'>%s</text>\n",
            px(s, x), py(s, y), px(s, x) + 6, py(s, y) - 6, p->type_name);
  }
  double cx, cy;
  if (!two && app_crossing_marker(a, &cx, &cy, NULL, 0) &&
      cx >= s->xmin && cx <= s->xmax && cy >= s->ymin && cy <= s->ymax) {
    fprintf(s->f, "<path d='M%.2f %.2f l6 6 -6 6 -6 -6 z' fill='#167b86'>"
                  "<title>Linear crossing (local estimate) %.17g, %.17g</title></path>\n",
            px(s, cx), py(s, cy) - 6, cx, cy);
    legend_add(s, "Linear crossing", "#167b86", false);
  }
  if (two && app_auto_visible(u, u->estimate_row - 1, true)) {
    const double *r = u->estimate;
    double x = r[XPPE_DZ_PAR1], y = r[XPPE_DZ_PAR2];
    if (x >= s->xmin && x <= s->xmax && y >= s->ymin && y <= s->ymax) {
      const char *label = r[XPPE_DZ_CANDIDATE] ? "BT candidate" : "Unresolved limit";
      const char *color = r[XPPE_DZ_CANDIDATE] ? "#13796b" : "#9b580f";
      fprintf(s->f, "<path d='M%.2f %.2f l6 6 -6 6 -6 -6 z' fill='%s'>"
                    "<title>%s (local estimate) %.17g, %.17g</title></path>\n",
              px(s, x), py(s, y) - 6, color, label, x, y);
      legend_add(s, label, color, false);
    }
  }
done:
  free(xs);
  free(ys);
  free(ys2);
}

static void fit(double *lo, double *hi, double v) {
  if (v < *lo) *lo = v;
  if (v > *hi) *hi = v;
}

/* Without a window (xpplab-batch): the limits the plot would take, the
   phase plane's from the model file, the others fitted to the data. */
static bool data_limits(App *a, FigureKind kind, FigureState *f) {
  double x0 = INFINITY, x1 = -INFINITY, y0 = INFINITY, y1 = -INFINITY, w[4], dx, dy;
  int i, j;
  memset(f, 0, sizeof *f);
  if (kind == FIG_PHASE) {
    if (a->nvars < 2 || !app_phase_window(a, w)) return false;
    if (a->pp.nullclines && !app_nullclines(a, w[0], w[1], w[2], w[3])) return false;
    a->pp.xlo = w[0];
    a->pp.xhi = w[1];
    a->pp.ylo = w[2];
    a->pp.yhi = w[3];
    x0 = w[0], x1 = w[1], y0 = w[2], y1 = w[3];
  } else if (kind == FIG_TIME) {
    for (i = 0; a->have_traj && i < a->traj.nrows; i++) {
      fit(&x0, &x1, a->traj.cols[0][i]);
      for (j = 1; j < a->traj.ncols; j++)
        if (a->plot_col[j] && isfinite(a->traj.cols[j][i])) fit(&y0, &y1, a->traj.cols[j][i]);
    }
  } else {
    for (i = 0; i < a->au.count; i++) {
      const xppe_auto_point_info *p = &a->au.info[i];
      if (!app_auto_visible(&a->au, i, kind == FIG_AUTO2)) continue;
      fit(&x0, &x1, p->par1);
      if (kind == FIG_AUTO2) {
        fit(&y0, &y1, p->par2);
      } else {
        if (isfinite(auto_y(a, i, 0))) fit(&y0, &y1, auto_y(a, i, 0));
        if (isfinite(auto_y(a, i, 1))) fit(&y0, &y1, auto_y(a, i, 1));
      }
    }
  }
  double cx, cy;
  if (kind == FIG_AUTO && app_crossing_marker(a, &cx, &cy, NULL, 0)) {
    fit(&x0, &x1, cx);
    fit(&y0, &y1, cy);
  }
  if (kind == FIG_AUTO2 && app_auto_visible(&a->au, a->au.estimate_row - 1, true)) {
    fit(&x0, &x1, a->au.estimate[XPPE_DZ_PAR1]);
    fit(&y0, &y1, a->au.estimate[XPPE_DZ_PAR2]);
  }
  if (!(x1 >= x0) || !(y1 >= y0)) return false;
  dx = kind == FIG_PHASE ? 0 : 0.05 * (x1 - x0);
  dy = kind == FIG_PHASE ? 0 : 0.05 * (y1 - y0);
  if (kind == FIG_AUTO || kind == FIG_AUTO2) {
    if (x1 - x0 <= 1e-6 * fmax(1., fabs(x0))) dx = fmax(0.05 * fabs(x0), 1e-3);
    if (y1 - y0 <= 1e-6 * fmax(1., fabs(y0))) dy = fmax(0.05 * fabs(y0), 1e-3);
  }
  f->xmin = x0 - dx;
  f->xmax = x1 + dx;
  f->ymin = y0 - dy;
  f->ymax = y1 + dy;
  f->valid = true;
  return true;
}

bool export_svg(App *a, FigureKind kind, const char *path) {
  Svg s;
  FigureState fitted;
  const FigureState *fig = &g_figures[kind];
  char ylabel[128];
  const char *xlabel = "t";
  if (!fig->valid && a->batch && data_limits(a, kind, &fitted)) fig = &fitted;
  if (!fig->valid) {
    app_log(a, "error: show the %s first, then export it.", figure_name(kind));
    return false;
  }
  if (!svg_begin(&s, path, fig)) {
    app_log(a, "error: cannot write %s", path);
    return false;
  }
  ylabel[0] = '\0';
  if (kind == FIG_PHASE) {
    xlabel = a->vars[a->pp.xvar];
    snprintf(ylabel, sizeof ylabel, "%s", a->vars[a->pp.yvar]);
  } else if (kind == FIG_AUTO || kind == FIG_AUTO2) {
    xlabel = app_auto_axis(a, kind == FIG_AUTO2, false);
    if (kind == FIG_AUTO2)
      snprintf(ylabel, sizeof ylabel, "%s", app_auto_axis(a, true, true));
    else if (a->au.yvar < 0)
      snprintf(ylabel, sizeof ylabel, "norm");
    else
      snprintf(ylabel, sizeof ylabel, "%s (max / min)", a->vars[a->au.yvar]);
  }
  axes(&s, xlabel, ylabel);
  if (kind == FIG_TIME) svg_time(a, &s);
  if (kind == FIG_PHASE) svg_phase(a, &s);
  if (kind == FIG_AUTO) svg_auto(a, &s, false);
  if (kind == FIG_AUTO2) svg_auto(a, &s, true);
  svg_notes(a, kind, &s);
  svg_end(&s);
  app_log(a, "Saved %s (vector figure).", path);
  return true;
}
