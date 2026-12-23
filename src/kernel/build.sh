#!/bin/bash
# Build the unofficial Devuan kernel of this laptop: steps 1 to 3 of REBUILD.md. No root needed.
#
#   build.sh 7.3.N       download, check the signature, configure, patch, build the packages
#   build.sh watch       show how far it is; closing that window does not stop the build
#
# The config is the one of the running kernel. Everything is written to build.log here; build.steps
# keeps how many files the last build had and its seconds, which the progress bar needs.
set -euo pipefail

here=$(dirname "$(readlink -f "$0")")
name=unofficial-devuan
signer=647F28654894E3BD457199BE38DBBDC86092693E         # Greg Kroah-Hartman
usbc=/usr/src/expertbook-ucsi-1.5/ucsi-acpi-b3405cca.patch
parts=6                                                 # one connection is slow
log=$here/build.log state=$here/build.state steps=$here/build.steps
cd "$here"

size() { stat -c %s -- "$@" 2>/dev/null | awk '{s += $1} END {print s + 0}'; }
compiled() { grep -cE '^  (CC|AS|LD|AR|HOSTCC|RUSTC|BTF|MODPOST|XZ|INSTALL|SIGN|STRIP) ' "$log" 2>/dev/null || true; }

watch_build() {
	local width=46 phase began detail done all now left bar filled
	printf '\e[?25l'
	trap 'printf "\e[?25h"' EXIT
	while :; do
		IFS='|' read -r phase began detail < "$state" || true
		now=$(date +%s) done=0 all=0 left=
		case $phase in
		download)
			done=$(size linux-"$detail".tar.xz.part*) all=$(cat build.size 2>/dev/null || echo 0)
			detail="$((done / 1000000)) of $((all / 1000000)) MB" ;;
		build)
			done=$(compiled)
			if [ -s "$steps" ]; then read -r all _ < "$steps"; detail="$done of $all steps"
			else done=$((now - began)) all=1200 detail="$(compiled) steps, the last build took 19 min"; fi ;;
		esac
		if [ "$all" -gt 0 ]; then
			[ "$done" -lt "$all" ] || done=$((all - 1))
			if [ "$done" -gt $((all / 50)) ]; then
				left=$(((now - began) * (all - done) / done))
				left=", about $((left / 60)) min $((left % 60)) s left"
			fi
			filled=$((width * done / all))
			bar=$(printf '%*s' "$filled" '' | tr ' ' '#')$(printf '%*s' $((width - filled)) '' | tr ' ' '.')
			bar="[$bar] $((100 * done / all)) %"
		else bar=
		fi
		printf '\e[H\e[J\n  Kernel build\n\n  Now     %s\n  %s\n\n  %s\n  %s min %s s in this step%s\n\n  %s\n' \
			"$phase" "        $detail" "$bar" $(((now - began) / 60)) $(((now - began) % 60)) "$left" \
			"$(tail -n 1 "$log" 2>/dev/null | cut -c1-76)"
		case $phase in finished|FAILED) break ;; esac
		sleep 1
	done
	printf '\n  Press Enter to close this window.\n'
	read -r
}

[ $# = 1 ] || { sed -n '2,9s/^# \{0,1\}//p' "$0"; exit 2; }
if [ "$1" = watch ]; then watch_build; exit; fi

version=$1
tar=linux-$version.tar
url=https://cdn.kernel.org/pub/linux/kernel/v${version%%.*}.x
phase() { printf '%s|%s|%s\n' "$1" "$(date +%s)" "${2:-}" > "$state"; echo "== $1 ${2:-}"; }
trap 'phase FAILED "see $log"' ERR
exec > "$log" 2>&1

phase download "$version"
if [ ! -f "$tar.xz" ]; then
	all=$(curl -sSfI "$url/$tar.xz" | tr -d '\r' | awk 'tolower($1) == "content-length:" {print $2}')
	echo "$all" > build.size
	piece=$((all / parts + 1)) jobs=()
	for ((i = 0; i < parts; i++)); do
		curl -sSf --retry 5 -r $((i * piece))-$(((i + 1) * piece - 1)) -o "$tar.xz.part$i" "$url/$tar.xz" & jobs+=($!)
	done
	for job in "${jobs[@]}"; do wait "$job"; done
	cat "$tar".xz.part? > "$tar.xz.new"
	[ "$(size "$tar.xz.new")" = "$all" ]
	mv "$tar.xz.new" "$tar.xz"
	rm "$tar".xz.part? build.size
fi
curl -sSf --retry 5 -o "$tar.sign" "$url/$tar.sign"

phase signature "of Greg Kroah-Hartman"
xz -cd "$tar.xz" | gpg --status-fd 1 --verify "$tar.sign" - | tee build.gpg
grep -q "^\[GNUPG:\] VALIDSIG $signer " build.gpg
rm build.gpg

phase configure "$version-$name"
[ ! -e "linux-$version" ] || { echo "linux-$version is there already"; false; }
tar xf "$tar.xz"
cd "linux-$version"
cp "/boot/config-$(uname -r)" .config
scripts/config --set-str LOCALVERSION "-$name"
cp .config .config.before
make olddefconfig
scripts/diffconfig .config.before .config
[ "$(make -s kernelrelease)" = "$version-$name" ]
patch -p1 --fuzz=0 < "$usbc"

began=$(date +%s)
phase build
nice -n 5 make -j"$(nproc)" bindeb-pkg
cd "$here"
rm linux-libc-dev_"$version"-*.deb          # must never be installed
echo "$(compiled) $(($(date +%s) - began))" > "$steps"
phase finished "$(ls linux-image-"$version-$name"_*.deb)"
