/* See LICENSE file for copyright and license details. */
#include <time.h>

#include "../slstatus.h"
#include "../util.h"

/* How long the computer has been on: "3h 05m", from a day on "2d 03h". */
const char *
uptime(const char *unused)
{
	struct timespec on;
	long minutes;

	if (clock_gettime(CLOCK_BOOTTIME, &on) < 0) {
		warn("clock_gettime:");
		return NULL;
	}

	minutes = on.tv_sec / 60;
	if (minutes < 24 * 60)
		return bprintf("%ldh %02ldm", minutes / 60, minutes % 60);
	return bprintf("%ldd %02ldh", minutes / (24 * 60), minutes / 60 % 24);
}
