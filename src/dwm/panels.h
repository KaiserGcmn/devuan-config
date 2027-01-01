/* Status panels of the bar: CPU, RAM, battery, running time, date and time.
 *
 * dwm.c includes this file just before drawbar(). The text comes from the root
 * window's name (slstatus writes it once a second), with '|' between panels:
 *
 *   CPU  12%|RAM  38%|BAT [▰▰▰▰▱]   80% •|DATE 23.11.2026|TIME 14:19:55
 *
 * and, if it was chosen, UP 3h 05m after the battery.
 *
 * Panels are recognised by their prefix, so any of them can be missing. A value
 * that cannot be read is shown as "--%", never as 0. statusbar() is called twice
 * per drawing: once to measure, once to draw.
 *
 * While system-check has a problem, its badge (dwm.c reads the file) is the first panel.
 */

#define FULLTURN        6.28318530717958647692
#define PERCENTW(text)  MAX(drw_fontset_getwidth(drw, text), drw_fontset_getwidth(drw, "99%"))

/* All symbols are drawn ICON high, on a grid of whole pixels, with lines of LINEW whose outer
 * edge lies on that grid: one full pixel and a softer one inside. The pen makes them as high as
 * symbolsize says; SYM is the place in the bar that so many pixels of a drawing take then. */
#define ICON            16
#define LINEW           1.5
#define SYM(pixels)     (((pixels) * symbolsize + ICON / 2) / ICON)

static const int baticonw = 26;         /* battery with its terminal */
static const int batmarkw = 38;         /* the same with the bolt or the plug beside it */
static const int icongap = 7;           /* symbol to gauge, gauge to number */
static const int gaugew = 26, gaugeh = 6;

/* ---- drawing helpers ---- */

static void
fillrect(int x, int y, int w, int h, const Clr *color)
{
	XSetForeground(dpy, drw->gc, color->pixel);
	XFillRectangle(dpy, drw->drawable, drw->gc, x, y, w, h);
}

/* The row the digits are centred on, so symbols and gauges stand level with them. */
static int
textmiddle(void)
{
	static int above;       /* half the height of a digit */
	static int of = -1;     /* for this size of the text */
	XGlyphInfo digit;

	if (of != textwish) {
		of = textwish;
		XftTextExtentsUtf8(dpy, drw->fonts->xfont, (const XftChar8 *)"0", 1, &digit);
		above = (digit.y + 1) / 2;
	}
	return (bh - (int)drw->fonts->h) / 2 + drw->fonts->xfont->ascent - above;
}

static void
ink(cairo_t *cr, const Clr *color)
{
	cairo_set_source_rgb(cr, color->color.red / 65535.0, color->color.green / 65535.0,
	                     color->color.blue / 65535.0);
}

/* A pen for a symbol whose left end is at x, on the middle row; penup() ends it. */
static cairo_t *
pen(int x)
{
	cairo_surface_t *surface = cairo_xlib_surface_create(dpy, drw->drawable,
		DefaultVisual(dpy, screen), drw->w, drw->h);
	cairo_t *cr = cairo_create(surface);

	cairo_surface_destroy(surface); /* cr keeps it */
	cairo_translate(cr, x, textmiddle() - symbolsize / 2);
	cairo_scale(cr, symbolsize / (double)ICON, symbolsize / (double)ICON);
	cairo_set_line_width(cr, LINEW);
	cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
	cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND);
	return cr;
}

static void
penup(cairo_t *cr)
{
	cairo_surface_flush(cairo_get_target(cr));
	cairo_destroy(cr);
}

/* Path of a rectangle with corners of radius r. */
static void
roundrect(cairo_t *cr, double x, double y, double w, double h, double r)
{
	r = MIN(r, MIN(w, h) / 2);
	cairo_new_sub_path(cr);
	cairo_arc(cr, x + w - r, y + r, r, -FULLTURN / 4, 0);
	cairo_arc(cr, x + w - r, y + h - r, r, 0, FULLTURN / 4);
	cairo_arc(cr, x + r, y + h - r, r, FULLTURN / 4, FULLTURN / 2);
	cairo_arc(cr, x + r, y + r, r, FULLTURN / 2, FULLTURN * 3 / 4);
	cairo_close_path(cr);
}

/* Outline of LINEW inside the given edges. */
static void
frame(cairo_t *cr, double x, double y, double w, double h, double r)
{
	roundrect(cr, x + LINEW / 2, y + LINEW / 2, w - LINEW, h - LINEW, r - LINEW / 2);
	cairo_stroke(cr);
}

/* Corners of a gauge: round ends, or straight ones when the user chose square corners. */
static double
gaugeround(double round)
{
	return appearance_radius() == 0 ? 0 : round;
}

/* ---- colour by load ---- */

/* Colour for a load in percent: loadlow and less is the first stop, loadmid the
 * second, loadhigh and more the third, with smooth steps between them. */
static unsigned long
loadblend(int percent, const unsigned long stop[3])
{
	const int at[3] = { loadlow, loadmid, loadhigh };
	unsigned long rgb = 0;
	int seg, span, pos, shift, from, to;

	if (percent <= at[0])
		return stop[0];
	if (percent >= at[2])
		return stop[2];
	seg = percent < at[1] ? 0 : 1;
	span = at[seg + 1] - at[seg];
	pos = percent - at[seg];
	for (shift = 16; shift >= 0; shift -= 8) {
		from = (stop[seg] >> shift) & 0xFF;
		to = (stop[seg + 1] >> shift) & 0xFF;
		rgb |= (unsigned long)(from + ((to - from) * pos +
		       (to > from ? span / 2 : -(span / 2))) / span) << shift;
	}
	return rgb;
}

/* One scheme per whole percent, made with the other colours (schemesinit). */
static void
loadrampinit(void)
{
	unsigned long stop[3];
	const char *names[2];
	char hex[8];
	int i;

	for (i = 0; i < 3; i++)
		stop[i] = strtoul(appearance_str(colors[SchemeLoadLow + i][ColFg]) + 1, NULL, 16);
	names[ColFg] = hex;
	names[ColBg] = appearance_str(colors[SchemeLoadLow][ColBg]);
	for (i = 0; i <= 100; i++) {
		snprintf(hex, sizeof(hex), "#%06lX", loadblend(i, stop));
		loadramp[i] = drw_scm_create(drw, names, LENGTH(names));
	}
}

static void
loadrampfree(void)
{
	int i;

	for (i = 0; i <= 100; i++)
		drw_scm_free(drw, loadramp[i], 2);
}

/* ---- CPU and RAM: symbol, gauge and number ---- */

/* Reads "<prefix>NN%"; -1 if it is missing or malformed. */
static int
readpercent(const char *text, const char *prefix)
{
	const size_t len = strlen(prefix);
	char *end;
	long value;

	if (strncmp(text, prefix, len))
		return -1;
	for (text += len; *text == ' '; text++);
	if (*text < '0' || *text > '9')
		return -1;
	errno = 0;
	value = strtol(text, &end, 10);
	return errno || value > 100 || *end != '%' || end[1] ? -1 : (int)value;
}

/* The number of a panel; the place for it is as wide as "99%", or wider for "100%". */
static const char *
percenttext(int percent)
{
	static char value[16];

	if (percent < 0)
		return "--%";
	snprintf(value, sizeof(value), "%2d%%", percent);
	return value;
}

/* Processor: package with its die and two contacts on each side. */
static void
chipicon(int x, const Clr *tone)
{
	static const double at[2] = { 5.25, 10.75 };
	cairo_t *cr = pen(x);
	int i;

	ink(cr, tone);
	frame(cr, 2, 2, 12, 12, 2.6);
	roundrect(cr, 5.5, 5.5, 5, 5, 0.8);
	cairo_fill(cr);
	cairo_set_line_cap(cr, CAIRO_LINE_CAP_BUTT);
	for (i = 0; i < 2; i++) {
		cairo_move_to(cr, at[i], 0);
		cairo_line_to(cr, at[i], 2);
		cairo_move_to(cr, at[i], 14);
		cairo_line_to(cr, at[i], 16);
		cairo_move_to(cr, 0, at[i]);
		cairo_line_to(cr, 2, at[i]);
		cairo_move_to(cr, 14, at[i]);
		cairo_line_to(cr, 16, at[i]);
	}
	cairo_stroke(cr);
	penup(cr);
}

/* Memory module: board with three chips, contacts below with the gap of the notch. */
static void
memoryicon(int x, const Clr *tone)
{
	static const double contact[4] = { 2.75, 5.75, 10.25, 13.25 };
	cairo_t *cr = pen(x);
	int i;

	ink(cr, tone);
	frame(cr, 0, 2, 16, 10, 2.2);
	for (i = 0; i < 3; i++)
		cairo_rectangle(cr, 3 + 4 * i, 5, 2, 4);
	cairo_fill(cr);
	cairo_set_line_cap(cr, CAIRO_LINE_CAP_BUTT);
	for (i = 0; i < 4; i++) {
		cairo_move_to(cr, contact[i], 12);
		cairo_line_to(cr, contact[i], 14);
	}
	cairo_stroke(cr);
	penup(cr);
}

static void
gauge(int x, int percent, const Clr *fill)
{
	const double y = (ICON - gaugeh) / 2;
	cairo_t *cr = pen(x);

	roundrect(cr, 0, y, gaugew, gaugeh, gaugeround(gaugeh / 2.0));
	ink(cr, &scheme[SchemeGauge][ColBg]);
	cairo_fill_preserve(cr);
	cairo_clip(cr);
	if (percent > 0) { /* any use shows at least a sliver */
		roundrect(cr, 0, y, MAX(2, percent * gaugew / 100.0), gaugeh, gaugeround(1));
		ink(cr, fill);
		cairo_fill(cr);
	}
	penup(cr);
}

static int
loadpanel(int x, const char *text, int render)
{
	const int cpu = text[0] == 'C';
	const int percent = readpercent(text, cpu ? "CPU " : "RAM ");
	const char *value = percenttext(percent);
	const int valuew = PERCENTW(value);
	const int w = 2 * (statuspadding + 2) + SYM(ICON) + 2 * SYM(icongap) + SYM(gaugew) + valuew;
	Clr *tone = loadramp[MAX(percent, 0)];

	if (!render)
		return w;
	drw_setscheme(drw, tone);
	drw_rect(drw, x, 0, w, bh, 1, 1);
	x += statuspadding + 2;
	if (cpu)
		chipicon(x, &tone[ColFg]);
	else
		memoryicon(x, &tone[ColFg]);
	x += SYM(ICON) + SYM(icongap);
	gauge(x, percent, &tone[ColFg]);
	drw_text(drw, x + SYM(gaugew) + SYM(icongap), 0, valuew, bh, 0, value, 0);
	return w;
}

/* ---- battery ---- */

/* Power state, from the arrow after the percentage. */
enum { BatDischarging, BatCharging, BatIdle }; /* idle: on mains, not charging */

/* Reads "BAT [cells]  NN% <arrow>"; -1 if it is missing or malformed. */
static int
readbattery(const char *text, int *state)
{
	const char *value;
	char *end;
	long percent;

	*state = BatDischarging;
	if (strncmp(text, "BAT [", 5) || !(value = strchr(text + 5, ']')))
		return -1;
	for (value++; *value == ' '; value++);
	if (*value < '0' || *value > '9')
		return -1;
	errno = 0;
	percent = strtol(value, &end, 10);
	if (errno || percent > 100 || *end != '%')
		return -1;
	for (end++; *end == ' '; end++);
	if (!strcmp(end, "↑"))
		*state = BatCharging;
	else if (!strcmp(end, "•"))
		*state = BatIdle;
	else if (strcmp(end, "↓") && strcmp(end, "?"))
		return -1;
	return (int)percent;
}

/* Battery with its level, and beside it a bolt while charging or a plug on mains. "!" stands
 * in the casing when it is nearly empty. */
static void
batteryicon(int x, int percent, int state, int low, const Clr *tone)
{
	static const double bolt[6][2] = {
		{ 35.4, 2 }, { 30.8, 9 }, { 33.7, 9 }, { 32.6, 14 }, { 37.2, 6.8 }, { 34.3, 6.8 }
	};
	cairo_t *cr = pen(x);
	int i;

	ink(cr, tone);
	frame(cr, 0, 2, 23, 12, 3.2);
	roundrect(cr, 24, 6, 2, 4, 1);
	if (percent > 0)
		roundrect(cr, 3, 5, MAX(2, percent * 17 / 100.0), 6, 1);
	if (low) {
		cairo_rectangle(cr, 11, 5, 2, 3.5);
		cairo_rectangle(cr, 11, 9.5, 2, 1.5);
	}
	cairo_fill(cr);
	if (state == BatCharging) {
		for (i = 0; i < 6; i++)
			cairo_line_to(cr, bolt[i][0], bolt[i][1]);
	} else if (state == BatIdle) {
		cairo_rectangle(cr, 31.5, 2, 1.5, 3);
		cairo_rectangle(cr, 35, 2, 1.5, 3);
		cairo_rectangle(cr, 33.25, 10.5, 1.5, 3.5);
		cairo_new_sub_path(cr);
		cairo_arc(cr, 34, 7, 4, 0, FULLTURN / 2);
		cairo_line_to(cr, 30, 5);
		cairo_line_to(cr, 38, 5);
		cairo_close_path(cr);
	}
	cairo_fill(cr);
	penup(cr);
}

static int
batterypanel(int x, const char *text, int render)
{
	int state;
	const int percent = readbattery(text, &state);
	const int low = percent >= 0 && percent <= 10 && state == BatDischarging;
	const int iconw = SYM(state == BatDischarging ? baticonw : batmarkw);
	const char *value = percenttext(percent);
	const int valuew = PERCENTW(value);
	const int w = 2 * (statuspadding + 2) + iconw + SYM(icongap) + valuew;

	if (!render)
		return w;
	drw_setscheme(drw, scheme[low ? SchemeBatLow : SchemePanel]);
	drw_rect(drw, x, 0, w, bh, 1, 1);
	x += statuspadding + 2;
	batteryicon(x, percent, state, low,
	            &scheme[percent < 0 ? SchemePanel :
	                    state == BatCharging ? SchemeBatCharge :
	                    state == BatIdle ? SchemeTagSel :
	                    low ? SchemeBatLow : SchemeBatUse][ColFg]);
	drw_text(drw, x + iconw + SYM(icongap), 0, valuew, bh, 0, value, 0);
	return w;
}

/* ---- date and time ---- */

/* Does text look like the pattern? A '0' in the pattern stands for any digit. */
static int
matches(const char *text, const char *pattern)
{
	for (; *pattern; text++, pattern++)
		if (*pattern == '0' ? *text < '0' || *text > '9' : *text != *pattern)
			return 0;
	return !*text;
}

/* Calendar page: two rings, the line under its head and today in the accent colour. */
static void
calendaricon(int x)
{
	cairo_t *cr = pen(x);

	ink(cr, &scheme[SchemePanelDim][ColFg]);
	frame(cr, 1, 2, 14, 13, 2.8);
	cairo_rectangle(cr, 2, 5, 12, 1.5);
	cairo_fill(cr);
	cairo_set_line_cap(cr, CAIRO_LINE_CAP_BUTT);
	cairo_move_to(cr, 4.75, 0.5);
	cairo_line_to(cr, 4.75, 3.5);
	cairo_move_to(cr, 11.25, 0.5);
	cairo_line_to(cr, 11.25, 3.5);
	cairo_stroke(cr);
	cairo_rectangle(cr, 9, 9, 3, 3);
	ink(cr, &scheme[SchemePanelAccent][ColFg]);
	cairo_fill(cr);
	penup(cr);
}

static void
hand(cairo_t *cr, double turn, double length, double width)
{
	cairo_set_line_width(cr, width);
	cairo_move_to(cr, 8, 8);
	cairo_line_to(cr, 8 + sin(turn * FULLTURN) * length, 8 - cos(turn * FULLTURN) * length);
	cairo_stroke(cr);
}

/* Dial with the real time; only the empty dial if text is not HH:MM:SS or HH:MM. */
static void
clockicon(int x, const char *text)
{
	cairo_t *cr = pen(x);
	double minutes;

	ink(cr, &scheme[SchemePanelDim][ColFg]);
	cairo_arc(cr, 8, 8, 8 - LINEW / 2, 0, FULLTURN);
	cairo_stroke(cr);
	if (matches(text, "00:00:00") || matches(text, "00:00")) {
		minutes = atoi(text + 3) + (text[5] ? atoi(text + 6) / 60.0 : 0);
		ink(cr, &scheme[SchemePanelBright][ColFg]);
		hand(cr, minutes / 60, 5, 1.3);
		ink(cr, &scheme[SchemePanelAccent][ColFg]);
		hand(cr, (atoi(text) % 12 + minutes / 60) / 12, 3.4, 1.8);
	}
	penup(cr);
}

/* Hourglass with the sand below. */
static void
hourglassicon(int x)
{
	cairo_t *cr = pen(x);
	int side;

	ink(cr, &scheme[SchemePanelDim][ColFg]);
	for (side = -1; side <= 1; side += 2) {
		cairo_move_to(cr, 8 + side * 4.25, 1.75);
		cairo_line_to(cr, 8 + side * 4.25, 3.75);
		cairo_curve_to(cr, 8 + side * 4.25, 6.25, 8 + side * 1.25, 6.5, 8 + side * 1.25, 8);
		cairo_curve_to(cr, 8 + side * 1.25, 9.5, 8 + side * 4.25, 9.75, 8 + side * 4.25, 12.25);
		cairo_line_to(cr, 8 + side * 4.25, 14.25);
	}
	cairo_move_to(cr, 2.75, 1.75);
	cairo_line_to(cr, 13.25, 1.75);
	cairo_move_to(cr, 2.75, 14.25);
	cairo_line_to(cr, 13.25, 14.25);
	cairo_stroke(cr);
	ink(cr, &scheme[SchemePanelAccent][ColFg]);
	cairo_move_to(cr, 5.75, 13);
	cairo_line_to(cr, 8, 10.5);
	cairo_line_to(cr, 10.25, 13);
	cairo_close_path(cr);
	cairo_fill(cr);
	penup(cr);
}

/* Scheme of the character at i in a date or a time: the marks between the numbers are in the
 * accent colour, the seconds and the year (four digits) quieter than the rest. In the running time the letters are. */
static int
datetimescheme(const char *value, int i, char kind)
{
	int from = i, to = i;

	if (kind == 'U')
		return isdigit((unsigned char)value[i]) ? SchemePanel : SchemePanelDim;
	if (strchr(".:-", value[i]))
		return SchemePanelAccent;
	if (kind == 'T')
		return i > 5 ? SchemePanelDim : SchemePanelBright;
	while (from > 0 && isdigit((unsigned char)value[from - 1]))
		from--;
	while (isdigit((unsigned char)value[to]))
		to++;
	return to - from == 4 ? SchemePanelDim : SchemePanel;
}

/* "DATE 29.12.2026" or another form of the date, "TIME 14:19:55" or "TIME 14:19" (the user
 * chooses it, see choice.c of slstatus), "UP 3h 05m". A text without a digit is drawn as it is. */
static int
datetimepanel(int x, const char *text, int render)
{
	const char kind = text[0];
	const char *value = strchr(text, ' ') + 1;
	const int valuew = drw_fontset_getwidth(drw, value);
	const int iconx = x + statuspadding + 2;
	const int w = 2 * (statuspadding + 2) + SYM(ICON) + SYM(icongap) + valuew;
	int i, valuex = iconx + SYM(ICON) + SYM(icongap);
	char glyph[2] = { 0, 0 };

	if (!render)
		return w;
	drw_setscheme(drw, scheme[kind == 'T' ? SchemePanelBright : SchemePanelDim]);
	drw_rect(drw, x, 0, w, bh, 1, 1);
	if (strpbrk(value, "0123456789")) {
		for (i = 0; value[i]; i++) {
			glyph[0] = value[i];
			drw_setscheme(drw, scheme[datetimescheme(value, i, kind)]);
			valuex = drw_text(drw, valuex, 0, drw_fontset_getwidth(drw, glyph),
			                  bh, 0, glyph, 0);
		}
	} else {
		drw_text(drw, valuex, 0, valuew, bh, 0, value, 0);
	}
	if (kind == 'T')
		clockicon(iconx, value);
	else if (kind == 'U')
		hourglassicon(iconx);
	else
		calendaricon(iconx);
	return w;
}

/* ---- the whole strip ---- */

/* Plain text panel: the do-not-disturb badge and anything without a prefix. */
static int
textpanel(int x, const char *text, int panelscheme, int render)
{
	const int w = drw_fontset_getwidth(drw, text) + 2 * statuspadding;

	if (render) {
		drw_setscheme(drw, scheme[panelscheme]);
		drw_text(drw, x, 0, w, bh, statuspadding, text, 0);
	}
	return w;
}

/* The panels as they were drawn last, for clicks: first word of the text in small
 * letters and the place in the bar. */
static struct { char name[LENGTH(panelname)]; int x, w; } drawn[8];

/* Sets panelname and panelmiddle (config.h) for a click at x in the bar of m. */
static void
findpanel(const Monitor *m, int x)
{
	size_t i;

	panelname[0] = '\0';
	for (i = 0; i < LENGTH(drawn) && drawn[i].w; i++)
		if (x >= drawn[i].x && x < drawn[i].x + drawn[i].w) {
			memcpy(panelname, drawn[i].name, sizeof(panelname));
			snprintf(panelmiddle, sizeof(panelmiddle), "%d",
			         barx(m) + drawn[i].x + drawn[i].w / 2);
		}
}

/* Lets the process that quick-tray keeps ready open the window of the panel that was
 * clicked (bar_panels/ready.py), which saves the start of bar-panel. Runs in the process
 * that spawn() has made, so dwm never waits. Returns if none is ready: then spawn()
 * starts bar-panel, which opens the window by itself. */
static void
askpanel(void)
{
	struct sockaddr_un place = { .sun_family = AF_UNIX };
	struct timeval limit = { .tv_usec = 500000 };
	struct timespec now;
	const char *runtime = getenv("XDG_RUNTIME_DIR"), *display = getenv("DISPLAY");
	char words[256], answer[3];
	int fd, n;

	if (!runtime || !display || (size_t)snprintf(place.sun_path, sizeof(place.sun_path),
	    "%s/bar-panels", runtime) >= sizeof(place.sun_path))
		return;
	clock_gettime(CLOCK_MONOTONIC, &now);
	/* its folder (not known here), the display, the time of the click, the command and its words */
	n = snprintf(words, sizeof(words), "%c%s%c%lld.%09ld%cbar-panel%c%s%c%s", 0, display, 0,
	             (long long)now.tv_sec, now.tv_nsec, 0, 0, panelname, 0, panelmiddle);
	if (n < 0 || (size_t)n >= sizeof(words))
		return;
	if ((fd = socket(AF_UNIX, SOCK_SEQPACKET, 0)) < 0)
		return;
	if (!setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &limit, sizeof(limit))
	    && !setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &limit, sizeof(limit))
	    && !connect(fd, (struct sockaddr *)&place, sizeof(place))
	    && send(fd, words, n, MSG_NOSIGNAL) == n
	    && recv(fd, answer, sizeof(answer), 0) == 3 && !memcmp(answer, "yes", 3))
		_exit(EXIT_SUCCESS);
	close(fd);
}

static void
notepanel(size_t i, const char *text, int x, int w)
{
	size_t n;

	if (i >= LENGTH(drawn))
		return;
	/* not tolower(): in Turkish it leaves the I of TIME as it is */
	for (n = 0; n + 1 < sizeof(drawn[i].name) && ((text[n] >= 'A' && text[n] <= 'Z') || (text[n] >= 'a' && text[n] <= 'z')); n++)
		drawn[i].name[n] = text[n] | 0x20;
	drawn[i].name[n] = '\0';
	drawn[i].x = x;
	drawn[i].w = w;
}

/* Thin line between two panels, drawn in the gap that starts at x. */
static void
panelgap(int x)
{
	fillrect(x, 0, statusgap, bh, &scheme[SchemePanel][ColBg]);
	fillrect(x + statusgap / 2, 7, 1, MAX(1, bh - 15), &scheme[SchemePanel][ColBorder]);
}

/* ---- do not disturb ---- */

/* A bell crossed out (a crescent looked like the night light), or the sign that was chosen in the settings,
 * see tagcolors.h. dwm-dnd holds the notifications while it is there. */
static int
quietpanel(int x, int render)
{
	const int w = SYM(ICON) + 2 * (statuspadding + 2);
	double size;
	cairo_t *cr;
	int line;

	if (!render)
		return w;
	fillrect(x, 0, w, bh, &scheme[SchemePanel][ColBg]);
	cr = pen(x + statuspadding + 2);
	ink(cr, &scheme[SchemePanelAccent][ColFg]);
	if (quietsign) {
		size = cairo_image_surface_get_width(quietsign);
		cairo_scale(cr, ICON / size, ICON / size);
		if (quietshape) {
			cairo_mask_surface(cr, quietsign, 0, 0);
		} else {
			cairo_set_source_surface(cr, quietsign, 0, 0);
			cairo_paint(cr);
		}
		penup(cr);
		return w;
	}
	cairo_move_to(cr, 3.25, 11.75);
	cairo_line_to(cr, 3.25, 7.25);
	cairo_curve_to(cr, 3.25, 4.4, 5.3, 2.25, 8, 2.25);
	cairo_curve_to(cr, 10.7, 2.25, 12.75, 4.4, 12.75, 7.25);
	cairo_line_to(cr, 12.75, 11.75);
	cairo_move_to(cr, 1.75, 11.75);
	cairo_line_to(cr, 14.25, 11.75);
	cairo_stroke(cr);
	cairo_arc(cr, 8, 13.2, 1.9, 0, FULLTURN / 2); /* the clapper */
	cairo_fill(cr);
	for (line = 0; line < 2; line++) { /* across it, with a cut-out edge */
		ink(cr, line ? &scheme[SchemePanelAccent][ColFg] : &scheme[SchemePanel][ColBg]);
		cairo_set_line_width(cr, line ? 1.4 : 3.2);
		cairo_move_to(cr, 2, 1.2);
		cairo_line_to(cr, 14, 14.8);
		cairo_stroke(cr);
	}
	penup(cr);
	return w;
}

/* Width of the status text; it is also drawn at x if render is set. */
int
statusbar(int x, int render)
{
	char text[sizeof(stext)], *part, *next;
	int start, width = 0;
	size_t n = 0;

	memcpy(text, stext, sizeof(text));
	if (checktext[0]) { /* system-check found a problem: first panel, click name "check" */
		width += textpanel(x, checktext, SchemeAlert, render);
		if (render) {
			notepanel(n++, "check", x, width + statusgap);
			panelgap(x + width);
		}
		width += statusgap;
	}
	for (part = text; part; part = next) {
		if ((next = strchr(part, '|')))
			*next++ = '\0';
		start = width;
		if (!strncmp(part, "CPU ", 4) || !strncmp(part, "RAM ", 4))
			width += loadpanel(x + width, part, render);
		else if (!strncmp(part, "BAT ", 4))
			width += batterypanel(x + width, part, render);
		else if (!strncmp(part, "DATE ", 5) || !strncmp(part, "TIME ", 5) || !strncmp(part, "UP ", 3))
			width += datetimepanel(x + width, part, render);
		else if (!strcmp(part, "DND")) /* dwm-dnd holds the notifications */
			width += quietpanel(x + width, render);
		else
			width += textpanel(x + width, part, SchemeNorm, render);
		if (render)
			notepanel(n++, part, x + start, width - start + (next ? statusgap : 0));
		if (!next)
			break;
		if (render)
			panelgap(x + width);
		width += statusgap;
	}
	if (render)
		notepanel(n, "", 0, 0); /* end of the list */
	return width;
}
