"""The task of chatgpt_live.py with a model of the user's own saved server (oMLX), on the same hidden KDE desktop.
The key stays outside the wall: a relay on this computer adds it and passes requests on to the saved address only.
Run: .venv/bin/python -W ignore tests/own_server_live.py MODEL [list|window|named] [SERVICE]"""
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import chatgpt_live  # noqa: E402
from spor import cloud, providers  # noqa: E402


# "list" may be done without touching a window; "window" needs typing and the Save As window
TASKS = {"list": {}, "window": {"goal": "Open the text editor, type hello there into a new document with the keyboard, then use the editor's Save As window to save it as greeting.txt in Documents",
                                "file": "greeting.txt", "words": ("hello", "there")},
         # Kate is open already and so hidden, until the user's words name it
         "named": {"goal": "Switch to Kate, type hello there into a new document and save it as greeting.txt in Documents", "file": "greeting.txt",
                   "words": ("hello", "there"), "open_before": "kate"}}


class Relay(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    url = key = ""

    def log_message(self, *a):
        pass

    def pass_on(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)) or None
        req = urllib.request.Request(self.url + self.path.removeprefix("/v1"), body,
                                     {"Authorization": "Bearer " + self.key, "Content-Type": self.headers.get("Content-Type") or "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=100) as r:
                code, data = r.status, r.read()
        except urllib.error.HTTPError as e:
            code, data = e.code, e.read()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = pass_on


def outside(model: str, task: str = "list", name: str = "omlx") -> int:
    s = next(s for s in cloud.extra_services() if s["name"] == name)
    cloud.way_is_safe(s["url"])
    Relay.url, Relay.key = s["url"], s["key_file"].read_text().strip()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Relay)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return subprocess.run([ROOT / "scripts/contained.sh", "--see", ROOT / ".venv", "--", ".venv/bin/python", "-W", "ignore", "tests/own_server_live.py",
                           "--inside", str(server.server_port), model, task], cwd=ROOT, timeout=290).returncode


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inside"]:
        port, model, task = sys.argv[2:5]
        sys.exit(chatgpt_live.inside(port, model, lambda: providers.add("omlx", "added-outside", model, True, url=f"http://127.0.0.1:{port}/v1"), **TASKS[task]))
    sys.exit(outside(*sys.argv[1:4]))
