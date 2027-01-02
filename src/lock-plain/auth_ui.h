/*
 * auth_ui.h: the password panel of the dwm lock screen, in the style of the
 * login screen (login-ui). Included by auth_x11.c (xsecurelock 1.9.0,
 * modified copy next to this file), it replaces the text layout of
 * DisplayMessage() with cairo/pango drawing. The authentication logic of
 * auth_x11.c is unchanged; only its waits go through UiWait(), which keeps
 * animating while it waits.
 *
 * The panel lies in the column of saver-lock-plain and repeats what is there:
 * the background, the account and the field (layout in lock_common.h). In the
 * field it shows one of these scenes:
 *   fingerprint: "Touch the fingerprint sensor"; the field is a gauge that
 *                empties over XSECURELOCK_FPRINT_TIMEOUT seconds; not
 *                recognised; adjust finger;
 *   password:    a field with one dot per character, then "Checking…" and,
 *                when PAM rejects a typed password, "Wrong password", which
 *                stays below the empty field until the next key;
 *   message:     any other PAM text.
 * Scenes crossfade. Nothing is redrawn while nothing moves. An animated
 * background (lock_anim.h) moves as long as the screen is lit.
 *
 * The drawing code only receives the number of typed characters (asterisks
 * mode) and never the password itself. Other password modes show no length.
 */
#include <cairo-xlib.h>
#include <cairo.h>
#include <errno.h>
#include <math.h>
#include <pango/pangocairo.h>

#include <X11/extensions/scrnsaver.h>

#include "lock_anim.h"
#include "lock_common.h"
#include "lock_glass.h"

#define UI_W PANEL_W
#define UI_H PANEL_H
#define UI_FADE 0.30 /* scene transition, seconds */
#define UI_MAX_DOTS 64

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
  int rejected;        /* the password before this one was wrong */
  char echo_text[260]; /* only for visible prompts */
  char placeholder[64];
  double dot_t[UI_MAX_DOTS]; /* when each visible dot appeared */
  int gone_idx;              /* last removed dot, fading out */
  double gone_t;
  double key_t; /* last keystroke */
};

/* Where window i sits: its monitor's size, its top left corner in monitor
 * coordinates and the layout anchor in window coordinates. Set by
 * CreateOrUpdatePerMonitorWindow() in auth_x11.c. */
struct UiGeom {
  int valid, mw, mh, wx, wy, ax, ay;
};

static struct UiView ui_cur, ui_prev;
static double ui_fade_t0 = -100;
static double ui_fp_timeout = 10;
static double ui_fp_deadline = 0;
static double ui_gauge_from = 1, ui_gauge_t0 = -100;
static int ui_fp_seen = 0;
static int ui_caps = 0;
static int ui_need_redraw = 0;
static int ui_windows_dirty = 1;
static double ui_hold_until = 0;
static int ui_xkb_event_base = -1;
static Pixmap ui_pix[MAX_WINDOWS];
static int ui_pix_w[MAX_WINDOWS], ui_pix_h[MAX_WINDOWS];
/* The background under window i, kept on the X server. An animation uses both:
 * one is on screen, the other gets the next frame ahead of time. */
static cairo_surface_t *ui_bg[MAX_WINDOWS][2];
static int ui_bg_frame[MAX_WINDOWS][2]; /* the animation frame each one shows */
static int ui_bg_replace[MAX_WINDOWS];
static struct LockGlass ui_glass[MAX_WINDOWS];
static struct UiGeom ui_geom[MAX_WINDOWS];
static cairo_surface_t *ui_picture = NULL;
static struct LockAnim *ui_anim = NULL;
static double ui_anim_until = 0; /* when the next animation frame is due */
static int ui_dark = 0;          /* the screen is blanked: nothing plays */
static int ui_saver_event = -1;
static int ui_black_fd = -1; /* readable when Ultra saver may have changed */
static struct LockAccount ui_account;
static GC ui_gc = None; /* no graphics exposures: copies must not wake us */
static double ui_next_frame = 0;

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
  unsigned out = LOCK_MAPPED;
  a = appearance_rgb(a); /* mix the colours that are shown */
  b = appearance_rgb(b);
  for (int shift = 0; shift <= 16; shift += 8) {
    double ca = (a >> shift) & 255, cb = (b >> shift) & 255;
    out |= (unsigned)(ca + (cb - ca) * t + 0.5) << shift;
  }
  return out;
}

static void UiFreeBackground(size_t i) {
  for (int k = 0; k < 2; ++k) {
    if (ui_bg[i][k]) cairo_surface_destroy(ui_bg[i][k]);
    ui_bg[i][k] = NULL;
  }
  LockGlassFree(&ui_glass[i]);
}

static void UiNoteGeometry(size_t i, const Monitor *monitor, int x, int y,
                           int desired_x, int desired_y) {
  if (i >= MAX_WINDOWS) return;
  struct UiGeom g = {1,
                     monitor->width,
                     monitor->height,
                     x - monitor->x,
                     y - monitor->y,
                     desired_x - x + ANCHOR_X,
                     desired_y - y + ANCHOR_Y};
  if (memcmp(&g, &ui_geom[i], sizeof g) != 0) {
    ui_geom[i] = g;
    UiFreeBackground(i);
  }
}

static double UiGaugeFraction(double now) {
  double frac = 1;
  if (ui_fp_timeout > 0) {
    frac = UiClamp((ui_fp_deadline - now) / ui_fp_timeout);
  }
  /* A new attempt refills the gauge smoothly instead of jumping. */
  double k = UiEase((now - ui_gauge_t0) / 0.45);
  return ui_gauge_from + (frac - ui_gauge_from) * k;
}

/* Parts of a scene, so a transition can keep shapes and swap words. */
#define UI_SHAPES 1
#define UI_WORDS 2

static double UiShake(const struct UiView *v, double now, double amount) {
  double t = now - v->t0;
  if ((v->kind == UI_NOMATCH || v->kind == UI_FAILED) && t < 0.5) {
    return amount * exp(-6 * t) * sin(2 * M_PI * 6.5 * t);
  }
  return 0;
}

/* ---- fingerprint family ------------------------------------------------- */

/* The lines of a finger, 22 pixels wide and 24 high, in the current colour. */
static void UiFingerprint(cairo_t *cr, double x, double y) {
  cairo_save(cr);
  cairo_translate(cr, x + 11, y + 11);
  cairo_set_line_width(cr, 1.6);
  cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
  cairo_new_path(cr);
  /* from the inside: how far each line comes down at the left and the right */
  static const struct { double r, left, right; } lines[] = {
      {1.8, 4.5, 9.5}, {5, 9.5, 5.5}, {8.2, 4, 8.5}};
  for (size_t i = 0; i < sizeof lines / sizeof *lines; ++i) {
    double r = lines[i].r, left = lines[i].left, right = lines[i].right;
    cairo_move_to(cr, -r - left * 0.12, left);
    cairo_curve_to(cr, -r, left * 0.6, -r, left * 0.3, -r, 0);
    cairo_arc(cr, 0, 0, r, M_PI, 2 * M_PI);
    cairo_curve_to(cr, r, right * 0.3, r, right * 0.6, r - right * 0.12, right);
  }
  cairo_new_sub_path(cr);
  cairo_arc(cr, 0, 0.4, 11, -M_PI * 0.80, -M_PI * 0.20);
  cairo_stroke(cr);
  cairo_restore(cr);
}

/* The field as a gauge: filled between these two shares of its width. The
 * filling is neutral and only red after a wrong finger, as the accent colour of
 * the line below it may be red itself. */
static void UiGauge(cairo_t *cr, double x, double y, double from, double to,
                    unsigned rgb, unsigned line) {
  if (to - from < 0.001) return;
  double x0 = x + FIELD_W * from, x1 = x + FIELD_W * to;
  double r = ((rgb >> 16) & 255) / 255.0, g = ((rgb >> 8) & 255) / 255.0, b = (rgb & 255) / 255.0;
  cairo_save(cr);
  LockRoundRect(cr, x, y, FIELD_W, FIELD_H, LockRadius(10));
  cairo_clip(cr);
  cairo_pattern_t *p = cairo_pattern_create_linear(x, 0, x1, 0);
  cairo_pattern_add_color_stop_rgba(p, 0, r, g, b, 0.05);
  cairo_pattern_add_color_stop_rgba(p, 1, r, g, b, 0.20);
  cairo_rectangle(cr, x0, y, x1 - x0, FIELD_H);
  cairo_set_source(cr, p);
  cairo_fill(cr);
  cairo_pattern_destroy(p);
  cairo_rectangle(cr, x0, y + FIELD_H - 2, x1 - x0, 2);
  LockColor(cr, line, 1);
  cairo_fill(cr);
  cairo_restore(cr);
}

static void UiDrawFinger(cairo_t *cr, const struct UiView *v, double now,
                         double ax, double ay, int parts) {
  double t = now - v->t0;
  double shake = UiShake(v, now, 8);
  double fy = ay + FIELD_TOP;
  if (parts & UI_SHAPES) {
    double calm = v->kind == UI_NOMATCH ? (t - 0.9) / 0.5 : 1;
    unsigned rgb = UiMix(C_ERROR, C_NAME, calm);
    unsigned line = UiMix(C_ERROR, C_ACCENT, calm);
    if (ui_fp_timeout > 0) {
      UiGauge(cr, ax, fy, 0, UiGaugeFraction(now), rgb, line);
    } else { /* no known timeout: a part that goes to and fro */
      double at = 0.4 - 0.4 * cos(2 * M_PI * fmod(now * 0.25, 1.0));
      UiGauge(cr, ax, fy, at, at + 0.2, rgb, line);
    }
    LockColor(cr, rgb, 1);
    UiFingerprint(cr, ax + FIELD_PAD + shake, fy + 14);
  }
  if (parts & UI_WORDS) {
    unsigned rgb = v->kind == UI_NOMATCH
                       ? UiMix(C_ERROR, C_TEXT, (t - 0.9) / 0.6)
                       : C_TEXT;
    LockText(cr, F_FIELD, v->title, ax + FIELD_PAD + 36 + shake, ay + FIELD_BASE,
             rgb, 1, 0, FIELD_W - 2 * FIELD_PAD - 36);
    char sub[64];
    if (v->kind == UI_NOMATCH) {
      snprintf(sub, sizeof(sub), "Try again");
    } else if (ui_fp_timeout <= 0) {
      snprintf(sub, sizeof(sub), "or wait for the password");
    } else {
      double left = ui_fp_deadline - now;
      if (left > 0.05) {
        snprintf(sub, sizeof(sub), "Password in %d s",
                 (int)ceil(left - 0.05));
      } else {
        snprintf(sub, sizeof(sub), "Switching to password");
      }
    }
    LockText(cr, F_SMALL, sub, ax, ay + MESSAGE_BASE, C_LABEL, 1, 0, 0);
  }
}

/* ---- password family ---------------------------------------------------- */

static void UiDrawPassword(cairo_t *cr, const struct UiView *v, double now,
                           double ax, double ay, int parts) {
  double t = now - v->t0;
  double shake = UiShake(v, now, 9);
  double fx = ax + shake, fy = ay + FIELD_TOP;

  if (parts & UI_WORDS) {
    if (v->kind == UI_FAILED || (v->kind == UI_PASSWORD && v->rejected)) {
      LockText(cr, F_SMALL, "Wrong password", ax, ay + MESSAGE_BASE,
               C_ERROR, 1, 0, 0);
    } else if (v->kind == UI_CHECKING) {
      LockText(cr, F_SMALL, "Checking\xe2\x80\xa6", ax, ay + MESSAGE_BASE,
               C_SOFT, 1, 0, 0);
    }
    if (ui_caps && !v->echo) {
      LockText(cr, F_CAPS, "Caps Lock is on", ax, ay + CAPS_BASE, C_CAPS, 1, 0,
               0);
    }
  }
  if (!(parts & UI_SHAPES)) return;

  /* field: like the login screen's focused entry */
  unsigned line = C_ACCENT;
  if (v->kind == UI_FAILED) line = UiMix(C_ACCENT, C_ERROR, t / 0.12);
  LockField(cr, fx, fy, line, 1, 1);

  double mid = fy + FIELD_H / 2.0;
  double text_x = fx + FIELD_PAD;
  double caret_x = text_x;
  if (v->echo) {
    if (v->echo_text[0]) {
      PangoLayout *l = LockLayout(cr, F_FIELD, v->echo_text);
      PangoRectangle logical;
      pango_layout_get_pixel_extents(l, NULL, &logical);
      LockColor(cr, C_TEXT, 1);
      cairo_move_to(cr, text_x, round(mid - logical.height / 2.0));
      pango_cairo_show_layout(cr, l);
      g_object_unref(l);
      caret_x = text_x + logical.width + 1;
    }
  } else if (v->show_dots) {
    const double step = 10, r = 3;
    int cap = (int)((FIELD_W - 30) / step);
    int shown = v->count < cap ? v->count : cap;
    int first = v->count - shown; /* only the last `cap` dots stay visible */
    unsigned dot = C_TEXT;
    if (v->kind == UI_FAILED) dot = UiMix(C_TEXT, C_ERROR, t / 0.12);
    for (int i = 0; i < shown; ++i) {
      int idx = first + i;
      double born = idx < UI_MAX_DOTS ? v->dot_t[idx] : v->t0 - 1;
      double a = UiEase((now - born) / 0.12);
      if (v->kind == UI_CHECKING) {
        double wave = 0.5 + 0.5 * cos(2 * M_PI * (t * 1.1 - i * 0.07));
        a *= 1 - UiEase(t / 0.3) * 0.5 * (1 - wave);
      }
      LockColor(cr, dot, a);
      cairo_new_sub_path(cr);
      cairo_arc(cr, text_x + r + i * step, mid, r, 0, 2 * M_PI);
      cairo_fill(cr);
    }
    double g = (now - v->gone_t) / 0.12;
    if (g < 1 && v->gone_idx >= first && v->gone_idx - first < cap) {
      LockColor(cr, C_TEXT, 1 - UiEase(g));
      cairo_new_sub_path(cr);
      cairo_arc(cr, text_x + r + (v->gone_idx - first) * step, mid, r, 0,
                2 * M_PI);
      cairo_fill(cr);
    }
    caret_x = shown ? text_x + shown * step + 1 : text_x;
  }
  if (!v->echo && v->count == 0 && v->kind == UI_PASSWORD) {
    PangoLayout *l = LockLayout(cr, F_FIELD, v->placeholder);
    PangoRectangle logical;
    pango_layout_get_pixel_extents(l, NULL, &logical);
    LockColor(cr, C_LABEL, 1);
    cairo_move_to(cr, text_x + 1, round(mid - logical.height / 2.0));
    pango_cairo_show_layout(cr, l);
    g_object_unref(l);
  }
  if (v->kind == UI_PASSWORD) {
    LockColor(cr, C_ACCENT, 1);
    cairo_rectangle(cr, round(caret_x), round(mid - 9), 1.5, 18);
    cairo_fill(cr);
  }
}

/* ---- messages ----------------------------------------------------------- */

static void UiDrawMessage(cairo_t *cr, const struct UiView *v, double ax,
                          double ay) {
  unsigned rgb = v->warning ? C_ERROR : C_SOFT;
  /* In the field if there is room for it, else below. */
  if (LockTextWidth(cr, F_FIELD, v->title) <= FIELD_W - 2 * FIELD_PAD) {
    LockText(cr, F_FIELD, v->title, ax + FIELD_PAD, ay + FIELD_BASE, rgb, 1, 0,
             0);
  } else {
    LockWrapped(cr, F_SMALL, v->title, ax, ay + MESSAGE_BASE, CONTENT_W, 3, rgb);
  }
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

static void UiDrawView(cairo_t *cr, const struct UiView *v, double now,
                       double ax, double ay, int parts) {
  switch (UiFamily(v->kind)) {
    case 1:
      UiDrawFinger(cr, v, now, ax, ay, parts);
      break;
    case 2:
      UiDrawPassword(cr, v, now, ax, ay, parts);
      break;
    case 3:
      if (parts & UI_WORDS) UiDrawMessage(cr, v, ax, ay);
      break;
    default:
      break;
  }
}

static void UiLayer(cairo_t *cr, const struct UiView *v, double now, double ax,
                    double ay, int parts, double alpha) {
  if (alpha <= 0.002) return;
  if (alpha >= 0.998) {
    UiDrawView(cr, v, now, ax, ay, parts);
    return;
  }
  cairo_push_group(cr);
  UiDrawView(cr, v, now, ax, ay, parts);
  cairo_pop_group_to_source(cr);
  cairo_paint_with_alpha(cr, alpha);
}

/* A damaged animation: use the still picture from now on, as the saver does. */
static void UiStopAnimation(void) {
  LockAnimClose(ui_anim);
  ui_anim = NULL;
  ui_picture = LockLoadPicture();
  ui_need_redraw = 1;
}

/* Ultra saver came or went: from the picture to black or back, as the saver
 * does. What was typed and the scene stay as they are. */
static void UiChangeBackground(void) {
  LockAnimClose(ui_anim);
  if (ui_picture) cairo_surface_destroy(ui_picture);
  ui_anim = LockAnimOpen();
  ui_picture = ui_anim ? NULL : LockLoadPicture();
  for (size_t i = 0; i < MAX_WINDOWS; ++i) UiFreeBackground(i);
  ui_need_redraw = 1;
}

/* The background under window i (w x h, like target) with this animation
 * frame; frame -1 is the still picture. Painted once per geometry and frame. */
static cairo_surface_t *UiBackground(cairo_surface_t *target, size_t i, int w,
                                     int h, int frame) {
  if (frame > 0) frame = LockGlassFrame(frame); /* the panel lies on the glass */
  for (int k = 0; k < 2; ++k) {
    if (ui_bg[i][k] && ui_bg_frame[i][k] == frame) return ui_bg[i][k];
  }
  cairo_surface_t *picture = ui_picture;
  if (frame >= 0) {
    picture = LockAnimGet(ui_anim, frame);
    if (!picture) {
      UiStopAnimation();
      return UiBackground(target, i, w, h, -1);
    }
  }
  int k = ui_bg_replace[i];
  if (frame >= 0) ui_bg_replace[i] = !k;
  if (!ui_bg[i][k]) {
    ui_bg[i][k] =
        cairo_surface_create_similar(target, CAIRO_CONTENT_COLOR, w, h);
  }
  struct UiGeom *g = &ui_geom[i];
  cairo_t *cr = cairo_create(ui_bg[i][k]);
  LockPaintBackground(cr, picture, g->mw, g->mh, g->wx, g->wy);
  LockPaintGlass(&ui_glass[i], cr, picture, frame, g->mw, g->mh, g->wx, g->wy, w, h);
  cairo_destroy(cr);
  cairo_surface_flush(ui_bg[i][k]);
  ui_bg_frame[i][k] = frame;
  return ui_bg[i][k];
}

/* The account never moves or fades; scenes crossfade below it.
 * Within a family the shapes stay and only the words swap (out, then in);
 * between families the whole scene fades out, then the new one fades in. */
static void UiPaint(cairo_t *cr, size_t i, int w, int h, double now) {
  struct UiGeom *g = &ui_geom[i];
  if (!g->valid) {
    struct UiGeom fallback = {1, w, h, 0, 0, ANCHOR_X, ANCHOR_Y};
    *g = fallback;
  }
  double until;
  int frame = ui_anim ? LockAnimAt(ui_anim, now, &until) : -1;
  cairo_set_source_surface(
      cr, UiBackground(cairo_get_target(cr), i, w, h, frame), 0, 0);
  cairo_paint(cr);

  double ax = g->ax, ay = g->ay;
  LockDrawAccount(cr, &ui_account, ax, ay);

  double p = UiClamp((now - ui_fade_t0) / UI_FADE);
  /* The password scenes have a field of their own; else it is the quiet one. */
  double own = 0;
  if (UiFamily(ui_cur.kind) == 2) {
    own = p >= 1 || UiFamily(ui_prev.kind) == 2 ? 1
          : ui_prev.kind == UI_NONE             ? UiEase(p)
                                                : UiEase(p * 2 - 1);
  } else if (UiFamily(ui_prev.kind) == 2 && p < 1) {
    own = 1 - UiEase(p * 2);
  }
  LockIdleField(cr, ax, ay, 1 - own);
  if (p >= 1 || ui_prev.kind == UI_NONE) {
    UiLayer(cr, &ui_cur, now, ax, ay, UI_SHAPES | UI_WORDS,
            ui_prev.kind == UI_NONE ? UiEase(p) : 1);
    return;
  }
  double out = 1 - UiEase(p * 2); /* first half */
  double in = UiEase(p * 2 - 1);  /* second half */
  int fam = UiFamily(ui_cur.kind);
  if (fam == UiFamily(ui_prev.kind) && fam != 3) {
    UiLayer(cr, &ui_cur, now, ax, ay, UI_SHAPES, 1);
    UiLayer(cr, &ui_prev, now, ax, ay, UI_WORDS, out);
    UiLayer(cr, &ui_cur, now, ax, ay, UI_WORDS, in);
  } else {
    UiLayer(cr, &ui_prev, now, ax, ay, UI_SHAPES | UI_WORDS, out);
    UiLayer(cr, &ui_cur, now, ax, ay, UI_SHAPES | UI_WORDS, in);
  }
}

static void UiFreePixmap(size_t i) {
  if (ui_pix[i] != None) {
    XFreePixmap(display, ui_pix[i]);
    ui_pix[i] = None;
  }
  UiFreeBackground(i);
}

static void UiRender(void) {
  if (ui_cur.kind == UI_NONE) return;
  if (per_monitor_windows_dirty || ui_windows_dirty) {
    for (size_t i = 0; i < MAX_WINDOWS; ++i) UiFreePixmap(i);
    UpdatePerMonitorWindows(per_monitor_windows_dirty, UI_W, UI_H, x_offset,
                            y_offset);
    per_monitor_windows_dirty = 0;
    ui_windows_dirty = 0;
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
    UiPaint(cr, i, ui_pix_w[i], ui_pix_h[i], now);
    cairo_destroy(cr);
    cairo_surface_flush(s);
    cairo_surface_destroy(s);
    XCopyArea(display, ui_pix[i], windows[i], ui_gc, 0, 0, ui_pix_w[i],
              ui_pix_h[i], 0, 0);
  }
  XFlush(display);
  if (ui_anim) { /* have the next frame of the glass ready when it is due */
    int last = LockAnimAt(ui_anim, now, &ui_anim_until);
    if (last + 1 < ui_anim->count && LockGlassFrame(last + 1) == LockGlassFrame(last)) {
      ui_anim_until += (ui_anim->frames[last + 1].end - ui_anim->frames[last].end) / 1000;
      ++last;
    }
    int next = (last + 1) % ui_anim->count;
    for (size_t i = 0; i < num_windows && ui_anim; ++i) {
      if (ui_pix[i] == None) continue;
      cairo_surface_t *s = cairo_xlib_surface_create(
          display, ui_pix[i], DefaultVisual(display, screen), ui_pix_w[i],
          ui_pix_h[i]);
      UiBackground(s, i, ui_pix_w[i], ui_pix_h[i], next);
      cairo_surface_destroy(s);
    }
    XFlush(display);
  }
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
    /* The fingerprint wait is over: empty the gauge, the password follows. */
    ui_gauge_from = UiGaugeFraction(now);
    ui_gauge_t0 = now;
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
    double before = ui_cur.kind == UI_NONE ? 0 : UiGaugeFraction(now);
    ui_fp_deadline = now + ui_fp_timeout;
    ui_gauge_from = ui_fp_seen ? before : 1;
    ui_gauge_t0 = now;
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
    ui_cur.rejected = ui_cur.kind == UI_FAILED;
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
    ui_cur.rejected = 0;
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
    } else if (ui_saver_event >= 0 && ev.type == ui_saver_event) {
      /* xsecurelock blanks the screen through the X screen saver. */
      ui_dark = ((XScreenSaverNotifyEvent *)&ev)->state != ScreenSaverOff;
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
    int playing = ui_anim && !ui_dark && ui_cur.kind != UI_NONE;
    /* Draw at most one frame per interval, however often we wake up. */
    if (ui_need_redraw || (anim && now >= ui_next_frame) ||
        (playing && now >= ui_anim_until)) {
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
    if (playing && ui_anim_until - now < step) step = ui_anim_until - now;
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
    if (ui_black_fd >= 0) {
      FD_SET(ui_black_fd, &set);
      if (ui_black_fd > maxfd) maxfd = ui_black_fd;
    }
    struct timeval tv;
    tv.tv_sec = (long)step;
    tv.tv_usec = (long)((step - (long)step) * 1e6);
    int r = select(maxfd + 1, &set, NULL, NULL, &tv);
    if (r < 0) {
      if (errno == EINTR) continue;
      return fd >= 0; /* let the caller's read report the problem */
    }
    if (ui_black_fd >= 0 && FD_ISSET(ui_black_fd, &set) &&
        LockBlackNews(ui_black_fd)) {
      UiChangeBackground();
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
  appearance_load(LOCK_COLORS);
  for (size_t i = 0; i < MAX_WINDOWS; ++i) ui_pix[i] = None;
  ui_black_fd = LockWatchBlack();
  ui_anim = LockAnimOpen();
  if (!ui_anim) {
    ui_picture = LockLoadPicture(); /* NULL: black, like the screen below */
  }
  /* Always: an animation may come later, when Ultra saver ends. */
  int event, error;
  XScreenSaverInfo info;
  if (XScreenSaverQueryExtension(display, &event, &error)) {
    ui_saver_event = event + ScreenSaverNotify;
    XScreenSaverSelectInput(display, DefaultRootWindow(display),
                            ScreenSaverNotifyMask);
    ui_dark = XScreenSaverQueryInfo(display, DefaultRootWindow(display),
                                    &info) &&
              info.state == ScreenSaverOn;
  }
  LockReadAccount(&ui_account);
  ui_fp_timeout = GetIntSetting("XSECURELOCK_FPRINT_TIMEOUT", 10);
#ifdef HAVE_XKB_EXT
  if (have_xkb_ext) {
    XkbSelectEventDetails(display, XkbUseCoreKbd, XkbStateNotify,
                          XkbModifierLockMask, XkbModifierLockMask);
  }
#endif
}
