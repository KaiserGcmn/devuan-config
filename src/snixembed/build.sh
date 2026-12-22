#!/bin/sh
# build.sh            build snixembed here
# build.sh install    build it and put it in /usr/local/bin; used from the next start
#
# The one that was installed before is kept as ./previous. To go back:
#   sudo install -m 755 previous /usr/local/bin/snixembed.new && sudo mv -f /usr/local/bin/snixembed.new /usr/local/bin/snixembed
#
# Do not run "make clean": upstream's target also deletes version.vala.
set -eu
cd "$(dirname "$(readlink -f "$0")")"
export DEB_BUILD_MAINT_OPTIONS=hardening=+bindnow
CFLAGS="$(dpkg-buildflags --get CPPFLAGS) $(dpkg-buildflags --get CFLAGS | sed 's/ -g / /;s/^-g //') $(dpkg-buildflags --get LDFLAGS) -Wl,-s"
rm -f snixembed
# in the environment, not on the command line: the makefile adds the library flags to it
CFLAGS="$CFLAGS" make snixembed

[ "${1-}" = install ] || exit 0
if cmp -s snixembed /usr/local/bin/snixembed; then
	echo "already installed"
	exit 0
fi
install -m 755 /usr/local/bin/snixembed previous
# a running snixembed keeps its old file: the new one takes the name, not the contents
sudo ${SUDO_ASKPASS:+-A} sh -c 'install -m 755 -o root -g root "$1" /usr/local/bin/snixembed.new && mv -f /usr/local/bin/snixembed.new /usr/local/bin/snixembed' sh "$PWD/snixembed"
cmp snixembed /usr/local/bin/snixembed
echo "installed; the previous one is $PWD/previous"
