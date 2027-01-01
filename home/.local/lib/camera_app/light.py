"""The light for the spot that was clicked (2027-01-01).

By itself the camera makes the whole picture medium bright, so a face in front of a window is dark. Here the
brightness of the spot is read from the pictures, and the camera is set so that the spot is medium bright:

  brighter  the exposure stays automatic and the gain goes up. The camera does not work against it, and it shows
            after 3 pictures.
  darker    exposure by hand, because what is white already stays white with every other setting. Then the camera
            does not follow the light of the room any more, so follow() does that.

A new exposure shows after 4 to 8 pictures, a new gain earlier, so in between there are pictures that are far too
bright or dark. Those are not shown (hide). And nothing waits for a fixed time: landed() sees when a setting shows.
On a busy computer pictures wait in line; one that was taken before the last setting says nothing about it (due).

The camera could also do it by itself (region of interest, UVC 1.5), but it takes up to 3 seconds for it, keeps
the region after the program has ended, and only few cameras and new kernels have it.

look() runs in the thread of the pictures; what it wants is written to the camera in GTK's thread."""
import io
import math

from PIL import Image, ImageStat

TARGET = 130                # mean of the spot, 0 to 255; the camera aims at 140 for the whole picture
NEAR = 0.16                 # good enough: 17 % more or less light
FLOOR = 50                  # the whole picture stays brighter: below 40 for 2 seconds the camera takes it for
                            # its closed cover and sends grey
SIZE = 0.14                 # the spot: this share of the width of what is shown, as a square
# So many times more light at the highest gain, measured with the laptop's camera. Another one needs a step more.
WHILE_AUTO, WHILE_BY_HAND = 4.3, 2.95
LONGEST = 333               # a longer exposure would be fewer pictures a second
WORTH = 900                 # the exposure by hand that is like the automatic one, until it is known: a bright room
STEPS = 8                   # then it stays as it is
MOST_HIDDEN = 20            # pictures; the picture must not stand still for longer
MOST_OLD = 30               # pictures from before a setting; with more the clock of the camera is wrong
NOW_AND_THEN = 15           # pictures between two looks at the light of the room
GAIN, EXPOSURE, AUTO = 'gain', 'exposure', 'auto'       # what is on its way to the camera
EARLIEST = {GAIN: 1, EXPOSURE: 3, AUTO: 9}      # pictures before it can show
LATEST = {GAIN: 5, EXPOSURE: 11, AUTO: 30}      # after so many it has shown, even if nothing has changed
WRITE, LOST = 'write', 'lost'


def power(value):
    """The light that makes this brightness in the picture, as measured with the laptop's camera."""
    return ((value / 255 + 0.08) / 1.08) ** 2


def apart(a, b):
    """How different two brightnesses are: 0.1 is 10 % more or less light."""
    return abs(math.log(power(a) / power(b)))


def cells(image):
    return image.resize((8, 6), Image.BOX).tobytes()


def times(was, now):
    """So many times more light is in the picture now. Half of the cells decide, because people move; white ones cannot tell."""
    found = sorted(power(b) / power(a) for a, b in zip(was, now) if 12 < a < 240 and 12 < b < 250)
    return found[len(found) // 2] if len(found) > 11 else power(sum(now) / 48) / power(sum(was) / 48)


def is_flat(image):
    """The grey that the camera sends with its cover closed (51, and a small sign), and not a lamp in a dark room."""
    found = image.histogram()
    top = found.index(max(found))
    return 45 < top < 57 and sum(found[top - 3:top + 4]) > 0.95 * image.width * image.height


def around(x, y, part):
    """The spot around a point of the camera's picture, as shares of it: left, top, width, height.
    part: what is shown of it, because with zoom the spot is smaller."""
    width, height = SIZE * part[2], SIZE * part[3] * 16 / 9
    return max(0, min(1 - width, x - width / 2)), max(0, min(1 - height, y - height / 2)), width, height


class Light:
    def __init__(self, ranges, mains, by_hand=None, worth=None):
        """ranges: of Controls. by_hand: the exposure and the gain that the user has set, if so. worth: of the one before."""
        self.low, high, _own = ranges['time']
        self.gains = ranges.get('gain', (0, 0, 0))[1:]      # the highest and the usual one
        self.period = 10000 / (2 * mains)                   # a lamp flickers so often, in the units of the exposure
        self.top = max(self.low, int(min(LONGEST, high) // self.period * self.period)) or self.low
        self.time, self.gain = by_hand or (None, self.gains[1])     # no time: the exposure is automatic
        self.box = self.wish = None
        self.worth = worth
        self.deaf = self.gains[0] <= self.gains[1]      # the gain does nothing while the exposure is automatic
        self.writing = False            # a setting waits for GTK's thread
        self.hide = False               # the last picture is not to be shown
        self.sent, self.late = None, 0  # what is on its way to the camera, and the pictures since then
        self.since, self.old = None, 0  # when it was written, and the pictures from before that came later
        self.begin(None)

    def begin(self, box):
        self.box, self.done, self.steps, self.turns = box, False, 0, 0
        self.before = self.usual = self.last = self.was = None      # was: the cells before it went by hand, and what the gain did
        self.seen = 0, 0
        self.shown, self.hidden = None, 0           # the brightness before the pictures that are not shown
        self.off = self.calm = self.skip = 0
        self.bend = 1.0                 # for a camera whose pictures are brighter or darker than power() thinks
        self.asked = None

    def aim(self, box):
        """From another thread: this is the spot now."""
        self.done, self.wish = False, box

    def values(self):
        """What Controls.write() gets on top of the user's own settings."""
        if self.time is None:
            return {} if self.gain == self.gains[1] else {'lift': self.gain}
        return {'time': self.time, 'gain': self.gain}

    def written(self, at=None):
        """at: the time of it, by the clock of the pictures."""
        self.late, self.since, self.old, self.writing = 0, at, 0, False

    def compare_again(self):
        """The user has changed something else, for example the contrast."""
        self.usual, self.skip = None, 8

    def due(self, taken=None):
        """For each picture, with the time when it was taken: is this one to be looked at?"""
        if self.writing:
            return False
        if self.since is not None and taken is not None and taken < self.since and self.old < MOST_OLD:
            self.old, self.hidden = self.old + 1, self.hidden + self.hide
            self.hide = self.hide and self.hidden < MOST_HIDDEN
            return False
        self.late, self.skip = self.late + 1, self.skip - 1
        return self.wish is not None or self.box is not None and (not self.done or self.skip < 0)

    def send(self, what):
        """Another exposure than before is hidden until it is right."""
        if what != GAIN and self.shown is None:
            self.shown = self.seen
        self.sent, self.last = what, None
        return WRITE

    # -------- exposure and gain as one number
    def more(self, gain):
        """So many times more light with this gain."""
        high, own = self.gains
        return 1 if high <= own else 1 + ((WHILE_AUTO if self.time is None else WHILE_BY_HAND) - 1) * (gain - own) / (high - own)

    def gain_for(self, times):
        high, own = self.gains
        most = (WHILE_AUTO if self.time is None else WHILE_BY_HAND) - 1
        return own if high <= own else max(own, min(high, own + round((times - 1) / most * (high - own))))

    def by_hand(self):
        return self.time * self.more(self.gain)

    def set_by_hand(self, wanted):
        """What is on its way then, or None if nothing changes. The gain shows sooner, so the exposure stays if it can. Else it
        is as long as possible, in whole flickers of a lamp."""
        was, now = (self.time, self.gain), self.time
        self.time = now or 1
        most = self.more(self.gains[0])
        wanted = max(self.low, min(self.top * most, wanted))
        if not now or not 1 <= wanted / now <= most:
            self.time = max(self.low, round(wanted) if wanted < self.period else int(min(self.top, wanted) // self.period * self.period))
        self.gain = self.gain_for(wanted / self.time)
        return None if (self.time, self.gain) == was else GAIN if self.time == now else EXPOSURE

    # -------- each picture
    def look(self, jpeg):
        """WRITE: values() are new. LOST: the camera sends nothing but grey."""
        wish, self.wish = self.wish, None
        if wish:
            self.begin(wish)
        try:
            image = Image.open(io.BytesIO(jpeg))
            image.draft('L', (240, 135))        # an eighth of it, which takes a third of the time
            image = image.convert('L')
        except OSError:
            return None
        if self.time is not None and is_flat(image):
            self.hide = False
            return LOST
        if self.done:
            found = self.follow(image)
            self.writing = found == WRITE
            return found
        wide, high, (left, top, width, height) = *image.size, self.box
        spot = image.crop((int(left * wide), int(top * high), max(1, math.ceil((left + width) * wide)), max(1, math.ceil((top + height) * high))))
        spot, whole = ImageStat.Stat(spot).mean[0], ImageStat.Stat(image).mean[0]
        found = None
        if self.sent is None or self.landed(spot, whole):
            self.sent, self.seen = None, (spot, whole)
            found = self.go_on(spot, whole, cells(image))
            self.writing = found == WRITE
        self.hidden += self.hide
        self.hide = self.shown is not None and not self.done and self.hidden < MOST_HIDDEN and self.is_wild(spot, whole)
        return found

    def is_wild(self, spot, whole):
        """Neither like before nor right yet. On the way back to automatic it gets brighter step by step, which looks right."""
        was, all_was = self.shown
        if self.time is None:
            return power(spot) < 0.9 * power(was)
        return max(apart(spot, was), apart(whole, all_was)) > 0.1

    def landed(self, spot, whole):
        """Does the picture show what was sent?"""
        was, self.last = self.last, (spot, whole)
        if self.late < EARLIEST[self.sent]:
            return False
        changed = max(apart(spot, self.seen[0]), apart(whole, self.seen[1])) > 0.07
        steady = was is not None and max(apart(spot, was[0]), apart(whole, was[1])) < 0.06
        return changed and self.sent == GAIN or steady and (changed or self.sent == AUTO) or self.late > LATEST[self.sent]

    def go_on(self, spot, whole, now):
        self.steps += 1
        if self.asked:                          # did the last step do as much as it should?
            (was, step), self.asked = self.asked, None
            did, step = math.log(power(spot) / power(was)), math.log(step)
            if abs(step) > 0.3 and 5 < spot < 245 and did * step > 0:
                self.bend = max(0.6, min(1.6, step / did))
        wanted = 1 / 6 if spot > 248 else min(12, (power(TARGET) / power(spot)) ** self.bend)   # how white is white?
        if self.time is not None:
            if self.was:
                self.worth = self.by_hand() / times(self.was[0], now) / self.was[1]
            least = power(FLOOR) / power(whole)
            if wanted < least < 1.1 and (least > 0.85 or spot > 248 and (least > 0.65 or self.steps > 3)):
                return self.settle()            # as dark as it may get
            wanted = max(wanted, least)
        if self.before and self.time is None:   # a camera that does not listen to the gain while it does the rest?
            was, gain = self.before
            step = self.more(self.gain) / self.more(gain)
            if step > 1.3:
                self.before, self.deaf = None, power(spot) / power(was) < 1 + (step - 1) / 4
        if abs(math.log(wanted)) < NEAR or self.steps > STEPS:
            return self.settle()
        return self.by_gain(wanted, spot, now) if self.time is None else self.by_exposure(wanted, spot)

    def by_gain(self, wanted, spot, now):
        level = self.more(self.gain) * wanted   # of the light that the camera takes by itself
        gain = self.gains[1] if self.deaf else self.gain_for(level)
        if level > 0.8 and gain != self.gain and not self.deaf:
            if gain > self.gain and not self.before:
                self.before = spot, self.gain
            self.asked = spot, self.more(gain) / self.more(self.gain)
            self.gain = gain
            return self.send(GAIN)
        if wanted > 1 and not self.deaf or self.turns > 1 or self.turns and wanted > 0.6:
            return self.settle()                # as bright as it gets, or between what both ways can do
        self.turns += 1
        self.was, gain = (now, 1 if self.deaf else self.more(self.gain)), self.gain
        self.set_by_hand((self.worth or WORTH) * level if wanted < 1 else self.top * WHILE_BY_HAND)
        self.gain = gain                        # a new one would show before the exposure does; the next step sets it
        return self.send(EXPOSURE)

    def by_exposure(self, wanted, spot):
        was, gain = self.by_hand(), self.gain
        more = was * wanted > 1.1 * self.top * self.more(self.gains[0]) and not self.deaf and self.turns < 2 and (not self.turns or wanted > 1.7)
        what = None if more else self.set_by_hand(was * wanted)
        if what == EXPOSURE:
            self.gain = gain
        if what:
            self.asked = spot, self.by_hand() / was
            return self.send(what)
        if not more:
            return self.settle()
        self.turns += 1                         # the camera by itself can do more
        self.time, self.was = None, None
        self.gain = self.gain_for(0.8 * was * wanted / self.worth) if self.worth else self.gains[1]      # rather too dark first
        return self.send(AUTO)

    def settle(self):
        self.done, self.usual, self.off, self.calm, self.skip = True, None, 0, 0, 3
        self.hide, self.shown = False, None
        return None

    def follow(self, image):
        """The light of the room changes, but not because somebody moves: then most of the picture gets brighter or
        darker by as much. By itself the camera does that, if the gain is really not its own business."""
        self.skip = NOW_AND_THEN
        now = cells(image)
        if self.usual is None:
            self.usual = now
            return None
        changed = times(self.usual, now)
        if abs(math.log(changed)) < 0.25:
            self.off, self.calm = 0, self.calm + 1
            if self.time is None and self.calm > 5:
                self.skip = 1 << 40             # it is right, and the camera does the rest
            return None
        self.off += 1
        if self.off < 2:
            return None
        self.off = 0
        if self.time is None:
            if changed < 1 and self.gain > self.gains[1]:       # the camera took the gain back
                self.deaf, self.gain, self.done, self.steps, self.turns = True, self.gains[1], False, 0, 0
                self.seen = 0, 0
                return self.send(AUTO)
            self.usual = now
            return None
        whole = ImageStat.Stat(image).mean[0]
        return WRITE if self.set_by_hand(self.by_hand() * max(1 / changed, power(FLOOR) / power(whole))) else None
