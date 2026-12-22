/* See LICENSE file for copyright and license details. */
#include <stdlib.h>
#include <unistd.h>

#include "../slstatus.h"
#include "../util.h"

/*
 * "DND|" while the do-not-disturb marker of dwm-dnd exists, else "". The marker
 * is $XDG_RUNTIME_DIR/dwm-dnd, or ~/.cache/dwm-dnd without XDG_RUNTIME_DIR.
 */
const char *
dnd_panel(const char *unused)
{
	const char *dir, *path;

	if ((dir = getenv("XDG_RUNTIME_DIR")) && *dir)
		path = bprintf("%s/dwm-dnd", dir);
	else if ((dir = getenv("HOME")) && *dir)
		path = bprintf("%s/.cache/dwm-dnd", dir);
	else
		return "";

	return (path && !access(path, F_OK)) ? "DND|" : "";
}
