/* Keeps what dwm knows about the windows on the X server, so that a dwm that starts after
 * a crash (dwm-session starts it) puts everything back: tags, order, floating windows and
 * what each monitor shows. dwm.c includes this file.
 *
 * The _DWM_RECOVER property is only there while dwm manages a window or the screen. After a
 * normal end there is none, and the next dwm starts fresh. _DWM_RECOVER_VIEWS of the root
 * window holds the layouts of all workspaces (pertag.h) and _DWM_RECOVER_NOW which of them is
 * used while several are shown. _DWM_RECOVER_FOCUS holds the number of the selected monitor
 * and then the windows, the one with the focus first: so the same one has it again and is in
 * front in MONO. _DWM_RECOVER_BACK of a window in full screen is the place it goes back to.
 *
 * dwm-restart uses this too, to put a newer dwm in the place of the running one. So a dwm has to
 * understand what the one before it wrote: add a property for something new, do not change one.
 */

#define SAVEDVIEW 5     /* numbers per monitor */
#define SAVEDTAGS (5 * (LENGTH(tags) + 1))
#define SAVEDFOCUS 256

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
	static long last[SAVEDTAGS * 8], lastnow[8] = { -1 };
	long v[LENGTH(last)] = {0}, now[LENGTH(lastnow)] = {0};
	struct TagView *t;
	Monitor *m;
	int i, n;

	for (m = mons, i = 0; m && i < LENGTH(now); m = m->next)
		now[i++] = m->views->now;
	if (memcmp(now, lastnow, sizeof(now))) {
		memcpy(lastnow, now, sizeof(now));
		XChangeProperty(dpy, root, nowatom, XA_CARDINAL, 32, PropModeReplace,
			(unsigned char *)now, LENGTH(now));
	}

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
	long v[SAVEDTAGS * 8], now[8], *p;
	struct TagView *t;
	Monitor *m;
	int i, n;

	if (getsaved(root, nowatom, now, LENGTH(now)))
		for (m = mons, i = 0; m && i < LENGTH(now); m = m->next, i++)
			if (now[i] >= 0 && now[i] <= LENGTH(tags))
				m->views->now = now[i];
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

/* Called by focus(). Of each monitor its last used window comes first. */
void
savefocus(void)
{
	static long last[SAVEDFOCUS];
	static int count = -1;
	long w[SAVEDFOCUS];
	Monitor *m;
	Client *c;
	int n = 0;

	if (!focusatom) /* dwm has just started and did not read it yet */
		return;
	w[n++] = selmon->num;
	for (m = mons; m; m = m->next)
		for (c = m->stack; c && n < SAVEDFOCUS; c = c->snext)
			w[n++] = c->win;
	if (n == count && !memcmp(w, last, n * sizeof(long)))
		return;
	memcpy(last, w, n * sizeof(long));
	count = n;
	XChangeProperty(dpy, root, focusatom, XA_CARDINAL, 32, PropModeReplace, (unsigned char *)w, n);
}

/* After the windows are there again: they were last used in this order. */
static void
restorefocus(void)
{
	Atom type;
	int format;
	unsigned long count = 0, rest;
	unsigned char *p = NULL;
	Client *c;
	Monitor *m;

	focusatom = XInternAtom(dpy, "_DWM_RECOVER_FOCUS", False);
	if (XGetWindowProperty(dpy, root, focusatom, 0L, SAVEDFOCUS, False, XA_CARDINAL, &type,
	    &format, &count, &rest, &p) == Success && p && format == 32 && count) {
		while (--count)
			if ((c = wintoclient(((Window *)p)[count]))) {
				detachstack(c);
				attachstack(c);
			}
		for (m = mons; m; m = m->next)
			if (m->num == ((long *)p)[0])
				selmon = m;
	}
	if (p)
		XFree(p);
}

/* Called when c goes to full screen: its place and size before that. */
void
saveback(Client *c)
{
	long v[] = { c->oldx, c->oldy, c->oldw, c->oldh };

	XChangeProperty(dpy, c->win, backatom, XA_CARDINAL, 32, PropModeReplace,
		(unsigned char *)v, LENGTH(v));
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
	nowatom = XInternAtom(dpy, "_DWM_RECOVER_NOW", False);
	backatom = XInternAtom(dpy, "_DWM_RECOVER_BACK", False);
	if (!getsaved(root, recoveratom, v, LENGTH(v)))
		return 0;
	restoretagviews();
	for (m = mons, i = 0; m && i < LENGTH(v); m = m->next, i += SAVEDVIEW) {
		if (!(v[i] & TAGMASK) || v[i + 1] < 0 || v[i + 1] >= LENGTH(layouts)) {
			m->views->now = viewnumber(m); /* a monitor that was not there before */
			continue;
		}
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
	long v[LENGTH(c->saved)], back[4];
	Monitor *m;

	if (!getsaved(c->win, recoveratom, v, LENGTH(v)) || !(v[0] & TAGMASK))
		return;
	for (m = mons; m && m->num != v[1]; m = m->next);
	if (m)
		c->mon = m;
	c->tags = v[0] & TAGMASK;
	c->isfloating = !!v[2];
	if (c->x + c->w <= 0) { /* hidden windows stand outside the screen */
		c->x = c->oldx = v[3];
		c->y = c->oldy = v[4];
	}
	c->place = v[5];
	/* manage() puts it in full screen again, and that keeps what stands here now */
	if (getsaved(c->win, backatom, back, LENGTH(back)) && back[2] > 0 && back[2] <= 2 * sw
	&& back[3] > 0 && back[3] <= 2 * sh && labs(back[0]) <= 2 * sw && labs(back[1]) <= 2 * sh) {
		c->x = c->oldx = back[0];
		c->y = c->oldy = back[1];
		c->w = c->oldw = back[2];
		c->h = c->oldh = back[3];
	}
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
	unfocus(selmon->sel, 0); /* the next line takes it away, and a click has to give it the focus again */
	restorefocus();
	focus(NULL);
	arrange(NULL);
	for (m = mons; m; m = m->next) {
		if (m != selmon) /* focus() has done it for that one */
			for (m->sel = m->stack; m->sel && !ISVISIBLE(m->sel); m->sel = m->sel->snext);
		restack(m); /* also takes away the Enter events, else the window under the pointer gets the focus */
	}
}
