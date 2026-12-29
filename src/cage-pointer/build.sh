#!/bin/sh
# cage-pointer.so for the login screen, and a test of it.
#   build.sh            builds build/cage-pointer.so and tests it with a stand-in for libinput
#   build.sh install    also installs it to /usr/local/libexec/greetd (asks for the password)
set -eu
cd "$(dirname "$0")"
mkdir -p build
lib=$(/sbin/ldconfig -p | sed -n 's/.*libinput\.so\.10 .*x86-64.* => //p' | head -n 1)
flags='-O2 -Wall -Wextra'
shared='-shared -fPIC -fvisibility=hidden -Wl,-z,now,-z,relro'
gcc $flags $shared -o build/cage-pointer.so cage-pointer.c "$lib"
gcc $flags -o build/probe probe.c "$lib"

# The same code, but it reads the speeds from build/speeds.
gcc $flags $shared -DSPEEDS='"build/speeds"' -o build/tested.so cage-pointer.c "$lib"
gcc $flags -shared -fPIC -o build/fake.so -x c - <<'END'
#include <stdio.h>
static int next;                                        /* 0 touchpad, 1 mouse, 2 keyboard, 3 a movement */
void *libinput_get_event(void *c) { (void)c; return next < 4 ? (void *)(long)++next : NULL; }
int libinput_event_get_type(void *e) { return (long)e == 4 ? 400 : 1; }
void *libinput_event_get_device(void *e) { return e; }
int libinput_device_config_tap_get_finger_count(void *d) { return (long)d == 1 ? 5 : 0; }
int libinput_device_config_accel_is_available(void *d) { return (long)d != 3; }
int libinput_device_config_accel_set_speed(void *d, double s) { printf("%ld=%g ", (long)d, s); return 0; }
int libinput_device_config_accel_set_profile(void *d, int p) { printf("%ld:%d ", (long)d, p); return 0; }
END
echo 'void *libinput_get_event(void *); int main(void) { int n = 0; while (libinput_get_event(0)) n++; return n != 4; }' |
    gcc -O2 -o build/ask -x c - -x none build/fake.so -Wl,-rpath,"$PWD/build"
bad=0
try() {     # what the file says, what the devices must get
    rm -f build/speeds
    [ -z "$1" ] || printf "$1" >build/speeds
    got=$(LD_PRELOAD=$PWD/build/tested.so build/ask) || got="$got (events lost)"
    if [ "$got" = "$2" ]; then echo "ok  '$1'"; else echo "BAD '$1': $got"; bad=1; fi
}
try 'touchpad 0.69\nmouse 0\n' '1=0.69 2=0 '
try 'touchpad -1\nmouse 0.3 flat\n' '1=-1 2:1 2=0.3 '
try 'mouse 0.5' '2=0.5 '
try 'touchpad 7\nmouse nan\nrubbish\n\n' ''
try '' ''
rm -f build/speeds build/fake.so build/tested.so build/ask
[ "$bad" = 0 ]
[ "${1:-}" = install ] || exit 0
CLAUDE_SUDO_CMD='Install cage-pointer.so for the login screen' SUDO_ASKPASS=$HOME/.local/bin/claude-askpass \
    sudo -A install -m 755 build/cage-pointer.so /usr/local/libexec/greetd/cage-pointer.so
