/* System tray: a window at the right end of the selected monitor's bar that holds
 * the icons of other programs (system tray protocol and XEMBED). dwm.c includes
 * this file; its event handlers call the functions below.
 *
 * The tray is laid out only when an icon or the bar changes, never on a timer:
 * every layout wakes up all the programs that have an icon.
 *
 * An icon is a Client that is in systray->icons and in no client list. Its tags
 * field says whether it is shown.
 */

#define SYSTEM_TRAY_REQUEST_DOCK  0
#define XEMBED_EMBEDDED_NOTIFY    0
#define XEMBED_MAPPED             (1 << 0)
#define PIN_FIRST                 0x51534231  /* also in quick-settings */

/* Width the tray takes from the bar. */
int
getsystraywidth(void)
{
	int w = 0;
	Client *i;

	if (!systray)
		return 0;
	for (i = systray->icons; i; i = i->next)
		if (i->tags)
			w += i->w + systrayspacing;
	return w ? w + systrayspacing : 1;
}

Client *
wintosystrayicon(Window w)
{
	Client *i;

	for (i = systray ? systray->icons : NULL; i && i->win != w; i = i->next);
	return i;
}

/* Puts the tray at the end of the selected monitor's bar and the icons in a row. */
void
updatesystray(void)
{
	XWindowChanges wc;
	Client *i;
	int x = systrayspacing;

	if (!systray)
		return;
	systray->mon = selmon;
	systray->stale = 0;
	for (i = systray->icons; i; i = i->next) {
		i->mon = selmon;
		if (!i->tags)
			continue;
		i->x = x;
		XMoveResizeWindow(dpy, i->win, i->x, 0, i->w, i->h);
		XMapWindow(dpy, i->win);
		x += i->w + systrayspacing;
	}
	wc.width = getsystraywidth();
	wc.height = bh;
	wc.x = selmon->wx + selmon->ww - wc.width;
	wc.y = selmon->by;
	wc.sibling = selmon->barwin;
	wc.stack_mode = Above;
	XConfigureWindow(dpy, systray->win, CWX|CWY|CWWidth|CWHeight|CWSibling|CWStackMode, &wc);
	XSync(dpy, False);
}

/* The width of the tray may have changed: the bar's right end moves with it. */
void
systraychanged(void)
{
	drawbar(selmon);
	updatesystray();
}

/* Size of an icon whose program asks for w x h: as high as the bar, same shape. */
void
resizesystrayicon(Client *i, int w, int h)
{
	i->h = bh;
	i->w = w == h ? bh : h == bh ? w : (int)((float)bh * ((float)w / (float)h));
	applysizehints(i, &i->x, &i->y, &i->w, &i->h, 0);
	/* the size hints may not make it higher than the bar */
	if (i->h > bh) {
		i->w = i->w == i->h ? bh : (int)((float)bh * ((float)i->w / (float)i->h));
		i->h = bh;
	}
}

void
removesystrayicon(Client *i)
{
	Client **ii;

	for (ii = &systray->icons; *ii && *ii != i; ii = &(*ii)->next);
	*ii = i->next;
	free(i);
}

/* A program asks for a place in the tray. The window that pins itself goes first,
 * the others follow in the order they come. */
void
addsystrayicon(Window w, long pin)
{
	Client *i, **ii;
	XWindowAttributes wa;
	XSetWindowAttributes swa;

	if (!w)
		return;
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
	for (ii = &systray->icons; *ii && pin != PIN_FIRST; ii = &(*ii)->next);
	i->next = *ii;
	*ii = i;
	updatesizehints(i);
	resizesystrayicon(i, wa.width, wa.height);
	/* if dwm ends, the X server gives the window back to the root window */
	XAddToSaveSet(dpy, w);
	XReparentWindow(dpy, w, systray->win, 0, 0);
	swa.background_pixel = scheme[SchemeNorm][ColBg].pixel;
	XChangeWindowAttributes(dpy, w, CWBackPixel, &swa);
	sendevent(w, xatom[Xembed], NoEventMask, CurrentTime, XEMBED_EMBEDDED_NOTIFY,
	          0, systray->win, 0);
	systraychanged();
	setclientstate(i, NormalState);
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

	if ((i = wintosystrayicon(ev->window))) {
		resizesystrayicon(i, ev->width, ev->height);
		systraychanged();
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
	XMapWindow(dpy, systray->win);
	updatesystray();
	sendevent(root, xatom[Manager], StructureNotifyMask, CurrentTime,
	          netatom[NetSystemTray], systray->win, 0, 0);
}

/* The tray window is not destroyed here: that would destroy the icon windows in it,
 * and their programs would end with X errors at every logout. The X server hands
 * them back when the connection closes (save-set) and then removes the tray. */
void
cleanupsystray(void)
{
	if (!systray)
		return;
	XUnmapWindow(dpy, systray->win);
	while (systray->icons)
		removesystrayicon(systray->icons);
	free(systray);
	systray = NULL;
}
