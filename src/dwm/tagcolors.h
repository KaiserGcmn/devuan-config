/* What is chosen on the Bar page of the settings window: colours of their own for the numbers of the
 * workspaces (2026-12-31) and the place of the bar (2027-01-01). dwm.c includes this file.
 *
 *   3 #dba94f     number 3, in $XDG_CONFIG_HOME/dwm-tags.conf, else below ~/.config
 *   bar top       the bar is at the upper edge of the screen
 *
 * The number, the mark below it while it has windows, and the line above the one that is shown
 * have the colour. Any other line is ignored; without the file all are as the rest of the bar.
 * It is read again together with the other colours (_APPEARANCE_CHANGED).
 */

static Clr tagcolor[LENGTH(tags)];
static int tagcolored[LENGTH(tags)];

void
tagcolorsload(void)
{
	const char *config = getenv("XDG_CONFIG_HOME"), *home = getenv("HOME");
	char path[4096], line[64], name[8];
	FILE *f;
	int i, n;
	static int usual = -1;

	if (usual < 0)
		usual = topbar;
	topbar = usual;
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

/* Puts the bars where they are wanted now. */
void
placebars(void)
{
	Monitor *m;
	int moved = 0;

	for (m = mons; m; m = m->next) {
		if (m->topbar == topbar)
			continue;
		m->topbar = topbar;
		updatebarpos(m);
		resizebarwin(m);
		moved = 1;
	}
	if (moved) {
		updatesystray();
		arrange(NULL);
	}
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
