"""Listening and speaking by the models of a saved service, with nothing of them on this computer."""
import contextlib
import http.client
import io
import json
import os
import queue
import ssl
import sys
import threading
import time
import types
import unittest
import wave
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]
import numpy as np  # noqa: E402
import test_own_server as own  # noqa: E402
from test_own_server import OMLX, wav  # noqa: E402
from test_session_words import World  # noqa: E402
from test_talk_key import FakeMic, Voice, counts  # noqa: E402

from spor import app, cli, cloud, doctor, phone, providers, remote_speech as rs, speech, talk_key, videowatch, voice  # noqa: E402

EARS, VOICE = "parakeet-tdt-0.6b-v3", "Kokoro-82M"
REAL = voice.subprocess.Popen
SOUND = np.full(16000, 0.1, np.float32)


class Hosted(own.WithServer):
    def setUp(self):
        super().setUp()
        self.add_omlx()
        self.played = []
        never = mock.Mock(side_effect=AssertionError("a speech model was loaded on this computer"))
        for p in (mock.patch.object(speech, "shared", never), mock.patch.object(speech, "fetch", never),
                  mock.patch.object(voice.osp, "data_dir", lambda: self.dir),
                  mock.patch.object(voice.subprocess, "Popen", self.popen), mock.patch.object(talk_key, "voice_finder", Voice),
                  mock.patch.object(rs, "open_programs", lambda: [])):
            p.start()
            self.addCleanup(p.stop)

    def popen(self, cmd, *a, **k):
        self.assertNotIn("node", Path(cmd[0]).name)
        if cmd[0] != "pw-play":
            return REAL(cmd, *a, **k)
        with wave.open(cmd[-1]) as w:
            self.played.append(round(w.getnframes() / w.getframerate(), 1))
        return types.SimpleNamespace(wait=lambda: None, poll=lambda: 0)

    def elsewhere(self, ears=EARS, says=VOICE, voice=""):
        rs.save("omlx", ears)
        rs.save("omlx", says, voice, job=rs.SPEAKING)
        app.save({**app.DEFAULTS, "listen_for_name": False})

    def until(self, true, seconds=3.0):
        end = time.time() + seconds
        while not true() and time.time() < end:
            time.sleep(0.01)
        self.assertTrue(true())


class ChoiceTest(Hosted):
    def test_the_three_states(self):
        self.assertEqual((rs.state(rs.LISTENING), rs.state(rs.SPEAKING)), ("here", "here"))
        self.elsewhere(voice="bf_emma")
        self.assertEqual((rs.state(rs.LISTENING), rs.state(rs.SPEAKING)), ("hosted", "hosted"))
        self.assertEqual(rs.saved(rs.SPEAKING)["voice"], "bf_emma")
        providers_left = cloud.services_dir() / "omlx.json"
        providers_left.unlink()                                  # the service is deleted in the window
        self.assertEqual((rs.state(rs.LISTENING), rs.state(rs.SPEAKING)), ("unset", "unset"))
        self.assertEqual(rs.chosen(rs.LISTENING)["model"], EARS)
        rs.forget(rs.SPEAKING)
        self.assertEqual((rs.state(rs.LISTENING), rs.state(rs.SPEAKING)), ("unset", "here"))

    def test_a_damaged_choice_is_not_this_computer(self):
        cloud.services_dir().mkdir(exist_ok=True)
        for text in ("", "[]", '{"service": "omlx"}', '{"service": "omlx", "model": ""}'):
            (cloud.services_dir() / "speech").write_text(text)
            self.assertEqual(rs.state(), "unset", text)

    def test_a_choice_is_no_service(self):
        self.elsewhere()
        self.assertEqual([s["name"] for s in cloud.extra_services()], ["omlx"])
        self.assertEqual(sorted(p.name for p in cloud.services_dir().iterdir()), ["omlx.json", "omlx.key", "speech", "voice"])

    def test_the_lists_have_only_what_fits_and_a_silent_service_hides_nobody(self):
        providers.add("custom", "k", "x", name="gone", url="http://localhost:9/v1")
        for job, model in ((rs.LISTENING, EARS), (rs.SPEAKING, VOICE)):
            models, problems = rs.offered(job)
            self.assertEqual(models, [("omlx", model)])
            self.assertEqual(len(problems), 1)
            self.assertIn("gone", problems[0])

    def test_without_types_the_name_tells_what_a_model_is_for(self):
        names = ["Kokoro-82M", "csm-1b", "tts-1", "whisper-large-v3", "Qwen3.8-35B", "bge-m3-embed"]
        with mock.patch.object(own, "MODELS", [(n, None) for n in names]):
            p = providers.provider("omlx")
            self.assertEqual({m.name for m in providers.read_models(p, "right-key", self.url, speaks=True)}, {"Kokoro-82M", "csm-1b", "tts-1"})
            self.assertEqual([m.name for m in providers.read_models(p, "right-key", self.url, hears=True)], ["whisper-large-v3"])
            self.assertEqual([m.name for m in providers.read_models(p, "right-key", self.url)], ["Qwen3.8-35B"])

    def test_voices_come_from_the_server_and_are_never_a_must(self):
        self.elsewhere()
        there = rs.saved(rs.SPEAKING)
        self.assertEqual(rs.voices(there), ["af_heart", "bf_emma"])
        OMLX.fails = {"/v1/audio/voices": (404, {"detail": "Not Found"})}
        self.assertEqual(rs.voices(there), [])

    def test_what_the_windows_offer_and_save(self):
        found = [("omlx", EARS)]
        self.assertEqual(rs.options(rs.LISTENING, "exact")[1], "exact")
        self.assertTrue(rs.pick(rs.LISTENING, f"omlx/{EARS}"))                       # from this computer to a service: after a restart
        self.assertFalse(rs.pick(rs.LISTENING, "omlx/openai/whisper"))               # a model with a "/" in its name; another one of a service counts at once
        self.assertEqual(rs.chosen(rs.LISTENING)["model"], "openai/whisper")
        values, now = rs.options(rs.LISTENING, "quick")
        self.assertEqual((now, [v for v, _ in values]), ("omlx/openai/whisper", ["quick", "exact", "omlx/openai/whisper"]))      # before a service has answered
        self.assertEqual(len(rs.options(rs.LISTENING, "quick", found)[0]), 4)
        (cloud.services_dir() / "omlx.key").unlink()
        self.assertIn("cannot be used", dict(rs.options(rs.LISTENING, "quick")[0])[now])
        rs.save("", "")
        self.assertEqual(rs.options(rs.LISTENING, "quick")[0][0], ("unset", "Not chosen yet"))
        rs.pick(rs.LISTENING, "unset")
        self.assertEqual(rs.state(), "unset")
        rs.pick(rs.LISTENING, "quick")
        self.assertEqual(rs.state(), "here")

    def test_a_hosted_choice_switches_the_name_off_in_the_same_moment(self):
        """Whatever window it is made in, and however that window is closed."""
        app.save({**app.DEFAULTS, "listen_for_name": True, "mic": "a microphone"})
        rs.pick(rs.LISTENING, f"omlx/{EARS}")
        self.assertEqual((rs.state(), app.load()["listen_for_name"], app.load()["mic"]), ("hosted", False, "a microphone"))
        self.assertFalse(cli.hears_here(types.SimpleNamespace(talk_key_only=False)))
        app.change(listen_for_name=True)
        rs.pick(rs.SPEAKING, f"omlx/{VOICE}")
        self.assertTrue(app.load()["listen_for_name"])
        rs.pick(rs.LISTENING, "exact")
        self.assertEqual((rs.state(), app.load()["listening"], app.load()["listen_for_name"]), ("here", "exact", True))

    def test_a_choice_that_cannot_be_saved_leaves_the_name_on(self):
        app.save(app.DEFAULTS)
        with mock.patch.object(rs, "save", side_effect=PermissionError), self.assertRaises(OSError):
            rs.pick(rs.LISTENING, f"omlx/{EARS}")
        self.assertEqual((rs.state(), app.load()["listen_for_name"]), ("here", True))

    def test_another_model_does_not_keep_the_voice_of_the_one_before(self):
        rs.save("omlx", VOICE, "bf_emma", job=rs.SPEAKING)
        rs.pick(rs.SPEAKING, f"omlx/{VOICE}")
        self.assertEqual(rs.chosen(rs.SPEAKING)["voice"], "bf_emma")
        rs.pick(rs.SPEAKING, "omlx/other-tts")
        self.assertEqual(rs.chosen(rs.SPEAKING)["voice"], "")

    def test_the_installer_sends_away_only_what_is_here(self):
        rs.save("omlx", VOICE, "bf_emma", job=rs.SPEAKING)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rs.main([])
            rs.main(["elsewhere"])
        self.assertEqual(out.getvalue().splitlines(), ["listening=here speaking=hosted ears=quick", "listening=unset speaking=hosted ears="])
        self.assertFalse(app.load()["listen_for_name"])
        self.assertEqual(rs.saved(rs.SPEAKING)["voice"], "bf_emma")

    def test_the_name_needs_its_model_here_also_with_a_server(self):
        self.elsewhere()
        self.assertEqual((rs.ears_here(True), rs.ears_here(False)), (True, False))
        rs.save("", "")
        self.assertFalse(rs.ears_here(True))


class RequestTest(Hosted):
    def setUp(self):
        super().setUp()
        self.elsewhere()

    def test_the_limit_is_for_the_whole_answer(self):
        OMLX.drip = 0.1                                          # every wait is short, the whole answer takes 5 s
        t = time.time()
        with self.assertRaisesRegex(cloud.CloudError, "within 0.5 seconds"):
            rs.transcribe(rs.saved(), SOUND, 0.5)
        self.assertLess(time.time() - t, 1.5)

    def test_a_server_that_never_gets_to_its_answer_does_not_hold_anybody(self):
        def drips(handler):
            with contextlib.suppress(OSError):
                handler.wfile.write(b"HTTP/1.1 200 OK\r\nX-Slow: ")
                for _ in range(40):
                    handler.wfile.write(b"x")
                    handler.wfile.flush()
                    time.sleep(0.1)
        t = time.time()
        with mock.patch.object(OMLX, "do_POST", drips), self.assertRaisesRegex(cloud.CloudError, "within 0.5 seconds"):
            rs.transcribe(rs.saved(), SOUND, 0.5)
        self.assertLess(time.time() - t, 1.5)

    def test_a_line_that_breaks_is_an_error_like_any_other(self):
        real = OMLX.send_header

        def longer(handler, k, v):
            real(handler, k, str(int(v) + 50) if k == "Content-Length" else v)
        with mock.patch.object(OMLX, "send_header", longer), mock.patch.object(OMLX, "protocol_version", "HTTP/1.0"):
            self.assertEqual(rs.better(SOUND, "the words from here"), "the words from here")
            with self.assertRaises(cloud.CloudError):
                rs.read_words(SOUND, None)

    def test_without_a_model_here_the_server_is_asked_every_time(self):
        OMLX.fails = {"/v1/audio/transcriptions": (500, {"detail": "out of memory"})}
        with self.assertRaisesRegex(cloud.CloudError, "did nothing.*out of memory"):
            rs.read_words(SOUND, None)
        OMLX.fails = {}
        with mock.patch.object(OMLX, "says", "Know the other one."):
            self.assertEqual(rs.read_words(SOUND, None), "No, the other one.")

    def test_what_is_asked_for_and_what_comes_back(self):
        there = {**rs.saved(rs.SPEAKING), "voice": "bf_emma"}
        sound, seconds = rs.spoken(there, "Two words", 1.05)
        self.assertEqual(OMLX.spoke, [{"model": VOICE, "input": "Two words", "speed": 1.05, "response_format": "wav", "voice": "bf_emma"}])
        self.assertAlmostEqual(seconds, 0.2)
        rs.spoken({**there, "voice": ""}, "Two words")
        self.assertNotIn("voice", OMLX.spoke[-1])

    def test_a_sound_sent_while_it_is_made_has_no_true_length_in_its_header(self):
        OMLX.sound = wav(0.5)[:40] + b"\xff\xff\xff\xff" + wav(0.5)[44:]
        sound, seconds = rs.spoken(rs.saved(rs.SPEAKING), "x")
        self.assertAlmostEqual(seconds, 0.5)
        with wave.open(io.BytesIO(sound)) as w:
            self.assertEqual(w.getnframes(), 12000)

    def test_what_is_no_sound_is_an_error(self):
        for sent in (b"ID3 an mp3 file", wav(0), b"{}"):
            OMLX.sound = sent
            with self.assertRaisesRegex(cloud.CloudError, "no sound"):
                rs.spoken(rs.saved(rs.SPEAKING), "x")
        OMLX.sound = wav(1)
        with mock.patch.object(rs, "BIGGEST", 1000), self.assertRaisesRegex(cloud.CloudError, "more than"):
            rs.spoken(rs.saved(rs.SPEAKING), "x")


class SpeakerTest(Hosted):
    def speaker(self):
        self.elsewhere(voice="bf_emma")
        sp = voice.Speaker(voice="af_heart")
        self.until(lambda: list(self.dir.glob("voice/*on-it.wav")))
        OMLX.spoke.clear()
        return sp

    def test_it_speaks_sentence_by_sentence_without_node(self):
        sp = self.speaker()
        self.assertTrue(sp.say("The first sentence is this. And here comes the second one.", block=True)["ok"])
        self.assertEqual([(d["input"], d["voice"]) for d in OMLX.spoke], [("The first sentence is this.", "bf_emma"), ("And here comes the second one.", "bf_emma")])
        self.assertEqual(self.played, [0.5, 0.6])

    def test_after_a_failure_it_only_writes_for_a_minute(self):
        sp = self.speaker()
        OMLX.fails = {"/v1/audio/speech": (500, {"detail": "no memory"})}
        with contextlib.redirect_stderr(io.StringIO()) as err:
            sp.say("One.", block=True)
            OMLX.fails = {}
            sp.say("Two.", block=True)
            self.assertEqual((OMLX.spoke, self.played, err.getvalue().count("no memory")), ([], [], 1))
            self.assertEqual(rs.better(SOUND, "x"), OMLX.says)                    # listening does not rest with it
            rs._silent_until = 0.0
            sp.say("Three.", block=True)
        self.assertEqual(len(self.played), 1)

    def test_quiet_means_also_what_waits_and_what_arrives_later(self):
        sp = self.speaker()
        OMLX.slow = 0.4
        sp.say("One.")
        self.until(sp.busy)
        sp.say("Two.")
        time.sleep(0.1)
        sp.shutup()
        self.until(lambda: not sp.busy(), 0.3)                   # nobody waits for the server
        sp.say("Three words now.", block=True)
        time.sleep(0.6)
        self.assertEqual(self.played, [0.3])
        self.assertNotIn("Two.", [d["input"] for d in OMLX.spoke])

    def test_a_kept_phrase_belongs_to_its_model_and_voice(self):
        sp = self.speaker()
        sp.say("Yes?", block=True)
        sp.say("Yes?", block=True)
        self.assertEqual(len(OMLX.spoke), 1)
        rs.save("omlx", VOICE, "af_heart", job=rs.SPEAKING)
        sp.say("Yes?", block=True)
        self.assertEqual([d["voice"] for d in OMLX.spoke], ["bf_emma", "af_heart"])

    def test_loading_the_voice_is_not_speaking(self):
        OMLX.slow = 0.5
        self.elsewhere()
        sp = voice.Speaker()
        time.sleep(0.2)
        self.assertFalse(sp.busy())
        self.assertEqual(self.played, [])

    def test_without_a_choice_it_says_nothing_and_starts_nothing(self):
        rs.save("", "", job=rs.SPEAKING)
        self.assertIsNone(voice.Speaker().say("Hello.", block=True))
        self.assertEqual((OMLX.spoke, self.played), ([], []))


class QuietHereTest(unittest.TestCase):
    def test_a_text_that_waits_is_dropped_too(self):
        """With the voice on this computer as well: until 26 December 2026 a queued text was spoken after the stop."""
        sp = voice.Speaker.__new__(voice.Speaker)
        sp.lock, sp.hush, sp.proc, sp.play_proc, sp.said = threading.Lock(), threading.Event(), object(), None, []
        sp._again = lambda text: sp.said.append(text) or {}
        with sp.lock:
            sp.say("Before the stop.")
            time.sleep(0.05)
            sp.shutup()
            sp.say("After the stop.")
        end = time.time() + 2
        while not sp.said and time.time() < end:
            time.sleep(0.01)
        time.sleep(0.1)
        self.assertEqual(sp.said, ["After the stop."])


class KeyTest(Hosted):
    def setUp(self):
        super().setUp()
        self.elsewhere()
        FakeMic.opened, self.shown = [], []
        self.s = counts(types.SimpleNamespace(events=queue.Queue(), speaker=None, listener=None, running=lambda: False, microphone_off=lambda: False,
                                              show=lambda state, text="": self.shown.append(text)))
        self.k = talk_key.TalkKey(self.s, None, key="Meta+Shift+Space", mic=FakeMic)

    def record(self):
        n = len(FakeMic.opened)
        self.k.press()
        self.until(lambda: len(FakeMic.opened) > n)
        time.sleep(0.15)
        self.k.press()

    def got(self, n):
        """The events after so many of them, and none after those."""
        out = [self.s.events.get(timeout=3) for _ in range(n)]
        time.sleep(0.2)
        self.assertTrue(self.s.events.empty())
        return [(e.kind, e.text) for e in out]

    def test_the_server_reads_what_was_said(self):
        self.record()
        self.assertEqual(self.got(2), [("start", ""), ("final", "Hey Spor, " + OMLX.says)])

    def test_a_server_that_fails_is_told_and_is_not_silence(self):
        OMLX.fails = {"/v1/audio/transcriptions": (500, {"detail": "out of memory"})}
        self.record()
        start, final, told = self.got(3)
        self.assertEqual((final, told[0]), (("final", ""), "unread"))
        self.assertIn("did nothing", told[1])

    def test_without_a_choice_the_microphone_stays_closed(self):
        rs.save("", "")
        with mock.patch.object(FakeMic, "chunks", side_effect=AssertionError("opened")):
            self.k.press()
            (kind, text), = self.got(1)
        self.assertEqual(kind, "unread")
        self.assertIn(rs.PICK, text)
        self.assertFalse(self.k.recording())

    def test_whatever_breaks_the_waiting_task_gets_its_end(self):
        with mock.patch.object(talk_key, "voice_finder", side_effect=RuntimeError("no model file")), contextlib.redirect_stderr(io.StringIO()):
            self.k.press()
            self.assertEqual(self.got(3)[:2], [("start", ""), ("final", "")])

    def test_loudness_tells_speech_from_a_room(self):
        rng = np.random.default_rng(0)
        noise = rng.standard_normal(voice.CHUNK * 60).astype(np.float32) * 0.003
        talk = noise.copy()
        talk[voice.CHUNK * 20:voice.CHUNK * 40] += np.sin(np.arange(voice.CHUNK * 20) * 0.08).astype(np.float32) * 0.05
        counted = []
        for x in (noise, talk):
            ears = voice.Loudness()
            counted.append(sum(ears.prob(c) > 0.5 for c in x.reshape(-1, voice.CHUNK)))
        self.assertEqual(counted[0], 0)
        self.assertGreaterEqual(counted[1], talk_key.SPEECH)


class PhoneTest(Hosted):
    def setUp(self):
        super().setUp()
        self.elsewhere()
        self.s = counts(types.SimpleNamespace(events=queue.Queue(), overlay=None, listener=None, agent=None))
        with mock.patch.object(phone, "PAIR", self.dir / "phone.json"):
            self.p = phone.Phone(self.s, None, port=0, host="127.0.0.1", log=lambda t: None)

    def events(self):
        return [(e.kind, e.text) for e in iter(lambda: None if self.s.events.empty() else self.s.events.get(), None)]

    def say(self, error):
        self.p.talking()
        if error is None:
            return self.p.voice(wav(1, 16000))
        with self.assertRaisesRegex(Exception, error):
            self.p.voice(wav(1, 16000))

    def test_the_server_reads_what_was_said(self):
        self.assertEqual(self.say(None), OMLX.says)
        self.assertEqual(self.events(), [("start", ""), ("final", "Hey Spor, " + OMLX.says)])

    def test_a_failure_is_told_on_the_phone_and_on_the_computer(self):
        OMLX.fails = {"/v1/audio/transcriptions": (404, {"detail": "no such model"})}
        self.say("did nothing")
        self.assertEqual([k for k, _ in self.events()], ["start", "final", "unread"])

    def test_the_app_and_the_page_get_the_sentence_they_show(self):
        """Both show the "error" of an answer that is not 200."""
        OMLX.fails = {"/v1/audio/transcriptions": (404, {"detail": "no such model"})}
        with mock.patch.object(phone, "PAIR", self.dir / "phone.json"):
            self.p.start()
        self.addCleanup(self.p.close)
        way = http.client.HTTPSConnection("127.0.0.1", self.p.port, timeout=20, context=ssl._create_unverified_context())
        way.request("POST", "/api/voice", wav(1, 16000), {"X-Spor-Key": self.p.pair["key"], "Content-Type": "audio/wav"})
        answer = way.getresponse()
        self.assertEqual((answer.status, "did nothing" in json.loads(answer.read())["error"]), (400, True))

    def test_without_a_choice_it_says_where_to_choose(self):
        rs.save("", "")
        self.say("Settings, Models")

class OrderTest(Hosted):
    """Which recorded words still count, all the way from the key or the phone to the session. read_words is a server, or a model here, that takes its time."""
    def setUp(self):
        super().setUp()
        self.w = World(trust=True)
        self.s, self.reads, self.tasks = self.w.s, [], []
        start = self.s.start_task
        self.s.start_task = lambda goal, **kw: self.tasks.append(goal) or start(goal, **kw)
        self.addCleanup(self.w.close)
        self.addCleanup(self.w.gate.set)
        p = mock.patch.object(rs, "read_words", self.read)
        p.start()
        self.addCleanup(p.stop)
        self.with_key(None)
        with mock.patch.object(phone, "PAIR", self.dir / "phone.json"):
            self.phone = phone.Phone(self.s, None, port=0, host="127.0.0.1", log=lambda t: None)

    def with_key(self, stt):
        self.elsewhere()
        self.key = self.s.talk_key = talk_key.TalkKey(self.s, stt, key="Meta+Shift+Space", mic=FakeMic)

    def read(self, audio, stt):
        words, seconds = self.reads.pop(0)
        time.sleep(seconds)
        return words

    def runs(self, seconds):
        """The session's own loop, for so long."""
        end = time.time() + seconds
        while time.time() < end:
            with contextlib.suppress(queue.Empty):
                self.s.handle(self.s.events.get(timeout=0.02))

    def record(self, words, takes=0.0):
        """Two presses. The words are there takes seconds after the second one."""
        self.reads.append((words, takes))
        self.key.press()
        self.runs(0.3)
        self.key.press()
        self.runs(talk_key.TAIL + 0.1)

    def asks(self, *buttons, at=None):
        self.s._buttons, self.s._voice_answer, self.s._asked_at, self.s._awaiting = buttons or ("do it", "don't"), None, at or time.time(), True

    def extra(self, agent):
        return [x if isinstance(x, str) else x[0] for x in agent.extra_user_text]

    def test_words_in_time_start_a_task(self):
        self.record("go through all the pages", 0.2)
        self.runs(0.4)
        self.assertEqual(self.tasks, ["go through all the pages"])

    def test_a_stop_after_the_recording_drops_its_words(self):
        for how in (lambda: self.s.stop_task("shortcut"), lambda: self.s.stop_task("MCP client"), lambda: self.w.hear("Hey Spor, stop")):
            self.record("go through all the pages", 0.5)
            how()
            self.runs(0.8)
            self.assertEqual(self.tasks, [])

    def test_a_stop_that_comes_while_the_words_wait_in_the_queue_drops_them(self):
        r = self.s.recording_begins()
        self.s.events.put(voice.Speech("final", "Hey Spor, go through all the pages", time.time(), time.time() - 1, ours=True, recording=r))
        self.s.stop_task("shortcut")
        self.runs(0.1)
        self.assertEqual(self.tasks, [])

    def test_after_a_stop_nobody_talks_any_more(self):
        """The words are dropped, but their end still counts: the next task must not wait for somebody to finish talking."""
        self.record("go through all the pages", 0.3)
        self.s.stop_task("shortcut")
        self.runs(0.6)
        self.s.start_task("write the letter")
        a = self.s.agent
        for kind in ("island_open", "island_closed"):              # the text bar, opened and closed again
            self.s.handle(voice.Speech(kind, "", time.time()))
        self.assertFalse(a.pause_event.is_set())

    def test_a_late_stop_leaves_the_newer_recording_alone(self):
        a = self.w.begin()
        self.tasks.clear()
        self.record("Stop.", 1.0)
        self.reads.append(("open the letter in my documents", 0.0))
        self.key.press()
        self.runs(1.2)
        self.assertTrue(a.stop_event.is_set())
        self.assertTrue(self.key.recording())
        self.w.gate.set()
        self.key.press()
        self.runs(0.8)
        self.w.ends()
        self.assertEqual(self.tasks, ["open the letter in my documents"])

    def test_with_a_model_here_both_requests_are_done(self):
        self.with_key(object())
        self.record("go through all the pages", 0.5)
        self.record("and the first one again")
        self.runs(0.4)
        self.assertEqual(self.tasks, ["go through all the pages"])
        self.assertEqual(self.extra(self.s.agent), ["and the first one again"])

    def test_with_a_server_alone_the_newer_words_replace_the_older(self):
        self.record("go through all the pages", 0.8)
        self.record("open the letter")
        self.runs(0.6)
        self.assertEqual(self.tasks, ["open the letter"])

    def test_of_replaced_words_only_the_stop_counts(self):
        a = self.w.begin()
        self.tasks.clear()
        self.record("Stop that and open the letter.", 0.8)
        self.reads.append(("", 0.0))
        self.key.press()
        self.runs(0.8)
        self.assertTrue(a.stop_event.is_set() and self.key.recording())
        self.w.gate.set()
        self.key.press()
        self.runs(0.6)
        self.w.ends()
        self.assertEqual(self.tasks, [])

    def test_stop_then_something_else_does_that(self):
        def by_phone():
            self.reads.append(("Stop that and open the letter.", 0.0))
            self.phone.talking()
            self.phone.voice(wav(1, 16000))
            self.runs(0.2)
        for how in (lambda: self.record("Stop that and open the letter."), by_phone):
            self.w.gate.clear()
            a = self.w.begin()
            self.tasks.clear()
            how()
            self.assertTrue(a.stop_event.is_set())
            self.w.gate.set()
            self.until(lambda: not self.s.running() or self.s.agent is not a)
            self.w.ends()
            self.assertEqual(self.tasks, ["open the letter."])

    def test_a_waiting_task_goes_on_whatever_becomes_of_the_words(self):
        a = self.w.begin()

        def broken(audio, stt):
            time.sleep(0.3)
            raise cloud.CloudError("no answer")
        self.record("", 0.2)
        self.assertTrue(a.pause_event.is_set())
        self.runs(0.4)
        self.assertFalse(a.pause_event.is_set())
        self.record("over there, the second page", 0.8)          # replaced
        self.record("")
        self.runs(0.8)
        self.assertFalse(a.pause_event.is_set())
        self.w.gate.set()
        self.w.ends()
        self.w.gate.clear()
        a = self.w.begin()
        with mock.patch.object(rs, "read_words", broken):
            self.phone.talking()
            self.runs(0.05)
            self.assertTrue(a.pause_event.is_set())
            with self.assertRaises(cloud.CloudError):
                self.phone.voice(wav(1, 16000))
            self.runs(0.1)
        self.assertFalse(a.pause_event.is_set())

    def test_an_open_question_is_answered_in_time_by_yes_no_and_its_buttons(self):
        self.w.begin()
        for words, answer in (("Yes.", True), ("Delete it.", True), ("Keep it.", False), ("No, thanks.", False)):
            self.asks("delete it", "keep it")
            time.sleep(0.02)
            self.record(words, 0.1)
            self.runs(0.2)
            self.assertEqual(self.s._voice_answer, answer, words)

    def test_an_answer_to_a_closed_question_does_nothing(self):
        delete = types.SimpleNamespace(category="delete", not_asked=False, unsure=False, reason="", shows="")
        a = self.w.begin()
        for words in ("Delete it", "Keep it", "Yes", "No"):
            self.asks("delete it", "keep it")
            r = self.s.recording_begins()
            self.s._awaiting = False
            self.w.hear("Hey Spor, " + words, recording=r)
            self.assertFalse(self.s.trusted(delete), words)
            self.assertNotIn(words, a.ledger.text)
            self.asks("delete it", "keep it", at=time.time() + 0.01)         # the next question has the same buttons
            self.w.hear("Hey Spor, " + words, recording=r)
            self.assertIsNone(self.s._voice_answer, words)
            self.s._awaiting = False
        self.w.gate.set()
        self.w.ends()
        self.tasks.clear()
        self.w.hear("Hey Spor, Delete it", recording=r)
        self.assertEqual(self.tasks, [])
        self.s.follow_up = ("write the letter", "Shall I go on?", time.time() + 60, True)
        self.w.hear("Hey Spor, yes", recording=r)
        self.assertEqual(self.tasks, [])

    def test_a_yes_begun_before_the_question_is_not_its_answer(self):
        """The start of a second recording must not make the words of the first one look younger."""
        self.w.begin()
        first = self.s.recording_begins()
        self.asks()
        time.sleep(0.02)
        self.w.hear("", "start", ours=True)
        self.w.hear("Hey Spor, yes", recording=first)
        self.assertIsNone(self.s._voice_answer)

    def test_a_yes_from_before_does_not_allow_an_assistant_program_to_undo(self):
        from spor.mcp import Server
        self.w.hear("", "start", ours=True)
        for before, answer in ((True, None), (False, True)):
            old, got = self.s.recording_begins(), []
            t = threading.Thread(target=lambda: got.append(Server._ask_user(types.SimpleNamespace(_desk=lambda: types.SimpleNamespace(session=self.s)), "Undo 3 files?")))
            with mock.patch.object(self.s, "confirm_seconds", 0.6), mock.patch.object(self.s, "overlay", None):
                t.start()
                time.sleep(0.2)
                self.w.hear("Hey Spor, yes", recording=old if before else self.s.recording_begins())
                t.join()
            self.assertEqual(got, [answer])

    def test_other_words_after_a_closed_question_go_on_as_ever(self):
        a = self.w.begin()
        self.asks("delete it", "keep it")
        r = self.s.recording_begins()
        self.s._awaiting = False
        self.w.hear("Hey Spor, take the second one", recording=r)
        self.assertEqual(self.extra(a), ["take the second one"])

    def test_the_phone_is_told_what_became_of_the_words(self):
        for then, says in ((lambda: self.s.stop_task("phone"), "Stopped"), (self.s.recording_begins, "spoke again")):
            self.reads.append(("go through all the pages", 0.4))
            self.phone.talking()
            threading.Timer(0.2, then).start()
            with self.assertRaisesRegex(ValueError, says):
                self.phone.voice(wav(1, 16000))
            self.runs(0.1)
            self.assertEqual(self.tasks, [])

    def test_the_model_here_can_be_asked_while_a_server_reads(self):
        """_stt_lock is held while a model loads, never while a service is asked."""
        self.reads.append(("open the letter", 0.6))
        t = threading.Thread(target=self.phone.voice, args=(wav(1, 16000),))
        t.start()
        time.sleep(0.3)
        free = self.phone._stt_lock.acquire(timeout=0.05)
        if free:
            self.phone._stt_lock.release()
        t.join()
        self.assertTrue(free)


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.s = self.w.s
        self.s.talk_key = types.SimpleNamespace(key="Meta+Shift+Space", cancel=lambda stop: None, name_listening=lambda on: False)
        self.addCleanup(lambda: (self.w.gate.set(), self.w.ends()))

    def last(self):
        return next(d["text"] for d in reversed(self.w.ov.sent) if d.get("text"))

    def test_a_task_goes_on_after_words_that_nobody_could_read(self):
        a = self.w.begin()
        self.w.hear("", "start", ours=True)
        self.assertTrue(a.pause_event.is_set())
        self.w.hear("")
        self.w.hear("I could not read it, so I did nothing: the reason", "unread")
        self.assertFalse(a.pause_event.is_set())
        self.assertIn("did nothing", self.last())
        self.assertEqual(self.w.said[-1], "I could not read it, so I did nothing.")

    def test_nothing_that_it_says_needs_the_name_when_nobody_listens_for_it(self):
        self.assertIn("Meta+Shift+Space", self.s._how_to_ask())
        a = self.w.begin()
        self.s.pause_task("key")
        self.assertIn('press Meta+Shift+Space and say "continue"', self.last().replace("Press", "press"))
        self.s.continue_task("key")
        self.assertFalse(a.user_paused.is_set())
        self.assertNotIn("Hey Spor", json.dumps([d.get("text") for d in self.w.ov.sent]))

    def test_it_does_not_go_to_sleep_when_listening_is_elsewhere_and_nothing_could_wake_it(self):
        with mock.patch.object(rs, "state", lambda job=rs.LISTENING: "hosted"):
            self.w.hear("Hey Spor, go to sleep", ours=True)
        self.assertFalse(self.s.asleep)
        self.assertIn("Meta+Shift+Space", self.w.said[-1])

    def test_with_listening_on_this_computer_it_goes_to_sleep_as_ever(self):
        self.w.hear("Hey Spor, go to sleep")
        self.assertTrue(self.s.asleep)


class StartTest(Hosted):
    def options(self, **kw):
        return types.SimpleNamespace(**{"typed": False, "no_voice": False, "talk_key_only": False, "voice": "af_heart", "voice_speed": 1.05, "mic": None, **kw})

    def test_nothing_of_speech_starts_on_this_computer(self):
        self.elsewhere()
        a, desk = self.options(), types.SimpleNamespace(windows=lambda: [], keys={"talk": "Meta+Shift+Space"})
        self.assertFalse(cli.hears_here(a))
        a.echo_cancel = "auto"
        self.assertEqual((cli.echo_mode(a, None), cli.echo_mode(a, object())), ("off", "auto"))
        w = World()
        w.s.listener, w.s.speaker, trouble = cli.ears_and_voice(a, desk, None, None)
        self.assertEqual((w.s.listener, trouble), (None, ""))
        cli.add_talk_key(w.s, a, desk, None)
        self.assertEqual([(d["mic"], d["talk"]) for d in w.ov.sent if "talk" in d], [(None, "Meta+Shift+Space")])
        self.assertIsNotNone(w.s.talk_key)
        w.s.talk_key._mic = FakeMic
        w.s.talk_key.press()
        time.sleep(0.3)
        w.s.talk_key.press()
        got = [w.s.events.get(timeout=3) for _ in range(2)]
        self.assertEqual(got[1].text, "Hey Spor, " + OMLX.says)
        w.s.speaker.say("I have done it.", block=True)
        self.assertEqual(len(self.played), 1)

    def test_a_model_here_is_loaded_only_where_it_is_wanted(self):
        a = self.options()
        self.assertTrue(cli.hears_here(self.options(talk_key_only=True)))          # on this computer: as it always was
        self.elsewhere()
        app.save({**app.DEFAULTS, "listen_for_name": True})
        self.assertTrue(cli.hears_here(a))
        self.assertFalse(cli.hears_here(self.options(talk_key_only=True)))
        rs.save("", "")
        self.assertFalse(cli.hears_here(a))

    def test_what_does_not_work_is_said_at_the_start(self):
        self.elsewhere()
        desk = types.SimpleNamespace(windows=lambda: [], keys={})
        self.assertIn("no key to talk", cli.ears_and_voice(self.options(), desk, None, None)[2])
        rs.save("", "")
        rs.save("", "", job=rs.SPEAKING)
        self.assertEqual(cli.ears_and_voice(self.options(), desk, None, None)[2], "I cannot listen yet. I cannot speak yet. Pick a model in Settings, Models.")

    def test_a_video_fetches_no_model(self):
        self.elsewhere()
        with mock.patch.object(videowatch, "_stt", None), mock.patch.dict(os.environ, {"SPOR_MODELS": str(self.dir)}):
            with self.assertRaisesRegex(RuntimeError, "not there"):
                videowatch.stt_model()

    def test_the_doctor_asks_for_nothing_that_is_not_needed(self):
        def rows():
            with mock.patch.dict(os.environ, {"SPOR_OLLAMA": "http://127.0.0.1:9"}), mock.patch.object(doctor.shutil, "which", lambda name: None):
                return {name: (ok, hint) for name, ok, hint, _ in doctor.common_checks()}
        self.elsewhere()
        r = rows()
        self.assertTrue(r[f"listening ({EARS} at omlx)"][0] and r[f"speaking ({VOICE} at omlx)"][0])
        self.assertFalse([n for n in r if "Parakeet" in n or "kokoro" in n])
        rs.save("", "", job=rs.SPEAKING)
        self.assertEqual(rows()["speaking"][0], False)
        self.assertIn(rs.PICK, rows()["speaking"][1])

    def test_the_doctor_goes_on_without_an_nvidia_card(self):
        """nvidia-smi can be installed on a computer without such a card: its error is on standard output."""
        def rows(code, text):
            run = mock.Mock(return_value=types.SimpleNamespace(returncode=code, stdout=text))
            with mock.patch.dict(os.environ, {"SPOR_OLLAMA": "http://127.0.0.1:9"}), mock.patch.object(doctor.subprocess, "run", run), \
                    mock.patch.object(doctor.shutil, "which", lambda name: name if name == "nvidia-smi" else None):
                return [name for name, *_ in doctor.common_checks() if name.startswith("GPU memory")]
        self.elsewhere()
        self.assertEqual(rows(9, "NVIDIA-SMI has failed because it couldn't communicate with the NVIDIA driver.\n"), [])
        self.assertEqual(rows(0, "8192, 1000\n"), ["GPU memory (7192 MB free of 8192)"])

    def test_the_command_says_what_still_listens_here(self):
        for name, says in ((True, "still heard on this computer"), (False, "Nothing listens on this computer")):
            app.save({**app.DEFAULTS, "listen_for_name": name})
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli.cmd_speech(types.SimpleNamespace(service="omlx", model=EARS, off=False)), 0)
            self.assertIn(says, out.getvalue())
            self.assertEqual(rs.saved()["model"], EARS)


if __name__ == "__main__":
    unittest.main()
