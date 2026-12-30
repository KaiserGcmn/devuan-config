/* Keeps what dwm knows about the windows on the X server, so that a dwm that starts after
 * a crash (dwm-session starts it) puts everything back: tags, order, floating windows and
 * what each monitor shows. dwm.c includes this file.
 *
 * The _DWM_RECOVER property is only there while dwm manages a window or the screen. After a
 * normal end there is none, and the next dwm starts fresh. _DWM_RECOVER_VIEWS of the root
 * window holds the layouts of all workspaces (pertag.h).
 */

#define SAVEDVIEW 5     /* numbers per monitor */
#define SAVEDTAGS (5 * (LENGTH(tags) + 1))

/* Reads n numbers of the property prop of w; 0 if it is not there or too short. */
static int
getsaved(Window w, Atom prop, long *v, unsigned long n)
{
	Atom type;
	int format, ok;
	unsigned long count, rest;
	unsigned char *p = NULL;

	if (XGetWindowProperty(dpy, w, prop, 0L, n, False, XA_CARDINAL, &type,
	    &format, &count, &rest, &p) != Success)
		return 0;
	if ((ok = p && format == 32 && count == n))
		memcpy(v, p, n * sizeof(long));
	if (p)
		XFree(p);
	return ok;
}

static void
saveviews(void)
{
	static long last[SAVEDTAGS * 8];
	long v[LENGTH(last)] = {0};
	struct TagView *t;
	Monitor *m;
	int i, n;

	for (m = mons, i = 0; m && i < LENGTH(v); m = m->next) {
		putviewaway(m);
		for (n = 0, t = m->views->of; n <= LENGTH(tags); n++, t++) {
			v[i++] = t->lt[0] - layouts;
			v[i++] = t->lt[1] - layouts;
			v[i++] = t->sellt;
			v[i++] = t->nmaster;
			v[i++] = t->mfact * 10000 + 0.5;
		}
	}
	if (memcmp(v, last, sizeof(v))) {
		memcpy(last, v, sizeof(v));
		XChangeProperty(dpy, root, viewsatom, XA_CARDINAL, 32, PropModeReplace,
			(unsigned char *)v, LENGTH(v));
	}
}

/* Before the other values are restored: m shows the workspace that dwm starts with. */
static void
restoretagviews(void)
{
	long v[SAVEDTAGS * 8], *p;
	struct TagView *t;
	Monitor *m;
	int i, n;

	if (!getsaved(root, viewsatom, v, LENGTH(v)))
		return;
	for (m = mons, i = 0; m && i < LENGTH(v); m = m->next)
		for (n = 0, t = m->views->of; n <= LENGTH(tags); n++, t++, i += 5) {
			p = v + i;
			if (p[0] < 0 || p[0] >= LENGTH(layouts) || p[1] < 0 || p[1] >= LENGTH(layouts)
			|| (p[2] != 0 && p[2] != 1) || p[3] < 0 || p[4] < 500 || p[4] > 9500)
				continue;
			*t = (struct TagView){ { &layouts[p[0]], &layouts[p[1]] }, p[2], p[3], p[4] / 10000.0 };
		}
}

/* Called by arrange(), so after every change; writes only what is different. */
void
savestate(void)
{
	static long last[SAVEDVIEW * 8];
	long v[LENGTH(last)] = {0};
	Client *c;
	Monitor *m;
	int i, n;

	for (m = mons, i = 0; m && i < LENGTH(v); m = m->next) {
		v[i++] = m->tagset[m->seltags];
		v[i++] = m->lt[m->sellt] - layouts;
		v[i++] = m->nmaster;
		v[i++] = m->mfact * 10000 + 0.5;
		v[i++] = m->showbar;
		/* counted from the end: a new window changes no other number */
		for (n = 0, c = m->clients; c; c = c->next)
			n++;
		for (c = m->clients; c; c = c->next) {
			long w[] = { c->tags, m->num, c->isfullscreen ? c->oldstate : c->isfloating,
			             c->x, c->y, n-- };

			if (!memcmp(w, c->saved, sizeof(w)))
				continue;
			memcpy(c->saved, w, sizeof(w));
			XChangeProperty(dpy, c->win, recoveratom, XA_CARDINAL, 32, PropModeReplace,
				(unsigned char *)w, LENGTH(w));
		}
	}
	saveviews();
	if (memcmp(v, last, sizeof(v))) {
		memcpy(last, v, sizeof(v));
		XChangeProperty(dpy, root, recoveratom, XA_CARDINAL, 32, PropModeReplace,
			(unsigned char *)v, LENGTH(v));
	}
}

/* What the monitors showed. Before scan(), because a new window uses it. Returns 0 if
 * there is nothing to restore: this is the first dwm of the session. */
int
restoreviews(void)
{
	long v[SAVEDVIEW * 8];
	Monitor *m;
	int i;

	recoveratom = XInternAtom(dpy, "_DWM_RECOVER", False);
	viewsatom = XInternAtom(dpy, "_DWM_RECOVER_VIEWS", False);
	if (!getsaved(root, recoveratom, v, LENGTH(v)))
		return 0;
	restoretagviews();
	for (m = mons, i = 0; m && i < LENGTH(v); m = m->next, i += SAVEDVIEW) {
		if (!(v[i] & TAGMASK) || v[i + 1] < 0 || v[i + 1] >= LENGTH(layouts))
			continue;
		m->tagset[m->seltags] = v[i] & TAGMASK;
		m->views->now = viewnumber(m);
		m->lt[0] = m->views->of[m->views->now].lt[0];
		m->lt[1] = m->views->of[m->views->now].lt[1];
		m->sellt = m->views->of[m->views->now].sellt;
		m->lt[m->sellt] = &layouts[v[i + 1]];
		strncpy(m->ltsymbol, m->lt[m->sellt]->symbol, sizeof m->ltsymbol);
		m->nmaster = MAX(v[i + 2], 0);
		if (v[i + 3] >= 500 && v[i + 3] <= 9500)
			m->mfact = v[i + 3] / 10000.0;
		if (m->showbar != !!v[i + 4]) {
			m->showbar = !m->showbar;
			updatebarpos(m);
			resizebarwin(m);
		}
	}
	return 1;
}

/* Called by manage() after the rules. */
void
restorewindow(Client *c)
{
	long v[LENGTH(c->saved)];
	Monitor *m;

	if (!getsaved(c->win, recoveratom, v, LENGTH(v)) || !(v[0] & TAGMASK))
		return;
	for (m = mons; m && m->num != v[1]; m = m->next);
	if (m)
		c->mon = m;
	c->tags = v[0] & TAGMASK;
	c->isfloating = !!v[2];
	if (c->isfloating && c->x + c->w <= 0) { /* hidden windows stand outside the screen */
		c->x = c->oldx = v[3];
		c->y = c->oldy = v[4];
	}
	c->place = v[5];
}

/* After scan(), which finds the windows in the order they lie on each other. */
void
restoreorder(void)
{
	Client *c, *next, **cc, *sorted;
	Monitor *m;

	for (m = mons; m; m = m->next) {
		for (sorted = NULL, c = m->clients; c; c = next) {
			next = c->next;
			for (cc = &sorted; *cc && (*cc)->place >= c->place; cc = &(*cc)->next);
			c->next = *cc;
			*cc = c;
		}
		m->clients = sorted;
	}
	arrange(NULL);
}
