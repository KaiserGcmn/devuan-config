"""The camera starts before its window (early.py): killed or closed before the window, two starts, camera on before.
With the real camera, no picture is kept or shown."""
import os, signal, time
from desk import *
S = '/usr/local/libexec/camera-switch'; off = lambda: os.path.exists('/run/camera-off')
B = os.path.join(os.environ['CAMERA_LIB'], '../bin/camera') if os.environ.get('CAMERA_LIB') else os.path.expanduser('~/.local/bin/camera')
was_off = off()
def switch(w): subprocess.run(['sudo', '-n', S, w]); time.sleep(.5)
def until(f, s=6):
    e = time.time() + s
    while time.time() < e:
        if f(): return True
        time.sleep(.02)
    return False
used = lambda: subprocess.run('fuser -s /dev/video*', shell=True, stderr=subprocess.DEVNULL).returncode == 0
kids = lambda p: subprocess.run(['pgrep', '-P', str(p.pid)], capture_output=True, text=True).stdout.split()
desk = Desk(260 + os.getpid() % 30, sound='none')
def go(): return subprocess.Popen(['/usr/bin/python3', B], env=dict(desk.env, XDG_CACHE_HOME=REAL + '/.cache'), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
ok = lambda n, v: print('ok ' if v else 'BAD', 't_early -', n, flush=True)
try:
    switch('off')
    for wait in (.08, .16, .25, .45):
        p = go(); time.sleep(wait); k = kids(p); [os.kill(int(x), signal.SIGKILL) for x in k]; p.wait(8); ok('killed after %.2f s: the camera goes off' % wait, until(off, 3) and not used())
    for wait in (.1, .3):
        p = go(); time.sleep(wait); p.terminate(); p.wait(8); ok('ended after %.2f s: the camera goes off' % wait, until(off, 3) and not used())
    a = go(); time.sleep(.05); b = go()
    one = until(lambda: a.poll() is not None or b.poll() is not None, 6); ok('two starts at once: one window stays', one and (a.poll() is None or b.poll() is None))
    time.sleep(1.2); ok('  and its camera works', used() and not off())
    p = a if a.poll() is None else b; c = go(); c.wait(6); time.sleep(.3); ok('a later start changes nothing', p.poll() is None and used() and not off())
    p.terminate(); p.wait(8); ok('  closed: off', until(off, 3))
    switch('on'); p = go(); until(used, 4); time.sleep(.8); p.terminate(); p.wait(8); time.sleep(.4); ok('on before: stays on afterwards', not off() and not used())
finally:
    switch('off' if was_off else 'on')
    open(desk.home + '/messages', 'a').close()
    for q in reversed(desk.running): q.terminate(); q.wait()
    shutil.rmtree(desk.home, ignore_errors=True)
