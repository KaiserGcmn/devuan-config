/* Every workspace has a layout of its own, and with it the share of the master area and the
 * number of windows there (2026-12-31). dwm.c includes this file.
 *
 * The fields of Monitor hold what the workspace on the screen uses, so all other code goes on
 * as before. changeview() puts them away when another one is shown and takes out its own.
 * When more workspaces are added to one (Alt+Ctrl+number), that one decides. All of them at
 * once (Alt+0) are a view of its own, number 0.
 */

struct TagView {
	const Layout *lt[2];
	unsigned int sellt;
	int nmaster;
	float mfact;
};

struct TagViews {
	int now;        /* the one whose values are in Monitor: 0, or the number of the workspace */
	struct TagView of[LENGTH(tags) + 1];
};

static int
viewnumber(const Monitor *m)
{
	unsigned int shown = m->tagset[m->seltags] & TAGMASK;
	int i = m->views->now;

	if (shown == TAGMASK)
		return 0;
	if (!i || !(shown & 1 << (i - 1)))
		for (i = 1; i < LENGTH(tags) && !(shown & 1 << (i - 1)); i++);
	return i;
}

static void
putviewaway(Monitor *m)
{
	struct TagView *v = &m->views->of[m->views->now];

	v->lt[0] = m->lt[0];
	v->lt[1] = m->lt[1];
	v->sellt = m->sellt;
	v->nmaster = m->nmaster;
	v->mfact = m->mfact;
}

/* A new monitor: every workspace starts with the values of config.h, or those of the settings (tagcolors.h). */
void
makeviews(Monitor *m)
{
	m->views = ecalloc(1, sizeof(struct TagViews));
	for (m->views->now = LENGTH(tags); m->views->now >= 0; m->views->now--)
		putviewaway(m);
	m->views->now = 0;
	m->views->now = viewnumber(m);
}

/* The fields of m get the values of the workspace that it shows. */
static void
takeview(Monitor *m)
{
	const struct TagView *v = &m->views->of[m->views->now];

	m->lt[0] = v->lt[0];
	m->lt[1] = v->lt[1];
	m->sellt = v->sellt;
	m->nmaster = v->nmaster;
	m->mfact = v->mfact;
	strncpy(m->ltsymbol, m->lt[m->sellt]->symbol, sizeof m->ltsymbol); /* it may have no window */
}

/* Called when m shows other workspaces than before. */
void
changeview(Monitor *m)
{
	int next = viewnumber(m);

	if (next == m->views->now)
		return;
	putviewaway(m);
	m->views->now = next;
	takeview(m);
}
