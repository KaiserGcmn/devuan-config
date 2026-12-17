#!/bin/sh
# build.sh            fetch SpoofDPI 1.5.5, apply records.patch, run the tests, build ./spoofdpi
# build.sh install    the same, then put it in /usr/local/bin and restart the proxy
#
# The program installed before is kept as ./previous. To go back:
#   sudo install -m 755 previous /usr/local/bin/spoofdpi.new && sudo mv -f /usr/local/bin/spoofdpi.new /usr/local/bin/spoofdpi
#   dwm-services restart spoofdpi
# Go fetches the toolchain the source asks for; everything is built in a temporary folder.
set -eu
cd "$(dirname "$(readlink -f "$0")")"
here=$PWD
tmp=$(mktemp -d)
trap 'chmod -R u+w "$tmp"; rm -rf "$tmp"' EXIT
curl -fsSL -o "$tmp/src.tgz" https://github.com/xvzc/SpoofDPI/archive/refs/tags/v1.5.5.tar.gz
echo "064724bef542d3311035e19768f561a2045b3815321aa63eb1259f86168e59e4  $tmp/src.tgz" | sha256sum -c --quiet
mkdir "$tmp/src"
tar xzf "$tmp/src.tgz" -C "$tmp/src" --strip-components=1
cd "$tmp/src"
patch -p1 --quiet < "$here/records.patch"
export GOPATH="$tmp/go" GOCACHE="$tmp/cache" GOFLAGS=-modcacherw CGO_ENABLED=0
go test ./internal/server/http ./internal/desync
go build -trimpath -ldflags '-s -w -X main.version=1.5.5-records -X main.commit=0b49eaf -X main.build=local' \
	-o "$here/spoofdpi" ./cmd/spoofdpi
cd "$here"

[ "${1-}" = install ] || exit 0
if cmp -s spoofdpi /usr/local/bin/spoofdpi; then
	echo "already installed"
	exit 0
fi
cp -p /usr/local/bin/spoofdpi previous
sudo ${SUDO_ASKPASS:+-A} sh -c 'install -m 755 -o root -g root "$1" /usr/local/bin/spoofdpi.new && mv -f /usr/local/bin/spoofdpi.new /usr/local/bin/spoofdpi' sh "$here/spoofdpi"
dwm-services restart spoofdpi
