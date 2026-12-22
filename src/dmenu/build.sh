#!/bin/sh
# build.sh            build dmenu here
# build.sh install    build it and put it in /usr/local/bin
#
# dmenu 5.4 of suckless.org with the look of the panels on the bar: a rounded window in the
# middle of the screen, a list, and the number of matches. Keys and matching are the original's.
# Sizes and colours are in config.h; dwm passes the font of dmenucmd (../dwm/config.h). The colour table
# of appearance_colors.h replaces colours and corners at run time.
# The one that was installed before is kept as ./previous.
#
# stest (the file test that dmenu_path uses, unchanged from 5.4) is built here too; the one
# installed before is kept as ./previous-stest.
set -eu
cd "$(dirname "$(readlink -f "$0")")"
libs='x11 xinerama xext xft fontconfig cairo-xlib'
cc -std=c99 -pedantic -Wall -O2 -D_DEFAULT_SOURCE -D_XOPEN_SOURCE=700 -DVERSION='"5.4"' -DXINERAMA \
	$(pkg-config --cflags $libs) -o dmenu dmenu.c drw.c util.c $(pkg-config --libs $libs) -lm

cc -std=c99 -pedantic -Wall -Os -D_DEFAULT_SOURCE -D_BSD_SOURCE -D_XOPEN_SOURCE=700 -D_POSIX_C_SOURCE=200809L \
	-o stest stest.c

[ "${1-}" = install ] || exit 0
# put NAME KEEP: install ./NAME, keeping the installed one as ./KEEP
put() {
	cmp -s "$1" "/usr/local/bin/$1" && { echo "$1 already installed"; return 0; }
	install -m 755 "/usr/local/bin/$1" "$2"
	sudo ${SUDO_ASKPASS:+-A} sh -c 'install -m 755 -o root -g root "$1" "/usr/local/bin/$2.new" && mv -f "/usr/local/bin/$2.new" "/usr/local/bin/$2"' sh "$PWD/$1" "$1"
	echo "$1 installed"
}
put dmenu previous
put stest previous-stest
