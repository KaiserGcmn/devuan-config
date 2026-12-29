/* The pointer at the login screen is as fast as on the desktop (2026-12-29).
 *
 * cage has no setting for it, so the touchpad ran at libinput's own speed 0 there. login-screen starts
 * cage with this library in LD_PRELOAD: wlroots asks libinput for events, and each device that is
 * reported as new gets its speed here first. Nothing else is changed.
 *
 * The speeds are in the file below, "touchpad 0.69" and "mouse 0" or "mouse 0.3 flat". bar_panels
 * (login_pointer.py) writes it when they are changed in the settings, and when a session starts.
 * Without the file, or with something else in it, the speed stays as it is. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <locale.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#ifndef SPEEDS
#define SPEEDS "/usr/local/share/login-screen/pointer"
#endif

/* From libinput.h, which is only in the development package; these have not changed since 2015. */
struct libinput;
struct libinput_event;
struct libinput_device;
enum { DEVICE_ADDED = 1, PROFILE_FLAT = 1 };
int libinput_event_get_type(struct libinput_event *);
struct libinput_device *libinput_event_get_device(struct libinput_event *);
int libinput_device_config_tap_get_finger_count(struct libinput_device *);
int libinput_device_config_accel_is_available(struct libinput_device *);
int libinput_device_config_accel_set_speed(struct libinput_device *, double);
int libinput_device_config_accel_set_profile(struct libinput_device *, int);

__attribute__((constructor)) static void only_cage(void)
{
	unsetenv("LD_PRELOAD");         /* not for the programs that cage starts */
}

static void set_speed(struct libinput_device *device)
{
	char text[128], kind[16], profile[16], *line, *rest = NULL;
	const char *wanted = libinput_device_config_tap_get_finger_count(device) > 0 ? "touchpad" : "mouse";
	double speed;
	int fd, n, fields;

	if (!libinput_device_config_accel_is_available(device))
		return;                 /* a keyboard */
	fd = open(SPEEDS, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
	if (fd < 0)
		return;
	n = read(fd, text, sizeof text - 1);
	close(fd);
	if (n <= 0)
		return;
	text[n] = '\0';
	for (line = strtok_r(text, "\n", &rest); line; line = strtok_r(NULL, "\n", &rest)) {
		fields = sscanf(line, "%15s %lf %15s", kind, &speed, profile);
		if (fields < 2 || strcmp(kind, wanted) || !(speed >= -1 && speed <= 1))
			continue;
		if (fields == 3 && !strcmp(profile, "flat"))
			libinput_device_config_accel_set_profile(device, PROFILE_FLAT);
		libinput_device_config_accel_set_speed(device, speed);
	}
}

__attribute__((visibility("default"))) struct libinput_event *libinput_get_event(struct libinput *context)
{
	static struct libinput_event *(*original)(struct libinput *);
	struct libinput_event *event;

	if (!original && !(original = (struct libinput_event *(*)(struct libinput *))dlsym(RTLD_NEXT, "libinput_get_event")))
		return NULL;
	event = original(context);
	if (event && libinput_event_get_type(event) == DEVICE_ADDED)
		set_speed(libinput_event_get_device(event));
	return event;
}
