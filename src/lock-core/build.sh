#!/bin/sh
# build.sh            build xsecurelock-power here
# build.sh install    build it and put it in /usr/local/bin; used from the next lock
# build.sh check      build with 1-power-buttons.patch only and compare the result
#                     with ../lock-plain/rollback/xsecurelock-power, byte for byte
#
# The binary that was installed before is kept as ./previous. To go back:
#   sudo install -m 755 previous /usr/local/bin/xsecurelock-power.new && sudo mv -f /usr/local/bin/xsecurelock-power.new /usr/local/bin/xsecurelock-power
set -eu
cd "$(dirname "$(readlink -f "$0")")"
upstream=$PWD/../upstream/xsecurelock_1.9.0.orig.tar.gz
sha256=6e8df4d804e388499e7a9116161a0355034d2ebb61471291383875be515e8025

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM

# build LDFLAGS PATCH...: leaves the program in $work/src/xsecurelock
build() {
	ldflags=$1
	shift
	echo "$sha256  $upstream" | sha256sum --check --quiet
	mkdir "$work/src"
	tar -xzf "$upstream" -C "$work/src" --strip-components=1
	for patch in "$@"; do
		patch -s -d "$work/src" -p1 <"$patch"
	done
	# The options are those of the Debian package, except: files go to
	# /usr/local, and what only the helper programs need is left out (PAM,
	# mpv, mplayer; the helpers themselves come from the Debian package).
	# The compiler flags are those of dpkg-buildflags with hardening=+all.
	# _DEFAULT_SOURCE is for closefrom(). env -i: nothing from the shell gets in.
	(
		cd "$work/src"
		env -i PATH=/usr/bin:/bin LC_ALL=C ./configure -q \
			--prefix=/usr/local --libexecdir=/usr/libexec \
			--without-pam --with-default-authproto-module=authproto_pam \
			--with-htpasswd=no --with-pamtester=no --with-mplayer=no --with-mpv=no \
			--with-xscreensaver=no --with-xf86misc=no --with-xcomposite --with-xfixes \
			--with-xft --with-xkb --with-xrandr --with-xss --with-xsync \
			CPPFLAGS='-Wdate-time -D_FORTIFY_SOURCE=2 -D_DEFAULT_SOURCE' \
			CFLAGS="-g -O2 -Werror=implicit-function-declaration -ffile-prefix-map=$PWD=. -fstack-protector-strong -fstack-clash-protection -Wformat -Werror=format-security -fcf-protection" \
			LDFLAGS="$ldflags"
		env -i PATH=/usr/bin:/bin LC_ALL=C make -s V=1 GIT_VERSION=1.9.0-local-power xsecurelock
	)
}

if [ "${1-}" = check ]; then
	# the lost build had no -z now
	build '-Wl,-z,relro' 1-power-buttons.patch
	cmp "$work/src/xsecurelock" ../lock-plain/rollback/xsecurelock-power
	echo "identical to the lost build"
	exit 0
fi

build '-Wl,-z,relro -Wl,-z,now' ./*.patch
install -m 755 "$work/src/xsecurelock" xsecurelock-power

[ "${1-}" = install ] || exit 0
if cmp -s xsecurelock-power /usr/local/bin/xsecurelock-power; then
	echo "already installed"
	exit 0
fi
install -m 755 /usr/local/bin/xsecurelock-power previous
# a running locker keeps its old file: the new one takes the name, not the contents
sudo ${SUDO_ASKPASS:+-A} sh -c 'install -m 755 -o root -g root "$1" /usr/local/bin/xsecurelock-power.new && mv -f /usr/local/bin/xsecurelock-power.new /usr/local/bin/xsecurelock-power' sh "$PWD/xsecurelock-power"
cmp xsecurelock-power /usr/local/bin/xsecurelock-power
echo "installed; the previous one is $PWD/previous"
