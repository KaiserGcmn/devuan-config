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
 * dnd_panel and battery_panel write their "|" themselves: they can be empty.
 * The name is for the choices of the user (choice.c): a panel with one can be hidden, and the
 * date and the time can have another format. Without a choice it is there if shown is 1.
 */
static const struct arg args[] = {
	/* function       format        argument     name       shown */
	{ dnd_panel,      "%s",         NULL,        NULL,      1 },
	{ cpu_perc,       "CPU %3s%%|", NULL,        "cpu",     1 },
	{ ram_perc,       "RAM %3s%%|", NULL,        "ram",     1 },
	{ battery_panel,  "%s",         NULL,        "battery", 1 },
	{ uptime,         "UP %s|",     NULL,        "uptime",  0 },
	{ datetime,       "DATE %s|",   "%d.%m.%Y",  "date",    1 },
	{ datetime,       "TIME %s",    "%H:%M:%S",  "time",    1 },
};
