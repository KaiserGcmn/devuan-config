/* Status panels of the bar: CPU, RAM, battery, date and time.
 *
 * dwm.c includes this file just before drawbar(). The text comes from the root
 * window's name (slstatus writes it once a second), with '|' between panels:
 *
 *   CPU  12%|RAM  38%|BAT [▰▰▰▰▱]   80% •|DATE 23.11.2026|TIME 14:19:55
 *
 * Panels are recognised by their prefix, so any of them can be missing. A value
 * that cannot be read is shown as "--%", never as 0. statusbar() is called twice
 * per drawing: once to measure, once to draw.
 *
 * While system-check has a problem, its badge (dwm.c reads the file) is the first panel.
 */

#define BARMID          ((bh - 1) / 2)  /* pixel row the glyphs are centred on */
#define FULLTURN        6.28318530717958647692
#define PERCENTW        (drw_fontset_getwidth(drw, "100%"))

static const int iconw = 16;            /* CPU, RAM, date and time glyphs */
static const int baticonw = 26;         /* battery symbol with its terminal */
static const int icongap = 7;           /* glyph to gauge, gauge to number */
static const int gaugew = 24, gaugeh = 8;

/* ---- drawing helpers ---- */

static void
fillrect(int x, int y, int w, int h, const Clr *color)
{
	XSetForeground(dpy, drw->gc, color->pixel);
	XFillRectangle(dpy, drw->drawable, drw->gc, x, y, w, h);
}

/* Antialiased filled polygon (XRender coverage). */
static void
aapoly(XPointDouble *points, int n, const Clr *color)
{
	XRenderPictFormat *format;
	Picture dst, src;

	format = XRenderFindVisualFormat(dpy, DefaultVisual(dpy, screen));
	dst = XRenderCreatePicture(dpy, drw->drawable, format, 0, NULL);
	src = XRenderCreateSolidFill(dpy, &color->color);
	XRenderCompositeDoublePoly(dpy, PictOpOver, src, dst,
	                           XRenderFindStandardFormat(dpy, PictStandardA8),
	                           0, 0, 0, 0, points, n, 0);
	XRenderFreePicture(dpy, src);
	XRenderFreePicture(dpy, dst);
}

/* Antialiased disc; a polygon with 48 sides is exact enough at this size. */
static void
aadisc(double cx, double cy, double r, const Clr *color)
{
	XPointDouble points[48];
	int i;

	for (i = 0; i < 48; i++) {
		const double a = i * (FULLTURN / 48);

		points[i] = (XPointDouble){ cx + sin(a) * r, cy - cos(a) * r };
	}
	aapoly(points, 48, color);
}

/* Antialiased line whose width goes from w0 to w1. */
static void
aastroke(double x0, double y0, double x1, double y1, double w0, double w1,
         const Clr *color)
{
	const double dx = x1 - x0, dy = y1 - y0, len = hypot(dx, dy);
	XPointDouble quad[4];
	double nx, ny;

	if (len <= 0)
		return;
	nx = -dy / len;
	ny = dx / len;
	quad[0] = (XPointDouble){ x0 + nx * w0 / 2, y0 + ny * w0 / 2 };
	quad[1] = (XPointDouble){ x1 + nx * w1 / 2, y1 + ny * w1 / 2 };
	quad[2] = (XPointDouble){ x1 - nx * w1 / 2, y1 - ny * w1 / 2 };
	quad[3] = (XPointDouble){ x0 - nx * w0 / 2, y0 - ny * w0 / 2 };
	aapoly(quad, 4, color);
}

/* Antialiased rectangle with corners of radius r. */
static void
aaroundrect(double x0, double y0, double x1, double y1, double r, const Clr *color)
{
	const double corner[4][2] = { { x1 - r, y0 + r }, { x1 - r, y1 - r },
	                              { x0 + r, y1 - r }, { x0 + r, y0 + r } };
	XPointDouble points[28];
	int c, i, n = 0;

	for (c = 0; c < 4; c++)
		for (i = 0; i <= 6; i++) {
			const double a = (c * 6 + i) * (FULLTURN / 24);

			points[n++] = (XPointDouble){ corner[c][0] + sin(a) * r,
			                              corner[c][1] - cos(a) * r };
		}
	aapoly(points, n, color);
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

/* One scheme per whole percent, made once at start (setup). */
static void
loadrampinit(void)
{
	unsigned long stop[3];
	const char *names[2];
	char hex[8];
	int i;

	for (i = 0; i < 3; i++)
		stop[i] = strtoul(colors[SchemeLoadLow + i][ColFg] + 1, NULL, 16);
	names[ColFg] = hex;
	names[ColBg] = colors[SchemeLoadLow][ColBg];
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

/* ---- gauge panels: CPU, RAM and battery ---- */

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

/* Width of a gauge panel whose glyph is iconwidth wide. */
static int
gaugepanelw(int iconwidth)
{
	return statuspadding + 2 + iconwidth + icongap + gaugew + 2 + icongap
	       + PERCENTW + statuspadding;
}

/* Background, gauge and number of a gauge panel at x; returns the x of its glyph.
 * The number takes its colours from valuescheme, the gauge is filled in fill. */
static int
gaugepanel(int x, int iconwidth, int percent, Clr *valuescheme, const Clr *fill)
{
	const int iconx = x + statuspadding + 2;
	const int gaugex = iconx + iconwidth + icongap;
	const int valuex = gaugex + gaugew + 2 + icongap;
	const int y = BARMID - gaugeh / 2;
	char value[16];

	drw_setscheme(drw, scheme[SchemePanel]);
	drw_rect(drw, x, 0, gaugepanelw(iconwidth), bh, 1, 1);

	if (percent < 0)
		snprintf(value, sizeof(value), " --%%");
	else
		snprintf(value, sizeof(value), "%3d%%", percent);
	drw_setscheme(drw, valuescheme);
	drw_text(drw, valuex, 0, PERCENTW, bh, 0, value, 0);

	fillrect(gaugex, y, gaugew, gaugeh, &scheme[SchemeGauge][ColBg]);
	if (percent > 0) /* any use shows at least a sliver */
		fillrect(gaugex, y, MAX(2, (percent * gaugew + 50) / 100), gaugeh, fill);
	return iconx;
}

/* Processor: package with a dark core and three pins on each side. */
static void
chipicon(int x, int y, const Clr *tone)
{
	int pin;

	fillrect(x + 5, y + 5, 6, 6, &scheme[SchemeTagSel][ColBg]);
	XSetForeground(dpy, drw->gc, tone->pixel);
	XDrawRectangle(dpy, drw->drawable, drw->gc, x + 3, y + 3, 9, 9);
	for (pin = 5; pin <= 11; pin += 3) {
		XFillRectangle(dpy, drw->drawable, drw->gc, x + pin, y, 1, 2);
		XFillRectangle(dpy, drw->drawable, drw->gc, x + pin, y + 13, 1, 2);
		XFillRectangle(dpy, drw->drawable, drw->gc, x, y + pin, 2, 1);
		XFillRectangle(dpy, drw->drawable, drw->gc, x + 13, y + pin, 2, 1);
	}
}

/* Memory module: board, three dark chips and the contact pins below. */
static void
memoryicon(int x, int y, const Clr *tone)
{
	int chip, pin;

	for (chip = 2; chip <= 10; chip += 4)
		fillrect(x + chip, y + 4, 3, 4, &scheme[SchemeTagSel][ColBg]);
	XSetForeground(dpy, drw->gc, tone->pixel);
	XDrawRectangle(dpy, drw->drawable, drw->gc, x, y + 2, 15, 8);
	for (pin = 2; pin <= 14; pin += 2)
		if (pin != 8)
			XFillRectangle(dpy, drw->drawable, drw->gc, x + pin, y + 11, 1, 2);
}

static int
loadpanel(int x, const char *text, int render)
{
	const int cpu = text[0] == 'C';
	const int percent = readpercent(text, cpu ? "CPU " : "RAM ");
	Clr *tone = loadramp[MAX(percent, 0)];

	if (render) {
		x = gaugepanel(x, iconw, percent, tone, &tone[ColFg]);
		if (cpu)
			chipicon(x, BARMID - iconw / 2, &tone[ColFg]);
		else
			memoryicon(x, BARMID - iconw / 2, &tone[ColFg]);
	}
	return gaugepanelw(iconw);
}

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

/* The power state is drawn inside the casing: a bolt while charging, a plug on
 * mains, an arrow in use, "!" on a solid casing when critical. The level itself
 * is shown by the gauge, in the same colour. */
static void
batteryicon(int x, int y, int percent, int state, const Clr *tone, int low)
{
	XPoint casing[9] = {
		{ x + 1, y }, { x + 21, y }, { x + 22, y + 1 }, { x + 22, y + 12 },
		{ x + 21, y + 13 }, { x + 1, y + 13 }, { x, y + 12 }, { x, y + 1 },
		{ x + 1, y }
	};

	XSetForeground(dpy, drw->gc, (low ? tone : &scheme[SchemeGauge][ColBg])->pixel);
	XFillPolygon(dpy, drw->drawable, drw->gc, casing, 8, Convex, CoordModeOrigin);
	XSetForeground(dpy, drw->gc, tone->pixel);
	XDrawLines(dpy, drw->drawable, drw->gc, casing, 9, CoordModeOrigin);
	fillrect(x + 23, y + 4, 3, 6, tone);
	if (low) {
		fillrect(x + 10, y + 2, 3, 7, &scheme[SchemePanel][ColBg]);
		fillrect(x + 10, y + 10, 3, 2, &scheme[SchemePanel][ColBg]);
	} else if (percent < 0) {
		fillrect(x + 8, y + 6, 7, 2, tone);
	} else if (state == BatCharging) {
		aapoly((XPointDouble[]){
			{ x + 14.8, y + 1.2 }, { x + 6.6, y + 8.0 }, { x + 11.0, y + 8.0 },
			{ x + 8.4, y + 12.8 }, { x + 16.8, y + 5.6 }, { x + 12.2, y + 5.6 }
		}, 6, tone);
	} else if (state == BatIdle) {
		fillrect(x + 8, y + 2, 2, 3, tone);
		fillrect(x + 13, y + 2, 2, 3, tone);
		fillrect(x + 7, y + 5, 9, 4, tone);
		fillrect(x + 10, y + 9, 3, 3, tone);
	} else {
		fillrect(x + 10, y + 2, 3, 5, tone);
		aapoly((XPointDouble[]){
			{ x + 5.6, y + 6.6 }, { x + 17.4, y + 6.6 }, { x + 11.5, y + 12.6 }
		}, 3, tone);
	}
}

static int
batterypanel(int x, const char *text, int render)
{
	int state, low;
	const int percent = readbattery(text, &state);
	const Clr *tone;

	if (render) {
		low = percent >= 0 && percent <= 10 && state == BatDischarging;
		tone = &scheme[percent < 0 ? SchemePanel :
		               state == BatCharging ? SchemeBatCharge :
		               state == BatIdle ? SchemeTagSel :
		               low ? SchemeBatLow : SchemeBatUse][ColFg];
		x = gaugepanel(x, baticonw, percent,
		               scheme[low ? SchemeBatLow : SchemePanel], tone);
		batteryicon(x, BARMID - 7, percent, state, tone, low);
	}
	return gaugepanelw(baticonw);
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

/* Calendar page: casing with rounded corners, accent header, two binder rings,
 * "today" in the accent colour and a dash for the other days. */
static void
calendaricon(int x, int y)
{
	const Clr *steel = &scheme[SchemePanelDim][ColFg];
	const Clr *accent = &scheme[SchemePanelAccent][ColFg];

	aaroundrect(x + 1, y + 2, x + 14, y + 15, 2.2, steel);
	aaroundrect(x + 2, y + 3, x + 13, y + 14, 1.2, &scheme[SchemePanelDim][ColBg]);
	aaroundrect(x + 4, y, x + 5, y + 4.5, 0.5, steel);
	aaroundrect(x + 10, y, x + 11, y + 4.5, 0.5, steel);
	fillrect(x + 2, y + 5, 11, 2, accent);
	fillrect(x + 4, y + 9, 3, 3, accent);
	fillrect(x + 9, y + 10, 3, 1, &scheme[SchemePanelDim][ColBorder]);
}

/* Dial with the real time; only the empty dial if text is not HH:MM:SS. */
static void
clockicon(double cx, double cy, const char *text)
{
	const Clr *minutecolor = &scheme[SchemePanelBright][ColFg];
	int hour, minute, second;
	double angle;

	aadisc(cx, cy, 7.3, &scheme[SchemePanelAccent][ColFg]);
	aadisc(cx, cy, 5.9, &scheme[SchemePanelBright][ColBg]);
	if (!matches(text, "00:00:00"))
		return;
	hour = atoi(text);
	minute = atoi(text + 3);
	second = atoi(text + 6);
	angle = ((hour % 12) * 3600 + minute * 60 + second) * (FULLTURN / 43200);
	aastroke(cx, cy, cx + sin(angle) * 3.9, cy - cos(angle) * 3.9,
	         2.2, 1.7, &scheme[SchemeClockHour][ColFg]);
	angle = (minute * 60 + second) * (FULLTURN / 3600);
	aastroke(cx, cy, cx + sin(angle) * 5.4, cy - cos(angle) * 5.4,
	         1.5, 1.0, minutecolor);
	aadisc(cx, cy, 1.0, minutecolor);
}

/* "DATE DD.MM.YYYY" and "TIME HH:MM:SS": the first two numbers are bright, the
 * year and the seconds quieter, the marks between them in the accent colour.
 * Any other text is drawn as it is. */
static int
datetimepanel(int x, const char *text, int render)
{
	const int clock = text[0] == 'T';
	const char *value = text + 5;
	const int valuew = drw_fontset_getwidth(drw, value);
	const int iconx = x + statuspadding + 2;
	const int w = 2 * (statuspadding + 2) + iconw + icongap + valuew;
	int i, valuex = iconx + iconw + icongap;
	char glyph[2] = { 0, 0 };

	if (!render)
		return w;
	drw_setscheme(drw, scheme[clock ? SchemePanelBright : SchemePanelDim]);
	drw_rect(drw, x, 0, w, bh, 1, 1);
	if (matches(value, clock ? "00:00:00" : "00.00.0000")) {
		for (i = 0; value[i]; i++) {
			glyph[0] = value[i];
			drw_setscheme(drw, scheme[i == 2 || i == 5 ? SchemePanelAccent :
			                          i > 5 ? SchemePanelDim :
			                          clock ? SchemePanelBright : SchemePanel]);
			valuex = drw_text(drw, valuex, 0, drw_fontset_getwidth(drw, glyph),
			                  bh, 0, glyph, 0);
		}
	} else {
		drw_text(drw, valuex, 0, valuew, bh, 0, value, 0);
	}
	if (clock)
		clockicon(iconx + 7.5, BARMID + 0.5, value);
	else
		calendaricon(iconx, BARMID - 7);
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

static void
notepanel(size_t i, const char *text, int x, int w)
{
	size_t n;

	if (i >= LENGTH(drawn))
		return;
	for (n = 0; n + 1 < sizeof(drawn[i].name) && isalpha((unsigned char)text[n]); n++)
		drawn[i].name[n] = tolower((unsigned char)text[n]);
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
		else if (!strncmp(part, "DATE ", 5) || !strncmp(part, "TIME ", 5))
			width += datetimepanel(x + width, part, render);
		else if (!strcmp(part, "DND")) /* dwm-dnd holds the notifications */
			width += textpanel(x + width, part, SchemeTagSel, render);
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
