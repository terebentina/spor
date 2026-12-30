"""Everyday commands on a real (hidden) KDE desktop: programs, windows and a screenshot, without any model.

scripts/contained.sh --see $PWD/.venv -- .venv/bin/python -W ignore tests/everyday_desktop.py OUT"""
import shutil
import sys
import tempfile
import time
from pathlib import Path

import os

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from spor.sandbox import Sandbox  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())
out.mkdir(parents=True, exist_ok=True)
sb = Sandbox("evd", 78, kind="wayland", screens=2).start(fresh=True)
os.environ.update({**sb.a11y_env(), **sb.env})
os.environ["XDG_DATA_HOME"], os.environ["SPOR_DATA"] = str(sb.home / ".local/share"), str(sb.dir / "data")
from spor.agent import Agent, Options  # noqa: E402
from spor.backends import wayland  # noqa: E402
from spor.launcher import DesktopLauncher  # noqa: E402

wayland.STATE_DIR = sb.dir / "state"
wayland.TOKEN_FILE = wayland.STATE_DIR / "token"
b = wayland.WaylandDesktop().start()
home, bad = str(sb.home), 0
launcher = DesktopLauncher()


class NoCalls:
    """A model that must not be asked anything."""
    model = "none"
    def plan_checks(self, *a, **k): raise AssertionError("the model was asked to plan")
    def decide(self, *a, **k): raise AssertionError("the model was asked")


def check(what, ok, more=""):
    global bad
    bad += not ok
    print(("ok    " if ok else "FAIL  ") + what, more, flush=True)


def say(text):
    a = Agent(b, NoCalls(), home=home, launcher=launcher, options=Options(speed="fast"), allowed_roots=[home + "/Documents"])
    t = time.time()
    r = a.run(text)
    return r.get("summary", r["status"]), time.time() - t, r


def until(f, t=2.0):
    t0 = time.time()
    while time.time() - t0 < t:
        if f():
            return True
        time.sleep(0.02)
    return False


raw = lambda i: next((w for w in b.windows() if w["id"] == i), None)  # noqa: E731
try:
    said, t, r = say("open the text editor")
    check("open the text editor", r["status"] == "done-quick" and b.active_window() is not None, f"{said!r} {t:.2f} s")
    editor = (b.active_window() or {}).get("id")
    said, t, r = say("open the file manager")
    check("open the file manager", r["status"] == "done-quick" and (b.active_window() or {}).get("id") not in (None, editor), f"{said!r} {t:.2f} s")
    files = (b.active_window() or {}).get("id")
    said, t, r = say("switch to the text editor")
    check("switch to the text editor", until(lambda: (b.active_window() or {}).get("id") == editor), f"{said!r} {t:.2f} s")
    W, H = b.screen_size()[0] // 2, b.screen_size()[1]          # two screens stand next to each other
    was = raw(editor)["box"]
    said, t, r = say("maximize this window")
    check("maximize", until(lambda: raw(editor)["box"][2] >= W * 0.95), f"{said!r} {t:.2f} s {was} -> {raw(editor)['box']}")
    said, t, r = say("make the window smaller")
    check("restore", until(lambda: raw(editor)["box"][2:] == was[2:]), f"{said!r} {t:.2f} s -> {raw(editor)['box']}")
    say("full screen")
    check("full screen", until(lambda: raw(editor)["box"][2:] == (W, H)), str(raw(editor)["box"]))
    say("leave full screen")
    check("leave full screen", until(lambda: raw(editor)["box"][2:] == was[2:]), str(raw(editor)["box"]))
    said, t, r = say("minimize the window")
    check("minimize", until(lambda: raw(editor) is None or raw(editor)["min"]), f"{said!r} {t:.2f} s")
    said, t, r = say("switch to the text editor")
    check("switch brings it back", until(lambda: (b.active_window() or {}).get("id") == editor), said)
    import numpy as np
    x, y, w, h = raw(editor)["box"]
    look = lambda: b.still(fresh=True).pixels[y + 60:y + h - 60, x + 40:x + w - 40, :3].astype(int)  # noqa: E731
    before = look()
    differs = lambda: np.abs(look() - before).mean() > 8  # noqa: E731
    say("show the desktop")
    check("show the desktop: the window is out of the way", until(differs))
    say("show the desktop")
    check("... and back", until(lambda: not differs()))
    said, t, r = say("take a screenshot")
    shots = list(Path(home, "Pictures").glob("*.png"))
    from PIL import Image
    check("screenshot in full size", len(shots) == 1 and Image.open(shots[0]).size == b.screen_size(), f"{said!r} {t:.2f} s")
    if shots:
        shutil.move(shots[0], out / "screenshot.png")
    say("switch to the text editor")
    said, t, r = say("take a screenshot of this window")
    shots = list(Path(home, "Pictures").glob("*.png"))
    check("screenshot of the window", len(shots) == 1 and abs(Image.open(shots[0]).size[0] - raw(editor)["box"][2]) <= 2, f"{said!r} {t:.2f} s")
    if shots:
        shutil.move(shots[0], out / "window.png")
    for side in ("left", "right"):
        said, t, r = say(f"put this window on the {side}")
        check(f"snap to the {side}", until(lambda: raw(editor)["box"][2] < W and raw(editor)["box"][3] > H / 2 and raw(editor)["box"][2:] != was[2:]), f"{said!r} {t:.2f} s -> {raw(editor)['box']}")
    at = raw(editor)["box"][0]
    said, t, r = say("move the text editor to the other screen")
    check("to the other screen", until(lambda: raw(editor)["box"][0] != at), f"{said!r} {t:.2f} s x {at} -> {raw(editor)['box'][0]}")
    say("move the text editor to the other screen")
    say("restore this window")
    say("switch to the file manager")
    said, t, r = say("open a new tab")
    check("a new tab in the file manager", until(lambda: sum(e.role == "page tab" for e in b.snapshot()) >= 2), f"{said!r} {t:.2f} s")
    b.key("ctrl+w")
    said, t, r = say("go back to the previous window")
    check("the window before", until(lambda: (b.active_window() or {}).get("id") == editor), f"{said!r} {t:.2f} s")
    if raw(editor)["title"].startswith("Welcome"):       # Kate begins with a page that is no document
        b.key("ctrl+n")
        time.sleep(0.4)
    b.type_text("not saved yet")
    time.sleep(0.4)
    said, t, r = say("close this window")
    check("close asks about unsaved text", "still open" in said and raw(editor) is not None, f"{said!r} {t:.2f} s")
    if (b.active_window() or {}).get("id") != editor:
        say("switch to the file manager")
        said, t, r = say("switch to the text editor")
        print("      with its dialog open:", repr(said), (b.active_window() or {}).get("title"))
        check("a program whose dialog is open comes to the front", "NOT" not in said and "did not" not in said, repr(said))
        dialog = b.active_window()
        check("KWin tells whose dialog it is", raw(dialog["id"]).get("of") == editor, f"{dialog.get('of')} {editor}")
        a = Agent(b, NoCalls(), home=home, launcher=launcher, options=Options(speed="fast"), allowed_roots=[home + "/Documents"])
        a._fresh("write a note")
        said = a.execute({"action": "focus_window", "window": raw(editor)["title"]})
        check("the model is told about the dialog", said.startswith("focused") and "has to be finished or closed" in said, repr(said))
    b.key("Escape")
    time.sleep(0.4)
    said, t, r = say("close the file manager")
    check("close the file manager", until(lambda: raw(files) is None) and said.startswith("Closed"), f"{said!r} {t:.2f} s")
finally:
    for w in b.windows():
        b.close_window(w["id"])
    b.stop()
    sb.stop()
print("bad:", bad)
sys.exit(bool(bad))
