/* appearance_colors.h: colours chosen at run time, read from a small table file
 * written by the "appearance" program. The same file is in dwm, dmenu and
 * lock-plain; it uses nothing from X.
 *
 *   #6baaee #5fd0a0     compiled-in colour, colour to use instead
 *   radius 10           corner radius in pixels, 0 to 20
 *
 * Any other line is ignored; of two lines for the same thing the last one wins.
 * A colour that is not in the table keeps its compiled-in value, so without a
 * usable file everything looks as compiled. No malloc, at most 16 KB are read,
 * and only from a regular file.
 */
#ifndef APPEARANCE_COLORS_H
#define APPEARANCE_COLORS_H

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#define APPEARANCE_ENTRIES 128
#define APPEARANCE_BYTES   16384

static struct {
	unsigned int from, to;
	char name[8];           /* "to" as "#rrggbb" */
} appearance_table[APPEARANCE_ENTRIES];
static int appearance_count = 0;
static int appearance_corner = -1;

/* "#rrggbb" (7 bytes, any case) as a number, or -1. */
static inline long
appearance_parse(const char *s)
{
	long value = 0;
	int i, c;

	if (s[0] != '#')
		return -1;
	for (i = 1; i < 7; i++) {
		c = (unsigned char)s[i];
		if (c >= '0' && c <= '9')
			c -= '0';
		else if (c >= 'a' && c <= 'f')
			c -= 'a' - 10;
		else if (c >= 'A' && c <= 'F')
			c -= 'A' - 10;
		else
			return -1;
		value = value * 16 + c;
	}
	return value;
}

/* One line of the file, without its newline. */
static inline void
appearance_line(const char *line, size_t len)
{
	long from, to;
	size_t n;
	int i, value = 0;

	if (len == 15 && line[7] == ' ') {
		from = appearance_parse(line);
		to = appearance_parse(line + 8);
		if (from < 0 || to < 0)
			return;
		for (i = 0; i < appearance_count; i++)
			if (appearance_table[i].from == (unsigned int)from)
				break;
		if (i == APPEARANCE_ENTRIES)
			return;
		if (i == appearance_count)
			appearance_count++;
		appearance_table[i].from = (unsigned int)from;
		appearance_table[i].to = (unsigned int)to;
		memcpy(appearance_table[i].name, line + 8, 7);
		appearance_table[i].name[7] = '\0';
	} else if ((len == 8 || len == 9) && !memcmp(line, "radius ", 7)) {
		for (n = 7; n < len; n++) {
			if (line[n] < '0' || line[n] > '9')
				return;
			value = value * 10 + line[n] - '0';
		}
		if (value <= 20)
			appearance_corner = value;
	}
}

/* Replaces the table with the one in path; it is empty if path cannot be read. */
static inline void
appearance_load(const char *path)
{
	char buf[APPEARANCE_BYTES + 1]; /* one more: is the file longer? */
	const char *line, *end, *newline;
	struct stat st;
	size_t len = 0;
	ssize_t n = 0;
	int fd;

	appearance_count = 0;
	appearance_corner = -1;
	if (!path || (fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOCTTY)) < 0)
		return;
	if (fstat(fd, &st) || !S_ISREG(st.st_mode)) {
		close(fd);
		return;
	}
	while (len < sizeof(buf)) {
		n = read(fd, buf + len, sizeof(buf) - len);
		if (n > 0)
			len += n;
		else if (!n || errno != EINTR)
			break;
	}
	close(fd);
	if (n < 0)
		return;
	if (len > APPEARANCE_BYTES) /* cut off: the last line is not complete */
		for (len = APPEARANCE_BYTES; len && buf[len - 1] != '\n'; len--);
	for (line = buf, end = buf + len; line < end; line = newline + 1) {
		if (!(newline = memchr(line, '\n', end - line)))
			newline = end;
		appearance_line(line, newline - line);
	}
}

/* One of the user's tables, "colors" or "bar": $XDG_CONFIG_HOME/appearance/NAME, else below
 * ~/.config. */
static inline void
appearance_load_user(const char *name)
{
	const char *config = getenv("XDG_CONFIG_HOME"), *home = getenv("HOME");
	char path[4096];
	int n = -1;

	if (config && *config == '/')
		n = snprintf(path, sizeof(path), "%s/appearance/%s", config, name);
	else if (home && *home)
		n = snprintf(path, sizeof(path), "%s/.config/appearance/%s", home, name);
	appearance_load(n > 0 && (size_t)n < sizeof(path) ? path : NULL);
}

/* The colour to use for the compiled-in colour rgb (0xRRGGBB). */
static inline unsigned int
appearance_rgb(unsigned int rgb)
{
	int i;

	for (i = 0; i < appearance_count; i++)
		if (appearance_table[i].from == rgb)
			return appearance_table[i].to;
	return rgb;
}

/* The same for a "#RRGGBB" string. Returns name itself when there is nothing to
 * replace, else a string that stays valid until the next load. */
static inline const char *
appearance_str(const char *name)
{
	long rgb;
	int i;

	if (!name || strlen(name) != 7 || (rgb = appearance_parse(name)) < 0)
		return name;
	for (i = 0; i < appearance_count; i++)
		if (appearance_table[i].from == (unsigned int)rgb)
			return appearance_table[i].name;
	return name;
}

/* The corner radius of the table, or -1. */
static inline int
appearance_radius(void)
{
	return appearance_corner;
}

#endif
