#!/bin/sh
# Build the local dunst (countdown bar, see-through gaps, pause under the pointer, bar in the line)
# and install it as ~/.local/bin/dunst. Usage: sh build.sh
# The source is a release of dunst itself, newer than the one in Devuan. For another
# release change UP and SUM; the patches may need work then.
# Applies our five patches, builds with Debian's hardening flags, runs the upstream
# test suite, then installs. Nothing system-wide changes.
set -eu
UP=1.13.2
SUM=c68645cecef4a45840cd67c19a18a3a21ecae6b331e9864c2b745c31aee5fc85   # as in Debian's dunst_1.13.2-1.dsc
KIT=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d "${TMPDIR:-/tmp}/dunst-countdown.XXXXXX")
trap 'rm -rf "$WORK"' EXIT

cd "$WORK"
curl -fsSL -o dunst.tar.gz "https://github.com/dunst-project/dunst/archive/refs/tags/v$UP.tar.gz"
echo "$SUM  dunst.tar.gz" | sha256sum -c --quiet
tar xzf dunst.tar.gz
cd "dunst-$UP"
for p in countdown gaps details hover inline; do
    patch -p1 --forward < "$KIT/dunst-$p.patch"
done

eval "$(DEB_BUILD_MAINT_OPTIONS=hardening=+all dpkg-buildflags --export=sh)"
make -j"$(nproc)" SYSCONFDIR=/etc/xdg PREFIX=/usr DUNSTIFY=0 dunst
make DUNSTIFY=0 test >test.log 2>&1 || { tail -20 test.log; echo "tests failed, not installing" >&2; exit 1; }
grep -E '^Pass:' test.log | tail -1

strip --strip-unneeded dunst
install -D -m 755 dunst "$HOME/.local/bin/dunst.new"
mv -f "$HOME/.local/bin/dunst.new" "$HOME/.local/bin/dunst"
# system-check compares this with the installed package: an update of Devuan's dunst
# may close a hole that is in ours too.
dpkg-query -W -f='${Version}\n' dunst > "$KIT/built-from"
echo "installed $HOME/.local/bin/dunst ($("$HOME/.local/bin/dunst" --version | head -1))"
echo "restart dunst to use it: dwm-services restart dunst"
