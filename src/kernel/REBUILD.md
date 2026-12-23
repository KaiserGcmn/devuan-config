# Rebuilding the unofficial Devuan kernel for a new 7.3.y release

The self-built kernel is called `7.3.N-unofficial-devuan` since 7.3.11 (`-custom` before). It gets
no apt security updates. A newer 7.3.y on kernel.org is a note in system-check (one quiet pop-up, no
badge); 7.3 reaching end of life is a problem. Built so far: 7.3.8 (2026-12-14), 7.3.9 (2026-12-16),
7.3.10 (2026-12-21) and 7.3.11 (2026-12-23), about 20 minutes each. Build while the current
self-built kernel runs: its config is used.

    ./build.sh 7.3.N        steps 1 to 3, without root
    ./build.sh watch        its progress, in another terminal
    sudo ./install.sh 7.3.N steps 4 and 5

This folder keeps only REBUILD.md, the two scripts, `build.steps` (for the progress bar),
`dkms-mok.pem` (the kernel config points at it, keep it) and the debs of the installed kernel (to
reinstall it).

1. Download the source in six parts (one connection is slow) and check its signature (Greg
   Kroah-Hartman, 647F28654894E3BD457199BE38DBBDC86092693E). Nothing is unpacked if it is not good.
2. Take the running config, which has DEBUG_INFO_NONE and the DKMS signing key in
   SYSTEM_TRUSTED_KEYS, set LOCALVERSION and add the USB-C fix (the BIOS of this laptop loses
   answers of the USB-C controller; without the patch about 70 % of the boots start without USB-C).
   If /usr/src/expertbook-ucsi-1.5/ucsi-acpi-b3405cca.patch does not apply, the build stops: port it
   to the new ucsi_acpi.c first. `build.log` lists the options that are new.
3. Build the Debian packages (libdw-dev is needed besides the usual build deps). linux-libc-dev is
   removed at once: never install it.
4. Install the headers before the image, so the image's postinst finds them and runs DKMS
   (expertbook-mute-led, hid-xpadneo).
5. Wi-Fi firmware: 7.3 needs iwlwifi-bz-b0-gf-a0-100, which stable firmware-iwlwifi lacks. It sits
   in a folder per kernel, /lib/firmware/updates/KERNEL, which install.sh copies. If the new driver
   wants another number (IWL_GF_UCODE_API_MAX), install.sh stops: fetch that ucode and the pnvm from
   linux-firmware.git (plain/intel/iwlwifi/) into the new folder and change the number in it.
6. Reboot into 7.3.N-unofficial-devuan and check:
   - `uname -r`
   - `sudo dmesg | grep 'loaded firmware'` shows the -100 ucode, Wi-Fi works
   - `lsmod | grep expertbook_mute_led`; hid_xpadneo loads when the pad connects
   - no `nvme.*timeout` in `sudo dmesg`
   - `cat /sys/module/ucsi_acpi/version` prints expertbook-6 (the USB-C fix)
   - sound works
   - `system-check` finds no problem (`sudo system-check --root` first)
7. When the new kernel works, remove the old one (7.3.M). xpadneo prints "Uninstalling ERTM
   override" here: that is only an obsolete file.
   ```
   sudo apt-get purge linux-image-7.3.M-unofficial-devuan linux-headers-7.3.M-unofficial-devuan
   sudo rm -r /lib/firmware/updates/7.3.M-unofficial-devuan
   cd ~/.local/src/kernel
   rm -r linux-7.3.N linux-7.3.N.tar.xz linux-7.3.N.tar.sign build.log build.state
   rm linux-*7.3.M*
   ```
   Then `sudo apt-get autoremove --purge` drops old Debian kernels the same
   way (it keeps the newest Debian one as the fallback).

Keep /usr/src/expertbook-ucsi-1.5: the USB-C patch lives there. Its DKMS module was only for
7.3.10-custom, which was built before the patch existed, and left DKMS with that kernel.

vmd-mtl016 (the NVMe freeze fix) is not needed on 7.x: 7.3 has the upstream
fix, so DKMS skips it there on purpose. The Debian 6.12 fallback needs it.

The initramfs of every `*-unofficial-devuan` kernel is small on purpose (14 MB instead of
108, since 2026-12-17): `initramfs.conf` sets MODULES=dep for it and
`/etc/initramfs-tools/hooks/small-custom-kernel` drops the network, graphics
and RAID drivers the package hooks add. Debian's kernel keeps the full set. If
a self-built kernel stops at the `(initramfs)` prompt, start the Debian kernel under
"Advanced options", remove both settings and run
`sudo update-initramfs -u -k 7.3.N-unofficial-devuan`.
