/*
 * lock_common.h: layout, colours and drawing shared by saver-lock-plain (the
 * lock screen itself) and auth_x11_plain (the password panel on top of it).
 *
 * The look follows the login screen (/usr/local/libexec/greetd/login-ui, same
 * numbers there): a column of frosted glass over the whole height at the left
 * (lock_glass.h), the picture free beside it (2026-12-29). From the top of the
 * column hang the clock, the date and the month (lock_column.h); from the bottom
 * stand the account, the password field, the status line and the power buttons.
 *
 * The password panel is a PANEL_W x PANEL_H box inside the column, placed by
 * LockPanelBox() on each monitor. Both programs draw the account and the field
 * relative to the anchor (ANCHOR_X, ANCHOR_Y in that box): the left edge of the
 * column's contents and a line FIELD_TOP above the field. The panel paints the part of
 * the background it covers, so it lines up with the screen below it pixel for
 * pixel and needs no frame.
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
#include <sys/inotify.h>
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

#define COLUMN_W 560
#define COLUMN_X 84 /* left edge of the contents */
#define CONTENT_W 392
#define EDGE_SHADOW 32 /* on the picture beside the column */

/* Baselines from the top of the monitor... */
#define CLOCK_BASE 192
#define DATE_BASE 244
#define MONTH_BASE 316 /* the names of the days */
/* ...and distances from its bottom. */
#define ACCOUNT_UP 312 /* the anchor */
#define STATUS_UP 98

#define PANEL_X 44
#define PANEL_W 480
#define PANEL_H 220 /* ends above the status line */
#define ANCHOR_X (COLUMN_X - PANEL_X)
#define ANCHOR_Y 50

/* Offsets from the anchor. */
#define NAME_TOP (-20)
#define NAME_BASE 0
#define LOGIN_BASE 25
#define FIELD_TOP 52
#define FIELD_W CONTENT_W
#define FIELD_H 52
#define FIELD_PAD 17 /* text start: 1 px border + 16 px padding */
#define FIELD_BASE (FIELD_TOP + 31)
#define MESSAGE_BASE 128
#define CAPS_BASE 149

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

#define F_CLOCK "Maple Mono ExtraLight 160px"
#define F_DAY "Maple Mono 22px"
#define F_NAME "Maple Mono Medium 22px"
#define F_LOGIN "Maple Mono 14px"
#define F_TODAY "Maple Mono SemiBold 14px"
#define F_FIELD "Maple Mono 15px"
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

/* One line of text on a baseline; align 0 = starts at x, 0.5 = centred on it,
 * 1 = ends there. max > 0 cuts a longer text with an ellipsis. Returns the width. */
static inline double LockText(cairo_t *cr, const char *font, const char *text,
                              double x, double base, unsigned rgb, double alpha,
                              double align, double max) {
  if (!text || !*text || alpha <= 0.002) return 0;
  PangoLayout *l = LockLayout(cr, font, text);
  pango_layout_set_single_paragraph_mode(l, TRUE);
  if (max > 0) {
    pango_layout_set_width(l, (int)(max * PANGO_SCALE));
    pango_layout_set_ellipsize(l, PANGO_ELLIPSIZE_END);
  }
  PangoRectangle logical;
  pango_layout_get_pixel_extents(l, NULL, &logical);
  LockColor(cr, rgb, alpha);
  cairo_move_to(cr, round(x - logical.width * align),
                base - pango_layout_get_baseline(l) / (double)PANGO_SCALE);
  pango_cairo_show_layout(cr, l);
  g_object_unref(l);
  return logical.width;
}

static inline double LockTextWidth(cairo_t *cr, const char *font,
                                   const char *text) {
  PangoLayout *l = LockLayout(cr, font, text);
  PangoRectangle logical;
  pango_layout_get_pixel_extents(l, NULL, &logical);
  g_object_unref(l);
  return logical.width;
}

/* One figure of the clock as a path in cr, its ink from x = 0 on the baseline
 * y = 0; returns the width of the ink. A stroke or a dot inside the zero is
 * left out: large and thin it is only in the way. */
static inline double LockFigure(cairo_t *cr, char figure) {
  char text[2] = {figure, 0};
  PangoLayout *l = LockLayout(cr, F_CLOCK, text);
  cairo_new_path(cr);
  cairo_move_to(cr, 0, -pango_layout_get_baseline(l) / (double)PANGO_SCALE);
  pango_cairo_layout_path(cr, l);
  g_object_unref(l);
  cairo_path_t *path = cairo_copy_path(cr);
  struct Outline { int from, to; double x0, y0, x1, y1; } part[8], all = {0};
  int parts = 0;
  for (int i = 0; i < path->num_data; i += path->data[i].header.length) {
    const cairo_path_data_t *p = &path->data[i];
    if (p->header.type == CAIRO_PATH_MOVE_TO) {
      /* one that only moves on is written over */
      if (parts && part[parts - 1].to == part[parts - 1].from) --parts;
      if (parts == 8) break;
      part[parts++] = (struct Outline){i, i, 1e9, 1e9, -1e9, -1e9};
    } else if (parts) {
      part[parts - 1].to = i + p->header.length;
    }
    for (int k = 1; parts && k < p->header.length; ++k) {
      struct Outline *o = &part[parts - 1];
      o->x0 = fmin(o->x0, p[k].point.x), o->x1 = fmax(o->x1, p[k].point.x);
      o->y0 = fmin(o->y0, p[k].point.y), o->y1 = fmax(o->y1, p[k].point.y);
    }
  }
  if (parts && part[parts - 1].to == part[parts - 1].from) --parts;
  int outer = 0;
  for (int i = 0; i < parts; ++i) {
    if (part[i].x1 - part[i].x0 > part[outer].x1 - part[outer].x0) outer = i;
  }
  if (parts) all = part[outer];
  cairo_new_path(cr);
  if (figure == '0' && parts > 2) {
    /* The outer line, and the same smaller for the hole. */
    double left = 1e9, top = 1e9;
    for (int i = 0; i < parts; ++i) {
      if (i == outer) continue;
      left = fmin(left, part[i].x0);
      top = fmin(top, part[i].y0);
    }
    double w = all.x1 - all.x0, h = all.y1 - all.y0;
    cairo_path_t line = {CAIRO_STATUS_SUCCESS, path->data + all.from, all.to - all.from};
    cairo_save(cr);
    cairo_translate(cr, -all.x0, 0);
    cairo_append_path(cr, &line);
    cairo_translate(cr, all.x0 + w / 2, all.y0 + h / 2);
    cairo_scale(cr, 1 - 2 * (left - all.x0) / w, 1 - 2 * (top - all.y0) / h);
    cairo_translate(cr, -all.x0 - w / 2, -all.y0 - h / 2);
    cairo_append_path(cr, &line);
    cairo_restore(cr);
    cairo_set_fill_rule(cr, CAIRO_FILL_RULE_EVEN_ODD);
  } else {
    cairo_save(cr);
    cairo_translate(cr, -all.x0, 0);
    cairo_append_path(cr, path);
    cairo_restore(cr);
    cairo_set_fill_rule(cr, CAIRO_FILL_RULE_WINDING);
  }
  cairo_path_destroy(path);
  return all.x1 - all.x0;
}

/* "21:48" from x to x + width. Every figure has the room of a zero, so nothing
 * moves when the minute changes; ':' is two dots. */
static inline void LockClock(cairo_t *cr, const char *text, double x,
                             double base, double width) {
  double x0, y0, x1, y1;
  cairo_save(cr);
  double cell = LockFigure(cr, '0');
  cairo_path_extents(cr, &x0, &y0, &x1, &y1);
  double r = (y1 - y0) * 0.044, gap = (width - 4 * cell - 2 * r) / 4;
  for (; *text; ++text) {
    if (*text == ':') {
      cairo_new_path(cr);
      for (int i = 0; i < 2; ++i) {
        cairo_new_sub_path(cr);
        cairo_arc(cr, x + r, base - (y1 - y0) * (i ? 0.7 : 0.3), r, 0, 2 * M_PI);
      }
      cairo_set_fill_rule(cr, CAIRO_FILL_RULE_WINDING);
      LockColor(cr, C_SOFT, 1);
      cairo_fill(cr);
      x += 2 * r + gap;
      continue;
    }
    cairo_save(cr);
    double w = LockFigure(cr, *text); /* only measured */
    cairo_translate(cr, x + (cell - w) / 2, base);
    LockFigure(cr, *text);
    LockColor(cr, C_NAME, 1);
    cairo_fill(cr);
    cairo_restore(cr);
    x += cell + gap;
  }
  cairo_restore(cr);
}

/* Text in lines of at most width, the first one on the baseline base. */
static inline void LockWrapped(cairo_t *cr, const char *font, const char *text,
                               double x, double base, double width, int lines,
                               unsigned rgb) {
  PangoLayout *l = LockLayout(cr, font, text);
  pango_layout_set_width(l, (int)(width * PANGO_SCALE));
  pango_layout_set_wrap(l, PANGO_WRAP_WORD_CHAR);
  pango_layout_set_height(l, -lines);
  pango_layout_set_ellipsize(l, PANGO_ELLIPSIZE_END);
  LockColor(cr, rgb, 1);
  cairo_move_to(cr, x, base - pango_layout_get_baseline(l) / (double)PANGO_SCALE);
  pango_cairo_show_layout(cr, l);
  g_object_unref(l);
}

/* What is written on a field of the accent colour: white, or black on a light one. */
static inline unsigned LockOnAccent(void) {
  unsigned rgb = appearance_rgb(C_ACCENT);
  double light = 0;
  static const double share[] = {0.0722, 0.7152, 0.2126}; /* blue, green, red */
  for (int i = 0; i < 3; ++i) {
    double v = ((rgb >> (8 * i)) & 255) / 255.0;
    light += share[i] * (v <= 0.04045 ? v / 12.92 : pow((v + 0.055) / 1.055, 2.4));
  }
  return 1.05 / (light + 0.05) >= 3 ? LOCK_MAPPED | 0xffffff : 0;
}

/* A corner radius after the choice of the Appearance page (10 = "Soft"). */
static inline double LockRadius(double r) {
  int chosen = appearance_radius();
  return chosen < 0 ? r : r * chosen / 10.0;
}

/* Background beside the column, scaled to cover the monitor (mw x mh) and
 * centred, exactly as the login screen does. (ox, oy) is the monitor position
 * of the surface's top left corner. Black when the picture is missing. The
 * column covers its part completely (LockPaintGlass). */
static inline void LockPaintBackground(cairo_t *cr, cairo_surface_t *img,
                                       int mw, int mh, double ox, double oy) {
  if (mw <= COLUMN_W) return;
  cairo_save(cr);
  cairo_rectangle(cr, COLUMN_W - ox, -oy, mw - COLUMN_W, mh);
  cairo_clip(cr);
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

/* Ultra saver (power-mode ultra): everything behind the text is black, without
 * picture, animation and glass. power-mode keeps a file while it is on, and
 * dwm-lock names it in LOCK_BLACK_FILE. The screen and the panel both watch
 * its folder, so a locked screen changes at once too. */
static int lock_black = 0;

static inline int LockIsBlack(void) { return lock_black; }

/* Look for the file again; returns whether that changed anything. */
static inline int LockReadBlack(void) {
  const char *file = getenv("LOCK_BLACK_FILE");
  int before = lock_black;
  lock_black = file && *file == '/' && access(file, F_OK) == 0;
  return lock_black != before;
}

/* Look for the file, and return a descriptor that becomes readable when it may
 * have come or gone; -1 if there is nothing to watch. */
static inline int LockWatchBlack(void) {
  const char *file = getenv("LOCK_BLACK_FILE");
  int fd = -1;
  if (file && *file == '/') {
    char *folder = g_path_get_dirname(file);
    fd = inotify_init1(IN_CLOEXEC | IN_NONBLOCK);
    if (fd >= 0 && inotify_add_watch(fd, folder, IN_CREATE | IN_DELETE |
                                     IN_MOVED_TO | IN_MOVED_FROM) < 0) {
      close(fd);
      fd = -1;
    }
    g_free(folder);
  }
  LockReadBlack(); /* after the watch, so that no change is missed */
  return fd;
}

/* Empty the descriptor; returns whether the background has to change. */
static inline int LockBlackNews(int fd) {
  char drop[4096];
  while (read(fd, drop, sizeof drop) > 0) {
  }
  return LockReadBlack();
}

/* The edge of the glass: light falls on it, and it throws a soft shadow on the
 * picture. Part of what lies over the background, so an animation costs no more. */
static inline void LockEdge(cairo_t *cr, int h) {
  if (LockIsBlack()) return;
  cairo_pattern_t *p = cairo_pattern_create_linear(COLUMN_W, 0, COLUMN_W + EDGE_SHADOW, 0);
  for (int i = 0; i <= 8; ++i) {
    double left = 1 - i / 8.0;
    cairo_pattern_add_color_stop_rgba(p, i / 8.0, 0, 0, 0, 0.36 * left * left);
  }
  cairo_rectangle(cr, COLUMN_W, 0, EDGE_SHADOW, h);
  cairo_set_source(cr, p);
  cairo_fill(cr);
  cairo_pattern_destroy(p);
  unsigned rgb = appearance_rgb(C_NAME);
  double r = ((rgb >> 16) & 255) / 255.0, g = ((rgb >> 8) & 255) / 255.0, b = (rgb & 255) / 255.0;
  p = cairo_pattern_create_linear(0, 0, 0, h);
  cairo_pattern_add_color_stop_rgba(p, 0, r, g, b, 0.07);
  cairo_pattern_add_color_stop_rgba(p, 0.35, r, g, b, 0.28);
  cairo_pattern_add_color_stop_rgba(p, 1, r, g, b, 0.07);
  cairo_rectangle(cr, COLUMN_W - 1, 0, 1, h);
  cairo_set_source(cr, p);
  cairo_fill(cr);
  cairo_pattern_destroy(p);
}

/* The lock background picture, or NULL (black). Both programs pick the same
 * file, so the panel still matches the screen below it. */
static inline cairo_surface_t *LockLoadPicture(void) {
  static const char *paths[] = {LOCK_BACKGROUND, LOGIN_BACKGROUND};
  if (LockIsBlack()) return NULL;
  for (size_t i = 0; i < sizeof(paths) / sizeof(*paths); ++i) {
    if (access(paths[i], R_OK) != 0) continue;
    cairo_surface_t *img = cairo_image_surface_create_from_png(paths[i]);
    if (cairo_surface_status(img) == CAIRO_STATUS_SUCCESS) return img;
    cairo_surface_destroy(img);
  }
  return NULL;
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

/* The account. The login name is what a text console asks for, so it is shown
 * too, unless it is all there is (then login is empty). */
struct LockAccount {
  char name[256], login[64];
};

static inline void LockReadAccount(struct LockAccount *a) {
  memset(a, 0, sizeof *a);
  struct passwd *pw = getpwuid(getuid());
  if (!pw) return;
  if (pw->pw_gecos) {
    snprintf(a->name, sizeof a->name, "%.*s", (int)strcspn(pw->pw_gecos, ","),
             pw->pw_gecos);
  }
  if (!a->name[0]) {
    snprintf(a->name, sizeof a->name, "%s", pw->pw_name);
  } else if (strcmp(a->name, pw->pw_name) != 0) {
    snprintf(a->login, sizeof a->login, "%s", pw->pw_name);
  }
}

/* The name and the login name. */
static inline void LockDrawAccount(cairo_t *cr, const struct LockAccount *a,
                                   double ax, double ay) {
  LockText(cr, F_NAME, a->name, ax, ay + (a->login[0] ? NAME_BASE : LOGIN_BASE),
           C_NAME, 1, 0, CONTENT_W);
  LockText(cr, F_LOGIN, a->login, ax, ay + LOGIN_BASE, C_LABEL, 1, 0, CONTENT_W);
}

/* The password field at (x, y); the line at its lower edge shows the state. */
static inline void LockField(cairo_t *cr, double x, double y, unsigned line,
                             double line_alpha, double alpha) {
  double r = LockRadius(10);
  LockRoundRect(cr, x, y, FIELD_W, FIELD_H, r);
  cairo_set_source_rgba(cr, 0, 0, 0, 0.30 * alpha);
  cairo_fill(cr);
  LockRoundRect(cr, x + 0.5, y + 0.5, FIELD_W - 1, FIELD_H - 1, fmax(0, r - 0.5));
  cairo_set_line_width(cr, 1);
  LockColor(cr, C_NAME, 0.16 * alpha);
  cairo_stroke(cr);
  if (line_alpha > 0) {
    cairo_save(cr);
    LockRoundRect(cr, x, y, FIELD_W, FIELD_H, r);
    cairo_clip(cr);
    cairo_rectangle(cr, x, y + FIELD_H - 2, FIELD_W, 2);
    LockColor(cr, line, line_alpha * alpha);
    cairo_fill(cr);
    cairo_restore(cr);
  }
}

/* The same without the keyboard in it. */
static inline void LockIdleField(cairo_t *cr, double ax, double ay,
                                 double alpha) {
  if (alpha > 0.002) LockField(cr, ax, ay + FIELD_TOP, C_NAME, 0, alpha);
}

/* Panel box on a monitor mh pixels high (monitor coordinates). */
static inline void LockPanelBox(int mh, int *x, int *y) {
  *x = PANEL_X;
  *y = mh - ACCOUNT_UP - ANCHOR_Y;
}

#endif
