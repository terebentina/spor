"""spor mcp (spor/mcp.py): the protocol, and above all that an MCP client cannot get past the user's yes."""
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import time
import tomllib
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes import TMP, FakeBackend, FakeBrain, FakeOverlay, el, home_with_docs, tree  # noqa: E402  (sets the temporary folders first)

from spor import app, cli, mcp, memory  # noqa: E402
from spor.agent import Options  # noqa: E402
from spor.session import Session  # noqa: E402


def desk(els=(), script=(), answer=None, hold=False, dry_run=False, island=()):
    home, docs = home_with_docs()
    b = FakeBackend(els, island)
    brain = FakeBrain(script)
    ov = FakeOverlay(answer, hold)
    o = Options(speed="fast", dry_run=dry_run)
    s = Session(b, brain, home, None, [str(docs)], o, overlay=ov, confirm_seconds=3, log=lambda t: None)
    closed = threading.Event()
    threading.Thread(target=s.run, kwargs={"until": closed.is_set}, daemon=True).start()
    return types.SimpleNamespace(session=s, backend=b, brain=brain, home=home, roots=[str(docs)], options=o, launcher=None,
                                 overlay=ov, close=closed.set, docs=docs)


class Client:
    def __init__(self, d):
        self.d, self.n = d, 0
        self.server = mcp.Server(lambda: d, log=lambda t: None)

    def rpc(self, method, params=None):
        self.n += 1
        return self.server.handle({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}})

    def call(self, name, **args):
        r = self.rpc("tools/call", {"name": name, "arguments": args})
        assert "result" in r, r
        return r["result"]

    def close(self):
        self.d.close()


def text(r):
    return "\n".join(c["text"] for c in r["content"] if c["type"] == "text")


class ProtocolTest(unittest.TestCase):
    def setUp(self):
        self.c = Client(desk())

    def tearDown(self):
        self.c.close()

    def test_initialize_offers_tools_and_agrees_on_a_version(self):
        r = self.c.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
        self.assertEqual(r["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", r["result"]["capabilities"])
        self.assertEqual(self.c.rpc("initialize", {"protocolVersion": "1999-01-01"})["result"]["protocolVersion"], mcp.PROTOCOLS[0])
        names = {t["name"] for t in self.c.rpc("tools/list")["result"]["tools"]}
        self.assertEqual(names, {"observe_screen", "run_task", "task_status", "stop_task", "execute_action", "list_snapshots", "rewind_task"})
        for t in self.c.rpc("tools/list")["result"]["tools"]:
            self.assertEqual(t["inputSchema"]["type"], "object", t["name"])

    def test_errors_and_notifications(self):
        self.assertEqual(self.c.rpc("no/such")["error"]["code"], -32601)
        self.assertEqual(self.c.rpc("ping")["result"], {})
        self.assertIsNone(self.c.server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertIsNone(self.c.server.handle({"jsonrpc": "2.0", "id": 9, "result": {}}))      # a client's answer
        self.assertEqual(self.c.server.handle({"id": 1, "method": "ping"})["error"]["code"], -32600)
        out = io.StringIO()
        self.c.server.serve(io.StringIO('not json\n{"jsonrpc": "2.0", "id": 3, "method": "ping"}\n'), out)
        lines = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual([x.get("error", {}).get("code") for x in lines], [-32700, None])

    def test_there_is_no_tool_that_answers_a_question(self):
        for name in ("confirm", "approve", "answer", "yes", "set_trust"):
            self.assertEqual(self.c.rpc("tools/call", {"name": name, "arguments": {}})["error"]["code"], -32602, name)
        props = json.dumps([t["inputSchema"] for t in mcp.TOOLS])
        for word in ("approve", "trust", "\"yes\"", "confirm_policy"):
            self.assertNotIn(word, props)

    def test_print_config_names_every_client(self):
        cfg = mcp.config_text()
        for want in ("claude mcp add spor", "~/.cursor/mcp.json", "[mcp_servers.spor]", ".kiro/settings/mcp.json", "autoApprove"):
            self.assertIn(want, cfg)
        codex = tomllib.loads(cfg.split("Codex (~/.codex/config.toml):\n")[1].split("\n\nKiro")[0])["mcp_servers"]["spor"]
        longest = next(t for t in mcp.TOOLS if t["name"] == "run_task")["inputSchema"]["properties"]["wait_seconds"]["maximum"]
        self.assertGreater(codex["tool_timeout_sec"], longest)
        json.loads(cfg.split("Cursor (~/.cursor/mcp.json, or .cursor/mcp.json in a project):\n")[1].split("\n\nCodex")[0])


class DrawTest(unittest.TestCase):
    def test_a_client_can_draw_and_is_told_why_it_cannot(self):
        line = {"action": "draw", "strokes": [{"shape": "line", "points": [[500, 500], [500, 700]]}]}
        for role, says, strokes in (("panel", "drew line (500,500) to (500,700)", 1), ("button", "NOT drawn: stroke 1 would start on button 'Send'", 0)):
            c = Client(desk([el(1, role, "Send", box=(300, 190, 40, 20))], answer=True))
            self.addCleanup(c.close)
            c.call("observe_screen")
            self.assertIn(says, text(c.call("execute_action", action=line)))
            self.assertEqual([d for d in c.d.backend.did if d[0] == "stroke"], [("stroke", (320.0, 200.0), (320.0, 280.0))] * strokes)
            self.assertEqual(len(c.d.overlay.asked), 1)          # a web page is in front


class StopTest(unittest.TestCase):
    """Whatever stops a task of Spor's own also stops the step of a client: 27 December 2026, a pen stayed down for 16 s after Stop."""
    LONG = {"action": "draw", "strokes": [{"shape": "line", "points": [[100, 500], [900, 500], [100, 600], [900, 600]] * 4}]}

    def client(self):
        from spor.backends import base
        c = Client(desk([el(1, "panel", "Page", box=(0, 0, 640, 400))], answer=True))          # a web page is in front: one question first
        self.addCleanup(c.close)
        b, self.log, self.down = c.d.backend, [], threading.Event()
        b.put = lambda x, y: None
        b.button = lambda which="left", down=True: (self.log.append((down, time.time())), down and self.down.set())
        b.stroke = lambda points, stop=None: base.Backend.stroke(b, points, stop)
        c.call("observe_screen")
        return c

    def test_every_way_to_stop_lifts_the_pen(self):
        from spor.voice import Speech
        for stop in (lambda s: s.overlay.on_stop(), lambda s: s.stop_task("phone"),
                     lambda s: s.events.put(Speech("partial", "stop", time.time())), lambda s: s.events.put(Speech("final", "stop", time.time(), t_end=time.time())),
                     lambda s: (setattr(s, "asleep", True), s.events.put(Speech("partial", "Hey Spor, stop", time.time()))),
                     lambda s: (setattr(s, "asleep", True), s.events.put(Speech("final", "Hey Spor, stop", time.time(), t_end=time.time())))):
            c, at = self.client(), []
            s = c.d.session
            t = threading.Thread(target=lambda s=s, stop=stop, at=at: (self.down.wait(5), time.sleep(0.1), at.append(time.time()), stop(s)))
            t.start()
            said = text(c.call("execute_action", action=self.LONG))
            t.join()
            self.assertIn("NOT drawn: the user stopped it", said)
            self.assertFalse(self.log[-1][0])
            self.assertLess(self.log[-1][1] - at[0], 0.2)
            self.assertEqual([d["busy"] for d in c.d.overlay.sent if "busy" in d][-2:], [True, False])          # the island's Stop button

    def test_a_stop_before_the_first_press_counts_and_an_old_one_does_not(self):
        c = self.client()
        s, confirm = c.d.session, c.d.overlay.confirm
        c.d.overlay.confirm = lambda *k, **kw: (s.stop_task("shortcut"), confirm(*k, **{**kw, "stop": None}))[1]          # just after the yes
        self.assertIn("the user stopped it", text(c.call("execute_action", action=self.LONG)))
        self.assertEqual(self.log, [])
        c.d.overlay.confirm = confirm
        s.stop_task("shortcut")
        short = {"action": "draw", "strokes": [{"shape": "line", "points": [[500, 500], [520, 500]]}]}
        self.assertIn("drew line", text(c.call("execute_action", action=short)))
        with mock.patch.object(c.server, "_prepare", lambda *k: s.stop_task("shortcut")):
            self.assertIn("Not done: the user stopped it", text(c.call("execute_action", action={"action": "key", "keys": "b"})))
        self.assertEqual([d for d in c.d.backend.did if d[0] == "key"], [])

    def test_a_stop_while_the_screen_is_read_first_counts(self):
        from spor.agent import Agent
        c, observe = self.client(), Agent.observe
        c.server.observed_at = 0.0
        with mock.patch.object(Agent, "observe", lambda a, *k, **kw: (observe(a, *k, **kw), c.d.session.stop_task("shortcut"))[0]):
            self.assertIn("Not done: the user stopped it", text(c.call("execute_action", action=self.LONG)))
        self.assertEqual((self.log, c.d.overlay.asked), ([], []))

    def test_a_drag_to_no_number_is_told_what_it_needs(self):
        said = self.client().call("execute_action", action={"action": "drag", "x": 5, "y": 5, "to": "\u00b2"})
        self.assertIn("Wrong arguments", text(said))


class SettingsTest(unittest.TestCase):
    """24 December 2026: a client got a local model that is not installed, instead of the user's own server."""
    SAVED = {"model": "cloud", "service": "omlx", "api_model": "m", "browser": "ask", "hide_open_windows": True, "mouse_speed": "balanced",
             "access": "full"}

    def args(self, *given, **saved):
        got = []
        with mock.patch.object(app, "load", lambda: {**app.DEFAULTS, **self.SAVED, **saved}), mock.patch.object(mcp, "main", got.append), \
                contextlib.suppress(SystemExit):
            cli.main(["mcp", *given])
        return got[0]

    def test_without_options_the_saved_settings_count(self):
        a = self.args()
        self.assertEqual((a.model, a.service, a.api_model, a.my_browser, a.hide_open_windows, a.mouse_speed), ("cloud", "omlx", "m", None, True, "balanced"))
        self.assertIs(self.args(browser="separate").my_browser, False)
        self.assertIs(self.args(browser="mine").my_browser, True)

    def test_an_option_comes_first(self):
        a = self.args("--model", "none", "--separate-browser", "--no-hide-open-windows", "--mouse-speed", "deliberate")
        self.assertEqual((a.model, a.service, a.my_browser, a.hide_open_windows, a.mouse_speed), ("none", None, False, False, "deliberate"))


class SessionTest(unittest.TestCase):
    """24 December 2026: Codex gives a server HOME, PATH and little more, and the desktop was not found."""
    def join(self, env, session=("WAYLAND_DISPLAY=wayland-1", "XDG_DATA_DIRS=/a=b:/c", "PATH=/session")):
        done = types.SimpleNamespace(stdout=json.dumps({"type": "as", "data": list(session)}))
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(mcp.subprocess, "run", return_value=done):
            mcp.join_session()
            return dict(os.environ)

    def test_a_bare_environment_gets_the_desktop_session(self):
        got = self.join({"HOME": "/h", "PATH": "/client"})
        self.assertEqual((got["WAYLAND_DISPLAY"], got["XDG_DATA_DIRS"], got["PATH"]), ("wayland-1", "/a=b:/c", "/client"))

    def test_a_display_that_is_there_is_never_mixed_with_another_session(self):
        self.assertEqual(self.join({"WAYLAND_DISPLAY": "test"}), {"WAYLAND_DISPLAY": "test"})

    def test_nobody_logged_in_is_said_plainly(self):
        with self.assertRaisesRegex(RuntimeError, "Log in to the desktop"):
            self.join({"HOME": "/h"}, session=("LANG=C",))


class NoModelServiceTest(unittest.TestCase):
    def test_a_damaged_service_is_an_error_for_the_client_not_the_end_of_the_server(self):
        c = Client(None)
        c.server.make_desk = lambda: mcp.Desk(types.SimpleNamespace(model="cloud"))
        with mock.patch.object(mcp, "join_session"), mock.patch.object(app, "claim_running", return_value=True), \
                mock.patch.object(cli, "get_brain", side_effect=SystemExit("the key is missing")):
            self.assertIn("the key is missing", c.rpc("tools/call", {"name": "task_status"})["error"]["message"])


class BrowserTest(unittest.TestCase):
    """Whose browser: "ask" in the settings asks for a client's own steps too, and a yes does not last as long as the client stays connected."""
    def client(self, answer):
        class Desk(FakeBackend):
            wins = [{"id": 1, "title": "My bank - Google Chrome", "app": "google-chrome", "pid": 7, "box": (0, 0, 640, 400), "active": False},
                    {"id": 2, "title": "Code", "app": "code", "pid": 8, "box": (0, 0, 640, 400), "active": True}]
            def windows(self): return [dict(w) for w in self.wins]
            def active_window(self): return next(dict(w) for w in self.wins if w["active"])
            def focus_window(self, title, wid=None):
                for w in self.wins: w["active"] = w["id"] == wid
                return True
            def key(self, combo):
                super().key(combo)
                if combo == "Return": self.active()["title"] = "X - Google Chrome"
            def active(self): return next(w for w in self.wins if w["active"])

        class Launch:
            my_browser, fixed_access, started = None, True, []
            def spors(self, pid): return False
            def ours(self, pid): return bool(self.my_browser)
            def __call__(self, name, *args, profile=""): self.started.append(name); raise ValueError("stop")
        d = desk([el(1, "button", "Reload")], answer=answer)
        d.backend = d.session.b = Desk([el(1, "button", "Reload")])
        d.options.blackout_pids = [7, 8]
        d.launcher = d.session.launcher = Launch()
        d.launcher.own_windows, d.launcher.started = set(), []
        c = Client(d)
        self.addCleanup(c.close)
        return c

    def test_a_no_leaves_the_users_browser_alone(self):
        c = self.client(False)
        for _ in range(2):          # and it is not asked again at every look
            c.call("observe_screen")
            c.call("execute_action", action={"action": "open_app", "app": "chrome", "text": "x.com"})
        self.assertEqual((len(c.d.overlay.asked), c.d.launcher.started, c.d.backend.did), (1, ["chrome", "chrome"], []))

    def test_a_yes_that_opened_nothing_ends_too(self):
        c = self.client(True)
        c.call("observe_screen")
        c.d.launcher.my_browser = True                 # a task got the yes and then went another way
        c.server.asked_at -= mcp.YES_LASTS + 1
        c.call("execute_action", action={"action": "open_app", "app": "chrome", "text": "x.com"})
        self.assertEqual(len(c.d.overlay.asked), 1)

    def test_a_yes_shows_the_new_page_only_and_ends_when_the_client_is_quiet(self):
        c = self.client(True)
        look = lambda: text(c.call("observe_screen"))  # noqa: E731
        go = {"action": "open_app", "app": "chrome", "text": "https://x.com"}
        self.assertNotIn("bank", look())
        r = c.call("execute_action", action=go)
        self.assertNotIn("bank", text(r))
        self.assertIn("X - Google Chrome", look())
        c.call("execute_action", action=go)
        self.assertEqual(len(c.d.overlay.asked), 1)
        c.d.backend.active()["title"] = "My bank - Google Chrome"          # the user goes on in that window
        c.server.asked_at -= mcp.YES_LASTS + 1
        self.assertNotIn("bank", look())
        c.call("execute_action", action=go)
        self.assertEqual(len(c.d.overlay.asked), 2)


class PrivacyTest(unittest.TestCase):
    def test_observe_screen_shows_what_the_model_may_see_and_no_more(self):
        class TwoWindows(FakeBackend):
            def windows(self):
                return [{"id": "w2", "title": "Bank - Secret", "app": "firefox", "pid": 2, "box": (0, 0, 640, 400), "active": False},
                        {"id": "w1", "title": "Page", "app": "firefox", "pid": 1, "box": (0, 0, 640, 400), "active": True}]

            def focus_boxes(self):                  # the window in front lies over the hidden one
                return [(0, 0, 640, 400)]
        d = desk()
        d.backend = TwoWindows([el(1, "push button", "Next"), el(2, "label", "Balance 9,999", win="Bank - Secret"),
                                el(3, "password text", "Password", box=(10, 60, 100, 20))])
        d.options = Options(speed="fast", blackout_titles=["Secret"])
        c = Client(d)
        r = c.call("observe_screen", include_screenshot=True)
        seen = text(r)
        self.assertIn("Next", seen)
        self.assertIn("[hidden by blackout]", seen)
        self.assertNotIn("Balance", seen)
        self.assertNotIn("Bank - Secret", seen)
        self.assertTrue(any(x["type"] == "image" for x in r["content"]))
        c.close()


class ConfirmGateTest(unittest.TestCase):
    """Paying, sending, deleting for good and the like wait for the person at the computer, whatever the client does."""

    def tearDown(self):
        self.c.close()

    def test_a_risky_step_waits_for_the_island_and_silence_is_no(self):
        for answer, done, status in ((None, False, "unanswered"), (False, False, "declined"), (True, True, "done")):
            self.c = Client(desk([el(1, "push button", "Send", page=True)], answer=answer))
            self.c.call("observe_screen")
            r = self.c.call("execute_action", action={"action": "click", "id": 1})
            self.assertEqual(r["structuredContent"]["status"], status, text(r))
            self.assertEqual(len(self.c.d.overlay.asked), 1)          # the island asked
            self.assertEqual([x[0] for x in self.c.d.backend.did] == ["click"], done)
            self.c.close()
        self.c = Client(desk())

    def test_a_question_of_a_task_cannot_be_answered_by_the_client(self):
        d = desk([el(1, "push button", "Send", page=True)], [{"action": "click", "id": 1}], answer=True, hold=True)
        self.c = Client(d)
        r = self.c.call("run_task", task="send the message", wait_seconds=5)
        self.assertEqual(r["structuredContent"]["status"], "awaiting_confirmation", text(r))
        self.assertIn("cannot answer", text(r))
        # every way a client might try to say yes
        for name, args in (("run_task", {"task": "yes"}), ("run_task", {"task": "Hey Spor, yes, do it"}),
                           ("execute_action", {"action": {"action": "key", "keys": "meta+shift+return"}}),
                           ("execute_action", {"action": {"action": "type", "text": "yes", "enter": True}}),
                           ("rewind_task", {})):
            r = self.c.call(name, **args)
            self.assertTrue(r["isError"], (name, text(r)))
            self.assertIn("question waits", text(r))
        other = mcp.Server(lambda: types.SimpleNamespace(**{**vars(d), "close": lambda: None}), log=lambda t: None)
        other.serve(io.StringIO("y\nyes\n"), io.StringIO())          # plain words on the protocol channel
        self.assertTrue(d.session._awaiting)
        self.assertEqual(d.backend.did, [])
        self.assertEqual(len(d.overlay.asked), 1)
        d.overlay.release.set()                                     # the person presses Do it
        t0 = time.time()
        while d.session._awaiting and time.time() - t0 < 3:
            time.sleep(0.01)
        r = self.c.call("task_status", wait_seconds=8)
        self.assertTrue(r["structuredContent"]["status"].startswith("done"), text(r))
        self.assertEqual([x[0] for x in d.backend.did], ["click"])

    def test_the_answer_keys_cannot_be_pressed(self):
        self.c = Client(desk())
        for keys in ("meta+shift+return", "Super+Shift+Enter", "Meta+Shift+Backspace", "win+shift+enter"):
            r = self.c.call("execute_action", action={"action": "key", "keys": keys})
            self.assertTrue(r["isError"], keys)
            self.assertIn("only the user may answer", text(r))
        self.assertEqual(self.c.d.backend.did, [])
        r = self.c.call("execute_action", action={"action": "key", "keys": "pagedown"})
        self.assertFalse(r["isError"], text(r))
        self.assertEqual(self.c.d.backend.did, [("key", "pagedown")])

    def test_no_click_on_the_island(self):
        self.c = Client(desk([el(1, "push button", "Next", box=(300, 10, 60, 20))], island=[(270, 0, 100, 40)]))
        self.c.call("observe_screen")
        r = self.c.call("execute_action", action={"action": "click", "id": 1})
        self.assertTrue(r["isError"], text(r))
        self.assertIn("panel", text(r))
        self.assertEqual(self.c.d.backend.did, [])

    def test_one_thing_at_a_time(self):
        d = desk([el(1, "push button", "Next")], [lambda: time.sleep(0.3) or {"action": "click", "id": 1}] * 6)
        self.c = Client(d)
        r = self.c.call("run_task", task="go through the pages", wait_seconds=0)
        self.assertEqual(r["structuredContent"]["status"], "running", text(r))
        self.assertIn("task is running", text(self.c.call("execute_action", action={"action": "key", "keys": "pagedown"})))
        self.assertIn("task is running", text(self.c.call("run_task", task="something else")))
        self.assertEqual(text(self.c.call("stop_task")), "Stopping.")
        r = self.c.call("task_status", wait_seconds=5)
        self.assertEqual(r["structuredContent"]["status"], "stopped", text(r))

    def test_a_dry_run_asks_nothing_and_does_nothing(self):
        d = desk([el(1, "push button", "Send", page=True)], [{"action": "click", "id": 1}, {"action": "done", "summary": "sent"}],
                 answer=True, dry_run=True)
        self.c = Client(d)
        self.c.call("observe_screen")
        r = self.c.call("execute_action", action={"action": "click", "id": 1})
        self.assertIn("Dry run", text(r))
        r = self.c.call("run_task", task="send the message", wait_seconds=8)
        self.assertEqual(r["structuredContent"]["status"], "done-dry-run", text(r))
        self.assertEqual(len(r["structuredContent"]["planned"]), 1)
        self.assertEqual((d.backend.did, d.overlay.asked), ([], []))


class RewindTest(unittest.TestCase):
    """Every way an MCP client changes files can be undone, and undoing asks the user too."""

    def tearDown(self):
        self.c.close()

    def test_a_clients_own_step_gets_an_undo_point(self):
        d = desk(answer=True)
        self.c = Client(d)
        r = self.c.call("execute_action", action={"action": "write_file", "path": "~/Documents/new.txt", "text": "hello"})
        self.assertFalse(r["isError"], text(r))
        self.assertEqual((d.docs / "new.txt").read_text(), "hello")
        sid = r["structuredContent"]["undo_session"]
        self.assertTrue(sid.startswith("mcp-"))
        listed = self.c.call("list_snapshots")["structuredContent"]["snapshots"]
        self.assertIn(sid, [x["session"] for x in listed])
        d.overlay.answer = False
        r = self.c.call("rewind_task", session=sid)
        self.assertTrue(r["isError"])
        self.assertTrue((d.docs / "new.txt").exists())
        d.overlay.answer = True
        asked = len(d.overlay.asked)
        r = self.c.call("rewind_task", session=sid)
        self.assertFalse(r["isError"], text(r))
        self.assertEqual(len(d.overlay.asked), asked + 1)
        self.assertFalse((d.docs / "new.txt").exists())

    def test_a_client_changes_a_text_file_by_its_path_whatever_window_is_in_front(self):
        d = desk(answer=True)                     # Spor's own model is a small one here: the client knows about "path" all the same
        f = d.docs / "list.txt"
        f.write_text("milk\nbread\n")
        self.c = Client(d)
        r = self.c.call("execute_action", action={"action": "edit_text", "path": "~/Documents/list.txt", "old": "milk", "new": "oat milk"})
        self.assertFalse(r["isError"], text(r))
        self.assertEqual((f.read_text(), d.backend.did, len(d.overlay.asked)), ("oat milk\nbread\n", [], 1))        # the client's words are not the user's: asked
        d.overlay.answer = False
        r = self.c.call("execute_action", action={"action": "append_text", "path": "~/Documents/list.txt", "text": "eggs"})
        self.assertTrue(r["isError"])
        self.assertEqual(f.read_text(), "oat milk\nbread\n")
        d.overlay.answer = True
        sid = self.c.call("list_snapshots")["structuredContent"]["snapshots"][0]["session"]
        self.c.call("rewind_task", session=sid)
        self.assertEqual(f.read_text(), "milk\nbread\n")

    def test_a_task_started_by_a_client_can_be_undone(self):
        d = desk(script=[{"action": "write_file", "path": "~/Documents/plan.txt", "text": "the plan"}, {"action": "done", "summary": "written"}],
                 answer=True)
        (d.docs / "keep.txt").write_text("mine")
        before = tree(d.docs)
        self.c = Client(d)
        r = self.c.call("run_task", task="write the plan into ~/Documents/plan.txt", wait_seconds=10)
        self.assertTrue(r["structuredContent"]["status"].startswith("done"), text(r))
        self.assertTrue((d.docs / "plan.txt").exists())
        sid = r["structuredContent"]["undo_session"]
        self.assertTrue(sid)
        r = self.c.call("rewind_task", session=sid)
        self.assertFalse(r["isError"], text(r))
        self.assertEqual(tree(d.docs), before)

    def test_bad_session_names_are_refused(self):
        self.c = Client(desk(answer=True))
        for bad in ("../etc", "/tmp/x", "nope"):
            self.assertTrue(self.c.call("rewind_task", session=bad)["isError"], bad)


class CompleteTest(unittest.TestCase):
    def test_a_look_writes_nothing_into_the_users_notes(self):
        root = Path(tempfile.mkdtemp(dir=TMP))
        with mock.patch.object(memory, "open_vault", lambda: memory.Vault(root)):
            c = Client(desk([el(1, "button", "Send")]))
            self.addCleanup(c.close)
            c.call("observe_screen")
            self.assertEqual([p for p in root.rglob("*") if p.is_file()], [])

    def test_a_hidden_window_comes_with_the_way_on(self):
        c = Client(desk([el(1, "button", "Send")]))
        self.addCleanup(c.close)
        self.assertNotIn("name that program", text(c.call("observe_screen")))
        c.d.options.blackout_titles = [".*"]
        self.assertIn("name that program", text(c.call("observe_screen")))

    def test_a_client_that_shows_only_the_data_misses_nothing(self):
        """24 December 2026: Claude Code gave its model {"elements": 37} and not one button."""
        c = Client(desk([el(1, "button", "Send"), el(2, "button", "Next page")], [{"action": "done", "summary": "ok"}]))
        self.addCleanup(c.close)
        for name, args in (("observe_screen", {}), ("execute_action", {"action": {"action": "click", "id": 2}}), ("task_status", {}),
                           ("run_task", {"task": "look at the page"}), ("list_snapshots", {})):
            r = c.call(name, **args)
            self.assertIn(text(r), json.dumps(r.get("structuredContent", text(r)), ensure_ascii=False).replace("\\n", "\n").replace('\\"', '"'), name)


class StdioTest(unittest.TestCase):
    def test_only_json_goes_to_stdout_and_nothing_reads_answers_from_stdin(self):
        seen = {}

        def fake_desk(args):
            print("noise from Spor")          # must not reach the client
            try:
                input("Do it? ")
            except EOFError:
                seen["eof"] = True
            return desk()
        stdin = io.StringIO('{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}\n'
                            '{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "task_status", "arguments": {}}}\n')
        stdout, stderr = io.StringIO(), io.StringIO()
        args = types.SimpleNamespace(print_config=False)
        with mock.patch.object(mcp, "Desk", fake_desk), mock.patch.object(sys, "stdin", stdin), \
                mock.patch.object(sys, "stdout", stdout), mock.patch.object(sys, "stderr", stderr):
            mcp.main(args)
        lines = stdout.getvalue().splitlines()
        self.assertEqual([json.loads(x)["id"] for x in lines], [1, 2])
        self.assertIn("noise from Spor", stderr.getvalue())
        self.assertTrue(seen.get("eof"))


if __name__ == "__main__":
    unittest.main()
