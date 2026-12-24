#!/bin/sh
# All tests of the camera program at the same time, in hidden displays; about a minute.
#   run.sh         without the real camera
#   run.sh real    the real camera too: it goes on for some seconds, no picture is kept
# SHOTS=/some/folder keeps pictures of the hidden screens. Needs node-qrcode-terminal, Xephyr,
# xdotool, ffmpeg and poppler-utils.
cd "$(dirname "$0")" || exit 2
logs=$(mktemp -d) || exit 2
export PYTHONDONTWRITEBYTECODE=1
for t in unit photo clean edge qr doc share zoom stress; do python3 "t_$t.py" >"$logs/$t" 2>&1 & done
wait
[ "${1:-}" = real ] && python3 t_real.py >"$logs/real" 2>&1      # alone, because it measures the load
cat "$logs"/* | grep -v '^ok '
good=$(cat "$logs"/* | grep -c '^ok ')
bad=$(cat "$logs"/* | grep -c '^BAD\|^Traceback')
rm -r "$logs"
echo "$good good, $bad bad"
[ "$bad" = 0 ]
