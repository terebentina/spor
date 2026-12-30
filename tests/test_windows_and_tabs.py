"""Windows and browser tabs without a model, and what the model is told when a window cannot come to the front.
Most cases are requests from the session logs of 23 and 24 December 2026 that went to the model or failed."""
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakes import TMP, FakeBackend, FakeBrain, NoCalls, el  # noqa: E402

from spor import apps, everyday, quick  # noqa: E402
from spor.agent import Agent, Options  # noqa: E402
from spor.session import QUIT  # noqa: E402

GOOGLE = "https://www.google.com/search?q="


def win(i, title, app, **kw):
    return {"id": i, "title": title, "app": app, "pid": 100 + i, "box": (0, 0, 640, 400), "active": False, "min": False, **kw}


class Desk(FakeBackend):
    """Windows that come to the front when asked, unless a dialog of their program holds it."""
    def __init__(self, wins, els=(), stuck=()):
        super().__init__(els)
        self.wins, self.stuck, self.ops = [dict(w) for w in wins], stuck, []

    def windows(self): return [dict(w) for w in self.wins]
    def active_window(self): return next((dict(w) for w in self.wins if w["active"]), None)
    def window_op(self, op, wid=None): self.ops.append((op, wid))

    def focus_window(self, title, wid=None):
        if wid in self.stuck:
            return False
        for w in self.wins:
            w["active"] = w["id"] == wid
        self.did.append(("focus", wid))
        return True


CHROME = win(1, "Wishlist - Google Chrome", "com.google.Chrome")
FIREFOX = win(2, "News - Mozilla Firefox", "org.mozilla.firefox")
CALIBRE = win(3, "calibre - || calibre ||", "com.calibre_ebook.calibre")
KONSOLE = win(4, "~ : bash", "org.kde.konsole")
PROGRAMS = [apps.App("calibre", ["calibre"], {"calibre", "com.calibre_ebook.calibre"}), apps.App("Konsole", ["konsole"], {"konsole", "org.kde.konsole"}, {"TerminalEmulator"}, "", True)]


class Case(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(apps, "_found", (time.time() + 1e6, PROGRAMS)))

    def run_quick(self, b, words, launcher=None):
        """The whole way through the agent, with a model that must not be asked."""
        r = Agent(b, NoCalls(), home=tempfile.mkdtemp(dir=TMP), launcher=launcher or (lambda *a: None), options=Options(speed="fast")).run(words)
        return r.get("summary") or r["status"]


class TabTest(Case):
    def test_a_new_tab_opens_in_the_browser_that_is_named_and_nowhere_else(self):
        for words, want in (("open a new tab in Chrome", 1), ("switch to firefox and open a new tab", 2), ("Let's open a new browser tab", 2)):
            b = Desk([CHROME, FIREFOX, {**CALIBRE, "active": True}])
            self.assertEqual(self.run_quick(b, words), "New tab.", words)
            self.assertEqual(b.did, [("focus", want), ("key", "ctrl+t")], words)

    def test_no_key_is_pressed_in_the_wrong_window(self):
        b = Desk([CHROME, {**CALIBRE, "active": True}], stuck=(1,))
        self.assertIn("did not come to the front", self.run_quick(b, "open a new tab in chrome"))
        self.assertEqual(b.did, [])

    def test_a_terminal_in_front_gets_its_own_tab_unless_a_browser_is_named(self):
        b = Desk([CHROME, {**KONSOLE, "active": True}])
        self.run_quick(b, "open a new tab")
        self.assertEqual(b.did, [("key", "ctrl+shift+t")])
        self.run_quick(b, "open a new browser tab")
        self.assertEqual(b.did[1:], [("focus", 1), ("key", "ctrl+t")])

    def test_a_browser_that_is_not_open_is_started(self):
        q = everyday.ready(quick.parse("open a new tab in firefox"), Desk([CHROME]))
        self.assertEqual((q["action"], q["app"]), ("open_app", "firefox"))

    def test_private_windows_have_other_keys_in_firefox(self):
        for words, keys in (("open an incognito window in chrome", "ctrl+shift+n"), ("open a private window in firefox", "ctrl+shift+p")):
            b = Desk([CHROME, FIREFOX])
            self.run_quick(b, words)
            self.assertEqual(b.did[-1], ("key", keys))

    def test_a_tab_by_its_name(self):
        tabs = [el(4, "table cell", "Amazon", (300, 300, 90, 30)), el(1, "page tab", "Amazon.co.uk Wishlist", (10, 5, 200, 30)), el(2, "page tab", "Home / X", (210, 5, 200, 30)), el(3, "page tab", "Amazon", (50, 200, 90, 30))]
        tabs[-1].page = True                                  # a tab inside the web page is not one of the browser
        b = Desk([CHROME, {**CALIBRE, "active": True}], tabs)
        with mock.patch.object(b, "snapshot", lambda max_elems=400: tabs if b.active_window()["id"] == 1 else []):
            self.assertEqual(self.run_quick(b, "switch to the Amazon tab"), "Here is the Amazon tab.")
            self.assertEqual([d[0] for d in b.did], ["focus", "click"])
            self.assertTrue(10 < b.did[1][1] < 60 and 5 < b.did[1][2] < 35, b.did)      # the left part: a narrow tab has its close button in the middle
            b.focus_window("", 3)
            self.assertIn("no tab called Ebay", self.run_quick(b, "switch to the Ebay tab"))
            self.assertEqual(b.active_window()["id"], 3)     # back where the user was

    def test_a_tab_of_the_program_in_front_is_not_looked_for_in_the_browser(self):
        b = Desk([CHROME, {**CALIBRE, "active": True}], [el(1, "page tab", "Metadata")])
        self.assertIsNone(everyday.ready(quick.parse("switch to the metadata tab"), b))

    def test_tab_by_number(self):
        self.assertEqual([quick.parse(w)["keys"] for w in ("go to tab 3", "switch to the second tab", "go to tab number four")], ["alt+3", "alt+2", "alt+4"])


class PageTest(Case):
    def test_a_new_tab_with_a_page_is_one_step(self):
        for words, app, url in (("Open a new tab in Chrome and go to twitter.com", "chrome", "https://twitter.com"), ("switch to firefox and go to youtube", "firefox", "https://youtube.com"),
                                ("open a new tab and search for cheap flights to Rome", "browser", GOOGLE + "cheap+flights+to+Rome"), ("google C++ & Rust", "browser", GOOGLE + "C%2B%2B+%26+Rust")):
            q = quick.parse(words) or {}
            self.assertEqual((q.get("action"), q.get("app"), q.get("text")), ("open_app", app, url), words)

    def test_more_than_a_page_is_for_the_model(self):
        for words in ("open a new tab and search for a Tetris game and play it", "Let's open a new browser tab and find me a Bumbu ROM in Romania.", "open chrome and go to twitter in my current tab",
                      "search for the invoice", "google it", "google maps", "open a new window", "open a new terminal", "move the file to the left", "hide the sidebar", "save it as report.txt",
                      "save it", "hide everything I wrote", "restore the backup and check it", "minimize the risk", "hide the files", "hide the code"):
            self.assertIsNone(quick.parse(words), words)


class WindowTest(Case):
    def test_programs_and_places(self):
        for words, op in (("minimize Chrome", ("minimize", 1)), ("maximize calibre", ("maximize", 3)), ("put Chrome on the left half of the screen", ("left", 1)), ("snap this window to the right", ("right", 3)),
                          ("move this window to the other monitor", ("next screen", 3))):
            b = Desk([CHROME, {**CALIBRE, "active": True}])
            self.run_quick(b, words)
            self.assertEqual(b.ops, [op], words)

    def test_the_window_before_this_one(self):
        b = Desk([CHROME, FIREFOX, {**CALIBRE, "active": True}])
        self.run_quick(b, "go back to the previous window")
        self.assertEqual(b.did, [("focus", 2)])

    def test_a_program_that_is_in_no_menu(self):
        b = Desk([win(9, "New chat", "com.openai.codex"), {**CHROME, "active": True}])
        self.run_quick(b, "switch to codex")
        self.assertEqual(b.did, [("focus", 9)])

    def test_spor_closes_itself_however_its_name_was_heard(self):
        for words in ("Exit Hey Spore", "quit Spor, please", "shut down spor"):
            self.assertTrue(QUIT.match(words), words)
        for words in ("exit the view", "close the spores menu"):
            self.assertFalse(QUIT.match(words), words)


class ForTheModel(Case):
    """What focus_window answers. A wrong or empty answer made the model guess names, and think before each guess."""
    def focus(self, b, name, my_browser=None, goal="put the numbers into the books", hidden=()):
        class Launch:
            own_windows = set()
            def spors(self, pid): return False
        Launch.my_browser = my_browser
        a = Agent(b, FakeBrain(), home=tempfile.mkdtemp(dir=TMP), launcher=Launch(), options=Options(blackout_pids=list(hidden)))
        a._fresh(goal)
        return a.execute({"action": "focus_window", "window": name})

    def test_the_way_to_a_hidden_browser(self):
        for allowed, want in ((None, "after asking the user"), (True, 'open_app "chrome"'), (False, "separate browser")):
            said = self.focus(Desk([CHROME]), "Amazon", allowed, hidden=[101])
            self.assertIn(want, said)
            self.assertNotIn("Wishlist", said)               # the page is the user's business
        self.assertEqual(self.focus(Desk([CHROME]), "Wishlist", True, hidden=[101]), self.focus(Desk([CHROME]), "Amazon", True, hidden=[101]).replace("Amazon", "Wishlist"))

    def test_the_name_of_a_program_is_enough(self):
        b = Desk([KONSOLE, {**CALIBRE, "active": True}])
        self.assertIn("focused", self.focus(b, "the terminal"))
        self.assertEqual(b.did, [("focus", 4)])

    def test_an_open_dialog_is_its_program_too(self):
        edit = win(5, "Edit metadata - Wicked!", "com.calibre_ebook.calibre", pid=103, of=3, active=True)
        said = self.focus(Desk([CALIBRE, edit], stuck=(3,)), "calibre")
        self.assertTrue(said.startswith("focused") and "Edit metadata" in said, said)
        said = self.focus(Desk([CALIBRE, {**KONSOLE, "active": True}], stuck=(3,)), "calibre")
        self.assertTrue(said.startswith("error"), said)      # another program in front is no success
        said = self.focus(Desk([CALIBRE, win(6, "E-book viewer", CALIBRE["app"], pid=103, active=True)], stuck=(3,)), "calibre -")
        self.assertTrue(said.startswith("error"), said)      # nor is a second window of the same program


if __name__ == "__main__":
    unittest.main()
