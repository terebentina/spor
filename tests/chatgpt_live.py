"""A real task with the user's ChatGPT plan on a private hidden KDE desktop with two monitors (100 % and 125 %).
Codex runs outside the wall, so its sign-in never comes near the test desktop; only questions and answers pass.
Run: .venv/bin/python -W ignore tests/chatgpt_live.py [MODEL]        (it uses a little of the plan)"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from spor import codex_plan, providers  # noqa: E402

GOAL = "Open the text editor, write a shopping list with milk, eggs and bread, one per line, and save it as shopping.txt in Documents"


class Bridge(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        try:
            answer = codex_plan.shared().ask(*asked)
        except codex_plan.CodexError as e:
            answer = ["", {"failed": str(e)}]
        data = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def outside(model: str) -> int:
    codex_plan.shared()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Bridge)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return subprocess.run([ROOT / "scripts/contained.sh", "--see", ROOT / ".venv", "--", ".venv/bin/python", "-W", "ignore", "tests/chatgpt_live.py",
                           "--inside", str(server.server_port), model], cwd=ROOT, timeout=170).returncode


class Far:
    """codex_plan.Codex on the other side of the wall."""

    def __init__(self, port: str):
        self.url = f"http://127.0.0.1:{port}/"

    def ask(self, *asked):
        with urllib.request.urlopen(urllib.request.Request(self.url, json.dumps(asked).encode()), timeout=100) as r:
            text, use = json.load(r)
        if "failed" in use:
            raise codex_plan.CodexError(use["failed"])
        return text, use


def inside(port: str, model: str, connect=None, goal: str = GOAL, file: str = "shopping.txt", words: tuple = ("milk", "eggs", "bread"),
           open_before: str = "") -> int:
    from spor.sandbox import Sandbox
    sb = Sandbox("chatgpt", 79, kind="wayland", size=(1920, 1200), screens=2).start(fresh=True)
    try:
        subprocess.run(["kscreen-doctor", "output.Virtual-1.scale.1.25"], env={**os.environ, **sb.env, "QT_QPA_PLATFORM": "wayland"}, capture_output=True, timeout=10)
        os.environ.update({**sb.a11y_env(), **sb.env, "QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1", "QT_QPA_PLATFORM": "wayland",
                           "QT_QPA_PLATFORMTHEME": "kde", "KDE_FULL_SESSION": "true", "KDE_SESSION_VERSION": "6"})
        os.environ["XDG_DATA_HOME"], os.environ["SPOR_DATA"] = str(sb.home / ".local/share"), str(sb.dir / "data")
        from spor.agent import Agent, Options
        from spor.backends import wayland
        from spor.cloud import make_brain
        from spor.launcher import DesktopLauncher
        wayland.STATE_DIR = sb.dir / "state"
        wayland.TOKEN_FILE = wayland.STATE_DIR / "token"
        (sb.home / "Documents").mkdir(parents=True, exist_ok=True)
        if connect:
            connect()
        else:
            far = Far(port)
            codex_plan.shared = lambda: far
            providers.add("chatgpt", None, model, True)
        desktop, brain = wayland.WaylandDesktop().start(), make_brain("cloud")
        if open_before:
            subprocess.Popen([open_before], env={**os.environ}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(5)
        agent = Agent(desktop, brain, home=str(sb.home), launcher=DesktopLauncher(), options=Options(mode="drive", speed="fast", max_steps=15, blackout_pids=sorted({w["pid"] for w in desktop.windows()})),
                      allowed_roots=[str(sb.home / "Documents")], on_status=lambda state, text="": text and print(f"  {time.time() - began:5.1f} s [{state}] {text}", flush=True),
                      on_confirm=lambda *a, **k: True)
        print(f"open before and hidden unless named: {[w['app'] for w in desktop.windows() if w['pid'] in agent.o.blackout_pids]}", flush=True)
        began = time.time()
        result = agent.run(goal)
        took = time.time() - began
        desktop.stop()
        saved = sb.home / "Documents" / file
        text = saved.read_text() if saved.exists() else ""
        times = sorted(c["t"] for c in brain.calls)
        print(f"{result['status']}: {result.get('summary')}\n{took:.1f} s in all, {len(times)} answers of {model}, median {times[len(times) // 2]:.1f} s, "
              f"tokens in/cached {[(c['prompt_tokens'], c['cached_tokens']) for c in brain.calls]}\n{file}: {text!r}")
        good = [w.strip(" -*").lower() for w in text.split()] == list(words)
        print("PASS" if good else "FAIL")
        return 0 if good else 1
    finally:
        sb.stop()


if __name__ == "__main__":
    sys.exit(inside(*sys.argv[2:4]) if sys.argv[1:2] == ["--inside"] else outside((sys.argv[1:] or [codex_plan.SUGGEST[0]])[0]))
