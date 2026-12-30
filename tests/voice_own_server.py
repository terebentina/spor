"""Speech written down by the user's own server, without a microphone: Spor's voice speaks, the real listener hears it, and a
stand-in for oMLX really transcribes the sound it is sent.
Run: .venv/bin/python -W ignore tests/voice_own_server.py"""
import io
import json
import sys
import tempfile
import threading
import time
import wave
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import numpy as np  # noqa: E402
from test_own_server import OMLX  # noqa: E402

from spor import cloud, providers, remote_speech  # noqa: E402
from spor.speech import shared  # noqa: E402
from spor.voice import Listener, Mic, Speaker, transcribe  # noqa: E402

SAID = [("Hey Spor, open the settings and turn on dark mode.", True), ("Hey Spor, stop.", False), ("Hey Spor, switch the model to Qwen.", True),
        ("I think we should have dinner at eight.", False)]
stt, bad, got = shared("quick"), 0, []


class Hears(OMLX):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        with wave.open(io.BytesIO(body[body.index(b"RIFF"):])) as w:
            sound = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
        got.append(transcribe(stt, sound)[0])
        self.answer(200, {"text": got[-1] + " (server)"})


folder = Path(tempfile.mkdtemp())
server = ThreadingHTTPServer(("127.0.0.1", 0), Hears)
threading.Thread(target=server.serve_forever, daemon=True).start()
voice = Speaker()
while not voice.ready:
    time.sleep(0.1)
with mock.patch.object(cloud, "KEY_FILE", folder / "deepseek-key"):
    providers.add("omlx", "right-key", "Qwen3.8-35B-A3B", True, url=f"http://localhost:{server.server_port}/v1")
    remote_speech.save("omlx", "parakeet-tdt-0.6b-v3")
    for i, (words, asked) in enumerate(SAID):
        voice.proc.stdin.write(json.dumps({"id": i, "text": words, "out": str(folder / f"{i}.wav")}) + "\n")
        voice.proc.stdin.flush()
        voice.proc.stdout.readline()
        got.clear()
        ears = Listener(Mic(str(folder / f"{i}.wav")), stt=stt)
        ears.rewrite = remote_speech.better
        ears.start()
        ears.join()
        final = [e for e in list(ears.events.queue) if e.kind == "final"][-1]
        ok = bool(got) == asked and ("(server)" in final.text) == asked and not any("spor" in g.lower() for g in got)
        bad += not ok
        print(("ok    " if ok else "FAIL  ") + f"said {words!r}, sent {got}, used {final.text!r}, {final.t - final.t_end:.2f} s after the last word", flush=True)
voice.stop()
sys.exit(bool(bad))
