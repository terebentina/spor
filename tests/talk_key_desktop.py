"""The real program on a hidden KDE desktop, not listening for the name: no recorder runs, KWin's shortcut starts one and ends it.
(Keys sent through the portal do not reach KWin's shortcuts, so the shortcut is fired by KDE's own shortcut service.)
Run: scripts/contained.sh --see .venv -- .venv/bin/python -W ignore tests/talk_key_desktop.py"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from spor.sandbox import Sandbox  # noqa: E402

bad = 0
sb = Sandbox("talkkey", 83, kind="wayland", size=(1280, 800)).start(fresh=True)
try:
    tools = sb.dir / "bin"
    tools.mkdir(exist_ok=True)
    (tools / "pw-record").write_text(f"#!/bin/sh\necho on >> {sb.dir}/mic\nexec cat /dev/zero\n")      # there is no sound in here
    (tools / "pw-record").chmod(0o755)
    env = {**os.environ, **sb.a11y_env(), **sb.env, "PATH": f"{tools}:{os.environ['PATH']}", "SPOR_DATA": str(sb.dir / "data"), "PYTHONUNBUFFERED": "1"}
    log = open(sb.dir / "start.log", "w+")
    p = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "spor.cli", "start", "--mode", "drive", "--model", "none", "--no-voice", "--talk-key-only"],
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
    t = time.time()
    while "Ready." not in said() and p.poll() is None and time.time() - t < 40:
        time.sleep(0.2)
    time.sleep(1)
    check("it starts", "Ready." in said() and p.poll() is None)
    check("the microphone was never opened", not runs() and not (sb.dir / "mic").exists())
    press()
    time.sleep(1)
    check("the shortcut opens it", runs())
    press()
    time.sleep(1.5)
    check("the shortcut closes it", not runs())
    check("nothing went wrong", "Traceback" not in said() and p.poll() is None)
    p.terminate()
    if bad:
        print(said()[-2500:])
finally:
    sb.stop()
sys.exit(bool(bad))
