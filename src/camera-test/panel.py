"""The quick settings panel, with spy.py in it."""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, '/home/%s/.local/lib' % os.environ['REAL_USER'])
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib
import spy

GLib.timeout_add(60, spy.write)
command = '/home/%s/.local/bin/quick-settings' % os.environ['REAL_USER']
sys.argv = [command]
with open(command) as f:
    exec(compile(f.read(), command, 'exec'), {'__name__': '__main__', '__file__': command})
