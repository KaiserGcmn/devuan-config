/* What is chosen on the Bar page of the settings window: colours of their own for the numbers of the
 * workspaces (2026-12-31), the place and the size of the bar, and on the page Windows how the windows
 * are laid out (2027-01-01). dwm.c includes this file.
 *
 *   3 #dba94f        number 3, in $XDG_CONFIG_HOME/dwm-tags.conf, else below ~/.config
 *   bar top          the bar is at the upper edge of the screen
 *   bar height 34    pixels; without this line as the text needs it
 *   bar text 14      points
 *   bar symbols 20   pixels
 *   bar quiet shape  the sign for do not disturb is bar-signs/shown-quiet.png in the same folder, in the
 *                    colour of the bar; picture: in its own colours
 *   bar neon shown   light around the number of the workspace that is shown, all: around every one (neon.h)
 *   window layout mono   tile, float or mono, for workspaces without windows
 *   window main 60   percent of the screen for the main window
 *   window gap 8     pixels between two windows, and around them if there is more than one
 *   window new last  a new window comes after the others, not in the main place
 *   window follow no the window under the pointer is not active before it is clicked
 *
 * The number, the mark below it while it has windows, and the line above the one that is shown
 * have the colour. Any other line is ignored; without the file all are as the rest of the bar.
 * It is read again together with the other colours (_APPEARANCE_CHANGED).
 *
 * The bar is never lower than what stands in it. bar_panels/tagline.py counts in the same way.
 */

static int barwish, textwish;   /* height and size of the text, 0 for the usual one */
static int usedgap;             /* what the windows have now, see placewindows() */
static float usedmain;
static const Layout *usedlayout;

enum { NeonOff, NeonShown, NeonAll };
static int tagneon;             /* light around the numbers, see neon.h */

static cairo_surface_t *quietsign; /* NULL for the usual one */
static int quietshape;

static Clr tagcolor[LENGTH(tags)];
static int tagcolored[LENGTH(tags)];

/* The picture at path as the sign for do not disturb; the usual one if it is none. */
static void
quietsignload(const char *path, int shape)
{
	cairo_surface_t *s = cairo_image_surface_create_from_png(path);
	const int size = cairo_image_surface_get_width(s); /* 0 if it was not read */

	if (size < 1 || size > 256 || size != cairo_image_surface_get_height(s)) {
		cairo_surface_destroy(s);
		return;
	}
	if (quietsign)
		cairo_surface_destroy(quietsign);
	quietsign = s;
	quietshape = shape;
}

void
tagcolorsload(void)
{
	const char *config = getenv("XDG_CONFIG_HOME"), *home = getenv("HOME");
	char path[4096], picture[4128], line[64], name[8];
	FILE *f;
	int i, n;
	static int usual = -1, usualsymbols;

	if (usual < 0) {
		usual = topbar;
		usualsymbols = symbolsize;
	}
	topbar = usual;
	symbolsize = usualsymbols;
	barwish = textwish = gappx = newlast = 0;
	follow = 1;
	tagneon = NeonOff;
	mainwish = mfact;
	firstlayout = &layouts[0];
	if (quietsign)
		cairo_surface_destroy(quietsign);
	quietsign = NULL;
	for (i = 0; i < LENGTH(tags); i++) {
		if (tagcolored[i])
			drw_clr_free(drw, &tagcolor[i]);
		tagcolored[i] = 0;
	}
	if (config && *config == '/')
		n = snprintf(path, sizeof(path), "%s/dwm-tags.conf", config);
	else
		n = snprintf(path, sizeof(path), "%s/.config/dwm-tags.conf", home ? home : "");
	if (n < 0 || (size_t)n >= sizeof(path) || !(f = fopen(path, "re")))
		return;
	for (n = 0; n < 100 && fgets(line, sizeof(line), f); n++) {
		if (!strncmp(line, "bar top", 7))
			topbar = 1;
		if (sscanf(line, "bar height %d", &i) == 1 && i >= 16 && i <= 100)
			barwish = i;
		if (sscanf(line, "bar text %d", &i) == 1 && i >= 6 && i <= 40)
			textwish = i;
		if (sscanf(line, "bar symbols %d", &i) == 1 && i >= 8 && i <= 64)
			symbolsize = i;
		if (!strncmp(line, "bar quiet ", 10)) {
			snprintf(picture, sizeof(picture), "%.*sbar-signs/shown-quiet.png",
			         (int)(strrchr(path, '/') + 1 - path), path);
			quietsignload(picture, !strncmp(line + 10, "shape", 5));
		}
		if (!strncmp(line, "bar neon shown", 14))
			tagneon = NeonShown;
		if (!strncmp(line, "bar neon all", 12))
			tagneon = NeonAll;
		if (!strncmp(line, "window layout float", 19))
			firstlayout = &layouts[1];
		if (!strncmp(line, "window layout mono", 18))
			firstlayout = &layouts[2];
		if (sscanf(line, "window main %d", &i) == 1 && i >= 5 && i <= 95)
			mainwish = i / 100.0;
		if (sscanf(line, "window gap %d", &i) == 1 && i >= 0 && i <= 100)
			gappx = i;
		if (!strncmp(line, "window new last", 15))
			newlast = 1;
		if (!strncmp(line, "window follow no", 16))
			follow = 0;
		if (sscanf(line, "%d %7s", &i, name) != 2 || i < 1 || i > LENGTH(tags)
		|| strlen(name) != 7 || appearance_parse(name) < 0)
			continue;
		if (tagcolored[--i])
			drw_clr_free(drw, &tagcolor[i]);
		drw_clr_create(drw, &tagcolor[i], name);
		tagcolored[i] = 1;
	}
	fclose(f);
}

/* The fonts of config.h in the size that is wanted, and the height that follows from it. Returns
 * whether the bar has another height now. */
int
sizebar(void)
{
	static int used;        /* size of the text that was loaded, 0 for the one of config.h */
	static char names[LENGTH(fonts)][128];
	const char *wanted[LENGTH(fonts)], *size;
	const int old = bh;
	Fnt *before = drw->fonts;
	int i;

	if (textwish != used) {
		for (i = 0; i < LENGTH(fonts); i++) {
			wanted[i] = fonts[i];
			if (textwish && (size = strstr(fonts[i], ":size="))) {
				snprintf(names[i], sizeof(names[i]), "%.*s:size=%d%s", (int)(size - fonts[i]),
				         fonts[i], textwish, size + 6 + strspn(size + 6, "0123456789."));
				wanted[i] = names[i];
			}
		}
		if (drw_fontset_create(drw, wanted, LENGTH(wanted)))
			drw_fontset_free(before);
		else
			drw->fonts = before;
		used = textwish;
	}
	lrpad = drw->fonts->h;
	bh = MAX(barwish ? barwish : (int)drw->fonts->h + barpadding, MAX((int)drw->fonts->h, symbolsize + 2) + 2);
	return bh != old;
}

/* Puts the bars where they are wanted now, in the size that is wanted. */
void
placebars(void)
{
	Monitor *m;
	int moved = 0;
	const int sized = sizebar(), icons = resizesystray();

	if (sized)
		drw_resize(drw, sw, bh);
	for (m = mons; m; m = m->next) {
		if (m->topbar == topbar && !sized)
			continue;
		m->topbar = topbar;
		updatebarpos(m);
		resizebarwin(m);
		moved = 1;
	}
	if (moved || icons)
		updatesystray();
	if (moved)
		arrange(NULL);
}

/* Lays out the windows as it is wanted now. What was changed by hand with Alt+h, Alt+l or Alt+m
 * stays until the same thing is changed in the settings. */
void
placewindows(void)
{
	unsigned int taken;
	struct TagView *v;
	Monitor *m;
	Client *c;
	int i;

	if (mainwish == usedmain && firstlayout == usedlayout && gappx == usedgap)
		return;
	for (m = mons; m; m = m->next) {
		putviewaway(m);
		for (taken = 0, c = m->clients; c; c = c->next)
			taken |= c->tags;
		for (i = 0, v = m->views->of; i <= LENGTH(tags); i++, v++) {
			if (mainwish != usedmain)
				v->mfact = mainwish;
			if (firstlayout != usedlayout && !(i ? taken & 1 << (i - 1) : taken)) {
				v->lt[v->sellt] = firstlayout;
				v->lt[!v->sellt] = &layouts[firstlayout == &layouts[0]];
			}
		}
		takeview(m);
	}
	usedmain = mainwish;
	usedlayout = firstlayout;
	usedgap = gappx;
	arrange(NULL);
}

/* The colours for number i, in the scheme that it would have otherwise. */
static Clr *
tagscheme(int i, int which)
{
	static Clr own[3];

	if (!tagcolored[i])
		return scheme[which];
	memcpy(own, scheme[which], sizeof(own));
	own[ColFg] = own[ColBorder] = tagcolor[i];
	return own;
}
