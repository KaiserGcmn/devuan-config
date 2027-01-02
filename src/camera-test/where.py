"""Which copy of the program is tested: $CAMERA_LIB, else the one beside these tests, else the installed one."""
import os
import sys

HERE, REAL = os.path.dirname(os.path.abspath(__file__)), os.path.expanduser('~%s' % os.environ.get('REAL_USER', ''))
LIB = os.path.realpath(next(filter(os.path.isdir, filter(None, (os.environ.get('CAMERA_LIB'), HERE + '/../lib', REAL + '/.local/lib')))))
COMMAND = os.path.join(os.path.dirname(LIB), 'bin/camera')
DESKTOP = os.path.isdir(LIB + '/bar_panels')        # the panels of devuan-config stand beside it
SWITCH = '/usr/local/libexec/camera-switch'         # so does their way to cut the camera off
sys.dont_write_bytecode = True
sys.path.insert(0, LIB)
