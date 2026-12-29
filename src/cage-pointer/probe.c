/* Which speed does a pointer get? probe /dev/input/eventN ...: run it with and without cage-pointer.so in
 * LD_PRELOAD. Needs root, as the devices do. It only looks; the X server's own settings are not touched. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>

struct libinput;
struct libinput_event;
struct libinput_device;
struct libinput_interface { int (*open)(const char *, int, void *); void (*close)(int, void *); };
struct libinput *libinput_path_create_context(const struct libinput_interface *, void *);
struct libinput_device *libinput_path_add_device(struct libinput *, const char *);
int libinput_dispatch(struct libinput *);
struct libinput_event *libinput_get_event(struct libinput *);
void libinput_event_destroy(struct libinput_event *);
const char *libinput_device_get_name(struct libinput_device *);
double libinput_device_config_accel_get_speed(struct libinput_device *);
int libinput_device_config_accel_get_profile(struct libinput_device *);

static int open_device(const char *path, int flags, void *data) { int fd = open(path, flags); (void)data; return fd < 0 ? -errno : fd; }
static void close_device(int fd, void *data) { (void)data; close(fd); }

int main(int argc, char **argv)
{
	static const struct libinput_interface files = { open_device, close_device };
	struct libinput *context = libinput_path_create_context(&files, NULL);
	struct libinput_device *devices[16];
	struct libinput_event *event;
	int i;

	for (i = 1; i < argc && i < 16; i++)
		devices[i] = libinput_path_add_device(context, argv[i]);
	libinput_dispatch(context);
	while ((event = libinput_get_event(context)))
		libinput_event_destroy(event);
	for (i = 1; i < argc && i < 16; i++)
		if (devices[i])
			printf("%.2f %s %s\n", libinput_device_config_accel_get_speed(devices[i]),
			       libinput_device_config_accel_get_profile(devices[i]) == 1 ? "flat" : "adaptive", libinput_device_get_name(devices[i]));
	return 0;
}
