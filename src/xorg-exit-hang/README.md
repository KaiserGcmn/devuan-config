# Xorg hangs on exit (2026-12-16)

## Symptom

- Every logout and shutdown since at least 2026-11-21: the Xorg log ends at
  `(II) AIGLX: Suspending AIGLX clients for VT switch`, with no
  `Server terminated successfully`.
- On logout, xinit kills Xorg after its 10 s wait. The stale /tmp/.X0-lock
  then moves the next login to display :1.
- On shutdown, K01 end-user-sessions waits its full 10 s and prints
  `Ending X sessions: Xorg ... failed!`. The 2026-12-15 Should-Stop ordering
  fix works (it runs before greetd and elogind), so the remaining wait is Xorg
  itself.

## Cause (found 2026-12-16 from /var/log/xorg-exit-hang.log)

- Deadlock between two Xorg threads at exit:
  - The main thread is in `InputThreadFini()` → `pthread_join()`.
  - The input thread is blocked in `input_lock()` while it handles the device
    removals.
- The mutex stays held because the input lock counter is off by one.
  - Devuan's `debian/patches/0001-Support-libseat.patch` has `enable_seat()`
    call `xf86VTEnter()` on the first seat enable at start-up, although
    nothing was left before.
  - `xf86VTEnter()` ends with `input_unlock()`, so from start-up on
    `input_mutex_count` is -1 while the mutex is free. This was read live
    from the running server.
  - At exit `xf86VTLeave()` takes the lock (count 0, mutex depth 1).
    `input_force_unlock()` trusts the counter and unlocks only once, so the
    mutex stays held and the input thread never finishes.
- Whether an exit hangs depends on timing (does the input thread still need
  the lock after the main thread took it), which is why the 2026-11-20 exit
  still finished.
- Still present in Devuan's newest 2:21.1.26-1devuan1, which has the same
  patch.
- Side bug in the same patch, harmless here: `seatd_libseat_open_device`
  leaves `id` uninitialised on the "reuse" path. The G305's second libinput
  device therefore gets a garbage libseat_id and its close fails with -9.

## Fix in place

- `/usr/local/sbin/xorg-seat-lock-fix` (source here) patches
  /usr/lib/xorg/Xorg.
  - In enable_seat, one 7-byte instruction becomes a call to a 39-byte stub
    placed in dead alignment padding.
  - On the first enable only, and only if nothing holds the lock, the stub
    takes the input lock before `xf86VTEnter()` releases it. This is the same
    as the source fix `if (!seat_info.active) input_lock();`.
  - It patches only the exact known code shape, then verifies the result by
    disassembling it.
- `/etc/apt/apt.conf.d/80xorg-seat-lock-fix` re-runs it (`apply --hook`)
  after every dpkg run, so xserver-xorg-core updates get the fix again.
  - A changed code shape is left alone and logged (syslog tag
    `xorg-seat-lock-fix`, plus `/var/lib/xorg-seat-lock-fix/state.json`).
- `/var/lib/xorg-seat-lock-fix/Xorg.stock` is the stock binary; it matches
  the dpkg md5sum.
- The running X server keeps its old code until the next login.
- `sudo xorg-seat-lock-fix status` shows the binary state and, for every
  running Xorg, its code and input lock counter:
  - `0 (balanced)` means the fix is active;
  - `-1 (exit will hang)` means the old code is still running.
- `dpkg --verify xserver-xorg-core` reports Xorg as changed. That is
  expected.

## Rollback

- `sudo xorg-seat-lock-fix revert` restores the stock binary.
- Then delete:
  - /etc/apt/apt.conf.d/80xorg-seat-lock-fix
  - /usr/local/sbin/xorg-seat-lock-fix
- Or reinstall the package: `apt-get install --reinstall xserver-xorg-core`
  after removing the hook.

## Verified and cleaned up (2026-12-16)

- 16:48: after a reboot, `status` showed "patched code, input lock counter 0
  (balanced)".
- The 17:27 exit and shutdown were clean:
  - Xorg log ends with `Server terminated successfully (0)`;
  - console shows `Ending X sessions: Xorg.` and `All processes ended within
    2 seconds`.
- The record_hang diagnostic was removed from /etc/init.d/end-user-sessions
  (`end-user-sessions` here is a copy of the live script).
- gdb and its 6 libraries were purged, and /var/log/xorg-exit-hang.log was
  deleted.
- The APT hook ran during that purge and left the patch in place.

## Reported upstream (2026-12-16)

- Devuan bug #994 (https://bugs.devuan.org/994), against
  xserver-xorg-core.
  - The text is in `devuan-bug-report.txt`.
  - The first mail went out as HTML.
- A follow-up mail attached `seatd-libseat-first-enable-input-lock.patch`
  (DEP-3, applies on top of 0001-Support-libseat.patch).
- The copies to the devuan-dev list wait for moderator approval (the
  sender is not a member), which is normal.
- Once a fixed xserver-xorg-core arrives, `xorg-seat-lock-fix` leaves the
  new binary alone and logs "left alone".
  - With Devuan's fix that is correct.
  - Then remove the hook, the tool and /var/lib/xorg-seat-lock-fix.
