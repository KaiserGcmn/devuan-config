"""The light for a spot (light.py) with a made camera: many rooms by chance, and what can happen afterwards."""
import itertools
import math
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [os.environ.get('CAMERA_LIB') or os.path.expanduser('~/.local/lib'), os.path.expanduser('~/.local/lib')]
from camera_app import light
from scene import HIGH, RANGES, WIDE, Camera, room

WHOLE = 0, 0, 1, 1
CLOCK = itertools.count()       # when a picture was taken or a setting was written


def check(what, good, more=''):
    print('ok ' if good else 'BAD', 't_light -', what, '' if good else more, flush=True)


def go(camera, state, pictures, behind=0):
    """As window.py does it. The picture with which it was right for good, and how often it was written. camera.wild: the pictures
    that were shown and are more than half as bright or dark again as the ones before and at the end. behind: so many pictures wait
    in line, as on a busy computer."""
    writes = 0
    done = None
    made = lambda: (next(CLOCK), camera.picture(), camera.broken, camera.whole())
    line = [made() for _ in range(behind)]
    camera.wild, start, shown = 0, camera.whole(), []
    for n in range(pictures):
        line.append(made())
        taken, jpeg, broken, whole = line.pop(0)
        if broken:
            continue
        if state.due(taken):
            found = state.look(jpeg)
            if found == light.LOST:
                return 'lost', writes
            if found == light.WRITE:
                writes += 1
                camera.write(state.values())
                state.written(next(CLOCK))
        if not state.hide:
            shown.append(whole)
        done = None if not state.done else done or n + 1
    end = camera.whole()
    camera.wild = sum(light.power(v) > 1.5 * light.power(max(start, end)) or light.power(v) < light.power(min(start, end)) / 1.5 for v in shown)
    return done, writes


def looks(camera, state, pictures):
    """So many of them are looked at."""
    real, count = state.look, []
    state.look = lambda jpeg: (count.append(1), real(jpeg))[1]
    go(camera, state, pictures)
    state.look = real
    return len(count)


def by_chance(seed, behind=0):
    """Three clicks in each of some rooms: what is wrong, and the pictures that it took."""
    r, wrong, took, wild = random.Random(seed), [], [], 0
    for turn in range(12):
        x, y, width, height = r.randrange(20), r.randrange(8), r.randrange(6, 12), r.randrange(5, 10)
        scene = [v * r.uniform(0.8, 1.2) for v in room(r.uniform(0.05, 0.2), x, y, width, height, math.exp(r.uniform(0, 3.2)))]
        camera = Camera(scene, math.exp(r.uniform(-0.5, 3.5)), turn % 4 == 3, (r.uniform(3, 6), r.uniform(2, 4.5)))
        state = light.Light(RANGES, 50)
        for _ in range(30):
            camera.step()
        spots = [light.around((x + width / 2) / WIDE, (y + height / 2) / HIGH, WHOLE), light.around(r.random(), r.random(), WHOLE)]
        r.shuffle(spots)
        for spot in (*spots, spots[0]):
            before = camera.spot(spot)
            state.aim(spot)
            done, writes = go(camera, state, 90 + 10 * behind, behind)
            after, now = camera.spot(spot), state.values()
            end = now.get('lift') == 100 or now.get('time') == 300 and now['gain'] == 100 if after < 130 else \
                now.get('time') == 10 or camera.whole() < (68 if after < 248 else 88)     # it cannot do more
            if done in (None, 'lost') or writes > 9 or camera.grey or not (100 <= after <= 163 or end):
                wrong.append((seed, turn, round(before), round(after), round(camera.whole()), now, done, writes))
            took.append(done if isinstance(done, int) else 90)
            wild += camera.wild > 0
    return wrong, took, wild


if __name__ == '__main__':
    with ProcessPoolExecutor(6) as pool:
        found, late = pool.map(by_chance, range(5)), pool.map(by_chance, [5, 6, 7, 8], [3, 4, 6, 10])
        found, late = list(found), list(late)
    wrong, took = sum((w for w, _, _ in found), []), sorted(sum((t for _, t, _ in found), []))
    check('%d clicks in rooms by chance: right, or nothing more to get' % len(took), not wrong, wrong[:5])
    wrong = sum((w for w, _, _ in late), [])
    check('the same on a busy computer, with 3 to 10 pictures in line', not wrong, wrong[:5])
    check('half of them within 0.4 s', took[len(took) // 2] <= 12, took[len(took) // 2])
    check('nearly all within a second', took[len(took) * 19 // 20] <= 30, took[len(took) * 19 // 20])
    check('no flash while it changes', sum(w for _, _, w in found) <= len(took) // 50, sum(w for _, _, w in found))
    print('    pictures until it is right: half %d, 95 %% %d, most %d; flashes %d' % (took[len(took) // 2], took[len(took) * 19 // 20], took[-1], sum(w for _, _, w in found)))

    face, window = light.around(0.25, 0.75, WHOLE), light.around(0.75, 0.25, WHOLE)
    back_lit = room(0.04, 16, 0, 16, 11, 1.0)
    camera, state = Camera(back_lit, 4), light.Light(RANGES, 50)
    for _ in range(30):
        camera.step()
    dark = camera.spot(face)
    state.aim(face)
    go(camera, state, 60)
    check('a face in front of a window: brighter, and the camera goes on by itself', dark < 95 and 112 < camera.spot(face) < 148 and
          'time' not in state.values(), (dark, camera.spot(face), state.values()))
    camera.room = 9
    go(camera, state, 90)
    check('the room gets brighter: still right', 105 < camera.spot(face) < 155, camera.spot(face))
    looked = looks(camera, state, 300)
    check('then no picture is looked at any more', looked == 0, looked)
    state.aim(window)
    go(camera, state, 60)
    check('the window instead: darker, by hand', 112 < camera.spot(window) < 160 and 'time' in state.values(), (camera.spot(window), state.values()))
    now = camera.spot(window)
    camera.room = 20
    go(camera, state, 120)
    check('the room gets brighter: it follows', abs(camera.spot(window) - now) < 22, (now, camera.spot(window)))
    now, values = camera.spot(window), state.values()
    camera.scene = list(back_lit)
    for i in range(WIDE * HIGH):                    # somebody walks past the window
        if 16 <= i % WIDE < 24 and i // WIDE < 11:
            camera.scene[i] = 0.05
    go(camera, state, 120)
    check('somebody in front of the window: nothing changes', state.values() == values, (values, state.values()))
    camera.scene = back_lit
    go(camera, state, 60)
    looked = looks(camera, state, 300)
    check('by hand: two looks a second', 15 <= looked <= 22, looked)
    camera.scene = room(0.002, 16, 0, 16, 9, 0.002)
    check('the cover is closed or the lamp is off: the camera gets it back', go(camera, state, 200)[0] == 'lost')

    r = random.Random(1)                            # no real room is of one grey
    camera, state = Camera([v * r.uniform(0.6, 1.4) for v in room(0.01, 20, 4, 3, 3, 5.0)], 6), light.Light(RANGES, 50)
    for _ in range(30):
        camera.step()
    state.aim(light.around(21.5 / WIDE, 5.5 / HIGH, WHOLE))
    found = go(camera, state, 200)
    check('a lamp in a dark room: never so dark that the camera sends grey', found[0] != 'lost' and not camera.grey and camera.whole() > 42, (found, camera.whole()))

    camera, state = Camera(back_lit, 6), light.Light(RANGES, 50, (33, 0))
    camera.values = {'time': 33, 'gain': 0}
    state.aim(face)
    go(camera, state, 90)
    check('it goes on from what was set by hand', 105 < camera.spot(face) < 155, (camera.spot(face), state.values()))
    for mains, whole in ((50, 100), (60, 83)):
        state = light.Light(RANGES, mains)
        times = set()
        for wanted in range(10, 1000, 7):
            state.set_by_hand(wanted)
            times.add(state.time)
            assert abs(state.by_hand() / min(max(wanted, 10), state.top * 2.95) - 1) < 0.09, (wanted, state.values())
        check('%d Hz: a long exposure is a whole number of flickers' % mains, {t for t in times if t >= whole} <= {whole * n + d for n in (1, 2, 3, 4) for d in (0, 1)}, times)
    state = light.Light({'time': (10, 333, 156)}, 50)
    camera = Camera(back_lit, 9)
    state.aim(window)
    found = go(camera, state, 90)
    check('a camera without a gain', isinstance(found[0], int) and state.values()['gain'] == 0, (found, state.values()))
    left, top, width, height = light.around(0.99, 0.01, (0.5, 0.0, 0.5, 0.5))
    check('with zoom the spot is smaller, and it stays in the picture', abs(width - 0.07) < 1e-9 and top == 0 and left + width <= 1 and abs(width * 16 - height * 9) < 1e-9)
    check('a broken picture does no harm', light.Light(RANGES, 50).look(b'\xff\xd8\xff\xe0broken') is None)
