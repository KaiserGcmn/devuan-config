#!/bin/sh
# Rebuild rxvt-unicode with the local patches as a .deb:
#   sgr-faint.patch   SGR 2 (faint) text
#   resize-top.patch  keep the screen anchored at the top on resize
# Usage: sh build.sh            (prints the path of the built package)
# Then:  sudo dpkg -i <that .deb>
#
# Fetches the Debian source with a private apt state (no system change),
# applies the patches, appends ".local1" to the installed version and builds
# with dpkg-buildpackage. Build dependencies must be installed first:
#   chrpath libev-dev libperl-dev libpod-parser-perl libptytty-dev
#   libstartup-notification0-dev libxmu-dev libxpm-dev xutils-dev
# (remove them again afterwards; the runtime dependencies are unchanged).
# A Debian security update (e.g. 9.31-3+deb13u1) sorts above the local
# version, so apt replaces the build: run this again after such an update.
set -eu
KIT=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d "${TMPDIR:-/tmp}/urxvt-local.XXXXXX")
OUT=${OUT:-$KIT/out}

mkdir -p "$WORK/apt/lists/partial" "$WORK/apt/cache/archives/partial" "$WORK/src" "$OUT"
: > "$WORK/apt/status"
for suite in excalibur excalibur-updates excalibur-security; do
    echo "deb-src http://deb.devuan.org/merged $suite main"
done > "$WORK/apt/sources.list"
APT="-o Dir::State::Lists=$WORK/apt/lists -o Dir::Cache=$WORK/apt/cache
     -o Dir::Etc::SourceList=$WORK/apt/sources.list -o Dir::Etc::SourceParts=/nonexistent
     -o Dir::State::status=$WORK/apt/status"
# shellcheck disable=SC2086
apt-get $APT update -qq
cd "$WORK/src"
# shellcheck disable=SC2086
apt-get $APT source -qq rxvt-unicode   # verifies the .dsc signature and checksums
cd rxvt-unicode-*/
patch -p1 --forward < "$KIT/sgr-faint.patch"
patch -p1 --forward < "$KIT/resize-top.patch"

BASE=$(dpkg-query -W -f='${Version}' rxvt-unicode | sed -E 's/\.(faint|local)[0-9]*$//')
{
    echo "rxvt-unicode ($BASE.local1) unstable; urgency=medium"
    echo
    echo "  * Local build with ~/.local/src/desktop-patches/urxvt/ patches:"
    echo "    - sgr-faint.patch: SGR 2 (faint)."
    echo "    - resize-top.patch: keep the primary screen anchored at the top on resize."
    echo
    echo " -- Local Build <root@localhost>  $(date -R)"
    echo
    cat debian/changelog
} > debian/changelog.new
mv debian/changelog.new debian/changelog

DEB_BUILD_OPTIONS="nocheck parallel=$(nproc)" dpkg-buildpackage -b -us -uc >"$WORK/build.log" 2>&1 \
    || { tail -30 "$WORK/build.log"; echo "build failed; log: $WORK/build.log" >&2; exit 1; }
cp ../rxvt-unicode_*.local1_*.deb "$OUT/"
rm -rf "$WORK"
ls -1 "$OUT"/rxvt-unicode_*.local1_*.deb
