#!/bin/bash
# Installs parts of this setup on Devuan 6. Run it as your own user, not as root.
#
#   ./install.sh                   asks about every part
#   ./install.sh desktop login     only these parts
#   ./install.sh --dry-run ...     shows what would change and stops
#   ./install.sh --yes ...         no questions; stops if apt would remove a package
#   ./install.sh undo              takes back the last run (packages stay)
#
# Parts:
#   desktop     dwm with its bar, panels, notifications, lock screen, font and colours
#   camera      camera program: photos, videos, QR codes, documents to PDF
#   wallpaper   dwm-wallpaper: picture, GIF or video for the desktop, login and lock screen
#   login       graphical login screen (greetd) in place of the login manager you have now
#   shell       bash prompt and fastfetch; replaces ~/.bashrc and ~/.profile
#   apps        Thunar, Mousepad, qimgv, Zathura and VLC, with settings
#   power       TLP, and Super+P for the power mode without a password
#   system      zram swap, weekly TRIM, disk warnings, stricter kernel settings
#   firewall    nftables: only the local network can open connections to this computer
#   grub        theme for the boot menu
#   no-avahi    turns off the search for network printers, if this computer has it
#
# Files that are replaced are kept, so that "undo" can bring them back:
#   yours   ~/.local/state/devuan-config/DATE
#   system  /var/lib/devuan-config/DATE
# packages.txt lists the packages of each part and parts.txt the files.
set -Eeuo pipefail
trap 'echo "install.sh: stopped at line $LINENO" >&2' ERR
umask 022
export LC_ALL=C.UTF-8

REPO=$(dirname "$(readlink -f "$0")")
PARTS=(desktop camera wallpaper login shell apps power system firewall grub no-avahi)
ON_BY_DEFAULT=' desktop '
MINE=$HOME/.local/state/devuan-config
SYSTEM=/var/lib/devuan-config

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

# ------------------------------------------------------------------ the search for printers
printer_search() { # the services that search the network for printers and start with the computer
	local name
	for name in cups-browsed avahi-daemon; do
		if [ -x "/etc/init.d/$name" ] && [ -n "$(find /etc/rc2.d -name "S??$name" -print -quit)" ]; then
			echo "$name"
		fi
	done
}

explain_search() { # NAME...: what they do, for the question
	local name
	echo 'This computer searches the network for printers with:'
	for name; do
		case $name in
			avahi-daemon)
				echo '  avahi-daemon   finds printers and names like nas.local, and tells everybody in the'
				echo '                 network the name of this computer'
				;;
			cups-browsed) echo '  cups-browsed   adds the network printers that were found to your list' ;;
		esac
	done
	echo 'Keep it on if you use a network printer or .local names. Without it fewer programs can be'
	echo 'reached from the network. USB printers and saving as PDF do not need it.'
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
	local package
	for package in $(packages); do
		[ "$(dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null)" = installed ] || echo "$package"
	done
}

# ------------------------------------------------------------------ placing files
# place STAGE ROOT KEEP copies every file below STAGE to ROOT. What was there goes to
# KEEP/old; KEEP/placed has a checksum of each file, KEEP/folders the new folders.
changed_files() { # changed_files STAGE ROOT: files that are missing or different there
	local file
	(cd "$1" && find . \( -type f -o -type l \) -printf '%P\n' | sort) | while IFS= read -r file; do
		if [ -f "$2/$file" ] && [ ! -L "$2/$file" ] && [ ! -L "$1/$file" ] &&
			cmp -s "$1/$file" "$2/$file" &&
			if [ -x "$1/$file" ]; then [ -x "$2/$file" ]; else [ ! -x "$2/$file" ]; fi; then
			continue
		fi
		if [ -L "$1/$file" ] && [ "$(readlink "$1/$file")" = "$(readlink "$2/$file")" ]; then continue; fi
		printf '%s\n' "$file"
	done
}

checksum() {
	if [ -L "$1" ]; then readlink "$1"; else cat "$1"; fi | sha256sum | cut -d ' ' -f 1
}

new_folder() { # new_folder ROOT PATH KEEP: with its parents, remembering what was made
	[ -d "$1/$2" ] && return
	case $2 in */*) new_folder "$1" "${2%/*}" "$3" ;; esac
	mkdir "$1/$2"
	printf '%s\n' "$2" >> "$3/folders"
}

place() {
	local stage=$1 root=$2 keep=$3 file target
	mkdir -p "$keep/old"
	chmod 700 "$keep"
	touch "$keep/placed" "$keep/folders"
	changed_files "$stage" "$root" | while IFS= read -r file; do
		target=$root/$file
		[ ! -d "$target" ] || [ -L "$target" ] || die "$target is a folder"
		if [ -e "$target" ] || [ -L "$target" ]; then
			mkdir -p "$keep/old/$(dirname "$file")"
			cp -a "$target" "$keep/old/$file"
		else
			case $file in */*) new_folder "$root" "${file%/*}" "$keep" ;; esac
		fi
		printf '%s  %s\n' "$(checksum "$stage/$file")" "$file" >> "$keep/placed"
		# The new file takes the name; a program that runs keeps its old one.
		cp -P --preserve=mode "$stage/$file" "$target.new"
		mv -f "$target.new" "$target"
	done
}

take_back() { # take_back ROOT KEEP
	local root=$1 keep=$2 sum file target
	while read -r sum file; do
		target=$root/$file
		if { [ -e "$target" ] || [ -L "$target" ]; } && [ "$(checksum "$target")" != "$sum" ]; then
			mkdir -p "$keep/changed/$(dirname "$file")"
			cp -a "$target" "$keep/changed/$file"
			echo "changed since then, your version is in $keep/changed/$file"
		fi
		if [ -e "$keep/old/$file" ] || [ -L "$keep/old/$file" ]; then
			cp -a "$keep/old/$file" "$target.new"
			mv -f "$target.new" "$target"
		else
			rm -f "$target"
		fi
	done < "$keep/placed"
	tac "$keep/folders" | while IFS= read -r file; do
		rmdir "$root/$file" 2>/dev/null || [ ! -d "$root/$file" ] || echo "not empty, left in place: $root/$file"
	done
}

# ------------------------------------------------------------------ as root
# The greetd package starts its login screen while it is being installed and would
# switch away from this console. Debian's policy-rc.d holds it back until the restart.
root_packages() { # APT OPTIONS AND PACKAGES...
	local policy=/usr/sbin/policy-rc.d
	if [ ! -e "$policy" ] && ! pgrep -x greetd > /dev/null; then
		trap 'rm -f /usr/sbin/policy-rc.d' EXIT
		printf '#!/bin/sh\n[ "$1" != greetd ] || exit 101\n' > "$policy"
		chmod 755 "$policy"
	fi
	apt-get update
	apt-get install "$@"
}

root_install() { # STAGE KEEP USER PART...
	local stage=$1 keep=$2 user=$3 part name
	shift 3
	place "$stage" '' "$keep"
	touch "$keep/services"
	mkdir -p "$stage/etc/init.d" # not every part has a start script
	for name in $(find "$stage/etc/init.d" -type f -printf '%f\n'); do
		[ -n "$(find /etc/rc?.d -name "[SK]??$name" -print -quit)" ] || echo "$name" >> "$keep/services"
		update-rc.d "$name" defaults
	done
	for part; do
		case $part in
			wallpaper)
				# dwm-wallpaper runs as the user and stores the pictures here.
				for name in login-screen lock-screen; do
					[ -d "/usr/local/share/$name" ] || echo "usr/local/share/$name" >> "$keep/folders"
					install -d -o "$user" -g "$user" "/usr/local/share/$name"
				done
				;;
			system) sysctl -q --system ;;
			grub) update-grub ;;
			no-avahi)
				for name in $(printer_search); do
					echo "$name" >> "$keep/turned-off"
					service "$name" stop || echo "$name did not stop; it stays off after a restart"
					update-rc.d "$name" disable
				done
				;;
		esac
	done
}

root_undo() { # KEEP
	local name
	[ -d "$1" ] || return 0 # it stopped before the system files
	take_back '' "$1"
	while IFS= read -r name; do
		[ -e "/etc/init.d/$name" ] || update-rc.d "$name" remove
	done < "$1/services"
	if grep -q boot/grub "$1/placed"; then update-grub; fi
	if [ -f "$1/turned-off" ]; then
		for name in $(tac "$1/turned-off"); do # avahi-daemon first, the other one uses it
			[ -x "/etc/init.d/$name" ] || continue
			update-rc.d "$name" enable
			service "$name" start || echo "$name did not start; it is on again after a restart"
		done
	fi
	mv "$1" "$1.undone"
}

# ------------------------------------------------------------------ undo
undo() {
	local last
	last=$(cd "$MINE" 2>/dev/null && ls -d ????-??-??_?????? 2>/dev/null | tail -n 1) || true
	[ -n "$last" ] || die 'there is nothing to take back'
	echo "Taking back the installation of ${last/_/ }. Packages stay installed."
	[ -n "$yes" ] || ask 'Continue?' y || exit 1
	sudo bash "$REPO/install.sh" as-root root_undo "$SYSTEM/$last"
	take_back "$HOME" "$MINE/$last"
	mv "$MINE/$last" "$MINE/$last.undone"
	fc-cache
	if grep -q . "$MINE/$last.undone/packages" 2>/dev/null; then
		printf '\nThese packages came with it. To remove them as well:\n'
		echo "  sudo apt remove $(cat "$MINE/$last.undone/packages")" | fold -s -w 100
		if grep -qw greetd "$MINE/$last.undone/packages"; then
			echo 'While greetd stays, it shows a plain text login on console 7.'
		fi
	fi
	printf '\nDone. The change is complete after a restart.\n'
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
			login)
				mkdir -p "$stage/system/etc/X11"
				echo /usr/sbin/greetd > "$stage/system/etc/X11/default-display-manager"
				;;
		esac
	done
}

finish_stage() { # the user name, the dunst settings, and the rights git does not keep
	local user
	user=$(id -un)
	# not $USER, which scripts use
	{ grep -rlIZw USER "$1" || true; } |
		xargs -0r sed -E -i "s#/home/USER\b#$HOME#g; s#(^|[^\${A-Za-z0-9_])USER\b#\1$user#g"
	# Devuan's own dunst does not know the countdown of src/dunst-countdown.
	if [ -f "$1/home/.config/dunst/dunstrc" ] && [ ! -x "$HOME/.local/bin/dunst" ]; then
		sed -i '/^ *countdown_bar/d' "$1/home/.config/dunst/dunstrc"
	fi
	find "$1" -type f -perm /111 -exec chmod 755 {} +
	find "$1" -type f ! -perm /111 -exec chmod 644 {} +
	if [ -d "$1/system/etc/sudoers.d" ]; then
		chmod 440 "$1"/system/etc/sudoers.d/*
	fi
}

# ------------------------------------------------------------------ start
if [ "${1-}" = as-root ]; then
	case $2 in root_packages | root_install | root_undo) "${@:2}" ;; esac
	exit
fi

yes='' dry='' chosen=() words=()
for word; do
	case $word in
		--yes) yes=1 ;;
		--dry-run) dry=1 ;;
		-h | --help) sed -n '2,/^set /{/^#/s/^# \{0,1\}//p}' "$0"; exit ;;
		-*) die "unknown option $word; see --help" ;;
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

if [ "${words[*]-}" = undo ]; then
	undo
	exit
fi

for word in "${words[@]}"; do
	case " ${PARTS[*]} " in
		*" $word "*) ;;
		*) die "there is no part called $word; see --help" ;;
	esac
done
for part in "${PARTS[@]}"; do
	if [ ${#words[@]} -gt 0 ]; then
		case " ${words[*]} " in *" $part "*) chosen+=("$part") ;; esac
	elif [ -n "$yes" ]; then
		die 'say which parts you want with --yes'
	else
		case $ON_BY_DEFAULT in *" $part "*) default=y ;; *) default=n ;; esac
		question="Install $part?"
		if [ "$part" = no-avahi ]; then
			mapfile -t search < <(printer_search)
			[ ${#search[@]} -gt 0 ] || continue
			question='Turn it off?'
		fi
		printf '\n%s: %s\n' "$part" "$(about "$part")"
		if [ "$part" = no-avahi ]; then explain_search "${search[@]}"; fi
		if ask "$question" "$default"; then chosen+=("$part"); fi
	fi
done
[ ${#chosen[@]} -gt 0 ] || die 'nothing chosen'

has() { case " ${chosen[*]} " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }
if has login && ! has desktop && [ ! -x /usr/local/bin/dwm-session ]; then
	die 'the login part starts the dwm session: choose desktop as well'
fi

if has camera && ! has desktop && [ ! -d "$HOME/.local/lib/bar_panels" ]; then
	die 'the camera part uses the panels of the desktop part: choose desktop as well'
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
echo 'Files you have that will be replaced (the old ones are kept):'
{
	changed_files "$stage/home" "$HOME" | while IFS= read -r file; do
		if [ -e "$HOME/$file" ] || [ -L "$HOME/$file" ]; then echo "  ~/$file"; fi
	done
	changed_files "$stage/system" '' | while IFS= read -r file; do
		if [ -e "/$file" ] || [ -L "/$file" ]; then echo "  /$file"; fi
	done
} | grep . || echo '  none'
manager=$(cat /etc/X11/default-display-manager 2>/dev/null) || manager=''
if has login && [ -n "$manager" ] && [ "$manager" != /usr/sbin/greetd ]; then
	echo "Login manager now: $manager. It stays installed, but greetd is started instead."
fi
if has no-avahi; then
	mapfile -t search < <(printer_search)
	echo "Services to turn off: ${search[*]:-none}"
fi
[ -z "$dry" ] || exit 0
if [ -z "$yes" ]; then
	ask 'Continue?' y || exit 1
fi

now=$(date +%F_%H%M%S)
if [ ${#missing[@]} -gt 0 ]; then
	step 'Installing packages'
	if [ -n "$yes" ]; then
		sudo DEBIAN_FRONTEND=noninteractive bash "$REPO/install.sh" as-root root_packages -y --no-remove "${missing[@]}"
	else
		sudo bash "$REPO/install.sh" as-root root_packages "${missing[@]}"
	fi
fi

build "$stage" "$work" "${chosen[@]}"
finish_stage "$stage"
if [ -d "$stage/system/etc/sudoers.d" ]; then
	for file in "$stage"/system/etc/sudoers.d/*; do /usr/sbin/visudo -cqf "$file" || die "$file is not valid"; done
fi

step 'Placing the files'
place "$stage/home" "$HOME" "$MINE/$now"
echo "${missing[*]-}" > "$MINE/$now/packages"
sudo bash "$REPO/install.sh" as-root root_install "$stage/system" "$SYSTEM/$now" "$(id -un)" "${chosen[@]}"
fc-cache

step 'Done'
if has login; then
	echo 'Restart the computer; the new login screen starts dwm.'
elif has desktop; then
	echo 'Log out and choose dwm in your login screen, or run startx on a text console.'
fi
if has desktop; then echo 'Alt+Return opens a terminal and Alt+P the program menu. All keys are in README.md.'; fi
if has wallpaper; then echo 'Then: dwm-wallpaper desktop FILE, and dwm-wallpaper --help for the rest.'; fi
echo "To take it back: $REPO/install.sh undo"
