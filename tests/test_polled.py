"""A screen that does not say when it changes (X11) is asked again and again, but only while it matters
(backends/polled.py). Drawn pictures here; bench/moving_targets.py --screen x11 uses real windows."""
import math
import time
import unittest
from unittest import mock

import numpy as np

import own_folders  # noqa: E402, F401

from spor import aim, lead
from spor.backends import polled
from spor.backends.base import Late
from test_lead import H, W, alone, lit, strip


class Asked(polled.Polled):
    """A drawn screen that has to be asked."""
    overlay_hidden = True
    pointer_box = cursor = lambda self: None  # noqa: E731

    def __init__(self, scene, v):
        super().__init__()
        self.scene, self.v, self.t0, self.asked, self.shut = scene, v, time.monotonic(), 0, False

    def screen_size(self): return W, H
    def active_window(self): return {"id": "w1", "cls": "shop"}
    def windows(self): return [{"id": "w1", "box": (0, 0, W, H)}]
    def focus_boxes(self): return [(0, 0, W, H)]

    def snap(self, box=None):
        if self.shut:
            raise OSError("the password screen")
        self.asked += 1
        g = self.scene(self.v, time.monotonic() - self.t0)[0]
        l, t, w, h = box or (0, 0, W, H)
        return np.repeat(g[t:t + h, l:l + w, None], 3, 2)


class PolledTest(unittest.TestCase):
    def test_what_shows_nothing_new_is_no_new_picture(self):
        b = Asked(strip, 0)
        self.assertEqual(b.still(True).ts, b.still(True).ts)
        with b.film() as f:
            t = time.monotonic()
            self.assertIsNone(f.next(0.1))
            self.assertLess(time.monotonic() - t, 0.3)
        b.v = 300
        with b.film() as f:
            one, two = f.next(0.5), f.next(0.5)
            self.assertGreater(two.ts, one.ts)

    def test_it_looks_only_while_the_model_thinks(self):
        b = Asked(strip, 240)
        self.assertEqual(b.asked, 0)
        b.remember()
        time.sleep(0.8)
        self.assertGreater(len(b.memory.shots), 4)
        b.remember(False)
        time.sleep(0.4)
        n = b.asked
        time.sleep(0.4)
        self.assertEqual((b.memory, b.asked), (None, n))

    def test_a_question_that_stays_open(self):
        """The rest would be missing from the film, so there is none."""
        b = Asked(strip, 240)
        with mock.patch.object(polled, "LONGEST", 0.2):
            b.remember()
            time.sleep(0.8)
        self.assertIsNone(b.memory)

    def test_the_password_screen(self):
        b = Asked(strip, 240)
        b.remember()
        time.sleep(0.2)
        b.shut = True
        time.sleep(0.6)
        self.assertIsNone(b.memory)
        self.assertIsNone(b.still(True))

    def test_after_the_end_nobody_looks(self):
        """Spor crashed when it quit on X11: one more picture was asked for after the connection to the screen was closed."""
        from spor.backends.x11desktop import X11Desktop
        b = X11Desktop()
        b.size = (W, H)                 # and no connection
        b.remember()
        time.sleep(0.3)
        self.assertIsNone(b.memory)
        self.assertRaises(OSError, b.snap)
        c = Asked(strip, 240)
        c.remember()
        time.sleep(0.2)
        c.stop()
        time.sleep(0.4)
        n = c.asked
        time.sleep(0.3)
        self.assertEqual((c.memory, c.asked), (None, n))

    def test_the_click_goes_to_where_it_will_be(self):
        for scene, k, v in ((strip, 2, 200), (alone, 0, 200)):
            b = Asked(scene, v)
            b.remember()
            was = b.still(True)
            x, y = scene(v, was.ts - b.t0)[1](k)
            time.sleep(1.0)
            f = aim.check(b, was, x, y)
            at = time.monotonic() + b.lag() - b.t0
            b.remember(False)
            self.assertEqual(f.say, "moves", (scene.__name__, f))
            self.assertLess(math.dist((f.x, f.y), scene(v, at)[1](k)), 0.05 * v + 4, (scene.__name__, f))

    def test_how_long_a_click_takes_is_measured(self):
        """The button is drawn pressed 60 ms after the mouse was told to press it."""
        def pressed(v, t):
            g = strip(0, 0)[0].copy()
            if t > b.down + 0.06:
                g[300:340, 95:180] -= 40
            return g, None
        b = Asked(pressed, 0)
        b.down = 1e9
        self.assertEqual(b.lag(), lead.LEAD)
        for _ in range(3):
            b.down = 1e9
            time.sleep(0.02)
            b._echo(110, 320)
            b.down = time.monotonic() - b.t0
            time.sleep(0.25)
        self.assertEqual(len(b.echoes["shop"]), 3)
        self.assertAlmostEqual(b.lag(), 0.06, delta=0.025)

    def test_also_on_something_that_moves(self):
        """The button gets darker 60 ms after the mouse was told to go there, wherever it is by then."""
        b = Asked(strip, 240)
        for n in range(3):
            b.scene, b.t0 = strip, time.monotonic()
            b.remember()
            was = b.still(True)
            x, y = strip(240, was.ts - b.t0)[1](2)
            time.sleep(0.5)
            f = aim.check(b, was, x, y)
            b.remember(False)
            self.assertEqual(f.say, "moves")
            b.scene = lit(strip, 2, time.monotonic() - b.t0 + 0.06)
            b._echo(f.x, f.y, f.way)
            time.sleep(0.25)
        self.assertEqual(len(b.echoes["shop"]), 3)
        self.assertAlmostEqual(b.lag(), 0.06, delta=0.025)

    def test_too_late(self):
        b = Asked(strip, 0)
        b._on_time(0.0)
        b._on_time(time.monotonic() + 1)
        with self.assertRaises(Late):
            b._on_time(time.monotonic() - 0.01)
        with self.assertRaises(Late):
            b._on_time(time.monotonic() - 5)          # not even if it took that long


if __name__ == "__main__":
    unittest.main()
