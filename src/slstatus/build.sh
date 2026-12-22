#!/bin/sh
# build.sh            build slstatus here
# build.sh install    build it and put it in /usr/local/bin; used from the next start
#
# The one that was installed before is kept as ./previous. To go back:
#   sudo install -m 755 previous /usr/local/bin/slstatus.new && sudo mv -f /usr/local/bin/slstatus.new /usr/local/bin/slstatus
set -eu
cd "$(dirname "$(readlink -f "$0")")"
make clean >/dev/null
make
rm -f ./*.o components/*.o

[ "${1-}" = install ] || exit 0
if cmp -s slstatus /usr/local/bin/slstatus; then
	echo "already installed"
	exit 0
fi
install -m 755 /usr/local/bin/slstatus previous
# a running slstatus keeps its old file: the new one takes the name, not the contents
sudo ${SUDO_ASKPASS:+-A} sh -c 'install -m 755 -o root -g root "$1" /usr/local/bin/slstatus.new && mv -f /usr/local/bin/slstatus.new /usr/local/bin/slstatus' sh "$PWD/slstatus"
cmp slstatus /usr/local/bin/slstatus
echo "installed; the previous one is $PWD/previous"
