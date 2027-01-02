/*
 * saver-lock-plain: XSecureLock saver for the dwm lock screen, in the style of
 * the login screen: the picture, and at the left a frosted column with the clock,
 * the month, the next plans, new notifications, the account, "Press any key to
 * unlock", battery, network, keyboard layout and Restart / Shut down. The
 * password panel (auth_x11_plain) draws over the account with the same layout
 * (see lock_common.h; the rest of the column is in lock_column.h).
 *
 * Started by saver_multiplex once per monitor, with XSCREENSAVER_WINDOW set
 * to that monitor's window. It draws into its own child window.
 *
 * Power buttons: xsecurelock-power owns the input. It publishes the buttons
 * as the root window property _SKYNET_POWER_UI, 11 CARDINALs:
 *   count, x, y, width, height, gap, horizontal, pressed+1,
 *   status[0], status[1], hover+1     (status 0 idle, 1 running, 2 failed)
 * in root coordinates (button 0 = reboot, 1 = poweroff), and it accepts a
 * click only while the root property _SKYNET_POWER_UI_SHOWN is 1. The saver
 * on the monitor that holds the buttons draws them and sets SHOWN to 1 only
 * once they are on screen, and back to 0 when it exits. The buttons stay
 * while the password panel is up: moving the mouse starts the panel, and the
 * locker takes clicks on the buttons then too.
 *
 * Idle cost with a still background: one wakeup per minute (clock), plus
 * redraws when the button state, the battery, quick-tray's file or Ultra saver
 * (LockIsBlack) changes. An animated background (lock_anim.h)
 * costs one wakeup per frame; everything else on the screen is kept in a layer
 * on the X server and only put on top. xsecurelock ends this program while the
 * screen is dark, so nothing plays then. Build: see build.sh next to this file.
 */
#define _GNU_SOURCE
#include <X11/Xatom.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <cairo-xlib.h>
#include <errno.h>
#include <poll.h>
#include <signal.h>
#include <stdlib.h>
#include <sys/signalfd.h>
#include <time.h>

#include "lock_anim.h"
#include "lock_column.h"
#include "lock_common.h"
#include "lock_glass.h"

static Display *d;
static Window root, parent, win;
static int w, h, ox, oy, depth;
static Visual *visual;
static Pixmap frame = None, bg = None; /* bg: only a still background */
static struct LockAnim *anim = NULL;
static struct LockGlass glass;
static cairo_surface_t *layer = NULL; /* what lies over the animation */
static int frame_shown = -1, frame_drawn = -1; /* on screen; in the pixmap */
static double frame_until = 0;
static GC gc;
static Atom power_atom, shown_atom;
static int shown_value = -1; /* what we last wrote to SHOWN; -1 = never */
static struct LockAccount account;
static struct LockInfo info;

struct Power {
  int valid, x, y, bw, bh, gap, horizontal, pressed, status[2], hover;
};
static struct Power power;

static int ignore_x_errors(Display *dpy, XErrorEvent *e) {
  (void)dpy;
  (void)e;
  return 0; /* BadWindow races while xsecurelock tears windows down */
}

static int x_io_error(Display *dpy) {
  (void)dpy;
  _exit(0);
  return 0;
}

static void set_shown(int value) {
  if (value == shown_value) return;
  long v = value;
  XChangeProperty(d, root, shown_atom, XA_CARDINAL, 32, PropModeReplace,
                  (unsigned char *)&v, 1);
  XSync(d, False);
  shown_value = value;
}

static void read_power(void) {
  Atom type;
  int format;
  unsigned long n = 0, after;
  unsigned char *data = NULL;
  memset(&power, 0, sizeof power);
  if (XGetWindowProperty(d, root, power_atom, 0, 11, False, XA_CARDINAL, &type,
                         &format, &n, &after, &data) == Success &&
      type == XA_CARDINAL && format == 32 && n == 11) {
    long *v = (long *)data;
    power.valid = v[0] == 2 && v[3] > 0 && v[4] > 0;
    power.x = v[1];
    power.y = v[2];
    power.bw = v[3];
    power.bh = v[4];
    power.gap = v[5];
    power.horizontal = v[6];
    power.pressed = v[7] - 1;
    power.status[0] = v[8];
    power.status[1] = v[9];
    power.hover = v[10] - 1;
  }
  if (data) XFree(data);
}

/* Is the button block on this monitor? Button i at local (*bx, *by). */
static int power_here(int i, int *bx, int *by) {
  if (!power.valid) return 0;
  int x = power.x - ox, y = power.y - oy;
  if (x < 0 || y < 0 || x >= w || y >= h) return 0;
  *bx = x + (power.horizontal ? i * (power.bw + power.gap) : 0);
  *by = y + (power.horizontal ? 0 : i * (power.bh + power.gap));
  return 1;
}

static const char *DAYS[] = {"Sunday",   "Monday", "Tuesday", "Wednesday",
                             "Thursday", "Friday", "Saturday"};
static const char *MONTHS[] = {"January", "February", "March",     "April",
                               "May",     "June",     "July",      "August",
                               "September", "October", "November", "December"};

static void make_background(void) {
  bg = XCreatePixmap(d, win, w, h, depth);
  cairo_surface_t *s = cairo_xlib_surface_create(d, bg, visual, w, h);
  cairo_t *cr = cairo_create(s);
  cairo_surface_t *img = LockLoadPicture();
  LockPaintBackground(cr, img, w, h, 0, 0);
  LockPaintGlass(&glass, cr, img, -1, w, h, 0, 0, w, h);
  LockGlassFree(&glass); /* it stays as it is */
  if (img) cairo_surface_destroy(img);
  cairo_destroy(cr);
  cairo_surface_destroy(s);
}

static void draw_power(cairo_t *cr) {
  static const char *labels[2] = {"Restart", "Shut down"};
  /* The locker also takes these keys (F11 reboot, F12 power off). */
  static const char *keys[2] = {"F11", "F12"};
  int busy = power.status[0] == 1 || power.status[1] == 1;
  int bx = 0, by = 0;
  for (int i = 0; i < 2; ++i) {
    if (!power_here(i, &bx, &by)) return;
    unsigned rgb = C_SOFT, key_rgb = C_MUTED;
    if (busy) {
      rgb = key_rgb = C_DISABLED;
    } else if (power.pressed == i || power.hover == i) {
      rgb = C_NAME;
      key_rgb = C_LABEL;
      /* A quiet fill under the hovered or pressed button. */
      LockRoundRect(cr, bx, by, power.bw, power.bh, LockRadius(8));
      LockColor(cr, C_NAME, power.pressed == i ? 0.12 : 0.07);
      cairo_fill(cr);
    }
    /* Both on one baseline. The first label starts at the left edge of the
     * column's contents, the second key ends at the right one. */
    double x = bx + 12, base = by + power.bh / 2.0 + 5;
    if (i && power.horizontal) {
      x = bx + power.bw - 12 - LockTextWidth(cr, F_CAPS, keys[i]) - 8 -
          LockTextWidth(cr, F_SMALL, labels[i]) - 24;
    }
    LockIconStart(cr, x, base, rgb);
    (i ? LockIconPower : LockIconRestart)(cr);
    cairo_restore(cr);
    x += 24;
    x += LockText(cr, F_SMALL, labels[i], x, base, rgb, 1, 0, 0) + 8;
    LockText(cr, F_CAPS, keys[i], x, base, key_rgb, 1, 0, 0);
  }
  /* A running or refused action is spelled out between the buttons. */
  power_here(0, &bx, &by);
  const char *note = NULL;
  unsigned rgb = C_SOFT;
  if (power.status[0] == 1) {
    note = "Restarting\xe2\x80\xa6";
  } else if (power.status[1] == 1) {
    note = "Shutting down\xe2\x80\xa6";
  } else if (power.status[0] == 2 || power.status[1] == 2) {
    note = power.status[0] == 2 ? "Restart failed" : "Shut down failed";
    rgb = C_ERROR;
  }
  if (note) {
    double x = bx + power.bw + (power.horizontal ? power.gap / 2.0 : 8);
    LockText(cr, F_SMALL, note, x, by + power.bh / 2.0 + 5, rgb, 1,
             power.horizontal ? 0.5 : 0, 0);
  }
}

static time_t minute_drawn; /* the one that the clock shows */

/* Everything but the background; returns whether the power buttons are on it. */
static int draw_contents(cairo_t *cr) {
  time_t now = time(NULL);
  minute_drawn = now / 60;
  struct tm tm;
  localtime_r(&now, &tm);
  char clock[16], date[32];
  snprintf(clock, sizeof clock, "%02d:%02d", tm.tm_hour, tm.tm_min);
  snprintf(date, sizeof date, "%d %s", tm.tm_mday, MONTHS[tm.tm_mon]);

  LockEdge(cr, h);
  LockClock(cr, clock, COLUMN_X, CLOCK_BASE, CONTENT_W);
  LockText(cr, F_DAY, DAYS[tm.tm_wday], COLUMN_X, DATE_BASE, C_NAME, 1, 0, 0);
  LockText(cr, F_DAY, date, COLUMN_X + CONTENT_W, DATE_BASE, C_LABEL, 1, 1, 0);
  LockUpper(cr, &info, &tm, h);

  double ax = COLUMN_X, ay = h - ACCOUNT_UP;
  LockDrawAccount(cr, &account, ax, ay);
  LockIdleField(cr, ax, ay, 1);
  LockText(cr, F_FIELD, "Press any key to unlock", ax + FIELD_PAD,
           ay + FIELD_BASE, C_LABEL, 1, 0, 0);
  LockIconStart(cr, ax + FIELD_W - 34, ay + FIELD_TOP + FIELD_H / 2.0 + 5, C_SOFT);
  LockIconGo(cr);
  cairo_restore(cr);
  LockStatus(cr, &info, h - STATUS_UP);

  int bx, by, buttons = power_here(0, &bx, &by);
  if (buttons) draw_power(cr);
  return buttons;
}

static double monotonic(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return ts.tv_sec + ts.tv_nsec / 1e9;
}

/* A damaged animation: use the still picture from now on. */
static void stop_animation(void) {
  LockAnimClose(anim);
  anim = NULL;
  make_background();
}

/* Ultra saver came or went: from the picture to black or back. */
static void change_background(void) {
  LockAnimClose(anim);
  LockGlassFree(&glass);
  if (layer) cairo_surface_destroy(layer);
  layer = NULL;
  if (bg != None) XFreePixmap(d, bg);
  bg = None;
  frame_shown = frame_drawn = -1;
  anim = LockAnimOpen();
  if (!anim) make_background();
}

/* Put animation frame i and the layer into the frame pixmap. */
static int draw_animation(cairo_t *cr, int i) {
  cairo_surface_t *behind = LockAnimGet(anim, LockGlassFrame(i));
  if (!behind) return 0;
  LockPaintGlass(&glass, cr, behind, LockGlassFrame(i), w, h, 0, 0, w, h);
  cairo_surface_t *picture = LockAnimGet(anim, i);
  if (!picture) return 0;
  LockPaintBackground(cr, picture, w, h, 0, 0);
  cairo_set_source_surface(cr, layer, 0, 0);
  cairo_paint(cr);
  frame_drawn = i;
  return 1;
}

/* Draw the whole screen into the frame pixmap; returns whether the power
 * buttons are on it. contents = 0: only the animation has moved on. */
static int render(int contents) {
  static int buttons;
  if (anim) {
    frame_shown = LockAnimAt(anim, monotonic(), &frame_until);
    if (!contents && frame_drawn == frame_shown) return buttons; /* prepared */
  }
  cairo_surface_t *s = cairo_xlib_surface_create(d, frame, visual, w, h);
  cairo_t *cr = cairo_create(s);
  if (anim && contents) {
    if (!layer) {
      layer = cairo_surface_create_similar(s, CAIRO_CONTENT_COLOR_ALPHA, w, h);
    }
    cairo_t *lc = cairo_create(layer);
    cairo_set_operator(lc, CAIRO_OPERATOR_CLEAR);
    cairo_paint(lc);
    cairo_set_operator(lc, CAIRO_OPERATOR_OVER);
    buttons = draw_contents(lc);
    cairo_destroy(lc);
  }
  if (anim && !draw_animation(cr, frame_shown)) {
    stop_animation();
  }
  if (!anim) {
    cairo_surface_t *b = cairo_xlib_surface_create(d, bg, visual, w, h);
    cairo_set_source_surface(cr, b, 0, 0);
    cairo_paint(cr);
    cairo_surface_destroy(b);
    buttons = draw_contents(cr);
  }
  cairo_destroy(cr);
  cairo_surface_flush(s);
  cairo_surface_destroy(s);
  return buttons;
}

/* Draw the next animation frame while there is time. When it is due it only has
 * to be copied, at the same moment as the password panel does the same.
 * Returns 0 when the animation is damaged and was given up. */
static int prepare(void) {
  cairo_surface_t *s = cairo_xlib_surface_create(d, frame, visual, w, h);
  cairo_t *cr = cairo_create(s);
  int good = draw_animation(cr, (frame_shown + 1) % anim->count);
  cairo_destroy(cr);
  cairo_surface_flush(s);
  cairo_surface_destroy(s);
  XSync(d, False);
  if (!good) stop_animation();
  return good;
}

/* Only the saver on the monitor that holds the buttons touches SHOWN. */
static void present(int buttons) {
  int bx, by, hosts = power_here(0, &bx, &by);
  /* Withdraw before the buttons disappear... */
  if (!buttons && (hosts || shown_value == 1)) set_shown(0);
  XCopyArea(d, frame, win, gc, 0, 0, w, h, 0, 0);
  XSync(d, False);
  /* ...and confirm only once they are on screen. */
  if (buttons) set_shown(1);
}

static void redraw(void) { present(render(1)); }

static int ms_to_next_minute(void) {
  struct timespec ts;
  clock_gettime(CLOCK_REALTIME, &ts);
  long ms = (60 - ts.tv_sec % 60) * 1000L - ts.tv_nsec / 1000000L + 30;
  return ms < 30 ? 30 : (int)ms;
}

/* How long to sleep: until the minute or the frame changes. */
static struct timespec next_wakeup(void) {
  double wait = ms_to_next_minute() / 1000.0;
  if (anim) wait = fmin(wait, fmax(0, frame_until - monotonic()));
  struct timespec ts = {(time_t)wait, (long)((wait - (time_t)wait) * 1e9)};
  return ts;
}

static void quit(int status) {
  if (d && shown_value == 1) set_shown(0);
  _exit(status);
}

int main(void) {
  sigset_t mask;
  sigemptyset(&mask);
  sigaddset(&mask, SIGTERM);
  sigaddset(&mask, SIGINT);
  sigaddset(&mask, SIGHUP);
  sigprocmask(SIG_BLOCK, &mask, NULL);
  int sfd = signalfd(-1, &mask, SFD_CLOEXEC);

  const char *wid = getenv("XSCREENSAVER_WINDOW");
  if (wid) parent = strtoul(wid, NULL, 0);
  if (!parent || !(d = XOpenDisplay(NULL))) {
    fprintf(stderr, "saver-lock-plain: no XSCREENSAVER_WINDOW or display\n");
    return 1;
  }
  XSetErrorHandler(ignore_x_errors);
  XSetIOErrorHandler(x_io_error);
  root = DefaultRootWindow(d);
  XWindowAttributes pa;
  if (!XGetWindowAttributes(d, parent, &pa) || pa.width < 1 || pa.height < 1) {
    fprintf(stderr, "saver-lock-plain: cannot read the saver window\n");
    return 1;
  }
  w = pa.width;
  h = pa.height;
  depth = pa.depth;
  visual = pa.visual;
  Window unused;
  XTranslateCoordinates(d, parent, root, 0, 0, &ox, &oy, &unused);
  appearance_load(LOCK_COLORS);
  LockReadAccount(&account);
  LockReadInfo(&info);
  LockReadBattery(&info);
  LockReadLayout(d, &info);
  int news = LockWatchInfo(), devices = LockWatchDevices();
  int black = LockWatchBlack();
  power_atom = XInternAtom(d, "_SKYNET_POWER_UI", False);
  shown_atom = XInternAtom(d, "_SKYNET_POWER_UI_SHOWN", False);

  XSetWindowAttributes at = {0};
  at.background_pixmap = None; /* no flash of a background colour */
  at.event_mask = ExposureMask;
  win = XCreateWindow(d, parent, 0, 0, w, h, 0, depth, InputOutput, visual,
                      CWBackPixmap | CWEventMask, &at);
  XClassHint ch = {"saver_lock_plain", "xsecurelock"};
  XSetClassHint(d, win, &ch);
  frame = XCreatePixmap(d, win, w, h, depth);
  gc = XCreateGC(d, win, 0, NULL);
  anim = LockAnimOpen();
  if (!anim) make_background();

  XSelectInput(d, root, PropertyChangeMask);
  /* Keep above windows that another saver may create in the same parent. */
  XSelectInput(d, parent, SubstructureNotifyMask);
  read_power();
  int buttons = render(1); /* the first frame is ready before the window maps */
  XMapRaised(d, win);
  present(buttons);

  for (;;) {
    /* poll() skips the ones that are -1 */
    struct pollfd fds[5] = {{sfd, POLLIN, 0}, {ConnectionNumber(d), POLLIN, 0},
                            {news, POLLIN, 0}, {devices, POLLIN, 0},
                            {black, POLLIN, 0}};
    XFlush(d);
    if (anim && frame_drawn == frame_shown && !prepare()) redraw();
    struct timespec wait = next_wakeup();
    int r = XPending(d) ? 1 : ppoll(fds, 5, &wait, NULL);
    if (r < 0 && errno != EINTR) quit(1);
    if (r == 0) { /* the minute changed, or it is time for the next frame */
      /* Asked each time: a frame can be due in the moment after the full minute. */
      int minute = time(NULL) / 60 != minute_drawn;
      if (minute) LockReadBattery(&info);
      present(render(minute));
      continue;
    }
    if (fds[0].revents & POLLIN) {
      struct signalfd_siginfo si;
      if (read(sfd, &si, sizeof si) == sizeof si) quit(0);
    }
    int dirty = 0;
    struct LockInfo before = info;
    if (fds[2].revents & POLLIN) {
      char drop[4096];
      while (read(news, drop, sizeof drop) > 0) {
      }
      LockReadInfo(&info);
    }
    if ((fds[3].revents & POLLIN) && LockPowerNews(devices)) {
      LockReadBattery(&info);
    }
    if (memcmp(&before, &info, sizeof info) != 0) dirty = 1;
    if ((fds[4].revents & POLLIN) && LockBlackNews(black)) {
      change_background();
      dirty = 1;
    }
    while (XPending(d)) {
      XEvent ev;
      XNextEvent(d, &ev);
      switch (ev.type) {
        case Expose:
          if (ev.xexpose.window == win)
            XCopyArea(d, frame, win, gc, ev.xexpose.x, ev.xexpose.y,
                      ev.xexpose.width, ev.xexpose.height, ev.xexpose.x,
                      ev.xexpose.y);
          break;
        case PropertyNotify:
          if (ev.xproperty.atom == power_atom) {
            read_power();
            dirty = 1;
          }
          break;
        case MapNotify:
          if (ev.xmap.window != win) XRaiseWindow(d, win);
          break;
        case ConfigureNotify:
          if (ev.xconfigure.window != win && ev.xconfigure.event == parent)
            XRaiseWindow(d, win);
          break;
        default:
          break;
      }
    }
    if (dirty) redraw();
  }
}
