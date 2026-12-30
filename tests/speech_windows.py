"""The windows in which a model for listening and speaking is chosen, driven from inside (the real windows on a hidden desktop, a stand-in for the
model server). What counts is what is saved afterwards.
Run: scripts/contained.sh -- .venv/bin/python -W ignore tests/speech_windows.py"""
import os
import subprocess
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
EARS, VOICE = "omlx/parakeet-tdt-0.6b-v3", "omlx/Kokoro-82M"


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name, "" if ok else detail, flush=True)


def on_main(f):
    from gi.repository import GLib
    done, out = threading.Event(), []

    def run():
        try:
            out.append(f())
        except Exception as e:  # noqa: BLE001
            out.append(e)
        done.set()
        return False
    GLib.idle_add(run)
    if not done.wait(15):
        raise TimeoutError("the window does not answer")
    time.sleep(0.5)                  # what the change has set off
    if isinstance(out[0], Exception):
        raise out[0]
    return out[0]


def welcome():
    from spor import app, cli, remote_speech as rs, ui
    rows = {}
    real = ui.model_row

    def spy(parent, job, *a):
        rows["win"], rows[job] = parent, real(parent, job, *a)
        return rows[job]

    def user():
        row = rows[rs.LISTENING]
        on_main(lambda: row.set_selected(row.values.index(EARS)))
        app.change(mic="chosen elsewhere")
        on_main(rows["win"].close)
    with mock.patch.object(ui, "model_row", spy):
        drive(user, ui.welcome_window)
    check("a hosted model picked in the welcome counts when the window is closed with X: the name is off and nothing is loaded here",
          rs.state() == "hosted" and not app.load()["listen_for_name"] and not cli.hears_here(mock.Mock(talk_key_only=False)), app.load())
    check("closing the welcome puts back no old value", app.load()["mic"] == "chosen elsewhere", app.load())


def settings():
    from spor import app, remote_speech as rs, ui
    rows = {}
    real, real_switch = ui.model_row, ui.switch

    def spy(parent, job, *a):
        rows["win"], rows[job] = parent, real(parent, job, *a)
        return rows[job]

    def spy_switch(title, *a, **kw):
        rows[title] = real_switch(title, *a, **kw)
        return rows[title]

    def user():
        rs.pick(rs.LISTENING, EARS)                       # another window, or the installer
        on_main(lambda: rows["Speak answers"].set_active(False))
        check("a window that saves one setting leaves a choice made elsewhere alone",
              (app.load()["listen_for_name"], app.load()["speak"], rows["Listen for the name"].get_active()) == (False, False, False), app.load())
        row = rows[rs.LISTENING]
        on_main(lambda: rows["Listen for the name"].set_active(True))
        on_main(lambda: row.set_selected(row.values.index("exact")))
        check("a model here keeps the name on", (rs.state(), app.load()["listening"], app.load()["listen_for_name"]) == ("here", "exact", True), app.load())
        on_main(lambda: row.set_selected(row.values.index(EARS)))
        check("a hosted model switches the name off, and the window shows it",
              (rs.state(), app.load()["listen_for_name"], rows["Listen for the name"].get_active()) == ("hosted", False, False), app.load())
        on_main(rows["win"].close)
    with mock.patch.object(ui, "model_row", spy), mock.patch.object(ui, "switch", spy_switch):
        drive(user, ui.settings_window)


def gtk3():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    from spor import app, remote_speech as rs
    offered, served = rs.offered, threading.Event()

    def all_of(kind, w=None):
        for c in Gtk.Window.list_toplevels() if w is None else w.get_children():
            if isinstance(c, kind):
                yield c
            if isinstance(c, Gtk.Container) and not isinstance(c, Gtk.ComboBox):
                yield from all_of(kind, c)

    def box(value):
        return next(c for c in all_of(Gtk.ComboBoxText) if any(r[1] == value for r in c.get_model()))

    def user():
        ears, says = box("quick"), box("here")
        entry = next(c for c in all_of(Gtk.ComboBoxText) if c.get_has_entry()).get_child()
        save = next(b for b in all_of(Gtk.Button) if b.get_label() == "Save")
        on_main(lambda: (ears.set_active_id(EARS), says.set_active_id(VOICE)))
        served.set()                                      # only now the services answer, and they list nothing any more
        time.sleep(1)
        check("what was picked stays picked when its service does not list it any more", (ears.get_active_id(), says.get_active_id()) == (EARS, VOICE),
              (ears.get_active_id(), says.get_active_id()))
        on_main(lambda: entry.set_text("bf_emma"))
        app.change(island_theme="dark")
        on_main(save.clicked)
        check("Save saves it, with the name off", (rs.state(), rs.state(rs.SPEAKING), app.load()["listen_for_name"]) == ("hosted", "hosted", False), app.load())
        check("Save leaves alone what this window did not change", app.load()["island_theme"] == "dark", app.load())
        on_main(lambda: (says.append("omlx/other", "other"), says.set_active_id("omlx/other")))
        on_main(save.clicked)
        check("another speaking model does not keep the voice of the one before", rs.chosen(rs.SPEAKING) == {"service": "omlx", "model": "other", "voice": ""}, rs.chosen(rs.SPEAKING))
        on_main(lambda: ears.set_active(-1))
        on_main(save.clicked)
        check("Save with nothing selected changes nothing", rs.chosen()["model"] == EARS.partition("/")[2], rs.chosen())
        on_main(Gtk.main_quit)

    def late(job):
        served.wait(20)
        return [], []
    options = rs.options
    with mock.patch.object(rs, "offered", late), mock.patch.object(rs, "options", lambda job, now, found=None: options(job, now, offered(job)[0] if found is None else found)):
        drive(user, app.settings_window_gtk3)


def drive(user, window):
    """The window in this thread, as GTK wants it, and the user in another."""
    trouble = []

    def run():
        time.sleep(2.5)
        try:
            user()
        except Exception as e:  # noqa: BLE001
            trouble.append(repr(e))
            print("FAIL the window could not be driven to the end", trouble, flush=True)
            os._exit(1)
    threading.Thread(target=run, daemon=True).start()
    window()


if len(sys.argv) > 1:
    if not os.environ.get("SPOR_CONTAINED"):
        sys.exit("only behind scripts/contained.sh")
    from test_own_server import OMLX

    from spor import app as A, providers
    server = ThreadingHTTPServer(("127.0.0.1", 0), OMLX)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    providers.add("omlx", "right-key", "Qwen3.8-35B-A3B", True, url=f"http://localhost:{server.server_port}/v1")
    A.save(A.DEFAULTS)
    {"welcome": welcome, "settings": settings, "gtk3": gtk3}[sys.argv[1]]()
    sys.stdout.flush()
    os._exit(0)

from spor.sandbox import Sandbox  # noqa: E402

out = ""
sb = Sandbox("speechwin", 77, kind="wayland").start(fresh=True)
try:
    env = {**os.environ, **sb.a11y_env(), "SPOR_OLLAMA": "http://127.0.0.1:9"}
    for window in ("welcome", "settings", "gtk3"):
        p = subprocess.run([sys.executable, "-W", "ignore", __file__, window], env=env, capture_output=True, text=True, timeout=60)
        said = "\n".join(line for line in p.stdout.splitlines() if line.startswith(("PASS", "FAIL"))) or "FAIL " + window + " " + p.stderr[-1500:]
        if "Traceback" in p.stderr:
            said += "\nFAIL no error in " + window + "\n" + p.stderr[-1500:]
        print(said, flush=True)
        out += said
finally:
    sb.stop()
print("FAILED" if "FAIL" in out else "OK")
sys.exit("FAIL" in out)
