#!/bin/sh
# build.sh            build dmenu here
# build.sh install    build it and put it in /usr/local/bin
#
# dmenu 5.4 of suckless.org with the look of the panels on the bar: a rounded window in the
# middle of the screen, a list, and the number of matches. Keys and matching are the original's.
# Sizes and colours are in config.h; dwm passes the font and colours of dmenucmd (../dwm/config.h).
# The one that was installed before is kept as ./previous.
set -eu
cd "$(dirname "$(readlink -f "$0")")"
libs='x11 xinerama xext xft fontconfig cairo-xlib'
cc -std=c99 -pedantic -Wall -O2 -D_DEFAULT_SOURCE -D_XOPEN_SOURCE=700 -DVERSION='"5.4"' -DXINERAMA \
	$(pkg-config --cflags $libs) -o dmenu dmenu.c drw.c util.c $(pkg-config --libs $libs) -lm

[ "${1-}" = install ] || exit 0
cmp -s dmenu /usr/local/bin/dmenu && { echo "already installed"; exit 0; }
install -m 755 /usr/local/bin/dmenu previous
sudo ${SUDO_ASKPASS:+-A} sh -c 'install -m 755 -o root -g root "$1" /usr/local/bin/dmenu.new && mv -f /usr/local/bin/dmenu.new /usr/local/bin/dmenu' sh "$PWD/dmenu"
echo "installed"
