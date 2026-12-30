"""The real program on a hidden KDE desktop with listening and speaking at a model server (a stand-in): the talk key and the voice work, and nothing of
speech is loaded, started or downloaded here. onnxruntime is missing, as in a new installation with Python 3.15; with a sound file of real speech
in SAY it is not, and Silero looks for the voice in it.
Run: scripts/contained.sh --see .venv -- .venv/bin/python -W ignore tests/hosted_desktop.py"""
import os
import subprocess
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import numpy as np  # noqa: E402

from spor.sandbox import Sandbox  # noqa: E402

before = dict(os.environ)
from test_own_server import OMLX  # noqa: E402

os.environ.clear()              # the tests have a data folder of their own; with it the desktop does not know who asks for the screen
os.environ.update(before)

SEED = """
import sys
from spor import app, providers, remote_speech as rs
providers.add("omlx", "right-key", "Qwen3.8-35B-A3B", True, url=sys.argv[1])
rs.save("omlx", "parakeet-tdt-0.6b-v3")
rs.save("omlx", "Kokoro-82M", "bf_emma", job=rs.SPEAKING)
app.save({**app.DEFAULTS, "listen_for_name": False})
"""
bad = 0
OMLX.says = "What time is it?"
server = ThreadingHTTPServer(("127.0.0.1", 0), OMLX)
threading.Thread(target=server.serve_forever, daemon=True).start()
sb = Sandbox("hosted", 84, kind="wayland", size=(1280, 800)).start(fresh=True)
try:
    tools, models, blocked = sb.dir / "bin", sb.dir / "models", sb.dir / "blocked"
    for d in (tools, models, blocked):
        d.mkdir(exist_ok=True)
    t = np.arange(16000) / 16000
    (sb.dir / "talk.raw").write_bytes((np.sin(2 * np.pi * 200 * t) * (np.sin(2 * np.pi * 3 * t) > 0) * 8000 + 20).astype("<i2").tobytes())
    talk = f"ffmpeg -v quiet -i '{os.environ['SAY']}' -f s16le -ar 16000 -ac 1 -" if os.environ.get("SAY") else f"cat {sb.dir}/talk.raw"
    for name, does in (("pw-record", f"echo on >> {sb.dir}/mic\n{talk}\nexec cat /dev/zero"), ("pw-play", f"for f; do :; done; stat -c %s \"$f\" >> {sb.dir}/played"),
                       ("node", f"echo node >> {sb.dir}/node")):
        (tools / name).write_text(f"#!/bin/sh\n{does}\n")
        (tools / name).chmod(0o755)
    (blocked / "onnxruntime.py").write_text("raise ImportError('not in this Python')")
    env = {**os.environ, **sb.a11y_env(), **sb.env, "PATH": f"{tools}:{os.environ['PATH']}", "SPOR_DATA": str(sb.dir / "data"), "PYTHONUNBUFFERED": "1",
           "SPOR_MODELS": str(models), "SPOR_OLLAMA": "http://127.0.0.1:9",
           "https_proxy": "http://127.0.0.1:9", "http_proxy": "", "no_proxy": "localhost,127.0.0.1",      # nothing can be downloaded without being seen here
           "PYTHONPATH": str(ROOT) if os.environ.get("SAY") else f"{blocked}:{ROOT}"}
    subprocess.run([sys.executable, "-c", SEED, f"http://localhost:{server.server_port}/v1"], cwd=ROOT, env=env, check=True)
    log = open(sb.dir / "start.log", "w+")
    p = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "spor.cli", "start", "--mode", "drive", "--model", "none"],      # typed by hand: without --talk-key-only
                         cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    said = lambda: (sb.dir / "start.log").read_text()      # noqa: E731
    runs = lambda: subprocess.run(["pgrep", "-P", str(p.pid), "-x", "cat"], capture_output=True).returncode == 0      # noqa: E731

    def press():
        subprocess.run(["gdbus", "call", "--session", "--dest", "org.kde.kglobalaccel", "--object-path", "/component/kwin",
                        "--method", "org.kde.kglobalaccel.Component.invokeShortcut", "Spor talk"], env=env, capture_output=True)

    def check(what, ok):
        global bad
        bad += not ok
        print(("ok    " if ok else "FAIL  ") + what, flush=True)

    def until(true, seconds=10):
        end = time.time() + seconds
        while not true() and time.time() < end:
            time.sleep(0.1)
        return bool(true())
    until(lambda: "Ready." in said() or p.poll() is not None, 40)
    check("it starts and says how to talk", "Ready. Press Meta+Shift+Space" in said() and p.poll() is None)
    check("the server was asked to load both models", until(lambda: OMLX.heard and OMLX.spoke))
    OMLX.heard.clear(), OMLX.spoke.clear()
    time.sleep(1)
    check("the microphone was never opened", not runs() and not (sb.dir / "mic").exists())
    press()
    check("the shortcut opens it", until(runs))
    time.sleep(3)
    press()
    check("the server gets what was said", until(lambda: OMLX.heard))
    check("the answer comes in the server's voice", until(lambda: OMLX.spoke and (sb.dir / "played").exists()) and OMLX.spoke[0]["voice"] == "bf_emma")
    check("the microphone is closed again", not runs())
    OMLX.fails = {"/v1/audio/transcriptions": (500, {"detail": "out of memory"})}
    press()
    time.sleep(3)
    press()
    check("a server that fails is told", until(lambda: "[not read]" in said() and "out of memory" in said()))
    check("no speech model came to this computer", not [f.name for f in models.iterdir() if f.name.startswith("speech")] and "Parakeet" not in said())
    check("Node.js was never started", not (sb.dir / "node").exists())
    check("nothing went wrong", "Traceback" not in said() and p.poll() is None)
    p.terminate()
    if bad or os.environ.get("SHOW"):
        print(said()[-2500:], OMLX.heard, OMLX.spoke)
finally:
    sb.stop()
sys.exit(bool(bad))
