#!/bin/sh
# All tests of the camera program at the same time, in hidden displays; about a minute.
#   run.sh         without the real camera
#   run.sh real    the real camera too: it goes on for some seconds, no picture is kept
# CHIP=1 runs them in a hidden display where the graphics chip draws the preview by itself (needs cage and Xwayland).
# TESTS="photo zoom" runs only these. SHOTS=/some/folder keeps pictures of the hidden screens. CAMERA_LIB=/some/lib tests that copy.
# Needs the dwm of devuan-config (the tests click at the places of its windows; DWM=/some/dwm names another), Xephyr, xdotool,
# x11-apps, pulseaudio, xterm, ffmpeg, poppler-utils and node-qrcode-terminal.
cd "$(dirname "$0")" || exit 2
logs=$(mktemp -d) || exit 2
export PYTHONDONTWRITEBYTECODE=1
case "${TESTS:-light}" in *light*) python3 t_light.py >"$logs/light" 2>&1 ;; esac      # alone, it only calculates
for t in ${TESTS:-unit spot photo edge qr doc share zoom stress}; do [ "$t" = light ] || python3 "t_$t.py" >"$logs/$t" 2>&1 & done
wait
[ -n "${TESTS:-}" ] || { for t in clean small; do python3 "t_$t.py" >"$logs/$t" 2>&1 & done; wait; }      # they miss pictures on a busy computer
[ "${1:-}" = real ] && python3 t_real.py >"$logs/real" 2>&1      # alone, because it measures the load
[ "${1:-}" = real ] && python3 t_real_light.py >"$logs/real_light" 2>&1
[ "${1:-}" = real ] && python3 t_early.py >"$logs/early" 2>&1
cat "$logs"/* | grep -v '^ok '
good=$(cat "$logs"/* | grep -c '^ok ')
bad=$(cat "$logs"/* | grep -c '^BAD\|^Traceback')
rm -r "$logs"
echo "$good good, $bad bad"
[ "$bad" = 0 ]
