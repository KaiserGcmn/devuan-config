"""Balance, louder than 100 %, where a program plays, programs that record, and the volume keys; with a sound server of its own."""
import os
import subprocess

import room

r = room.Room(304)
VOLUME = room.LIB + '/root/dwm-volume' if os.path.exists(room.LIB + '/root') else '/usr/local/bin/dwm-volume'
levels = lambda: [int(w[:-1]) for w in r.do('pactl', 'get-sink-volume', '@DEFAULT_SINK@').stdout.split('\n')[0].split() if w.endswith('%')]
near = lambda a, b: len(a) == len(b) and all(abs(x - y) <= 1 for x, y in zip(a, b))
try:
    os.symlink('/bin/true', r.home + '/bin/dunstify')
    os.symlink('/bin/true', r.home + '/bin/dwm-sound')
    for name in ('one', 'two'):
        r.do('pactl', 'load-module', 'module-null-sink', 'sink_name=' + name, 'sink_properties=device.description=Box-' + name)
    r.do('pactl', 'set-default-sink', 'one')
    r.do('pactl', 'set-sink-volume', 'one', '60%')
    r.page('sound')
    r.press('scale', 'Balance', 0.25)
    r.say(r.until(lambda: near(levels(), [60, 30])), 'the right speaker is half as loud: %s' % levels())
    for word, wanted in (('up', [65, 32]), ('down', [60, 30]), ('down', [55, 27])):
        r.do('sh', VOLUME, word)
        r.say(near(levels(), wanted), 'the key for %s keeps the balance: %s' % (word, levels()))
    for _ in range(12):
        r.do('sh', VOLUME, 'down')
    r.say(levels() == [0, 0], 'down to nothing')
    r.until(lambda: r.value('scale', 'Balance') is not None)
    r.press('scale', 'Balance', 0.5)
    r.do('pactl', 'set-sink-volume', 'one', '98%')
    for _ in range(2):
        r.do('sh', VOLUME, 'up')
    r.say(levels() == [100, 100], 'the key stops at 100 %%: %s' % levels())
    r.press('switch', 'Louder than 100 %')
    r.until(lambda: r.chosen() == {'sound_loud': True})
    for _ in range(3):
        r.do('sh', VOLUME, 'up')
    r.say(levels() == [115, 115] and r.until(lambda: '115 %' in r.texts()), 'louder: %s' % levels())
    r.picture('loud')
    r.press('switch', 'Louder than 100 %')
    r.say(r.until(lambda: levels() == [100, 100]) and r.until(lambda: r.chosen() == {}), 'back to 100 % at once')

    tone = r.start(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=440:duration=90', '-f', 'pulse', '-name', 'Player', 'x'], stderr=subprocess.DEVNULL)
    r.say(r.shows('Where Player plays'), 'a program that plays can be sent elsewhere')
    r.press('row', 'Where Player plays')
    r.press('button', 'Box-two')
    at = lambda: r.do('pactl', 'list', 'short', 'sink-inputs').stdout.split('\t')[1]
    two = next(line.split('\t')[0] for line in r.do('pactl', 'list', 'short', 'sinks').stdout.split('\n') if '\ttwo\t' in line)
    r.say(r.until(lambda: at() == two), 'it plays on the other one')
    ear = r.start(['ffmpeg', '-v', 'error', '-f', 'pulse', '-name', 'Recorder', '-i', 'one.monitor', '-t', '90', '-f', 'null', '-'], stderr=subprocess.DEVNULL)
    r.say(r.shows('Programs that record') and r.shows('Recorder'), 'a program that records is shown')
    r.picture('streams')
    tone.terminate()
    r.say(r.shows('No program plays anything now.'), 'the one that played goes away when it ends')
    level = lambda: r.do('pactl', 'list', 'source-outputs').stdout.partition('Volume:')[2].partition('%')[0].split()[-1:]
    r.press('scale', 'Recorder', 0.5)
    r.say(r.until(lambda: level() in (['49'], ['50'], ['51'])), 'the level of the recorder follows its slider: %s' % level())
    ear.terminate()
    r.say(r.until(lambda: 'Programs that record' not in r.texts()), 'and it goes away too')
finally:
    r.close()
