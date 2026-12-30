"""Drawing with the mouse in a program: what one `draw` of the model means on the screen, how HISTORY tells it, what of it can be seen, and which
places of an earlier answer still hold. (draw.py is something else: the marks Spor puts on the screen for the user.)"""
from __future__ import annotations

import json
import math
import time

import numpy as np

from . import aim
from .backends.base import least_seconds, normalize_combo, seconds_along
from .brain import MOST_STROKES, plain, points
from .eyes import AROUND

MOST_POINTS = 60                       # of one line or curve; and of all strokes of a draw together:
MOST_SECONDS = 20.0                    # so long nothing but the user's hand, voice or Stop ends it
SAID = 300                             # characters: older lines of HISTORY are cut at 360
AGAIN, NEAR = 0.5, 12                  # two presses within so many seconds and pixels are a double click for a program
LOOKS = (0.2, 1.0)                     # seconds after the release: from when to when ink is looked for. Before that, what shows may be the shape while it was pulled
BEHIND = 0.15                          # seconds that the picture may be behind the mouse, on a busy computer
BEND = math.radians(8)                 # a curve gets a point at least that often
SPOT = 24                              # pixels around the pointer that are no ink: a program may paint its brush there
SHEET_MOVED = 8                        # pixels of the picture: sheet_in finds its edges in steps of 4
FORM = ('{"action": "draw", "strokes": [{"shape": "line", "points": [[x, y], [x, y]]}, {"shape": "curve", "points": [[x, y], [x, y], [x, y]]}, '
        '{"shape": "circle", "x": x, "y": y, "r": r}]}')
INK = ". The picture there changed"
NO_INK = ", but NOTHING CHANGED in the picture: no ink came and nothing moved. Look at the chosen tool, its color or size, and the layer"
UNSEEN = ". The screen could not be read after it, so whether that left ink is not known"


def quoted(v) -> str:
    """What a model wrote where a number belongs, short enough for HISTORY."""
    if isinstance(v, (list, tuple, dict)):
        return "a list"
    try:
        said = v[:40] if isinstance(v, str) else str(v)
    except ValueError:                             # Python writes down no number of more than 4,300 digits
        return "a number of thousands of digits"
    return said if len(said) <= 24 else said[:20] + "..."


def _number(v) -> float:
    if (n := plain(v)) is None:
        raise ValueError(f"{quoted(v)} is no number that names a place on the 0-1000 grid")
    return round(n, 3)                             # far less than a pixel: what is nearer than that is the same place, and no outline divides by it


def read(strokes) -> list[dict]:
    """The strokes as the model gave them, with real numbers. ValueError says in words what is wrong."""
    if not isinstance(strokes, list) or not strokes:
        raise ValueError("draw needs strokes, a list of lines, curves and circles")
    if len(strokes) > MOST_STROKES:
        raise ValueError(f"{len(strokes)} strokes are too many, {MOST_STROKES} are allowed in one draw. Put the rest into the next one")
    out = []
    for n, s in enumerate(strokes, 1):
        shape = s.get("shape") if isinstance(s, dict) else None
        try:
            if shape == "circle":
                if None in (s.get("x"), s.get("y"), s.get("r")):
                    raise ValueError("a circle needs x, y and r")
                x, y, r = (_number(s[k]) for k in "xyr")
                if r <= 0:
                    raise ValueError("r must be more than 0")
                out.append({"shape": shape, "x": x, "y": y, "r": r})
            elif shape in ("line", "curve"):
                pts, least = s.get("points"), 2 if shape == "line" else 3
                if not isinstance(pts, list) or not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in pts):
                    raise ValueError("points must be a list of [x, y]")
                if not least <= len(pts) <= MOST_POINTS:
                    raise ValueError(f"a {shape} needs {least} to {MOST_POINTS} points, this one has {len(pts)}")
                out.append({"shape": shape, "points": [(_number(x), _number(y)) for x, y in pts]})
            else:
                raise ValueError("its shape must be line, curve or circle")
        except ValueError as e:
            raise ValueError(f"stroke {n}: {e}") from None
    return out


def smooth(pts: list[tuple]) -> list[tuple]:
    """A curve through all of these points (centripetal Catmull-Rom: it makes no loops of its own); a closed one if the last is the first.
    As few points as keep it smooth, because each one takes time to draw: many where it bends, few where it is straight."""
    pts = [pts[0]] + [q for p, q in zip(pts, pts[1:]) if q != p]
    if len(pts) < 3:
        return pts
    closed = pts[0] == pts[-1]
    first, last = (pts[-2], pts[1]) if closed else ((2 * pts[0][0] - pts[1][0], 2 * pts[0][1] - pts[1][1]), (2 * pts[-1][0] - pts[-2][0], 2 * pts[-1][1] - pts[-2][1]))
    ext, out = [first, *pts, last], [pts[0]]
    for a, b, c, d in zip(ext, ext[1:], ext[2:], ext[3:]):
        t0 = 0.0
        t1 = t0 + math.dist(a, b) ** 0.5
        t2 = t1 + math.dist(b, c) ** 0.5
        t3 = t2 + math.dist(c, d) ** 0.5
        n, heading = max(3, math.ceil(math.dist(b, c) / 2)), None
        for k in range(1, n):
            t = t1 + (t2 - t1) * k / n
            mix = lambda p, q, u, v: tuple((v - t) / (v - u) * i + (t - u) / (v - u) * j for i, j in zip(p, q))  # noqa: B023, E731
            ab, bc, cd = mix(a, b, t0, t1), mix(b, c, t1, t2), mix(c, d, t2, t3)
            p, (x, y) = mix(mix(ab, bc, t0, t2), mix(bc, cd, t1, t3), t1, t2), out[-1]
            now = math.atan2(p[1] - y, p[0] - x)
            heading = now if heading is None else heading
            if math.dist(p, out[-1]) >= 12 or abs(math.remainder(now - heading, math.tau)) >= BEND:
                out.append(p)
                heading = now
        if len(out) > 1 and math.dist(out[-1], c) < 1 and out[-1] != b:
            out.pop()                              # no tiny last step: its direction would be chance
        out.append(c)
    return out


def outline(stroke: dict, on_screen, tall: float) -> list[tuple]:
    """The way of the pen on the screen. on_screen(x, y): the place for one of the grid; tall: how many pixels its 1000 are from top to bottom."""
    if stroke["shape"] != "circle":
        pts = [on_screen(*p) for p in stroke["points"]]
        return smooth(pts) if stroke["shape"] == "curve" else pts
    (x, y), r = on_screen(stroke["x"], stroke["y"]), stroke["r"] / 1000 * tall
    n = max(16, math.ceil(2 * math.pi * r / min(10.0, math.sqrt(4 * r))))        # so that no side of it is more than half a pixel off the circle
    return [(x + r * math.sin(2 * math.pi * k / n), y - r * math.cos(2 * math.pi * k / n)) for k in range(n)] + [(x, y - r)]


def box_of(pts) -> tuple[float, float, float, float]:
    (x0, y0), (x1, y1) = (tuple(f(p[i] for p in pts) for i in (0, 1)) for f in (min, max))
    return x0, y0, x1 - x0, y1 - y0


def in_short(act: dict) -> str:
    """"1 circle, 5 lines": for the island, the phone, a question, and the beginning of the line in HISTORY."""
    shapes = [s["shape"] for s in act.get("strokes") or [] if isinstance(s, dict) and s.get("shape") in ("line", "curve", "circle")] if isinstance(act.get("strokes"), list) else []
    return ", ".join(f"{shapes.count(s)} {s}{'s' if shapes.count(s) > 1 else ''}" for s in dict.fromkeys(shapes)) or "strokes"


def in_places(strokes: list[dict], boxes: list[tuple], room: int) -> str:
    """Where each one is on the grid, as far as there is room. boxes: (x0, y0, x1, y1) of each of them on the grid."""
    out, at = "", lambda p: f"({p[0]:.0f},{p[1]:.0f})"  # noqa: E731
    for n, (s, (x0, y0, x1, y1)) in enumerate(zip(strokes, boxes)):
        area = f"x {x0:.0f}-{x1:.0f}, y {y0:.0f}-{y1:.0f}"
        if s["shape"] == "circle":
            said = f"circle {area}"
        elif s["shape"] == "line" and len(s["points"]) <= 4:
            said = "line " + " to ".join(map(at, s["points"]))
        else:
            said = f"{s['shape']} {at(s['points'][0])} to {at(s['points'][-1])} within {area}"
        rest = f"; and {len(strokes) - n - 1} more" if n + 1 < len(strokes) else ""
        if len(out) + 2 + len(said) + len(rest) > room:
            return f"{out}; and {len(strokes) - n} more" if out else f"{len(strokes)} strokes"
        out += ("; " if out else "") + said
    return out


class Strokes:
    """The part of the agent that draws in a program."""
    _canvas_then: tuple | None = None      # what the places in the model's last answer belong to (_ground)
    _steady = True                         # and has nothing been done since that could have moved the view?
    _front_box: tuple | None = None        # the box of the window in front, when the screen was read last
    _strokes = 0                           # how many strokes of this task changed the picture
    _ink: bool | None = None               # did the last step's stroke change the picture? None: it was none, or nobody looked
    _cut_off = _hand_told = False          # was the last draw cut short, and did its outcome say that it was the user's hand?
    _unsure = False                        # was it a stroke whose ink nobody could look for?
    _ended = ""                            # why a series could not go on

    # ---------------- what the model is told ----------------
    def _canvas_line(self) -> str:
        """The one place that explains how to draw on a canvas: first what matters most."""
        g = {k: (*self._grid(b[0], b[1]), *self._grid(b[0] + b[2], b[1] + b[3])) for k, b in (("area", self._canvas), ("sheet", self._paper)) if b}
        spot = lambda b: f"x {b[0]}-{b[2]}, y {b[1]}-{b[3]}"  # noqa: E731
        _, _, wide, tall = self._part or (0, 0, *self.b.screen_size())
        x0, y0, x1, y1 = g.get("sheet") or g["area"]
        r = max(1, round(min(0.12 * (y1 - y0), 0.3 * (x1 - x0) * wide / tall)))
        x, y = round((x0 + x1) / 2), round(y0 + 0.3 * (y1 - y0))
        example = {"action": "draw", "strokes": [{"shape": "circle", "x": x, "y": y, "r": r}, {"shape": "line", "points": [[x, y + r], [x, round(y0 + 0.8 * (y1 - y0))]]}]}
        return (f"CANVAS: the area {spot(g['area'])} of the screen (0-1000 grid) is a picture, and the program does not tell what is in it" +
                (f"; the sheet in it is at {spot(g['sheet'])}" if "sheet" in g else "") +
                ". Inside this area you work by places on that grid, not by ids: x, y, to_x, to_y or the points of a draw. The numbers in [ ] are ids, never places. "
                "(Only words read in it, \"seen text\", can be clicked or dragged by id.) "
                "With a freehand tool (pencil, brush) use draw; with a shape tool (line, ellipse, rectangle) one drag per shape, from corner to corner. "
                "Choose the tool first; one marked (checked) or (selected) is chosen already. "
                "Plan the whole figure in one reply; if that takes more than 7 steps, use one draw for it. Parts that touch share the same numbers. "
                f"The grid is stretched: 100 across is as long as {100 * wide / tall:.0f} down; the r of a circle counts as down. Example: " + json.dumps(example))

    # ---------------- do the places of an answer still hold? ----------------
    def _ground(self) -> tuple:
        """What a place named by the model belongs to: the canvas, the sheet, the part of the screen in its picture, the window."""
        return self._canvas, self._paper, self._part, self._front_box

    def _keeps_view(self, act: dict, sheet) -> bool:
        """After this step, does the canvas surely show the same part of the drawing? sheet: it is known, so a move of it would be seen."""
        a = act.get("action")
        if a in ("scroll", "turn", "play"):
            return False
        if a == "key":
            *held, key = normalize_combo(str(act.get("keys") or "")) or [""]
            if set(held) == {"ctrl"} and key in ("z", "y") or set(held) == {"ctrl", "shift"} and key == "z":
                return True
            return not set(held) - {"shift"} and len(key) == 1 and (key.isalpha() or key.isdigit() and bool(sheet))      # digits zoom in several drawing programs
        if sheet:
            return True
        if a == "click":          # a tool; but "Zoom in" is a button too, and nobody would see what it did
            el = self._elements.get(act.get("id"))
            return el is not None and (el.role in ("check box", "radio button", "toggle button") or bool(el.states & {"checked", "selected"}))
        return a not in ("double_click", "right_click") and not any(act.get(k) is not None for k in ("id", "ids", *(("to",) if a == "drag" else ())))

    def _still_holds(self, pts: list[tuple] | None, then: tuple | None) -> str:
        """Why these places (on the grid of the picture the model had) cannot be used now; "" if they can. pts None: they cannot be read."""
        if then is None or not then[0] or not self._canvas:
            return "places count only on a canvas"
        (canvas, sheet, part, box), W = then, self.b.screen_size()[0]
        if part != self._part or box != self._front_box:
            return "the window or the screen is another one"
        if not self._steady:
            return "a step may have moved the view"
        if not sheet and canvas != self._canvas:           # a settings bar that opened above it pushed the drawing down, and no sheet shows how far
            return "the canvas is another one"
        if bool(sheet) != bool(self._paper) or sheet and any(
                abs(p - q) > SHEET_MOVED * W / self.b.frame_size[0] for a, b in [(sheet, self._paper)] for p, q in ((a[0], b[0]), (a[1], b[1]), (a[0] + a[2], b[0] + b[2]), (a[1] + a[3], b[1] + b[3]))):
            return "the sheet moved"
        if pts is None:
            return "its places cannot be used"
        if any(outside(pts, c) for c in (canvas, self._canvas)):
            return "it leaves the canvas"
        return ""

    def _places_of(self, act: dict) -> list[tuple] | None:
        """Every place on the screen that this drag or draw names by itself; None if they cannot be read."""
        if act["action"] == "drag":
            pts = [self._place(act, x, y) for k, x, y in (("id", "x", "y"), ("to", "to_x", "to_y")) if act.get(k) is None]
            return None if None in pts else pts
        try:
            strokes = read(act.get("strokes"))
        except ValueError:
            return None
        return None if self._unfit(strokes) else [p for way in self._ways(strokes) for p in way]

    def _place(self, act: dict, x: str, y: str) -> tuple | None:
        """The place on the screen that these two fields name, if they are numbers."""
        at = plain(act.get(x)), plain(act.get(y))
        return None if None in at else self._xy({"x": at[0], "y": at[1]})

    def _ways(self, strokes: list[dict]) -> list[list[tuple]]:
        tall = (self._part or (0, 0, *self.b.screen_size()))[3]
        return [outline(s, lambda x, y: self._xy({"x": x, "y": y}), tall) for s in strokes]

    # ---------------- did it leave ink? ----------------
    def _picture(self, box) -> tuple:
        """What this part of the screen shows, every pixel of it, and what in it is no ink: the mouse (a program may paint its brush there), Spor's own panel."""
        frame, (W, H), at = self.b.frame()[0], self.b.screen_size(), self.b.cursor()
        x, y, w, h = box
        cut = frame[max(0, int(y * frame.shape[0] / H)):max(0, math.ceil((y + h) * frame.shape[0] / H)), max(0, int(x * frame.shape[1] / W)):max(0, math.ceil((x + w) * frame.shape[1] / W))]
        return cut, at, [] if self.b.overlay_hidden else [tuple(b) for b in self.b.overlay_boxes()]

    def _left_ink(self, box, before: tuple, pts) -> bool:
        """Did a stroke along pts change the picture? Looked at until it did: some programs draw late."""
        t0, held, (W, H), (fw, fh), (was, hand, panel) = time.monotonic(), None, self.b.screen_size(), self.b.frame_size, before
        x, y, w, h = box_of(pts)
        spots = [p for p in (hand, pts[-1]) if p is not None]
        if any(max(abs(q[i] - p[i]) for q in ((x, y), (x + w, y + h)) for i in (0, 1)) <= SPOT for p in spots):
            spots = []                             # all of the stroke lies there
        left, top = max(0, int(box[0] * fw / W)), max(0, int(box[1] * fh / H))
        self.stop_event.wait(LOOKS[0])
        while True:
            now, _, panel_now = self._picture(box)
            if was.shape != now.shape:
                return True
            other = (was != now).any(axis=2)
            for bx, by, bw, bh in [(px - SPOT, py - SPOT, 2 * SPOT, 2 * SPOT) for px, py in spots] + panel + panel_now if other.any() else ():
                other[max(0, int(by * fh / H) - top):max(0, math.ceil((by + bh) * fh / H) - top), max(0, int(bx * fw / W) - left):max(0, math.ceil((bx + bw) * fw / W) - left)] = False
            some = bool(other.any())
            if some and (held is not None and (held & other).any() or max(np.ptp(i) for i in np.nonzero(other)) > 3 * SPOT * fh / H):
                return True
            if self.stop_event.is_set():
                return some
            if time.monotonic() - t0 >= LOOKS[1] and (held is not None or not some):
                return False
            held = other if some else None         # so small a change may be the brush of a picture that is behind: ink is still there at the next look
            time.sleep(BEHIND if some else 0.05)

    def _ink_told(self, box, before: tuple, pts, none: str) -> str:
        """The end of an outcome: did it leave ink? none: what to say if not. The stroke is made by now, so an error here must not hide it."""
        try:
            self._ink = self._left_ink(box, before, pts)
        except Exception as e:  # noqa: BLE001
            self._unsure = True
            if self._rec is not None:
                self._rec.event("ink_error", error=repr(e)[:200])
            return UNSEEN
        return INK if self._ink else none

    def _around(self, pts) -> tuple:
        """The part of the screen where a stroke can be seen, for a model that names places anywhere."""
        (x, y, w, h), (W, H) = box_of(pts), self.b.screen_size()
        return x - W / 10, y - H / 10, w + W / 5, h + H / 5

    # ---------------- draw ----------------
    def _interrupted(self, t0: float, front, heard: int) -> str:
        """Why the pen must be lifted now, or ""."""
        if self.stop_event.is_set():
            return "the user stopped it"
        if len(self.extra_user_text) != heard:
            return "the user said something"
        if self.pause_event.is_set():
            return "the user paused it or began to speak"
        if self._front_id() != front:
            return "another window came to the front"
        return "the user took the mouse" if self.b.user_moved_since(t0) else ""

    def _drawable(self) -> tuple | None:
        """Where this model may draw."""
        return (self._part or (0, 0, *self.b.screen_size())) if points(self.brain) else self._canvas

    def _unfit(self, strokes: list[dict]) -> str:
        """What speaks against them by the given points alone, before any outline is calculated: one of a million pixels takes minutes. "" if nothing does."""
        if self._drawable() is None:
            return ("NOT drawn: no drawing area is known in the window in front (there is no CANVAS line), so these places would be a guess. Bring the drawing program to the "
                    "front, close its menus and dialogs, and look at the screen again. If there is still no CANVAS, it cannot be drawn in this way: say so")
        tall, secs = (self._part or (0, 0, *self.b.screen_size()))[3], 0.0
        for n, s in enumerate(strokes, 1):
            if s["shape"] == "circle":
                (x, y), r = self._xy(s), s["r"] / 1000 * tall
                pts, length = [(x - r, y - r), (x + r, y + r)], math.tau * r
            else:
                pts = [self._xy({"x": x, "y": y}) for x, y in s["points"]]
                length = sum(map(math.dist, pts, pts[1:]))
            if why := self._beyond(n, s, pts):
                return why
            secs += least_seconds(length)
        return self._too_long(secs)

    def _beyond(self, n: int, s: dict, pts) -> str:
        area = self._drawable()
        if not outside(pts, area):
            return ""
        (x0, y0, x1, y1), (l, t), (r, b) = self._on_grid(pts), self._grid(area[0], area[1]), self._grid(area[0] + area[2], area[1] + area[3])
        return (f"NOT drawn: stroke {n} ({s['shape']}, x {x0:.0f}-{x1:.0f}, y {y0:.0f}-{y1:.0f}) goes beyond the {'screen' if points(self.brain) else 'CANVAS'}, which is x {l}-{r}, y {t}-{b}. "
                "Make it smaller or move it")

    @staticmethod
    def _too_long(secs: float) -> str:
        return f"NOT drawn: all of this takes about {secs:.0f} s, and one draw may take {MOST_SECONDS:.0f} s. Make it smaller, or draw it in parts" if secs > MOST_SECONDS else ""

    def _refuse_draw(self, strokes: list[dict], ways: list[list[tuple]]) -> str:
        """The same for the whole outlines, and where they start."""
        for n, (s, way) in enumerate(zip(strokes, ways), 1):
            if why := self._beyond(n, s, way):
                return why
        for n, way in enumerate(ways, 1) if points(self.brain) else ():
            x, y = way[0]
            on = next((e for e in self._elements.values() if e.role not in AROUND and "offscreen" not in e.states and e.box[0] <= x <= e.box[0] + e.box[2] and e.box[1] <= y <= e.box[1] + e.box[3]), None)
            if on is not None:
                return f"NOT drawn: stroke {n} would start on {on.role} {on.name[:60]!r} and press it. Start on the free sheet"
        return self._too_long(sum(self._pauses(ways)) + sum(map(seconds_along, ways)))

    @staticmethod
    def _pauses(ways) -> list[float]:
        """Before each stroke, so that two that start at the same place do not arrive as a double click."""
        return [0.0] + [max(0.0, AGAIN - seconds_along(p)) if math.dist(p[0], q[0]) <= NEAR else 0.0 for p, q in zip(ways, ways[1:])]

    def _on_grid(self, way) -> tuple:
        x, y, w, h = box_of(way)
        return (*self._grid(x, y), *self._grid(x + w, y + h))

    def _start_changed(self, ways) -> str:
        """The places come from the picture the model had. One new picture for all of them; what is not the same there is refused, and nothing is bent."""
        was = self._still
        if was is None or self._game_seen or self._game_mouse:
            return ""
        try:
            now, screen = aim.take(self.b, True), self.b.screen_size()
            for n, way in enumerate(ways if now is not None else (), 1):
                if self.stop_event.is_set():
                    break
                f = aim.compare(was, now, *way[0], screen)
                if f.say != "same":
                    return f"NOT drawn: the place where stroke {n} starts changed while you were deciding: {f.why}. Look at the screen again"
        except Exception as e:  # noqa: BLE001  (as in _still_there: without it the step is made as before)
            if self._rec is not None:
                self._rec.event("follow_error", error=repr(e)[:200])
        return ""

    def _draw(self, act: dict) -> str:
        if self._in_file_manager():
            return "NOT drawn: a file manager is in front, and a press with the mouse would drag its files"
        try:
            strokes = read(act.get("strokes"))
        except ValueError as e:
            return f"error: {e}. The right form: {FORM}"
        if why := self._unfit(strokes) or self._refuse_draw(strokes, ways := self._ways(strokes)):
            return why
        t0, front, heard, why, done, part, broke = time.time(), self._front_id(), len(self.extra_user_text), "", 0, 0.0, False
        everything = [p for way in ways for p in way]
        if refused := self._under_panel_still(everything) or self._start_changed(ways):
            return refused
        self.b.hurry, self.b.way = 0.0, None

        def stop() -> bool:
            nonlocal why
            why = why or self._interrupted(t0, front, heard)
            return bool(why)
        area = self._canvas or self._around(everything)
        before = self._picture(area)
        for way, pause in zip(ways, self._pauses(ways)):
            until = time.monotonic() + pause
            while not stop() and time.monotonic() < until:
                time.sleep(0.02)
            if why:
                break
            try:
                part = self.b.stroke(way, stop)
            except Exception as e:  # noqa: BLE001  the pen is up again (Backend.stroke); what is drawn already has to be told
                why, broke = f"the mouse could not be moved: {str(e)[:120]}", True
                break
            if part < 1:
                break
            done, part = done + 1, 0.0
        said = in_places(strokes[:done], [self._on_grid(w) for w in ways[:done]], SAID - len(in_short(act)))
        if done == len(ways):
            return f"drew {said}" + self._ink_told(area, before, everything, NO_INK)
        self._cut_off, self._hand_told = True, "took the mouse" in why
        cut = f". Stroke {done + 1} is cut off after about {max(1, round(100 * part))} %" if part else f". A piece of stroke {done + 1} may be on the sheet" if broke else ""
        return (f"stopped after {done} of {len(ways)} strokes: {why}{cut}. Drawn: {said}" if done else f"NOT drawn: {why}{cut}") + (self._ink_told(area, before, everything, "") if done or cut else "")


def outside(pts, box) -> bool:
    """By more than the 2 pixels that a place may be off because the grid has whole numbers: the edge that was told is inside."""
    x, y, w, h = box_of(pts)
    return x < box[0] - 2 or y < box[1] - 2 or x + w > box[0] + box[2] + 2 or y + h > box[1] + box[3] + 2
