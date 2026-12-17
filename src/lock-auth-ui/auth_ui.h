/*
 * auth_ui.h: calm, animated authentication panel for the dwm lock screen.
 *
 * Included by auth_x11.c (xsecurelock 1.9.0, modified copy next to this file).
 * It replaces the text layout of DisplayMessage() with cairo/pango drawing.
 * The authentication logic of auth_x11.c is unchanged; only its waits now go
 * through UiWait(), which keeps animating while it waits.
 *
 * Scenes:
 *   fingerprint: ready / not recognised / adjust finger, with a ring that
 *                empties over XSECURELOCK_FPRINT_TIMEOUT seconds;
 *   password:    avatar, name, a field with dots, then "checking" and, when
 *                PAM rejects a typed password, "wrong password";
 *   message:     any other PAM text.
 * Scene changes crossfade. Nothing is redrawn while nothing moves.
 *
 * The drawing code only receives the number of typed characters (asterisks
 * mode) and never the password itself. Other password modes show no length.
 *
 * The panel fills the interior of the saver's centre box (720x340 HUD box,
 * 16 px under its title, above its hint line), so it needs no frame of its own.
 */
#include <cairo-xlib.h>
#include <cairo.h>
#include <errno.h>
#include <math.h>
#include <pango/pangocairo.h>

#define UI_W 696
#define UI_H 280
#define UI_Y_SHIFT (-14) /* box interior centre relative to the screen centre */
#define UI_FADE 0.36     /* scene transition, seconds */
#define UI_MAX_DOTS 64

#define UI_TEXT 0xe6e9ec
#define UI_STEEL 0x8a9099
#define UI_DIM 0x50575e
#define UI_LINE 0x22272c
#define UI_FIELD 0x0b0d10
#define UI_ACCENT 0x5aa9ff
#define UI_ERROR 0xe5646e

#define UI_FONT_TITLE "JetBrains Mono Light 14"
#define UI_FONT_LABEL "JetBrains Mono Medium 8.5"
#define UI_FONT_NAME "JetBrains Mono Medium 10"
#define UI_FONT_INITIAL "JetBrains Mono Light 16"
#define UI_FONT_FIELD "JetBrains Mono 10.5"
#define UI_FONT_MESSAGE "JetBrains Mono Light 12"

enum UiKind {
  UI_NONE,
  UI_FINGER,
  UI_NOMATCH,
  UI_RETRY,
  UI_PASSWORD,
  UI_CHECKING,
  UI_FAILED,
  UI_MESSAGE,
};

struct UiView {
  enum UiKind kind;
  double t0;        /* when this scene started (monotonic seconds) */
  char title[200];  /* fingerprint headline, or the message text */
  int warning;      /* message scene: draw as an error */
  /* password family */
  int echo;            /* visible input (username prompts) */
  int show_dots;       /* asterisks mode: one dot per character */
  int count;           /* characters typed; never the characters */
  char echo_text[260]; /* only for visible prompts */
  char placeholder[64];
  double dot_t[UI_MAX_DOTS]; /* when each visible dot appeared */
  int gone_idx;              /* last removed dot, shrinking out */
  double gone_t;
  double key_t; /* last keystroke, for the hidden-length accent pulse */
};

static struct UiView ui_cur, ui_prev;
static double ui_fade_t0 = -100;
static double ui_fp_timeout = 10;
static double ui_fp_deadline = 0;
static double ui_ring_from = 1, ui_ring_t0 = -100;
static int ui_fp_seen = 0;
static int ui_caps = 0;
static int ui_need_redraw = 0;
static int ui_windows_dirty = 1;
static double ui_hold_until = 0;
static int ui_xkb_event_base = -1;
static cairo_font_options_t *ui_font_options = NULL;
static Pixmap ui_pix[MAX_WINDOWS];
static GC ui_gc = None; /* no graphics exposures: copies must not wake us */
static double ui_next_frame = 0;
static int ui_pix_w[MAX_WINDOWS], ui_pix_h[MAX_WINDOWS];

void UpdatePerMonitorWindows(int monitors_changed, int region_w, int region_h,
                             int x_offset, int y_offset);

static double UiNow(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return ts.tv_sec + ts.tv_nsec / 1e9;
}

static double UiClamp(double v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

static double UiEase(double t) {
  t = UiClamp(t);
  return 1 - (1 - t) * (1 - t) * (1 - t);
}

static unsigned UiMix(unsigned a, unsigned b, double t) {
  t = UiClamp(t);
  unsigned out = 0;
  for (int shift = 0; shift <= 16; shift += 8) {
    double ca = (a >> shift) & 255, cb = (b >> shift) & 255;
    out |= (unsigned)(ca + (cb - ca) * t + 0.5) << shift;
  }
  return out;
}

static void UiColor(cairo_t *cr, unsigned rgb, double alpha) {
  cairo_set_source_rgba(cr, ((rgb >> 16) & 255) / 255.0,
                        ((rgb >> 8) & 255) / 255.0, (rgb & 255) / 255.0,
                        UiClamp(alpha));
}

/* Draw text. align: 0 = centred on x, -1 = starting at x. Returns its width.
 * spacing is letter spacing in points; wrap > 0 wraps and centres lines. */
static double UiText(cairo_t *cr, const char *font, double spacing,
                     const char *text, double x, double top, unsigned rgb,
                     double alpha, int align, int wrap) {
  PangoLayout *l = pango_cairo_create_layout(cr);
  if (ui_font_options) {
    pango_cairo_context_set_font_options(pango_layout_get_context(l),
                                         ui_font_options);
    pango_layout_context_changed(l);
  }
  PangoFontDescription *fd = pango_font_description_from_string(font);
  pango_layout_set_font_description(l, fd);
  pango_font_description_free(fd);
  if (spacing > 0) {
    PangoAttrList *attrs = pango_attr_list_new();
    pango_attr_list_insert(
        attrs, pango_attr_letter_spacing_new((int)(spacing * PANGO_SCALE)));
    pango_layout_set_attributes(l, attrs);
    pango_attr_list_unref(attrs);
  }
  if (wrap > 0) {
    pango_layout_set_width(l, wrap * PANGO_SCALE);
    pango_layout_set_wrap(l, PANGO_WRAP_WORD_CHAR);
    pango_layout_set_alignment(l, PANGO_ALIGN_CENTER);
  }
  pango_layout_set_text(l, text, -1);
  PangoRectangle ink, logical;
  pango_layout_get_pixel_extents(l, &ink, &logical);
  double w = logical.width;
  if (spacing > 0 && wrap <= 0) {
    w -= spacing * 96.0 / 72.0; /* trailing spacing after the last glyph */
  }
  double left = x;
  if (wrap > 0) {
    left = x - wrap / 2.0;
  } else if (align == 0) {
    left = x - w / 2.0;
  }
  UiColor(cr, rgb, alpha);
  cairo_move_to(cr, left, top);
  pango_cairo_show_layout(cr, l);
  g_object_unref(l);
  return w;
}

/* Height of wrapped text, for vertical centring of messages. */
static int UiTextHeight(cairo_t *cr, const char *font, const char *text,
                        int wrap) {
  PangoLayout *l = pango_cairo_create_layout(cr);
  PangoFontDescription *fd = pango_font_description_from_string(font);
  pango_layout_set_font_description(l, fd);
  pango_font_description_free(fd);
  pango_layout_set_width(l, wrap * PANGO_SCALE);
  pango_layout_set_wrap(l, PANGO_WRAP_WORD_CHAR);
  pango_layout_set_text(l, text, -1);
  PangoRectangle logical;
  pango_layout_get_pixel_extents(l, NULL, &logical);
  g_object_unref(l);
  return logical.height;
}

/* ---- fingerprint family ------------------------------------------------- */

/* A quiet, stylised print: open ridges with uneven ends, a few broken. */
static void UiFingerprint(cairo_t *cr, double cx, double cy, unsigned rgb,
                          double alpha) {
  static const double segs[][3] = {
      /* radius, from, to (degrees, 270 = top) */
      {3.5, 180, 360},   {7.5, 150, 395},   {11.5, 135, 250}, {11.5, 262, 410},
      {15.5, 125, 300},  {15.5, 312, 420},  {19.5, 118, 205}, {19.5, 217, 425},
      {23.5, 128, 330},  {23.5, 342, 415},  {27.5, 142, 240}, {27.5, 252, 400},
      {31.5, 160, 318},  {31.5, 330, 383},  {35.5, 190, 300},
  };
  cairo_save(cr);
  cairo_set_line_width(cr, 1.6);
  cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
  UiColor(cr, rgb, alpha);
  for (size_t i = 0; i < sizeof(segs) / sizeof(*segs); ++i) {
    cairo_save(cr);
    cairo_translate(cr, cx, cy + 3);
    cairo_scale(cr, 0.8, 1.0);
    cairo_new_sub_path(cr);
    cairo_arc(cr, 0, 0, segs[i][0], segs[i][1] * M_PI / 180,
              segs[i][2] * M_PI / 180);
    cairo_restore(cr);
    cairo_stroke(cr);
  }
  cairo_restore(cr);
}

static double UiRingFraction(double now) {
  double frac = 1;
  if (ui_fp_timeout > 0) {
    frac = UiClamp((ui_fp_deadline - now) / ui_fp_timeout);
  }
  /* A new attempt refills the ring smoothly instead of jumping. */
  double k = UiEase((now - ui_ring_t0) / 0.45);
  return ui_ring_from + (frac - ui_ring_from) * k;
}

/* Parts of a scene, so a transition can keep shapes and swap words. */
#define UI_SHAPES 1
#define UI_WORDS 2

static void UiFingerColors(const struct UiView *v, double now, unsigned *ring,
                           unsigned *glyph) {
  double t = now - v->t0;
  *ring = UI_ACCENT;
  *glyph = UI_STEEL;
  if (v->kind == UI_NOMATCH) {
    *ring = UI_ERROR;
    *glyph = UiMix(UI_ERROR, UI_STEEL, (t - 0.5) / 0.6);
  } else if (v->kind == UI_RETRY) {
    *ring = UI_TEXT;
    *glyph = UI_TEXT;
  }
}

static void UiDrawFinger(cairo_t *cr, const struct UiView *v,
                         const struct UiView *from, double mix, double now,
                         double cx, double cy, int parts) {
  double t = now - v->t0;
  unsigned ring, glyph;
  UiFingerColors(v, now, &ring, &glyph);
  if (from) { /* colours glide from the previous fingerprint scene */
    unsigned ring0, glyph0;
    UiFingerColors(from, now, &ring0, &glyph0);
    ring = UiMix(ring0, ring, mix);
    glyph = UiMix(glyph0, glyph, mix);
  }
  double shake = 0;
  if (v->kind == UI_NOMATCH && t < 0.55) {
    shake = 9 * exp(-6 * t) * sin(2 * M_PI * 7 * t);
  }
  double breathe = 0.80 + 0.20 * (0.5 + 0.5 * sin(2 * M_PI * now / 2.6));
  double glyph_a = 1;
  if (v->kind == UI_FINGER) glyph_a = breathe;
  if (from && from->kind == UI_FINGER) glyph_a = breathe + (1 - breathe) * mix;
  if (from && v->kind == UI_FINGER) glyph_a = 1 + (breathe - 1) * mix;
  double gy = cy - 40, rr = 48;

  if (parts & UI_SHAPES) {
    cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
    cairo_set_line_width(cr, 2);
    UiColor(cr, UI_LINE, 1);
    cairo_new_sub_path(cr);
    cairo_arc(cr, cx, gy, rr, 0, 2 * M_PI);
    cairo_stroke(cr);
    double a0 = -M_PI / 2, a1;
    if (ui_fp_timeout > 0) {
      a1 = a0 + 2 * M_PI * UiRingFraction(now);
    } else { /* no known timeout: a slowly turning arc */
      a0 += fmod(now * 0.6, 1.0) * 2 * M_PI;
      a1 = a0 + 1.3;
    }
    if (a1 > a0 + 0.01) {
      cairo_set_line_width(cr, 8);
      UiColor(cr, ring, 0.10 * breathe);
      cairo_new_sub_path(cr);
      cairo_arc(cr, cx, gy, rr, a0, a1);
      cairo_stroke(cr);
      cairo_set_line_width(cr, 2.2);
      UiColor(cr, ring, 0.95);
      cairo_new_sub_path(cr);
      cairo_arc(cr, cx, gy, rr, a0, a1);
      cairo_stroke(cr);
    }
    UiFingerprint(cr, cx + shake, gy, glyph, glyph_a);
  }

  if (parts & UI_WORDS) {
    UiText(cr, UI_FONT_TITLE, 0, v->title, cx + shake * 0.4, cy + 26,
           v->kind == UI_NOMATCH ? UiMix(UI_ERROR, UI_TEXT, (t - 0.9) / 0.8)
                                 : UI_TEXT,
           1, 0, 0);
    char sub[64];
    if (v->kind == UI_NOMATCH) {
      snprintf(sub, sizeof(sub), "TRY AGAIN");
    } else if (ui_fp_timeout <= 0) {
      snprintf(sub, sizeof(sub), "OR WAIT FOR THE PASSWORD");
    } else {
      double left = ui_fp_deadline - now;
      if (left > 0.05) {
        snprintf(sub, sizeof(sub), "PASSWORD IN %d S", (int)ceil(left - 0.05));
      } else {
        snprintf(sub, sizeof(sub), "SWITCHING TO PASSWORD");
      }
    }
    UiText(cr, UI_FONT_LABEL, 1.3, sub, cx, cy + 62, UI_STEEL, 1, 0, 0);
  }
}

/* ---- password family ---------------------------------------------------- */

static const char *UiStatus(const struct UiView *v, unsigned *rgb) {
  *rgb = UI_STEEL;
  if (v->kind == UI_FAILED) {
    *rgb = UI_ERROR;
    return "WRONG PASSWORD";
  }
  if (v->kind == UI_CHECKING) return "CHECKING";
  if (ui_caps && !v->echo) {
    *rgb = UI_ACCENT;
    return "CAPS LOCK IS ON";
  }
  return NULL;
}

static void UiDrawPassword(cairo_t *cr, const struct UiView *v, double now,
                           double cx, double cy, int parts) {
  double t = now - v->t0;
  double shake = 0;
  if (v->kind == UI_FAILED && t < 0.6) {
    shake = 11 * exp(-5.5 * t) * sin(2 * M_PI * 6.5 * t);
  }

  if (parts & UI_WORDS) {
    unsigned rgb;
    const char *status = UiStatus(v, &rgb);
    if (status) {
      UiText(cr, UI_FONT_LABEL, 1.3, status, cx + shake * 0.5, cy + 46, rgb, 1,
             0, 0);
    }
  }
  if (!(parts & UI_SHAPES)) return;

  if (show_username && username[0]) {
    double ay = cy - 86;
    cairo_set_line_width(cr, 1.4);
    UiColor(cr, UI_STEEL, 0.55);
    cairo_new_sub_path(cr);
    cairo_arc(cr, cx, ay, 23, 0, 2 * M_PI);
    cairo_stroke(cr);
    char initial[8] = {0};
    int n = mblen(username, strlen(username));
    if (n <= 0 || n > 4) n = 1;
    memcpy(initial, username, n);
    if (n == 1 && initial[0] >= 'a' && initial[0] <= 'z') initial[0] -= 32;
    UiText(cr, UI_FONT_INITIAL, 0, initial, cx, ay - 13, UI_TEXT, 1, 0, 0);
    UiText(cr, UI_FONT_NAME, 1.0, username, cx, cy - 52, UI_TEXT, 0.92, 0, 0);
  }

  /* field */
  double fw = 320, fh = 40, fx = cx - fw / 2 + shake, fy = cy - 14;
  UiColor(cr, UI_FIELD, 1);
  cairo_rectangle(cr, fx, fy, fw, fh);
  cairo_fill(cr);
  cairo_set_line_width(cr, 1);
  UiColor(cr, UI_LINE, 1);
  cairo_rectangle(cr, fx + 0.5, fy + 0.5, fw - 1, fh - 1);
  cairo_stroke(cr);
  unsigned accent = UI_ACCENT;
  double accent_a = 0.9;
  double pulse = 0.5 + 0.5 * cos(2 * M_PI * t * 1.2); /* 1 at the start */
  if (v->kind == UI_FAILED) {
    accent = UiMix(UI_ACCENT, UI_ERROR, t / 0.12);
  } else if (v->kind == UI_CHECKING) {
    double k = UiEase(t / 0.3);
    accent = UiMix(UI_ACCENT, UI_STEEL, k);
    accent_a = 0.9 + (0.35 + 0.3 * pulse - 0.9) * k;
  }
  UiColor(cr, accent, accent_a);
  cairo_rectangle(cr, fx, fy + fh - 2, fw, 2);
  cairo_fill(cr);

  double mid = fy + (fh - 2) / 2;
  double caret_x = fx + 16;
  if (v->echo) {
    double w = 0;
    if (v->echo_text[0]) {
      w = UiText(cr, UI_FONT_FIELD, 0, v->echo_text, fx + 16, mid - 9,
                 UI_TEXT, 1, -1, 0);
    }
    caret_x = fx + 16 + w + 3;
  } else if (v->show_dots) {
    const double step = 15, r = 3.6;
    int cap = (int)((fw - 40) / step);
    int shown = v->count < cap ? v->count : cap;
    int first = v->count - shown; /* only the last `cap` dots stay visible */
    unsigned dot = v->kind == UI_FAILED ? UiMix(UI_TEXT, UI_ERROR, t / 0.12)
                                        : UI_TEXT;
    for (int i = 0; i < shown; ++i) {
      int idx = first + i;
      double born = idx < UI_MAX_DOTS ? v->dot_t[idx] : v->t0 - 1;
      double k = UiEase((now - born) / 0.16);
      double a = k;
      if (v->kind == UI_CHECKING) {
        double wave = 0.5 + 0.5 * cos(2 * M_PI * (t * 1.2 - i * 0.07));
        a *= 1 - UiEase(t / 0.3) * 0.55 * (1 - wave);
      }
      UiColor(cr, dot, a);
      cairo_new_sub_path(cr);
      cairo_arc(cr, fx + 20 + i * step, mid, r * (0.45 + 0.55 * k), 0,
                2 * M_PI);
      cairo_fill(cr);
    }
    double g = (now - v->gone_t) / 0.14;
    if (g < 1 && v->gone_idx >= first && v->gone_idx - first < cap) {
      UiColor(cr, UI_TEXT, 1 - g);
      cairo_new_sub_path(cr);
      cairo_arc(cr, fx + 20 + (v->gone_idx - first) * step, mid,
                r * (1 - 0.6 * UiEase(g)), 0, 2 * M_PI);
      cairo_fill(cr);
    }
    caret_x = shown ? fx + 20 + shown * step - 6 : fx + 16;
  }
  if (!v->echo && v->count == 0 && v->kind == UI_PASSWORD) {
    UiText(cr, UI_FONT_FIELD, 0, v->placeholder, fx + 24, mid - 9, UI_DIM, 1,
           -1, 0);
  }
  if (v->kind == UI_PASSWORD) {
    UiColor(cr, UI_ACCENT, 0.95);
    cairo_rectangle(cr, caret_x, mid - 9, 1.6, 18);
    cairo_fill(cr);
  }
}

/* ---- messages ----------------------------------------------------------- */

static void UiDrawMessage(cairo_t *cr, const struct UiView *v, double cx,
                          double cy) {
  int wrap = 560;
  int h = UiTextHeight(cr, UI_FONT_MESSAGE, v->title, wrap);
  UiText(cr, UI_FONT_MESSAGE, 0, v->title, cx, cy - h / 2.0,
         v->warning ? UI_ERROR : UI_TEXT, 1, 0, wrap);
}

/* ---- scene management --------------------------------------------------- */

static int UiFamily(enum UiKind k) {
  switch (k) {
    case UI_FINGER:
    case UI_NOMATCH:
    case UI_RETRY:
      return 1;
    case UI_PASSWORD:
    case UI_CHECKING:
    case UI_FAILED:
      return 2;
    case UI_MESSAGE:
      return 3;
    default:
      return 0;
  }
}

static void UiDrawView(cairo_t *cr, const struct UiView *v,
                       const struct UiView *from, double mix, double now,
                       double cx, double cy, int parts) {
  switch (UiFamily(v->kind)) {
    case 1:
      UiDrawFinger(cr, v, from, mix, now, cx, cy, parts);
      break;
    case 2:
      UiDrawPassword(cr, v, now, cx, cy, parts);
      break;
    case 3:
      if (parts & UI_WORDS) UiDrawMessage(cr, v, cx, cy);
      break;
    default:
      break;
  }
}

static void UiLayer(cairo_t *cr, const struct UiView *v,
                    const struct UiView *from, double mix, double now,
                    double cx, double cy, int parts, double alpha) {
  if (alpha <= 0.002) return;
  if (alpha >= 0.998) {
    UiDrawView(cr, v, from, mix, now, cx, cy, parts);
    return;
  }
  cairo_push_group(cr);
  UiDrawView(cr, v, from, mix, now, cx, cy, parts);
  cairo_pop_group_to_source(cr);
  cairo_paint_with_alpha(cr, alpha);
}

/* Transitions: within a family the shapes stay and only the words swap
 * (out, then in); between families the whole scene fades out, then the new
 * one rises in. Words never overlap. */
static void UiPaint(cairo_t *cr, int w, int h, double now) {
  UiColor(cr, 0x000000, 1);
  cairo_paint(cr);
  double cx = w / 2.0, cy = h / 2.0;
  double p = UiClamp((now - ui_fade_t0) / UI_FADE);
  if (p >= 1 || ui_prev.kind == UI_NONE) {
    UiLayer(cr, &ui_cur, NULL, 1, now, cx, cy, UI_SHAPES | UI_WORDS,
            ui_prev.kind == UI_NONE ? UiEase(p) : 1);
    return;
  }
  double out = 1 - UiEase(p * 2);        /* first half */
  double in = UiEase(p * 2 - 1);         /* second half */
  int fam = UiFamily(ui_cur.kind);
  if (fam == UiFamily(ui_prev.kind) && fam != 3) {
    UiLayer(cr, &ui_cur, fam == 1 ? &ui_prev : NULL, UiEase(p), now, cx, cy,
            UI_SHAPES, 1);
    UiLayer(cr, &ui_prev, NULL, 1, now, cx, cy, UI_WORDS, out);
    UiLayer(cr, &ui_cur, NULL, 1, now, cx, cy, UI_WORDS, in);
  } else {
    UiLayer(cr, &ui_prev, NULL, 1, now, cx, cy - 6 * (1 - out),
            UI_SHAPES | UI_WORDS, out);
    UiLayer(cr, &ui_cur, NULL, 1, now, cx, cy + 10 * (1 - in),
            UI_SHAPES | UI_WORDS, in);
  }
}

static void UiFreePixmap(size_t i) {
  if (ui_pix[i] != None) {
    XFreePixmap(display, ui_pix[i]);
    ui_pix[i] = None;
  }
}

static void UiRender(void) {
  if (ui_cur.kind == UI_NONE) return;
  if (per_monitor_windows_dirty || ui_windows_dirty) {
    for (size_t i = 0; i < MAX_WINDOWS; ++i) UiFreePixmap(i);
    UpdatePerMonitorWindows(per_monitor_windows_dirty, UI_W, UI_H, x_offset,
                            y_offset + UI_Y_SHIFT);
    per_monitor_windows_dirty = 0;
    ui_windows_dirty = 0;
  }
  if (!ui_font_options) {
    ui_font_options = cairo_font_options_create();
    cairo_font_options_set_antialias(ui_font_options, CAIRO_ANTIALIAS_GRAY);
    cairo_font_options_set_hint_metrics(ui_font_options,
                                        CAIRO_HINT_METRICS_OFF);
  }
  double now = UiNow();
  int screen = DefaultScreen(display);
  if (ui_gc == None) {
    XGCValues gcv;
    gcv.graphics_exposures = False;
    ui_gc = XCreateGC(display, RootWindow(display, screen), GCGraphicsExposures,
                      &gcv);
  }
  for (size_t i = 0; i < num_windows; ++i) {
    if (ui_pix[i] == None) {
      Window root;
      int x, y;
      unsigned int w, h, border, depth;
      if (!XGetGeometry(display, windows[i], &root, &x, &y, &w, &h, &border,
                        &depth)) {
        continue;
      }
      ui_pix[i] = XCreatePixmap(display, windows[i], w, h,
                                DefaultDepth(display, screen));
      ui_pix_w[i] = w;
      ui_pix_h[i] = h;
    }
    cairo_surface_t *s =
        cairo_xlib_surface_create(display, ui_pix[i],
                                  DefaultVisual(display, screen), ui_pix_w[i],
                                  ui_pix_h[i]);
    cairo_t *cr = cairo_create(s);
    UiPaint(cr, ui_pix_w[i], ui_pix_h[i], now);
    cairo_destroy(cr);
    cairo_surface_flush(s);
    cairo_surface_destroy(s);
    XCopyArea(display, ui_pix[i], windows[i], ui_gc, 0, 0, ui_pix_w[i],
              ui_pix_h[i], 0, 0);
  }
  XFlush(display);
}

static void UiUpdateCaps(void) {
#ifdef HAVE_XKB_EXT
  XkbStateRec state;
  if (have_xkb_ext && XkbGetState(display, XkbUseCoreKbd, &state) == Success) {
    int caps = !!(state.locked_mods & LockMask);
    if (caps != ui_caps) {
      ui_caps = caps;
      ui_need_redraw = 1;
    }
  }
#endif
}

static void UiSetScene(enum UiKind kind) {
  double now = UiNow();
  if (kind == ui_cur.kind) return;
  ui_prev = ui_cur;
  ui_fade_t0 = now;
  ui_cur.kind = kind;
  ui_cur.t0 = now;
  ui_need_redraw = 1;
  /* Optional burn-in mitigation moves the panel between scenes, not frames. */
  if (burnin_mitigation_max_offset_change > 0) {
    x_offset += rand() % (2 * burnin_mitigation_max_offset_change + 1) -
                burnin_mitigation_max_offset_change;
    y_offset += rand() % (2 * burnin_mitigation_max_offset_change + 1) -
                burnin_mitigation_max_offset_change;
    if (x_offset < -burnin_mitigation_max_offset)
      x_offset = -burnin_mitigation_max_offset;
    if (x_offset > burnin_mitigation_max_offset)
      x_offset = burnin_mitigation_max_offset;
    if (y_offset < -burnin_mitigation_max_offset)
      y_offset = -burnin_mitigation_max_offset;
    if (y_offset > burnin_mitigation_max_offset)
      y_offset = burnin_mitigation_max_offset;
    ui_windows_dirty = 1;
  }
}

static int UiContains(const char *haystack, const char *needle) {
  return strcasestr(haystack, needle) != NULL;
}

/* Map a PAM message onto a scene. */
static void UiShowMessage(const char *str, int is_warning) {
  double now = UiNow();
  enum UiKind kind = UI_MESSAGE;
  const char *title = str;
  if (UiContains(str, "timed out") && UiFamily(ui_cur.kind) == 1) {
    /* The fingerprint wait is over: drain the ring, the password follows. */
    ui_ring_from = UiRingFraction(now);
    ui_ring_t0 = now;
    ui_fp_deadline = now;
    if (ui_cur.kind != UI_FINGER) {
      UiSetScene(UI_FINGER);
      snprintf(ui_cur.title, sizeof(ui_cur.title), "%s",
               "Touch the fingerprint sensor");
    }
    ui_hold_until = 0;
    ui_need_redraw = 1;
    return;
  }
  if (UiContains(str, "failed to match") || UiContains(str, "no match")) {
    kind = UI_NOMATCH;
    title = "Not recognised";
  } else if (UiContains(str, "too fast") || UiContains(str, "too short") ||
             (UiContains(str, "finger") &&
              (UiContains(str, "remove") || UiContains(str, "again") ||
               UiContains(str, "center") || UiContains(str, "centre")))) {
    kind = UI_RETRY;
    if (UiContains(str, "too fast") || UiContains(str, "too short")) {
      title = "Too quick, touch and hold";
    } else if (UiContains(str, "center") || UiContains(str, "centre")) {
      title = "Centre your finger on the sensor";
    } else {
      title = "Lift your finger and touch again";
    }
  } else if (!is_warning && UiContains(str, "finger") &&
             (UiContains(str, "place") || UiContains(str, "swipe") ||
              UiContains(str, "touch") || UiContains(str, "scan"))) {
    kind = UI_FINGER;
    title = "Touch the fingerprint sensor";
    /* Each attempt has its own timeout in pam_fprintd. */
    double before = ui_cur.kind == UI_NONE ? 0 : UiRingFraction(now);
    ui_fp_deadline = now + ui_fp_timeout;
    ui_ring_from = ui_fp_seen ? before : 1;
    ui_ring_t0 = now;
    ui_fp_seen = 1;
  }
  if (kind == ui_cur.kind && kind == UI_MESSAGE &&
      strcmp(ui_cur.title, title) != 0) {
    ui_cur.kind = UI_NONE; /* force a crossfade between two messages */
  }
  UiSetScene(kind);
  snprintf(ui_cur.title, sizeof(ui_cur.title), "%s", title);
  ui_cur.warning = is_warning;
  /* Keep short-lived feedback on screen long enough to read. */
  if (kind == UI_NOMATCH) ui_hold_until = now + 1.1;
  if (kind == UI_RETRY) ui_hold_until = now + 0.8;
  if (kind == UI_MESSAGE) ui_hold_until = now + 1.2;
}

static void UiSetChecking(void) {
  if (UiFamily(ui_cur.kind) == 2) {
    UiSetScene(UI_CHECKING);
  }
}

static void UiSetFailed(void) {
  if (UiFamily(ui_cur.kind) == 2) {
    struct UiView keep = ui_cur;
    UiSetScene(UI_FAILED);
    ui_prev = keep;
    ui_fade_t0 = -100; /* same layout: no crossfade, the shake carries it */
  }
}

/* Called on every redraw of a prompt. Only the length reaches us. */
static void UiPromptUpdate(const char *msg, int echo, int count,
                           const char *echo_text, size_t echo_len) {
  double now = UiNow();
  if (ui_cur.kind != UI_PASSWORD) {
    UiSetScene(UI_PASSWORD);
    ui_cur.count = 0;
    ui_cur.gone_t = -100;
    ui_cur.key_t = -100;
    ui_cur.echo = echo;
    ui_cur.show_dots = !echo && password_prompt == PASSWORD_PROMPT_ASTERISKS;
    /* "Password:" becomes the placeholder; other prompts keep their text. */
    char p[64];
    snprintf(p, sizeof(p), "%s", msg ? msg : "");
    size_t n = strlen(p);
    while (n > 0 && (p[n - 1] == ' ' || p[n - 1] == ':')) p[--n] = 0;
    snprintf(ui_cur.placeholder, sizeof(ui_cur.placeholder), "%s",
             n ? p : "Password");
    UiUpdateCaps();
  }
  if (count != ui_cur.count) {
    ui_cur.key_t = now;
    if (count > ui_cur.count) {
      for (int i = ui_cur.count; i < count && i < UI_MAX_DOTS; ++i) {
        ui_cur.dot_t[i] = now;
      }
    } else if (count == ui_cur.count - 1) {
      ui_cur.gone_idx = count;
      ui_cur.gone_t = now;
    }
    ui_cur.count = count;
    ui_need_redraw = 1;
  }
  if (echo) {
    if (echo_len >= sizeof(ui_cur.echo_text)) {
      echo_len = sizeof(ui_cur.echo_text) - 1;
    }
    if (echo_len != strlen(ui_cur.echo_text) ||
        memcmp(ui_cur.echo_text, echo_text, echo_len) != 0) {
      memcpy(ui_cur.echo_text, echo_text, echo_len);
      ui_cur.echo_text[echo_len] = 0;
      ui_need_redraw = 1;
    }
  }
}

static int UiAnimating(double now) {
  if (now - ui_fade_t0 < UI_FADE) return 2;
  switch (ui_cur.kind) {
    case UI_FINGER:
    case UI_RETRY:
      return 1;
    case UI_NOMATCH:
      return now - ui_cur.t0 < 1.6 ? 2 : 1;
    case UI_CHECKING:
      return 1;
    case UI_FAILED:
      return now - ui_cur.t0 < 0.7 ? 2 : 0;
    case UI_PASSWORD:
      if (now - ui_cur.gone_t < 0.16 || now - ui_cur.key_t < 0.4) return 2;
      for (int i = 0; i < ui_cur.count && i < UI_MAX_DOTS; ++i) {
        if (now - ui_cur.dot_t[i] < 0.18) return 2;
      }
      return 0;
    default:
      return 0;
  }
}

static void UiHandleEvents(void) {
  while (XPending(display)) {
    XEvent ev;
    XNextEvent(display, &ev);
    if (IsMonitorChangeEvent(display, ev.type)) {
      per_monitor_windows_dirty = 1;
      ui_need_redraw = 1;
    } else if (ev.type == Expose) {
      ui_need_redraw = 1;
    } else if (ui_xkb_event_base >= 0 && ev.type == ui_xkb_event_base) {
      UiUpdateCaps();
    }
  }
}

/* Wait up to max_s for fd to become readable (fd < 0: just wait), drawing
 * frames while something moves. Returns 1 when fd is readable. */
static int UiWait(int fd, double max_s) {
  double end = UiNow() + max_s;
  for (;;) {
    UiHandleEvents();
    double now = UiNow();
    int anim = UiAnimating(now);
    /* Draw at most one frame per interval, however often we wake up. */
    if (ui_need_redraw || (anim && now >= ui_next_frame)) {
      ui_need_redraw = 0;
      UiRender();
      ui_next_frame = now + (anim == 2 ? 1 / 60.0 : 1 / 30.0);
    }
    now = UiNow();
    double left = end - now;
    double step = left;
    if (anim) {
      double to_frame = ui_next_frame - now;
      if (to_frame < step) step = to_frame;
    }
    if (step < 0) step = 0;
    fd_set set;
    FD_ZERO(&set);
    int xfd = ConnectionNumber(display);
    FD_SET(xfd, &set);
    int maxfd = xfd;
    if (fd >= 0) {
      FD_SET(fd, &set);
      if (fd > maxfd) maxfd = fd;
    }
    struct timeval tv;
    tv.tv_sec = (long)step;
    tv.tv_usec = (long)((step - (long)step) * 1e6);
    int r = select(maxfd + 1, &set, NULL, NULL, &tv);
    if (r < 0) {
      if (errno == EINTR) continue;
      return fd >= 0; /* let the caller's read report the problem */
    }
    if (fd >= 0 && FD_ISSET(fd, &set)) return 1;
    if (UiNow() >= end) return 0;
  }
}

/* Let short-lived feedback (no match, retry, messages) be seen. */
static void UiSettle(void) {
  double now;
  while ((now = UiNow()) < ui_hold_until) {
    UiWait(-1, ui_hold_until - now);
  }
}

/* Keys pressed while the fingerprint was awaited are not password input. */
static void UiDiscardTypeahead(void) {
  char c;
  for (;;) {
    fd_set set;
    FD_ZERO(&set);
    FD_SET(0, &set);
    struct timeval tv = {0, 0};
    if (select(1, &set, NULL, NULL, &tv) <= 0) break;
    if (read(0, &c, 1) <= 0) break;
  }
  explicit_bzero(&c, sizeof(c));
}

static void UiInit(void) {
  for (size_t i = 0; i < MAX_WINDOWS; ++i) ui_pix[i] = None;
  ui_fp_timeout = GetIntSetting("XSECURELOCK_FPRINT_TIMEOUT", 10);
#ifdef HAVE_XKB_EXT
  if (have_xkb_ext) {
    XkbSelectEventDetails(display, XkbUseCoreKbd, XkbStateNotify,
                          XkbModifierLockMask, XkbModifierLockMask);
  }
#endif
}
