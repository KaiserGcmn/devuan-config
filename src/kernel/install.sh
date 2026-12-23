#!/bin/bash
# Install the kernel that build.sh made: steps 4 and 5 of REBUILD.md. The running kernel stays.
#
#   sudo install.sh 7.3.N
set -euo pipefail
PATH=/usr/sbin:/usr/bin:/sbin:/bin

[ $# = 1 ] && [ "$(id -u)" = 0 ] || { sed -n '2,4s/^# \{0,1\}//p' "$0"; exit 2; }
here=$(dirname "$(readlink -f "$0")")
kernel=$1-unofficial-devuan
running=$(uname -r)
updates=/lib/firmware/updates
api=100         # of the Wi-Fi firmware in $updates: iwlwifi-bz-b0-gf-a0-$api

# The new driver must still want the firmware that is there.
wanted=$(sed -n 's/^#define IWL_GF_UCODE_API_MAX[[:space:]]*//p' \
	"$here/linux-$1"/drivers/net/wireless/intel/iwlwifi/cfg/*.c | sort -u)
[ "$wanted" = "$api" ] || { echo "Wi-Fi: the driver wants firmware $wanted, not $api: see step 5 of REBUILD.md"; exit 1; }
[ -d "$updates/$kernel" ] || cp -a "$updates/$running" "$updates/$kernel"

# The headers first: the image runs DKMS, which needs them.
dpkg -i "$here"/linux-headers-"$kernel"_*.deb
dpkg -i "$here"/linux-image-"$kernel"_*.deb
dkms autoinstall -k "$kernel"           # harmless if already done

echo "== result"
dkms status -k "$kernel"
ls -l "/boot/vmlinuz-$kernel" "/boot/initrd.img-$kernel" "$updates/$kernel"
modinfo -k "$kernel" -F version ucsi_acpi
grep -m 1 -o "vmlinuz-[^ ]*" /boot/grub/grub.cfg
