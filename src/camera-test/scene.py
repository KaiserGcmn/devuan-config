"""A made camera that answers to its settings as the laptop's camera did on 2027-01-01: how late an exposure and a gain show
(the gain first), the picture that it loses when the exposure gets shorter, how much they do, how it sets itself, and the grey
that it sends when the picture stays dark."""
import io
import math
import random

from PIL import Image

WIDE, HIGH = 32, 18
RANGES = {'time': (10, 2500, 156), 'gain': (0, 100, 0)}
MEDIUM, GREY = 140, 51


class Camera:
    def __init__(self, scene, room=1.0, deaf=False, slopes=(4.3, 2.95), size=(480, 272)):
        """scene: the light of 32 x 18 fields. room: times so much. deaf: no gain while the exposure is automatic."""
        self.scene, self.room, self.deaf, self.slopes, self.size = scene, room, deaf, slopes, size
        self.values, self.queue, self.auto, self.dark, self.grey, self.data = {}, [], None, 0, False, [0] * len(scene)
        self.made, self.back, self.random, self.broken = (None, b''), 0, random.Random(1), False

    def write(self, values):
        last = self.queue[-1][1] if self.queue else self.values
        gain = {k: v for k, v in values.items() if k != 'time'}
        if values.get('time') != last.get('time'):      # first the gain with the exposure as it was
            both = {'gain': sum(gain.values())} if 'time' in last else {'lift': sum(gain.values())}
            self.queue.append([2, dict(both, **{k: v for k, v in last.items() if k == 'time'})])
            self.queue.append([self.random.randint(4, 7), dict(values)])
        else:
            self.queue.append([2, dict(values)])

    def seen(self, exposure):
        return [max(0, min(1, x * self.room * exposure) ** 0.5 * 1.08 - 0.08) * 255 for x in self.scene]

    def step(self):
        """The next picture, as 32 x 18 values."""
        self.broken = False
        for item in self.queue:
            item[0] -= 1
        while self.queue and self.queue[0][0] < 0:
            was, self.values = self.values, self.queue.pop(0)[1]
            if 'time' in was and 'time' not in self.values:
                self.auto, self.back = self.auto * 0.3, 10
            self.broken = self.values.get('time', 9999) < was.get('time', 9999)        # one that is broken off
        low, high = 1e-4, 1e4
        for _ in range(24):                     # the exposure with which the whole picture is medium bright
            middle = math.sqrt(low * high)
            low, high = (middle, high) if sum(self.seen(middle)) < MEDIUM * len(self.scene) else (low, middle)
        wish = min(low, 2.4)                    # it has no more
        self.auto = wish if self.auto is None else self.auto * (wish / self.auto) ** (0.5 if self.back > 0 else 0.12)
        self.back -= 1
        v, (by_itself, by_hand) = self.values, self.slopes
        self.data = self.seen(v['time'] * (1 + (by_hand - 1) * v['gain'] / 100) / 950 if 'time' in v else
                              self.auto * (1 + (0 if self.deaf else by_itself - 1) * v.get('lift', 0) / 100))
        whole = self.whole()
        self.dark = self.dark + 1 if whole < 40 and 'time' in v else 0
        self.grey = self.dark > 45 or self.grey and whole < 40
        if self.grey:
            self.data = [GREY] * len(self.data)

    def picture(self):
        self.step()
        greys = [round(x) for x in self.data]
        if greys != self.made[0]:               # most are like the one before, and that costs nothing
            image, out = Image.new('L', (WIDE, HIGH)), io.BytesIO()
            image.putdata(greys)
            image.resize(self.size, Image.NEAREST).convert('RGB').save(out, 'JPEG', quality=85)
            self.made = greys, out.getvalue()
        return self.made[1]

    def whole(self):
        return sum(self.data) / len(self.data)

    def spot(self, box):
        left, top, width, height = box
        found = [self.data[y * WIDE + x] for y in range(HIGH) for x in range(WIDE)
                 if left <= (x + .5) / WIDE <= left + width and top <= (y + .5) / HIGH <= top + height]
        return sum(found) / len(found)


def room(around, x, y, width, height, inside):
    """Fields of this light with a part that is different: fields from the left and the top."""
    return [inside if x <= i % WIDE < x + width and y <= i // WIDE < y + height else around for i in range(WIDE * HIGH)]
