#!/bin/sh
# All tests of the settings window at the same time, on hidden displays; about a minute.
#   run.sh             the installed programs
#   LIB=/folder run.sh a copy with bin/, lib/ and root/ (what belongs to root)
# DWM=/file, SLSTATUS=/file, SAVER=/file, LOGIN_SCREEN=/file and BASHRC=/file try another dwm, slstatus, lock screen, login script and ~/.bashrc. SHOTS=/folder keeps pictures.
# ROOM_LANG=tr_TR.UTF-8 runs the programs in another language: only checks that look for English names and messages of other programs may fail then.
# Needs Xephyr, xdotool, xdpyinfo, ffmpeg and PIL.
cd "$(dirname "$0")" || exit 2
logs=$(mktemp -d) || exit 2
export PYTHONDONTWRITEBYTECODE=1
for t in unit look power sound screen files panel ready spare sizes choice fingers keys layouts pertag pins picture signs groups tags place quick again unplug recover desktop height barsize prompt own paired mixer effects turn windows clock start printers typing words calm wallpaper rare; do python3 "t_$t.py" >"$logs/$t" 2>&1 & done
# these change the list of saved networks, and the rows would move under the pointer of the others
for t in wifi address news network; do python3 "t_$t.py" >"$logs/$t" 2>&1; done &
wait
python3 t_bar.py >"$logs/bar" 2>&1       # alone, because it measures how long a window takes
cat "$logs"/* | grep -v '^ok \|^MESSAGE: Reloading settings'
good=$(cat "$logs"/* | grep -c '^ok ')
bad=$(cat "$logs"/* | grep -c '^BAD\|^Traceback')
rm -r "$logs"
echo "$good good, $bad bad"
[ "$bad" = 0 ]
