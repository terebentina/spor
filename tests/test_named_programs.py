"""A program that was open before Spor stays hidden from the model until the user names it."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import own_folders  # noqa: E402, F401
from spor import apps  # noqa: E402
from spor.agent import Agent, Options  # noqa: E402
from spor.brain import Brain  # noqa: E402
from tests.fakes import FakeBackend  # noqa: E402

CALIBRE = {"id": 1, "title": "calibre \u2014 || calibre ||", "app": "com.calibre_ebook.calibre", "pid": 7, "box": (0, 0, 640, 400), "active": False}
CODE = {"id": 2, "title": "secret.env - Visual Studio Code", "app": "code", "pid": 8, "box": (0, 0, 640, 400), "active": False}
KNOWN = [apps.App("calibre", ["calibre"], {"calibre", "com.calibre_ebook.calibre"}), apps.App("Visual Studio Code", ["code"], {"code", "visual studio code"}, window="code")]


class Desk(FakeBackend):
    def windows(self):
        return [dict(CALIBRE), dict(CODE)]

    def focus_window(self, title, wid=None):
        self.raised = title
        return True


class NamedProgram(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(apps, "installed", return_value=KNOWN)
        patch.start()
        self.addCleanup(patch.stop)

    def agent(self, goal, **options):
        a = Agent(Desk([]), Brain(), home=tempfile.mkdtemp(), launcher=lambda *_: None, options=Options(blackout_pids=[7, 8], **options))
        a._fresh(goal)
        return a

    def hidden(self, goal, **options):
        a = self.agent(goal, **options)
        return [a._is_hidden(w) for w in a.b.windows()]

    def test_only_the_program_the_user_names_is_shown_and_only_for_that_task(self):
        a = self.agent("Put the correct number to the books in Calibre for the Rutshire Chronicles series.")
        self.assertEqual([a._is_hidden(w) for w in a.b.windows()], [False, True])
        a.execute({"action": "focus_window", "window": "Calibre"})
        self.assertEqual(a.b.raised, CALIBRE["title"])
        a._fresh("make a shopping list")
        self.assertEqual([a._is_hidden(w) for w in a.b.windows()], [True, True])

    def test_plain_words_paths_and_titles_name_no_program(self):
        for goal in ("write code that sorts a list", "switch to code review mode", "read ~/Documents/calibre/notes.txt", "open secret.env"):
            self.assertEqual(self.hidden(goal), [True, True], goal)
        for goal in ("switch to Code", "look at the Code window", "undo it in Visual Studio Code", "undo it in VS Code"):
            self.assertEqual(self.hidden(goal), [True, False], goal)

    def test_what_the_user_blacked_out_stays_so(self):
        self.assertEqual(self.hidden("switch to calibre", blackout_apps=["calibre"]), [True, True])

    def test_the_model_is_told_not_to_look_for_a_hidden_program(self):
        a = self.agent("number my books")
        self.assertIn("do not try", a.execute({"action": "focus_window", "window": "Calibre"}))
        self.assertNotIn("secret", a.execute({"action": "focus_window", "window": "Visual Studio Code"}))


if __name__ == "__main__":
    unittest.main()
