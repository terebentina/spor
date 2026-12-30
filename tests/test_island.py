"""The island: its colours, its eye, its words and its microphone switch. Without a screen."""
import itertools
import os
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes import FakeBackend, el  # noqa: E402
from test_session_words import World  # noqa: E402
from spor import overlay as O  # noqa: E402
from spor.voice import CHUNK, Mic, QueueMic  # noqa: E402

LONG = ("click button 'Place order'\nSpends money or makes a binding order.\nThe order: Product: Wall paint, matt; Colour: Forest green; Tin: 5 litres; "
        "Delivery: Saturday 19 December; Name: Ann Lee; Street: Sea Road 5, Bergen. Should I?\nOr just say “yes” or “no”.")


class Colours(unittest.TestCase):
    def test_everything_can_be_read(self):
        for theme, more in itertools.product(O.LOOK, (False, True)):
            c = O.colours(theme, more)
            for ink, ground, least in (("text", "body", 7), ("soft", "body", 4.5), ("text", "field", 7), ("button_text", "button", 4.5), ("button_text", "button_on", 4.5),
                                       ("stop_text", "stop", 7), ("stop_text", "stop_on", 7), ("yes_text", "yes", 4.5), ("yes_text", "yes_on", 4.5),
                                       ("stop", "body", 3), ("yes", "body", 2.5), ("act", "body", 3), ("ask", "body", 3), ("done", "body", 3), ("blocked", "body", 3),
                                       ("on_sign", "done", 3), ("on_sign", "blocked", 3)):
                self.assertGreaterEqual(O.contrast(c[ink], c[ground]), least, (theme, more, ink, ground))

    def test_the_contrast_is_measured_as_the_standard_says(self):
        self.assertAlmostEqual(O.contrast("#000000", "#ffffff"), 21, 3)
        self.assertAlmostEqual(O.contrast("#777777", "#ffffff"), 4.48, 2)

    def test_more_contrast_leaves_nothing_grey(self):
        for theme in O.LOOK:
            c = O.colours(theme, True)
            self.assertEqual((c["soft"], c["line"]), (c["text"].replace("16181d", "000000"),) * 2)


class Eye(unittest.TestCase):
    STATES = ("idle", "listening", "thinking", "acting", "waiting", "paused", "checking", "done", "blocked", "guide")

    def test_every_state_stays_in_its_box(self):
        for st, still, t in itertools.product(self.STATES, (False, True), (0.03, 0.5, 2.0, 3.3)):
            for kind, *a in O.eye(st, t, [1, 1, 1], (0.7, 0.7), still):
                for x, y in ([a[:2]] if kind == "dot" else a[1]):
                    self.assertLessEqual(max(abs(x), abs(y)), 13, (st, kind))

    def test_each_state_looks_different(self):
        seen = {}
        for st in self.STATES:
            seen.setdefault(repr(O.eye(st, 1.0, still=True)), []).append(st)
        alike = [set(v) for v in seen.values() if len(v) > 1]
        self.assertLessEqual({frozenset(a) for a in alike}, {frozenset({"idle", "listening"}), frozenset({"thinking", "acting", "waiting", "guide"})}, alike)     # those differ by colour and words

    def test_closed_only_when_the_microphone_is_off(self):
        closed = O.eye("idle", 1.0, mic=False)
        self.assertNotEqual(closed, O.eye("idle", 1.0, mic=True))
        self.assertEqual(O.eye("acting", 1.0, mic=False), O.eye("acting", 1.0, mic=True))      # while it works it is awake

    def test_a_still_eye_does_not_move(self):
        for st in self.STATES:
            self.assertEqual(O.eye(st, 0.02, still=True), O.eye(st, 4.0, still=True), st)

    def test_it_blinks_shortly(self):
        half = [t / 100 for t in range(610) if O.blink(t / 100) < 0.6]
        self.assertTrue(half and max(half) < 0.2, half)


class Words(unittest.TestCase):
    def test_a_question_says_what_it_does(self):
        q, why = O.question_parts("click button 'Send'\nThis sends the mail to sara@example.org. Should I?\nOr just say “yes” or “no”.")
        self.assertEqual((q, why), ("Click “Send”?", "This sends the mail to sara@example.org."))
        self.assertEqual(O.question_parts("Press Shift+Delete?\nThis deletes for good.")[0], "Press Shift+Delete?")
        self.assertEqual(O.question_parts("type 'hello' into entry 'Message' + Return\nIt goes out.")[0], "Type “hello” into “Message” and press Enter?")

    def test_nothing_of_the_reason_is_lost(self):
        _, why = O.question_parts(LONG)
        for part in ("Wall paint, matt", "Forest green", "Sea Road 5, Bergen"):
            self.assertIn(part, why)

    def test_steps_in_plain_words(self):
        for said, shown in (("click button 'Save'", "Clicking “Save”"), ("open firefox", "Opening firefox"), ("key ctrl+s", "Pressing Ctrl+S"), ("", "")):
            self.assertEqual(O.human(said), shown)


class Switch(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.addCleanup(self.w.close)
        self.s = self.w.s
        self.mic = QueueMic()
        self.s.listener = types.SimpleNamespace(mic=self.mic, level=0.3, events=None, speaking=False)

    def last(self, key):
        return next((d[key] for d in reversed(self.w.ov.sent) if key in d), "never")

    def test_the_island_switches_the_microphone(self):
        self.w.ov.on_mic(False)
        self.assertTrue(self.mic.off.is_set() and self.s.microphone_off())
        self.assertIs(self.last("mic"), False)
        self.s._meter()
        self.assertEqual(self.last("level"), "never")
        self.w.ov.on_mic(True)
        self.assertFalse(self.mic.off.is_set())
        self.assertIs(self.last("mic"), True)

    def test_asleep_only_its_name_and_wake_up_count(self):
        self.w.hear("Hey Spor, go to sleep.")
        self.assertTrue(self.s.asleep and not self.s.quit.is_set())
        self.assertIs(self.last("mic"), False)
        n = len(self.w.ov.sent)
        for words in ("open the mail", "Hey Spor, open the mail", "wake up", "yes", "Spor"):
            self.w.hear("", "start")
            self.w.hear(words, "partial")
            self.w.hear(words)
        self.assertEqual((len(self.w.ov.sent), self.w.brain.seen, self.s.running()), (n, [], False))
        self.w.hear("Hey Spor, wake up.")
        self.assertFalse(self.s.asleep)
        self.assertIs(self.last("mic"), True)
        self.assertGreater(self.s.awake_until, time.time())

    def test_wake_up_and_do_something(self):
        self.w.hear("Hey Spor, stop listening")
        self.w.hear("Hey Spor, wake up and go through all the pages")
        self.assertTrue(self.s.running() and not self.s.asleep)

    def test_a_task_goes_on_while_it_sleeps_and_stop_still_stops_it(self):
        a = self.w.begin()
        self.w.hear("Hey Spor, go to sleep")
        self.assertTrue(self.s.asleep and self.s.running() and not a.stop_event.is_set())
        self.w.hear("stop")
        self.assertFalse(a.stop_event.is_set())          # without the name: the room
        self.w.hear("Hey Spor, stop", "partial")
        self.assertTrue(a.stop_event.is_set())

    def test_goodbye_still_ends_it(self):
        self.w.hear("Hey Spor, goodbye")
        self.assertTrue(self.s.quit.is_set())


class Asked(unittest.TestCase):
    def test_the_buttons_say_what_they_do_and_the_ring_stays(self):
        w = World(script=[{"action": "click", "id": 1, "effect": "sends"}] * 5)
        self.addCleanup(w.close)
        w.s.b = b = FakeBackend([el(1, "button", "Send")])
        b.overlay_hidden = True
        w.hear("Hey Spor, look at this page")
        t0 = time.time()
        while not w.ov.asked and time.time() - t0 < 5:
            time.sleep(0.01)
        self.assertEqual(w.ov.buttons, {"yes": "Send it", "no": "Don't send"})
        aim = [d["aim"] for d in w.ov.sent if d.get("aim")][-1]
        self.assertEqual((aim["label"], aim["hold"]), ("Click Send?", True))
        self.assertTrue(any("Reads" in d.get("sees", "") for d in w.ov.sent), [d for d in w.ov.sent if "sees" in d])


class RealSwitch(unittest.TestCase):
    """The program that reads the microphone is really gone while it is off (a stand-in for pw-record)."""

    def test_off_ends_the_program_and_on_starts_it_again(self):
        import tempfile
        d = Path(tempfile.mkdtemp())
        (d / "pw-record").write_text("#!/bin/sh\nexec cat /dev/zero\n")
        (d / "pw-record").chmod(0o755)
        got, mic = [], Mic()
        with mock.patch.dict(os.environ, PATH=f"{d}:{os.environ['PATH']}"):
            def read():
                for c in mic.chunks():
                    got.append(len(c))
                    time.sleep(0.002)
            t = threading.Thread(target=read, daemon=True)
            t.start()
            wait = lambda f: next((True for _ in range(300) if f() or time.sleep(0.01)), False)      # noqa: E731
            self.assertTrue(wait(lambda: len(got) > 5))
            first = mic.proc
            mic.switch(False)
            self.assertTrue(wait(lambda: first.poll() is not None))
            self.assertTrue(wait(lambda: got[-1] == 0))          # whoever was speaking is told: not heard to the end
            n = len(got)
            time.sleep(0.25)
            self.assertEqual((len(got), mic.problem), (n, ""))
            mic.switch(True)
            self.assertTrue(wait(lambda: len(got) > n + 5 and got[-1] == CHUNK))
            self.assertIsNot(mic.proc, first)
            mic.stop()
            t.join(3)
            self.assertFalse(t.is_alive())


if __name__ == "__main__":
    unittest.main()
