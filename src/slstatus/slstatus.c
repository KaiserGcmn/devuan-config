/* See LICENSE file for copyright and license details. */
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <X11/Xlib.h>

#include "arg.h"
#include "slstatus.h"
#include "util.h"

struct arg {
	const char *(*func)(const char *);
	const char *fmt;
	const char *args;
	const char *name;
	int shown;
};

char buf[1024];
static volatile sig_atomic_t done, changed;
static Display *dpy;

#include "config.h"

static void
terminate(const int signo)
{
	if (signo != SIGUSR1)
		done = 1;
	else
		changed = 1;    /* and nanosleep() ends early */
}

static void
difftimespec(struct timespec *res, struct timespec *a, struct timespec *b)
{
	res->tv_sec = a->tv_sec - b->tv_sec - (a->tv_nsec < b->tv_nsec);
	res->tv_nsec = a->tv_nsec - b->tv_nsec +
	               (a->tv_nsec < b->tv_nsec) * 1E9;
}

static void
usage(void)
{
	die("usage: %s [-v] [-s] [-1]", argv0);
}

/* The panels from left to right: those without a name first, then the ones that were put in an
 * order, then the others as in config.h. */
static void
put_in_order(size_t *order)
{
	int place[LEN(args)], here;
	size_t i, j;

	for (i = 0; i < LEN(args); i++) {
		here = !args[i].name ? -1 : choice_place(args[i].name) >= 0 ?
			choice_place(args[i].name) : 1000 + (int)i;
		for (j = i; j > 0 && place[j - 1] > here; j--) {
			place[j] = place[j - 1];
			order[j] = order[j - 1];
		}
		place[j] = here;
		order[j] = i;
	}
}

int
main(int argc, char *argv[])
{
	struct sigaction act;
	struct timespec start, current, diff, intspec, wait;
	size_t i, n, len, begin, start_of, order[LEN(args)];
	int sflag, ret;
	char status[MAXLEN];
	const char *res;

	sflag = 0;
	ARGBEGIN {
	case 'v':
		die("slstatus-"VERSION);
		break;
	case '1':
		done = 1;
		/* FALLTHROUGH */
	case 's':
		sflag = 1;
		break;
	default:
		usage();
	} ARGEND

	if (argc)
		usage();

	memset(&act, 0, sizeof(act));
	act.sa_handler = terminate;
	sigaction(SIGINT,  &act, NULL);
	sigaction(SIGTERM, &act, NULL);
	act.sa_flags |= SA_RESTART;
	sigaction(SIGUSR1, &act, NULL);

	if (!sflag && !(dpy = XOpenDisplay(NULL)))
		die("XOpenDisplay: Failed to open display");

	choice_read();
	put_in_order(order);
	do {
		if (changed) {
			changed = 0;
			choice_read();
			put_in_order(order);
		}
		if (clock_gettime(CLOCK_MONOTONIC, &start) < 0)
			die("clock_gettime:");

		status[0] = '\0';
		for (n = len = 0; n < LEN(args); n++) {
			i = order[n];
			if (choice_hidden(args[i].name, args[i].shown))
				continue;
			if (!(res = args[i].func(args[i].func == datetime ?
			                         choice_format(args[i].name, args[i].args) : args[i].args)))
				res = unknown_str;

			/* '|' stands between the panels, whatever their order is */
			start_of = len;
			if (len && len + 1 < sizeof(status))
				status[len++] = '|';
			begin = len;
			if ((ret = esnprintf(status + len, sizeof(status) - len,
			                     args[i].fmt, res)) < 0)
				break;

			len += ret;
			while (len > begin && status[len - 1] == '|')
				len--;
			if (len == begin)
				len = start_of;
			status[len] = '\0';
		}

		if (sflag) {
			puts(status);
			fflush(stdout);
			if (ferror(stdout))
				die("puts:");
		} else {
			if (XStoreName(dpy, DefaultRootWindow(dpy), status) < 0)
				die("XStoreName: Allocation failed");
			XFlush(dpy);
		}

		if (!done) {
			if (clock_gettime(CLOCK_MONOTONIC, &current) < 0)
				die("clock_gettime:");
			difftimespec(&diff, &current, &start);

			intspec.tv_sec = interval / 1000;
			intspec.tv_nsec = (interval % 1000) * 1E6;
			difftimespec(&wait, &intspec, &diff);

			if (wait.tv_sec >= 0 &&
			    nanosleep(&wait, NULL) < 0 &&
			    errno != EINTR)
					die("nanosleep:");
		}
	} while (!done);

	if (!sflag) {
		XStoreName(dpy, DefaultRootWindow(dpy), NULL);
		if (XCloseDisplay(dpy) < 0)
			die("XCloseDisplay: Failed to close display");
	}

	return 0;
}
