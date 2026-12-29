#!/bin/sh
# Builds the plain lock screen next to this script:
#   saver-lock-plain  the lock screen (background, clock, account, power buttons)
#   auth_x11_plain    the password panel, from the upstream xsecurelock 1.9.0
#                     tarball plus auth_x11.c and auth_ui.h here
# Install (root):
#   install -m 755 saver-lock-plain /usr/local/libexec/saver-lock-plain
#   install -m 755 auth_x11_plain /usr/local/libexec/auth_x11_plain
# dwm-lock uses the pair only when both are installed.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
gcc -O2 -Wall -Wextra -o "$here/saver-lock-plain" "$here/saver-lock-plain.c" \
    $(pkg-config --cflags --libs x11 cairo cairo-xlib pangocairo glib-2.0 libjpeg) -lm
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tar -xzf "$here/../upstream/xsecurelock_1.9.0.orig.tar.gz" -C "$work"
src=$work/xsecurelock-1.9.0
cp "$here/auth_x11.c" "$here/auth_ui.h" "$here/lock_common.h" "$here/lock_anim.h" "$here/lock_glass.h" \
    "$here/appearance_colors.h" "$src/helpers/"
cd "$src"
gcc -O2 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-missing-field-initializers \
    -D_GNU_SOURCE -DHAVE_XKB_EXT -DHAVE_XRANDR_EXT -DHAVE_XFT_EXT -DHAVE_FONTCONFIG \
    -DHAVE_EXPLICIT_BZERO -DHELPER_PATH='"/usr/libexec/xsecurelock"' \
    -DAUTHPROTO_EXECUTABLE='"/usr/libexec/xsecurelock/authproto_pam"' \
    -o "$here/auth_x11_plain" \
    helpers/auth_x11.c helpers/authproto.c helpers/monitors.c env_info.c env_settings.c \
    logging.c util.c wait_pgrp.c wm_properties.c xscreensaver_api.c \
    $(pkg-config --cflags --libs x11 xft fontconfig xrandr xext xscrnsaver cairo cairo-xlib pangocairo libjpeg) -lm
