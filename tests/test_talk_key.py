"""A key instead of the name: press, speak, press again."""
import queue
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

import own_folders  # noqa: E402, F401

from spor import app, remote_speech, talk_key  # noqa: E402
from spor.session import Session  # noqa: E402
from spor.voice import CHUNK, Mic  # noqa: E402


class FakeMic(Mic):
    opened = []

    def __init__(self, source=None):
        super().__init__(source)
        self.opened.append(self)

    def chunks(self):
        while not self.stopped.is_set():
            time.sleep(0.002)
            yield np.full(CHUNK, 0.1, np.float32)


class Voice:
    said = 1.0

    def prob(self, chunk):
        return self.said


def counts(s):
    """The session's own way to know which recording is the newest, and whether Stop came since."""
    s._count, s._turn, s._newest, s._stopped, s._awaiting, s._asked_at, s._buttons = threading.Lock(), 0, 0, 0, False, 0.0, ("", "")
    s.recording_begins, s.late = lambda: Session.recording_begins(s), lambda r: Session.late(s, r)
    return s


class TalkKeyTest(unittest.TestCase):
    def setUp(self):
        FakeMic.opened, self.shown = [], []
        self.ears = Mic()
        self.s = counts(types.SimpleNamespace(events=queue.Queue(), speaker=None, listener=types.SimpleNamespace(mic=self.ears), running=lambda: False,
                                       show=lambda state, text="": self.shown.append(text), microphone_off=lambda: self.ears.off.is_set()))
        self.words = "open Firefox"
        stt = types.SimpleNamespace(hear=lambda audio: types.SimpleNamespace(text=self.words))
        self.better = mock.Mock(side_effect=lambda audio, words: words + " please")
        for p in (mock.patch.object(talk_key, "voice_finder", Voice), mock.patch.object(remote_speech, "better", self.better)):
            p.start()
            self.addCleanup(p.stop)
        self.k = talk_key.TalkKey(self.s, stt, key="Meta+Shift+Space", mic=FakeMic)

    def talk(self, end):
        self.k.press()
        self.assertEqual(self.s.events.get(timeout=2).kind, "start")
        for _ in range(500):
            if any("Speak now" in t for t in self.shown):
                break
            time.sleep(0.005)
        time.sleep(0.1)
        self.while_open = self.ears.off.is_set()
        end()
        return self.s.events.get(timeout=2)

    def test_what_is_said_between_two_presses_is_a_request_without_the_name(self):
        ev = self.talk(self.k.press)
        self.assertEqual((ev.kind, ev.text, ev.ours), ("final", "Hey Spor, open Firefox please", True))
        self.assertTrue(FakeMic.opened[0].stopped.is_set())
        self.assertFalse(self.k.recording())

    def test_the_name_is_not_listened_for_meanwhile_and_afterwards_only_if_it_was(self):
        self.talk(self.k.press)
        self.assertEqual((self.while_open, self.ears.off.is_set()), (True, False))
        self.shown.clear()
        self.ears.off.set()
        self.talk(self.k.press)
        self.assertTrue(self.ears.off.is_set())

    def test_the_microphone_switch_pressed_meanwhile_counts(self):
        self.talk(lambda: (self.k.name_listening(False), self.k.press()))
        self.assertTrue(self.ears.off.is_set())

    def test_stop_throws_it_away(self):
        self.assertEqual(self.talk(lambda: self.k.cancel(99)).text, "")
        self.better.assert_not_called()

    def test_yes_and_stop_do_not_wait_for_the_server(self):
        for self.words in ("Yes.", "Stop."):
            self.shown.clear()
            self.assertEqual(self.talk(self.k.press).text, "Hey Spor, " + self.words)
        self.better.assert_not_called()

    def test_silence_is_no_request(self):
        with mock.patch.object(Voice, "said", 0.0):
            self.assertEqual(self.talk(self.k.press).text, "")
        self.assertEqual(self.s.events.get(timeout=2).kind, "nothing_heard")
        self.better.assert_not_called()

    def test_the_setting_reaches_the_start_command(self):
        self.assertNotIn("--talk-key-only", app.start_args(app.DEFAULTS))
        self.assertIn("--talk-key-only", app.start_args({**app.DEFAULTS, "listen_for_name": False}))


if __name__ == "__main__":
    unittest.main()
