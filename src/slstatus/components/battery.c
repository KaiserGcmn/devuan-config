/* See LICENSE file for copyright and license details. */
#include <stdio.h>
#include <string.h>

#include "../slstatus.h"
#include "../util.h"

#if defined(__linux__)
/*
 * https://www.kernel.org/doc/html/latest/power/power_supply_class.html
 */
	#include <dirent.h>
	#include <limits.h>
	#include <stdint.h>
	#include <stdlib.h>
	#include <unistd.h>

	#define POWER_SUPPLY_CAPACITY "/sys/class/power_supply/%s/capacity"
	#define POWER_SUPPLY_STATUS   "/sys/class/power_supply/%s/status"
	#define POWER_SUPPLY_CHARGE   "/sys/class/power_supply/%s/charge_now"
	#define POWER_SUPPLY_ENERGY   "/sys/class/power_supply/%s/energy_now"
	#define POWER_SUPPLY_CURRENT  "/sys/class/power_supply/%s/current_now"
	#define POWER_SUPPLY_POWER    "/sys/class/power_supply/%s/power_now"

	static const char *
	pick(const char *bat, const char *f1, const char *f2, char *path,
	     size_t length)
	{
		if (esnprintf(path, length, f1, bat) > 0 &&
		    access(path, R_OK) == 0)
			return f1;

		if (esnprintf(path, length, f2, bat) > 0 &&
		    access(path, R_OK) == 0)
			return f2;

		return NULL;
	}

	const char *
	battery_perc(const char *bat)
	{
		int cap_perc;
		char path[PATH_MAX];

		if (esnprintf(path, sizeof(path), POWER_SUPPLY_CAPACITY, bat) < 0)
			return NULL;
		if (pscanf(path, "%d", &cap_perc) != 1)
			return NULL;
		if (cap_perc < 0 || cap_perc > 100)
			return NULL;

		return bprintf("%d", cap_perc);
	}

	const char *
	battery_state(const char *bat)
	{
		static struct {
			char *state;
			char *symbol;
		} map[] = {
			{ "Charging",    "+" },
			{ "Discharging", "-" },
			{ "Full",        "o" },
			{ "Not charging", "o" },
		};
		size_t i;
		char path[PATH_MAX], state[13];

		if (esnprintf(path, sizeof(path), POWER_SUPPLY_STATUS, bat) < 0)
			return NULL;
		if (pscanf(path, "%12[a-zA-Z ]", state) != 1)
			return NULL;

		for (i = 0; i < LEN(map); i++)
			if (!strcmp(map[i].state, state))
				break;

		return (i == LEN(map)) ? "?" : map[i].symbol;
	}

	const char *
	battery_remaining(const char *bat)
	{
		uintmax_t charge_now, current_now, m, h;
		double timeleft;
		char path[PATH_MAX], state[13];

		if (esnprintf(path, sizeof(path), POWER_SUPPLY_STATUS, bat) < 0)
			return NULL;
		if (pscanf(path, "%12[a-zA-Z ]", state) != 1)
			return NULL;

		if (!pick(bat, POWER_SUPPLY_CHARGE, POWER_SUPPLY_ENERGY, path,
		          sizeof(path)) ||
		    pscanf(path, "%ju", &charge_now) < 0)
			return NULL;

		if (!strcmp(state, "Discharging")) {
			if (!pick(bat, POWER_SUPPLY_CURRENT, POWER_SUPPLY_POWER, path,
			          sizeof(path)) ||
			    pscanf(path, "%ju", &current_now) < 0)
				return NULL;

			if (current_now == 0)
				return NULL;

			timeleft = (double)charge_now / (double)current_now;
			h = timeleft;
			m = (timeleft - (double)h) * 60;

			return bprintf("%juh %jum", h, m);
		}

		return "";
	}

	#define POWER_SUPPLY_DIR    "/sys/class/power_supply"
	#define POWER_SUPPLY_TYPE   "%s/%s/type"
	#define POWER_SUPPLY_ONLINE "%s/%s/online"

	/*
	 * 1 if a supply of type "Mains" is online, 0 if they are all offline or
	 * there is none, -1 if that cannot be told.
	 */
	static int
	mains_online(void)
	{
		DIR *dir;
		struct dirent *d;
		FILE *fp;
		char path[PATH_MAX], type[32], extra;
		int n, online, seen = -1, failed = 0;

		if (!(dir = opendir(POWER_SUPPLY_DIR)))
			return -1;

		while ((d = readdir(dir))) {
			if (d->d_name[0] == '.')
				continue;
			if ((size_t)snprintf(path, sizeof(path), POWER_SUPPLY_TYPE,
			                     POWER_SUPPLY_DIR, d->d_name) >= sizeof(path) ||
			    !(fp = fopen(path, "r")))
				continue;
			n = fscanf(fp, "%31s", type);
			fclose(fp);
			if (n != 1 || strcmp(type, "Mains"))
				continue;

			if ((size_t)snprintf(path, sizeof(path), POWER_SUPPLY_ONLINE,
			                     POWER_SUPPLY_DIR, d->d_name) >= sizeof(path) ||
			    !(fp = fopen(path, "r"))) {
				failed = 1;
				continue;
			}
			n = fscanf(fp, "%d %c", &online, &extra);
			fclose(fp);
			if (n != 1 || (online != 0 && online != 1)) {
				failed = 1;
			} else if (online) {
				closedir(dir);
				return 1;
			} else {
				seen = 0;
			}
		}
		closedir(dir);

		return (failed) ? -1 : seen;
	}

	static int
	supply_is(const char *name, const char *file, const char *value)
	{
		char path[PATH_MAX], text[16];

		return esnprintf(path, sizeof(path), POWER_SUPPLY_DIR "/%s/%s",
		                 name, file) > 0 &&
		       access(path, R_OK) == 0 &&
		       pscanf(path, "%15s", text) == 1 && !strcmp(text, value);
	}

	/*
	 * The name of the computer's battery, or NULL: BAT0, BAT1, CMB0... as the
	 * firmware calls it. The batteries of mice and headsets have the scope
	 * Device. power.py and battery-alerts choose the same one.
	 */
	static const char *
	find_battery(void)
	{
		static char found[NAME_MAX + 1];
		struct dirent *entry;
		DIR *dir;

		if (!(dir = opendir(POWER_SUPPLY_DIR)))
			return NULL;
		found[0] = '\0';
		while ((entry = readdir(dir))) {
			if (entry->d_name[0] == '.' ||
			    (found[0] && strcmp(entry->d_name, found) > 0) ||
			    !supply_is(entry->d_name, "type", "Battery") ||
			    supply_is(entry->d_name, "scope", "Device") ||
			    supply_is(entry->d_name, "present", "0"))
				continue;
			memcpy(found, entry->d_name, strlen(entry->d_name) + 1);
		}
		closedir(dir);

		return found[0] ? found : NULL;
	}

	/*
	 * The battery panel of the bar, "BAT [cells]  NN% arrow|". dwm reads it back
	 * (readbattery() in ../dwm/panels.h). Empty without a battery.
	 */
	const char *
	battery_panel(const char *unused)
	{
		static const char *cells[] = {
			"▱▱▱▱▱", "▰▱▱▱▱", "▰▰▱▱▱", "▰▰▰▱▱", "▰▰▰▰▱", "▰▰▰▰▰",
		};
		const char *s, *bat, *arrow = "?";
		char *end;
		long perc;
		int mains;

		if (!(bat = find_battery()))
			return "";
		if (!(s = battery_perc(bat)))
			goto unknown;
		perc = strtol(s, &end, 10);
		if (end == s || *end || perc < 0 || perc > 100)
			goto unknown;

		if ((s = battery_state(bat))) {
			if (!strcmp(s, "+")) {
				arrow = "↑";
			} else if (!strcmp(s, "-")) {
				arrow = "↓";
			} else if (!strcmp(s, "o")) {
				/* full or not charging: "•" only while on mains */
				mains = mains_online();
				if (mains == 1)
					arrow = "•";
				else if (mains == 0)
					arrow = "↓";
			}
		}

		return bprintf("BAT [%s]  %3ld%% %s|", cells[(perc + 19) / 20], perc, arrow);

	unknown:
		return "BAT [▱▱▱▱▱]   --% ?|";
	}
#elif defined(__OpenBSD__)
	#include <fcntl.h>
	#include <machine/apmvar.h>
	#include <sys/ioctl.h>
	#include <unistd.h>

	static int
	load_apm_power_info(struct apm_power_info *apm_info)
	{
		int fd;

		fd = open("/dev/apm", O_RDONLY);
		if (fd < 0) {
			warn("open '/dev/apm':");
			return 0;
		}

		memset(apm_info, 0, sizeof(struct apm_power_info));
		if (ioctl(fd, APM_IOC_GETPOWER, apm_info) < 0) {
			warn("ioctl 'APM_IOC_GETPOWER':");
			close(fd);
			return 0;
		}
		return close(fd), 1;
	}

	const char *
	battery_perc(const char *unused)
	{
		struct apm_power_info apm_info;

		if (load_apm_power_info(&apm_info))
			return bprintf("%d", apm_info.battery_life);

		return NULL;
	}

	const char *
	battery_state(const char *unused)
	{
		struct {
			unsigned int state;
			char *symbol;
		} map[] = {
			{ APM_AC_ON,      "+" },
			{ APM_AC_OFF,     "-" },
		};
		struct apm_power_info apm_info;
		size_t i;

		if (load_apm_power_info(&apm_info)) {
			for (i = 0; i < LEN(map); i++)
				if (map[i].state == apm_info.ac_state)
					break;

			return (i == LEN(map)) ? "?" : map[i].symbol;
		}

		return NULL;
	}

	const char *
	battery_remaining(const char *unused)
	{
		struct apm_power_info apm_info;
		unsigned int h, m;

		if (load_apm_power_info(&apm_info)) {
			if (apm_info.ac_state != APM_AC_ON) {
				h = apm_info.minutes_left / 60;
				m = apm_info.minutes_left % 60;
				return bprintf("%uh %02um", h, m);
			} else {
				return "";
			}
		}

		return NULL;
	}
#elif defined(__FreeBSD__)
	#include <sys/sysctl.h>

	#define BATTERY_LIFE  "hw.acpi.battery.life"
	#define BATTERY_STATE "hw.acpi.battery.state"
	#define BATTERY_TIME  "hw.acpi.battery.time"

	const char *
	battery_perc(const char *unused)
	{
		int cap_perc;
		size_t len;

		len = sizeof(cap_perc);
		if (sysctlbyname(BATTERY_LIFE, &cap_perc, &len, NULL, 0) < 0 || !len)
			return NULL;

		return bprintf("%d", cap_perc);
	}

	const char *
	battery_state(const char *unused)
	{
		int state;
		size_t len;

		len = sizeof(state);
		if (sysctlbyname(BATTERY_STATE, &state, &len, NULL, 0) < 0 || !len)
			return NULL;

		switch (state) {
		case 0: /* FALLTHROUGH */
		case 2:
			return "+";
		case 1:
			return "-";
		default:
			return "?";
		}
	}

	const char *
	battery_remaining(const char *unused)
	{
		int rem;
		size_t len;

		len = sizeof(rem);
		if (sysctlbyname(BATTERY_TIME, &rem, &len, NULL, 0) < 0 || !len
		    || rem < 0)
			return NULL;

		return bprintf("%uh %02um", rem / 60, rem % 60);
	}
#endif
