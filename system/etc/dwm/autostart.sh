#!/bin/sh
# Things dwm does once at login. Helpers that stay running are listed in
# /etc/dwm/services.conf; dwm-services starts them and restarts any that ends.

# Bring back the power mode chosen in the panel or with Super+P
# (~/.local/bin/power-mode; TLP forgets it at a reboot).
if command -v power-mode >/dev/null 2>&1; then
    power-mode restore &
fi

# Bring back the terminal colours chosen on the Appearance page of the panel
# (~/.local/bin/appearance; a new X server starts with ~/.Xresources).
if command -v appearance >/dev/null 2>&1; then
    appearance resume &
fi
