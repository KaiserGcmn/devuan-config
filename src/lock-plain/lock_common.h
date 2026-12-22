/*
 * lock_common.h: layout, colours and drawing shared by saver-lock-plain (the
 * lock screen itself) and auth_x11_plain (the password panel on top of it).
 *
 * The look follows the login screen (/usr/local/libexec/greetd/login-ui):
 * the same blurred background, clock, date, avatar, name and password field,
 * measured from that screen at 1920x1200 (2026-12-16 revision: large thin
 * clock above the middle, 92 px avatar, 300x46 field with 12 px corners).
 *
 * Both programs place the panel the same way: a PANEL_W x PANEL_H box at
 * ((w - PANEL_W) / 2, (h - PANEL_H) / 2 + PANEL_SHIFT) on each monitor, and
 * draw everything relative to the anchor point (ANCHOR_X, ANCHOR_Y) inside
 * that box (the monitor centre for even sizes). The panel paints the part of
 * the background it covers, so it lines up with the screen below it pixel
 * for pixel and needs no frame.
 */
#ifndef LOCK_COMMON_H
#define LOCK_COMMON_H

#include <cairo.h>
#include <glib.h>
#include <math.h>
#include <pango/pangocairo.h>
#include <pwd.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "appearance_colors.h"

/* Set with "dwm-wallpaper lock". Until there is one, the lock uses the login
 * screen's background ("dwm-wallpaper login"); without either it is black. */
#define LOCK_BACKGROUND "/usr/local/share/lock-screen/background.png"
#define LOGIN_BACKGROUND "/usr/local/share/login-screen/background.png"

/* Colour table (appearance_colors.h); without it the C_ colours below. */
#ifndef LOCK_COLORS
#define LOCK_COLORS "/usr/local/share/login-screen/colors"
#endif
/* Set on an rgb value that already went through the table. */
#define LOCK_MAPPED 0x1000000u

#define PANEL_W 480
#define PANEL_H 300
#define PANEL_SHIFT 94
#define ANCHOR_X 240
#define ANCHOR_Y 56

/* Offsets from the anchor (ink tops for text). */
#define CLOCK_TOP (-304)
#define DATE_TOP (-198)
#define AVATAR_DY 4
#define AVATAR_R 46
#define NAME_TOP 68
#define FIELD_TOP 112
#define FIELD_W 300
#define FIELD_H 46
#define FIELD_R 12
#define FIELD_PAD 17 /* text start: 1 px border + 16 px padding */
#define MESSAGE_TOP 172
#define CAPS_TOP 193

#define C_TEXT 0xdcdfe3
#define C_NAME 0xe2e4e8
#define C_SOFT 0xc0c6cb
#define C_LABEL 0xa9bbc5
#define C_MUTED 0x8a959d
#define C_HINT 0x6f7e87
#define C_DISABLED 0x5e6a73
#define C_LINE 0x3c4247
#define C_ACCENT 0x6baaee
#define C_ERROR 0xe5646e
#define C_CAPS 0xdcb877

#define F_CLOCK "Maple Mono ExtraLight 96px"
#define F_DATE "Maple Mono 16px"
#define F_INITIAL "Maple Mono 30"
#define F_NAME "Maple Mono 14px"
#define F_FIELD "Maple Mono 14px"
#define F_SMALL "Maple Mono 13px"
#define F_CAPS "Maple Mono 12px"

static inline void LockColor(cairo_t *cr, unsigned rgb, double alpha) {
  /* Black (the text shadow) stays black. */
  if (rgb && !(rgb & LOCK_MAPPED)) rgb = appearance_rgb(rgb);
  cairo_set_source_rgba(cr, ((rgb >> 16) & 255) / 255.0,
                        ((rgb >> 8) & 255) / 255.0, (rgb & 255) / 255.0,
                        alpha < 0 ? 0 : alpha > 1 ? 1 : alpha);
}

static inline PangoLayout *LockLayout(cairo_t *cr, const char *font,
                                      const char *text) {
  PangoLayout *l = pango_cairo_create_layout(cr);
  cairo_font_options_t *fo = cairo_font_options_create();
  cairo_font_options_set_antialias(fo, CAIRO_ANTIALIAS_GRAY);
  cairo_font_options_set_hint_metrics(fo, CAIRO_HINT_METRICS_OFF);
  pango_cairo_context_set_font_options(pango_layout_get_context(l), fo);
  cairo_font_options_destroy(fo);
  pango_layout_context_changed(l);
  PangoFontDescription *fd = pango_font_description_from_string(font);
  pango_layout_set_font_description(l, fd);
  pango_font_description_free(fd);
  pango_layout_set_text(l, text, -1);
  return l;
}

/* Text with its ink box at top; align 0 = centred on x, -1 = ink starts at x,
 * 1 = ink ends at x. wrap > 0 wraps and centres lines. Returns the ink width. */
static inline double LockText(cairo_t *cr, const char *font, const char *text,
                              double x, double top, unsigned rgb, double alpha,
                              int align, int wrap) {
  if (!text || !*text || alpha <= 0.002) return 0;
  PangoLayout *l = LockLayout(cr, font, text);
  if (wrap > 0) {
    pango_layout_set_width(l, wrap * PANGO_SCALE);
    pango_layout_set_wrap(l, PANGO_WRAP_WORD_CHAR);
    pango_layout_set_alignment(l, PANGO_ALIGN_CENTER);
  }
  PangoRectangle ink;
  pango_layout_get_pixel_extents(l, &ink, NULL);
  double left = x - ink.x;
  if (wrap > 0) {
    left = x - wrap / 2.0;
  } else if (align == 0) {
    left = x - ink.width / 2.0 - ink.x;
  } else if (align > 0) {
    left = x - ink.width - ink.x;
  }
  LockColor(cr, rgb, alpha);
  cairo_move_to(cr, left, top - ink.y);
  pango_cairo_show_layout(cr, l);
  g_object_unref(l);
  return ink.width;
}

/* Text with its ink box centred on (x, cy). */
static inline void LockTextMiddle(cairo_t *cr, const char *font,
                                  const char *text, double x, double cy,
                                  unsigned rgb, double alpha) {
  if (!text || !*text || alpha <= 0.002) return;
  PangoLayout *l = LockLayout(cr, font, text);
  PangoRectangle ink;
  pango_layout_get_pixel_extents(l, &ink, NULL);
  LockColor(cr, rgb, alpha);
  cairo_move_to(cr, x - ink.width / 2.0 - ink.x,
                round(cy - ink.height / 2.0) - ink.y);
  pango_cairo_show_layout(cr, l);
  g_object_unref(l);
}

static inline int LockTextHeight(cairo_t *cr, const char *font,
                                 const char *text, int wrap) {
  PangoLayout *l = LockLayout(cr, font, text);
  pango_layout_set_width(l, wrap * PANGO_SCALE);
  pango_layout_set_wrap(l, PANGO_WRAP_WORD_CHAR);
  PangoRectangle ink;
  pango_layout_get_pixel_extents(l, &ink, NULL);
  g_object_unref(l);
  return ink.height;
}

/* Soft shadow like the login screen's text-shadow (0 1px 3px), then text. */
static inline void LockShadowText(cairo_t *cr, const char *font,
                                  const char *text, double x, double top,
                                  unsigned rgb) {
  static const double ring[][3] = {{0, 1, 0.30}, {0, 2, 0.16}, {-1, 1, 0.10},
                                   {1, 1, 0.10}, {0, 0, 0.10}};
  for (size_t i = 0; i < sizeof(ring) / sizeof(*ring); ++i) {
    LockText(cr, font, text, x + ring[i][0], top + ring[i][1], 0x000000,
             ring[i][2], 0, 0);
  }
  LockText(cr, font, text, x, top, rgb, 1, 0, 0);
}

/* Background, scaled to cover the monitor (mw x mh) and centred, exactly as
 * the login screen does. (ox, oy) is the monitor position of the surface's
 * top left corner. Black when the picture is missing. */
static inline void LockPaintBackground(cairo_t *cr, cairo_surface_t *img,
                                       int mw, int mh, double ox, double oy) {
  cairo_save(cr);
  cairo_set_source_rgb(cr, 0, 0, 0);
  cairo_paint(cr);
  if (img && cairo_surface_status(img) == CAIRO_STATUS_SUCCESS) {
    int pw = cairo_image_surface_get_width(img);
    int ph = cairo_image_surface_get_height(img);
    if (pw > 0 && ph > 0 && mw > 0 && mh > 0) {
      double s = fmax((double)mw / pw, (double)mh / ph);
      double sw = fmax(1, round(pw * s)), sh = fmax(1, round(ph * s));
      cairo_translate(cr, (mw - sw) / 2 - ox, (mh - sh) / 2 - oy);
      cairo_scale(cr, sw / pw, sh / ph);
      cairo_set_source_surface(cr, img, 0, 0);
      cairo_pattern_set_filter(cairo_get_source(cr), CAIRO_FILTER_GOOD);
      /* Enlarged pictures would fade to black along the screen edges. */
      cairo_pattern_set_extend(cairo_get_source(cr), CAIRO_EXTEND_PAD);
      cairo_paint(cr);
    }
  }
  cairo_restore(cr);
}

/* The lock background picture, or NULL (black). Both programs pick the same
 * file, so the panel still matches the screen below it. */
static inline cairo_surface_t *LockLoadPicture(void) {
  static const char *paths[] = {LOCK_BACKGROUND, LOGIN_BACKGROUND};
  for (size_t i = 0; i < sizeof(paths) / sizeof(*paths); ++i) {
    if (access(paths[i], R_OK) != 0) continue;
    cairo_surface_t *img = cairo_image_surface_create_from_png(paths[i]);
    if (cairo_surface_status(img) == CAIRO_STATUS_SUCCESS) return img;
    cairo_surface_destroy(img);
  }
  return NULL;
}

/* The avatar disc with the initial (no ring; the ring shows state). */
static inline void LockAvatar(cairo_t *cr, double cx, double cy,
                              const char *initial) {
  cairo_new_sub_path(cr);
  cairo_arc(cr, cx, cy, AVATAR_R, 0, 2 * M_PI);
  cairo_set_source_rgba(cr, 0.06, 0.07, 0.08, 0.78);
  cairo_fill(cr);
  if (initial && *initial) {
    PangoLayout *l = LockLayout(cr, F_INITIAL, initial);
    PangoRectangle logical;
    pango_layout_get_pixel_extents(l, NULL, &logical);
    LockColor(cr, C_NAME, 1);
    cairo_move_to(cr, cx - logical.width / 2.0 - logical.x,
                  cy - logical.height / 2.0 - logical.y);
    pango_cairo_show_layout(cr, l);
    g_object_unref(l);
  }
}

/* Ring around the avatar; a0..a1 in radians (full circle when equal). */
static inline void LockAvatarRing(cairo_t *cr, double cx, double cy,
                                  unsigned rgb, double alpha, double a0,
                                  double a1) {
  cairo_save(cr);
  cairo_set_line_width(cr, 2);
  cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
  LockColor(cr, rgb, alpha);
  cairo_new_sub_path(cr);
  if (a1 > a0 + 1e-3) {
    cairo_arc(cr, cx, cy, AVATAR_R, a0, a1);
  } else {
    cairo_arc(cr, cx, cy, AVATAR_R, 0, 2 * M_PI);
  }
  cairo_stroke(cr);
  cairo_restore(cr);
}

/* Rounded rectangle path. */
static inline void LockRoundRect(cairo_t *cr, double x, double y, double w,
                                 double h, double r) {
  cairo_new_sub_path(cr);
  cairo_arc(cr, x + w - r, y + r, r, -M_PI / 2, 0);
  cairo_arc(cr, x + w - r, y + h - r, r, 0, M_PI / 2);
  cairo_arc(cr, x + r, y + h - r, r, M_PI / 2, M_PI);
  cairo_arc(cr, x + r, y + r, r, M_PI, 3 * M_PI / 2);
  cairo_close_path(cr);
}

/* Display name (GECOS full name, else the login) and its initial. */
static inline void LockAccount(char *name, size_t name_size, char *initial,
                               size_t initial_size) {
  name[0] = 0;
  initial[0] = 0;
  struct passwd *pw = getpwuid(getuid());
  if (pw) {
    if (pw->pw_gecos && *pw->pw_gecos) {
      size_t n = strcspn(pw->pw_gecos, ",");
      if (n >= name_size) n = name_size - 1;
      memcpy(name, pw->pw_gecos, n);
      name[n] = 0;
    }
    if (!name[0] && pw->pw_name) snprintf(name, name_size, "%s", pw->pw_name);
  }
  if (name[0] && g_utf8_validate(name, -1, NULL) && initial_size >= 7) {
    gunichar c = g_unichar_toupper(g_utf8_get_char(name));
    int n = g_unichar_to_utf8(c, initial);
    initial[n] = 0;
  }
}

/* Panel box on a monitor of size mw x mh (monitor coordinates). */
static inline void LockPanelBox(int mw, int mh, int *x, int *y) {
  *x = (mw - PANEL_W) / 2;
  *y = (mh - PANEL_H) / 2 + PANEL_SHIFT;
}

#endif
