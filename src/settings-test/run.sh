#!/bin/sh
# All tests of the settings window at the same time, on hidden displays; about a minute.
#   run.sh             the installed programs
#   LIB=/folder run.sh a copy with bin/, lib/ and root/ (battery-alerts, dwm-sound)
# DWM=/file, SLSTATUS=/file, SAVER=/file and LOGIN_SCREEN=/file try another dwm, slstatus, lock screen and login script. SHOTS=/folder keeps pictures. Needs Xephyr, xdotool, xdpyinfo, ffmpeg and PIL.
cd "$(dirname "$0")" || exit 2
logs=$(mktemp -d) || exit 2
export PYTHONDONTWRITEBYTECODE=1
for t in unit look power sound screen files panel ready spare bar sizes choice fingers keys layouts pertag pins picture signs groups tags place; do python3 "t_$t.py" >"$logs/$t" 2>&1 & done
# both change the list of saved networks, and the rows move under the pointer of the other one
for t in wifi address; do python3 "t_$t.py" >"$logs/$t" 2>&1; done &
wait
cat "$logs"/* | grep -v '^ok \|^MESSAGE: Reloading settings'
good=$(cat "$logs"/* | grep -c '^ok ')
bad=$(cat "$logs"/* | grep -c '^BAD\|^Traceback')
rm -r "$logs"
echo "$good good, $bad bad"
[ "$bad" = 0 ]
