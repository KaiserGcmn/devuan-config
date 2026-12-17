#!/bin/sh
# Builds auth_x11_panel (the lock screen authentication panel) next to this script
# from the upstream xsecurelock 1.9.0 tarball plus auth_x11.c and auth_ui.h here.
# Install (root): install -m 755 auth_x11_panel /usr/local/libexec/auth_x11_panel
# dwm-lock prefers it and falls back to auth_x11_hud, then to the stock auth_x11.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tar -xzf "$here/../upstream/xsecurelock_1.9.0.orig.tar.gz" -C "$work"
src=$work/xsecurelock-1.9.0
cp "$here/auth_x11.c" "$here/auth_ui.h" "$src/helpers/"
cd "$src"
gcc -O2 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-missing-field-initializers \
    -D_GNU_SOURCE -DHAVE_XKB_EXT -DHAVE_XRANDR_EXT -DHAVE_XFT_EXT -DHAVE_FONTCONFIG \
    -DHAVE_EXPLICIT_BZERO -DHELPER_PATH='"/usr/libexec/xsecurelock"' \
    -DAUTHPROTO_EXECUTABLE='"/usr/libexec/xsecurelock/authproto_pam"' \
    -o "$here/auth_x11_panel" \
    helpers/auth_x11.c helpers/authproto.c helpers/monitors.c env_info.c env_settings.c \
    logging.c util.c wait_pgrp.c wm_properties.c xscreensaver_api.c \
    $(pkg-config --cflags --libs x11 xft fontconfig xrandr xext cairo cairo-xlib pangocairo) -lm
