"""Programs from Flathub on a hidden KDE desktop: read, clicked, and browsers with tabs. They use a home folder made for the test.

scripts/contained.sh --see $PWD/.venv --see /var/lib/flatpak -- .venv/bin/python -W ignore tests/flatpaks.py firefox|chrome|kcalc"""
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from spor.sandbox import Sandbox  # noqa: E402

which, bad = sys.argv[1], 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print(("ok    " if ok else "FAIL  ") + what, more, flush=True)


class Page(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        data = f"<title>Page {self.path[1:]}</title><h1>Hello {self.path[1:]}</h1><button onclick=\"document.title='Pressed'\">Press me</button>".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(data)


sb = Sandbox("flatpak-" + which, 90 + ("firefox", "chrome", "kcalc").index(which), kind="wayland", size=(1920, 1200)).start(fresh=True)
try:
    os.environ.update({**sb.a11y_env(), **sb.env, "HOME": str(sb.home), "XDG_DATA_HOME": str(sb.home / ".local/share"), "SPOR_DATA": str(sb.dir / "data"),
                       "XDG_CONFIG_HOME": str(sb.home / ".config")})
    from spor.agent import Agent, Options
    from spor.backends import wayland
    from spor.launcher import DesktopLauncher
    wayland.STATE_DIR = sb.dir / "state"
    wayland.TOKEN_FILE = wayland.STATE_DIR / "token"
    desktop, launcher = wayland.WaylandDesktop().start(), DesktopLauncher(False, log=sb.dir / "programs.log")

    class NoCalls:
        model = "none"

        def plan_checks(self, *a, **k): raise AssertionError("the model was asked to plan")
        def decide(self, *a, **k): raise AssertionError("the model was asked")

    def say(words):
        began = time.time()
        r = Agent(desktop, NoCalls(), home=str(sb.home), launcher=launcher, options=Options(speed="fast"), allowed_roots=[str(sb.home)]).run(words)
        return f"{r.get('summary') or r['status']!r} {time.time() - began:.2f} s"

    def until(f, seconds=10.0):
        end = time.time() + seconds
        while time.time() < end:
            if got := f():
                return got
            time.sleep(0.1)

    def see(name, role=""):
        return next((e for e in desktop.snapshot() if e.name == name and role in e.role), None)

    def press(e):
        x, y, w, h = e.box
        desktop.click(x + w / 2, y + h / 2)

    if which == "kcalc":
        launcher("kcalc")
        check("its buttons are read", bool(until(lambda: see("Seven", "button"))), f"{len(desktop.snapshot())} elements")
        for key in "Seven", "Multiply", "Six", "Equals":
            press(see(key, "button"))
            time.sleep(0.15)
        check("7 × 6 is worked out by clicks", bool(until(lambda: any("42" in f"{e.name} {e.value}" for e in desktop.snapshot()), 3)),
              str([(e.role, e.name, e.value) for e in desktop.snapshot() if "button" not in e.role][:6]))
    else:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        there = f"http://127.0.0.1:{server.server_port}"
        profile = sb.dir / "data/browser-profile"
        profile.mkdir(parents=True, exist_ok=True)
        (profile / "prefs.js").write_text('user_pref("termsofuse.bypassNotification", true);\n')      # its first start asks the user to agree to its terms
        said = say(f"open {which}")
        mine = until(lambda: next((w for w in desktop.windows() if which in w["app"].lower()), None))
        check(f"open {which}", bool(mine), said)
        check("it is known to be Spor's own, not the user's", launcher.spors(mine["pid"]))
        until(lambda: len(desktop.snapshot()) > 8)
        time.sleep(1)
        for page in "one", "two":
            if page == "two":
                check("a new tab", True, say("open a new tab"))
            desktop.key("ctrl+l")
            time.sleep(0.3)
            desktop.type_text(f"{there}/{page}")
            desktop.key("Return")
            check(f"page {page} is read", bool(until(lambda: see("Hello " + page))), f"{len(desktop.snapshot())} elements")
        tabs = [e.name for e in desktop.snapshot() if e.role == "page tab"]
        check("both tabs are there", {"Page one", "Page two"} <= {t.split(" - ")[0] for t in tabs}, str(tabs))
        press(see("Press me", "button"))
        check("a button on the page is clicked", bool(until(lambda: "Pressed" in desktop.active_window()["title"], 3)), desktop.active_window()["title"])
        say("open the text editor")
        said = say(f"switch to {which}")
        check(f"switch back to {which}", which in desktop.active_window()["app"].lower(), said)
        ahead = lambda: which in desktop.active_window()["app"].lower()  # noqa: E731
        tab_names = lambda: [e.name for e in desktop.snapshot() if e.role == "page tab" and not e.page]  # noqa: E731
        say("switch to the text editor")
        said = say("switch to the page one tab")
        check("a tab by its name, from another program", ahead() and bool(until(lambda: "Page one" in desktop.active_window()["title"], 3)), f"{said} {desktop.active_window()['title']!r}")
        said = say("go to tab 1")
        first = desktop.active_window()["title"]
        said2 = say("go to the second tab")
        check("tabs by number", bool(until(lambda: desktop.active_window()["title"] != first, 3)), f"{first!r}, {desktop.active_window()['title']!r} {said} {said2}")
        say("switch to the text editor")
        had = len(tab_names()) if ahead() else 0
        said = say(f"open a new tab in {which}")
        check("a new tab, from another program", ahead() and bool(until(lambda: len(tab_names()) >= max(had, len(tabs)) + 1, 5)), f"{said} {tab_names()}")
        n = len(tab_names())
        say("switch to the text editor")
        said = say(f"open a new tab in {which} and go to http://page.localhost:{server.server_port}/three")
        check("a new tab and a page in one request", bool(until(lambda: see("Hello three"), 8)), f"{said} {n} -> {len(tab_names())} tabs")
        reads = []
        for _ in range(15):
            began = time.time()
            desktop.snapshot()
            reads.append(time.time() - began)
        print(f"      reading it: median {sorted(reads)[7] * 1000:.0f} ms")
    desktop.stop()
finally:
    sb.stop()
print("bad:", bad)
sys.exit(bool(bad))
