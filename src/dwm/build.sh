#!/bin/sh
# build.sh            build dwm here
# build.sh install    build it and put it in /usr/local/bin; used from the next login, or at once with dwm-restart
#
# The binary that was installed before is kept as ./previous. To go back:
#   sudo install -m 755 previous /usr/local/bin/dwm.new && sudo mv -f /usr/local/bin/dwm.new /usr/local/bin/dwm
set -eu
cd "$(dirname "$(readlink -f "$0")")"
make clean >/dev/null
make
rm -f ./*.o

[ "${1-}" = install ] || exit 0
if cmp -s dwm /usr/local/bin/dwm; then
	echo "already installed"
	exit 0
fi
install -m 755 /usr/local/bin/dwm previous
# a running dwm keeps its old file: the new one takes the name, not the contents
sudo ${SUDO_ASKPASS:+-A} sh -c 'install -m 755 -o root -g root "$1" /usr/local/bin/dwm.new && mv -f /usr/local/bin/dwm.new /usr/local/bin/dwm' sh "$PWD/dwm"
cmp dwm /usr/local/bin/dwm
echo "installed; the previous one is $PWD/previous. dwm-restart uses the new one at once, all windows stay open"
