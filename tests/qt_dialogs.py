"""Saving from a KDE program under another name, through KDE's own file chooser and through the plain one of Qt, on a hidden KDE desktop.

scripts/contained.sh --see $PWD/.venv -- .venv/bin/python -W ignore tests/qt_dialogs.py kde|qt [kate]"""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from spor.sandbox import Sandbox  # noqa: E402

kde, program, bad = sys.argv[1:2] != ["qt"], (sys.argv[2:] or ["kwrite"])[0], 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print(("ok    " if ok else "FAIL  ") + what, more, flush=True)


sb = Sandbox(f"dialogs-{'kde' if kde else 'qt'}-{program}", 83 + 2 * (not kde) + (program == "kate"), kind="wayland", size=(1920, 1200)).start(fresh=True)
try:
    os.environ.update({**sb.a11y_env(), **sb.env, "QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1", "QT_QPA_PLATFORM": "wayland"})
    os.environ["XDG_DATA_HOME"], os.environ["SPOR_DATA"] = str(sb.home / ".local/share"), str(sb.dir / "data")
    if kde:
        os.environ.update(QT_QPA_PLATFORMTHEME="kde", XDG_CURRENT_DESKTOP="KDE", KDE_FULL_SESSION="true", KDE_SESSION_VERSION="6")
    from spor import a11y_linux as a11y
    from spor.agent import Agent, Options
    from spor.backends import wayland
    from spor.launcher import DesktopLauncher
    wayland.STATE_DIR = sb.dir / "state"
    wayland.TOKEN_FILE = wayland.STATE_DIR / "token"
    desktop = wayland.WaylandDesktop().start()
    docs = sb.home / "Documents"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "a.txt").write_text("milk\n")
    editor = subprocess.Popen([program, str(docs / "a.txt")], cwd=sb.home, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    check("an editor's own window is no file chooser", a11y.file_dialog(desktop.scope_pids(), fresh=True) is None)
    seen = []

    class Script:
        """A model that gives these steps, whatever it sees."""
        model, name = "script", "script"
        steps = [{"action": "save_as", "path": "~/Documents/b.txt"}, {"action": "key", "keys": "ctrl+shift+s"}, {"action": "wait", "seconds": 1},
                 {"action": "done", "summary": "done"}]

        def plan_checks(self, goal, files=None): return [], 0.0
        def judge(self, words, action): return True, "", 0.0
        def review(self, *a): return "", 0.0

        def decide(self, observation, image=None):
            seen.append(observation)
            return {"thought": "", "effect": "none", **self.steps[len(seen) - 1]}, 0.0, ""

    agent = Agent(desktop, Script(), home=str(sb.home), launcher=DesktopLauncher(), options=Options(mode="drive", speed="fast", done_check=False),
                  allowed_roots=[str(docs)], on_confirm=lambda *a, **k: True)
    result = agent.run("Save this text as b.txt in Documents too")
    step = next((s for s in result["steps_detail"] if s["action"].get("action") == "save_as"), {})
    check("saved under another name", (docs / "b.txt").exists() and (docs / "b.txt").read_text() == "milk\n", str(step.get("outcome") or result))
    check("in less than 3 s", step.get("act_s", 99) < 3, f"{step.get('act_s')} s")
    check("the second Save dialog was asked for", len(seen) == len(Script.steps), str([(s["action"].get("action"), s.get("outcome"), (s.get("gate") or {}).get("reason")) for s in result["steps_detail"]]))
    told = next((line for line in seen[-1].splitlines() if line.startswith("FILE DIALOG OPEN")), "")
    check("the model is told that a file chooser is open, and its folder", "Documents" in told.partition("To save")[0], told[:120])
    names = [e.name for e in desktop.snapshot() if e.role in ("text", "entry", "combo box") and e.layer == 0]
    check("the model sees which field takes the name", any(n.rstrip(":") == "File name" for n in names), str(names))
    desktop.key("Escape")
    editor.terminate()
    desktop.stop()
finally:
    sb.stop()
sys.exit(bool(bad))
