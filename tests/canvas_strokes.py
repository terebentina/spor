"""Drawing in a program: a small GTK canvas on a hidden desktop, which writes down every press, movement and release it gets. No model: a script plays it.
Run behind the wall: scripts/contained.sh -- dbus-run-session -- .venv/bin/python tests/canvas_strokes.py [shots_dir]"""
import json
import math
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

os.environ["SPOR_OLLAMA"] = "http://127.0.0.1:9"        # nobody answers there: this test asks no model for anything
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import spor  # noqa: E402
from spor.sandbox import Sandbox  # noqa: E402

CANVAS = r'''
import json, math, sys, time
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk
log = open(sys.argv[1], "a", buffering=1)
say = lambda *a: log.write(json.dumps([time.time(), *a]) + "\n")
W, H, done, now, tool, hand = 700, 560, [], None, "Freehand", None

def sheet(w): return (w.get_allocated_width() - W) / 2, (w.get_allocated_height() - H) / 2

def trace(cr, what, pts):
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    if what == "Freehand":
        cr.move_to(x0, y0)
        for p in pts[1:]: cr.line_to(*p)
        if len(pts) == 1: cr.line_to(x0 + .1, y0)
    elif what == "Line":
        cr.move_to(x0, y0); cr.line_to(x1, y1)
    elif x0 != x1 and y0 != y1:
        cr.save(); cr.translate((x0 + x1) / 2, (y0 + y1) / 2); cr.scale(abs(x1 - x0) / 2, abs(y1 - y0) / 2); cr.arc(0, 0, 1, 0, 2 * math.pi); cr.restore()
    cr.set_line_width(3); cr.set_line_cap(1); cr.stroke()

def draw(w, cr):
    cr.set_source_rgb(.45, .45, .45); cr.paint()
    x, y = sheet(w)
    cr.set_source_rgb(1, 1, 1); cr.rectangle(x, y, W, H); cr.fill()
    cr.rectangle(x, y, W, H); cr.clip()
    cr.set_source_rgb(.1, .1, .1)
    for what, pts in done + ([now] if now and "--locked" not in sys.argv else []): trace(cr, what, pts)
    if "--brush" in sys.argv and hand:             # its own outline at the pointer, as many drawing programs do
        cr.arc(*hand, 9, 0, 2 * math.pi); cr.set_line_width(1); cr.stroke()

def press(w, e):
    global now
    if e.type != Gdk.EventType.BUTTON_PRESS: say("double", e.x, e.y); return True
    say("press", e.x, e.y, tool, bool(e.state & Gdk.ModifierType.CONTROL_MASK)); now = (tool, [(e.x, e.y)]); w.queue_draw()
    return True

def motion(w, e):
    global hand
    hand = e.x, e.y
    if now: say("motion", e.x, e.y); now[1].append((e.x, e.y))
    if now or "--brush" in sys.argv: w.queue_draw()

def release(w, e):
    global now
    say("release", e.x, e.y)
    if now and "--locked" not in sys.argv: done.append(now)
    now = None; w.queue_draw()

def choose(b, name):
    global tool
    if b.get_active(): tool = name; say("tool", name)

win = Gtk.Window(title="Small Canvas")
row, side, area, first = Gtk.Box(), Gtk.Box(orientation=1, spacing=6, border_width=6), Gtk.DrawingArea(), None
for name in ("Freehand", "Line", "Ellipse"):
    b = Gtk.RadioButton.new_with_label_from_widget(first, name)
    b.set_mode(False); b.connect("toggled", choose, name); b.set_tooltip_text(f"{name}: hold the button and move the mouse over the sheet to draw with it")
    first = first or b; side.pack_start(b, False, False, 0)
for name, f in (("Undo", lambda *_: (done and done.pop(), area.queue_draw())), ("Clear", lambda *_: (done.clear(), area.queue_draw())), ("Save", lambda *_: None)):
    b = Gtk.Button(label=name); b.connect("clicked", f); side.pack_start(b, False, False, 0)
area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
for what, f in (("draw", draw), ("button-press-event", press), ("motion-notify-event", motion), ("button-release-event", release)): area.connect(what, f)
row.pack_start(side, False, False, 0); row.pack_start(area, True, True, 0)
win.add(row); win.connect("destroy", Gtk.main_quit); win.maximize(); win.show_all(); say("ready")
Gtk.main()
'''

HOLD = """
import sys, time
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from spor.backends import wayland
wayland.STATE_DIR = Path(sys.argv[2])
wayland.TOKEN_FILE = wayland.STATE_DIR / "token"
b = wayland.WaylandDesktop().start()
b.stroke([(500, 300), (900, 300), (900, 600), (500, 600)] * 5, lambda: print("drawing", flush=True))
"""
shots, bad = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None, 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print(("ok    " if ok else "FAIL  ") + what, more, flush=True)


sb = Sandbox("canvas", 86, kind="wayland").start(fresh=True)
try:
    print("spor from", spor.__file__, flush=True)
    os.environ.update(sb.a11y_env())
    os.environ["XDG_DATA_HOME"] = str(sb.home / ".local/share")
    from spor import vision
    from spor.agent import Agent, Options
    from spor.backends import wayland
    from spor.eyes import shared
    from spor.strokes import INK
    wayland.STATE_DIR = sb.dir / "state"
    wayland.TOKEN_FILE = wayland.STATE_DIR / "token"
    b, running = wayland.WaylandDesktop().start(), []

    class Script:
        """A model that sees the picture and misses what it points at. It answers what it was given to say, with the places of the canvas it is told."""
        model, check_steers, sees, aims, series = "script", False, True, False, True

        def __init__(self, *answers): self.answers, self.seen, self.at = list(answers), [], []
        def plan_checks(self, goal, files=None): return [], 0.0
        def judge(self, words, action): return True, "", 0.0
        def ask_text(self, q, *a, **k): return "", 0.0

        def decide(self, obs, img=None):
            self.seen.append(obs)
            self.at.append(time.time())
            return (self.answers.pop(0)(obs) if self.answers else {"action": "done", "summary": "drawn"}), 0.0, ""

    def program(*options):
        for p in running:
            p.terminate()
            p.wait(5)
        running.clear()
        log = sb.dir / f"canvas{len(options)}.log"
        (sb.dir / "canvas.py").write_text(CANVAS)
        running.append(subprocess.Popen([sys.executable, str(sb.dir / "canvas.py"), str(log), *options], env=sb.app_env("gtk"), cwd=sb.home, start_new_session=True, stderr=subprocess.DEVNULL))
        t0 = time.time()
        while time.time() - t0 < 20 and not any(e.name == "Undo" and e.box[3] > 5 for e in b.snapshot()):
            time.sleep(0.2)
        time.sleep(1)
        return log

    def play(answer, during=None):
        """One task whose model gives this one answer: the brain, the result, what the program got."""
        since, brain = time.time(), Script(answer)
        a = Agent(b, brain, home=str(sb.home), options=Options(speed="default"), on_confirm=lambda d, act: check("no question for a drawing", False, d.reason))
        if during:
            threading.Thread(target=during, args=(a, since), daemon=True).start()
        r = a.run("draw a stick man on the sheet")
        return brain, r["steps_detail"], got(since)

    def got(since):
        return [x for x in map(json.loads, log.read_text().splitlines()) if x[0] >= since]

    def strokes(events):
        out = []
        for t, what, *x in events:
            if what == "press":
                out.append([])
            if what in ("press", "motion", "release") and out:
                out[-1].append((t, x[0], x[1]))
        return out

    def shot(name):
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            vision.save_png(b.frame()[0], shots / f"{name}.png")

    def press(name):
        x, y, w, h = next(e.box for e in b.snapshot() if e.name == name)
        b.click(x + w / 2, y + h / 2)
        time.sleep(0.3)

    def number(obs, name): return next(int(ln.split("]")[0][1:]) for ln in obs.splitlines() if ln.startswith("[") and f"'{name}'" in ln)

    line = lambda *p: {"shape": "line", "points": [list(q) for q in p]}  # noqa: E731
    drag = lambda x, y, u, v: {"action": "drag", "x": x, "y": y, "to_x": u, "to_y": v}  # noqa: E731
    MAN = {"action": "draw", "strokes": [{"shape": "circle", "x": 545, "y": 300, "r": 70}, line((545, 370), (545, 600)), line((545, 430), (485, 520)), line((545, 430), (605, 520)),
                                         line((545, 600), (495, 790)), line((545, 600), (595, 790))]}

    # ---- one drawing ----
    log = program()
    check("the words of a picture can be read here", shared().can_read())
    brain, steps, events = play(lambda obs: MAN)
    shot("stick-man-by-draw")
    canvas = next((ln for ln in brain.seen[0].splitlines() if ln.startswith("CANVAS")), "")
    check("the model is told of the canvas and its sheet", "the sheet in it is at x 27" in canvas, canvas[:170])
    made = strokes(events)
    check("a stick man by one draw", steps[0]["outcome"].endswith(INK) and len(made) == 6, f"{steps[0]['act_s']} s; {steps[0]['outcome']}")
    W, H = b.screen_size()
    head = {(x, y) for _, x, y in made[0]}
    left, top = 111, 28                                     # where the area of the program begins on the screen
    left += round(0.545 * W - left - (min(x for x, _ in head) + max(x for x, _ in head)) / 2)
    off = [abs(math.dist((x + left, y + top), (0.545 * W, 0.3 * H)) - 0.07 * H) for x, y in head]
    gap = max(math.dist(p[1:], q[1:]) for p, q in zip(made[0], made[0][1:]))
    check("the head is round", max(off) < 1.5 and gap < 25, f"{len(head)} points, at most {max(off):.1f} px off; the longest straight piece is {gap:.0f} px")
    ends = [(m[0][1:], m[-1][1:]) for m in made]
    joints = [math.dist(ends[1][0], (ends[0][0][0], ends[0][0][1] + 0.14 * H)), math.dist(ends[2][0], ends[3][0]), math.dist(ends[4][0], ends[1][1]), math.dist(ends[5][0], ends[1][1])]
    check("its parts touch", max(joints) < 1.5, f"at most {max(joints):.1f} px apart")
    held = sum(m[-1][0] - m[0][0] for m in made)
    print(f"      {sum(map(len, made))} points in {held:.2f} s with the button down, {sum(map(len, made)) / held:.0f} a second; double clicks: {sum(e[1] == 'double' for e in events)}")

    # ---- the same stroke by stroke ----
    press("Clear")

    def by_drags(obs):
        tool = lambda name: {"action": "click", "id": number(obs, name)}  # noqa: E731
        return {**tool("Ellipse"), "more": [drag(501, 230, 589, 370), tool("Line"), drag(545, 370, 545, 600), drag(485, 450, 605, 450), drag(545, 600, 495, 790), drag(545, 600, 595, 790)]}
    brain, steps, events = play(by_drags)
    shot("stick-man-by-drags")
    done = [s for s in steps if s.get("outcome")]
    check("the same by a series of drags and tools, asked once", len(brain.seen) == 2 and [e[4] for e in events if e[1] == "press"] == ["Ellipse"] + ["Line"] * 4 and len(done) >= 7,
          f"{len(brain.seen)} questions; {brain.at[-1] - brain.at[0]:.2f} s for {len(done)} steps; {[round(q['t'] - p['t'], 2) for p, q in zip(done, done[1:])]} s from step to step")
    check("each of them left ink", all(s["outcome"].endswith(INK) for s in done if s["action"]["action"] == "drag"), str([s["outcome"] for s in done]))
    check("the canvas is known while the pointer rests on a tool and its tip is open", "CANVAS" in brain.seen[1])

    # ---- stop, and the hand ----
    LONG = {**MAN, "strokes": MAN["strokes"][:2] + [line(*[(300 + 50 * i, 250 if i % 2 else 800) for i in range(11)])] + MAN["strokes"][2:]}      # its third stroke takes seconds
    def third(since):
        while len(strokes(got(since))) < 3 or len(strokes(got(since))[2]) < 5:
            time.sleep(0.005)

    def stops(a, since):
        third(since)
        times.append(time.time())
        a.stop_event.set()

    def pushes(a, since):
        third(since)
        x, y = b.cursor()
        times.append(time.time())
        for i in range(8):                                  # not through the backend, so nothing knows that it was not the user
            b._rd("NotifyPointerMotionAbsolute", "(oa{sv}udd)", (b.stream, float(x + 30 + 9 * i), float(y - 25)))
            time.sleep(0.02)
    for name, during, says in (("stop", stops, "the user stopped it"), ("the hand on the mouse", pushes, "the user took the mouse")):
        press("Clear")
        press("Freehand")
        times = []
        brain, steps, events = play(lambda obs: LONG, during)
        lifted = [e[0] for e in events if e[1] == "release"][-1]
        out = next(s.get("outcome", "") for s in steps)
        check(f"{name} lifts the pen in the third stroke", len(strokes(events)) == 3 and out.startswith(f"stopped after 2 of 7 strokes: {says}") and events[-1][1] != "motion" and lifted - times[0] < 0.2 + 0.15 * (during is pushes),
              f"{1000 * (lifted - times[0]):.0f} ms; {out[:120]}")
    shot("stopped")

    # ---- a brush drawn at the pointer, on a layer that is locked ----
    log = program("--brush", "--locked")
    _, steps, _ = play(lambda obs: drag(400, 300, 600, 600))
    check("a brush at the pointer is not taken for ink", "NOTHING CHANGED" in steps[0]["outcome"], steps[0]["outcome"][:120])
    log = program("--brush")
    _, steps, _ = play(lambda obs: drag(400, 300, 600, 600))
    check("and ink is seen beside it", steps[0]["outcome"].endswith(INK), steps[0]["outcome"][:120])

    # ---- what if Spor is killed while it holds the button? Only told: it is the desktop's matter ----
    since = time.time()
    holder = subprocess.Popen([sys.executable, "-c", HOLD, str(ROOT), str(wayland.STATE_DIR)], stdout=subprocess.PIPE, text=True)
    holder.stdout.readline()
    time.sleep(0.5)
    holder.kill()
    died = time.time()
    time.sleep(2)
    after = [e for e in got(since) if e[1] == "release"]
    print("      killed with the button down:", f"the desktop let go after {1000 * (after[0][0] - died):.0f} ms" if after else "the button stays down", f"({len([e for e in got(since) if e[1] == 'press'])} press)")
    b.click(700, 450)
    time.sleep(0.5)
    print("      let go by the next click of a Spor:", bool([e for e in got(since) if e[1] == "release"]))
finally:
    sb.stop()
print("all good" if not bad else f"{bad} failed")
sys.stdout.flush()
os._exit(bad > 0)
