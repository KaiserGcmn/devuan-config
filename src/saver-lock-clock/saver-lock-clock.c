/*
 * saver-lock-clock: XSecureLock saver wrapper for the dwm lock screen.
 *
 * Runs the HUD saver (saver-lock-style) unchanged and adds a child window in
 * the centre box that the HUD leaves empty until authentication starts: a large
 * clock, the date and "PRESS ANY KEY". While the authentication panel is mapped
 * the clock window is unmapped, so the panel never shows clock edges around it.
 *
 * Started by saver_multiplex as "saver-lock-clock -root" with
 * XSCREENSAVER_WINDOW set; it passes its arguments on to the inner saver.
 * The inner saver is SAVER_LOCK_CLOCK_INNER or /usr/local/libexec/saver-lock-style.
 * xsecurelock stops a saver by sending SIGTERM to its process group, which
 * reaches both processes; SIGTERM/SIGINT/SIGHUP are also forwarded.
 * If anything about the display fails, it only runs the inner saver.
 *
 * Idle cost: one wakeup per minute (clock redraw), no polling.
 * Build: see build.sh next to this file.
 */
#define _GNU_SOURCE
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <cairo-xlib.h>
#include <cairo.h>
#include <errno.h>
#include <pango/pangocairo.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/signalfd.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define INNER_DEFAULT "/usr/local/libexec/saver-lock-style"
/* The HUD draws its centre box as 720x340, centred on the saver window. */
#define BOX_W 720
#define BOX_H 340
/* Clock area inside the box: below the "SESSION LOCKED" title and above the
 * "FINGERPRINT OR PASSWORD / ENTER TO UNLOCK" hint (at box top + 312). */
#define AREA_X 12
#define AREA_Y 16
#define AREA_W (BOX_W - 2 * AREA_X)
#define AREA_H 280

static pid_t child = -1;

static void die_with_child(int status) {
  if (child > 0) {
    kill(child, SIGTERM);
    waitpid(child, NULL, 0);
  }
  _exit(status);
}

static int ignore_x_errors(Display *d, XErrorEvent *e) {
  (void)d;
  (void)e;
  return 0;  /* BadWindow races while xsecurelock tears windows down */
}

static int x_io_error(Display *d) {
  (void)d;
  die_with_child(0);
  return 0;
}

static Window find_auth_window(Display *d, Window w) {
  /* The auth window is a sibling of one of our ancestors:
   * background -> {saver -> multiplex screen -> us, auth}. */
  Window root, parent, unused, *kids;
  unsigned int n;
  for (int depth = 0; depth < 8; depth++) {
    if (!XQueryTree(d, w, &root, &parent, &kids, &n)) return None;
    if (kids) XFree(kids);
    if (!parent || parent == root) return None;
    if (!XQueryTree(d, parent, &root, &unused, &kids, &n)) return None;
    Window found = None;
    for (unsigned int i = 0; i < n && !found; i++) {
      XClassHint hint = {0};
      if (kids[i] != w && XGetClassHint(d, kids[i], &hint)) {
        if (hint.res_name && hint.res_class && !strcmp(hint.res_name, "auth") &&
            !strcmp(hint.res_class, "xsecurelock"))
          found = kids[i];
        if (hint.res_name) XFree(hint.res_name);
        if (hint.res_class) XFree(hint.res_class);
      }
    }
    if (kids) XFree(kids);
    if (found) return found;
    w = parent;
  }
  return None;
}

static const char *DAYS[] = {"SUNDAY",   "MONDAY", "TUESDAY", "WEDNESDAY",
                             "THURSDAY", "FRIDAY", "SATURDAY"};
static const char *MONTHS[] = {"JANUARY", "FEBRUARY", "MARCH",     "APRIL",
                               "MAY",     "JUNE",     "JULY",      "AUGUST",
                               "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"};

static void set_rgb(cairo_t *cr, unsigned int rgb) {
  cairo_set_source_rgb(cr, ((rgb >> 16) & 255) / 255.0, ((rgb >> 8) & 255) / 255.0,
                       (rgb & 255) / 255.0);
}

static PangoLayout *make_layout(PangoContext *ctx, const char *font, int spacing_pt10,
                                const char *text) {
  PangoLayout *l = pango_layout_new(ctx);
  PangoFontDescription *fd = pango_font_description_from_string(font);
  pango_layout_set_font_description(l, fd);
  pango_font_description_free(fd);
  if (spacing_pt10) {
    PangoAttrList *attrs = pango_attr_list_new();
    pango_attr_list_insert(attrs,
                           pango_attr_letter_spacing_new(spacing_pt10 * PANGO_SCALE / 10));
    pango_layout_set_attributes(l, attrs);
    pango_attr_list_unref(attrs);
  }
  pango_layout_set_text(l, text, -1);
  return l;
}

/* Draw a layout with its ink box centred at cx and its ink top at top.
 * Returns the ink bottom. Letter spacing adds trailing space: centre on ink. */
static double draw_centred(cairo_t *cr, PangoLayout *l, double cx, double top) {
  PangoRectangle ink;
  pango_layout_get_pixel_extents(l, &ink, NULL);
  cairo_move_to(cr, cx - ink.width / 2.0 - ink.x, top - ink.y);
  pango_cairo_show_layout(cr, l);
  return top + ink.height;
}

static void render(cairo_surface_t *s, int w, int h) {
  time_t now = time(NULL);
  struct tm tm;
  localtime_r(&now, &tm);
  char clock[16], date[64];
  snprintf(clock, sizeof clock, "%02d:%02d", tm.tm_hour, tm.tm_min);
  snprintf(date, sizeof date, "%s  \xc2\xb7  %d %s %d", DAYS[tm.tm_wday], tm.tm_mday,
           MONTHS[tm.tm_mon], tm.tm_year + 1900);

  cairo_t *cr = cairo_create(s);
  cairo_font_options_t *fo = cairo_font_options_create();
  cairo_font_options_set_antialias(fo, CAIRO_ANTIALIAS_GRAY);
  cairo_font_options_set_hint_metrics(fo, CAIRO_HINT_METRICS_OFF);
  PangoContext *ctx = pango_cairo_create_context(cr);
  pango_cairo_context_set_font_options(ctx, fo);
  set_rgb(cr, 0x000000);
  cairo_paint(cr);

  PangoLayout *lc = make_layout(ctx, "JetBrains Mono Light 66", 0, clock);
  PangoLayout *ld = make_layout(ctx, "JetBrains Mono Medium 9.5", 26, date);
  PangoLayout *lh = make_layout(ctx, "JetBrains Mono SemiBold 8.5", 30, "PRESS ANY KEY");

  PangoRectangle ic, id, ih;
  pango_layout_get_pixel_extents(lc, &ic, NULL);
  pango_layout_get_pixel_extents(ld, &id, NULL);
  pango_layout_get_pixel_extents(lh, &ih, NULL);
  const double gap1 = 30, gap2 = 26;
  double total = ic.height + gap1 + id.height + gap2 + ih.height;
  double cx = w / 2.0, y = (h - total) / 2.0;

  set_rgb(cr, 0xe6e9ec);
  y = draw_centred(cr, lc, cx, y) + gap1;

  /* date between two thin steel rules */
  double dy = y + id.height / 2.0;
  double half = id.width / 2.0 + 18;
  set_rgb(cr, 0x2a3036);
  cairo_set_line_width(cr, 1);
  cairo_move_to(cr, cx - half - 64, (int)dy + 0.5);
  cairo_line_to(cr, cx - half, (int)dy + 0.5);
  cairo_move_to(cr, cx + half, (int)dy + 0.5);
  cairo_line_to(cr, cx + half + 64, (int)dy + 0.5);
  cairo_stroke(cr);
  set_rgb(cr, 0x8a9099);
  y = draw_centred(cr, ld, cx, y) + gap2;

  /* hint with a short cobalt bar, like the HUD section titles */
  set_rgb(cr, 0x5aa9ff);
  double bar_x = cx - ih.width / 2.0 - 12;
  cairo_rectangle(cr, (int)bar_x, (int)y - 1, 3, ih.height + 2);
  cairo_fill(cr);
  draw_centred(cr, lh, cx + 2, y);

  g_object_unref(lc);
  g_object_unref(ld);
  g_object_unref(lh);
  g_object_unref(ctx);
  cairo_font_options_destroy(fo);
  cairo_destroy(cr);
  cairo_surface_flush(s);
}

static int ms_to_next_minute(void) {
  struct timespec ts;
  clock_gettime(CLOCK_REALTIME, &ts);
  long ms = (60 - ts.tv_sec % 60) * 1000L - ts.tv_nsec / 1000000L + 30;
  return ms < 30 ? 30 : (int)ms;
}

int main(int argc, char **argv) {
  const char *inner = getenv("SAVER_LOCK_CLOCK_INNER");
  if (!inner || !*inner) inner = INNER_DEFAULT;
  char **args = calloc(argc + 1, sizeof *args);
  if (!args) execv(inner, argv);
  args[0] = (char *)inner;
  for (int i = 1; i < argc; i++) args[i] = argv[i];

  sigset_t mask, old;
  sigemptyset(&mask);
  sigaddset(&mask, SIGTERM);
  sigaddset(&mask, SIGINT);
  sigaddset(&mask, SIGHUP);
  sigaddset(&mask, SIGCHLD);
  sigprocmask(SIG_BLOCK, &mask, &old);

  child = fork();
  if (child < 0) {
    sigprocmask(SIG_SETMASK, &old, NULL);
    execv(inner, args);
    return 1;
  }
  if (child == 0) {
    sigprocmask(SIG_SETMASK, &old, NULL);
    execv(inner, args);
    _exit(127);
  }
  int sfd = signalfd(-1, &mask, SFD_CLOEXEC);

  /* From here on any failure leaves the inner saver running alone. */
  Display *d = NULL;
  Window parent = None, win = None, auth = None;
  int w = 0, h = 0, shown = 0, auth_up = 0;
  Pixmap pix = None;
  cairo_surface_t *surf = NULL;
  GC gc = NULL;

  const char *wid = getenv("XSCREENSAVER_WINDOW");
  if (wid) parent = strtoul(wid, NULL, 0);
  if (parent && (d = XOpenDisplay(NULL))) {
    XSetErrorHandler(ignore_x_errors);
    XSetIOErrorHandler(x_io_error);
    XWindowAttributes pa;
    if (XGetWindowAttributes(d, parent, &pa) && pa.width >= BOX_W + 20 &&
        pa.height >= BOX_H + 20) {
      w = AREA_W;
      h = AREA_H;
      int x = (pa.width - BOX_W) / 2 + AREA_X, y = (pa.height - BOX_H) / 2 + AREA_Y;
      XSetWindowAttributes at = {0};
      at.background_pixel = BlackPixel(d, DefaultScreen(d));
      at.event_mask = ExposureMask;
      win = XCreateWindow(d, parent, x, y, w, h, 0, pa.depth, InputOutput, pa.visual,
                          CWBackPixel | CWEventMask, &at);
      XClassHint ch = {"saver_lock_clock", "xsecurelock"};
      XSetClassHint(d, win, &ch);
      pix = XCreatePixmap(d, win, w, h, pa.depth);
      surf = cairo_xlib_surface_create(d, pix, pa.visual, w, h);
      gc = XCreateGC(d, win, 0, NULL);
      render(surf, w, h);
      /* Keep above windows the inner saver may create in the same parent. */
      XSelectInput(d, parent, SubstructureNotifyMask);
      auth = find_auth_window(d, parent);
      if (auth) {
        XSelectInput(d, auth, StructureNotifyMask);
        XWindowAttributes aa;
        auth_up = XGetWindowAttributes(d, auth, &aa) && aa.map_state != IsUnmapped;
      }
      if (!auth_up) {
        XMapRaised(d, win);
        shown = 1;
      }
      XFlush(d);
    } else {
      XCloseDisplay(d);
      d = NULL;
    }
  }

  for (;;) {
    struct pollfd fds[2] = {{sfd, POLLIN, 0}, {d ? ConnectionNumber(d) : -1, POLLIN, 0}};
    if (d) XFlush(d);
    int r = (d && XPending(d)) ? 1 : poll(fds, d ? 2 : 1, d ? ms_to_next_minute() : -1);
    if (r < 0 && errno != EINTR) die_with_child(1);
    if (r == 0 && d) {  /* minute changed */
      render(surf, w, h);
      if (shown) XCopyArea(d, pix, win, gc, 0, 0, w, h, 0, 0);
      continue;
    }
    if (fds[0].revents & POLLIN) {
      struct signalfd_siginfo si;
      if (read(sfd, &si, sizeof si) == sizeof si) {
        if (si.ssi_signo == SIGCHLD) {
          int st;
          if (waitpid(child, &st, WNOHANG) == child) {
            child = -1;
            _exit(WIFEXITED(st) ? WEXITSTATUS(st) : 1);
          }
        } else {
          die_with_child(0);
        }
      }
    }
    while (d && XPending(d)) {
      XEvent ev;
      XNextEvent(d, &ev);
      switch (ev.type) {
        case Expose:
          if (ev.xexpose.window == win && shown)
            XCopyArea(d, pix, win, gc, ev.xexpose.x, ev.xexpose.y, ev.xexpose.width,
                      ev.xexpose.height, ev.xexpose.x, ev.xexpose.y);
          break;
        case MapNotify:
          if (ev.xmap.window == auth) {
            auth_up = 1;
            if (shown) XUnmapWindow(d, win);
            shown = 0;
          } else if (ev.xmap.window != win && shown) {
            XRaiseWindow(d, win);
          }
          break;
        case UnmapNotify:
          if (ev.xunmap.window == auth) {
            auth_up = 0;
            render(surf, w, h);
            XMapRaised(d, win);
            shown = 1;
          }
          break;
        case ConfigureNotify:
          if (ev.xconfigure.window != win && ev.xconfigure.window != auth && shown &&
              ev.xconfigure.event == parent)
            XRaiseWindow(d, win);
          break;
        default:
          break;
      }
    }
  }
}
