"""The own Wi-Fi network as a QR code, and the arrow at the Camera tile of quick settings."""
from desk import *

desk = Desk(236)
try:
    p = desk.camera()
    desk.key('q')
    desk.press('Share Wi-Fi')
    desk.check('the code shows and the camera rests', desk.wait(lambda q: q['page'] == 'share' and not q['on'], 3), desk.texts())
    time.sleep(0.4)
    desk.screen('code').save(desk.home + '/screen.png')
    from camera_app.codes import read_file, wifi_of
    got = [w and (w['name'], w['password']) for w in map(wifi_of, read_file(desk.home + '/screen.png'))]
    desk.check('it can be read from the screen', got == [('Ev; Ağı', 'a;b:c\\\\d9')], got)
    desk.check('the password does not show as text', 'a;b' not in desk.texts() and 'Ev; Ağı' in desk.texts())
    desk.key('Escape')
    desk.check('back', desk.wait(lambda q: q['page'] == 'view' and q['on'], 4))
    desk.end(p)
    for kind, said in (('none', 'not connected to Wi-Fi'), ('wpa-eap', 'needs more than a password'), ('open', 'Everyone who sees it can join')):
        p = desk.camera(OWN_WIFI=kind)
        desk.key('w')
        desk.check('network %s: %s' % (kind, said), desk.wait(lambda q: said in ' '.join(q['texts']), 3), desk.texts())
        desk.end(p)

    if DESKTOP:
        os.remove(desk.home + '/spots')
        with open(desk.home + '/bin/camera', 'w') as f:
            f.write('#!/bin/sh\ntouch "$HOME/opened"\n')
        os.chmod(desk.home + '/bin/camera', 0o755)
        with open(desk.home + '/messages', 'a') as f:
            p = desk.start(['/usr/bin/python3', HERE + '/panel.py'], stderr=f)
        desk.check('the panel has the arrow', desk.wait(lambda q: 'Photo, video, QR code, document' in q, 6), desk.texts())
        time.sleep(0.6)
        desk.screen('panel', desk.do('xdotool', 'search', '--name', '^Quick settings$').stdout.split()[-1])
        desk.press('Photo, video, QR code, document')
        time.sleep(0.6)
        desk.check('it opens the camera and closes the panel', os.path.exists(desk.home + '/opened') and p.poll() is not None)
finally:
    desk.close()
