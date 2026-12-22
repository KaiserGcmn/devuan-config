# Rebuilding the custom kernel for a new 7.3.y release

The self-built kernel (`7.3.N-custom`) gets no apt security updates.
A newer 7.3.y on kernel.org is a note in system-check (one quiet pop-up, no
badge); 7.3 reaching end of life is a problem. These steps built 7.3.8 (2026-12-14), 7.3.9
(2026-12-16) and 7.3.10 (2026-12-21, 19 min). Run them while booted into the current custom kernel, so
`$(uname -r)` names it.

This folder keeps only REBUILD.md, `dkms-mok.pem` (the kernel config points
at it, keep it) and the debs of the installed kernel (to reinstall it).

1. Download and verify the source (signed by Greg Kroah-Hartman,
   647F28654894E3BD457199BE38DBBDC86092693E). If curl stalls, resume it
   with `curl -C - -o FILE URL`.
   ```
   cd ~/.local/src/kernel
   curl -LO https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-7.3.N.tar.xz
   curl -LO https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-7.3.N.tar.sign
   xz -cd linux-7.3.N.tar.xz | gpg --verify linux-7.3.N.tar.sign -
   tar xf linux-7.3.N.tar.xz && cd linux-7.3.N
   ```
2. Use the running config. It already has LOCALVERSION `-custom`,
   DEBUG_INFO_NONE and the DKMS signing key in SYSTEM_TRUSTED_KEYS:
   ```
   cp "/boot/config-$(uname -r)" .config
   make olddefconfig
   ```
   Add the USB-C fix (the controller of this laptop drops commands until a port
   change is acknowledged; without the patch about 70 % of the boots start without
   USB-C). If it does not apply, port it to the new ucsi_acpi.c first:
   ```
   patch -p1 < /usr/src/expertbook-ucsi-1.2/ucsi-acpi-b3405cca.patch
   ```
3. Build the Debian packages (libdw-dev is needed besides the usual build
   deps). 7.3.9 took 20 minutes on AC (16 threads):
   ```
   make -j"$(nproc)" bindeb-pkg
   rm ../linux-libc-dev_*.deb    # never install it
   ```
4. Install the headers before the image, so the image's postinst finds them
   and runs DKMS (expertbook-mute-led, hid-xpadneo):
   ```
   sudo dpkg -i ../linux-headers-7.3.N-custom_*.deb
   sudo dpkg -i ../linux-image-7.3.N-custom_*.deb
   sudo /usr/sbin/dkms autoinstall -k 7.3.N-custom   # harmless if already done
   /usr/sbin/dkms status -k 7.3.N-custom             # both modules: installed
   ```
5. Wi-Fi firmware: 7.3 needs iwlwifi-bz-b0-gf-a0-100, which stable
   firmware-iwlwifi lacks. It sits in a per-kernel folder. Check that the
   new kernel still wants API 100, then copy the folder:
   ```
   grep -h 'define IWL_GF_UCODE_API_MAX' drivers/net/wireless/intel/iwlwifi/cfg/*.c
   sudo cp -a "/lib/firmware/updates/$(uname -r)" /lib/firmware/updates/7.3.N-custom
   ```
   If the number is above 100, fetch that ucode and the pnvm from
   linux-firmware.git (plain/intel/iwlwifi/) into the new folder instead.
6. Reboot into 7.3.N-custom and check:
   - `uname -r`
   - `sudo dmesg | grep 'loaded firmware'` shows the -100 ucode, Wi-Fi works
   - `lsmod | grep expertbook_mute_led`; hid_xpadneo loads when the pad connects
   - no `nvme.*timeout` in `sudo dmesg`
   - `cat /sys/module/ucsi_acpi/version` prints expertbook-3 (the USB-C fix)
   - sound works
   - `system-check` finds no problem (`sudo system-check --root` first)
7. When the new kernel works, remove the old one (7.3.M):
   ```
   sudo apt-get purge linux-image-7.3.M-custom linux-headers-7.3.M-custom
   sudo rm -r /lib/firmware/updates/7.3.M-custom
   cd ~/.local/src/kernel
   rm -r linux-7.3.N linux-7.3.N.tar.xz linux-7.3.N.tar.sign
   rm linux-*7.3.M*
   ```
   Then `sudo apt-get autoremove --purge` drops old Debian kernels the same
   way (it keeps the newest Debian one as the fallback).

expertbook-ucsi in DKMS is the same USB-C fix for 7.3.10-custom only, which was
built before the patch existed. Keep /usr/src/expertbook-ucsi-1.2: the patch
lives there.

vmd-mtl016 (the NVMe freeze fix) is not needed on 7.x: 7.3 has the upstream
fix, so DKMS skips it there on purpose. The Debian 6.12 fallback needs it.

The initramfs of every `*-custom` kernel is small on purpose (14 MB instead of
108, since 2026-12-17): `initramfs.conf` sets MODULES=dep for it and
`/etc/initramfs-tools/hooks/small-custom-kernel` drops the network, graphics
and RAID drivers the package hooks add. Debian's kernel keeps the full set. If
a custom kernel stops at the `(initramfs)` prompt, start the Debian kernel under
"Advanced options", remove both settings and run
`sudo update-initramfs -u -k 7.3.N-custom`.
