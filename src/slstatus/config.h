/* See LICENSE file for copyright and license details. */

/* interval between updates (in ms) */
const unsigned int interval = 1000;

/* text to show if no value can be retrieved */
static const char unknown_str[] = "--";

/* maximum output string length */
#define MAXLEN 2048

/*
 * The panels of the bar. dwm splits the text at "|" and reads each panel by its
 * first word (statusbar() in ../dwm/panels.h): keep both sides in step.
 * The components are described in the README of slstatus; dnd_panel and
 * battery_panel are local ones, which write their "|" themselves: they can be empty.
 */
static const struct arg args[] = {
	/* function       format        argument */
	{ dnd_panel,      "%s",         NULL },
	{ cpu_perc,       "CPU %3s%%|", NULL },
	{ ram_perc,       "RAM %3s%%|", NULL },
	{ battery_panel,  "%s",         NULL },
	{ datetime,       "DATE %s|",   "%d.%m.%Y" },
	{ datetime,       "TIME %s",    "%H:%M:%S" },
};
