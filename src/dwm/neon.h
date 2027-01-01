/* Light around the numbers of the workspaces, as around a neon tube (2027-01-02). It is switched on
 * on the Bar page of the settings window: "bar neon shown" or "bar neon all" in the file of
 * tagcolors.h. The two buttons at the left end do the same in bar_panels/signs.py, neon().
 * dwm.c includes this file before drawbar().
 *
 * The light is a blurred picture of the number and of its mark. It is made once for a size of the
 * bar and then only painted, in the colour that the number has.
 */
#include <cairo/cairo-ft.h>

enum { LightText, LightLine, LightMark, LightLast }; /* the number, the line of the shown one, the mark of one with windows */

static cairo_surface_t *lights[LENGTH(tags)][LightLast];
static const int lightedge = 8;         /* so far it goes beyond the place of the number */

/* The light close to the line and further away: how far in pixels, and how strong. The line itself only gets
 * brighter in its own colour; with all of the light on it every colour would turn white. */
static const struct { double far, strong; } lightparts[] = { { 1.0, 0.6 }, { 2.6, 1.35 } };
static const double linelight = 0.3;

/* Gauss' curve over n numbers that are step apart. */
static void
blurline(float *to, const float *from, int n, int step, double far)
{
	float part[32], sum = 0, all;
	const int reach = MIN((int)ceil(2.5 * far), (int)LENGTH(part) - 1);
	int i, k;

	for (k = 0; k <= reach; k++)
		sum += (part[k] = exp(-k * k / (2 * far * far))) * (k ? 2 : 1);
	for (i = 0; i < n; i++) {
		all = from[i * step] * part[0];
		for (k = 1; k <= reach; k++)
			all += part[k] * ((i >= k ? from[(i - k) * step] : 0) + (i + k < n ? from[(i + k) * step] : 0));
		to[i * step] = all / sum;
	}
}

/* Turns a picture of something into the light around it. */
static void
shine(cairo_surface_t *s)
{
	const int w = cairo_image_surface_get_width(s), h = cairo_image_surface_get_height(s);
	const int line = cairo_image_surface_get_stride(s);
	float *from, *half, *to, *all;
	unsigned char *data;
	int i, x, y;

	cairo_surface_flush(s);
	if (!(data = cairo_image_surface_get_data(s)))
		return;
	from = ecalloc(4 * (size_t)w * h, sizeof(float));
	half = from + w * h;
	to = half + w * h;
	all = to + w * h;
	for (y = 0; y < h; y++)
		for (x = 0; x < w; x++)
			from[y * w + x] = data[y * line + x];
	for (i = 0; i < (int)LENGTH(lightparts); i++) {
		const double far = lightparts[i].far * drw->fonts->h / 22; /* the usual height */

		for (y = 0; y < h; y++)
			blurline(half + y * w, from + y * w, w, 1, far);
		for (x = 0; x < w; x++)
			blurline(to + x, half + x, h, w, far);
		for (x = 0; x < w * h; x++)
			all[x] += lightparts[i].strong * to[x];
	}
	for (y = 0; y < h; y++)
		for (x = 0; x < w; x++) {
			const float own = from[y * w + x];

			data[y * line + x] = MIN(255, (int)(all[y * w + x] * (1 - own / 255) + linelight * own + 0.5));
		}
	cairo_surface_mark_dirty(s);
	free(from);
}

/* Where the line or the mark of a number stands that is w wide. */
static XRectangle
markplace(int what, int w, int top)
{
	const int mark = MAX(2, (int)drw->fonts->h / 11);
	XRectangle r = { 4, top ? bh - mark : 0, w - 8, mark }; /* towards the windows */

	if (what == LightMark) {
		r.x = (w - 3 * mark) / 2;
		r.y = top ? 3 : bh - 3 - mark;
		r.width = 3 * mark;
	}
	return r;
}

/* It is kept by the X server, so that it is not sent again with every drawing. */
static cairo_surface_t *
makelight(cairo_surface_t *bar, int i, int what, int w, int top)
{
	cairo_surface_t *s = cairo_image_surface_create(CAIRO_FORMAT_A8, w + 2 * lightedge, bh), *kept;
	cairo_t *cr = cairo_create(s);
	cairo_font_face_t *face;
	double size = 16;
	XRectangle r;

	cairo_translate(cr, lightedge, 0);
	if (what == LightText) {
		face = cairo_ft_font_face_create_for_pattern(drw->fonts->xfont->pattern);
		FcPatternGetDouble(drw->fonts->xfont->pattern, FC_PIXEL_SIZE, 0, &size);
		cairo_set_font_face(cr, face);
		cairo_font_face_destroy(face);
		cairo_set_font_size(cr, size);
		cairo_move_to(cr, lrpad / 2, (bh - (int)drw->fonts->h) / 2 + drw->fonts->xfont->ascent);
		cairo_show_text(cr, tags[i]);
	} else {
		r = markplace(what, w, top);
		cairo_rectangle(cr, r.x, r.y, r.width, r.height);
		cairo_fill(cr);
	}
	cairo_destroy(cr);
	shine(s);
	kept = cairo_surface_create_similar(bar, CAIRO_CONTENT_ALPHA, w + 2 * lightedge, bh);
	cr = cairo_create(kept);
	cairo_set_source_surface(cr, s, 0, 0);
	cairo_paint(cr);
	cairo_destroy(cr);
	cairo_surface_destroy(s);
	return kept;
}

static void
droplights(void)
{
	int i, what;

	for (i = 0; i < (int)LENGTH(tags); i++)
		for (what = 0; what < LightLast; what++)
			if (lights[i][what]) {
				cairo_surface_destroy(lights[i][what]);
				lights[i][what] = NULL;
			}
}

/* The light of number i, whose place begins at x. */
static void
paintlight(cairo_t *cr, int i, int what, int x, int w, int top, const Clr *color)
{
	static int height, text, side;  /* of the bar that the lights were made for */

	if (height != bh || text != textwish || side != top) {
		droplights();
		height = bh;
		text = textwish;
		side = top;
	}
	if (!lights[i][what])
		lights[i][what] = makelight(cairo_get_target(cr), i, what, w, top);
	ink(cr, color);
	cairo_mask_surface(cr, lights[i][what], x - lightedge, 0);
}

/* All numbers of a bar are drawn: add the light. Those that call for attention have a filled ground
 * and no light. */
static void
drawlights(const Monitor *m, unsigned int occ, unsigned int urg)
{
	cairo_surface_t *surface;
	cairo_t *cr;
	int i, w, x = 0;

	if (!tagneon)
		return;
	surface = cairo_xlib_surface_create(dpy, drw->drawable, DefaultVisual(dpy, screen), drw->w, drw->h);
	cr = cairo_create(surface);
	cairo_surface_destroy(surface); /* cr keeps it */
	cairo_set_operator(cr, CAIRO_OPERATOR_ADD);
	for (i = 0; i < (int)LENGTH(tags); i++, x += w) {
		const int shown = m->tagset[m->seltags] >> i & 1;
		const Clr *own = tagscheme(i, shown ? SchemeTagSel : SchemeNorm);

		w = TEXTW(tags[i]);
		if (urg >> i & 1 || (tagneon == NeonShown && !shown))
			continue;
		paintlight(cr, i, LightText, x, w, m->topbar, &own[ColFg]);
		if (shown)
			paintlight(cr, i, LightLine, x, w, m->topbar, &own[ColBorder]);
		else if (occ >> i & 1)
			paintlight(cr, i, LightMark, x, w, m->topbar, &own[ColFg]);
	}
	penup(cr);
}
