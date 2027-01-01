#!/bin/bash
# Installs parts of this setup on Devuan 6. Run it as your own user, not as root.
#
#   ./install.sh                   asks about every part
#   ./install.sh desktop login     only these parts or settings
#   ./install.sh keyboard=tr:f     the same with the answer: layout and, if any, variant
#   ./install.sh --dry-run ...     shows what would change and stops
#   ./install.sh --yes ...         no questions; stops if apt would remove a package
#   ./install.sh check             are the files, packages and services still in place?
#   ./install.sh update            gets the new version of this repository and installs
#                                  it for all parts you have; files you changed stay
#   ./install.sh undo              takes back the last run (packages stay)
#
# Parts:
#   desktop     dwm with its bar, panels, notifications, lock screen, font and colours
#   camera      camera program: photos, videos, QR codes, documents to PDF
#   wallpaper   dwm-wallpaper: picture, GIF or video for the desktop, login and lock screen
#   login       graphical login screen (greetd) in place of the login manager you have now
#   shell       bash prompt and fastfetch; replaces ~/.bashrc and ~/.profile
#   apps        Thunar, Mousepad, qimgv, Zathura and VLC, with settings
#   power       TLP and its power modes with Super+P; turbo boost only in the mode Turbo
#   system      zram swap, weekly TRIM, disk warnings, stricter kernel settings
#   firewall    nftables: only the local network can open connections to this computer
#   grub        theme for the boot menu
#
# Optional settings, asked only where they make sense:
#   keyboard          choose the keyboard layout
#   maple-pointer     the glove of MapleStory as mouse pointer
#   security-updates  install security updates of Devuan by themselves
#   hide-menu         start without showing the GRUB menu
#   steady-wifi       no power saving for Wi-Fi
#   battery-limit     stop charging at 80 %
#   camera-off        keep the camera off until you turn it on
#   history           hourly history of your settings
#   no-avahi          turn off the search for network printers
#   no-nfs            turn off the services for network folders (NFS)
#
# Files that are replaced are kept, so that "undo" can bring them back:
#   yours   ~/.local/state/devuan-config/DATE
#   system  /var/lib/devuan-config/DATE
# packages.txt lists the packages of each part and parts.txt the files.
set -Eeuo pipefail
begun='' # 1 when there is something to finish or to take back
stopped() {
	echo "install.sh: stopped at line $1" >&2
	[ -z "$begun" ] || [ "$BASH_SUBSHELL" -gt 0 ] ||
		echo "It is not finished. Run the same again, or take it back with: $REPO/install.sh undo" >&2
}
trap 'stopped "$LINENO"' ERR
umask 022
export LC_ALL=C.UTF-8

REPO=$(dirname "$(readlink -f "$0")")
PARTS=(desktop camera wallpaper login shell apps power system firewall grub)
OPTIONS=(keyboard maple-pointer security-updates hide-menu steady-wifi battery-limit camera-off history no-avahi no-nfs)
ON_BY_DEFAULT=' desktop '
MINE=$HOME/.local/state/devuan-config
SYSTEM=/var/lib/devuan-config
CAMERA=.local/state/quick-settings/camera # the last choice in the quick settings
HOURLY='3 * * * * $HOME/.local/bin/file-history save'
MAPLE=.icons/maplestory # libXcursor does not look into ~/.local/share/icons
LIMIT=etc/tlp.d/95-charge-limit.conf # charge-limit writes it
GONE=$(printf '0%.0s' {1..64}) # in place of a checksum: an update removed this file

die() {
	printf 'install.sh: %s\n' "$*" >&2
	exit 1
}

step() {
	printf '\n== %s\n' "$*"
}

quietly() { # run a command and show its output only if it fails
	if ! "$@" > "$work/log" 2>&1; then
		cat "$work/log" >&2
		die "failed: $*"
	fi
}

try() { # try COMMAND...: the rest goes on if it fails
	"$@" || echo "That did not work, the rest goes on: $*"
}

ask() { # ask QUESTION DEFAULT(y|n)
	local answer hint='[y/N]'
	[ "$2" = n ] || hint='[Y/n]'
	while :; do
		read -r -p "$1 $hint " answer || die 'no answer'
		case ${answer:-$2} in
			[Yy] | [Yy]es) return 0 ;;
			[Nn] | [Nn]o) return 1 ;;
		esac
	done
}

about() {
	sed -n "s/^#   $1  *//p" "$0" | head -n 1
}

# ------------------------------------------------------------------ the optional settings
starting() { # starting NAME...: those of these services that start with the computer
	local name
	for name; do
		if [ -x "/etc/init.d/$name" ] && [ -n "$(find /etc/rcS.d /etc/rc2.d -name "S??$name" -print -quit)" ]; then
			echo "$name"
		fi
	done
}

services_of() { # services_of OPTION: what it would turn off; a service comes before the one it uses
	case $1 in
		no-avahi) starting cups-browsed avahi-daemon ;;
		no-nfs) starting nfs-common rpcbind ;;
	esac
}

needed_by() { # needed_by SERVICE...: the other services that start with the computer and need one of these
	local name words
	words=$(for name; do
		sed -n 's/^# Provides://p' "/etc/init.d/$name"
		[ "$name" != rpcbind ] || echo '$portmap'
	done | tr -s '[:space:]' ' ')
	awk -v words=" $words " '/^# Required-Start:/ {
		for (i = 3; i <= NF; i++) if (index(words, " " $i " ")) { print FILENAME; nextfile }
	}' /etc/init.d/* | while IFS= read -r name; do
		name=${name##*/}
		case " $* " in *" $name "*) ;; *) starting "$name" ;; esac
	done
}

limited_batteries() { # the folders of this computer's batteries that can stop charging early
	local dir
	for dir in /sys/class/power_supply/*; do
		if [ -e "$dir/charge_control_end_threshold" ] && [ "$(cat "$dir/type")" = Battery ] &&
			! grep -qsx Device "$dir/scope"; then
			echo "$dir"
		fi
	done
}

usb_camera() { # is there one, and on? 0e is the class of cameras
	grep -qsx 0e /sys/bus/usb/devices/*/bInterfaceClass
}

no_drawings='' # 1 if the glove could not be fetched
maple() { # is the glove the pointer, now or since an earlier run?
	[ -z "$no_drawings" ] &&
		{ has maple-pointer || grep -qsx 'export XCURSOR_THEME=maplestory' "$HOME/.xprofile"; }
}

has() { case " ${chosen[*]} " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

# The layout is in /etc/default/keyboard. The login screen, the desktop and the text
# consoles all read it there.
KEYBOARD=/etc/default/keyboard
LAYOUTS=/usr/share/X11/xkb/rules/base.lst
layout='' variant='' tested=''

layouts() { # "code<tab>name" of every layout and "code variant<tab>name" of every variant
	awk '/^!/ { list = $2; next }
		list == "layout" && NF && $1 != "custom" { code = $1; sub(/^ *[^ ]+ +/, ""); print code "\t" $0 }
		list == "variant" && NF { v = $1; of = $2; sub(/:$/, "", of); sub(/^ *[^ ]+ +[^ ]+ +/, ""); print of " " v "\t" $0 }' "$LAYOUTS"
}

layout_now() {
	(
		XKBLAYOUT='' XKBVARIANT=''
		if [ -r "$KEYBOARD" ]; then . "$KEYBOARD"; fi
		echo "${XKBLAYOUT:-us}${XKBVARIANT:+ $XKBVARIANT}"
	)
}

untyped() { # untyped LAYOUT VARIANT: "what it cannot type|what it types only with AltGr", of 0-9, A-Z and a-z
	local map
	local -a command=(ckbcomp -layout "$1" ${2:+-variant "$2"})
	# Its warnings are about keys without a console character; they do not matter here.
	map=$("${command[@]}" 2> /dev/null) || { "${command[@]}" > /dev/null || die "failed: ${command[*]}"; }
	awk '
		/keycode/ { # "keycode 16 = alone Shift AltGr both ...", or one line for each: "shift keycode 16 = ..."
			level = 0
			for (i = 1; i <= NF && $i != "keycode"; i++) {
				if ($i == "shift") level += 1
				else if ($i == "altgr") level += 2
				else if ($i != "plain") next
			}
			for (n = 0; n < (i > 1 ? 1 : 4) && i + 3 + n <= NF; n++) {
				code = $(i + 3 + n)
				sub(/^\+/, "", code)
				if (code ~ /^KP_[0-9]$/ && $(i + 1) < 71) code = "U+003" substr(code, 4) # not on the keypad
				if (!(code in at) || level + n < at[code]) at[code] = level + n
			}
		}
		END {
			for (n = 48; n <= 122; n++) {
				char = sprintf("%c", n)
				code = sprintf("U+%04x", n)
				if (char !~ /[0-9A-Za-z]/) continue
				if (!(code in at)) missing = missing char
				else if (at[code] > 1) altgr = altgr char
			}
			print missing "|" altgr
		}' <<< "$map"
}

set_layout() { # set_layout "CODE [VARIANT]": into layout and variant; fails and says why if it cannot be used
	local found missing altgr
	awk -F '\t' -v wanted="$1" '$1 == wanted { found = 1 } END { exit !found }' < <(layouts) || return 1
	read -r layout variant <<< "$1"
	if command -v ckbcomp > /dev/null; then # it comes with console-setup
		tested=1
		found=$(untyped "$layout" "$variant") || exit 1
		missing=${found%|*} altgr=${found#*|}
		if [ ${#missing} -gt 6 ]; then
			echo "\"$1\" cannot type $missing, so perhaps not your password. For two layouts with a key to change:"
			echo '  sudo dpkg-reconfigure keyboard-configuration'
			layout='' variant=''
			return 2
		fi
		[ -z "$missing" ] || echo "Note: \"$1\" cannot type: $missing"
		[ -z "$altgr" ] || echo "Note: \"$1\" types these only with AltGr: $altgr"
	fi
}

choose_layout() { # asks until there is a layout; fails if it stays as it is
	local answer found tries now status
	now=$(layout_now)
	for tries in 1 2 3 4 5; do
		read -r -p "Layout, like us or \"tr f\", or a part of its name to search (Enter keeps $now): " answer || die 'no answer'
		answer=$(tr -s ' :' ' ' <<< "$answer" | sed 's/^ //; s/ $//')
		if [ -z "$answer" ] || [ "$answer" = "$now" ]; then break; fi
		status=0
		set_layout "$answer" || status=$?
		[ "$status" -ne 0 ] || return 0
		[ "$status" -ne 2 ] || continue
		found=''
		[ ${#answer} -lt 2 ] || found=$(layouts | grep -iF -- "$answer") || true
		if [ -z "$found" ]; then
			echo "There is no layout \"$answer\"."
		else
			head -n 30 <<< "$found" | awk -F '\t' '{ printf "  %-20s %s\n", $1, $2 }'
			[ "$(wc -l <<< "$found")" -le 30 ] || echo '... and more; type a longer part of the name'
		fi
	done
	echo "The layout stays $now."
	return 1
}

useful() { # useful OPTION: does this computer need the question?
	local dir
	local -a services
	case $1 in
		keyboard) [ -r "$LAYOUTS" ] ;;
		maple-pointer) has desktop && ! maple ;;
		security-updates) ! apt-config dump APT::Periodic::Unattended-Upgrade | grep '"[1-9]' > /dev/null ;;
		hide-menu) [ -f /etc/default/grub ] && ! grep -rqs '^GRUB_TIMEOUT_STYLE=hidden' /etc/default/grub /etc/default/grub.d ;;
		steady-wifi)
			[ -d /etc/NetworkManager ] && [ -n "$(find /sys/class/net/*/ -maxdepth 1 -name wireless -print -quit)" ] &&
				! grep -rqs '^wifi.powersave *= *2' /etc/NetworkManager
			;;
		battery-limit)
			{ has power || [ -d /etc/tlp.d ]; } && ! grep -rqs '^STOP_CHARGE_THRESH_BAT' /etc/tlp.conf /etc/tlp.d || return 1
			for dir in $(limited_batteries); do
				[ "$(cat "$dir/charge_control_end_threshold")" -le 80 ] || return 0
			done
			return 1
			;;
		camera-off)
			{ has desktop || [ -x "$HOME/.local/bin/quick-tray" ]; } && usb_camera && ! grep -qsx off "$HOME/$CAMERA"
			;;
		history) [ ! -e "$HOME/.local/bin/file-history" ] ;;
		no-avahi | no-nfs)
			mapfile -t services < <(services_of "$1")
			[ ${#services[@]} -gt 0 ] && [ -z "$(needed_by "${services[@]}")" ] || return 1
			[ "$1" = no-nfs ] || return 0
			[ ! -e /etc/init.d/nfs-kernel-server ] &&
				! grep -qsE '^[^#]+[[:space:]]nfs4?[[:space:]]' /etc/fstab /proc/mounts
			;;
	esac
}

explain() { # explain OPTION: what it is, for the question
	local name
	case $1 in
		keyboard)
			echo "Now: $(layout_now). For the login screen, the desktop and the text consoles, so your password is"
			echo 'typed with it as well.'
			;;
		maple-pointer)
			echo 'In place of the red and black arrow on the desktop. The drawings belong to the game, so they are'
			echo 'not in this repository but fetched from github.com and rw-designer.com.'
			;;
		security-updates)
			echo 'Only security updates, once a day, with the package unattended-upgrades.'
			echo 'Without it you install them yourself. It never restarts the computer.'
			;;
		hide-menu)
			echo 'The computer starts the first entry after 1 second. F4, Shift or Esc shows the menu.'
			echo 'Say no if you choose between two systems there, for example Windows.'
			;;
		steady-wifi)
			echo 'The Wi-Fi card stays awake: steadier and quicker to answer, but it uses a little more battery.'
			;;
		battery-limit)
			echo 'A battery that is not kept full lasts more years, but each charge gives a fifth less time.'
			echo 'For a day away from the charger: quick settings, Power mode, Battery care off.'
			;;
		camera-off)
			echo 'The camera is cut off from every program when you log in; it is as if there were none. The'
			echo 'Camera tile in the quick settings turns it on. Until the login it is on.'
			;;
		history)
			echo 'Records your settings and /etc every hour, on this computer only, so that you can see what'
			echo 'changed and bring an old version back: file-history --help. It is not a backup.'
			;;
		no-avahi)
			echo 'This computer searches the network for printers with:'
			for name in $(services_of no-avahi); do
				case $name in
					avahi-daemon)
						echo '  avahi-daemon   finds printers and names like nas.local, and tells everybody in the'
						echo '                 network the name of this computer'
						;;
					cups-browsed) echo '  cups-browsed   adds the network printers that were found to your list' ;;
				esac
			done
			echo 'Say no if you use a network printer or .local names. Without it fewer programs can be'
			echo 'reached from the network. USB printers and saving as PDF do not need it.'
			;;
		no-nfs)
			echo "Running now: $(services_of no-nfs | tr '\n' ' ')"
			echo 'They are for folders of another Linux computer (NFS), and none is set up here. Without them'
			echo 'fewer programs can be reached from the network. Windows shares and USB drives do not need them.'
			;;
	esac
}

# ------------------------------------------------------------------ the lists
section() { # section FILE PART: the lines under [PART], without comments
	awk -v name="[$2]" '/^\[/ { on = ($0 == name); next } on && NF && !/^#/' "$REPO/$1"
}

packages() {
	local part
	for part in "${chosen[@]}"; do section packages.txt "$part"; done | tr -s ' ' '\n' | sort -u
}

not_installed() {
	local wanted package arch
	arch=$(dpkg --print-architecture)
	for wanted in $(packages); do # "cron|cronie": one of them is enough; the first if there is none
		for package in ${wanted//|/ }; do # it can be there for two architectures, or only for the other one
			if dpkg-query -W -f='${Architecture} ${db:Status-Status}\n' "$package" 2>/dev/null |
				grep -xE "($arch|all) installed" > /dev/null; then
				continue 2
			fi
		done
		echo "${wanted%%|*}"
	done
}

made() { # made PART: its files of the system that are not in parts.txt, because they are made here
	case $1 in
		desktop)
			names usr/local/bin/{dwm,slstatus,snixembed,dmenu,stest,xsecurelock-power} \
				usr/local/libexec/{saver-lock-plain,auth_x11_plain}
			;;
		wallpaper) echo usr/local/bin/xwinwrap ;;
		login) names etc/X11/default-display-manager usr/local/libexec/greetd/cage-pointer.so ;;
		power) echo etc/tlp.d/90-power-modes.conf ;;
		keyboard) echo "${KEYBOARD#/}" ;;
	esac
}

# ------------------------------------------------------------------ placing files
# place STAGE ROOT KEEP copies every file below STAGE to ROOT. What was there goes to
# KEEP/old; KEEP/placed has a checksum of each file, KEEP/folders the new folders.
# The icon theme alone has thousands of files, so the programs get many names at once.
checksums() { # checksums ROOT < NAMES: "checksum  name" of the files and links among them
	local file i list
	local -a links=() targets=()
	list=$(mktemp -d)
	: > "$list/files"
	while IFS= read -r file; do
		if [ -L "$1/$file" ]; then
			links+=("$file")
		elif [ -f "$1/$file" ] && [ -r "$1/$file" ]; then
			printf '%s\0' "$file"
		fi
	done > "$list/files"
	(cd "$1/" && xargs -0r sha256sum --) < "$list/files"
	if [ ${#links[@]} -gt 0 ]; then # of a link: the checksum of the path in it
		mapfile -d '' -t targets < <(cd "$1/" && printf '%s\0' "${links[@]}" | xargs -0r readlink -z --)
		mkdir "$list/links"
		for i in "${!links[@]}"; do printf '%s\n' "${targets[i]}" > "$list/links/$i"; done
		i=0
		while read -r file _; do
			printf '%s  %s\n' "$file" "${links[i]}"
			i=$((i + 1))
		done < <(cd "$list/links" && printf '%s\0' "${!links[@]}" | xargs -0r sha256sum --)
	fi
	rm -r "$list"
}

load() { # load ARRAY: "checksum  name" lines into ARRAY[name]
	local -n into=$1
	local line
	while IFS= read -r line; do into[${line:66}]=${line:0:64}; done
}

names() { # one name per line, nothing for none
	[ $# -eq 0 ] || printf '%s\n' "$@"
}

changed_files() { # changed_files STAGE ROOT: files that are missing or different there
	local file
	local -a all=()
	local -A wanted=() there=()
	mapfile -t all < <(cd "$1" && find . \( -type f -o -type l \) -printf '%P\n' | sort)
	load wanted < <(names "${all[@]}" | checksums "$1")
	load there < <(names "${all[@]}" | checksums "$2")
	for file in "${all[@]}"; do
		if [ "${wanted[$file]}" = "${there[$file]-}" ]; then
			if [ -L "$1/$file" ]; then
				[ ! -L "$2/$file" ] || continue
			elif [ ! -L "$2/$file" ]; then
				if [ -x "$1/$file" ]; then [ ! -x "$2/$file" ] || continue; else [ -x "$2/$file" ] || continue; fi
			fi
		fi
		printf '%s\n' "$file"
	done
}

new_folder() { # new_folder ROOT PATH KEEP: with its parents, remembering what was made
	[ -d "$1/$2" ] && return
	case $2 in */*) new_folder "$1" "${2%/*}" "$3" ;; esac
	mkdir "$1/$2"
	printf '%s\n' "$2" >> "$3/folders"
}

runs() { # runs STORE: the installations that were not taken back, oldest first
	[ ! -d "$1" ] || find "$1/" -mindepth 1 -maxdepth 1 -type d -name '????-??-??_??????' -printf '%f\n' | sort
}

placed_by_us() { # placed_by_us STORE [offered]: checksum and name of every file, as the last run placed it
	local run
	for run in $(runs "$1"); do
		[ ! -f "$1/$run/${2-placed}" ] || cat "$1/$run/${2-placed}"
	done | awk -v gone="$GONE" '{ name = substr($0, 67); sum[name] = $1 }
		END { for (name in sum) if (sum[name] != gone) print sum[name] "  " name }' | sort -k 2
}

begin() { # begin KEEP: a new record
	mkdir -p "$1/old"
	chmod 700 "$1"
	touch "$1/placed" "$1/folders"
}

first_run() { # first_run STORE: "run  name", the run that placed each file first
	local run
	for run in $(runs "$1"); do
		[ ! -f "$1/$run/placed" ] || sed "s/^/$run /" "$1/$run/placed"
	done | awk -v gone="$GONE" '{ name = substr($0, 85) }
		$2 == gone { delete run[name]; next }
		!(name in run) { run[name] = $1 }
		END { for (name in run) print run[name] "  " name }'
}

some() { # some NAME...: not more than ten of them, on one line
	names "${@:1:10}" | paste -s -d ' ' | tr -d '\n'
	[ $# -le 10 ] || printf ' and %d more' $(($# - 10))
}

drop_old() { # drop_old STAGE ROOT KEEP STORE: takes away what earlier versions placed and STAGE does not have
	local stage=$1 root=$2 keep=$3 store=$4 file before
	local -a missing=() going=() back=() away=()
	local -A ours=() there=() first=()
	load ours < <(placed_by_us "$store")
	for file in "${!ours[@]}"; do
		case $file in "${KEYBOARD#/}" | "$CAMERA") continue ;; esac # an answer of yours, not part of a version
		[ -e "$stage/$file" ] || [ -L "$stage/$file" ] || missing+=("$file")
	done
	[ ${#missing[@]} -gt 0 ] || return 0
	mapfile -t missing < <(names "${missing[@]}" | sort)
	begin "$keep"
	load there < <(names "${missing[@]}" | checksums "$root")
	while IFS= read -r file; do first[${file:19}]=${file:0:17}; done < <(first_run "$store")
	for file in "${missing[@]}"; do
		if [ -e "$root/$file" ] || [ -L "$root/$file" ]; then
			if [ "${there[$file]-}" != "${ours[$file]}" ]; then
				echo "The new version has no $root/$file, but you changed it, so it stays."
				continue
			fi
			going+=("$file")
			before=$store/${first[$file]}/old/$file
			if [ -e "$before" ] || [ -L "$before" ]; then back+=("$file"); else away+=("$file"); fi
		fi
		printf '%s  %s\n' "$GONE" "$file" >> "$keep/placed"
	done
	[ ${#going[@]} -gt 0 ] || return 0
	(cd "$root/" && printf '%s\0' "${going[@]}" | xargs -0r cp -a --parents -t "$keep/old" --)
	if [ ${#away[@]} -gt 0 ]; then
		echo "Not in the new version any more, so removed from $root/: $(some "${away[@]}")"
		(cd "$root/" && printf '%s\0' "${away[@]}" | xargs -0r rm -f --)
	fi
	if [ ${#back[@]} -gt 0 ]; then
		echo "Not in the new version any more, so the files of before are back in $root/: $(some "${back[@]}")"
		for file in "${back[@]}"; do
			cp -a "$store/${first[$file]}/old/$file" "$root/$file.new-$$"
			mv -fT "$root/$file.new-$$" "$root/$file"
		done
		names "${back[@]}" | checksums "$root" > "$keep/back"
	fi
}

keep_changed() { # keep_changed STAGE ROOT KEEP STORE: takes the files that you changed out of STAGE
	local stage=$1 root=$2 keep=$3 file
	local -a differ=()
	local -A ours=() offered=() wanted=() there=()
	mapfile -t differ < <(changed_files "$stage" "$root")
	load ours < <(placed_by_us "$4")
	load offered < <(placed_by_us "$4" offered)
	load wanted < <(names "${differ[@]}" | checksums "$stage")
	load there < <(names "${differ[@]}" | checksums "$root")
	for file in "${differ[@]}"; do
		[ -n "${ours[$file]-}" ] && [ -n "${there[$file]-}" ] || continue
		case ${there[$file]} in "${ours[$file]}" | "${offered[$file]-}") continue ;; esac
		if [ "${wanted[$file]}" = "${ours[$file]}" ] || [ "${wanted[$file]}" = "${offered[$file]-}" ]; then
			rm "$stage/$file" # only you changed it, or you know the new version already
		else
			mkdir -p "$keep/new/$(dirname "$file")"
			mv "$stage/$file" "$keep/new/$file"
			printf '%s  %s\n' "${wanted[$file]}" "$file" >> "$keep/offered"
			echo "You changed $root/$file, so it stays. The new version: $keep/new/$file"
		fi
	done
}

place() {
	local stage=$1 root=$2 keep=$3 file
	local -a differ=() replaced=() added=()
	begin "$keep"
	mapfile -t differ < <(changed_files "$stage" "$root")
	for file in "${differ[@]}"; do
		if [ -L "$root/$file" ]; then
			replaced+=("$file")
		elif [ -d "$root/$file" ]; then
			die "$root/$file is a folder"
		elif [ -e "$root/$file" ]; then
			replaced+=("$file")
		else
			added+=("$file")
		fi
	done
	# First everything that undo needs, then the files.
	if [ ${#replaced[@]} -gt 0 ]; then
		(cd "$root/" && printf '%s\0' "${replaced[@]}" | xargs -0r cp -a --parents -t "$keep/old" --)
	fi
	names "${differ[@]}" | checksums "$stage" >> "$keep/placed"
	if [ ${#added[@]} -gt 0 ]; then
		for file in "${added[@]}"; do
			case $file in */*) new_folder "$root" "${file%/*}" "$keep" ;; esac
		done
		(cd "$stage" && printf '%s\0' "${added[@]}" | xargs -0r cp -P --preserve=mode --parents -t "$root/" --)
	fi
	for file in "${replaced[@]}"; do
		# The new file takes the name; a program that runs keeps its old one.
		cp -P --preserve=mode "$stage/$file" "$root/$file.new-$$"
		mv -fT "$root/$file.new-$$" "$root/$file"
	done
}

take_back() { # take_back ROOT KEEP: fails if a file could not be put back; it can be run again then
	local root=$1 keep=$2 file now before failed=''
	local -a all=() added=()
	local -A placed=() there=() old=()
	[ -f "$keep/folders" ] || return 0 # it stopped before the first file
	load placed < "$keep/placed"
	mapfile -t all < <(names "${!placed[@]}" | sort)
	load there < <(names "${all[@]}" | checksums "$root")
	load old < <(names "${all[@]}" | checksums "$keep/old")
	[ ! -f "$keep/back" ] || load placed < "$keep/back" # an update put the files of before back
	for file in "${all[@]}"; do
		before=''
		if [ -e "$keep/old/$file" ] || [ -L "$keep/old/$file" ]; then before=1; fi
		[ -n "$before" ] || [ "${placed[$file]}" != "$GONE" ] || continue # this run did nothing with it
		if [ -d "$root/$file" ] && [ ! -L "$root/$file" ]; then
			echo "$root/$file is a folder now, so it stays"
			failed=1
			continue
		fi
		now=${there[$file]-}
		if [ -z "$now" ] && { [ -e "$root/$file" ] || [ -L "$root/$file" ]; }; then now='not readable'; fi
		case $now in
			'' | "${placed[$file]}" | "${old[$file]-}") ;;
			*)
				if ! mkdir -p "$keep/changed/$(dirname "$file")" || ! cp -a --backup=numbered "$root/$file" "$keep/changed/$file"; then
					echo "$root/$file: you changed it and your version could not be kept, so it stays"
					failed=1
					continue
				fi
				echo "You changed $root/$file after the installation; your version is kept."
				;;
		esac
		if [ -z "$before" ]; then
			added+=("$root/$file")
		elif ! mkdir -p "$(dirname "$root/$file")" || ! cp -a "$keep/old/$file" "$root/$file.new-$$" ||
			! mv -fT "$root/$file.new-$$" "$root/$file"; then
			rm -f "$root/$file.new-$$"
			echo "$root/$file could not be put back; the version of before is $keep/old/$file"
			failed=1
		fi
	done
	[ ${#added[@]} -eq 0 ] || printf '%s\0' "${added[@]}" | xargs -0r rm -f -- || failed=1
	tac "$keep/folders" | while IFS= read -r file; do
		rm -rf "$root/$file/__pycache__" # Python's own copies of what was there
		rmdir "$root/$file" 2>/dev/null || [ ! -d "$root/$file" ] || echo "not empty, left in place: $root/$file"
	done
	[ -z "$failed" ]
}

# ------------------------------------------------------------------ as root
# The greetd package starts its login screen while it is being installed and would
# switch away from this console. Debian's policy-rc.d holds it back until the restart.
root_packages() { # APT OPTIONS AND PACKAGES...
	local policy=/usr/sbin/policy-rc.d word
	local -a options=() alone=() others=()
	for word; do
		case $word in
			-*) options+=("$word") ;;
			cron | unattended-upgrades) alone+=("$word") ;; # they recommend a mail server
			*) others+=("$word") ;;
		esac
	done
	if [ ! -e "$policy" ] && ! pgrep -x greetd > /dev/null; then
		trap 'rm -f /usr/sbin/policy-rc.d' EXIT
		printf '#!/bin/sh\n[ "$1" != greetd ] || exit 101\n' > "$policy"
		chmod 755 "$policy"
	fi
	apt-get update
	if [ ${#alone[@]} -gt 0 ]; then apt-get install --no-install-recommends "${options[@]}" "${alone[@]}"; fi
	if [ ${#others[@]} -gt 0 ]; then apt-get install "${options[@]}" "${others[@]}"; fi
}

apply_placed() { # KEEP: what has to run after some files came or went
	if grep -q ' etc/default/keyboard$' "$1/placed" && command -v setupcon > /dev/null; then
		# The text consoles use a prepared copy, made again only if this file is newer.
		if [ -e "$KEYBOARD" ]; then touch "$KEYBOARD"; fi
		echo 'Preparing the layout for the text consoles. A warning about the keysym "none" means a key'
		echo 'without a character there: xkb-data uses that word and the console tool does not know it.'
		setupcon --save-only || echo 'They get the layout at the next start.'
		if grep -qsE '^[[:space:]]*[^#[:space:]]' /etc/crypttab; then
			echo 'The password of an encrypted disk keeps the old layout until: sudo update-initramfs -u'
		fi
	fi
	if grep -q ' etc/default/grub.d/' "$1/placed"; then try update-grub; fi
	if grep -q ' etc/insserv/overrides/' "$1/placed" && [ -e /etc/init.d/unattended-upgrades ]; then
		try update-rc.d unattended-upgrades defaults
	fi
}

removed_services() { # removed_services KEEP: those whose start script went with an update
	sed -n "s#^$GONE  etc/init\.d/##p" "$1/placed"
}

root_install() { # UPDATING(all, some or empty) STAGE KEEP USER PART...
	local updating=$1 stage=$2 keep=$3 user=$4 part name dir
	shift 4
	mkdir -p "$keep"
	[ "$updating" != all ] || drop_old "$stage" '' "$keep" "$SYSTEM"
	[ -z "$updating" ] || keep_changed "$stage" '' "$keep" "$SYSTEM"
	place "$stage" '' "$keep"
	for name in $(removed_services "$keep"); do try update-rc.d "$name" remove; done
	mkdir -p "$stage/etc/init.d" # not every part has a start script
	for name in $(find "$stage/etc/init.d" -type f -printf '%f\n'); do
		[ -n "$(find /etc/rc?.d -name "[SK]??$name" -print -quit)" ] || echo "$name" >> "$keep/services"
		update-rc.d "$name" defaults
	done
	for part; do
		case $part in
			wallpaper | login)
				# The user's programs leave here what these screens show: the picture, the colours
				# and the speed of the pointer.
				for name in login-screen lock-screen; do
					[ -d "/usr/local/share/$name" ] || echo "usr/local/share/$name" >> "$keep/folders"
					install -d -o "$user" -g "$(id -gn "$user")" "/usr/local/share/$name"
				done
				;;
			system)
				# One setting that this kernel does not take, perhaps not ours, is no reason to stop.
				sysctl -q --system || echo 'sysctl could not set all of it; it tries again at every start.'
				;;
			battery-limit | no-avahi | no-nfs)
				[ -z "$updating" ] || continue # you have it now as you want it
				;;&
			battery-limit)
				for dir in $(limited_batteries); do
					for name in end start; do # in this order, so that the start is never above the end
						name=$dir/charge_control_${name}_threshold
						[ ! -e "$name" ] || echo "$(cat "$name") $name" >> "$keep/battery"
					done
				done
				[ ! -e "/$LIMIT" ] || cp -a "/$LIMIT" "$keep/charge-limit.conf"
				/usr/local/libexec/charge-limit 80 || echo 'The battery limit is not set.'
				;;
			no-avahi | no-nfs)
				for name in $(services_of "$part"); do
					echo "$name" >> "$keep/turned-off"
					service "$name" stop || echo "$name did not stop; it stays off after a restart"
					update-rc.d "$name" disable
				done
				;;
		esac
	done
	apply_placed "$keep"
}

kept() { # kept KEEP: where take_back put the files that you had changed
	[ ! -d "$1/changed" ] || echo "What you had changed is in $1/changed"
}

root_undo() { # KEEP; exits with 3 if a file could not be put back
	local name limit failed='' switch=usr/local/libexec/charge-limit
	[ -d "$1" ] || return 0 # it stopped before the system files
	if grep -qs '^STOP.*=80$' "/$LIMIT" && [ ! -f "$1/battery" ] && grep -qs " $switch\$" "$1/placed" && [ ! -e "$1/old/$switch" ]; then
		# The program that could switch it off again goes.
		try "/$switch" 100
		rm -f "/$LIMIT"
		echo 'Battery care is off: the battery charges to 100 % again.'
	fi
	# login_pointer.py writes them at every login; pictures and colours beside them are your own choice.
	if grep -qsx usr/local/share/login-screen "$1/folders"; then rm -f /usr/local/share/login-screen/pointer /usr/local/share/login-screen/keyboard; fi
	take_back '' "$1" || failed=1
	if [ -f "$1/battery" ]; then
		rm -f "/$LIMIT"
		[ ! -e "$1/charge-limit.conf" ] || try cp -a "$1/charge-limit.conf" "/$LIMIT"
		while read -r limit name; do
			echo "$limit" > "$name" || echo "The limit of before, $limit, could not be set in $name"
		done < "$1/battery"
	fi
	if [ -f "$1/services" ]; then
		while IFS= read -r name; do
			[ -e "/etc/init.d/$name" ] || try update-rc.d "$name" remove
		done < "$1/services"
	fi
	if [ -f "$1/placed" ]; then
		for name in $(removed_services "$1"); do
			[ ! -e "/etc/init.d/$name" ] || try update-rc.d "$name" defaults
		done
		apply_placed "$1"
	fi
	if [ -f "$1/turned-off" ]; then
		for name in $(tac "$1/turned-off"); do
			[ -x "/etc/init.d/$name" ] || continue
			try update-rc.d "$name" enable
			service "$name" start || echo "$name did not start; it is on again after a restart"
		done
	fi
	if [ -n "$failed" ]; then
		kept "$1"
		exit 3
	fi
	root_finish "$1"
}

root_finish() { # KEEP: it counts as taken back
	[ -d "$1" ] || return 0
	mv "$1" "$1.undone"
	kept "$1.undone"
}

# ------------------------------------------------------------------ undo
font_cache() { # not every computer has fonts
	if command -v fc-cache > /dev/null; then try fc-cache; fi
}

undo() {
	local last parts lines status=0
	last=$(runs "$MINE" | tail -n 1)
	[ -n "$last" ] || die 'there is nothing to take back'
	parts=$(cat "$MINE/$last/parts" 2>/dev/null) || parts='parts not recorded'
	if [ -n "$dry" ]; then
		echo "That would take back the installation of ${last/_/ }: $parts"
		exit
	fi
	echo "Taking back the installation of ${last/_/ }: $parts. Packages stay installed."
	[ -n "$yes" ] || ask 'Continue?' y || exit 1
	sudo bash "$REPO/install.sh" as-root root_undo "$SYSTEM/$last" || status=$?
	case $status in 0 | 3) ;; *) die 'the files of the system were not taken back, so yours stay as well' ;; esac
	take_back "$HOME" "$MINE/$last" || status=3
	if [ -e "$MINE/$last/hourly" ]; then
		lines=$(crontab -l) || lines='' # it says why, for example that there is none
		if grep -qxF "$HOURLY" <<< "$lines"; then
			{ grep -vxF "$HOURLY" <<< "$lines" || true; } | crontab - ||
				echo "Remove this line yourself, with crontab -e: $HOURLY"
		fi
		echo 'The history itself is still there: ~/.local/share/file-history'
	fi
	font_cache
	if [ "$status" -eq 3 ]; then
		kept "$MINE/$last"
		printf '\nNot every file could be put back, see above. If you can repair that, do it and run this again.\n'
		[ -z "$yes" ] && ask 'Or is it finished without them?' n || exit 1
		sudo bash "$REPO/install.sh" as-root root_finish "$SYSTEM/$last"
	fi
	mv "$MINE/$last" "$MINE/$last.undone"
	kept "$MINE/$last.undone"
	if grep -q . "$MINE/$last.undone/packages" 2>/dev/null; then
		printf '\nThese packages came with it. To remove them as well:\n'
		echo "  sudo apt remove $(cat "$MINE/$last.undone/packages")" | fold -s -w 100
		if grep -qw greetd "$MINE/$last.undone/packages" && [ ! -e /etc/X11/default-display-manager ]; then
			echo 'While greetd stays, it shows a plain text login on console 7.'
		fi
		if grep -qw unattended-upgrades "$MINE/$last.undone/packages"; then
			echo 'While unattended-upgrades stays, it goes on installing security updates.'
		fi
	fi
	printf '\nDone. The change is complete after a restart.\n'
}

# ------------------------------------------------------------------ update
installed_parts() { # what the runs so far installed
	local run
	for run in $(runs "$MINE"); do
		[ ! -f "$MINE/$run/parts" ] || tr ' ' '\n' < "$MINE/$run/parts"
	done | sed 's/=.*//' | sort -u
}

all_recorded() { # the first version of this script did not write down the parts
	local run
	for run in $(runs "$MINE"); do [ -f "$MINE/$run/parts" ] || return 1; done
}

need_parts() {
	[ -n "$(runs "$MINE")" ] || die 'nothing is installed yet'
	[ -n "$(installed_parts)" ] ||
		die "an older version of this script did the installation and did not write down the parts; install them once more: $0 PART..."
}

last_run() { # last_run PART: the last installation with it
	local run
	for run in $(runs "$MINE"); do
		if grep -qsE "(^| )$1([= ]|\$)" "$MINE/$run/parts"; then echo "$run"; fi
	done | tail -n 1
}

same_again() { # same_again PART...: the words that install them once more, with the answers of the last time
	local part
	for part; do
		tr ' ' '\n' < "$MINE/$(last_run "$part")/parts" | grep -E "^$part(=|\$)"
	done | paste -s -d ' '
}

halfway() { # halfway install|update: the parts whose last run was one and stopped before its end
	local part last kind
	for part in $(installed_parts); do
		last=$MINE/$(last_run "$part")
		kind=install
		[ ! -e "$last/update" ] || kind=update
		[ -e "$last/done" ] || [ "$kind" != "$1" ] || echo "$part"
	done
}

update() { # gets the new version of this repository; the new script goes on with "updated"
	need_parts
	[ -e "$REPO/.git" ] || die 'this copy did not come from git clone, so it cannot get a new version'
	step 'Looking for a new version'
	git -C "$REPO" fetch -q
	git -C "$REPO" --no-pager log --reverse --format='  %ad  %s' --date=short 'HEAD..@{upstream}'
	if [ -n "$dry" ]; then
		echo 'These changes would come.'
		exit
	fi
	git -C "$REPO" merge -q --ff-only '@{upstream}' ||
		die "you changed files of this copy, so git cannot bring it up to date: git -C $REPO status"
	exec bash "$REPO/install.sh" ${yes:+--yes} updated
}

# ------------------------------------------------------------------ check
problem() {
	printf '  PROBLEM  %s\n' "$*"
}

later() {
	printf '  later    %s\n' "$*"
}

check_files() { # check_files ROOT STORE
	local file
	local -a all=()
	local -A ours=() there=()
	load ours < <(placed_by_us "$2")
	mapfile -t all < <(names "${!ours[@]}" | sort)
	load there < <(names "${all[@]}" | checksums "$1")
	for file in "${all[@]}"; do
		if [ -z "${there[$file]-}" ]; then
			problem "$1/$file is missing"
		elif [ "${there[$file]}" != "${ours[$file]}" ]; then
			echo "  changed  $1/$file"
		fi
	done
}

root_check() { # PART...
	local part name file key want
	check_files '' "$SYSTEM"
	for name in $(placed_by_us "$SYSTEM" | sed -n 's#^.\{66\}etc/init\.d/##p'); do
		if grep -qs '^# Default-Start: *[S0-9]' "/etc/init.d/$name" && [ -z "$(starting "$name")" ]; then
			problem "$name does not start with the computer: update-rc.d $name enable"
		fi
	done
	for part; do
		case $part in
			desktop)
				for file in $(placed_by_us "$SYSTEM" | sed -n 's#^.\{66\}usr/local/\(bin\|libexec\)/#/usr/local/\1/#p'); do
					[ -f "$file" ] || continue # said already
					if [ "$(head -c 4 "$file" | tail -c 3)" = ELF ] && ldd "$file" | grep 'not found' > /dev/null; then
						problem "$file needs a library that is missing: ldd $file"
					fi
				done
				;;
			login)
				[ "$(cat /etc/X11/default-display-manager)" = /usr/sbin/greetd ] || problem 'another login manager is set'
				[ -n "$(starting greetd)" ] || problem 'greetd does not start with the computer'
				pgrep -x greetd > /dev/null || later 'greetd starts with the next restart'
				;;
			power) [ -n "$(starting tlp)" ] || problem 'TLP does not start with the computer' ;;
			system)
				grep -q '^/dev/zram' /proc/swaps || problem 'the zram swap is off: service zram-swap start'
				for file in $(placed_by_us "$SYSTEM" | sed -n 's#^.\{66\}etc/sysctl\.d/#/etc/sysctl.d/#p'); do
					while IFS='=' read -r key want; do
						key=$(xargs <<< "$key")
						want=$(xargs <<< "$want")
						case $key in
							*\**) continue ;;         # a pattern for many names
							-*) key=${key#-} ;;       # may be missing in this kernel
							*) [ -e "/proc/sys/${key//.//}" ] || problem "this kernel has no $key" ;;
						esac
						[ -e "/proc/sys/${key//.//}" ] || continue
						[ "$(sysctl -n "$key" | xargs)" = "$want" ] || problem "$key is $(sysctl -n "$key"), not $want"
					done < <(grep -vE '^[[:space:]]*([#;]|$)' "$file")
				done
				;;
			firewall)
				# Another program, Docker for example, can have tables of its own.
				nft list tables | grep -x 'table inet expertbook_host' > /dev/null ||
					problem 'the firewall is not loaded: service host-firewall start'
				;;
			grub)
				if ! grep -q 'terminal_output gfxterm' /boot/grub/grub.cfg; then
					echo '  note     the boot menu of this computer is text only (GRUB_TERMINAL), so it has no theme'
				elif ! grep -q '^[[:space:]]*set theme=' /boot/grub/grub.cfg; then
					problem 'the menu has no theme: update-grub'
				fi
				;;
			hide-menu) grep -q 'timeout_style=hidden' /boot/grub/grub.cfg || problem 'the menu is not hidden: update-grub' ;;
			security-updates)
				apt-config dump APT::Periodic::Unattended-Upgrade | grep '"[1-9]' > /dev/null || problem 'the daily updates are off'
				;;
			battery-limit)
				if [ ! -f "/$LIMIT" ]; then
					problem 'no charge limit is set: sudo /usr/local/libexec/charge-limit 80'
					continue
				fi
				want=$(sed -n 's/^STOP_CHARGE_THRESH_BAT0=//p' "/$LIMIT")
				for file in $(limited_batteries); do
					[ "$(cat "$file/charge_control_end_threshold")" = "$want" ] || problem "$file does not stop at $want %: tlp start"
				done
				;;
			no-avahi | no-nfs)
				for name in $(services_of "$part"); do echo "  changed  $name starts with the computer again"; done
				;;
		esac
	done
}

check() {
	local report list
	need_parts
	mapfile -t chosen < <(installed_parts)
	echo "Checking: ${chosen[*]}"
	report=$(
		mapfile -t list < <(halfway install)
		[ ${#list[@]} -eq 0 ] || problem "an installation stopped before its end; run it again: $0 $(same_again "${list[@]}")"
		[ -z "$(halfway update)" ] || problem "an update stopped before its end; run it again: $0 update"
		check_files "$HOME" "$MINE"
		for package in $(not_installed); do problem "the package $package is not installed"; done
		if has history && ! crontab -l | grep -xF "$HOURLY" > /dev/null; then problem 'the hourly record is not in crontab -l'; fi
		if has camera-off && grep -qsx off "$HOME/$CAMERA" && [ ! -e /run/camera-off ] && usb_camera; then
			later 'the camera goes off at the next login'
		fi
		sudo bash "$REPO/install.sh" as-root root_check "${chosen[@]}" ||
			problem 'the files and services of the system were not all checked, see the message about that'
	)
	[ -z "$report" ] || printf '%s\n' "$report"
	if grep -q '^  changed ' <<< "$report"; then
		echo '"changed": you or a program did that after the installation. That is not a fault.'
	fi
	if grep -q '^  PROBLEM ' <<< "$report"; then
		if [ -z "$(halfway install; halfway update)" ] &&
			[ "$(stat -c %Y "$MINE/$(runs "$MINE" | tail -n 1)")" -gt "$(awk '$1 == "btime" { print $2 }' /proc/stat)" ]; then
			echo 'You have not restarted since the installation. Do that first; some of it may be gone then.'
		fi
		echo "$(grep -c '^  PROBLEM ' <<< "$report") problem(s)."
		if grep -q ' is missing$' <<< "$report"; then
			echo "Missing files come back with: $0 $(same_again "${chosen[@]}")"
			if grep -q '^  changed ' <<< "$report"; then
				echo 'That replaces the files that you changed as well; your versions are kept.'
			fi
		fi
		exit 1
	fi
	echo 'No problems.'
}

# ------------------------------------------------------------------ space
space() { # says how much is needed and fails if a disk has too little; for the packages in "missing"
	# The packages that apt would remove go to "leaving".
	local installed=0 download=0 list where kb free disk short=''
	local -A need=() at=()
	if [ ${#missing[@]} -gt 0 ]; then
		if list=$(apt-get -s install "${missing[@]}" 2>&1); then
			read -r installed download < <(
				awk '$1 == "Inst" { v = $0; sub(/^[^(]*\(/, "", v); sub(/ .*/, "", v); print $2 "=" v }' <<< "$list" |
					xargs -r apt-cache show --no-all-versions |
					awk '$1 == "Installed-Size:" { i += $2 } $1 == "Size:" { d += $2 } END { printf "%d %d\n", i, d / 1024 }')
			echo "Space: $((download / 1024)) MB to download, $((installed / 1024)) MB on the disk for the packages"
			leaving=$(awk '$1 == "Remv" { print $2 }' <<< "$list" | paste -s -d ' ')
			[ -z "$leaving" ] || echo "Packages that have to go, because they do not fit with the new ones: $leaving"
		else
			echo 'Space: not known before "apt update"'
		fi
	fi
	while read -r where kb; do
		while [ ! -e "$where" ]; do where=$(dirname "$where"); done
		disk=$(stat -c %d "$where")
		need[$disk]=$((${need[$disk]-0} + kb))
		at[$disk]=$where
	done <<-EOF
		/usr $((installed + $(du -sk "$stage/system" | cut -f 1)))
		/var/cache/apt/archives $download
		$HOME $(du -sk "$stage/home" | cut -f 1)
		$work 100000
	EOF
	for disk in "${!need[@]}"; do
		free=$(df -k --output=avail "${at[$disk]}" | tail -n 1)
		if [ "$free" -lt $((${need[$disk]} + 200000)) ]; then
			echo "Too little space at ${at[$disk]}: $((free / 1024)) MB free, $((${need[$disk]} / 1024 + 195)) MB needed"
			short=1
		fi
	done
	[ -z "$short" ]
}

# ------------------------------------------------------------------ building the files to place
stage_part() { # stage_part PART STAGE
	local line path target
	section parts.txt "$1" | while IFS= read -r line; do
		path=${line%% -> *}
		target=${line##* -> }
		[ -e "$REPO/$path" ] || die "$path is missing in this copy"
		mkdir -p "$2/$(dirname "$target")"
		cp -R "$REPO/$path" "$2/$(dirname "$target")/"
		[ "${path##*/}" = "${target##*/}" ] || mv "$2/$(dirname "$target")/${path##*/}" "$2/$target"
	done
}

build() { # build STAGE WORK PART...
	local stage=$1 work=$2 part
	shift 2
	for part; do
		case $part in
			desktop)
				step 'Building dwm, its bar, dmenu and the lock screen'
				cp -R "$REPO/src/dwm" "$REPO/src/slstatus" "$REPO/src/snixembed" "$REPO/src/dmenu" \
					"$REPO/src/lock-plain" "$REPO/src/lock-core" "$REPO/src/upstream" "$work/"
				quietly make -C "$work/dwm"
				quietly sh "$work/dmenu/build.sh"
				quietly sh "$work/lock-plain/build.sh"
				quietly sh "$work/lock-core/build.sh"
				quietly sh "$work/slstatus/build.sh"
				quietly sh "$work/snixembed/build.sh"
				install -D -m 755 -t "$stage/system/usr/local/bin" "$work/dwm/dwm" "$work/slstatus/slstatus" \
					"$work/snixembed/snixembed" "$work/dmenu/dmenu" "$work/dmenu/stest" \
					"$work/lock-core/xsecurelock-power"
				install -D -m 755 -t "$stage/system/usr/local/libexec" \
					"$work/lock-plain/saver-lock-plain" "$work/lock-plain/auth_x11_plain"
				mkdir -p "$stage/home/.local/share/icons"
				tar -C "$stage/home/.local/share/icons" -xf "$REPO/icons/breeze-dark-white.tar.xz"
				;;
			wallpaper)
				step 'Building xwinwrap'
				mkdir -p "$stage/system/usr/local/bin"
				quietly cc -O2 -o "$stage/system/usr/local/bin/xwinwrap" "$REPO/src/xwinwrap/xwinwrap.c" \
					-lX11 -lXext -lXrender
				;;
			power)
				mkdir -p "$stage/system/etc/tlp.d"
				{
					echo '# The power modes of the quick settings (Super+P): turbo boost only in the mode Turbo.'
					echo 'CPU_BOOST_ON_AC=0'
					echo 'CPU_BOOST_ON_BAT=0'
				} > "$stage/system/etc/tlp.d/90-power-modes.conf"
				;;
			keyboard)
				[ -z "$updating" ] || continue
				[ -n "$tested" ] || set_layout "$layout${variant:+ $variant}" || exit 1
				mkdir -p "$stage/system/etc/default"
				{
					if [ -r "$KEYBOARD" ]; then
						grep -vE '^[[:space:]]*XKB(LAYOUT|VARIANT)=' "$KEYBOARD" || true
					else
						printf 'XKBMODEL="pc105"\nXKBOPTIONS=""\nBACKSPACE="guess"\n'
					fi
					printf 'XKBLAYOUT="%s"\nXKBVARIANT="%s"\n' "$layout" "$variant"
				} > "$stage/system$KEYBOARD"
				;;
			maple-pointer)
				step 'Fetching the drawings of the pointer'
				if ! python3 -I "$REPO/src/cursor-maplestory/build.py" "$stage/home/$MAPLE"; then
					echo 'That did not work, the rest goes on.'
					rm -rf "${stage:?}/home/$MAPLE"
					if [ -d "$HOME/$MAPLE" ]; then
						cp -R "$HOME/$MAPLE" "$stage/home/$MAPLE"
					else
						no_drawings=1
					fi
				fi
				;;
			camera-off)
				[ -z "$updating" ] || continue
				mkdir -p "$stage/home/${CAMERA%/*}"
				echo off > "$stage/home/$CAMERA"
				;;
			login)
				step 'Building the pointer speed of the login screen'
				cp -R "$REPO/src/cage-pointer" "$work/"
				quietly sh "$work/cage-pointer/build.sh"
				install -D -m 755 -t "$stage/system/usr/local/libexec/greetd" "$work/cage-pointer/build/cage-pointer.so"
				mkdir -p "$stage/system/etc/X11"
				echo /usr/sbin/greetd > "$stage/system/etc/X11/default-display-manager"
				;;
		esac
	done
	# TLP has a switch of its own for the Wi-Fi card, and on battery it saves power.
	if { has steady-wifi || { has power && [ -e /etc/NetworkManager/conf.d/wifi-powersave-off.conf ]; }; } &&
		{ has power || has battery-limit || [ -d /etc/tlp.d ]; }; then
		mkdir -p "$stage/system/etc/tlp.d"
		{
			echo '# As in /etc/NetworkManager/conf.d/wifi-powersave-off.conf.'
			echo 'WIFI_PWR_ON_AC=off'
			echo 'WIFI_PWR_ON_BAT=off'
		} > "$stage/system/etc/tlp.d/90-steady-wifi.conf"
	fi
}

other_logins() { # what a login on this computer goes through besides the password of pam_unix
	sed -n 's,^[^#]*[[:space:]/]\(pam_[a-z0-9_]*\)\.so.*,\1,p' /etc/pam.d/common-auth 2>/dev/null | sort -u |
		grep -vxE 'pam_(unix|deny|permit|cap|group|nologin|faildelay|fprintd|gnome_keyring|kwallet5?)' | paste -s -d ' ' || true
}

finish_stage() { # the user name, the logins, the dunst settings, and the rights git does not keep
	local user group others file names version
	user=$(id -un)
	group=$(id -gn)
	# not $USER, which scripts use
	{ grep -rlIZw USER "$1" || true; } |
		xargs -0r sed -E -i "s#/home/USER\b#$HOME#g; s#^( *su) USER USER\$#\1 $user $group#; s#(^|[^\${A-Za-z0-9_])USER\b#\1$user#g"
	# The login and lock screens ask pam_unix themselves: a wrong password then costs half a second.
	# That is not enough for an account from a server, an encrypted home folder or a second factor.
	others=$(other_logins)
	for file in "$1"/system/etc/pam.d/{greetd,dwm-fingerprint}; do
		[ -n "$others" ] && [ -f "$file" ] || continue
		sed -i "/^auth .*pam_unix\.so/c\\
# This computer has more than pam_unix for logins ($others), so all of common-auth:\\
@include common-auth
			/^auth requisite pam_deny\.so/d; /^auth required pam_permit\.so/d" "$file"
	done
	# Devuan's own dunst does not know the countdown of src/dunst-countdown.
	if [ -f "$1/home/.config/dunst/dunstrc" ] && [ ! -x "$HOME/.local/bin/dunst" ]; then
		sed -i '/^ *countdown_bar/d; /^ *pause_on_mouse_over/d' "$1/home/.config/dunst/dunstrc"
	fi
	# In fastfetch before 2.50, which Devuan 6 has, the parts of a bar had other names.
	version=$(dpkg-query -W -f='${Version}' fastfetch 2>/dev/null) || version=
	if [ -f "$1/home/.config/fastfetch/config.jsonc" ] && dpkg --compare-versions "${version:-2.40}" lt 2.50; then
		sed -i 's/"char": { "elapsed": \("[^"]*"\), "total": \("[^"]*"\) }/"charElapsed": \1, "charTotal": \2/
			s/"border": { "left": \("[^"]*"\), "right": \("[^"]*"\) }/"borderLeft": \1, "borderRight": \2/' \
			"$1/home/.config/fastfetch/config.jsonc"
	fi
	# This runs again after the building, when it is known whether there is a glove.
	if [ -f "$1/home/.xprofile" ]; then
		names='s/maplestory/red-and-black/; s/^\(URxvt\.pointerColor: *\)#ffffff/\1#ff0000/'
		! maple || names='s/red-and-black/maplestory/; s/^\(URxvt\.pointerColor: *\)#ff0000/\1#ffffff/'
		sed -i "$names" "$1"/home/{.Xresources,.xprofile,.gtkrc-2.0,.icons/default/index.theme} \
			"$1"/home/.config/{gtk-3.0/settings.ini,gtk-4.0/settings.ini,xsettingsd/xsettingsd.conf}
	fi
	find "$1" -type f -perm /111 -exec chmod 755 {} +
	find "$1" -type f ! -perm /111 -exec chmod 644 {} +
	if [ -d "$1/system/etc/sudoers.d" ]; then
		chmod 440 "$1"/system/etc/sudoers.d/*
	fi
}

# ------------------------------------------------------------------ start
if [ "${1-}" = as-root ]; then
	case $2 in root_packages | root_install | root_undo | root_finish | root_check) "${@:2}" ;; esac
	exit
fi

yes='' dry='' chosen=() words=()
for word; do
	case $word in
		--yes) yes=1 ;;
		--dry-run) dry=1 ;;
		-h | --help) sed -n '2,/^set /{/^#/s/^# \{0,1\}//p}' "$0"; exit ;;
		-*) die "unknown option $word; see --help" ;;
		keyboard=*)
			answer=$(tr ':' ' ' <<< "${word#*=}")
			status=0
			set_layout "$answer" || status=$?
			[ "$status" -ne 2 ] || exit 1
			[ "$status" -eq 0 ] || die "there is no layout \"$answer\"; see $LAYOUTS"
			words+=(keyboard)
			;;
		*) words+=("$word") ;;
	esac
done

[ "$(id -u)" -ne 0 ] || die 'run it as your own user; it asks for sudo when it needs it'
[ "$(dpkg --print-architecture 2>/dev/null)" = amd64 ] || die 'the compiled programs are for amd64'
case $(cat /etc/devuan_version 2>/dev/null) in
	excalibur* | 6*) ;;
	*) die 'made for Devuan 6 (excalibur); on another system take the files by hand, see README.md' ;;
esac
[ ! -d /run/systemd/system ] || die 'made for sysvinit; this system runs systemd'
command -v sudo > /dev/null ||
	die "sudo is missing. As root: apt install sudo && adduser $(id -un) sudo, then log in again"

updating=''
case ${words[*]-} in
	undo) undo; exit ;;
	check) check; exit ;;
	update) update ;;
	updated)
		updating=some
		! all_recorded || updating=all # else a file could belong to a part that was not written down
		mapfile -t words < <(halfway install)
		[ ${#words[@]} -eq 0 ] ||
			die "an installation stopped before its end; finish it first: $0 $(same_again "${words[@]}"), and then: $0 update"
		mapfile -t words < <(installed_parts)
		recorded=$(same_again "${words[@]}")
		head=$(git -C "$REPO" rev-parse HEAD)
		behind=$(halfway update)
		for word in "${words[@]}"; do
			[ "$(cat "$MINE/$(last_run "$word")/version" 2>/dev/null)" = "$head" ] || behind=1
		done
		if [ -z "$behind" ]; then
			echo 'The newest version is installed.'
			exit
		fi
		;;
esac

for word in "${words[@]}"; do
	case " ${PARTS[*]} ${OPTIONS[*]} " in
		*" $word "*) ;;
		*) die "there is no part called $word; see --help" ;;
	esac
done
for part in "${PARTS[@]}" "${OPTIONS[@]}"; do
	if [ ${#words[@]} -gt 0 ]; then
		case " ${words[*]} " in *" $part "*) chosen+=("$part") ;; esac
	elif [ -n "$yes" ]; then
		die 'say which parts you want with --yes'
	else
		case $ON_BY_DEFAULT in *" $part "*) default=y ;; *) default=n ;; esac
		question="Install $part?"
		case " ${OPTIONS[*]} " in *" $part "*)
			useful "$part" || continue
			question='Do that?'
			;;
		esac
		printf '\n%s: %s\n' "$part" "$(about "$part")"
		explain "$part"
		if ask "$question" "$default"; then
			[ "$part" != keyboard ] || choose_layout || continue
			chosen+=("$part")
		fi
	fi
done
[ ${#chosen[@]} -gt 0 ] || die 'nothing chosen'
if has keyboard && [ -z "$layout$updating" ]; then die 'say which layout, for example keyboard=us or keyboard=tr:f'; fi

if has login && ! has desktop && [ ! -x /usr/local/bin/dwm-session ]; then
	die 'the login part starts the dwm session: choose desktop as well'
fi

if has camera && ! has desktop && [ ! -d "$HOME/.local/lib/bar_panels" ]; then
	die 'the camera part uses the panels of the desktop part: choose desktop as well'
fi

if has camera-off && ! has desktop && [ ! -x "$HOME/.local/bin/quick-tray" ]; then
	die 'the quick settings of the desktop part switch the camera: choose desktop as well'
fi

if has maple-pointer && ! has desktop; then
	die 'the settings of the desktop part name the pointer: choose desktop as well'
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
stage=$work/stage
mkdir -p "$stage/home" "$stage/system"
for part in "${chosen[@]}"; do stage_part "$part" "$stage"; done
finish_stage "$stage"

mapfile -t missing < <(not_installed)
step "Plan: ${chosen[*]}"
echo "Packages to install: ${missing[*]:-none}" | fold -s -w 100
enough=1 leaving=''
space || enough=''
mapfile -t differ < <(
	changed_files "$stage/home" "$HOME" | while IFS= read -r file; do echo "$HOME/$file"; done
	changed_files "$stage/system" '' | while IFS= read -r file; do echo "/$file"; done
)
mapfile -t built < <(for part in "${chosen[@]}"; do made "$part"; done | sed 's#^#/#')
for file in "${differ[@]}" "${built[@]}" "$MINE/x" "$HOME/.local/share/icons/x"; do # what would stop it half way
	[ ! -d "$file" ] || [ -L "$file" ] || die "$file is a folder, but a file has to go there"
	case $file in "$HOME"/*) ;; *) continue ;; esac
	dir=${file%/*}
	while [ ! -e "$dir" ] && [ ! -L "$dir" ]; do dir=${dir%/*}; done
	[ -d "$dir" ] || die "$dir is not a folder, but $file has to go there"
	other=''
	[ -w "$dir" ] || other=$dir
	[ ! -e "$file" ] || [ -r "$file" ] || other=$file
	[ -z "$other" ] || die "$other does not belong to you ($(stat -c 'owner %U, rights %A' "$other")), perhaps because a program ran with sudo. First: sudo chown -R $(id -un) $other"
done
if [ -n "$updating" ]; then
	echo 'Files that are different now (those you changed yourself stay, of the others the old one is kept):'
else
	echo 'Files you have that will be replaced (the old ones are kept):'
fi
{
	for file in "${differ[@]}"; do
		[ -e "$file" ] || [ -L "$file" ] || continue
		note=''
		[ -r "$file" ] || [ -L "$file" ] || note=' (only root can read it; it stays if it is the same)'
		echo "  ${file/#"$HOME"/\~}$note"
	done
	for file in "${built[@]}"; do
		[ -n "$updating" ] || [ ! -e "$file" ] || echo "  $file (made here; it stays if it is the same)"
	done
} | grep . || echo '  none'
if [ "$updating" = all ]; then
	echo 'Files that the new version does not have any more are removed, except those you changed.'
fi
manager=$(cat /etc/X11/default-display-manager 2>/dev/null) || manager=''
if has login && [ -n "$manager" ] && [ "$manager" != /usr/sbin/greetd ]; then
	echo "Login manager now: $manager. It stays installed, but greetd is started instead."
fi
others=$(other_logins)
if [ -n "$others" ] && { has login || has desktop; }; then
	echo "Logins on this computer also use $others, so the new login and lock screens do that as well."
fi
if has keyboard && [ -z "$updating" ]; then echo "Keyboard layout: $layout${variant:+ $variant} (now $(layout_now))"; fi
if { has no-avahi || has no-nfs; } && [ -z "$updating" ]; then
	mapfile -t services < <(for part in "${chosen[@]}"; do services_of "$part"; done)
	echo "Services to turn off: ${services[*]:-none}"
	if [ ${#services[@]} -gt 0 ]; then
		needed=$(needed_by "${services[@]}" | paste -s -d ' ')
		[ -z "$needed" ] || echo "Careful, this needs them and will not work without them: $needed"
	fi
fi
[ -z "$dry" ] || exit 0
[ -n "$enough" ] || die 'make room first; nothing was changed'
[ -z "$leaving" ] || [ -z "$yes" ] || die "--yes never removes a package; without it apt asks you. Nothing was changed"
if [ -z "$yes" ]; then
	ask 'Continue?' y || exit 1
fi

sudo true || die 'nothing was changed' # here and not when half of it is done

now=$(date +%F_%H%M%S)
while [ -e "$MINE/$now" ] || [ -e "$MINE/$now.undone" ]; do # each run has a record of its own, also in the same second
	sleep 0.1
	now=$(date +%F_%H%M%S)
done
mine=$MINE/$now
words=("${chosen[@]}")
for i in "${!words[@]}"; do [ "${words[i]}" != keyboard ] || words[i]=keyboard=$layout${variant:+:$variant}; done
record() { # what undo, update and check have to know about this run
	mkdir -p "$mine"
	begun=1
	if [ -n "$updating" ]; then
		touch "$mine/update"
		echo "$recorded" > "$mine/parts"
	else
		echo "${words[*]}" > "$mine/parts"
	fi
}

if [ ${#missing[@]} -gt 0 ]; then
	step 'Installing packages'
	status=0
	if [ -n "$yes" ]; then
		sudo DEBIAN_FRONTEND=noninteractive bash "$REPO/install.sh" as-root root_packages -y --no-remove "${missing[@]}" || status=$?
	else
		sudo bash "$REPO/install.sh" as-root root_packages "${missing[@]}" || status=$?
	fi
	mapfile -t came < <(names "${missing[@]}" | grep -vxFf <(not_installed) || true) # also if apt stopped in the middle
	if [ ${#came[@]} -gt 0 ]; then
		record
		echo "${came[*]}" > "$mine/packages"
	fi
	[ "$status" -eq 0 ] || die 'the packages could not be installed; no file was changed'
fi

build "$stage" "$work" "${chosen[@]}"
finish_stage "$stage"
if [ -d "$stage/system/etc/sudoers.d" ]; then
	for file in "$stage"/system/etc/sudoers.d/*; do /usr/sbin/visudo -cqf "$file" || die "$file is not valid"; done
fi

step 'Placing the files'
record
# The system first: your settings start programs that have to be there.
sudo bash "$REPO/install.sh" as-root root_install "$updating" "$stage/system" "$SYSTEM/$now" "$(id -un)" "${chosen[@]}"
[ "$updating" != all ] || drop_old "$stage/home" "$HOME" "$mine" "$MINE"
[ -z "$updating" ] || keep_changed "$stage/home" "$HOME" "$mine" "$MINE"
place "$stage/home" "$HOME" "$mine"
font_cache
if has history && [ -z "$updating" ]; then
	hourly=$(crontab -l 2>/dev/null) || hourly='' # it fails if there is no crontab yet
	if ! grep -qxF "$HOURLY" <<< "$hourly"; then
		printf '%s\n' ${hourly:+"$hourly"} "$HOURLY" | crontab -
		touch "$mine/hourly"
	fi
	try "$HOME/.local/bin/file-history" save 'first record'
fi
git -C "$REPO" rev-parse HEAD > "$mine/version" 2>/dev/null || true # not in a downloaded archive
touch "$mine/done"

step 'Done'
if [ -n "$updating" ]; then
	echo 'Log out and in again, so that every program is the new one.'
else
	if has login; then
		echo 'Restart the computer; the new login screen starts dwm.'
	elif has desktop; then
		echo 'Log out and choose dwm in your login screen, or run startx on a text console.'
	fi
	if has desktop; then echo 'Alt+Return opens a terminal and Alt+P the program menu. All keys are in README.md.'; fi
	if has wallpaper; then echo 'Then: dwm-wallpaper desktop FILE, and dwm-wallpaper --help for the rest.'; fi
	if has steady-wifi; then echo 'The Wi-Fi setting takes effect after a restart.'; fi
	if has keyboard; then echo 'The keyboard has the new layout after a restart.'; fi
fi
if [ -n "$no_drawings" ]; then
	echo 'The pointer is the red and black one: the drawings of the glove could not be fetched. To try it again:'
	echo "  $REPO/install.sh desktop maple-pointer"
fi
echo "To take it back: $REPO/install.sh undo"
