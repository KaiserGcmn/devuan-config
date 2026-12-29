/*
 * lock_column.h: what saver-lock-plain shows in the column besides the account:
 * the month, the next plan, the number of new notifications, the battery, the
 * network and the keyboard layout. Everything is real or left out.
 *
 * Plans, notifications and the network come from quick-tray, which knows them
 * anyway: it keeps $XDG_RUNTIME_DIR/lock-screen/info up to date
 * (bar_panels/lock_info.py). Lines, each at most once:
 *   plan TEXT            notifications NUMBER
 *   wifi NAME            wired NAME             offline
 *   hide month           hide battery           (chosen in the Settings window)
 * The battery is read from /sys here; the kernel tells when it changes.
 */
#ifndef LOCK_COLUMN_H
#define LOCK_COLUMN_H

#include <X11/XKBlib.h>
#include <X11/Xatom.h>
#include <dirent.h>
#include <fcntl.h>
#include <linux/netlink.h>
#include <sys/inotify.h>
#include <sys/socket.h>

#include "lock_common.h"

enum { NET_UNKNOWN, NET_WIFI, NET_WIRED, NET_OFFLINE };

struct LockInfo {
  char plan[256], network_name[128];
  int notifications, network;
  int battery; /* per cent, -1: this computer has none */
  int charging, plugged;
  int no_month, no_battery;
  char layout[8];
};

/* ---- reading ------------------------------------------------------------ */

static size_t LockReadFile(const char *path, char *buf, size_t size) {
  int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
  ssize_t n = fd < 0 ? -1 : read(fd, buf, size - 1);
  if (fd >= 0) close(fd);
  if (n < 0) n = 0;
  while (n > 0 && buf[n - 1] == '\n') --n;
  buf[n] = 0;
  return n;
}

static void LockReadBattery(struct LockInfo *info) {
  static const char base[] = "/sys/class/power_supply";
  info->battery = -1;
  info->charging = info->plugged = 0;
  DIR *dir = opendir(base);
  if (!dir) return;
  struct dirent *e;
  while ((e = readdir(dir))) {
    char path[400], value[32];
    if (e->d_name[0] == '.') continue;
    snprintf(path, sizeof path, "%s/%s/type", base, e->d_name);
    LockReadFile(path, value, sizeof value);
    if (strcmp(value, "Mains") == 0) {
      snprintf(path, sizeof path, "%s/%s/online", base, e->d_name);
      LockReadFile(path, value, sizeof value);
      if (value[0] == '1') info->plugged = 1;
    } else if (strcmp(value, "Battery") == 0 && info->battery < 0) {
      /* A mouse or a headset has a battery with the scope "Device". */
      snprintf(path, sizeof path, "%s/%s/scope", base, e->d_name);
      LockReadFile(path, value, sizeof value);
      if (strcmp(value, "Device") == 0) continue;
      snprintf(path, sizeof path, "%s/%s/capacity", base, e->d_name);
      if (!LockReadFile(path, value, sizeof value)) continue;
      info->battery = atoi(value);
      snprintf(path, sizeof path, "%s/%s/status", base, e->d_name);
      LockReadFile(path, value, sizeof value);
      info->charging = strcmp(value, "Charging") == 0;
    }
  }
  closedir(dir);
}

static void LockInfoFolder(char *path, size_t size) {
  const char *run = getenv("XDG_RUNTIME_DIR");
  if (run && *run == '/') {
    snprintf(path, size, "%s/lock-screen", run);
  } else {
    snprintf(path, size, "/run/user/%u/lock-screen", (unsigned)getuid());
  }
}

static void LockCopy(char *to, size_t size, const char *from) {
  char *valid = g_utf8_make_valid(from, -1);
  g_strlcpy(to, valid, size);
  g_free(valid);
}

static void LockReadInfo(struct LockInfo *info) {
  char path[300], file[312], buf[1024];
  info->plan[0] = info->network_name[0] = 0;
  info->notifications = 0;
  info->network = NET_UNKNOWN;
  info->no_month = info->no_battery = 0;
  LockInfoFolder(path, sizeof path);
  snprintf(file, sizeof file, "%s/info", path);
  LockReadFile(file, buf, sizeof buf);
  char *save = NULL;
  for (char *line = strtok_r(buf, "\n", &save); line;
       line = strtok_r(NULL, "\n", &save)) {
    if (strncmp(line, "plan ", 5) == 0) {
      LockCopy(info->plan, sizeof info->plan, line + 5);
    } else if (strncmp(line, "notifications ", 14) == 0) {
      info->notifications = atoi(line + 14);
    } else if (strncmp(line, "wifi ", 5) == 0) {
      info->network = NET_WIFI;
      LockCopy(info->network_name, sizeof info->network_name, line + 5);
    } else if (strncmp(line, "wired ", 6) == 0) {
      info->network = NET_WIRED;
      LockCopy(info->network_name, sizeof info->network_name, line + 6);
    } else if (strcmp(line, "hide month") == 0) {
      info->no_month = 1;
    } else if (strcmp(line, "hide battery") == 0) {
      info->no_battery = 1;
    } else if (strcmp(line, "offline") == 0) {
      info->network = NET_OFFLINE;
      LockCopy(info->network_name, sizeof info->network_name, "Offline");
    }
  }
}

/* "TR" for the layout in use, from the names that setxkbmap leaves behind. */
static void LockReadLayout(Display *dpy, struct LockInfo *info) {
  Atom type;
  int format;
  unsigned long n = 0, after;
  unsigned char *data = NULL;
  info->layout[0] = 0;
  if (XGetWindowProperty(dpy, DefaultRootWindow(dpy),
                         XInternAtom(dpy, "_XKB_RULES_NAMES", False), 0, 256,
                         False, XA_STRING, &type, &format, &n, &after,
                         &data) == Success &&
      type == XA_STRING && format == 8 && data) {
    /* rules, model, layouts, variants, options; Xlib ends it with a 0 */
    const char *p = (const char *)data, *end = p + n;
    for (int i = 0; i < 2 && p < end; ++i) p += strlen(p) + 1;
    XkbStateRec state;
    int group = XkbGetState(dpy, XkbUseCoreKbd, &state) == Success ? state.group : 0;
    for (; p < end && group > 0; --group) {
      const char *comma = strchr(p, ',');
      if (!comma) break;
      p = comma + 1;
    }
    size_t k = 0;
    for (; p < end && g_ascii_isalpha(*p) && k < 3; ++p) {
      info->layout[k++] = g_ascii_toupper(*p);
    }
    info->layout[k] = 0;
  }
  if (data) XFree(data);
}

/* A descriptor that becomes readable when quick-tray writes the file anew. */
static int LockWatchInfo(void) {
  char path[300];
  int fd = inotify_init1(IN_CLOEXEC | IN_NONBLOCK);
  LockInfoFolder(path, sizeof path);
  if (fd >= 0 && inotify_add_watch(fd, path, IN_MOVED_TO | IN_DELETE) < 0) {
    close(fd); /* quick-tray has never run here */
    fd = -1;
  }
  return fd;
}

/* One that becomes readable with every message of the kernel about a device. */
static int LockWatchDevices(void) {
  int fd = socket(AF_NETLINK, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK,
                  NETLINK_KOBJECT_UEVENT);
  struct sockaddr_nl address = {.nl_family = AF_NETLINK, .nl_groups = 1};
  if (fd >= 0 && bind(fd, (struct sockaddr *)&address, sizeof address) < 0) {
    close(fd);
    fd = -1;
  }
  return fd;
}

/* Empty the descriptor; is a power supply among the messages? */
static int LockPowerNews(int fd) {
  char buf[4096];
  ssize_t n;
  int found = 0;
  while ((n = recv(fd, buf, sizeof buf, 0)) > 0 || (n < 0 && errno == ENOBUFS)) {
    static const char word[] = "SUBSYSTEM=power_supply";
    if (n < 0 || memmem(buf, n, word, sizeof word)) found = 1;
  }
  return found;
}

/* ---- drawing ------------------------------------------------------------ */

/* The symbols are 16 pixels high with lines of 1.5, as in the bar. */
static void LockIconStart(cairo_t *cr, double x, double base, unsigned rgb) {
  cairo_save(cr);
  cairo_translate(cr, x, base - 13);
  cairo_set_line_width(cr, 1.5);
  cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
  cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND);
  LockColor(cr, rgb, 1);
}

static void LockIconBattery(cairo_t *cr, int percent) {
  LockRoundRect(cr, 0.75, 4.25, 12.5, 7.5, 1.5);
  cairo_stroke(cr);
  cairo_rectangle(cr, 14, 6.5, 1.5, 3);
  cairo_fill(cr);
  cairo_rectangle(cr, 2.5, 6, 9 * CLAMP(percent, 4, 100) / 100.0, 4);
  cairo_fill(cr);
}

static void LockIconNetwork(cairo_t *cr, int kind) {
  if (kind == NET_WIRED) {
    LockRoundRect(cr, 5.25, 1.75, 5.5, 4, 0.5);
    LockRoundRect(cr, 0.75, 10.25, 5.5, 4, 0.5);
    LockRoundRect(cr, 9.75, 10.25, 5.5, 4, 0.5);
    cairo_move_to(cr, 8, 6);
    cairo_line_to(cr, 8, 8);
    cairo_move_to(cr, 3.5, 10);
    cairo_line_to(cr, 3.5, 8);
    cairo_line_to(cr, 12.5, 8);
    cairo_line_to(cr, 12.5, 10);
    cairo_stroke(cr);
    return;
  }
  for (int i = 1; i <= 2; ++i) {
    cairo_new_sub_path(cr);
    cairo_arc(cr, 8, 13, 5 * i - 0.5, -M_PI * 0.75, -M_PI * 0.25);
    cairo_stroke(cr);
  }
  cairo_arc(cr, 8, 12.5, 1.5, 0, 2 * M_PI);
  cairo_fill(cr);
  if (kind == NET_OFFLINE) {
    cairo_move_to(cr, 2.5, 2.5);
    cairo_line_to(cr, 13.5, 13.5);
    cairo_stroke(cr);
  }
}

static void LockIconKeyboard(cairo_t *cr) {
  LockRoundRect(cr, 0.75, 3.75, 14.5, 9, 1.5);
  cairo_stroke(cr);
  for (int i = 0; i < 4; ++i) {
    cairo_rectangle(cr, 3 + i * 2.8, 6, 1.5, 1.5);
  }
  cairo_rectangle(cr, 4.5, 9.25, 7, 1.5);
  cairo_fill(cr);
}

static void LockIconCalendar(cairo_t *cr) {
  LockRoundRect(cr, 1.75, 2.75, 12.5, 11.5, 1.5);
  cairo_move_to(cr, 2, 6.25);
  cairo_line_to(cr, 14, 6.25);
  cairo_move_to(cr, 5, 1);
  cairo_line_to(cr, 5, 3);
  cairo_move_to(cr, 11, 1);
  cairo_line_to(cr, 11, 3);
  cairo_stroke(cr);
  cairo_rectangle(cr, 9, 9, 3, 3);
  cairo_fill(cr);
}

/* The bell of quick-tray (bar_panels/tray.py). */
static void LockIconBell(cairo_t *cr) {
  cairo_move_to(cr, 3.25, 11.75);
  cairo_line_to(cr, 3.25, 7.25);
  cairo_curve_to(cr, 3.25, 4.4, 5.3, 2.25, 8, 2.25);
  cairo_curve_to(cr, 10.7, 2.25, 12.75, 4.4, 12.75, 7.25);
  cairo_line_to(cr, 12.75, 11.75);
  cairo_move_to(cr, 1.75, 11.75);
  cairo_line_to(cr, 14.25, 11.75);
  cairo_stroke(cr);
  cairo_arc(cr, 8, 13.2, 1.9, 0, M_PI);
  cairo_fill(cr);
}

static void LockRule(cairo_t *cr, double y) {
  cairo_rectangle(cr, COLUMN_X, y, CONTENT_W, 1);
  LockColor(cr, C_NAME, 0.11);
  cairo_fill(cr);
}

/* The first day shown for the month of tm (a Monday) and the number of weeks. */
static struct tm LockMonthStart(const struct tm *tm, int *weeks) {
  struct tm first = {.tm_year = tm->tm_year, .tm_mon = tm->tm_mon, .tm_mday = 1,
                     .tm_hour = 12, .tm_isdst = -1};
  mktime(&first);
  int before = (first.tm_wday + 6) % 7;
  struct tm last = {.tm_year = tm->tm_year, .tm_mon = tm->tm_mon + 1,
                    .tm_mday = 0, .tm_hour = 12, .tm_isdst = -1};
  mktime(&last);
  *weeks = (before + last.tm_mday + 6) / 7;
  first.tm_mday -= before;
  first.tm_isdst = -1;
  mktime(&first);
  return first;
}

/* The days that are over step back, today has a short line below it. */
static void LockMonth(cairo_t *cr, const struct tm *tm, double row) {
  static const char *names[] = {"Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"};
  /* Two digits, 17 pixels wide, end on both edges of the column's contents. */
  const double cell = (CONTENT_W - 17) / 6.0, x0 = COLUMN_X + 8.5;
  int weeks;
  struct tm day = LockMonthStart(tm, &weeks);
  for (int i = 0; i < 7; ++i) {
    LockText(cr, F_CAPS, names[i], x0 + cell * i, MONTH_BASE, C_MUTED, 1, 0.5, 0);
  }
  for (int i = 0; i < weeks * 7; ++i) {
    double cx = x0 + cell * (i % 7), base = MONTH_BASE + 6 + row * (i / 7 + 1);
    if (day.tm_mon == tm->tm_mon) {
      int left = day.tm_mday - tm->tm_mday;
      char text[12];
      snprintf(text, sizeof text, "%d", day.tm_mday);
      LockText(cr, left ? F_LOGIN : F_TODAY, text, cx, base,
               left < 0 ? C_MUTED : left ? C_TEXT : C_NAME, 1, 0.5, 0);
      if (!left) {
        cairo_rectangle(cr, round(cx - 9), base + 8, 18, 2);
        LockColor(cr, C_ACCENT, 1);
        cairo_fill(cr);
      }
    }
    day.tm_mday++;
    day.tm_isdst = -1;
    mktime(&day);
  }
}

/* The month and the lines below it, in the space down to the account. */
static void LockUpper(cairo_t *cr, const struct LockInfo *info,
                      const struct tm *tm, int h) {
  char bell[64];
  int lines = (info->plan[0] != 0) + (info->notifications > 0);
  int bottom = h - ACCOUNT_UP - AVATAR_R - 30;
  int below = lines ? 48 + 32 * lines : 12; /* the rule and the lines */
  int weeks, row = 34;
  LockMonthStart(tm, &weeks);
  while (row >= 28 && MONTH_BASE + 6 + row * weeks + below > bottom) row -= 2;
  double y = RULE_TOP - 34; /* without the month the lines take its place */
  if (row >= 28 && !info->no_month) {
    LockRule(cr, RULE_TOP);
    LockMonth(cr, tm, row);
    y = MONTH_BASE + 6 + row * weeks;
  } else if (y + below > bottom) { /* a very low screen */
    return;
  }
  if (!lines) return;
  LockRule(cr, y + 34);
  y += 70;
  if (info->plan[0]) {
    LockIconStart(cr, COLUMN_X, y, C_LABEL);
    LockIconCalendar(cr);
    cairo_restore(cr);
    LockText(cr, F_LOGIN, info->plan, COLUMN_X + 28, y, C_TEXT, 1, 0,
             CONTENT_W - 28);
    y += 32;
  }
  if (info->notifications > 0) {
    snprintf(bell, sizeof bell, "%d new notification%s", info->notifications,
             info->notifications == 1 ? "" : "s");
    LockIconStart(cr, COLUMN_X, y, C_LABEL);
    LockIconBell(cr);
    cairo_restore(cr);
    LockText(cr, F_LOGIN, bell, COLUMN_X + 28, y, C_TEXT, 1, 0, 0);
  }
}

/* Battery and network from the left, the keyboard layout at the right edge. */
static void LockStatus(cairo_t *cr, const struct LockInfo *info, double base) {
  const double icon = 24, gap = 22;
  double x = COLUMN_X, right = COLUMN_X + CONTENT_W;
  if (info->layout[0]) {
    right -= LockText(cr, F_SMALL, info->layout, right, base, C_SOFT, 1, 1, 0) + icon;
    LockIconStart(cr, right, base, C_LABEL);
    LockIconKeyboard(cr);
    cairo_restore(cr);
    right -= gap;
  }
  if (info->battery >= 0 && !info->no_battery) {
    char text[48];
    int low = !info->plugged && !info->charging && info->battery <= 20;
    snprintf(text, sizeof text, "%d %%%s", info->battery,
             info->charging ? ", charging" : "");
    LockIconStart(cr, x, base, low ? C_ERROR : C_LABEL);
    LockIconBattery(cr, info->battery);
    cairo_restore(cr);
    x += icon + gap + LockText(cr, F_SMALL, text, x + icon, base,
                               low ? C_ERROR : C_SOFT, 1, 0, 0);
  }
  if (info->network != NET_UNKNOWN && right - x > icon + 40) {
    LockIconStart(cr, x, base, C_LABEL);
    LockIconNetwork(cr, info->network);
    cairo_restore(cr);
    LockText(cr, F_SMALL, info->network_name, x + icon, base, C_SOFT, 1, 0,
             right - x - icon);
  }
}

#endif
