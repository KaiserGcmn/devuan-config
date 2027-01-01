"""The light for a spot with the real camera, some seconds. Only brightness is read, no picture is kept or shown."""
from desk import *

SWITCH = '/usr/local/libexec/camera-switch'
desk = Desk(244, sound='real')
was_off = os.path.exists('/run/camera-off')


def fields():
    """{(x, y) on the screen: brightness}, 6 x 4 fields."""
    image = desk.screen('light').convert('L').crop((0, 8, 1920, 1088)).resize((6, 4), Image.BOX)
    return {(160 + 320 * (i % 6), 143 + 270 * (i // 6)): v for i, v in enumerate(image.tobytes())}


def spot(x, y):
    image = desk.screen('light').convert('L').crop((x - 120, y - 120, x + 120, y + 120))
    return round(sum(image.resize((1, 1), Image.BOX).tobytes()))


def click(what, x, y, hold):
    before, start = spot(x, y), time.monotonic()
    last = desk.see()['counted']['shown'][-1][0]
    desk.do('xdotool', 'mousemove', str(x), str(y), 'click', '1')
    good = desk.wait(lambda q: q.get('spot') and q['spot'][2], 6)
    took, seen = time.monotonic() - start, []
    while time.monotonic() - start < min(hold, 2.6):
        time.sleep(0.4)
        seen.append(spot(x, y))
    ticks = lambda: sum(map(int, open('/proc/%d/stat' % desk.child(p)).read().rsplit(')', 1)[1].split()[11:13]))
    used = ticks()
    time.sleep(3)
    print('    load of one core: %.1f %%' % ((ticks() - used) / 3), flush=True)
    after = desk.see()['counted']
    since = [(t, v) for t, v in after['shown'] if t >= last][:45]           # the first second and a half
    values = [v for _, v in since]
    print('    shown, ms and whole picture: %s' % ' '.join('%d:%d' % (t - last, v) for t, v in since[:30]), flush=True)
    print('    the longest gap between two pictures: %d ms; broken ones: %d came, %d were shown' % (
        max(b[0] - a[0] for a, b in zip(since, since[1:])), after['broken'], after['shown broken']), flush=True)
    ends = values[0], values[-1]
    desk.check('%s: no flash, nothing broken' % what, not after['shown broken'] and max(values) < 1.25 * max(ends) + 8 and min(values) > min(ends) / 1.25 - 8, values)
    # Before the load, because looking at each picture costs something too.
    whole = sum(fields().values()) / 24
    now = desk.see()['spot']
    print('    %s: %d -> %s after %.1f s, the whole picture %d, %s' % (what, before, seen, took, whole, now and now[1]), flush=True)
    # Only the first one counts, because people move. A white spot stays brighter if the whole picture would get too dark.
    desk.check('%s: right' % what, good and now and (abs(seen[0] - 130) <= 40 or seen[0] > 130 and whole < 62 or now[1].get('lift') == 100), (before, seen, now))
    return now and now[1]


try:
    p = desk.camera(0.1, PICTURE='camera', COUNT='1')
    desk.wait(lambda q: q.get('on') and q['page'] == 'view', 8)
    time.sleep(2.2)
    looks = [(time.sleep(0.15), fields())[1] for _ in range(8)]
    usual = looks[-1]
    spread = {at: max(f[at] for f in looks) - min(f[at] for f in looks) for at in usual}
    order = sorted((at for at in usual if spread[at] <= max(4, sorted(spread.values())[9])), key=usual.get)     # where nobody moves
    print('    by itself: the whole picture %d, fields %d to %d' % (sum(usual.values()) / 24, usual[order[0]], usual[order[-1]]), flush=True)
    click('dark', *order[1], 4)
    click('bright', *order[-2], 7)
    click('dark again', *order[1], 4)
    desk.key('l')
    time.sleep(3)
    now = fields()
    desk.check('L: as before', abs(sum(now.values()) - sum(usual.values())) / 24 < 25, (sum(usual.values()) / 24, sum(now.values()) / 24))
    desk.end(p)
finally:
    desk.close()
    if was_off and not os.path.exists('/run/camera-off'):
        subprocess.run(['sudo', '-n', SWITCH, 'off'])
