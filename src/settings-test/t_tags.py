"""Colours of their own for the numbers of the workspaces: chosen on the Bar page, read by dwm at once and when it
starts, in the number, the mark below it and the line above the one that is shown. Needs a dwm that has it."""
import os
import subprocess
import time

import room

r = room.Room(295)


def dwm():
    """dwm again, with the settings of this test (the first one started before they were there)."""
    old = next(p for p in reversed(r.running) if p.args[0].endswith('/dwm'))
    old.kill()
    old.wait(5)
    r.start(old.args, env=r.env, stderr=subprocess.DEVNULL)
    time.sleep(0.7)


def numbers():
    """For each number the strongest colour of its place in the bar, of its mark and of the line above it."""
    bar = r.screen('bar').crop((62, 1172, 62 + 9 * 32, 1200))
    most = lambda box: max(bar.crop(box).getdata(), key=lambda p: (max(p) - min(p), sum(p)))
    return [(most((32 * i + 6, 6, 32 * i + 26, 22)), most((32 * i + 13, 23, 32 * i + 19, 25)), most((32 * i + 6, 0, 32 * i + 26, 2))) for i in range(9)]


near = lambda a, colour: all(abs(x - int(colour[i:i + 2], 16)) < 14 for x, i in zip(a, (1, 3, 5)))
wish = lambda: r.chosen().get('tag_colours', {})
GREEN, AMBER, RED = '#7dbb7a', '#dba94f', '#dc5f5f'
try:
    dwm()
    r.do('xsetroot', '-name', 'CPU  12%|RAM  38%|BAT  80%|DATE 24.12.2026|TIME 14:19:55')
    r.key('alt+3')
    r.start(['urxvt', '-e', 'sleep', '1000'], stderr=subprocess.DEVNULL)
    time.sleep(0.6)
    r.key('alt+1')
    r.do('xdotool', 'mousemove', '1700', '100')
    before = numbers()
    r.page('bar')
    r.say(r.shows('Numbers of the workspaces'), 'the page shows them')
    r.beside('Numbers of the workspaces', 434, 105)                 # green, for number 1
    r.say(r.until(lambda: wish() == {'1': GREEN}) and r.until(lambda: near(numbers()[0][0], GREEN)) and near(numbers()[0][2], GREEN),
          'the number and the line above it: %s' % (numbers()[0],))
    r.say(numbers()[1:] == before[1:], 'all others are as before')
    r.beside('Numbers of the workspaces', 358, 67)
    r.beside('Numbers of the workspaces', 472, 105)                 # amber, for number 3
    r.say(r.until(lambda: wish() == {'1': GREEN, '3': AMBER}) and r.until(lambda: near(numbers()[2][0], AMBER)) and near(numbers()[2][1], AMBER),
          'the mark of one with a window: %s' % (numbers()[2],))
    r.picture('tags')
    r.beside('Numbers of the workspaces', 918, 105)
    r.key('ctrl+a')
    r.do('xdotool', 'type', '101080')
    r.key('Return')
    r.say(r.until(lambda: wish().get('3', '') not in (AMBER, '#101080')) and max(numbers()[2][0]) > 120, 'a dark one is made lighter: %s' % wish().get('3'))
    r.key('ctrl+a')
    r.do('xdotool', 'type', 'nonsense')
    now = wish()
    r.key('Return')
    r.say(wish() == now, 'nonsense is not taken')
    r.beside('Numbers of the workspaces', 472, 105)
    r.press('button', 'Use for all')
    r.say(r.until(lambda: wish() == {str(n): AMBER for n in range(1, 10)}) and r.until(lambda: all(near(n[0], AMBER) for n in numbers())), 'the same for all')
    dwm()
    r.say(all(near(n[0], AMBER) for n in numbers()), 'they are there when dwm starts')
    r.beside('Numbers of the workspaces', 282, 105)                 # none, for number 3
    r.say(r.until(lambda: '3' not in wish()) and r.until(lambda: numbers()[2][0] == before[2][0]), 'one goes back to that of the bar')
    r.press('button', 'Reset')
    r.say(r.until(lambda: r.chosen() == {}) and r.until(lambda: numbers() == before), 'and all')
    # neon light
    def lit():
        """For each number how much brighter its place is than its own ground (the corner at the top is never written on)."""
        bar = r.screen('bar').crop((62, 1172, 62 + 9 * 32, 1200)).convert('L')
        return [sum(max(0, p - bar.getpixel((32 * i + 1, 14))) for p in bar.crop((32 * i, 0, 32 * i + 32, 28)).getdata()) for i in range(9)]
    dark = lit()
    r.press('button', 'The shown one')
    r.say(r.until(lambda: r.chosen() == {'tag_neon': 'shown'}) and r.until(lambda: lit()[0] > 1.4 * dark[0]), 'the one that is shown shines: %d, before %d' % (lit()[0], dark[0]))
    r.say(lit()[2:] == dark[2:], 'the others do not')
    r.key('alt+2')
    r.say(r.until(lambda: lit()[1] > 1.4 * dark[1] and lit()[4:] == dark[4:]), 'the light goes along: %s' % lit())
    r.key('alt+1')
    r.press('button', 'All')
    r.say(r.until(lambda: r.chosen() == {'tag_neon': 'all'}) and r.until(lambda: all(a > 1.4 * b for a, b in zip(lit(), dark))), 'all shine: %s, before %s' % (lit(), dark))
    r.press('button', 'Use for all') if wish() else None
    r.picture('tags-neon')
    r.screen('tags-neon-bar').crop((0, 1172, 420, 1200)).resize((1680, 112)).save(os.environ['SHOTS'] + '/bar-neon.png') if os.environ.get('SHOTS') else None
    once = lit()
    for second in range(5):
        r.do('xsetroot', '-name', 'CPU  12%%|RAM  38%%|BAT  80%%|DATE 24.12.2026|TIME 14:19:5%d' % second)
    time.sleep(0.3)
    r.say(lit() == once, 'it does not grow when the bar is drawn again')
    dwm()
    r.say(r.until(lambda: lit() == once), 'it is there when dwm starts')
    r.press('button', 'Off')
    r.say(r.until(lambda: r.chosen() == {}) and r.until(lambda: numbers() == before and lit() == dark), 'and off it is as before')
    with open(r.config + '/dwm-tags.conf', 'w') as f:
        f.write('1 %s\n0 #ffffff\n10 #ffffff\n-3 #ffffff\n2 red\n3 #12345\n4\n5 #1234567\nnine #ffffff\n%s\n9 %s' % (RED, 'x' * 5000, RED))
    dwm()
    r.say([near(n[0], RED) for n in numbers()] == [True] + 7 * [False] + [True], 'lines that are none do no harm')
finally:
    r.close()
