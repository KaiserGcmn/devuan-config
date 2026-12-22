#!/bin/sh
# build.sh            build the password window of polkit here
# build.sh install    build it and put it in /usr/local/libexec; used from the next login
#
# mate-polkit 1.26.1 (../upstream) with no-session-manager.patch. The polkit headers come from
# the -dev packages, which are only unpacked in a temporary folder: installing them would
# replace the elogind library of polkit and break the session (system-check watches that).
# Needs the network for these three small packages. The binary installed before is kept as ./previous.
set -eu
here=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
name=polkit-mate-authentication-agent-1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
apt-get -q download libpolkit-agent-1-dev libpolkit-gobject-1-dev libpolkit-gobject-elogind-1-dev >/dev/null
for deb in ./*.deb; do
	dpkg-deb -x "$deb" headers
done
tar -xJf "$here/../upstream/mate-polkit_1.26.1.orig.tar.xz"
cd mate-polkit-1.26.1
patch -s -p1 < "$here/no-session-manager.patch"
: > config.h                       # every setting is on the command line below
lib=/usr/lib/$(gcc -print-multiarch)
gcc -O2 -fstack-protector-strong -fstack-clash-protection -fcf-protection=full -pie -s -Wl,-z,relro,-z,now \
	-Wno-deprecated-declarations -DPOLKIT_AGENT_I_KNOW_API_IS_SUBJECT_TO_CHANGE -DENABLE_NLS=1 \
	-DHAVE_BIND_TEXTDOMAIN_CODESET=1 -DGETTEXT_PACKAGE='"mate-polkit"' -DG_LOG_DOMAIN='"polkit-mate-1"' \
	-DMATELOCALEDIR='"/usr/share/locale"' -I. -I"$work/headers/usr/include/polkit-1" $(pkg-config --cflags gtk+-3.0) \
	-o "$here/$name" src/main.c src/polkitmatelistener.c src/polkitmateauthenticator.c \
	src/polkitmateauthenticationdialog.c "$lib/libpolkit-agent-1.so.0" "$lib/libpolkit-gobject-1.so.0" \
	$(pkg-config --libs gtk+-3.0)
cd "$here"

[ "${1-}" = install ] || exit 0
target=/usr/local/libexec/$name
if [ -e "$target" ]; then
	cmp -s "$name" "$target" && { echo "already installed"; exit 0; }
	install -m 755 "$target" previous
fi
sudo ${SUDO_ASKPASS:+-A} sh -c 'install -m 755 -o root -g root "$1" "$2.new" && mv -f "$2.new" "$2"' sh "$here/$name" "$target"
echo "installed"
