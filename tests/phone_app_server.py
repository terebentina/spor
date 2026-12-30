"""The other end for the tests of the Android app (android/): the real spor.phone.Phone, with a fake session, fake
speech, a picture instead of the screen and a fake screen lock. Nothing here can reach your desktop, your settings or
your running Spor: tests.fakes gives it a settings folder of its own, and it listens on 127.0.0.1 only.

It is told what to do over a channel that is not part of the phone's API: one JSON object a line, one a line back.

  python tests/phone_app_server.py                 the lines come over stdin (the JVM tests); it ends with stdin
  python tests/phone_app_server.py COMMAND ...     runs COMMAND and ends with it. {control} in COMMAND becomes the port
                                                   on 127.0.0.1 that takes the lines (the test on the emulator)
"""
import base64
import json
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.fakes import TMP  # noqa: E402  first: it moves the settings folder away from the user's own

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from spor import phone  # noqa: E402
from spor.speech import Heard  # noqa: E402

phone.lan_address = lambda: "127.0.0.1"
phone.socket.gethostname = lambda: "my-computer"
PAUSED = 'Paused. Say "Hey Spor, continue" to go on, or "stop" to end it.'


class Session:
    """What the phone link needs of spor.session.Session, without a desktop behind it."""

    def __init__(self):
        self.overlay = self.listener = self.agent = self.last_rewind = None
        self.held, self.got = False, []          # got: everything that came in, in its order
        self.events = types.SimpleNamespace(put=lambda ev: self.got.append([ev.kind, ev.text]))

    def paused_by_user(self): return self.held

    def pause_task(self, why):
        self.held = True
        self.got.append(["pause", why])
        self.overlay.send(state="paused", text=PAUSED)

    def continue_task(self, why):
        self.held = False
        self.got.append(["continue", why])
        self.overlay.send(state="thinking", text="Working on it")

    def stop_task(self, why):
        self.held = False
        self.got.append(["stop", why])
        self.overlay.send(state="idle", text="Stopped.", busy=False)

    def say(self, text): self.got.append(["say", text])


def desktop(n):
    """A picture that is a little different every time, in the shape of a screen."""
    img = Image.new("RGB", (1920, 1080), (28, 44, 84))
    d = ImageDraw.Draw(img)
    d.rectangle((180, 120, 1500, 900), fill=(245, 246, 250))
    d.rectangle((180, 120, 1500, 176), fill=(60, 66, 84))
    for i in range(14):
        d.rectangle((240, 230 + i * 44, 700 + (i * 167) % 700, 250 + i * 44), fill=(150, 156, 172))
    d.rectangle((0, 1030, 1920, 1080), fill=(16, 18, 26))
    d.rectangle((40 + (n * 60) % 1800, 1044, 80 + (n * 60) % 1800, 1066), fill=(77, 140, 255))
    return np.asarray(img)


class Server:
    def __init__(self):
        self.lock = threading.RLock()
        self.p = None
        self.open()

    def open(self, port=0):
        self.words, self.heard, self.slow, self.fail, self.keys, self.shots = "Open the browser.", [], {}, [], [], 0
        self.stranger, self.frame, self.linger, self.result, self.asking = False, True, threading.Event(), None, None
        self.linger.set()
        self.session = Session()
        backend = types.SimpleNamespace(frame=self.picture, screen_size=lambda: (1920, 1080), view=lambda: (0, 0, 1920, 1080))
        no = types.SimpleNamespace(locked=lambda: False, enabled=lambda: False, off_reason=lambda: "", lock=lambda: (False, "a test"),
                                   unlock=lambda: (False, "a test"), check_pin=lambda pin: (False, "a test"))
        p = phone.Phone(self.session, backend, port=port, host="127.0.0.1", stt=types.SimpleNamespace(hear=self.hear), log=lambda t: None,
                        screen_lock=no)
        allowed, done = p.allowed, p.hub.asked_done

        def counted(ip, key):
            self.keys.append(key)
            return "only devices on your own network" if self.stranger else allowed(ip, key)

        def lingering(qid):
            self.linger.wait(20)
            done(qid)
        p.allowed, p.hub.asked_done = counted, lingering
        for name in ("talking", "voice", "answer"):
            setattr(p, name, self.slowed(name, getattr(p, name)))
        self.p = p.start()

    def slowed(self, name, real):
        def run(*a):
            time.sleep(self.slow.get(name, 0))
            if name in self.fail:
                raise ValueError(f"{name} went wrong")
            return real(*a)
        return run

    def picture(self):
        self.shots += 1
        return (desktop(self.shots) if self.frame else None), time.time()

    def hear(self, audio, name=True, noisy=False):
        self.heard.append(round(len(audio) / 16000, 2))
        return Heard(self.words)

    # what a line can ask for ---------------------------------------------------
    def info(self):
        return {"port": self.p.port, "key": self.p.pair["key"], "fingerprint": self.p.fingerprint, "link": self.p.url()}

    def code(self, ip=None):
        """The picture that the computer shows to pair a phone. ip: as if the computer had this address."""
        if ip:
            self.p.ip = ip
        return {"png": base64.b64encode(phone.qr_png(self.p.url(), Path(TMP) / "pair.png").read_bytes()).decode()}

    def fresh(self):
        """As if nothing had happened: a new session, no wrong keys counted, a port of its own."""
        self.linger.set()
        self.p.close()
        self.open()
        return self.info()

    def down(self):
        self.linger.set()
        self.p.close()

    def up(self, certificate=None):
        """Spor started again on the same port. certificate: "new" for another one, "old" for the one before that."""
        if certificate == "new":
            self.old = [(file, file.read_bytes()) for file in (phone.CERT, phone.KEY)]
            phone.CERT.unlink()
        elif certificate == "old":
            for file, data in self.old:
                file.write_bytes(data)
        self.open(self.p.port)
        return self.info()

    def new_key(self):
        phone.pairing(new=True)

    def send(self, **msg): self.session.overlay.send(**msg)

    def you(self, text): self.p.hub.you(text)

    def set(self, words=None, frame=None, screen=None, slow=None, fail=None, stranger=None, linger=None):
        """linger: an answered question stays in the state until this is false again, as while the session is busy."""
        if words is not None:
            self.words = words
        if frame is not None:
            self.frame = frame
        if screen is not None:
            self.p.show_screen = screen
        if slow is not None:
            self.slow = slow
        if fail is not None:
            self.fail = fail
        if stranger is not None:
            self.stranger = stranger
        if linger is not None:
            (self.linger.clear if linger else self.linger.set)()

    def ask(self, text, seconds=60, **buttons):
        here = self.here = []
        overlay = self.session.overlay

        def run():
            self.result = overlay.confirm(text, seconds, also=lambda: here[0] if here else None, **buttons)
        self.result = None
        before = overlay.hub._n
        self.asking = threading.Thread(target=run, daemon=True)
        self.asking.start()
        while overlay.hub._n == before:
            time.sleep(0.005)
        return {"id": overlay.hub._n}

    def answer_here(self, ok):
        """The question is answered on the computer."""
        self.here.append(ok)
        self.asking.join(5)

    def seen(self):
        q = self.p.hub.s["question"]
        return {"got": self.session.got, "heard": self.heard, "keys": self.keys, "shots": self.shots, "result": self.result, "open": q and q["id"]}

    def line(self, text):
        try:
            msg = json.loads(text)
            with self.lock:
                return json.dumps({"ok": True, **(getattr(self, msg.pop("do"))(**msg) or {})})
        except Exception as e:  # noqa: BLE001  the test that asked sees it
            return json.dumps({"ok": False, "error": repr(e)})


def main(command):
    server = Server()
    try:
        if not command:
            for text in sys.stdin:
                print(server.line(text), flush=True)
            return 0

        class Control(socketserver.StreamRequestHandler):
            def handle(self):
                for text in self.rfile:
                    self.wfile.write((server.line(text) + "\n").encode())

        class ControlServer(socketserver.ThreadingTCPServer):
            daemon_threads = True

        with ControlServer(("127.0.0.1", 0), Control) as control:
            threading.Thread(target=control.serve_forever, daemon=True).start()
            port = str(control.server_address[1])
            code = subprocess.call([a.replace("{control}", port) for a in command])
            control.shutdown()
            return code
    finally:
        server.down()
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
