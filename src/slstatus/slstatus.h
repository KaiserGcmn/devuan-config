/* See LICENSE file for copyright and license details. */

/* choice.c */
void choice_read(void);
int choice_place(const char *name);
int choice_hidden(const char *name, int shown);
const char *choice_format(const char *name, const char *usual);

/* battery */
const char *battery_panel(const char *);
const char *battery_perc(const char *);
const char *battery_state(const char *);

/* cpu */
const char *cpu_perc(const char *unused);

/* datetime */
const char *datetime(const char *fmt);

/* dnd */
const char *dnd_panel(const char *unused);

/* ram */
const char *ram_perc(const char *unused);

/* uptime */
const char *uptime(const char *unused);
