"""Clicks and typing on two monitors with different scales (100 % and 125 %), in a private hidden KWin with KWrite.
Run: scripts/contained.sh --see $PWD/.venv -- .venv/bin/python -W ignore tests/mixed_scale.py"""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from spor.sandbox import Sandbox  # noqa: E402

sb = Sandbox("mixed", 78, kind="wayland", size=(1920, 1200), screens=2).start(fresh=True)
ok = []


def check(name, passed, extra=""):
    ok.append(bool(passed))
    print(("PASS " if passed else "FAIL ") + name, extra, flush=True)


def until(what, seconds=6.0):
    end = time.time() + seconds
    while time.time() < end:
        if result := what():
            return result
        time.sleep(0.05)
    return what()


try:
    env = {**os.environ, **sb.env, "QT_QPA_PLATFORM": "wayland"}
    subprocess.run(["kscreen-doctor", "output.Virtual-1.scale.1.25"], env=env, capture_output=True, timeout=10)
    time.sleep(0.5)
    os.environ.update(sb.a11y_env())
    os.environ["XDG_DATA_HOME"] = str(sb.home / ".local/share")
    from spor.backends import wayland
    wayland.STATE_DIR = sb.dir / "state"
    wayland.TOKEN_FILE = wayland.STATE_DIR / "token"
    desktop = wayland.WaylandDesktop().start()
    print("monitors", desktop.monitors(), "frame", desktop.frame_size, flush=True)
    check("the second monitor is 1536 x 960 at 125 %", desktop.monitors()[1][2:] == (1536, 960), str(desktop.monitors()))

    document = sb.home / "Documents/note.txt"
    document.parent.mkdir(parents=True, exist_ok=True)
    document.write_text("")
    editor = subprocess.Popen(["kwrite", str(document)], env={**env, **sb.a11y_env(), "QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1"},
                              cwd=sb.home, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until(lambda: "note" in (desktop.active_window() or {}).get("c", ""), 15)

    def move_to(x):
        name = f"mixed-{time.time_ns()}"
        desktop._run_kwin_script(f"workspace.activeWindow.frameGeometry = {{x: {x}, y: 90, width: 900, height: 600}};", name)
        desktop._unload_kwin_script(name)
        until(lambda: desktop.active_window()["g"][0] == x)
        time.sleep(0.5)

    def find(name):
        return until(lambda: next((e for e in desktop.snapshot() if e.name.replace("&", "") == name), None))

    for monitor, x in ((1, 200), (2, 2100)):
        move_to(x)
        for menu in ("File", "Edit", "View"):
            entry = find(menu)
            if entry is None:
                check(f"monitor {monitor}: {menu} is in the accessibility tree", False, str([e.name for e in desktop.snapshot()][:20]))
                continue
            began = time.time()
            desktop.click(*entry.center)
            popups = until(lambda: [w["g"] for w in desktop._all_windows if w["pop"]], 3)
            took = time.time() - began
            check(f"monitor {monitor}: a click on {menu} opens its own menu", bool(popups) and abs(popups[0][0] - entry.box[0]) < 60,
                  f"menu at {popups[0][:2] if popups else None}, button at {entry.box[:2]}, {took * 1000:.0f} ms")
            desktop.key("Escape")
            until(lambda: not [w for w in desktop._all_windows if w["pop"]], 3)
        left, top, width, height = desktop.active_window()["g"]
        desktop.click(left + width // 2, top + height // 2)
        desktop.type_text(f"monitor {monitor} ok\n")
        time.sleep(0.4)

    times = []
    for _ in range(5):
        began = time.time()
        count = len(desktop.snapshot())
        times.append(time.time() - began)
    print(f"reading the window: {count} elements, median {sorted(times)[2] * 1000:.0f} ms", flush=True)
    desktop.key("ctrl+s")
    check("typing on both monitors reached the file", until(lambda: document.read_text().split() == "monitor 1 ok monitor 2 ok".split(), 4),
          repr(document.read_text()))
    editor.terminate()
    desktop.stop()
finally:
    sb.stop()
print(f"{sum(ok)}/{len(ok)} passed")
sys.exit(0 if ok and all(ok) else 1)
