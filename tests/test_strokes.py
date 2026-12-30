"""Drawing with the mouse in a program: a series of strokes, the action `draw`, and what the model is told about them (strokes.py, agent.py).
The desktop here is a stand-in that puts ink on a picture; a real canvas is in tests/canvas_strokes.py."""
import json
import math
import re
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest import mock

import numpy as np

from fakes import FakeBackend, FakeBrain, el, idle_session
from spor import strokes as S
from spor.agent import Agent, Options, Recorder, describe_action
from spor.backends import base
from spor.elements import Element

TOOLS = [el(i + 1, "menu", f"M{i}", app="paint", box=(i * 80, 0, 80, 20)) for i in range(8)] + [
    el(9, "radio button", "Freehand", app="paint", box=(0, 30, 90, 20), states=("checked",)), el(10, "radio button", "Line", app="paint", box=(0, 60, 90, 20)),
    el(11, "check box", "Fill", app="paint", box=(0, 90, 90, 260)), el(12, "push button", "Zoom in", app="paint", box=(540, 60, 90, 20)),
    el(13, "entry", "Zoom", app="paint", box=(540, 30, 100, 20)), el(14, "list item", "Layer", app="paint", box=(540, 90, 100, 300))]
LINE, ZOOM_IN, FILL, ZOOM = 10, 12, 11, 13
CANVAS = (100, 20, 440, 380)          # what is left between them, on a screen of 640 x 400


def drag(x, y, to_x, to_y):
    return {"action": "drag", "x": x, "y": y, "to_x": to_x, "to_y": to_y}


BODY, ARM, LEG = drag(500, 320, 500, 550), drag(400, 400, 600, 400), drag(500, 550, 430, 700)
MAN = [{"shape": "circle", "x": 500, "y": 260, "r": 60}] + [{"shape": "line", "points": p} for p in (
    [[500, 320], [500, 550]], [[500, 400], [430, 330]], [[500, 400], [570, 330]], [[500, 550], [440, 700]], [[500, 550], [560, 700]])]


NOISE = np.random.default_rng(1).integers(60, 255, (400, 640, 3), np.uint8)          # a photo: no sheet can be told from what is around it


class Paint(FakeBackend):
    """A drawing program: a white sheet on gray, and a pen that leaves ink."""
    frame_size = (640, 400)

    def __init__(self, sheet=(180, 60, 280, 280), els=TOOLS):
        super().__init__(els)
        self.sheet, self.ink, self.at, self.pen, self.wet, self.box, self.after = sheet, [], (5, 5), False, True, (0, 0, 640, 400), None

    def frame(self):
        a = np.full((400, 640, 3), 90, np.uint8) if self.sheet else NOISE.copy()
        if self.sheet:
            x, y, w, h = self.sheet
            a[y:y + h, x:x + w] = 255
        for x, y in self.ink:
            a[int(y):int(y) + 2, int(x):int(x) + 2] = 10
        return a, time.time()

    def windows(self): return [{**super().windows()[0], "app": self.els[0].app, "title": self.els[0].win, "box": self.box}]
    def active_window(self): return {**super().active_window(), "app": self.els[0].app, "title": self.els[0].win}
    def focus_boxes(self): return [self.box]
    def cursor(self): return self.at

    def put(self, x, y):
        if self.pen and self.wet:
            (x0, y0), n = self.at, max(1, int(math.dist(self.at, (x, y))))
            self.ink += [(x0 + (x - x0) * k / n, y0 + (y - y0) * k / n) for k in range(n + 1)]
        self.at = (x, y)

    def button(self, button="left", down=True):
        self.pen = down
        self.did.append(("down" if down else "up", *self.at))
        if not down and self.after:
            self.after()

    def stroke(self, points, stop=None): return base.Backend.stroke(self, points, stop)

    def drag(self, x1, y1, x2, y2, add=False):
        self.did.append(("drag", x1, y1, x2, y2))
        self.at, self.pen = (x1, y1), True
        self.put(x2, y2)
        self.pen = False
        if self.after:
            self.after()

    def dragged(self): return [d[1:] for d in self.did if d[0] == "drag"]


class Case(unittest.TestCase):
    def setUp(self):
        for thing, name, value in ((base, "EVERY", 0.0004), (base, "REST", 0.0004), (S, "LOOKS", (0.0, 0.05)), (S, "AGAIN", 0.02), (S, "BEHIND", 0.01)):
            p = mock.patch.object(thing, name, value)
            p.start()
            self.addCleanup(p.stop)

    def agent(self, script=(), b=None, words=(), aims=False, goal=None, confirm=lambda d, act: False, **kw):
        """Its brain sees the picture and misses what it points at, as the models on one's own computer do."""
        b, brain = b or Paint(), FakeBrain(script)
        brain.sees, brain.aims, brain.series, brain.ask_text = True, aims, True, lambda q, *a: ("", 0.0)
        a = Agent(b, brain, home=tempfile.mkdtemp(), options=Options(speed="fast", **kw), on_confirm=confirm)
        a.on_aim, a.can_resume = lambda *k: None, True
        for name, new in (("can_read", lambda: True), ("elements", lambda f, box, scale, win: [Element(0, "seen text", t, bx, "paint", 1, {"seen"}, win="Page") for t, bx in words])):
            p = mock.patch.object(a.eyes, name, new, create=True)
            p.start()
            self.addCleanup(p.stop)
        if goal:
            r = a.run(goal)
            return a, b, brain, r
        a._rec = Recorder("test")
        a._fresh("draw a stick man")
        a.observe([], "draw a stick man", [], False)
        return a, b

    def play(self, script, b=None, **kw):
        """The script through the real loop: what the program got, what the model was shown, and why a series ended."""
        why, event = [], Recorder.event
        with mock.patch.object(Recorder, "event", lambda s, kind, **k: (kind == "series_ended" and why.append(k.get("why")), event(s, kind, **k))[1]):
            _, b, brain, r = self.agent(script, b, goal="draw a stick man", **kw)
        return b, brain.seen, why, r


class SeriesTest(Case):
    def test_strokes_go_on_with_a_tool_between_them(self):
        """The answers of a real evening: only the first stroke of each was made, and the model was asked again for every other one."""
        b, seen, _, _ = self.play([{**BODY, "more": [ARM, {"action": "click", "id": LINE}, LEG]}])
        self.assertEqual([d[0] for d in b.did], ["drag", "drag", "click", "drag"])
        self.assertEqual(len(seen), 2)
        self.assertEqual(b.dragged()[2], (320, 220, 275, 280))

    def test_the_mark_of_an_unsaved_sheet_in_the_title_changes_no_tool(self):
        """In Drawpile the first stroke makes "sheet — Drawpile" "sheet* — Drawpile", and the tool that came next was not found again."""
        for title, goes_on in (("Page* — Paint", True), ("*Page — Paint", True), ("Other — Paint", False)):
            b = Paint(els=[Element(**{**e.__dict__, "win": "Page — Paint"}) for e in TOOLS])
            b.after = lambda: [setattr(e, "win", title) for e in b.els]  # noqa: B023
            b, seen, _, _ = self.play([{**BODY, "more": [{"action": "click", "id": LINE}, ARM]}], b)
            self.assertEqual((len(b.dragged()), len(seen)), (2, 2) if goes_on else (1, 2), title)

    def test_each_stroke_begins_where_the_last_one_ended(self):
        b, seen, _, _ = self.play([{**BODY, "more": [LEG, drag(430, 700, 570, 700), drag(570, 700, 500, 550)]}])
        self.assertEqual((len(b.dragged()), len(seen)), (4, 2))

    def test_what_may_stand_between_two_strokes(self):
        key = lambda k: {"action": "key", "keys": k}  # noqa: E731
        both, sheet, neither = (True, True), (True, False), (False, False)          # goes on when the sheet is known, and when it is not
        for step, goes_on in ((key("ctrl+z"), both), (key("ctrl+shift+z"), both), (key("b"), both), (key("1"), sheet), (key("ctrl+plus"), neither), (key("alt+b"), neither), (key("Page_Down"), neither),
                              ({"action": "scroll", "direction": "down"}, neither), ({"action": "click", "id": FILL}, both), ({"action": "click", "id": ZOOM_IN}, sheet),
                              ({"action": "type", "id": ZOOM, "text": "50"}, sheet)):
            for known, want in zip((True, False), goes_on):
                b, seen, why, _ = self.play([{**step, "more": [BODY]}], Paint() if known else Paint(sheet=None))
                self.assertEqual((len(b.dragged()), len(why)), (1, 0) if want else (0, 1), (step, known, why))

    def test_a_sheet_that_moved_ends_it(self):
        for by, goes_on in ((5, True), (20, False)):
            b = Paint()
            b.after = lambda: setattr(b, "sheet", (180 + by, 60, 280, 280))  # noqa: B023
            self.assertEqual(len(self.play([{**BODY, "more": [ARM]}], b)[0].dragged()), 2 if goes_on else 1, by)

    def test_a_canvas_without_a_known_sheet_must_be_the_same(self):
        """Choosing a tool opened its settings above the drawing, which stands 60 pixels lower now."""
        for bar, goes_on in (([], True), ([el(40, "panel", "Line settings", app="paint", box=(100, 20, 440, 60)), el(41, "entry", "Width", app="paint", box=(110, 30, 420, 45))], False)):
            b = Paint(sheet=None)
            click = b.click
            b.click = lambda *k, b=b, click=click, bar=bar, **kw: (click(*k, **kw), setattr(b, "els", [*TOOLS, *bar]))[0]
            b, _, why, _ = self.play([{**BODY, "more": [{"action": "click", "id": LINE}, ARM]}], b)
            self.assertEqual((len(b.dragged()), why), (2, []) if goes_on else (1, ["the canvas is another one"]))

    def test_another_window_canvas_or_part_of_the_screen_ends_it(self):
        a, b = self.agent()
        then, pts = a._ground(), [(300, 200), (320, 240)]
        self.assertEqual(then[0], CANVAS)
        self.assertEqual(a._still_holds(pts, then), "")
        for i, other in ((0, None), (1, None), (2, (0, 0, 320, 400)), (3, (10, 0, 630, 400))):
            self.assertTrue(a._still_holds(pts, (*then[:i], other, *then[i + 1:])), i)
        self.assertTrue(a._still_holds([(50, 200)], then))
        self.assertTrue(a._still_holds(pts, None))
        a._canvas = (100, 20, 180, 380)          # a panel opened over a part of it
        self.assertTrue(a._still_holds(pts, then))
        a._canvas = None
        self.assertTrue(a._still_holds(pts, then))

    def test_a_drawing_whose_outline_leaves_the_canvas_is_not_carried(self):
        far = {"action": "draw", "strokes": [{"shape": "circle", "x": 200, "y": 500, "r": 200}]}         # its middle lies inside
        b, seen, why, _ = self.play([{**BODY, "more": [far]}])
        self.assertEqual((why, len(seen)), (["its places cannot be used"], 2))
        self.assertNotIn("NOT drawn", seen[1])
        b, seen, why, _ = self.play([{**BODY, "more": [{"action": "draw", "strokes": MAN}]}])
        self.assertEqual((why, len(seen), len([d for d in b.did if d[0] == "down"])), ([], 2, 6))

    def test_places_outside_a_canvas_and_clicks_by_place_are_never_carried(self):
        for step, kw in ((BODY, {"aims": True}), ({"action": "click", "x": 500, "y": 500}, {})):
            b, seen, why, _ = self.play([{"action": "key", "keys": "b", "more": [step]}], **kw)
            self.assertEqual((len(why), [d for d in b.did if d[0] != "key"]), (1, []), step)

    def test_a_thing_at_one_end_is_found_again(self):
        a, b = self.agent(words=[("Hello World", (300, 200, 80, 20))])
        known, then = dict(a._elements), a._ground()
        word = next(i for i, e in known.items() if e.role == "seen text")
        a._elements = {i + 3: Element(**{**e.__dict__, "id": i + 3}) for i, e in known.items()}
        for step, k in (({"action": "drag", "id": word, "to_x": 400, "to_y": 600}, "id"), ({"action": "drag", "x": 400, "y": 600, "to": word}, "to")):
            self.assertEqual(a._carry(step, known, a._front, then), {"thought": "", **step, k: word + 3})
            self.assertIsNone(a._carry(step, known, a._front))
            self.assertIsNone(a._carry({k: 990 if v == 400 else v for k, v in step.items()}, known, a._front, then))
        a._elements = {i: e for i, e in known.items() if i != word}
        self.assertIsNone(a._carry(step, known, a._front, then))

    def test_it_ends_after_a_stroke_without_ink(self):
        b = Paint()
        b.wet = False
        b, seen, why, _ = self.play([{**BODY, "more": [ARM]}], b)
        self.assertEqual((len(b.dragged()), len(seen), why), (1, 2, ["the stroke changed nothing"]))
        self.assertIn("NOTHING CHANGED", seen[1])

    def test_it_ends_when_the_user_took_the_mouse(self):
        b, hand = Paint(), []
        b.after = lambda: hand.append(1)
        b.user_moved_since = lambda t0: bool(hand and hand.pop())
        b, seen, why, _ = self.play([{**BODY, "more": [ARM]}], b)
        self.assertEqual((len(b.dragged()), why), (1, ["the user took the mouse"]))
        self.assertIn("the user took the mouse for a while", seen[1])

    def test_it_is_written_down_when_the_user_said_more(self):
        b = Paint(els=[Element(**{**e.__dict__, "app": "firefox"}) for e in TOOLS])
        here, observe = [], Agent.observe

        def more(d, act):
            here[-1].extra_user_text.append("a red one")
            return True
        with mock.patch.object(Agent, "observe", lambda a, *k, **kw: (here.append(a), observe(a, *k, **kw))[1]):
            b, _, why, _ = self.play([{"action": "draw", "strokes": MAN, "more": [ARM]}], b, confirm=more)
        self.assertEqual((b.did, why), ([], ["the user said more"]))

    def test_two_tools_in_turn_are_no_loop(self):
        line, free = {"action": "click", "id": LINE}, {"action": "click", "id": 9}
        many = [s for i in range(4) for s in (line, drag(450, 300 + 20 * i, 550, 300 + 20 * i), free, drag(450, 500 + 20 * i, 550, 500 + 20 * i))]
        b, _, _, r = self.play(many)
        self.assertEqual((len(b.did), [s["outcome"] for s in r["steps_detail"] if "NOT done" in s.get("outcome", "")]), (16, []))

    def test_the_same_stroke_without_ink_is_still_a_loop(self):
        b = Paint()
        b.wet = False
        b, _, _, r = self.play([BODY] * 4, b)
        self.assertEqual(len(b.dragged()), 2)
        self.assertIn("NOT done", r["steps_detail"][2]["outcome"])


class HistoryTest(Case):
    def test_both_ends_of_a_drag_are_told(self):
        word = el(7, "seen text", "Hello")
        self.assertEqual(describe_action(BODY, word), "drag (500,320) to (500,550)")          # the word under the place says less than the place
        self.assertEqual(describe_action({"action": "drag", "id": 7, "to_x": 400, "to_y": 600}, word), "drag seen text 'Hello' to (400,600)")
        self.assertEqual(describe_action({"action": "drag", "id": 7, "to": 8, "names": ["list area 'Trash'"]}, word), "drag seen text 'Hello' to list area 'Trash'")
        _, seen, _, _ = self.play([BODY, {"action": "drag", "id": 9, "to": 14}])
        self.assertIn("drag (500,320) to (500,550) -> dragged. The picture there changed", seen[1])
        self.assertIn("drag radio button 'Freehand' to list item 'Layer' -> dragged", seen[2])

    def test_a_drawing_is_told_stroke_by_stroke(self):
        _, seen, _, _ = self.play([{"action": "draw", "strokes": MAN[:2] + [{"shape": "line", "points": [[400, 400], [500, 420], [600, 400]]}, {"shape": "curve", "points": [[400, 600], [500, 650], [600, 600]]}]}])
        self.assertIn("draw 1 circle, 2 lines, 1 curve -> drew circle x 462-538, y 200-320; line (500,320) to (500,550); line (400,400) to (500,420) to (600,400); "
                      "curve (400,600) to (600,600) within x 400-600, y 600-650. The picture there changed", seen[1])

    def test_many_strokes_are_told_in_300_characters(self):
        many = [{"shape": "line", "points": [[400 + i, 300], [400 + i, 500]]} for i in range(30)]
        a, _ = self.agent()
        said = a.execute({"action": "draw", "strokes": many}).removesuffix(S.INK).removeprefix("drew ")
        self.assertLessEqual(len(said + S.in_short({"strokes": many})), 300)
        self.assertRegex(said, r"^line \(400,300\) to \(400,500\); .*; and \d+ more$")
        self.assertEqual(said.count("line ") + int(re.search(r"(\d+) more", said)[1]), 30)

    def ink(self, spot, pts, hand=(5, 5)):
        """Is this one spot of ink seen, after a stroke along pts?"""
        a, b = self.agent()
        b.at = hand
        before = a._picture(CANVAS)
        b.ink, b.at = [spot] if spot else [], pts[-1]
        return a._left_ink(CANVAS, before, pts)

    def test_ink_is_looked_for_in_every_pixel_of_the_canvas(self):
        self.assertTrue(self.ink((431, 301), [(200, 100), (300, 200)]))               # far from the line: the corner of a rectangle
        self.assertFalse(self.ink(None, [(200, 100), (300, 200)]))
        self.assertFalse(self.ink((302, 203), [(200, 100), (300, 200)]))              # a brush at the pointer
        self.assertFalse(self.ink((250, 250), [(200, 100), (300, 200)], hand=(255, 252)))        # and where it was
        self.assertTrue(self.ink((302, 203), [(297, 198), (300, 200)]))               # a dot: all of the stroke lies there

    def test_a_brush_in_a_picture_that_is_behind_is_no_ink(self):
        """On a busy computer the picture still showed the brush where the mouse was a moment before."""
        for stays in (False, True):
            a, b = self.agent()
            before = a._picture(CANVAS)
            b.ink, b.at = [(250, 150)], (300, 200)
            with mock.patch.object(S, "BEHIND", 0.1):
                if not stays:
                    threading.Timer(0.03, b.ink.clear).start()
                self.assertIs(a._left_ink(CANVAS, before, [(200, 100), (300, 200)]), stays)

    def test_spors_own_panel_is_no_ink(self):
        a, b = self.agent()
        b.ov = [(240, 140, 20, 20)]
        before = a._picture(CANVAS)
        b.ink = [(250, 150)]
        self.assertFalse(a._left_ink(CANVAS, before, [(200, 300), (300, 300)]))
        b.ink.append((250, 180))
        self.assertTrue(a._left_ink(CANVAS, before, [(200, 300), (300, 300)]))

    def test_late_ink_is_waited_for(self):
        a, b = self.agent()
        before = a._picture(CANVAS)
        with mock.patch.object(S, "LOOKS", (0.0, 1.0)):
            threading.Timer(0.2, b.ink.append, ((250, 150),)).start()
            self.assertTrue(a._left_ink(CANVAS, before, [(200, 100), (300, 200)]))

    def test_one_line_of_history_does_not_say_both(self):
        """A thin line is too little for the look at the whole screen, which takes every fourth pixel."""
        b = Paint()
        b.put = lambda x, y: b.ink.append((301.0, 101.0)) if b.pen and not b.ink else None
        frame = b.frame
        b.frame = lambda: (lambda a: (a.__setitem__((slice(101, 103), slice(301, 303)), 255) or a.__setitem__((101, 301), 10) if b.ink else None, (a, time.time()))[1])(frame()[0])
        _, seen, _, r = self.play([BODY], b)
        self.assertIn("The picture there changed", seen[1])
        self.assertNotIn("screen did not change", seen[1])
        self.assertTrue(r["steps_detail"][0]["screen_changed"])


class ToldTest(Case):
    def line(self, **kw):
        a, _ = self.agent(**kw)
        return a, a._canvas_line()

    def test_the_line_of_the_canvas(self):
        for sheet, where in (((180, 60, 280, 280), "the sheet in it is at x 281-719, y 150-850"), (None, None)):
            _, line = self.line(b=Paint(sheet=sheet))
            self.assertIn("the area x 156-844, y 50-1000 of the screen", line)
            self.assertIn("100 across is as long as 160 down", line)
            self.assertEqual("the sheet in it" in line, bool(sheet))
            self.assertIn(where or "", line)

    def test_its_example_can_be_drawn(self):
        for sheet in ((180, 60, 280, 280), (300, 40, 60, 340), None):
            a, line = self.line(b=Paint(sheet=sheet))
            act = json.loads(line.partition("Example: ")[2])
            self.assertRegex(a.execute(act), "^drew .*The picture there changed$", sheet)

    def test_the_forms_of_drag_and_draw(self):
        from spor.brain import schema_for
        from spor.cloud import fits
        s = schema_for(NS(series=True, finds=False))
        for act in (BODY, {"action": "drag", "id": 3, "to_x": 5, "to_y": 5}, {"action": "drag", "x": 5, "y": 5, "to": 3}, {"action": "drag", "id": 3, "to": 4}, {"action": "draw", "strokes": MAN}):
            self.assertEqual(fits({"thought": "", **act}, s), "", act)
        self.assertNotEqual(fits({"thought": "", "action": "draw"}, s), "")

    def test_every_model_hears_of_draw_and_only_those_that_aim_of_places(self):
        from spor.brain import system_for
        for brain, places in ((NS(sees=True, aims=True, series=True), True), (NS(sees=True, aims=False, series=True), False), (NS(sees=False, series=True), False)):
            text = system_for(brain)
            line = next(ln for ln in text.splitlines() if ln.startswith("draw: "))
            self.assertEqual(("over the screenshot" in line, "Only inside a CANVAS" in line), (places, not places))
            self.assertIn("use show", line)
            self.assertIn(f"up to {S.MOST_STROKES}, each", line)
            for hint in ("choose that tool first", "share the same numbers", "r counts from top to bottom"):          # the CANVAS line says it to the others
                self.assertEqual(hint in line, places, hint)
            self.assertIn("places inside the CANVAS (drag, draw)", text)
            self.assertEqual("Only inside a CANVAS, when one is told" in text or "only inside a CANVAS, when one is told" in text, not places)

    def test_ids_taken_for_places_get_the_right_way_told(self):
        b, seen, _, _ = self.play([{"action": "drag", "id": 500, "to": 550}, {"action": "drag", "id": 14, "to": 14}])
        self.assertEqual(b.did, [])
        self.assertIn("Inside the CANVAS give places: a drag with x, y, to_x and to_y, or a whole figure with draw", seen[1])
        self.assertRegex(seen[2], r"NOT dragged: \[\d+\] is the start and the end, .*Inside the CANVAS give places")

    def test_marks_are_no_drawing(self):
        a, _ = self.agent()
        a.on_marks = lambda *k: None
        self.assertIn("NOTHING was drawn in the program", a.execute({"action": "show", "marks": [{"shape": "circle", "x": 500, "y": 500, "r": 50}]}))
        a.teaching = True              # there marks are all that is wanted
        self.assertNotIn("use draw", a.execute({"action": "show", "marks": [{"shape": "circle", "x": 500, "y": 500, "r": 50}]}))


class DrawTest(Case):
    def draw(self, strokes, b=None, **kw):
        a, b = self.agent(b=b, **kw)
        return a.execute({"action": "draw", "strokes": strokes}), b, a

    def test_a_stick_man(self):
        said, b, _ = self.draw(MAN)
        self.assertTrue(said.endswith("The picture there changed"), said)
        self.assertEqual([d[0] for d in b.did], ["down", "up"] * 6)
        self.assertAlmostEqual(b.did[2][1], 320)                                         # the body begins where the head ends
        self.assertAlmostEqual(b.did[2][2], 128)
        self.assertAlmostEqual(max(y for _, y in b.ink[:80]), 128, delta=1)

    def test_wrong_input_presses_nothing_and_shows_the_form(self):
        line = lambda *p: [{"shape": "line", "points": list(p)}]  # noqa: E731
        circle = lambda **k: [{"shape": "circle", "x": 500, "y": 500, "r": 50, **k}]  # noqa: E731
        for bad in (None, [], "line", [5], [{"shape": "star"}], line([500, 500]), line([500, 500], [500]), line([500, 500], [500, 500, 5]), line([500, 500], ["x", 5]), line([500, 500], [True, 500]),
                    line([500, 500], [float("nan"), 500]), line([500, 500], [500, float("inf")]), line(*[[500, 500 + i] for i in range(61)]), [{"shape": "curve", "points": [[500, 500], [510, 510]]}],
                    circle(r=0), circle(r=-5), circle(x=None), [{"shape": "circle", "x": 500, "y": 500}], circle() * 31):
            said, b, _ = self.draw(bad)
            self.assertTrue(said.startswith("error: "), (bad, said))
            self.assertIn(S.FORM, said)
            self.assertEqual(b.did, [])
        self.assertIn("30 are allowed", said)
        self.assertTrue(self.draw([{"shape": "line", "points": [["500", "400"], ["510.5", 420.0]]}])[0].startswith("drew"))

    def test_the_outlines(self):
        a, _ = self.agent()
        pts = [[400, 400], [500, 550], [600, 400]]
        circle, line, curve, loop = a._ways(S.read([MAN[0], {"shape": "line", "points": pts}, {"shape": "curve", "points": pts}, {"shape": "curve", "points": [*pts, [500, 250], [400, 400]]}]))
        self.assertTrue(all(abs(math.dist(p, (320, 104)) - 24) < 1e-6 for p in circle))         # round on the screen, which is wider than high
        self.assertEqual([(round(x, 6), round(y, 6)) for x, y in line], [(256, 160), (320, 220), (384, 160)])
        for way in (curve, loop):
            self.assertTrue(all(any(math.dist(p, q) < 1e-6 for q in way) for p in line))
            turns = [abs(math.remainder(math.atan2(r[1] - q[1], r[0] - q[0]) - math.atan2(q[1] - p[1], q[0] - p[0]), math.tau)) for p, q, r in zip(way, way[1:], way[2:])]
            self.assertLess(max(turns), math.radians(base.SHARP))                     # no corner in it
        self.assertEqual(loop[0], loop[-1])

    def test_refused_before_the_first_press(self):
        said, b, _ = self.draw(MAN[:1] + [{"shape": "line", "points": [[500, 500], [900, 500]]}])
        self.assertRegex(said, r"^NOT drawn: .*stroke 2 \(line, x 500-900, y 500-500\) goes beyond the CANVAS, which is x 156-844, y 50-1000")
        self.assertEqual(b.did, [])

    def test_the_edges_that_were_told_are_inside(self):
        frame = [{"shape": "line", "points": [[156, 50], [844, 50], [844, 1000], [156, 1000], [156, 50]]}]
        self.assertRegex(self.draw(frame)[0], "^drew line")
        a, b = self.agent()
        self.assertRegex(a.execute(drag(156, 50, 844, 1000)), "^dragged")            # the grid rounds: 156 is 0.2 pixels outside

    def test_without_a_canvas_only_a_model_that_aims_may_draw(self):
        page = [el(1, "push button", "Send", app="paint", box=(300, 190, 40, 20)), el(2, "panel", "Page", app="paint", box=(0, 0, 640, 400))]
        said, b, _ = self.draw(MAN, Paint(els=page[1:]))
        self.assertRegex(said, "^NOT drawn: no drawing area is known")
        self.assertEqual(b.did, [])
        self.assertTrue(self.draw(MAN, Paint(els=page[1:]), aims=True)[0].startswith("drew"))
        said, b, _ = self.draw([{"shape": "line", "points": [[500, 500], [500, 700]]}], Paint(els=page), aims=True)
        self.assertIn("would start on push button 'Send'", said)
        self.assertEqual(b.did, [])
        self.assertTrue(self.draw([{"shape": "line", "points": [[500, 700], [500, 500]]}], Paint(els=page), aims=True)[0].startswith("drew"))       # it may end there

    def test_a_place_that_changed_meanwhile_is_refused(self):
        a, b = self.agent(aims=True)
        with mock.patch.object(S.aim, "take", return_value="now") as take, mock.patch.object(S.aim, "compare", side_effect=lambda was, now, x, y, screen: NS(say="moved" if y > 200 else "same", why="it moved")):
            a._still = "was"
            said = a.execute({"action": "draw", "strokes": MAN})
            self.assertRegex(said, "^NOT drawn: the place where stroke 5 starts changed while you were deciding: it moved")
            self.assertEqual((b.did, take.call_count), ([], 1))

    def test_spors_panel_moves_out_of_the_way(self):
        a, b = self.agent()
        b.ov, moved = [(310, 120, 40, 40)], []
        a.on_dodge = lambda y: (moved.append(y), b.ov.clear())
        self.assertTrue(a.execute({"action": "draw", "strokes": MAN}).startswith("drew"))
        self.assertEqual(len(moved), 1)
        b.ov, b.did[:], a.on_dodge = [(310, 120, 40, 40)], [], lambda y: None
        self.assertIn("NOT drawn: Spor's own panel", a.execute({"action": "draw", "strokes": MAN}))
        self.assertEqual(b.did, [])

    def test_too_much_is_refused_before_any_outline(self):
        zigzag = [[200, 100 + 13 * i] if i % 2 else [800, 100 + 13 * i] for i in range(60)]
        curve = lambda p: {"shape": "curve", "points": p}  # noqa: E731
        for strokes, says in (([{"shape": "circle", "x": 500, "y": 500, "r": 9999}], "NOT drawn: .* goes beyond the CANVAS"), ([curve([[500, 500], [9000, 500], [500, 600]])], "NOT drawn: .* goes beyond the CANVAS"),
                              ([curve(zigzag)] * 30, r"NOT drawn: all of this takes about \d+ s, and one draw may take 20 s")):
            a, b = self.agent()
            with mock.patch.multiple(base, EVERY=0.016, REST=0.03), mock.patch.object(S, "outline", side_effect=AssertionError("calculated")):
                self.assertRegex(a.execute({"action": "draw", "strokes": strokes}), says)
                self.assertIsNone(a._places_of({"action": "draw", "strokes": strokes}))
            self.assertEqual(b.did, [])

    def test_a_number_that_is_no_place_is_told_in_a_few_words(self):
        for bad in (10 ** 400, 1e308, 1e7, "9" * 10 ** 6, "\u00b2", [[5] * 10 ** 5]):
            said, b, _ = self.draw([{"shape": "circle", "x": 500, "y": 500, "r": bad}])
            self.assertRegex(said, "^error: stroke 1: .* is no number that names a place")
            self.assertLess(len(said), 400)

    def test_ink_is_looked_for_along_the_whole_stroke(self):
        """A model that aims may draw anywhere, so what counts is the picture around the stroke, not a program's canvas."""
        page = [el(2, "panel", "Page", app="paint", box=(0, 0, 640, 400))]
        for begins, spot, ink in ((400, None, True), (999, (300, 200), True), (999, (20, 390), False)):
            b = Paint(els=page)
            put, b.wet = b.put, False

            def wet(x, y, b=b, put=put, begins=begins):
                b.wet = x > begins
                put(x, y)
            b.put, b.after = wet, lambda b=b, spot=spot: spot and b.ink.append(spot)
            said, _, _ = self.draw([{"shape": "line", "points": [[200, 500], [900, 500]]}], b, aims=True)
            self.assertEqual(said.endswith(S.INK), ink, (begins, spot, said))

    def test_never_in_a_file_manager(self):
        a, b = self.agent()
        for e in a._elements.values():
            e.app = "dolphin"
        self.assertRegex(a.execute({"action": "draw", "strokes": MAN}), "^NOT drawn: a file manager")
        self.assertEqual(b.did, [])

    def test_what_lifts_the_pen(self):
        causes = {"the user stopped it": lambda a, b: a.stop_event.set(), "the user said something": lambda a, b: a.extra_user_text.append("no"), "paused it": lambda a, b: a.pause_event.set(),
                  "another window came to the front": lambda a, b: setattr(b, "front", "w2"), "the user took the mouse": lambda a, b: setattr(b, "user_moved_since", lambda t0: True)}
        for words, cause in causes.items():
            for after, begins in ((3, "stopped after 3 of 6 strokes: "), (0, "NOT drawn: ")):
                a, b = self.agent()
                put = b.put

                def moves(x, y, a=a, b=b, put=put, after=after, cause=cause):
                    put(x, y)
                    if b.pen and sum(d[0] == "up" for d in b.did) == after and len(b.ink) and math.dist(b.at, b.did[-1][1:]) > 12:
                        cause(a, b)
                b.put = moves
                said = a.execute({"action": "draw", "strokes": MAN})
                self.assertTrue(said.startswith(begins) and words in said, said)
                self.assertRegex(said, rf"Stroke {after + 1} is cut off after about \d+ %")
                self.assertEqual((b.pen, len(b.did), a._cut_off, a._hand_told), (False, 2 * after + 2, True, "mouse" in words))

    def test_a_drawing_cut_short_ends_the_series_and_is_no_loop(self):
        b, hand = Paint(), []
        b.after = lambda: hand.append(1)
        b.user_moved_since = lambda t0: bool(hand and hand.pop())
        man = {"action": "draw", "strokes": MAN}
        b, seen, why, r = self.play([{**man, "more": [ARM]}, man, man], b)
        self.assertEqual((why, b.dragged()), (["the drawing was cut short"], []))
        self.assertIn("stopped after 1 of 6 strokes: the user took the mouse", seen[1])
        self.assertNotIn("the user took the mouse for a while", seen[1])           # said once
        with mock.patch.object(Agent, "_interrupted", return_value="another window came to the front"):
            _, _, _, r = self.play([man] * 3)
        self.assertEqual([s["outcome"] for s in r["steps_detail"][:3]], ["NOT drawn: another window came to the front"] * 3)

    def test_two_strokes_from_one_place_are_no_double_click(self):
        a, b = self.agent()
        times, button = [], b.button
        b.button = lambda *k, **kw: (times.append(time.monotonic()), button(*k, **kw))[1]
        with mock.patch.object(S, "AGAIN", 0.3):
            a.execute({"action": "draw", "strokes": [MAN[2], MAN[3]]})
        self.assertGreater(times[2] - times[0], 0.28)

    def test_an_error_on_the_way_is_told_with_what_is_drawn(self):
        a, b = self.agent()
        put = b.put

        def breaks(x, y):
            if len([d for d in b.did if d[0] == "up"]) == 2 and b.pen:
                raise OSError("the portal is gone")
            put(x, y)
        b.put = breaks
        self.assertRegex(a.execute({"action": "draw", "strokes": MAN}), "^stopped after 2 of 6 strokes: the mouse could not be moved: the portal is gone. A piece of stroke 3 may be on the sheet")
        self.assertFalse(b.pen)

    def test_a_first_stroke_that_broke_may_have_left_ink(self):
        a, b = self.agent()
        put = b.put

        def breaks(x, y):
            if len(b.ink) > 40:
                raise OSError("the portal is gone")
            put(x, y)
        b.put = breaks
        self.assertEqual(a.execute({"action": "draw", "strokes": MAN}), "NOT drawn: the mouse could not be moved: the portal is gone. A piece of stroke 1 may be on the sheet. The picture there changed")

    def test_what_is_drawn_is_told_even_if_nobody_can_look_at_it(self):
        for act, says in (({"action": "draw", "strokes": MAN}, "drew circle"), (BODY, "dragged")):
            b = Paint()
            frame, broken = b.frame, []
            b.after = lambda broken=broken: broken.append(1)

            def no_frame(frame=frame, broken=broken, act=act):
                if len(broken) == (6 if act["action"] == "draw" else 1):
                    broken.append(1)
                    raise RuntimeError("no picture of the screen")
                return frame()
            b.frame = no_frame
            b, seen, why, r = self.play([{**act, "more": [ARM]}], b)
            said = r["steps_detail"][0]["outcome"]
            self.assertTrue(said.startswith(says) and said.endswith(S.UNSEEN), said)
            self.assertEqual((why, len([d for d in b.dragged() if d[1] == 160])), (["nobody saw what the stroke did"], 0))


class KnownEverywhereTest(Case):
    """Where a drag is known by its name, a drawing has to be known as well."""
    ACT = {"action": "draw", "strokes": MAN}

    def test_in_a_web_page_there_is_one_question(self):
        asked = []
        browser = [Element(**{**e.__dict__, "app": "firefox"}) for e in TOOLS]
        for act in (self.ACT, {**self.ACT, "id": 9}):                # nor does an id take the question away
            self.play([act], Paint(els=browser), confirm=lambda d, act: asked.append((d.category, d.reason[:20])))
        self.assertEqual(asked, [("blind-click", "draws with the mouse")] * 2)

    def test_the_gate_does_not_lose_a_command_that_was_begun(self):
        from spor.safety import Gate, Ledger
        g = Gate(Ledger("x"), "/home/u")
        g.typed_command = "rm -rf "
        g.decide(self.ACT, app="konsole")
        self.assertEqual(g.typed_more, "moved")

    def test_a_dry_run_shows_where(self):
        aimed = []
        a, b = self.agent()
        a.on_aim = lambda box, words: aimed.append((box, words))
        a._dry_step(1, self.ACT, None, NS(kind="allow", reason=""))
        self.assertEqual((aimed, b.did), ([([275, 80, 89, 200], "Dry run · Draw · here")], []))
        self.assertEqual(a.planned[0]["would"], "draw 1 circle, 5 lines")
        from spor.dryrun import DryRunBackend
        held = DryRunBackend(b)
        self.assertEqual((held.stroke([(1, 1), (2, 2)]), b.did, held.held[0]["call"]), (1.0, [], "stroke"))

    def test_a_lesson_neither_draws_nor_waits(self):
        a, b = self.agent(mode="guide")
        t0 = time.time()
        self.assertIn("NOT drawn", a._teach_step(self.ACT, None, 1))
        self.assertEqual((b.did, time.time() - t0 < 1), ([], True))

    def test_the_words_for_the_user(self):
        from spor.overlay import human, question_parts
        from spor.session import spoken
        a, _ = self.agent()
        self.assertEqual(spoken(self.ACT, a), "draw this")
        self.assertEqual((human("draw 1 circle, 5 lines"), question_parts("draw 1 circle, 5 lines")[0]), ("Drawing 1 circle, 5 lines", "Draw 1 circle, 5 lines?"))
        self.assertEqual(human("drag (5,5) to (9,9)"), "Dragging (5,5) to (9,9)")

    def test_the_live_model_may_ask_for_it(self):
        from spor.brain import schema_for
        from spor.live import act_schema
        self.assertEqual(act_schema(schema_for(NS(series=False, finds=False)))[0]["properties"]["strokes"]["type"], "array")

    def test_trust_my_words_covers_it_like_a_click(self):
        from spor.safety import CONFIRM, Decision
        s = idle_session(trust=True)
        s.agent = NS(ledger=NS(text="draw a stick man on the page"), _elements={})
        for s.trust in (True, False):
            self.assertIs(s.trusted(Decision(CONFIRM, "draws in a page", "blind-click", not_asked=True), self.ACT), s.trust)

    def test_never_into_a_window_that_came_in_front_or_is_private_or_unreadable(self):
        for says, change in (("a different window came to the front", lambda a, b: setattr(b, "front", "w2")),
                             ("the window in front is private", lambda a, b: setattr(a, "_front_hidden", lambda: True)),
                             ("NOT done. ", lambda a, b: setattr(a, "_blind", lambda: True))):
            a, b = self.agent()
            change(a, b)
            self.assertIn(says, a.execute(self.ACT))
            self.assertEqual(b.did, [])


class OddNumbersTest(Case):
    """Whatever a model writes where a number belongs: one step fails, in a few words, and the task goes on."""
    ODD = ("\u00b2", 10 ** 400, "9" * 10 ** 6, 1e308, float("nan"), [[1]], {"a": 1}, True)

    def test_the_task_goes_on(self):
        acts = [{**BODY, k: 10 ** 400} for k in ("x", "to_y")] + [{"action": "drag", "id": 9, "to": v} for v in self.ODD] + \
            [{"action": "draw", "strokes": [{"shape": "circle", "x": 500, "y": 260, "r": 10 ** 400}]}]
        for act in acts:
            for script in ([act], [{**BODY, "more": [act]}]):
                b, seen, _, r = self.play([*script, {"action": "done", "summary": "x"}])
                said = str(act)[:80]
                self.assertRegex(r["status"], "^done", said)
                if script == [act]:
                    self.assertIn("error: drag needs id and to" if act["action"] == "drag" else "is no number that names a place", r["steps_detail"][0]["outcome"])
                self.assertEqual(len(b.did), len(script[0].get("more", ())), said)
                self.assertLess(max(map(len, seen)), len(seen[0]) + 1500, said)

    def test_what_is_too_small_to_see_ends_no_task(self):
        for tiny in ({"shape": "circle", "x": 500, "y": 260, "r": 5e-324}, {"shape": "curve", "points": [[500, 500], [400, 400], [400, 400 + 1e-13]]},
                     {"shape": "curve", "points": [[500, 500], [0, 0], [1e-300, 0]]}):
            for aims in (False, True):
                b, _, _, r = self.play([{**BODY, "more": [{"action": "draw", "strokes": [tiny]}]}, {"action": "done", "summary": "x"}], aims=aims)
                self.assertRegex(r["status"], "^done", tiny)

    def test_a_dry_run_goes_on(self):
        for v in self.ODD:
            a, _ = self.agent()
            for act in ({**BODY, "x": v}, {**BODY, "to_y": v}, {"action": "drag", "id": 9, "to": v}, {"action": "draw", "strokes": [{"shape": "circle", "x": v, "y": 5, "r": 5}]}):
                a._dry_step(1, act, None, NS(kind="allow", reason=""))
                self.assertLess(len(a.planned[-1]["would"]), 200)


class ElsewhereTest(Case):
    """Drags outside a canvas have nothing to do with drawing."""
    ITEMS = [el(1, "list item", "Report", app="kanban", box=(20, 100, 120, 20)), el(2, "list area", "Done", app="kanban", box=(400, 20, 200, 360)), el(3, "push button", "Sort", app="kanban", box=(20, 260, 60, 18))]

    def moved(self, act, after):
        b = Paint(els=list(self.ITEMS))
        b.wet, b.after = False, lambda: after(b)
        b, _, why, r = self.play([{**act, "more": [{"action": "click", "id": 3}]}, {"action": "done", "summary": "x"}], b, aims=True)
        return r["steps_detail"][0]["outcome"], [d[0] for d in b.did], why

    def test_what_has_a_name_is_looked_for_in_the_lists(self):
        copy = lambda b: b.els.append(el(9, "list item", "Report", app="kanban", box=(402, 24, 188, 16)))  # noqa: E731
        for after, says in ((copy, "dragged 'Report' to 'Done'"), (lambda b: None, "dragged 'Report' to 'Done', but NOTHING MOVED: everything listed is where it was.")):
            self.assertEqual(self.moved({"action": "drag", "id": 1, "to": 2}, after), (says, ["drag", "click"], []))

    def test_places_are_looked_at_in_the_picture_without_words_about_a_pen(self):
        a, _ = self.agent(b=Paint(els=list(self.ITEMS)), aims=True)
        a.b.wet = False
        self.assertEqual(a.execute(drag(300, 500, 500, 700)), "dragged, but NOTHING CHANGED in the picture there")


class PenTest(unittest.TestCase):
    """The way from one point to the next, and the button that must never stay down."""
    def test_the_steps(self):
        way = base.way_along([(0, 0), (100, 0), (100, 0), (100, 100), (103, 200)])
        self.assertEqual((way[0], way[-1][:2]), ((0, 0, base.REST), (103, 200)))
        self.assertLessEqual(max(math.dist(p[:2], q[:2]) for p, q in zip(way, way[1:])), base.STEP + 1e-9)
        self.assertEqual({p[:2]: p[2] for p in way if p[:2] in ((100, 0), (100, 100))}, {(100, 0): base.REST, (100, 100): base.EVERY})      # a rest on a corner, not on a bend

    def broken(self, cls, **more):
        """This backend without a desktop: what is pressed is written down, and the mouse breaks while the button is held."""
        b, did = cls.__new__(cls), []

        def move(*a, **k):
            if ("left", True) in did:
                raise OSError("gone")
        b.move = b.put = move
        b.button = lambda which="left", down=True: did.append((which, down))
        for k, v in more.items():
            setattr(b, k, v(did))
        return b, did

    def test_every_backend_lets_go_when_the_way_breaks(self):
        from spor.backends.wayland import WaylandDesktop
        from spor.backends.x11desktop import X11Desktop
        ctrl = {WaylandDesktop: {"keycode": lambda did: lambda code, down: did.append(("ctrl", down))},
                X11Desktop: {"_code": lambda did: lambda name: (37, 0), "_press": lambda did: lambda code, down: did.append(("ctrl", down))}}
        for cls, more in ctrl.items():
            for go in (lambda b: b.drag(1, 1, 9, 9, add=True), lambda b: b.stroke([(1, 1), (9, 9)])):
                b, did = self.broken(cls, **more)
                self.assertRaises(OSError, go, b)
                self.assertEqual({k: v for k, v in did}["left"], False, cls)
                self.assertFalse({k: v for k, v in did}.get("ctrl"), cls)

    def test_the_sandbox_lets_go_too(self):
        from spor.backends.x11 import X11Sandbox
        for go in (lambda b: b.drag(1, 1, 9, 9, add=True), lambda b: b.stroke([(1, 1), (9, 9)])):
            b, calls = X11Sandbox.__new__(X11Sandbox), []

            def xdo(*args):
                calls.append(args)  # noqa: B023
                if "sleep" in args or "mousedown" in args and "keydown" in args:
                    raise OSError("gone")
            b._xdo = xdo
            self.assertRaises(OSError, go, b)
            self.assertIn("mouseup", calls[-1])
            self.assertEqual("keydown" in calls[0], "keyup" in calls[-1])

    def test_the_sandbox_can_be_stopped_between_pieces(self):
        from spor.backends.x11 import X11Sandbox
        b, calls = X11Sandbox.__new__(X11Sandbox), []
        b._xdo = lambda *args: calls.append(args)
        part = b.stroke([(0, 0), (640, 0)], lambda: len(calls) >= 5)
        self.assertTrue(0 < part < 1 and calls[-1] == ("mouseup", 1), (part, calls))
        self.assertLessEqual(max(sum(v for k, v in zip(c, c[1:]) if k == "sleep") for c in calls), 0.2)


class HandTest(unittest.TestCase):
    """Spor's own pointer during a long drawing, and the user's."""
    def desk(self, cls, seconds, late=0.02, off=None):
        """A drawing of so many seconds that just ended; the desktop reported each move a little later. off(t): what the hand adds to it."""
        b, t1 = cls.__new__(cls), time.time()
        b._our_moves, b._cursor_events, n = [], [], int(seconds / 0.016)
        for i in range(n):
            t = t1 - seconds + i * 0.016
            x, y = 400 + 200 * math.cos(i / 9), 400 + 200 * math.sin(i / 9)
            b._our_moves.append((t, x, y))
            if i % 2 == 0:
                b._cursor_events.append((t + late, x + (off(i) if off else 0), y))
                base.forget_old(b._cursor_events, b._our_moves)
        b.typing = b.inputs = None
        return b, t1 - seconds

    def test_only_the_hand_is_the_hand(self):
        from spor.backends.wayland import WaylandDesktop
        from spor.backends.x11desktop import X11Desktop
        for cls in (WaylandDesktop, X11Desktop):
            for seconds in (2, 20):
                b, t0 = self.desk(cls, seconds)
                self.assertFalse(b.user_moved_since(t0), (cls, seconds))
                b, t0 = self.desk(cls, seconds, off=lambda i: 40 if i > 100 else 0)
                self.assertTrue(b.user_moved_since(t0), (cls, seconds))
            self.assertLess(len(b._our_moves), 500)

    def test_a_typed_text_is_not_mistaken_for_it(self):
        from spor.backends.wayland import WaylandDesktop
        b, t0 = self.desk(WaylandDesktop, 20)
        self.assertEqual(b._foreign_cursor(t0, time.time()), 0)


if __name__ == "__main__":
    unittest.main()
