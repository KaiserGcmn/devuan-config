/* See LICENSE file for copyright and license details.
 *
 * What the user chose in the Settings window: ~/.config/slstatus.conf, with lines such as
 *   hide cpu
 *   show uptime
 *   date %a %d %b
 *   time %H:%M
 *   order time date battery ram cpu
 * The names are those in config.h. Without the file everything is as in config.h. It is read at the
 * start and at every SIGUSR1. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "slstatus.h"

#define CHOICES 16

static struct {
	char word[8], name[16], value[64];      /* "hide" or "show" and a name, or "" and a name with its format */
} choice[CHOICES];
static size_t choices;
static char order[64];                          /* " time date ": the names from left to right */

void
choice_read(void)
{
	const char *config = getenv("XDG_CONFIG_HOME"), *home = getenv("HOME");
	char path[4096], line[128], *value;
	FILE *f;
	int n;

	choices = 0;
	order[0] = '\0';
	if (config && *config)
		n = snprintf(path, sizeof(path), "%s/slstatus.conf", config);
	else
		n = snprintf(path, sizeof(path), "%s/.config/slstatus.conf", home ? home : "");
	if (n < 0 || (size_t)n >= sizeof(path) || !(f = fopen(path, "re")))
		return;
	while (choices < CHOICES && fgets(line, sizeof(line), f)) {
		line[strcspn(line, "\n")] = '\0';
		/* '|' stands between the panels */
		if (line[0] == '#' || !(value = strchr(line, ' ')) || !value[1] || strchr(line, '|'))
			continue;
		*value++ = '\0';
		if (!strcmp(line, "order")) {
			snprintf(order, sizeof(order), " %.60s ", value);
		} else if (!strcmp(line, "hide") || !strcmp(line, "show")) {
			snprintf(choice[choices].word, sizeof(choice->word), "%.4s", line);
			snprintf(choice[choices].name, sizeof(choice->name), "%.15s", value);
			choice[choices++].value[0] = '\0';
		} else {
			choice[choices].word[0] = '\0';
			snprintf(choice[choices].name, sizeof(choice->name), "%.15s", line);
			snprintf(choice[choices++].value, sizeof(choice->value), "%.63s", value);
		}
	}
	fclose(f);
}

/* The place of a panel in the order that was chosen; -1 if it is not named there. */
int
choice_place(const char *name)
{
	char word[20];
	const char *found;

	snprintf(word, sizeof(word), " %.15s ", name);
	return (found = strstr(order, word)) ? (int)(found - order) : -1;
}

/* shown: what it is when nothing was chosen. */
int
choice_hidden(const char *name, int shown)
{
	size_t i;

	for (i = 0; name && i < choices; i++)
		if (choice[i].word[0] && !strcmp(choice[i].name, name))
			return choice[i].word[0] == 'h';
	return !shown;
}

const char *
choice_format(const char *name, const char *usual)
{
	size_t i;

	for (i = 0; name && i < choices; i++)
		if (!choice[i].word[0] && !strcmp(choice[i].name, name))
			return choice[i].value;
	return usual;
}
