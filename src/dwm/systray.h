/* System tray: a window at the right end of the selected monitor's bar that holds
 * the icons of other programs (system tray protocol and XEMBED). dwm.c includes
 * this file; its event handlers call the functions below.
 *
 * Since 2026-12-21 an icon that docks with PIN_FIRST (quick-tray: the quick settings
 * and notification buttons) goes into a second window, systray->pins, at the left
 * end of the bar before the tags. All other icons stay in the tray on the right.
 *
 * The tray is laid out only when an icon or the bar changes, never on a timer:
 * every layout wakes up all the programs that have an icon.
 *
 * An icon is a Client that is in systray->icons and in no client list. Its tags
 * field says whether it is shown, its pinned field which of the two windows holds it.
 *
 * Since 2026-12-30 the place of the pinned icons is kept free from the start of dwm and
 * while their program is started again, so that the tags do not jump when it docks. If
 * it does not come within pinwait seconds the place is given up.
 */

#define SYSTEM_TRAY_REQUEST_DOCK  0
#define XEMBED_EMBEDDED_NOTIFY    0
#define XEMBED_MAPPED             (1 << 0)
#define PIN_FIRST                 0x51534231  /* also in quick-settings */

static int pinroom;             /* the width that is kept, 0 for none */
static struct timespec pinend;  /* until then */

/* Width of the shown icons of one window with the spaces around them: pinned is 1 for
 * the window at the left end. 0 when it has none. */
static int
iconswidth(int pinned)
{
	int w = 0;
	Client *i;

	for (i = systray ? systray->icons : NULL; i; i = i->next)
		if (i->tags && i->pinned == pinned)
			w += i->w + systrayspacing;
	return w ? w + systrayspacing : 0;
}

/* Width the tray on the right takes from the bar; an empty tray is 1 pixel wide. */
int
getsystraywidth(void)
{
	int w = iconswidth(0);

	return systray && !w ? 1 : w;
}

/* Width the pinned icons take from the left end of the bar, or the one kept for them. */
int
getpinwidth(void)
{
	int w = iconswidth(1);

	return w ? w : pinroom;
}

static void
keeppinroom(int w)
{
	pinroom = pinwait > 0 ? w : 0;
	clock_gettime(CLOCK_MONOTONIC, &pinend);
	pinend.tv_sec += pinwait;
}

/* Called with every status text, once a second. */
void
checkpinroom(void)
{
	struct timespec now;

	if (!pinroom || !systray)
		return;
	clock_gettime(CLOCK_MONOTONIC, &now);
	if (now.tv_sec < pinend.tv_sec)
		return;
	pinroom = 0;
	updatesystray(); /* the bar is drawn right after this */
}

Client *
wintosystrayicon(Window w)
{
	Client *i;

	for (i = systray ? systray->icons : NULL; i && i->win != w; i = i->next);
	return i;
}

/* Puts the tray at the right end of the selected monitor's bar, the pinned icons at
 * its left end, and the icons of each window in a row. */
void
updatesystray(void)
{
	XWindowChanges wc;
	Client *i;
	int x[2] = { systrayspacing, systrayspacing }; /* next place: tray, pinned icons */

	if (!systray)
		return;
	systray->mon = selmon;
	systray->stale = 0;
	for (i = systray->icons; i; i = i->next) {
		i->mon = selmon;
		if (!i->tags)
			continue;
		i->x = x[i->pinned];
		XMoveResizeWindow(dpy, i->win, i->x, (bh - i->h) / 2, i->w, i->h);
		XMapWindow(dpy, i->win);
		x[i->pinned] += i->w + systrayspacing;
	}
	wc.height = bh;
	wc.y = selmon->by;
	wc.sibling = selmon->barwin;
	wc.stack_mode = Above;
	wc.width = getsystraywidth();
	wc.x = selmon->wx + selmon->ww - wc.width;
	XConfigureWindow(dpy, systray->win, CWX|CWY|CWWidth|CWHeight|CWSibling|CWStackMode, &wc);
	if ((wc.width = getpinwidth())) {
		wc.x = selmon->wx;
		XConfigureWindow(dpy, systray->pins, CWX|CWY|CWWidth|CWHeight|CWSibling|CWStackMode, &wc);
		XMapWindow(dpy, systray->pins);
	} else
		XUnmapWindow(dpy, systray->pins);
	XSync(dpy, False);
}

/* The width of the tray or of the pinned icons may have changed: the bar's ends move
 * with them. */
void
systraychanged(void)
{
	drawbar(selmon);
	updatesystray();
}

/* Height of an icon: that of the bar for the two buttons, which draw themselves for it. The pictures
 * of other programs fill their window, so theirs follows the symbols (28 pixels for the usual 16). */
static int
iconheight(const Client *i)
{
	return i->pinned ? bh : MIN(bh, symbolsize + 12);
}

/* Size of an icon whose program asks for w x h: as high as it may be, same shape. */
void
resizesystrayicon(Client *i, int w, int h)
{
	const int high = iconheight(i);

	i->h = high;
	i->w = w == h ? high : h == high ? w : (int)((float)high * ((float)w / (float)h));
	applysizehints(i, &i->x, &i->y, &i->w, &i->h, 0);
	/* the size hints may not make it higher */
	if (i->h > high) {
		i->w = i->w == i->h ? high : (int)((float)high * ((float)i->w / (float)i->h));
		i->h = high;
	}
}

/* The bar or the symbols may have another size now. Returns whether an icon has. */
int
resizesystray(void)
{
	Client *i;
	int changed = 0;

	if (!systray)
		return 0;
	for (i = systray->icons; i; i = i->next)
		if (i->h != iconheight(i)) {
			resizesystrayicon(i, i->w, i->h);
			changed = 1;
		}
	if (pinroom)
		keeppinroom(2 * bh + 3 * systrayspacing);
	return changed;
}

void
removesystrayicon(Client *i)
{
	Client **ii;

	if (i->pinned && i->tags)
		keeppinroom(iconswidth(1));
	for (ii = &systray->icons; *ii && *ii != i; ii = &(*ii)->next);
	*ii = i->next;
	free(i);
}

/* A program asks for a place in the tray. The window that pins itself goes to the left
 * end of the bar, the others into the tray on the right in the order they come. */
void
addsystrayicon(Window w, long pin)
{
	Client *i, **ii;
	XWindowAttributes wa;
	XSetWindowAttributes swa;

	if (!w)
		return;
	/* When dwm starts again the icons lie on the root window and were taken for windows. This
	 * takes away the grab of the mouse buttons too, and has to come before the events are selected. */
	if ((i = wintoclient(w)))
		unmanage(i, 0);
	/* select first: if the window is there afterwards, its end will be noticed */
	XSelectInput(dpy, w, StructureNotifyMask|PropertyChangeMask|ResizeRedirectMask);
	if (!XGetWindowAttributes(dpy, w, &wa))
		return;
	if ((i = wintosystrayicon(w))) /* it asks again: it gets a new place */
		removesystrayicon(i);
	i = ecalloc(1, sizeof(Client));
	i->win = w;
	i->mon = selmon;
	i->isfloating = 1; /* applysizehints: use the size hints */
	i->tags = 1;
	if ((i->pinned = pin == PIN_FIRST))
		pinroom = 0;
	for (ii = &systray->icons; *ii && !i->pinned; ii = &(*ii)->next);
	i->next = *ii;
	*ii = i;
	updatesizehints(i);
	resizesystrayicon(i, wa.width, wa.height);
	/* if dwm ends, the X server gives the window back to the root window */
	XAddToSaveSet(dpy, w);
	XReparentWindow(dpy, w, i->pinned ? systray->pins : systray->win, 0, 0);
	swa.background_pixel = scheme[SchemeNorm][ColBg].pixel;
	XChangeWindowAttributes(dpy, w, CWBackPixel, &swa);
	sendevent(w, xatom[Xembed], NoEventMask, CurrentTime, XEMBED_EMBEDDED_NOTIFY,
	          0, i->pinned ? systray->pins : systray->win, 0);
	systraychanged();
	setclientstate(i, NormalState);
}

/* New colours: the tray windows and the icons have the bar's background. The
 * icons are asked to draw again. */
void
systraycolors(void)
{
	Client *i;

	if (!systray)
		return;
	XSetWindowBackground(dpy, systray->win, scheme[SchemeNorm][ColBg].pixel);
	XClearWindow(dpy, systray->win);
	XSetWindowBackground(dpy, systray->pins, scheme[SchemeNorm][ColBg].pixel);
	XClearWindow(dpy, systray->pins);
	for (i = systray->icons; i; i = i->next) {
		XSetWindowBackground(dpy, i->win, scheme[SchemeNorm][ColBg].pixel);
		XClearArea(dpy, i->win, 0, 0, 0, 0, True);
	}
}

/* Messages to the tray window. */
void
systraymessage(XClientMessageEvent *ev)
{
	if (ev->message_type == netatom[NetSystemTrayOP]
	&& ev->data.l[1] == SYSTEM_TRAY_REQUEST_DOCK)
		addsystrayicon(ev->data.l[2], ev->data.l[3]);
}

/* Programs show and hide their icon with the flag in _XEMBED_INFO. */
void
updatesystrayiconstate(Client *i)
{
	int format, shown = 1;
	unsigned long n, extra;
	unsigned char *p = NULL;
	Atom real;

	if (XGetWindowProperty(dpy, i->win, xatom[XembedInfo], 0L, 2L, False,
	    xatom[XembedInfo], &real, &format, &n, &extra, &p) == Success && p) {
		if (n == 2 && format == 32)
			shown = ((long *)p)[1] & XEMBED_MAPPED;
		XFree(p);
	}
	if (shown == (int)i->tags)
		return;
	i->tags = shown;
	if (!shown)
		XUnmapWindow(dpy, i->win);
	setclientstate(i, shown ? NormalState : WithdrawnState);
	systraychanged();
}

void
resizerequest(XEvent *e)
{
	XResizeRequestEvent *ev = &e->xresizerequest;
	Client *i;
	int w, h;

	if ((i = wintosystrayicon(ev->window))) {
		w = i->w;
		h = i->h;
		resizesystrayicon(i, ev->width, ev->height);
		systraychanged();
		/* It waits for an answer, and GTK draws nothing until then. The X server tells it
		 * only when the window has changed. */
		if (i->w == w && i->h == h)
			configure(i);
	}
}

/* Makes dwm the tray of this screen and tells the programs that wait for one. */
void
setupsystray(void)
{
	XSetWindowAttributes wa = {
		.override_redirect = True,
		.background_pixel = scheme[SchemeNorm][ColBg].pixel
	};

	systray = ecalloc(1, sizeof(Systray));
	systray->win = XCreateWindow(dpy, root, selmon->wx + selmon->ww - 1, selmon->by, 1, bh,
	                             0, DefaultDepth(dpy, screen), CopyFromParent,
	                             DefaultVisual(dpy, screen), CWOverrideRedirect|CWBackPixel, &wa);
	XChangeProperty(dpy, systray->win, netatom[NetSystemTrayOrientation], XA_CARDINAL, 32,
	                PropModeReplace, (unsigned char *)&netatom[NetSystemTrayOrientationHorz], 1);
	XSetSelectionOwner(dpy, netatom[NetSystemTray], systray->win, CurrentTime);
	if (XGetSelectionOwner(dpy, netatom[NetSystemTray]) != systray->win) {
		fprintf(stderr, "dwm: unable to obtain the system tray\n");
		XDestroyWindow(dpy, systray->win);
		free(systray);
		systray = NULL;
		return;
	}
	systray->pins = XCreateWindow(dpy, root, selmon->wx, selmon->by, 1, bh,
	                              0, DefaultDepth(dpy, screen), CopyFromParent,
	                              DefaultVisual(dpy, screen), CWOverrideRedirect|CWBackPixel, &wa);
	XMapWindow(dpy, systray->win);
	keeppinroom(2 * bh + 3 * systrayspacing); /* the two buttons of quick-tray */
	updatesystray();
	sendevent(root, xatom[Manager], StructureNotifyMask, CurrentTime,
	          netatom[NetSystemTray], systray->win, 0, 0);
}

/* The tray windows are not destroyed here: that would destroy the icon windows in them,
 * and their programs would end with X errors at every logout. The X server hands
 * them back when the connection closes (save-set) and then removes the tray. */
void
cleanupsystray(void)
{
	if (!systray)
		return;
	XUnmapWindow(dpy, systray->win);
	XUnmapWindow(dpy, systray->pins);
	while (systray->icons)
		removesystrayicon(systray->icons);
	free(systray);
	systray = NULL;
}
