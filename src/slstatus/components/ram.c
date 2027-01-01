/* See LICENSE file for copyright and license details. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../slstatus.h"
#include "../util.h"

/* Reads the value of one line of /proc/meminfo; the file is rewound. */
static int
meminfo(FILE *fp, const char *key, uintmax_t *value)
{
	char line[256];
	int n = -1;

	while (fgets(line, sizeof(line), fp))
		if (!strncmp(line, key, strlen(key))) {
			n = sscanf(line + strlen(key), "%ju kB", value);
			break;
		}
	rewind(fp);

	return (n == 1) ? 1 : -1;
}

/* The formula of htop: shared memory counts as used, reclaimable slab does not. */
const char *
ram_perc(const char *unused)
{
	uintmax_t total, free, buffers, cached, shmem, reclaimable;
	int percent;
	FILE *fp;

	if (!(fp = fopen("/proc/meminfo", "r")))
		return NULL;

	if (meminfo(fp, "MemTotal:", &total) != 1 ||
	    meminfo(fp, "MemFree:", &free) != 1 ||
	    meminfo(fp, "Buffers:", &buffers) != 1 ||
	    meminfo(fp, "Cached:", &cached) != 1 ||
	    meminfo(fp, "Shmem:", &shmem) != 1 ||
	    meminfo(fp, "SReclaimable:", &reclaimable) != 1) {
		fclose(fp);
		return NULL;
	}
	fclose(fp);

	if (total == 0)
		return NULL;

	percent = 100 * (total + shmem - free - buffers - cached - reclaimable) / total;
	return bprintf("%d", percent);
}
