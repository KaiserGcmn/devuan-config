#!/bin/sh
# Rebuild the local dunst with the countdown bar and install it as ~/.local/bin/dunst.
# Usage: sh build.sh [version]   (default: the installed Debian dunst version)
# Downloads the Debian source from deb.debian.org, checks it against the .dsc
# SHA-256 list, applies Debian's patches and then dunst-countdown.patch and
# dunst-gaps.patch (no black bars between notifications) and
# dunst-details.patch (small things of the look), builds
# with Debian's hardening flags, runs the upstream test suite, then installs and
# records the Debian version in built-from. Nothing system-wide changes.
set -eu
KIT=$(cd "$(dirname "$0")" && pwd)
VER=${1:-$(dpkg-query -W -f='${Version}' dunst)}
UP=${VER%-*}
POOL=https://deb.debian.org/debian/pool/main/d/dunst
WORK=$(mktemp -d "${TMPDIR:-/tmp}/dunst-countdown.XXXXXX")
trap 'rm -rf "$WORK"' EXIT

cd "$WORK"
curl -fsSLO "$POOL/dunst_${VER}.dsc"
for f in $(awk '/^Checksums-Sha256/{f=1;next} /^[A-Z]/{f=0} f{print $3}' "dunst_${VER}.dsc"); do
    curl -fsSLO "$POOL/$f"
done
awk '/^Checksums-Sha256/{f=1;next} /^[A-Z]/{f=0} f{print $1"  "$3}' "dunst_${VER}.dsc" | sha256sum -c --quiet

tar xzf "dunst_${UP}.orig.tar.gz"
cd "dunst-${UP}"
tar xJf "../dunst_${VER}.debian.tar.xz"
# Debian's own patches first (security fixes land there), then the countdown.
if [ -f debian/patches/series ]; then
    grep -v -e '^[[:space:]]*#' -e '^[[:space:]]*$' debian/patches/series |
    while read -r p opts; do
        echo "applying Debian patch $p"
        patch ${opts:--p1} --forward < "debian/patches/$p"
    done
fi
patch -p1 --forward < "$KIT/dunst-countdown.patch"
patch -p1 --forward < "$KIT/dunst-gaps.patch"
patch -p1 --forward < "$KIT/dunst-details.patch"

eval "$(DEB_BUILD_MAINT_OPTIONS=hardening=+all dpkg-buildflags --export=sh)"
make -j"$(nproc)" SYSCONFDIR=/etc/xdg PREFIX=/usr dunst
make test >test.log 2>&1 || { tail -20 test.log; echo "tests failed, not installing" >&2; exit 1; }
grep -E '^Pass:' test.log

strip --strip-unneeded dunst
install -D -m 755 dunst "$HOME/.local/bin/dunst.new"
mv -f "$HOME/.local/bin/dunst.new" "$HOME/.local/bin/dunst"
# system-check compares this with the installed Debian dunst.
echo "$VER" > "$KIT/built-from"
echo "installed $HOME/.local/bin/dunst ($("$HOME/.local/bin/dunst" --version | head -1))"
echo "restart dunst to use it: dwm-services restart dunst"
