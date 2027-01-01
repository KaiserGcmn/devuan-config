"""A wallpaper that saves power (dwm-wallpaper --powersave) plays on behind the panels of the bar, and stops for a program."""
import os
import socket
import subprocess
import threading
import time

import room

r = room.Room(315)
path, told = r.home + '/mpv.sock', []


def player():
    """Stands in for mpv: notes whether it was asked to pause."""
    while True:
        try:
            one, _ = server.accept()
        except OSError:
            return
        with one:
            words = one.recv(4096).decode()
            told.append('true' in words)
            one.sendall(b'{"request_id":1,"error":"success"}\n')


server = socket.socket(socket.AF_UNIX)
server.bind(path)
server.listen()
threading.Thread(target=player, daemon=True).start()
try:
    r.start(['/usr/local/bin/xwinwrap', '-ovr', '-ni', '-nf', '-b', '-s', '-st', '-sp', '-fdt', '-pause-hidden', path, '-pause-windows', '--', 'sleep', '100'],
            stderr=subprocess.DEVNULL)
    time.sleep(1)
    told.clear()
    for name, words in (('quick-settings', ()), ('quick-settings', ('power',)), ('notif-center', ()), ('bar-panel', ('cpu', '1500')), ('bar-panel', ('date', '1700'))):
        p = r.program(name, *words)
        there = r.until(lambda: r.windows(name) or r.windows('quick-settings'))
        time.sleep(0.8)                 # it looks 50 ms after the windows have stopped
        r.say(there and True not in told, 'it plays behind %s %s' % (name, ' '.join(words)))
        r.key('Escape')
        r.until(lambda: p.poll() is not None, 1)
        p.poll() is None and p.terminate()
        r.until(lambda: not r.windows(name), 2)
        told.clear()
    r.program('settings')
    r.say(r.until(lambda: told[-1:] == [True], 4), 'it stops for the window with the settings')
    r.key('Escape')
    r.say(r.until(lambda: told[-1:] == [False], 4), 'and goes on after it')
finally:
    r.close()
    server.close()
