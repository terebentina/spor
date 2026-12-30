"""The user's own oMLX server, speech written down there, a ChatGPT plan through Codex, and another model while Spor runs."""
import contextlib
import io
import json
import os
import re
import stat
import sys
import tempfile
import threading
import time
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]
import numpy as np  # noqa: E402

import own_folders  # noqa: E402, F401

from spor import app, cloud, codex_plan, providers, remote_speech, switch, voice  # noqa: E402
from spor.voice import Listener, Talk  # noqa: E402
from test_session_words import World  # noqa: E402

MODELS = [("Muse-Glimmer-1.5-30B", "vlm"), ("Qwen3.8-35B-A3B", "vlm"), ("gpt-oss-20b", "llm"), ("bge-m3", "embedding"),
          ("parakeet-tdt-0.6b-v3", "audio_stt"), ("Kokoro-82M", "audio_tts")]


def wav(seconds, rate=24000):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"\1\0" * int(seconds * rate))
    return out.getvalue()


class OMLX(BaseHTTPRequestHandler):
    """Answers as oMLX 0.8.8 does (omlx/server.py, omlx/api/audio_routes.py)."""
    heard, asked, says, slow = [], [], "Open the settings and turn on dark mode.", 0.0
    says_step = '{"x": 1, "y": 2}'
    spoke, voices, fails = [], ["af_heart", "bf_emma"], {}         # what it was asked to say; path -> (code, body) that it answers instead
    sound = None                                                   # bytes in place of a tenth of a second for each word
    drip = 0.0                                                     # seconds between the single bytes of an answer

    def log_message(self, *a):
        pass

    def answer(self, code, body):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        if code == 302:
            self.send_header("Location", "/v1/elsewhere")
        self.end_headers()
        if not self.drip:
            self.wfile.write(data)
            return
        with contextlib.suppress(OSError):
            for b in data:
                self.wfile.write(bytes([b]))
                self.wfile.flush()
                time.sleep(self.drip)

    def refused(self):
        if self.headers.get("Authorization") != "Bearer right-key":
            self.answer(401, {"error": {"message": "API key required"}})
            return True
        if bad := self.fails.get(self.path.partition("?")[0]):
            self.answer(*bad)
            return True

    def do_GET(self):
        if self.refused():
            return
        if self.path.startswith("/v1/audio/voices?model="):
            self.answer(200, {"model": self.path.partition("=")[2], "voices": self.voices})
        else:
            self.answer(200, {"object": "list", "data": [{"id": n, "object": "model", "owned_by": "omlx", "model_type": t} for n, t in MODELS]})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.refused():
            return
        time.sleep(self.slow)
        if self.path == "/v1/audio/transcriptions":
            with wave.open(io.BytesIO(body[body.index(b"RIFF"):])) as w:
                self.heard.append((re.search(rb'name="model"\r\n\r\n(.+?)\r\n', body).group(1).decode(), w.getframerate(), w.getnframes()))
            return self.answer(200, {"text": self.says, "language": "en"})
        if self.path == "/v1/audio/speech":
            self.spoke.append(json.loads(body))
            return self.answer(200, self.sound or wav(0.1 * len(self.spoke[-1]["input"].split())))
        self.asked.append(json.loads(body))
        self.answer(200, {"choices": [{"message": {"content": self.says_step}}], "usage": {}})


class WithServer(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), OMLX)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://localhost:{self.server.server_port}/v1"
        OMLX.heard, OMLX.asked, OMLX.slow = [], [], 0.0
        OMLX.spoke, OMLX.fails, OMLX.sound, OMLX.drip = [], {}, None, 0.0
        for patch in (mock.patch.object(cloud, "KEY_FILE", self.dir / "deepseek-key"), mock.patch.object(app, "SETTINGS", self.dir / "settings.json"),
                      mock.patch.object(app, "CONF", self.dir), mock.patch.object(app, "set_autostart"), mock.patch.object(remote_speech, "_asleep_until", 0.0), mock.patch.object(remote_speech, "_silent_until", 0.0),
                      mock.patch.dict(os.environ)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("SPOR_SERVICE", None)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def add_omlx(self, model="Muse-Glimmer-1.5-30B"):
        providers.add("omlx", "right-key", model, True, url=self.url)


class OwnServer(WithServer):
    def test_each_model_is_offered_for_what_omlx_says_it_is(self):
        p = providers.provider("omlx")
        chat = {m.name: m.sees for m in providers.read_models(p, "right-key", self.url)}
        self.assertEqual(chat, {"Muse-Glimmer-1.5-30B": True, "Qwen3.8-35B-A3B": True, "gpt-oss-20b": False})
        self.assertEqual([m.name for m in providers.read_models(p, "right-key", self.url, hears=True)], ["parakeet-tdt-0.6b-v3"])

    def test_a_wrong_key_is_told(self):
        with self.assertRaisesRegex(cloud.CloudError, "key was refused"):
            providers.read_models(providers.provider("omlx"), "wrong", self.url)

    def test_the_key_does_not_follow_a_redirect(self):
        self.add_omlx()
        remote_speech.save("omlx", "parakeet-tdt-0.6b-v3")
        OMLX.fails = {"/v1/models": (302, {}), "/v1/audio/transcriptions": (302, {})}
        with self.assertRaisesRegex(cloud.CloudError, "answered 302"):
            providers.read_models(providers.provider("omlx"), "right-key", self.url)
        with self.assertRaisesRegex(cloud.CloudError, "answered 302"):
            remote_speech.transcribe(remote_speech.saved(), np.zeros(32000, np.float32))

    def test_plain_http_goes_only_over_tailscale(self):
        for addresses, url in ((["100.67.9.3"], "http://100.67.9.3:8000/v1"), (["fd7a:115c:a1e0::5"], "http://[fd7a:115c:a1e0::5]:8000/v1"), (["192.168.5.192"], None), (["8.8.8.8"], None),
                               (["100.128.0.1"], None), (["100.67.9.3", "192.168.5.192"], None)):          # one address outside is enough
            with mock.patch.object(cloud.socket, "getaddrinfo", return_value=[(0, 0, 0, "", (a, 0)) for a in addresses]):
                if url:
                    self.assertEqual(cloud.clean_url("http://mac:8000/v1/"), url)
                else:
                    with self.assertRaises(cloud.CloudError, msg=addresses):
                        cloud.clean_url("http://mac:8000/v1")

    # ---------- speech ----------
    def request(self, text, call=0.0, after=0.0, seconds=3.0, **more):
        ears = Listener.__new__(Listener)
        ears.rewrite, ears.wanted, ears.heard = remote_speech.better, lambda t: False, mock.Mock(end=after)
        k = Talk(0.0, 0.0, [np.full(512, 0.1, np.float32)] * int(seconds * 16000 / 512), False)
        k.call, k.after = call, after
        for name, value in more.items():
            setattr(k, name, value)
        return ears._written_better(k, text)

    def test_the_server_writes_down_a_request_and_gets_only_the_sound_behind_the_name(self):
        self.add_omlx()
        remote_speech.save("omlx", "parakeet-tdt-0.6b-v3")
        self.assertEqual(self.request("Hey Spor, open the sittings and turn on park mode", after=1.0), "Hey Spor, Open the settings and turn on dark mode.")
        (model, rate, frames), = OMLX.heard
        self.assertEqual((model, rate), ("parakeet-tdt-0.6b-v3", 16000))
        self.assertAlmostEqual(frames / rate, 2.0, delta=0.05)

    def test_the_recorder_may_give_bare_samples_or_a_sound_file(self):
        import io as _io
        bare, header = np.array([1, -2, 300, 4, 5], "<i2"), b".snd" + (28).to_bytes(4, "big") + bytes(20)
        for sent in (bare.tobytes(), header + bare.astype(">i2").tobytes()):
            pipe = _io.BytesIO(sent)
            first, kind = voice.samples_begin(pipe)
            self.assertEqual(np.frombuffer(first + pipe.read(), kind).tolist(), bare.tolist())

    def test_stop_and_yes_and_other_peoples_talk_never_wait_for_the_server(self):
        self.add_omlx()
        remote_speech.save("omlx", "parakeet-tdt-0.6b-v3")
        for text in ("Hey Spor, stop", "Hey Spor, yes please", "did you see the game last night", "Hey Spor."):
            self.assertEqual(self.request(text), text)
        self.assertEqual(OMLX.heard, [])

    def test_a_server_that_does_not_answer_costs_time_only_once(self):
        self.add_omlx()
        remote_speech.save("omlx", "parakeet-tdt-0.6b-v3")
        OMLX.fails = {"/v1/audio/transcriptions": (500, {})}
        self.assertEqual(self.request("Hey Spor, open the mail"), "Hey Spor, open the mail")
        OMLX.fails = {}
        self.assertEqual(self.request("Hey Spor, open the mail"), "Hey Spor, open the mail")
        self.assertEqual(OMLX.heard, [])                                  # it was not asked again so soon

    # ---------- another model ----------
    def test_a_model_is_found_by_the_way_it_is_said_and_stays_for_the_next_start(self):
        self.add_omlx()
        name = switch.wanted("switch the model to Qwen three point eight")
        service, model = switch.find(name)
        brain = switch.use(service, model)
        self.assertEqual((brain.model, brain.sees), ("Qwen3.8-35B-A3B", True))
        self.assertEqual(cloud.make_brain("cloud").model, "Qwen3.8-35B-A3B")
        self.assertEqual((app.load()["model"], app.load()["service"]), ("cloud", "omlx"))

    def test_qwen_is_found_the_way_speech_models_write_it(self):
        self.add_omlx()
        for heard in ("switch the model to QN.", "use the queen model"):
            self.assertEqual(switch.find(switch.wanted(heard))[1].name, "Qwen3.8-35B-A3B", heard)

    def test_a_model_without_eyes_gets_no_pictures(self):
        self.add_omlx()
        brain = switch.use(*switch.find("gpt oss"))
        brain._chat([{"role": "user", "content": "hello", "images": ["aGVsbG8="]}])
        self.assertEqual((OMLX.asked[0]["model"], OMLX.asked[0]["messages"][0]["content"]), ("gpt-oss-20b", "hello"))

    def test_omlx_is_held_to_the_exact_schema_and_a_list_is_no_answer(self):
        providers.add("omlx", "right-key", "Muse-Glimmer-1.5-30B", True, url=self.url)
        brain = cloud.make_brain("cloud")
        self.assertEqual(brain._chat([{"role": "user", "content": "where?"}], cloud.Pointer.SCHEMA)[0], '{"x": 1, "y": 2}')
        self.assertEqual(OMLX.asked[-1]["response_format"]["json_schema"]["schema"], cloud.Pointer.SCHEMA)
        with mock.patch.object(OMLX, "says_step", "[0, 0, 1000, 1000]"), mock.patch("spor.wire.time.sleep"), self.assertRaises(cloud.CloudError):
            brain._chat([{"role": "user", "content": "where?"}], cloud.Pointer.SCHEMA)

    def test_tasks_that_sound_like_a_switch_stay_tasks(self):
        self.add_omlx()
        self.assertEqual(switch.wanted("use my mac"), "mac")
        for words in ("switch to Firefox", "use the red pen", "change to dark mode", "use the spreadsheet to add these up", "use the search bar to find model trains", "use the 3D model in Blender", "switch to the tab with the model railway"):
            self.assertIsNone(switch.wanted(words), words)
        for words in ("what model of car is on this page", "which model number is in the invoice"):
            self.assertFalse(switch.lists(words), words)
        for words in ("which models are there?", "what model is this?", "what models can I use", "list my models"):
            self.assertTrue(switch.lists(words), words)

    def test_the_session_changes_the_model_between_two_requests(self):
        self.add_omlx()
        world = World()
        self.addCleanup(world.everyday.stop)
        world.hear("Hey Spor, use the Qwen three point eight model")
        self.assertEqual((world.s.brain.model, world.s.running()), ("Qwen3.8-35B-A3B", False))
        self.assertIn("Now using Qwen3.8-35B-A3B", world.said[-1])
        world.hear("use the gpt oss model", kind="island")
        self.assertEqual(world.s.brain.model, "gpt-oss-20b")

    def test_nothing_is_sent_while_tailscale_is_off(self):
        with mock.patch.object(cloud, "TAILNET", (cloud.ipaddress.ip_network("127.9.0.0/16"),)), self.assertRaisesRegex(cloud.CloudError, "Tailscale is not connected"):
            cloud.way_is_safe("http://127.9.0.1:8000/v1")

    def test_an_unknown_model_changes_nothing(self):
        self.add_omlx()
        with self.assertRaisesRegex(cloud.CloudError, "no model called llama"):
            switch.find(switch.wanted("use the llama model"))
        self.assertEqual(cloud.make_brain("cloud").model, "Muse-Glimmer-1.5-30B")


FAKE_CODEX = r'''#!%s
import json, sys
a = sys.argv[1:]
if a[:2] == ["features", "list"]:
    print("shell_tool stable true\napps stable true"); sys.exit()
if "mcp" in a:
    print(json.dumps([{"name": "home"}])); sys.exit()
off = "mcp_servers.home.enabled=false" in a and a[a.index("shell_tool") - 1] == "--disable"
def out(m): print(json.dumps(m), flush=True)
for line in sys.stdin:
    m = json.loads(line); p = m.get("params", {}); n = m.get("id")
    if m.get("method") == "account/read": out({"id": n, "result": {"account": {"type": "chatgpt"}}})
    elif m.get("method") == "mcpServerStatus/list": out({"id": n, "result": {"data": [{"name": "home", "tools": {} if off else {"unlock": {}}}]}})
    elif m.get("method") == "thread/start": out({"id": n, "result": {"thread": {"id": "t"}}})
    elif m.get("method") == "turn/start":
        out({"id": n, "result": {"turn": {"id": "u"}}})
        said = p["input"][-1]["text"]
        kind = "commandExecution" if "run a command" in said else "agentMessage"
        out({"method": "item/completed", "params": {"threadId": "t", "item": {"type": kind, "text": json.dumps({"x": len(p["input"]), "y": 2})}}})
        bad = "over the limit" in said
        out({"method": "turn/completed", "params": {"threadId": "t", "turn": {"id": "u", "status": "failed" if bad else "completed", "error": {"message": "usage limit"} if bad else None}}})
    elif n is not None: out({"id": n, "result": {}})
'''


class ChatGPTPlan(WithServer):
    SCHEMA = {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["x", "y"]}

    def setUp(self):
        super().setUp()
        codex = self.dir / "bin" / "codex"
        codex.parent.mkdir()
        codex.write_text(FAKE_CODEX % sys.executable)
        codex.chmod(codex.stat().st_mode | stat.S_IXUSR)
        os.environ["PATH"] = f"{codex.parent}:{os.environ['PATH']}"
        patch = mock.patch.object(codex_plan, "_running", None)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(lambda: codex_plan._running and codex_plan._running.close())
        providers.add("chatgpt", None, "gpt-6.1-terra", True)

    def test_a_step_goes_through_codex_with_its_picture(self):
        text, _ = cloud.make_brain("cloud")._chat([{"role": "system", "content": "rules"}, {"role": "user", "content": "go", "images": ["aGVsbG8="]}], self.SCHEMA)
        self.assertEqual(json.loads(text), {"x": 2, "y": 2})

    def test_a_turn_that_starts_a_tool_is_broken_off(self):
        with self.assertRaisesRegex(cloud.CloudError, "tool of its own"):
            cloud.make_brain("cloud")._chat([{"role": "user", "content": "run a command"}], self.SCHEMA)

    def test_when_the_plan_is_used_up_the_mac_goes_on(self):
        self.add_omlx()
        os.environ["SPOR_SERVICE"] = "chatgpt"
        brain = cloud.make_brain("cloud")
        brain._chat([{"role": "user", "content": "over the limit"}], self.SCHEMA)
        self.assertEqual((brain.name, len(OMLX.asked)), ("omlx", 1))

    def test_a_mac_that_is_asleep_is_not_replaced_by_chatgpt(self):
        self.add_omlx()
        os.environ["SPOR_SERVICE"] = "omlx"
        self.server.shutdown()
        self.server.server_close()
        with mock.patch.object(codex_plan, "shared") as chatgpt, mock.patch.object(cloud, "pause"), self.assertRaises(cloud.CloudError):
            cloud.make_brain("cloud")._chat([{"role": "user", "content": "go"}], self.SCHEMA, timeout=5)
        chatgpt.assert_not_called()


if __name__ == "__main__":
    unittest.main()
